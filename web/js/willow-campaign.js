"use strict";

window.createWillowCampaign = function ({ api, context, apply, onError, confirm, host: hostEl, applyButton: applyEl, notice: noticeEl, tabs: tabsEl, initialSection = "missions", lockSection = "" }) {
  const $ = (id) => document.getElementById(id);
  const host = hostEl || $("willowContent");
  const applyButton = applyEl || $("willowApply");
  const notice = noticeEl || $("willowStatus");
  const tabsRoot = tabsEl || $("willowTabs");
  const modes = ["Normal", "True Vault Hunter", "Ultimate Vault Hunter"];
  const statuses = ["Not started", "Active", "Objectives complete", "Ready to turn in", "Complete", "Failed"];
  const oakStatuses = ["Not started", "Active", "Complete", "Failed", "Unknown"];
  const oakGame = (game) => game === "bl3" || game === "ttwl";
  const labelGame = () => state.game || (state.data && state.data.game) || "";
  const playthroughModes = () => labelGame() === "aodk" ? ["Normal", "Vault Hunter playthrough 3"] : modes;
  const modeName = (index) => playthroughModes()[index] || `Playthrough ${Number(index) + 1}`;
  const state = { section: lockSection || initialSection, index: 0, selected: "", request: 0, key: "" };

  function element(tag, content = "", className = "") {
    const node = document.createElement(tag);
    node.textContent = content;
    node.className = className;
    return node;
  }

  function button(title, action, style = "ghost") {
    const node = element("button", title, "btn " + style);
    node.type = "button";
    node.onclick = action;
    return node;
  }

  function input(title, value, change, config = {}) {
    const node = element("input", "", "input");
    node.type = config.type || "number";
    node.defaultValue = value;
    node.value = value;
    node.setAttribute("aria-label", title);
    if (node.type === "number") {
      node.min = config.min ?? 0;
      node.max = config.max ?? 2147483647;
      node.step = config.step ?? 1;
    }
    node.onchange = () => {
      if (!node.checkValidity() || (node.type === "number" && !Number.isFinite(node.valueAsNumber))) {
        node.value = node.defaultValue;
        return;
      }
      value = node.type === "number" ? node.valueAsNumber : node.value;
      node.defaultValue = value;
      change(value);
    };
    return node;
  }

  function select(title, options, selected, change) {
    const node = element("select", "", "input");
    node.setAttribute("aria-label", title);
    for (const [value, name] of options) node.add(new Option(name, value));
    node.value = selected;
    node.onchange = () => change(node.value);
    return node;
  }

  function field(title, control) {
    const label = element("label", title);
    label.append(control);
    return label;
  }

  const shortName = (id) => id.split(".").at(-1).replace(/^M_/, "").replace(/_+|(?<=[a-z])(?=[A-Z])/g, " ");
  const title = (asset) => state.data.catalog.missions[asset]?.[0] || shortName(asset);
  const stationName = (asset) => state.data.catalog.stations[asset] || shortName(asset);
  const willowSkills = () => state.data && !oakGame(state.data.game);

  function pointsAfterSkillEdits() {
    return state.data.skills.reduce((points, row, index) =>
      points + state.original.skills[index].rank - row.rank, state.original.points);
  }

  function update() {
    const count = Object.keys(state.edits || {}).length;
    const points = willowSkills() && state.edits.skills ? pointsAfterSkillEdits() : 0;
    const pointError = points < 0 ? `Refund ${-points} skill points before applying.` :
      points > 2147483647 ? "The unspent skill point total is above the save limit." : "";
    applyButton.disabled = !state.data || !count || state.saving || Boolean(pointError);
    notice.textContent = state.data ? (pointError || (count ? "Campaign edits ready to apply." : "")) :
      state.error || "Select a character to view their campaign.";
  }

  function remember(section, key, value, keep = true) {
    const pending = state.edits[section] ||= {};
    if (keep) pending[key] = value;
    else delete pending[key];
    if (!Object.keys(pending).length) delete state.edits[section];
    update();
  }

  function playthroughBar() {
    const bar = element("div", "", "campaign-filter");
    if (state.data.game !== "ttwl") {
      const choices = state.data.missions
        .map((_, index) => [index, modeName(index)])
        .filter(([index]) => labelGame() !== "aodk" || index < 2);
      bar.append(select("Playthrough", choices, state.index, (value) => {
        state.index = Number(value);
        state.selected = "";
        render();
      }));
    }
    return bar;
  }

  function searchBox(title, changed) {
    const search = input(title, "", () => {}, { type: "search" });
    search.placeholder = title;
    search.oninput = () => changed(search.value.trim().toLowerCase());
    return search;
  }

  function addAssets(title, candidates, action) {
    const controls = element("div", "", "campaign-filter");
    const options = select("Matching entries", [], "", () => {});
    let available = [];
    const search = searchBox(title, (query) => {
      available = query ? candidates.filter(([asset, name]) => `${asset} ${name}`.toLowerCase().includes(query)).slice(0, 70) : [];
      options.replaceChildren(...available.map(([asset, name]) => new Option(name, asset)));
      options.hidden = !available.length;
      add.disabled = !available.length;
    });
    const add = button("Add", () => { if (options.value) action(options.value); });
    add.disabled = true;
    options.hidden = true;
    controls.append(search, options, add);
    return controls;
  }

  function transferBar() {
    const data = state.data, index = state.index, key = state.key;
    const section = state.section === "ammo" ? "pools" : state.section;
    const oak = oakGame(data.game);
    const isRun = ["missions","travel"].includes(section);
    const title = ({missions:"missions",travel:"stations",skills:"skills",pools:"ammo",challenges:"challenges",echoes:"ECHO logs"})[section];
    if (!title) return;
    const run = isRun && !(section==="travel" && data.game==="bl2");
    const rowsOf = (source,slot=index) => {
      if(section==="missions") return source.missions[slot]?.records;
      if(section==="travel") return (source.game==="bl2"?source.travel:source.missions[slot]?.travel)?.stations;
      return source[section];
    };
    const rows=rowsOf(data);
    if(!Array.isArray(rows)) return;
    const bar=element("div","","campaign-filter");
    const include=element("input");
    include.type="checkbox";
    const initialSection=state.section;
    const same=()=>state.data===data && state.key===key && state.index===index && state.section===initialSection && !state.saving;
    const donor=element("select","","input");
    donor.setAttribute("aria-label","Playthrough to copy from");
    donor.add(new Option("Copy from: same playthrough",""));
    if(run){
      for(let i=0;i<Math.max(playthroughModes().length,data.missions.length);i++){
        if(oak && i>1)break;
        if(labelGame()==="aodk" && i>1)break;
        donor.add(new Option("Copy from: "+modeName(i),i));
      }
    }
    const pack=(source,slot=index)=>({format:"studio-campaign-1",game:data.game,section,run:run?slot:null,
      skillClass:section==="skills"?source.skill_class:undefined,
      tracked:section==="missions"?source.missions[slot]?.tracked:undefined,rows:rowsOf(source,slot)});
    const report=error=>{if(same()) notice.textContent=error.message;};
    async function save() {
      const text=JSON.stringify(pack(data),null,2);
      const pick=await api("/api/dialog/save",{body:{title:"Export "+title,ext:".json",patterns:[["Campaign section","*.json"]]}});
      if(!pick.path) return;
      if(!/\.json$/i.test(pick.path)) throw Error("Choose a .json file.");
      const result=await api("/api/io/write",{body:{path:pick.path,text}});
      if(!result.ok) throw Error(result.error||"Could not write the export.");
      if(same()) notice.textContent="Exported "+title+" to "+pick.path;
    }
    async function read() {
      const pick=await api("/api/dialog/open",{body:{title:"Import "+title+" from the same game",patterns:[["Exported section or character","*.json;*.sav"]]}});
      if(!pick.path || !same()) return;
      let doc;
      if(/\.json$/i.test(pick.path)){
        const file=await api("/api/io/read",{body:{path:pick.path}});
        if(!file.ok) throw Error(file.error);
        doc=JSON.parse(file.text.replace(/^\uFEFF/,""));
      } else {
        const source=await api("/api/"+(oak?"oak":"willow")+"/campaign?"+new URLSearchParams({game:data.game,path:pick.path}));
        if(!source.ok || source.game!==data.game) throw Error(source.error||"Choose a character from this game.");
        const slot=donor.value===""?index:Number(donor.value);
        if(run && !source.missions[slot])throw Error("That save has nothing for the selected playthrough.");
        doc=pack(source,slot);
      }
      if(!same())return;
      if(doc?.format!=="studio-campaign-1" || doc.game!==data.game || doc.section!==section || !Array.isArray(doc.rows))
        throw Error("Choose a matching "+title+" section from this game and playthrough.");
      if(section==="skills" && data.skill_class && data.skill_class!==doc.skillClass) throw Error("Choose the same Vault Hunter class.");
      const before=JSON.stringify(rows);
      const edits=[];
      let skipped=0, added=0, tracked;
      if(section==="travel"){
        const travel=data.game==="bl2"?data.travel:data.missions[index].travel;
        const stations=new Set(rows);
        for(const asset of doc.rows){
          if(typeof asset!=="string" || !asset || asset.length>1024 || travel.blocked?.includes(asset) ||
            !(Object.hasOwn(data.catalog.stations,asset) || (oak && /^\/[\w./-]+$/.test(asset)))) {skipped++;continue;}
          stations.add(asset);
        }
        if(stations.size> (oak?3000:1000)) throw Error("Too many stations for this save.");
        if(stations.size>rows.length) edits.push(()=>{travel.stations=[...stations];remember("travel",data.game==="bl2"?0:index,travel);});
      } else {
        const id=r=>r.asset??r.id;
        const byId=new Map(rows.map(row=>[id(row),row]));
        if(byId.size!==rows.length)throw Error("Some entries here share the same name, so they can't be matched.");
        const seen=new Set();
        const templates=new Map();
        if(section==="missions" && include.checked && oak)
          for(const table of state.original.missions)for(const mission of table.records)
            if(!templates.has(mission.asset))templates.set(mission.asset,mission);
        const present=new Set([...byId.keys()].map(k=>String(k).toLowerCase()));
        for(const row of doc.rows){
          const k=id(row);
          let dest=byId.get(k);
          const create=!dest;
          if(create && include.checked && section==="missions" && typeof k==="string" && !present.has(k.toLowerCase())){
            if(oak && templates.has(k))dest=structuredClone(templates.get(k));
            if(!oak && Object.hasOwn(data.catalog.missions,k)){
              const [,count,,,stage]=data.catalog.missions[k];
              dest={asset:k,status:1,objectives:Array(count).fill(0),reward:false,stage};
            }
          }
          if(seen.has(k)) throw Error("This section contains duplicate entries.");
          seen.add(k);
          if(!dest){skipped++;continue;}
          let values;
          if(section==="missions"){
            if(!Array.isArray(row.objectives) || row.objectives.length!==dest.objectives.length ||
              !row.objectives.every(Number.isInteger)){skipped++;continue;}
            values=oak?["status","objectives","viewed","kickoff","objective_set"]:["status","objectives","reward","stage"];
          }else if(section==="skills") values=["rank"];
          else if(section==="pools") values=["amount"];
          else if(section==="echoes") values=["seen"];
          else values=oak?["progress","completed","active"]:["progress"];
          if(values.some(name=>typeof row[name]!==typeof dest[name] || (typeof dest[name]==="number" &&
             (!Number.isFinite(row[name]) || (name!=="amount" && !Number.isInteger(row[name]))))) ||
             (section==="skills" && (row.rank<0 || row.rank>dest.max))) throw Error("Not valid: "+title+" entry.");
          if(create){
            added++;
            byId.set(k,dest);
            present.add(k.toLowerCase());
          } else if(values.every(name=>JSON.stringify(row[name])===JSON.stringify(dest[name]))) continue;
          edits.push(()=>{
            const patch=Object.fromEntries(values.map(name=>[name,row[name]]));
            Object.assign(dest,patch);
            if(create)rows.push(dest);
            if(section!=="missions")remember(section,dest.id??dest.asset,values.length===1?row[values[0]]:patch);
          });
        }
        if(section==="missions" && doc.tracked && byId.has(doc.tracked) && data.missions[index].tracked!==doc.tracked)
          tracked=doc.tracked;
      }
      if(!edits.length && !tracked) throw Error("No matching changes. Skipped "+skipped+" entries that can't be used.");
      const destination=run?" from "+modeName(doc.run)+" into "+modeName(index):"";
      const summary=section==="travel"?"Merge unlocked stations. Keep your current location.":"Update "+(edits.length-added)+" matching entries."+(added?" Add "+added+" known missions.":"")+(tracked?" Change tracked mission.":"");
      if(!await confirm("Import "+title+destination+"?",summary+" Skip "+skipped+" entries that can't be used. Nothing here will be removed. Check the result, then apply."))return;
      if(!same() || before!==JSON.stringify(rows)) return;
      for(const edit of edits)edit();
      if(section==="missions"){
        const table=data.missions[index];
        if(tracked)table.tracked=tracked;
        markMissions(table,state.original.missions[index]);
      }
      render();
    }
    if(run)bar.append(donor);
    bar.append(button("Export "+title,()=>save().catch(report)),button("Import "+title,()=>read().catch(report)));
    if(section==="missions"){
      const label=element("label");
      label.append(include," Include missing missions");
      label.title=oak?"Only missions present in another playthrough of this save.":"Only missions from this game with matching objectives.";
      bar.append(label);
    }
    host.append(bar);
  }

  function markMissions(table,base) {
      const previous = new Map(base.records.map((row) => [row.asset, row]));
      const assets = new Set(table.records.map((row) => row.asset));
      const edit = {
        remove: base.records.filter((row) => !assets.has(row.asset)).map((row) => row.asset),
        updates: table.records.filter((row) => JSON.stringify(row) !== JSON.stringify(previous.get(row.asset))),
      };
      if (table.tracked !== base.tracked) edit.tracked = table.tracked;
      remember("missions", state.index, edit, !!(edit.remove.length || edit.updates.length || "tracked" in edit));
    }

  function renderMissions() {
    const oak = oakGame(state.data.game);
    const availableStatuses = oak ? oakStatuses : statuses;
    const table = state.data.missions[state.index];
    if (!table) {
      host.append(element("p", "This save has no mission playthroughs.", "muted"));
      return;
    }
    const base = state.original.missions[state.index];
    const markEdit = () => markMissions(table,base);
    const split = element("div", "", "campaign-split");
    const list = element("div", "", "campaign-list");
    const detail = element("div", "", "campaign-detail");
    const drawDetails = () => {
      const row = table.records.find((record) => record.asset === state.selected);
      detail.replaceChildren();
      if (!row) return;
      const choices = availableStatuses.map((name, index) => [index, name]);
      if (!(row.status in availableStatuses)) choices.push([row.status, `Status ${row.status}`]);
      detail.append(element("h3", title(row.asset)), element("p", "Game ID: " + row.asset, "muted tiny mono"),
        field("Mission status", select("Mission status", choices, row.status, (value) => { row.status = Number(value); markEdit(); drawList(); })),
        button(table.tracked === row.asset ? "Clear tracked mission" : "Track mission", () => {
          table.tracked = table.tracked === row.asset ? "" : row.asset;
          markEdit();
          drawDetails();
        }));
      const objectives = element("details", "", "profile-options");
      objectives.append(element("summary", oak ? "Objectives and mission options" : "Objectives and reward"));
      const grid = element("div", "", "form-grid");
      row.objectives.forEach((value, index) => grid.append(field(`Objective ${index + 1}`, input(`Objective ${index + 1}`, value,
        (amount) => { row.objectives[index] = amount; markEdit(); }, { min: oak ? -2147483648 : 0 }))));
      const check = (key, label) => {
        const control = element("input");
        control.type = "checkbox";
        control.checked = row[key];
        control.onchange = () => { row[key] = control.checked; markEdit(); };
        grid.append(field(label, control));
      };
      if (oak) {
        check("viewed", "Seen in mission log");
        check("kickoff", "Intro played");
        grid.append(field("Active objective set", input("Active objective set", row.objective_set,
          (value) => { row.objective_set = value.trim(); markEdit(); }, { type: "text" })));
      } else {
        check("reward", "Reward waiting");
        grid.append(field("Mission level", input("Mission level", row.stage, (value) => { row.stage = value; markEdit(); })));
      }
      objectives.append(grid);
      detail.append(objectives, button("Remove mission", () => {
        table.records = table.records.filter((record) => record !== row);
        if (table.tracked === row.asset) table.tracked = "";
        state.selected = "";
        markEdit();
        render();
      }, "pink"));
    };
    const query = searchBox("Filter saved missions", () => drawList());
    const drawList = () => {
      const text = query.value.trim().toLowerCase();
      list.replaceChildren();
      for (const row of table.records) {
        const name = title(row.asset);
        if (text && !`${name} ${row.asset}`.toLowerCase().includes(text)) continue;
        const item = button(`${name} · ${availableStatuses[row.status] || row.status}`, () => {
          state.selected = row.asset;
          drawList();
          drawDetails();
        }, state.selected === row.asset ? "cyan" : "ghost");
        list.append(item);
      }
      if (!list.childElementCount) list.append(element("p", "No matching missions.", "muted"));
    };
    const bar = playthroughBar();
    bar.append(query, element("span", `${table.records.length} saved`, "muted tiny"));
    const owned = new Set(table.records.map((row) => row.asset.toLowerCase()));
    const candidates = Object.keys(state.data.catalog.missions)
      .filter((asset) => !owned.has(asset.toLowerCase())).map((asset) => [asset, title(asset)]);
    host.append(bar);
    if (candidates.length || !oak) host.append(addAssets(oak ? "Find a mission from another playthrough" : "Find a mission to add", candidates, (asset) => {
      const [, count, , , stage] = state.data.catalog.missions[asset];
      if (oak) {
        const source = state.original.missions.flatMap((entry) => entry.records).find((row) => row.asset === asset);
        table.records.push(structuredClone(source));
      } else {
        table.records.push({ asset, status: 1, objectives: Array(count).fill(0), reward: false, stage });
      }
      state.selected = asset;
      markEdit();
      render();
    }));
    host.append(split);
    split.append(list, detail);
    state.selected ||= table.records[0]?.asset || "";
    drawList();
    drawDetails();
  }

  function renderTravel() {
    const data = state.data.game === "bl2" ? state.data.travel : state.data.missions[state.index]?.travel;
    if (!data) return;
    const original = state.data.game === "bl2" ? state.original.travel : state.original.missions[state.index]?.travel;
    const mark = () => remember("travel", state.data.game === "bl2" ? 0 : state.index,
      { ...data, stations: [...data.stations] }, JSON.stringify(data) !== JSON.stringify(original));
    const oak = oakGame(state.data.game);
    if (state.data.game === "tps" || state.data.game === "bl3") host.append(playthroughBar());
    const candidates = Object.keys(state.data.catalog.stations).filter((id) => !data.stations.includes(id));
    const options = [...new Set([...data.stations, data.last].filter(Boolean))];
    host.append(field("Last visited station", select("Last visited station", [["", "None"], ...options.map((id) => [id, stationName(id)])],
      data.last, (value) => { data.last = value; mark(); })));
    if ("overworld" in data) host.append(field("Last overworld destination",
      input("Last overworld destination", data.overworld, (value) => { data.overworld = value.trim(); mark(); }, { type: "text" })));
    if (candidates.length || !oak) host.append(addAssets("Find a station to unlock",
      candidates.map((id) => [id, stationName(id)]), (id) => { data.stations.push(id); mark(); render(); }));
    if (oak) {
      const controls = element("div", "", "campaign-filter");
      const asset = input("Station ID", "", () => {}, { type: "text" });
      asset.placeholder = "Paste a station ID";
      controls.append(asset, button("Unlock station", () => {
        const value = asset.value.trim();
        if (!value || data.stations.includes(value)) return;
        data.stations.push(value);
        mark();
        render();
      }));
      host.append(controls);
      for (const id of data.blocked.filter((station) => !data.stations.includes(station))) {
        host.append(button(`Unblock ${stationName(id)}`, () => { data.stations.push(id); mark(); render(); }));
      }
    }
    const list = element("div", "", "form-grid");
    if (!oak) host.append(button("Unlock all known stations", () => {
      data.stations.push(...candidates);
      mark();
      render();
    }));
    host.append(element("h3", `Unlocked stations · ${data.stations.length}`), list);
    for (const station of data.stations) {
      const row = element("div", "", "campaign-row");
      row.append(button("Remove", () => {
        data.stations = data.stations.filter((id) => id !== station);
        if (data.last === station) data.last = "";
        mark();
        render();
      }), element("span", stationName(station)));
      list.append(row);
    }
  }

  function renderSkillTrees() {
    const rows = state.data.skills;
    const base = new Map(state.original.skills.map((row) => [row.asset, row.rank]));
    const refreshers = [];
    const branches = new Map();
    const additional = [];
    for (const row of rows) {
      if (row.branch === undefined) additional.push(row);
      else {
        if (!branches.has(row.branch)) branches.set(row.branch, []);
        branches.get(row.branch).push(row);
      }
    }
    const points = element("strong", "", "skill-budget");
    const summary = element("span", "", "muted tiny");
    const header = element("div", "", "skill-tree-header");
    const metadata = element("div", "", "skill-tree-summary");
    metadata.append(element("h3", state.data.skill_class || "Saved skills"), points, summary);
    const tools = element("div", "", "skill-buttons");
    const respecable = branches.size ? rows.filter((row) => row.branch > 0) : rows;
    const respec = button(branches.size ? "Respec branches" : "Clear saved ranks", () => {
      for (const row of respecable) {
        if (row.rank) setRank(row, 0);
      }
      refresh();
    });
    const revert = button("Revert skill edits", () => {
      for (const row of rows) row.rank = base.get(row.asset);
      delete state.edits.skills;
      update();
      refresh();
    });
    if (respecable.length) tools.append(respec);
    tools.append(revert);
    header.append(metadata, tools);
    host.append(header);

    function refresh() {
      const available = pointsAfterSkillEdits();
      points.textContent = available < 0 ? `${-available} points over budget` : `${available} points available`;
      points.classList.toggle("over", available < 0 || available > 2147483647);
      const changed = Object.keys(state.edits.skills || {}).length;
      summary.textContent = `${rows.reduce((sum, row) => sum + row.rank, 0)} allocated` +
        (changed ? ` · ${changed} edited` : "");
      respec.disabled = !respecable.some((row) => row.rank);
      revert.disabled = !changed;
      for (const refreshNode of refreshers) refreshNode();
    }

    function setRank(row, value) {
      row.rank = value;
      remember("skills", row.asset, value, value !== base.get(row.asset));
    }

    function card(row) {
      const box = element("div", "", "skill-node");
      box.title = row.asset;
      if (row.column !== undefined) box.style.gridColumn = row.column + 1;
      const name = element("span", row.name, "skill-name");
      const adjust = element("div", "", "skill-ranks");
      const change = (rank) => {
        setRank(row, rank);
        refresh();
      };
      const down = button("−", () => change(row.rank - 1));
      const up = button("+", () => change(row.rank + 1));
      down.setAttribute("aria-label", `Remove one point from ${row.name}`);
      up.setAttribute("aria-label", `Add one point to ${row.name}`);
      const rank = input(`${row.name} rank`, row.rank, change, { max: row.max });
      const cap = element("span", `/ ${row.cap}`, "muted tiny");
      adjust.append(down, rank, cap, up);
      box.append(name, adjust);
      refreshers.push(() => {
        rank.defaultValue = row.rank;
        rank.value = row.rank;
        down.disabled = row.rank === 0;
        up.disabled = row.rank >= row.max;
        box.classList.toggle("allocated", row.rank > 0);
        box.classList.toggle("edited", row.rank !== base.get(row.asset));
      });
      return box;
    }

    const action = branches.get(0);
    if (action) {
      const strip = element("div", "", "skill-action");
      strip.append(element("h4", "Action skill"), ...action.map(card));
      host.append(strip);
    }
    const grid = element("div", "", "skill-branches");
    for (const [branch, skills] of branches) {
      if (branch === 0) continue;
      const pane = element("section", "", "skill-branch");
      const title = element("div", "", "skill-branch-title");
      const spent = element("span", "", "tiny");
      title.append(element("h4", skills[0].group), spent);
      pane.append(title);
      refreshers.push(() => {
        spent.textContent = `${skills.reduce((sum, row) => sum + row.rank, 0)} pts`;
      });
      for (const tier of new Set(skills.map((row) => row.tier))) {
        const tierRows = skills.filter((row) => row.tier === tier);
        const minimum = tierRows[0].minimum;
        const tierPanel = element("div", "", "skill-tier");
        const heading = element("div", "", "skill-tier-heading");
        const required = element("span", "", "tiny");
        heading.append(element("span", `Tier ${tier}`, "tiny"), required);
        const cells = element("div", "", "skill-tier-cells");
        cells.append(...tierRows.map(card));
        tierPanel.append(heading, cells);
        pane.append(tierPanel);
        refreshers.push(() => {
          const invested = skills.reduce((sum, row) => sum + (row.tier < tier ? row.rank : 0), 0);
          const missing = Math.max(0, minimum - invested);
          required.textContent = missing ? `${missing} more pts in earlier tiers` : (minimum ? `${minimum} pts required` : "");
          tierPanel.classList.toggle("locked", missing > 0);
          tierPanel.classList.toggle("out-of-order", missing > 0 && tierRows.some((row) => row.rank));
        });
      }
      grid.append(pane);
    }
    if (grid.childElementCount) host.append(grid);
    if (additional.length) {
      const details = element("details", "", "skill-additional");
      const other = element("div", "", "skill-additional-grid");
      other.append(...additional.map(card));
      details.open = !branches.size || additional.some((row) => row.rank !== base.get(row.asset));
      details.append(element("summary", `Additional saved skills · ${additional.length}`), other);
      host.append(details);
    }
    if (!rows.length) host.append(element("p", "This character has no saved skills yet.", "muted"));
    refresh();
  }

  function renderCounters(section) {
    const grid = element("div", "", "form-grid");
    const skills = section === "skills";
    const ammo = section === "pools";
    const rows = state.data[section];
    const group = skills || !ammo ? "group" : "";
    const props = skills ? ["rank", "max"] : ammo ? ["amount", ""] : ["progress", ""];
    const key = (row) => row.id ?? row.asset;
    const name = (row) => row.name || shortName(row.asset).replace(/^Ammo /, "");
    const header = element("div", "", "campaign-filter");
    const base = new Map(state.original[section].map((row) => [key(row), row[props[0]]]));
    const draw = (query = "") => {
      grid.replaceChildren();
      for (const row of [...rows].sort((a, b) => (a[group] || "").localeCompare(b[group] || ""))) {
        if (!`${name(row)} ${row[group] || ""}`.toLowerCase().includes(query)) continue;
        const title = row[group] ? `${row[group]} · ${name(row)}` : name(row);
        grid.append(field(title, input(title, row[props[0]], (value) => {
          row[props[0]] = value;
          remember(section, key(row), value, value !== base.get(key(row)));
        }, { max: row[props[1]] ?? 2147483647, step: ammo ? "any" : 1 })));
      }
      if (!grid.childElementCount) grid.append(element("p", "Nothing matches.", "muted"));
    };
    header.append(searchBox(`Filter ${ammo ? "ammo" : section}`, draw));
    if (!ammo && !oakGame(state.data.game)) {
      const bulk = (target) => {
        for (const row of rows) {
          row[props[0]] = target ? row.goal : 0;
          remember(section, key(row), row[props[0]], row[props[0]] !== base.get(key(row)));
        }
        draw();
      };
      header.append(button("Reset counters", () => bulk(false)), button("Set final tier targets", () => bulk(true)));
    }
    host.append(header, grid);
    draw();
  }

  function regionEditor(){
    const data=state.data;
    const rows=data.region_stages;
    const original=new Map(state.original.region_stages.map(r=>[r.id,r.stage]));
    const panel=element("details","","profile-options");
    const bar=element("div","","campaign-filter"), grid=element("div","","form-grid");
    const runs=[...new Set(rows.map(r=>r.run))].sort((a,b)=>a-b);
    const choices=runs.filter(i=>labelGame()!=="aodk" || i<2).map(i=>[i,modeName(i)]);
    const run=select("Playthrough for these regions",choices,runs.includes(data.playthrough)?data.playthrough:runs[0],draw);
    const search=searchBox("Filter regions",draw);
    const stage=input("New region level",1,()=>{});
    const matches=()=>rows.filter(r=>r.run===Number(run.value) &&
      r.asset.toLowerCase().includes(search.value.trim().toLowerCase()));
    function edit(row,value){
      row.stage=value;
      remember("region_stages",row.id,value,value!==original.get(row.id));
    }
    function draw(){
      grid.replaceChildren();
      for(const r of matches()){
        const label=shortName(r.asset)+" / #"+r.id+(r.pack?" / DLC "+r.pack:"");
        const box=field(label,input("Region level "+r.id,r.stage,v=>edit(r,v)));
        box.title=r.asset;
        grid.append(box);
      }
      if(!grid.childElementCount)grid.append(element("p","No matching regions.","muted"));
    }
    const bulk=button("Set levels for the regions shown",async()=>{
      const found=matches(), value=stage.valueAsNumber;
      if(!found.length || !Number.isInteger(value) || !stage.reportValidity())return;
      if(!await confirm("Change "+found.length+" region levels?",
        run.selectedOptions[0].text+" only. Set the filtered regions to "+value+". This can change enemy levels."))return;
      if(state.data!==data || state.saving || state.edits.copy_playthrough)return;
      found.forEach(r=>edit(r,value));draw();
    });
    const source=select("Copy levels from",choices,runs.find(i=>i!==Number(run.value))??runs[0],()=>{});
    const copy=button("Copy matching levels",async()=>{
      const from=Number(source.value), to=Number(run.value);
      if(from===to)return;
      const key=r=>JSON.stringify([r.asset,r.pack]);
      const donor=new Map(), duplicates=new Set(), targets=new Map();
      for(const r of rows.filter(r=>r.run===from)){
        const k=key(r);
        if(donor.has(k))duplicates.add(k);
        donor.set(k,r.stage);
      }
      for(const r of rows.filter(r=>r.run===to)){
        const k=key(r);
        targets.set(k,(targets.get(k)||0)+1);
      }
      const changes=matches().filter(r=>donor.has(key(r)) && !duplicates.has(key(r)) &&
        targets.get(key(r))===1 && r.stage!==donor.get(key(r)));
      if(!changes.length){
        await confirm("No levels to change","Only regions that appear once in both saves can be copied.");
        return;
      }
      if(!await confirm("Copy "+changes.length+" region levels?",source.selectedOptions[0].text+
          " to "+run.selectedOptions[0].text+". Unmatched regions and mission progress stay unchanged."))return;
      if(state.data!==data || state.saving || state.edits.copy_playthrough)return;
      changes.forEach(r=>edit(r,donor.get(key(r))));draw();
    });
    bar.append(run,search,field("New level",stage),bulk,button("Reset regions shown",()=>{
      matches().forEach(r=>edit(r,original.get(r.id)));draw();
    }));
    if(runs.length>1)bar.append(field("Copy levels from",source),copy);
    panel.append(element("summary","Region levels"),bar,grid);
    panel.ontoggle=()=>{if(panel.open)draw();};
    host.append(panel);
  }

  function renderDetails() {
    const grid = element("div", "", "form-grid");
    const oak = oakGame(state.data.game);
    const fields = oak ? [["save_slot", "Save slot", 4294967295],["play_seconds","Play time (seconds)",4294967295]]
      : [["xp", "Exact XP", 2147483647], ["save_slot", "Save slot", 2147483647], ["completed", "Completed playthroughs", labelGame()==="aodk" ? 1 : state.data.game==="bl2" ? Math.max(2,state.data.missions.length-1) : 2]];
    if (state.data.game !== "ttwl") fields.push(["playthrough", "Active playthrough", oak || labelGame()==="aodk" ? 1 : state.data.game==="bl2" ? Math.max(2,state.data.missions.length-1) : 2]);
    for (const [key, title, maximum] of fields) {
      grid.append(field(title, input(title, state.data[key], (value) => {
        state.data[key] = value;
        if (value === state.original[key]) delete state.edits[key];
        else state.edits[key] = value;
        update();
      }, { max: maximum })));
    }
    host.append(grid);
    if(state.data.vehicles?.length){
      const picker=element("select","","input");
      state.data.vehicles.forEach((name,i)=>picker.add(new Option((i+1)+" / "+name,i)));
      picker.value=state.data.vehicle_index;
      picker.onchange=()=>{
        const value=Number(picker.value);
        state.data.vehicle_index=value;
        if(value===state.original.vehicle_index)delete state.edits.vehicle_index;
        else state.edits.vehicle_index=value;
        update();
      };
      grid.append(field("Last vehicle loadout",picker));
    }
    if(!oak){
      if(state.data.region_stages?.length && !state.edits.copy_playthrough)regionEditor();
      const raw=element("details","","raw-details");
      const labels={1:"Class",2:"Level",3:"XP",4:"Skill points",7:"Completed runs",8:"Skills",11:"Resources",
        15:"Challenges",16:"Travel stations",17:"Last station",18:"Playthroughs",20:"Save slot",29:"Regions",
        37:"Tracked mission",41:"Bank",49:"Active run",53:"Items",54:"Weapons",56:"Bank capacity"};
      const info=element("div","","raw-grid");
      const draw=q=>{
        info.replaceChildren();
        for (const row of state.data.raw_fields||[]) {
          const line="#"+row.field+" "+(labels[row.field]||"Unknown")+" / wire "+row.wire+" / "+row.count+" entries / "+row.value;
          if (q && !line.toLowerCase().includes(q)) continue;
          if (row.writable) {
            const box=input(labels[row.field]||("Field "+row.field), row.number ?? row.value, (value)=>{
              state.edits.raw_fields = state.edits.raw_fields || {};
              if (Number(value) === Number(row.number)) delete state.edits.raw_fields[row.field];
              else state.edits.raw_fields[row.field] = Number(value);
              if (state.edits.raw_fields && !Object.keys(state.edits.raw_fields).length) delete state.edits.raw_fields;
              update();
            });
            info.append(field((labels[row.field]||"Field "+row.field)+" · #"+row.field, box));
          } else {
            info.append(element("p", line, "muted tiny"));
          }
        }
      };
      raw.append(element("summary","All saved fields (advanced)"),searchBox("Filter fields",draw),info);
      draw("");
      host.append(raw);
    }
    if (state.data.game === "ttwl") return;
    const toolbar = element("div", "", "campaign-filter");
    for(const control of grid.querySelectorAll("select,input"))control.disabled=!!state.edits.copy_playthrough;
    const names = playthroughModes();
    const pairs=oak?[[0,1],[1,0]]:names.flatMap((_,a)=>names.map((_,b)=>[a,b])
      .filter(([a,b])=>a!==b && state.original.missions[b]));
    for (const [source, dest] of pairs) {
      if (!state.original.missions[source]?.records.length) continue;
      toolbar.append(button(`Copy ${modeName(source)} to ${modeName(dest)}`, async () => {
        if (Object.keys(state.edits).some((key) => key !== "copy_playthrough")) {
          notice.textContent = "Apply your other campaign edits before copying a playthrough.";
          return;
        }
        const revision = state.data.revision;
        const accepted = await confirm("Copy this playthrough?",
          !oak ? "Replace "+modeName(dest)+" missions and tracking with "+modeName(source)+" progress. Travel and items stay the same. Rewards that are waiting will not be copied." :
          `Replace ${modeName(dest)} missions, travel, and Mayhem state with ${modeName(source)} data.`);
        if (accepted && state.data?.revision === revision) {
          state.edits.copy_playthrough = `${source}-to-${dest}`;
          render();
        }
      }));
    }
    if (state.edits.copy_playthrough) {
      const [source, dest] = state.edits.copy_playthrough.split("-to-");
      toolbar.append(element("span", `${modeName(source)} → ${modeName(dest)}`, "muted tiny"),
        button("Cancel copy", () => { delete state.edits.copy_playthrough; render(); }));
    }
    host.append(toolbar);
  }

  function renderOakLogs(section) {
    const challenge = section === "challenges";
    const rows = state.data[section];
    const original = new Map(state.original[section].map((row) => [row.id, row]));
    const bar = element("div", "", "campaign-filter");
    const grid = element("div", "", "form-grid");
    const pageLabel = element("span", "", "muted tiny");
    let page = 0;
    let query = "";
    const previous = button("Previous", () => { page--; draw(); });
    const next = button("Next", () => { page++; draw(); });
    bar.append(searchBox(challenge ? "Filter challenges" : "Filter ECHO logs", (text) => {
      page = 0;
      query = text;
      draw();
    }), previous, next, pageLabel);
    host.append(bar, grid);
    function draw() {
      const found = rows.filter((row) => !query || `${row.name} ${row.asset}`.toLowerCase().includes(query));
      const start = page * 36;
      pageLabel.textContent = found.length ? `${start + 1}–${Math.min(found.length, start + 36)} of ${found.length}` : "Nothing matches";
      previous.disabled = page === 0;
      next.disabled = start + 36 >= found.length;
      grid.replaceChildren();
      for (const row of found.slice(start, start + 36)) {
        const card = element("section", "", "profile-options oak-log");
        const title = element("h3", row.name);
        title.title = row.asset;
        card.append(title);
        const check = (key, label) => {
          const control = element("input");
          control.type = "checkbox";
          control.checked = row[key];
          control.onchange = () => { row[key] = control.checked; changed(); };
          card.append(field(label, control));
        };
        const changed = () => {
          const before = original.get(row.id);
          const value = challenge ? { progress: row.progress, completed: row.completed, active: row.active } : row.seen;
          remember(section, row.id, value, JSON.stringify(row) !== JSON.stringify(before));
        };
        if (challenge) {
          card.append(field("Progress", input(`${row.name} progress`, row.progress,
            (value) => { row.progress = value; changed(); }, { min: -2147483648 })));
          check("active", "Active");
          check("completed", "Completed");
        } else check("seen", "Seen");
        grid.append(card);
      }
    }
    draw();
  }

  function render() {
    host.replaceChildren();
    if (tabsRoot) {
      for (const tab of tabsRoot.querySelectorAll("[data-section]")) {
        const active = tab.dataset.section === state.section;
        tab.className = `btn ${active ? "cyan" : "ghost"}`;
        tab.classList.toggle("hidden", tab.dataset.section === "echoes" && !oakGame(context().game));
        tab.setAttribute("aria-pressed", String(active));
      }
    }
    update();
    if (!state.data) return;
    if (!state.edits.copy_playthrough) transferBar();
    if (state.edits.copy_playthrough && state.section !== "details") {
      host.append(element("p", "Apply or cancel the playthrough copy in Save details before editing anything else.", "muted"));
    } else if (state.section === "missions") renderMissions();
    else if (state.section === "travel") renderTravel();
    else if (state.section === "details") renderDetails();
    else if (state.section === "skills" && willowSkills()) renderSkillTrees();
    else if (oakGame(state.data.game) && ["challenges", "echoes"].includes(state.section)) renderOakLogs(state.section);
    else renderCounters(state.section === "ammo" ? "pools" : state.section);
  }

  async function load(force = false) {
    const { game, path } = context();
    const key = `${game}:${path}`;
    const request = ++state.request;
    if (key !== state.key || force) {
      if (state.game !== game) state.section = lockSection || initialSection;
      state.game = game;
      state.key = key;
      state.data = null;
      state.error = "";
      state.edits = {};
      render();
    }
    if (!path) return;
    const family = oakGame(game) ? "oak" : "willow";
    const result = await api(`/api/${family}/campaign?${new URLSearchParams({ game, path })}`);
    if (state.request !== request || context().path !== path) return;
    if (!result.ok) state.error = result.error;
    else if (!state.data || state.data.revision !== result.revision) {
      state.original = result;
      state.data = structuredClone(result);
      state.edits = {};
      state.index = Math.min(result.playthrough, Math.max(0, result.missions.length - 1));
      state.selected = "";
    }
    render();
  }

  if (tabsRoot) {
    tabsRoot.onclick = (event) => {
      const tab = event.target.closest("[data-section]");
      if (!tab || lockSection) return;
      state.section = tab.dataset.section;
      render();
    };
  }
  applyButton.onclick = async () => {
    if (applyButton.disabled) return;
    state.saving = true;
    update();
    try {
      if (await apply({ ...context(), changes: { ...state.edits, revision: state.data.revision } })) await load(true);
    } catch (error) { onError(error); }
    finally { state.saving = false; update(); }
  };
  return { load, setSection(sec) { if (!lockSection) { state.section = sec; render(); } } };
};
