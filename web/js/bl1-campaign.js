"use strict";

window.createBl1Campaign = function ({ api, canEdit, getPath, apply, onError, confirm, content: contentEl, notice: noticeEl, applyButton: applyEl, tabs: tabsEl }) {
  const $ = (id) => document.getElementById(id);
  const content = contentEl || $("campaignContent");
  const notice = noticeEl || $("campaignStatus");
  const applyButton = applyEl || $("btnApplyCampaign");
  const tabsRoot = tabsEl || $("campaignSections");
  const state = { section: "missions", playthrough: 0, selected: 0, path: "", request: 0 };
  let catalogPromise;

  const node = (tag, text, className) => {
    const element = document.createElement(tag);
    if (text) element.textContent = text;
    if (className) element.className = className;
    return element;
  };

  function button(text, action, className = "btn ghost") {
    const element = node("button", text, className);
    element.type = "button";
    element.onclick = action;
    return element;
  }

  function field(value, change, type = "text", min, max) {
    const element = node("input", "", "input");
    element.type = type;
    element.value = value;
    if (type === "number") {
      element.min = min;
      element.max = max;
      element.step = "1";
    }
    element.addEventListener("change", () => {
      if (type === "number" && (!element.validity.valid || !Number.isInteger(element.valueAsNumber))) {
        element.value = value;
        return;
      }
      value = type === "number" ? element.valueAsNumber : element.value.trim();
      change(value);
      updateStatus();
    });
    return element;
  }

  function label(text, control) {
    const element = node("label", text);
    element.append(control);
    return element;
  }

  function lookup(group,id) {
    const rows=state.catalog[group] || {};
    return rows[id] ?? rows[Object.keys(rows).find(key=>key.toLowerCase()===String(id).toLowerCase())];
  }

  function title(group, id) {
    return lookup(group,id) || state.catalog.aliases?.[id]
      || id.split(".").at(-1).replace(/^M_|^[A-Z]\d+E_/, "").replace(/_+|(?<=[a-z])(?=[A-Z])/g, " ");
  }

  function updateStatus() {
    const dirty = state.draft && JSON.stringify(state.draft) !== JSON.stringify(state.original);
    const editable = canEdit() && state.path === getPath();
    applyButton.disabled = !editable || !dirty || !!state.applying;
    notice.textContent = !state.draft ? (state.error || "Select a Borderlands character.")
      : !editable ? "Open a save to edit this campaign."
        : dirty ? "Campaign edits ready to apply." : "";
  }

  function assetInput(group, hint, add, existing = new Set()) {
    const container = node("div", "", "campaign-filter");
    const lookup = node("input", "", "input");
    const matches = node("select", "", "input");
    lookup.type = "text";
    lookup.placeholder = hint;
    lookup.setAttribute("aria-label", hint);
    matches.setAttribute("aria-label", "Matching entries");
    matches.hidden = true;
    const present=new Set([...existing].map(id=>id.toLowerCase()));
    lookup.oninput = () => {
      const query = lookup.value.trim().toLowerCase();
      matches.replaceChildren(new Option("Use what I typed", ""));
      matches.hidden = !query;
      if (!query) return;
      const candidates = Object.keys(state.catalog[group]).filter((id) =>
        !present.has(id.toLowerCase()) && `${title(group, id)} ${id}`.toLowerCase().includes(query)).slice(0, 50);
      for (const id of candidates) matches.add(new Option(title(group, id), id));
      if (candidates.length && !candidates.includes(lookup.value)) matches.selectedIndex = 1;
    };
    container.append(lookup, matches, button("Add", () => {
      const value = matches.value || lookup.value.trim();
      if (value && !present.has(value.toLowerCase())) add(value);
    }));
    return container;
  }

  function renderRecords(group) {
    const tables = state.draft[group];
    if (!tables) {
      content.append(node("p", "No ECHO logs were found in this save.", "muted"));
      return;
    }
    const mission = group === "missions";
    const controls = node("div", "", "campaign-filter");
    const playthroughs = node("select", "", "input");
    playthroughs.setAttribute("aria-label", "Playthrough");
    const standard = new Set([0, 1, ...tables.map((table) => table.playthrough)]);
    for (const playthrough of [...standard].sort((a, b) => a - b)) {
      playthroughs.add(new Option(`Playthrough ${playthrough + 1}`, playthrough));
    }
    playthroughs.value = state.playthrough;
    playthroughs.onchange = () => {
      state.playthrough = Number(playthroughs.value);
      state.selected = 0;
      render();
    };
    const table = tables.find((entry) => entry.playthrough === state.playthrough);
    const records = table?.records || [];
    const filter = node("input", "", "input");
    filter.type = "search";
    filter.placeholder = mission ? "Filter saved missions" : "Filter saved ECHO logs";
    filter.setAttribute("aria-label", filter.placeholder);
    if(records.length && state.playthrough<2){
      const dest=1-state.playthrough;
      const label=mission?"missions":"ECHO logs";
      controls.append(button("Copy "+label+" to playthrough "+(dest+1),async()=>{
        const draft=state.draft;
        if(!await confirm("Replace playthrough "+(dest+1)+" "+label+"?",
          "Copy "+records.length+" entries. Everything else stays the same. Check the result, then apply."))return;
        if(state.draft!==draft || state.section!==group || state.playthrough!==1-dest)return;
        let target=tables.find(t=>t.playthrough===dest);
        if(!target){
          if(tables.length!==dest)return;
          target={playthrough:dest,marker:dest};
          tables.push(target);
        }
        target.records=structuredClone(records);
        if(mission)target.tracked=table.tracked;
        state.playthrough=dest;
        state.selected=0;
        render();
      }));
    }
    controls.append(playthroughs, filter, node("span", `${records.length} saved`, "muted tiny"));
    const list = node("div", "", "campaign-list");
    const details = node("div", "", "campaign-detail");
    const split = node("div", "", "campaign-split");
    split.append(list, details);
    const renderList = () => {
      const search = filter.value.trim().toLowerCase();
      list.replaceChildren();
      records.forEach((record, index) => {
        const name = title(group, record.id);
        if (search && !`${name} ${record.id}`.toLowerCase().includes(search)) return;
        const entry = button(name, () => {
          state.selected = index;
          renderList();
          renderDetails();
        }, index === state.selected ? "btn cyan" : "btn ghost");
        entry.title = record.id;
        list.append(entry);
      });
      if (!list.childElementCount) list.append(node("p", "Nothing matches.", "muted"));
    };
    const renderDetails = () => {
      details.replaceChildren();
      const record = records[state.selected];
      if (!record) return;
      details.append(node("h3", title(group, record.id)), node("p", "Game ID: " + record.id, "muted tiny mono"));
      if (mission) {
        const status = node("select", "", "input");
        const options = new Map([[0, "Not started"], [1, "In progress"], [2, "Ready to turn in"], [4, "Finished"]]);
        if (!options.has(record.status)) options.set(record.status, `Status ${record.status}`);
        for (const [value, name] of options) status.add(new Option(name, value));
        status.value = record.status;
        status.onchange = () => {
          record.status = Number(status.value);
          if (record.status === 4) record.objectives = [];
          renderDetails();
          updateStatus();
        };
        details.append(label("Mission status", status), button(table.tracked === record.id ? "Clear tracked mission" : "Track this mission", () => {
          table.tracked = table.tracked === record.id ? "None" : record.id;
          render();
        }));
        const objectives = node("details");
        objectives.open = true;
        objectives.append(node("summary", "Objectives"));
        const known = lookup("objective_goals",record.id);
        if (known?.length) {
          objectives.append(button("Fill in turn-in values", () => {
            record.objectives = structuredClone(known);
            record.status = 2;
            render();
          }));
        }
        record.objectives.forEach(([id, progress], index) => {
          const row = node("div", "", "campaign-row");
          const name = field(id, (value) => { record.objectives[index][0] = value; });
          name.setAttribute("aria-label", "Objective name in the game files");
          const count = field(progress, (value) => { record.objectives[index][1] = value; }, "number", -2147483648, 2147483647);
          count.setAttribute("aria-label", "Objective progress");
          row.append(name, count, button("Remove", () => { record.objectives.splice(index, 1); render(); }));
          objectives.append(row);
        });
        objectives.append(button("Add objective", () => { record.objectives.push(["", 0]); render(); }));
        details.append(objectives);
      }
      const advanced = node("details");
      advanced.append(node("summary", "DLC values"));
      record.dlc.forEach((value, index) => {
        advanced.append(label(`DLC value ${index + 1}`, field(value,
          (newValue) => { record.dlc[index] = newValue; }, "number", -2147483648, 2147483647)));
      });
      details.append(advanced, button(mission ? "Remove mission" : "Remove ECHO log", () => {
        if (mission && table.tracked === record.id) table.tracked = "None";
        records.splice(state.selected, 1);
        state.selected = Math.max(0, Math.min(state.selected, records.length - 1));
        render();
      }, "btn pink"));
    };
    if(mission)controls.append(button("Ready filtered missions",async()=>{
      const query=filter.value.trim().toLowerCase();
      const snapshot=JSON.stringify(records), draft=state.draft, slot=state.playthrough;
      const active=records.filter(row=>row.status===1 && (title(group,row.id)+" "+row.id).toLowerCase().includes(query));
      const edits=[];
      for(const row of active){
        const goals=lookup("objective_goals",row.id);
        if(!goals?.length || (row.objectives.length && (goals.length!==row.objectives.length ||
          goals.some(([id],i)=>id.toLowerCase()!==row.objectives[i][0].toLowerCase()))))continue;
        edits.push([row,goals]);
      }
      if(!edits.length){notice.textContent="No active missions here can be made ready to turn in.";return;}
      if(!await confirm("Ready "+edits.length+" missions on playthrough "+(slot+1)+"?",
        "Set the objectives for the active missions shown. Skip "+(active.length-edits.length)+" missions that can't be changed. Finished missions stay the same."))return;
      if(draft!==state.draft || slot!==state.playthrough || snapshot!==JSON.stringify(records))return;
      for(const [row,goals] of edits){row.objectives=structuredClone(goals);row.status=2;}
      renderList();
      renderDetails();
      updateStatus();
    }));
    filter.oninput = renderList;
    content.append(controls, assetInput(group, mission ? "Search missions" : "Search ECHO logs", (id) => {
      const flags = lookup(mission?"mission_flags":"echo_flags",id);
      const dlc = /^dlc([1-4])/i.exec(id);
      const record = { id, dlc: flags ? [...flags] : dlc ? [1, 1 << (Number(dlc[1]) - 1)] : [0, 0] };
      if (mission) Object.assign(record, { status: 1, objectives: [] });
      while (tables.length <= state.playthrough) {
        const playthrough = tables.length;
        tables.push({ playthrough, marker: playthrough, ...(mission ? { tracked: "None" } : {}), records: [] });
      }
      const target = tables[state.playthrough].records;
      target.push(record);
      state.selected = target.length - 1;
      render();
    }, new Set(records.map(({ id }) => id))), split);
    renderList();
    renderDetails();
  }

  function renderTravel() {
    const travel = state.draft.travel;
    const list = node("div", "", "campaign-list");
    const options = new Set([...travel.stations, travel.station].filter(Boolean));
    const location = node("select", "", "input");
    location.add(new Option("None", travel.station === "None" ? "None" : ""));
    options.delete("None");
    for (const asset of options) location.add(new Option(title("travel", asset), asset));
    location.value = travel.station;
    location.onchange = () => { travel.station = location.value; updateStatus(); };
    content.append(label("Current station", location),
      assetInput("travel", "Search stations", (id) => {
        travel.stations.push(id);
        render();
      }, new Set(travel.stations)),
      button("Add all known stations", () => {
        travel.stations = [...new Set([...travel.stations, ...Object.keys(state.catalog.travel)])];
        render();
      }),
      node("h3", `Visited stations · ${travel.stations.length}`), list);
    travel.stations.forEach((asset, index) => {
      const row = node("div", "", "campaign-row");
      row.append(button("Remove", () => { travel.stations.splice(index, 1); render(); }),
        node("span", title("travel", asset)));
      row.title = asset;
      list.append(row);
    });
  }

  function renderDetails() {
    const form = node("div", "", "form-grid");
    const classes = node("select", "", "input");
    const classNames = { [state.draft.class_path]: title("classes", state.draft.class_path), ...state.catalog.classes };
    for (const [id, name] of Object.entries(classNames)) classes.add(new Option(name, id));
    classes.value = state.draft.class_path;
    classes.onchange = () => { state.draft.class_path = classes.value; updateStatus(); };
    form.append(label("Vault Hunter", classes));
    for (const [key, text] of [["head", "Head number"], ["play_time", "Play time (seconds)"], ["save_slot", "Save slot number"]]) {
      form.append(label(text, field(state.draft[key], (value) => { state.draft[key] = value; }, "number", 0, 4294967295)));
    }
    content.append(form, node("p", "Check your skills after changing Vault Hunter. The game uses the save slot number when it writes the save.", "muted tiny"));
    const controls = node("div", "", "campaign-filter");
    const panel = node("section", "", "ws-card");
    panel.append(node("h3", "Copy sections between saves", "ws-card-title"),
      node("p", "Pick only the parts you want to replace. Skills need the same Vault Hunter. Items, money and the character's name stay separate.", "muted tiny"));
    const choices = node("div", "", "ws-card-actions");
    const names = {missions:"Missions",travel:"Fast travel",echoes:"ECHO logs",skills:"Skills",ammo:"Ammo",challenges:"Challenges"};
    const selected = new Set();
    for (const [key, text] of Object.entries(names)) {
      const check = node("input");
      check.type = "checkbox";
      check.disabled = state.draft[key] == null || (key==="challenges" && !Object.keys(state.draft[key]).length);
      check.checked = !check.disabled && ["missions","travel","echoes"].includes(key);
      if (check.checked) selected.add(key);
      check.onchange = ()=>check.checked ? selected.add(key) : selected.delete(key);
      const row = node("label","","locker-check-row");
      row.append(check,document.createTextNode(text));
      choices.append(row);
    }
    const merge=node("input");
    merge.type="checkbox";
    const mergeRow=node("label","","locker-check-row");
    mergeRow.append(merge," Merge missing missions, stations and ECHO logs only");
    panel.append(choices,mergeRow);
    controls.append(button("Export selected…", async () => {
      try {
        if (!selected.size) throw new Error("Choose at least one section.");
        const record = {format:"vault-save-studio-bl1-campaign",class_path:state.draft.class_path};
        for (const key of selected) record[key] = state.draft[key];
        const picked = await api("/api/dialog/save", { body: { title: "Export BL1 sections", ext: ".json", patterns: [["Campaign file", "*.json"]] } });
        if (!picked.path) return;
        if (!picked.path.toLowerCase().endsWith(".json")) throw new Error("Choose a file name ending in .json for the export.");
        await api("/api/io/write", { body: { path: picked.path, text:JSON.stringify(record,null,2) } });
        controls.lastChild.textContent = "Exported "+selected.size+" sections.";
      } catch (error) { onError(error); }
    }), button("Import from save or file…", async () => {
      try {
        const path = state.path, draft = state.draft;
        if (!selected.size) throw new Error("Choose at least one section.");
        if (selected.has("skills") && draft.class_path!==state.original.class_path)
          throw new Error("Apply your Vault Hunter change before importing skills.");
        const picked = await api("/api/dialog/open", { body: { title: "Import BL1 sections", patterns: [["Campaign file or character", "*.json;*.sav;*.bak"]] } });
        if (!picked.path) return;
        const body = {path, revision:draft.revision, sections:[...selected],merge:merge.checked};
        if(body.merge && body.sections.some(k=>!["missions","travel","echoes"].includes(k)))
          throw Error("Deselect skills, ammo and challenges to merge progress.");
        if(body.merge && body.sections.some(k=>JSON.stringify(draft[k])!==JSON.stringify(state.original[k])))
          throw Error("Apply your other campaign changes before merging these sections.");
        if (picked.path.toLowerCase().endsWith(".json")) {
          const file = await api("/api/io/read", { body: { path: picked.path } });
          body.record = JSON.parse(file.text.replace(/^\uFEFF/,""));
        } else body.source = picked.path;
        const preview = await api("/api/bl1/campaign_preview",{body});
        if (draft!==state.draft || path!==getPath()) return;
        const lines = Object.entries(preview.counts).map(([key,[before,after]])=>names[key]+" · "+before+" → "+after);
        if (preview.skipped.length) lines.push("Unavailable · "+preview.skipped.map(k=>names[k]).join(", "));
        if(body.merge){
          if(!await confirm("Add what's missing?",lines.join("\n")+"\nExisting progress, tracking and location stay unchanged."))return;
        }else if (!await confirm("Replace the selected sections?",lines.join("\n")+"\nThis replaces changes you haven't applied yet in those sections. Choose Apply campaign edits to keep the result.")) return;
        if (draft!==state.draft || path!==getPath()) return;
        Object.assign(draft,preview.changes);
        state.selected = state.playthrough = 0;
        render();
      } catch (error) { onError(error); }
    }),node("span","","muted tiny"));
    panel.append(controls);
    const inspector = node("details", "", "profile-options");
    const metadata = node("p", "", "muted tiny mono");
    const hex = node("pre", "", "meta-box");
    let offset = 0;
    const previous = button("Previous page", () => show(offset - 1024));
    const next = button("Next page", () => show(offset + 1024));
    const paging = node("div", "", "campaign-row");
    paging.append(previous, next);
    inspector.append(node("summary", "Hex viewer"), metadata, paging, hex);
    async function show(position) {
      try {
        const path = state.path;
        const query = new URLSearchParams({ path, offset: position });
        const data = await api(`/api/bl1/save_details?${query}`);
        if (state.path !== path) return;
        offset = data.offset;
        metadata.textContent = `Save version ${data.version} · revision ${data.revision} · ${data.endian} · ${data.size.toLocaleString()} bytes · SHA-256 ${data.sha256}`;
        const bytes = data.hex.match(/.{1,32}/g) || [];
        hex.textContent = bytes.map((line, index) =>
          `${(data.offset + index * 16).toString(16).padStart(8, "0")}  ${line.match(/../g).join(" ")}`).join("\n");
        previous.disabled = offset === 0;
        next.disabled = offset + 1024 >= data.size;
      } catch (error) { onError(error); }
    }
    inspector.ontoggle = () => { if (inspector.open && !hex.textContent) show(0); };
    content.append(panel, inspector);
  }

  function hunterMod() {
    const hunter=state.catalog.classes[state.original.class_path];
    const pools=state.catalog.passives;
    if(!pools?.[hunter]) return;
    const panel=node("section","","ws-card");
    const grid=node("div","","form-grid");
    const remove=node("select","","input"), add=node("select","","input");
    const summary=node("p"), message=node("p","","muted");
    for(const [owner,ids] of Object.entries(pools)){
      for(const id of ids){
        const native=owner===hunter;
        const option=new Option((native?"":owner+" · ")+title("skills",id),id);
        (native?remove:add).add(option);
      }
    }
    const checks={Hardened:"maximum health",Endowed:"explosive damage",Diva:"shield capacity",
      Quicksilver:"fire rate",Focus:"accuracy",Deadly:"critical damage",Fitness:"maximum health",Impact:"bullet damage"};
    const refresh=()=>{
      const skill=add.value.split(".").pop();
      summary.textContent=hunter+" keeps their own look and action skill. "+title("skills",remove.value)+" leaves the tree. Spend a point in "+title("skills",add.value)+" and compare "+checks[skill]+" before and after reload. Class mod bonuses stay unchanged.";
      message.textContent="";
    };
    remove.onchange=add.onchange=refresh;
    refresh();
    grid.append(label("Replace on "+hunter,remove),label("Borrow passive",add));
    const save=button("Export hybrid mod",async()=>{
      save.disabled=true;
      try{
        const picked=await api("/api/dialog/save",{body:{title:"Export Borderlands 1 mod",ext:".zip",patterns:[["Borderlands 1 mod","*.zip"]]}});
        if(!picked.path)return;
        const res=await api("/api/bl1/hunter_mod",{body:{path:picked.path,hunter,remove:remove.value,add:add.value}});
        if(!res.ok)throw Error(res.error);
        message.textContent="Exported "+res.name+". Extract ScooterHybrid into sdk_mods. Enable one build before loading. Disable and restart to restore the tree.";
      }catch(e){message.textContent=e.message;}finally{save.disabled=false;}
    },"btn cyan");
    panel.append(node("h3","Cross-hunter passive · "+hunter),node("p","Experimental mod for solo play on PC. It needs the Python SDK mod loader. It changes the skill tree for every "+hunter+" while it is on. Use a spare character with unspent points and no other skill tree mods. Your saves are not changed.","muted"),grid,summary,save,message);
    content.append(panel);
  }

  function renderPools(group) {
    if(group==="skills") hunterMod();
    const skill = group === "skills";
    const rows = state.draft[group];
    const search = node("input", "", "input");
    search.type = "search";
    search.placeholder = skill ? "Filter skills" : "Filter ammo";
    search.setAttribute("aria-label", search.placeholder);
    const list = node("div", "", "locker-rows");
    function redraw() {
      list.replaceChildren();
      const query = search.value.trim().toLowerCase();
      rows.forEach((record, index) => {
        const name = title(group, record.id);
        if (query && !`${name} ${record.id}`.toLowerCase().includes(query)) return;
        const card = node("section", "", "profile-options");
        card.append(node("h3", name), node("p", "Game ID: " + record.id, "muted tiny mono"));
        const grid = node("div", "", "form-grid");
        const schema = skill ? [["level", "Rank"], ["xp", "Experience"], ["active", "In use"]]
          : [["pool", "Ammo type"], ["remaining", "Ammo remaining"], ["rank", "Upgrade level"]];
        for (const [key, text] of schema) {
          grid.append(label(text, field(record[key] ?? "", (value) => { record[key] = value; },
            key === "pool" ? "text" : "number", 0, 4294967295)));
        }
        card.append(grid, button("Remove", () => { rows.splice(index, 1); render(); }));
        list.append(card);
      });
      if (!list.childElementCount) list.append(node("p", "Nothing matches.", "muted"));
    }
    content.append(search, assetInput(group, skill ? "Search skills" : "Search ammo types", (id) => {
      rows.push(skill ? { id, level: 1, xp: 0, active: 1 }
        : { id, pool: state.catalog.ammo_pools[id] || "", remaining: 0, rank: 0 });
      render();
    }, new Set(rows.map(({ id }) => id))), list);
    search.oninput = redraw;
    redraw();
  }

  function renderChallenges() {
    const counters = state.draft.challenges;
    const known = state.catalog.challenges;
    const keys = Object.keys(counters).filter((id) => known[id]);
    if (!keys.length) {
      content.append(node("p", "No challenge progress was found in this save.", "muted"));
      return;
    }
    const row = node("div", "", "campaign-filter");
    const search = node("input", "", "input");
    search.type = "search";
    search.placeholder = "Find a challenge";
    search.setAttribute("aria-label", "Find a challenge");
    const list = node("div", "", "form-grid");
    const draw = () => {
      const query = search.value.trim().toLowerCase();
      list.replaceChildren();
      for (const id of keys) {
        const { name, max } = known[id];
        if (query && !name.toLowerCase().includes(query)) continue;
        const control = field(counters[id], (value) => { counters[id] = value; }, "number", 0, 2147483647);
        control.title = max == null ? name : `Tier 4 target ${max.toLocaleString()}`;
        list.append(label(name, control));
      }
    };
    const setAll = (target) => {
      for (const id of keys) {
        if (!target || known[id].max != null) counters[id] = target ? known[id].max : 0;
      }
      draw();
      updateStatus();
    };
    row.append(search, button("Reset all to zero", () => setAll(false)), button("Set tier 4 targets", () => setAll(true)));
    content.append(row, list);
    search.oninput = draw;
    draw();
  }

  function render() {
    content.replaceChildren();
    if (tabsRoot) {
      for (const tab of tabsRoot.querySelectorAll("[data-campaign]")) {
        const active = state.section === tab.dataset.campaign;
        tab.classList.toggle("cyan", active);
        tab.classList.toggle("ghost", !active);
        tab.setAttribute("aria-pressed", String(active));
      }
    }
    updateStatus();
    if (!state.draft) return;
    if (state.section === "travel") renderTravel();
    else if (state.section === "details") renderDetails();
    else if (state.section === "challenges") renderChallenges();
    else if (state.section === "skills" || state.section === "ammo") renderPools(state.section);
    else renderRecords(state.section);
  }

  if (tabsRoot) {
    tabsRoot.onclick = (event) => {
      const tab = event.target.closest("[data-campaign]");
      if (!tab) return;
      state.section = tab.dataset.campaign;
      state.selected = 0;
      render();
    };
  }

  applyButton.onclick = async () => {
    if (applyButton.disabled) return;
    state.applying = true;
    updateStatus();
    try {
      if (await apply(state.path, state.draft)) await load(true);
    } catch (error) {
      onError(error);
    } finally {
      state.applying = false;
      updateStatus();
    }
  };

  async function load(force = false) {
    const path = getPath();
    const request = ++state.request;
    if (state.path !== path || force) {
      state.path = path;
      state.draft = null;
      state.original = null;
      state.error = "";
      render();
    }
    if (!path) return;
    catalogPromise ||= api("/api/bl1/campaign_catalog").catch((error) => {
      catalogPromise = null;
      throw error;
    });
    const [{ ok, error, ...snapshot }, catalog] = await Promise.all([
      api(`/api/bl1/campaign?path=${encodeURIComponent(path)}`), catalogPromise,
    ]);
    if (request !== state.request || path !== getPath()) return;
    state.catalog = catalog;
    state.error = ok ? "" : error;
    if (!ok || state.original?.revision !== snapshot.revision) {
      state.original = ok ? snapshot : null;
      state.draft = ok ? structuredClone(snapshot) : null;
      state.selected = 0;
    }
    render();
  }

  return { load };
};
