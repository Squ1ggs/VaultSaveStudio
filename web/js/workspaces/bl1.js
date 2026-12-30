"use strict";

window.StudioWorkspaces = window.StudioWorkspaces || {};

window.StudioWorkspaces.bl1 = function createBl1Workspace(root, ctx) {
  const { el, btn, api, formatNum, renderGroupedFields, modalPrompt, confirmBox, PRESET_DEFS, buildWorkspaceFrame } = window.StudioAPI;

  const frame = buildWorkspaceFrame(root, {
    gameId: "bl1",
    title: "Borderlands & GOTY Enhanced",
    badge: "Classic & GOTY · Live stats · Locker",
    defaultTab: "character",
    tabs: [
      { id: "character", label: "Vault Hunter" },
      { id: "hybridSave", label: "Borrow Passives" },
      { id: "gear", label: "Gear" },
      { id: "locker", label: "Locker" },
      { id: "atlas", label: "World Atlas" },
      { id: "campaign", label: "Campaign" },
      { id: "studio", label: "Studio", title: "Character Transfer and XP Runs" },
      { id: "profile", label: "Profile" },
      { id: "tools", label: "Tools" },
    ],
    onTabChange(id) {
      if (id === "hybridSave") loadHybrid().catch(ctx.showError);
      if (id === "gear") currentPanel.load().catch(ctx.showError);
      if (id === "locker") loadLocker().catch(ctx.showError);
      if (id === "atlas") atlas.load().catch(ctx.showError);
      if (id === "campaign") bl1Campaign.load().catch(ctx.showError);
      if (id === "studio") studioPanel.load().catch(ctx.showError);
      if (id === "profile") profilePanel.load().catch(ctx.showError);
      if (id === "tools") { /* Saved packs live on Items. */ }
    },
  });

  // ── 1. Vault Hunter & Proficiencies ──────────────────────────────────
  const charPane = frame.panes.get("character");
  const heroKpis = el("div", "", "ws-kpi-grid");

  const charCard = el("div", "", "ws-card");
  charCard.append(el("h3", "Character Stats", "ws-card-title"));
  const charGrid = el("div", "", "form-grid");
  const fields = {
    set_name: makeField("Name", "text", { maxlength: 32 }),
    set_level: makeField("Level", "number", { min: 1, max: 69 }),
    set_skill_points: makeField("Skill Points", "number", { min: 0, max: 2147483647 }),
    set_money: makeField("Cash", "number", { min: 0, max: 2147483647 }),
  };
  for (const f of Object.values(fields)) charGrid.append(f.label);

  const progHost = el("div", "", "ws-stack-sm");
  const applyCharBtn = btn("Apply Vault Hunter & Proficiency edits", applyCharacter, "cyan");
  const charActions = el("div", "", "ws-card-actions");
  charActions.append(applyCharBtn);
  charCard.append(charGrid, progHost, charActions);

  const presetCard = el("div", "", "ws-card");
  presetCard.append(el("h3", "Quick Presets & Unlocks", "ws-card-title"));
  const lvRow = el("div", "", "level-row");
  const lvSlider = el("input", "", "", { type: "range", min: 1, max: 69, value: 69 });
  const lvVal = el("span", "69", "mono");
  lvSlider.oninput = () => { lvVal.textContent = lvSlider.value; };
  const lvBtn = btn("Set Level", () => ctx.applySimple({ set_level: Number(lvSlider.value) }), "cyan");
  lvRow.append(el("label", "Quick Level"), lvSlider, lvVal, lvBtn);

  const presetGrid = el("div", "", "chip-grid");
  const BL1_PRESETS = [
    "max_money", "max_skills", "max_backpack",
    "unlock_pt2_bl1", "unlock_slots_bl1", "items_to_level",
  ];
  for (const key of BL1_PRESETS) {
    const def = window.StudioAPI.characterPreset("bl1",key);
    if (!def) continue;
    presetGrid.append(btn(def[0], () => ctx.applySimple(def[1], {label:def[0]}), "ghost chip"));
  }
  presetCard.append(lvRow, presetGrid);

  const charRaw = el("details", "", "raw-details");
  const charRawGrid = el("div", "", "form-grid");
  const charRawPre = el("pre", "", "meta-box");
  const applyRawBtn = btn("Apply changes", async () => {
    const raw_fields = {};
    for (const input of charRawGrid.querySelectorAll("input")) {
      if (input.value === input.dataset.original) continue;
      if (!input.reportValidity()) return;
      raw_fields[input.name] = Number(input.value);
    }
    if (!Object.keys(raw_fields).length) {
      await modalPrompt("Nothing to apply", "Change at least one field first.", "", { input: false });
      return;
    }
    await ctx.applySimple({ raw_fields });
  }, "cyan");
  charRaw.append(el("summary", "All saved numbers"), el("p", "These are the same values as the character form above.", "muted tiny"), charRawGrid, applyRawBtn, charRawPre);
  const fileTools = el("div","","ws-card-actions");
  const start = btn("New Enhanced character…",()=>characterCopy("create").catch(ctx.showError));
  const classic = btn("New Classic character…",()=>characterCopy("create","classic").catch(ctx.showError));
  const repair = btn("Repair damaged save…",()=>characterCopy("recover").catch(ctx.showError));
  const duplicate = btn("Duplicate open character",()=>characterCopy("duplicate").catch(ctx.showError));
  fileTools.append(classic,start,duplicate,repair);
  charPane.append(fileTools,heroKpis, charCard, presetCard, charRaw);

  async function characterCopy(action,edition="enhanced") {
    if (ctx.state.busy) return;
    const body = {action};
    let warning="";
    if (action === "create") {
      const catalog = await api("/api/bl1/campaign_catalog");
      body.edition=edition;
      body.hunter = await modalPrompt("New PC character · "+(edition==="classic"?"Classic":"GOTY Enhanced"),
        edition==="classic" ? "Choose a level-one Vault Hunter. Finish the opening sequence in game before you save and quit." : "Choose a level-one Vault Hunter. Finish the opening sequence in game before you save and quit.", "",
        {options:Object.entries(catalog.classes).map(([value,label])=>({value,label}))});
      if (!body.hunter) return;
      body.name = (await modalPrompt("Character name","Use 1–32 characters.",catalog.classes[body.hunter]))?.trim();
      if (!body.name) return;
      const kit = await modalPrompt("Starting gear","Choose how this character starts.","starter",
        {options:[{value:"starter",label:"Starter machine gun and 108 rounds"},{value:"empty",label:"Empty backpack"}]});
      if (!kit) return;
      body.starter = kit==="starter";
    } else if (action === "duplicate") {
      if (!ctx.state.ready || ctx.state.kind !== "character" || ctx.state.game !== "bl1") {
        await modalPrompt("Open a character", "Open a Borderlands 1 character first.", "", {input:false});
        return;
      }
      body.source = ctx.state.working || ctx.state.source;
      if (!body.source) throw new Error("Open a character before duplicating it.");
      warning = "This copies the open character, including its current edits, to a new save slot.\n\n";
    } else {
      const file = await api("/api/dialog/open",{body:{title:"Choose a damaged character save",
        patterns:[["Character or backup","*.sav;*.bak"],["All files","*.*"]]}});
      if (!file.path) return;
      body.source = file.path;
      const mode=await modalPrompt("Repair a damaged save",
        "Looks for damage that can be repaired. If part of the save is missing, you need a backup of the same character.",
        "scan",{options:[{value:"scan",label:"Check this file only"},{value:"backup",label:"Compare with a good backup"}]});
      if (!mode) return;
      if (mode==="backup") {
        const backup=await api("/api/dialog/open",{body:{title:"Choose a matching backup",patterns:[["Backup or save","*.bak;*.sav"],["All files","*.*"]]}});
        if (!backup.path) return;
        body.backup=backup.path;
      }
      const report=await api("/api/bl1/recovery_preview",{body});
      if (!report.ok) throw new Error(report.error || "This save can't be repaired.");
      body.revision=report.revision;
      warning=[report.name+" · Lv "+report.level+" · "+report.edition,
        report.backpack+" backpack items · "+report.bank+" bank items",
        ...report.repairs.map(line=>"• "+line),
        report.endian===">"?"This stays in console format. You still need your console save tool to put it back on the console.":"",
        ""].join("\n")+"\n";
    }
    if (!await confirmBox("Save a separate character?",warning+
        "Use an unused name such as Save0005.sav. The number becomes the save slot. Existing files are never replaced.")) return;
    const picked = await api("/api/dialog/save",{body:{title:"New file · Save0001.sav to Save9999.sav",
      ext:".sav",patterns:[["Character save","*.sav"]]}});
    if (!picked.path || ctx.state.game!=="bl1") return;
    if (action === "duplicate" && body.source !== (ctx.state.working || ctx.state.source))
      throw new Error("The open character changed. Start duplication again.");
    const created = await api("/api/bl1/character_copy",{body:{...body,destination:picked.path}});
    if (created.ok) await ctx.openCreatedCharacter("bl1",created);
    else await modalPrompt("Could not save character",created.error || "Choose a different slot and try again.","",{input:false});
  }

  const hybridHost=frame.panes.get("hybridSave");
  let hybridRequest=0;
  async function loadHybrid(){
    const token=++hybridRequest;
    const current=()=>ctx.state.ready && ctx.state.kind==="character" && ctx.state.game==="bl1" &&
      (ctx.state.working || ctx.state.source);
    const source=current();
    hybridHost.replaceChildren(el("p",source?"Reading skills…":"Open a Borderlands 1 PC character to use this.","muted"));
    if(!source)return;
    const [model,catalog]=await Promise.all([
      api("/api/bl1/campaign?path="+encodeURIComponent(source)),api("/api/bl1/campaign_catalog")
    ]);
    if(source!==current() || token!==hybridRequest)return;
    const owner=Object.entries(catalog.classes).find(([path])=>path.toLowerCase()===model.class_path?.toLowerCase())?.[1];
    if(!model.ok || !owner){
      hybridHost.replaceChildren(el("p",model.error || "Unable to identify the Vault Hunter."));
      return;
    }
    const panel=el("section","","ws-card"),grid=el("div","","form-grid");
    const summary=el("p","","muted"),status=el("p","","muted",{role:"status"});
    const inputs=new Map(), existing=new Set(model.skills.map(row=>row.id.toLowerCase()));
    const selected=()=>Object.fromEntries([...inputs].filter(([,input])=>+input.value>0).map(([id,input])=>[id,+input.value]));
    const save=btn("Save new character as…",async()=>{
      const passives=selected();
      save.disabled=true;
      try{
        const file=await api("/api/dialog/save",{body:{title:"Choose a new character slot, e.g. Save0042.sav",ext:".sav",patterns:[["PC character","*.sav"]]}});
        if(!file.path)return;
        if(source!==current() || token!==hybridRequest)throw Error("The open character changed. Open Borrow Passives again.");
        const result=await api("/api/bl1/character_copy",{body:{action:"hybrid",source,destination:file.path,revision:model.revision,passives}});
        if(!result.ok)throw Error(result.error);
        status.textContent="Created "+result.path+". The original is still open.";
        status.append(btn("Open new character",()=>ctx.openCreatedCharacter("bl1",result).catch(ctx.showError)));
      }catch(e){status.textContent=e.message;}
      finally{save.disabled=!Object.keys(selected()).length;}
    },"cyan");
    function preview(){
      const choices=Object.entries(selected()).map(([id,n])=>catalog.skills[id]+" "+n+"/5");
      save.disabled=!choices.length;
      summary.textContent=choices.length ? owner+" + "+choices.join(" · ") : "Choose a rank for one or more passives.";
      status.replaceChildren();
    }
    for(const [hunter,skills] of Object.entries(catalog.passives)){
      if(hunter===owner)continue;
      const group=el("section","","ws-card");
      group.append(el("h3",hunter));
      for(const id of skills){
        const name=catalog.skills[id],label=el("label",name);
        const select=el("select","","input",{"aria-label":hunter+" "+name});
        select.add(new Option("Off","0"));
        for(let n=1;n<=5;n++)select.add(new Option("Rank "+n,n));
        if(existing.has(id.toLowerCase())){
          select.replaceChildren(new Option("Already in save","0"));select.disabled=true;
        }
        select.onchange=preview;
        inputs.set(id,select);label.append(select);group.append(label);
      }
      grid.append(group);
    }
    panel.append(el("h2",owner+" · Experimental skills"),el("p","Create a separate PC save from slot "+model.save_slot+". Keeps your hunter, appearance, own skills, points and gear. Add gear in Items first to include it here."),
      el("p","Experimental · The game may ignore or remove skills from another Vault Hunter. This does not add a second action skill or change class mod bonuses.","muted"),
      grid,summary,save,el("p","Use an unused file name such as Save0042.sav. You don't need a mod.","muted tiny"),status);
    hybridHost.replaceChildren(panel);preview();
  }

  function makeField(labelText, type, attrs = {}) {
    const label = el("label", labelText);
    const input = el("input", "", "input", { type, ...attrs });
    label.append(input);
    return { label, input };
  }

  async function applyCharacter() {
    const actions = {};
    for (const [key, { input }] of Object.entries(fields)) {
      if (input.value === input.dataset.original) continue;
      if (!input.value.trim() || !input.reportValidity()) return;
      actions[key] = key === "set_name" ? input.value.trim() : Number(input.value);
    }
    const changedProg = [...progHost.querySelectorAll("input")].filter((i) => i.value !== i.dataset.original);
    if (changedProg.length) {
      if (!changedProg.every((i) => i.reportValidity())) return;
      const group = {};
      for (const inp of changedProg) {
        const target = inp.name.startsWith("set_") ? actions : group;
        target[inp.name] = Number(inp.value);
      }
      if (Object.keys(group).length) actions.bl1_progression = group;
    }
    if (!Object.keys(actions).length) {
      await modalPrompt("Nothing to apply", "Change at least one character or proficiency field first.", "", { input: false });
      return;
    }
    await ctx.applySimple(actions);
  }

  function renderCharacter() {
    const sum = ctx.state.summary || {};
    const ready = ctx.state.ready && ctx.state.kind === "character";
    heroKpis.replaceChildren();
    const kpis = [
      ["Vault Hunter", sum.name || "—"],
      ["Class", sum.character_class || sum.class_name || sum.class || "—"],
      ["Edition", sum.enhanced ? "GOTY Enhanced" : ready ? "Classic" : "—"],
      ["Level", sum.level ?? "—"],
      ["Cash", formatNum(sum.money ?? sum.cash)],
      ["Skill Points", formatNum(sum.skill_points)],
    ];
    for (const [k, v] of kpis) {
      const box = el("div", "", "ws-kpi");
      box.append(el("span", k, "muted tiny"), el("strong", v));
      heroKpis.append(box);
    }

    const vals = {
      set_name: sum.name ?? "",
      set_level: sum.level ?? "",
      set_skill_points: sum.skill_points ?? "",
      set_money: sum.money ?? sum.cash ?? "",
    };
    for (const [k, { input }] of Object.entries(fields)) {
      input.value = vals[k];
      input.dataset.original = String(vals[k]);
      input.disabled = !ready;
    }
    renderGroupedFields(progHost, sum.bl1_progression || []);
    applyCharBtn.disabled = !ready;
    lvBtn.disabled = !ready;
    for (const b of presetGrid.querySelectorAll("button")) b.disabled = !ready;
    if (sum.level) { lvSlider.value = Math.min(69, sum.level); lvVal.textContent = lvSlider.value; }
    charRawGrid.replaceChildren();
    for (const row of sum.raw_fields || []) {
      if (!row.writable || row.value == null) {
        charRawGrid.append(el("p", `${row.label || row.field}: ${row.value ?? "—"}`, "muted tiny"));
        continue;
      }
      const label = el("label", row.label || row.field);
      const input = el("input", "", "input", { type: "number", name: row.field, min: 0, max: 2147483647 });
      input.value = row.value;
      input.dataset.original = String(row.value);
      input.disabled = !ready;
      label.append(input);
      charRawGrid.append(label);
    }
    applyRawBtn.disabled = !ready;
    charRawPre.textContent = JSON.stringify(sum, null, 2);
  }

  // ── 2. Gear & Live Stat Card ─────────────────────────────────────────
  const gearPane = frame.panes.get("gear");
  const gearNav = el("div","","ws-subnav");
  const inventoryHost = el("div","","ws-subpane on");
  const loadoutHost = el("div","","ws-subpane");
  const shelfHost = el("div","","ws-subpane");
  const starterHost = el("div","","ws-subpane");
  gearPane.append(gearNav,inventoryHost,loadoutHost,shelfHost,starterHost);
  const loadouts = window.StudioUI.createLoadoutsPanel(loadoutHost,ctx,"bl1");
  const shelf = window.StudioUI.createVaultShelfPanel(shelfHost,ctx,"bl1");
  const gearBench = window.StudioUI.createGearWorkbench(inventoryHost, ctx, {
    hasVaultShelf:true,
    onPinShelf:item=>shelf.pinCode(item).catch(ctx.showError),
    game: "bl1",
    codeColLabel: "WillowTree",
    favoriteLabel: "Lock gear",
    copyLabel: "Copy WillowTree text",
    note: "Add gear or Create gear builds a weapon or item from parts. Import item codes adds WillowTree text. Move gear between Backpack, DLC Backpack and Bank, or keep favourites in your Locker.",
    hasBl1Build: true,
    hasBl1Locker: true,
    onAddGear: () => addBl1Gear(),
    hasBankCapacity: true,
    onStoreLocker: async (item) => {
      const name = await modalPrompt("Store in Locker", "Name for this Locker entry:", item.name || item.type_name || "Gear");
      if (!name || !name.trim()) return;
      const res = await api("/api/bl1/locker", {
        body: { action: "add", entries:[{name:name.trim(),code:item.code || item.serial}] },
      });
      if (res.ok) {
        ctx.status(`Stored "${name.trim()}" in your Locker`);
      } else {
        await modalPrompt("Locker", res.error || "Could not store item.", "", { input: false });
      }
    },
  });

  // ── 3. Standalone BL1 Gear Locker ────────────────────────────────────
  let currentPanel = gearBench;
  const views = [
    ["Inventory & part editor",inventoryHost,gearBench],
    ["Named Loadouts",loadoutHost,loadouts],
    ["My shelf",shelfHost,shelf],
    ["Saved packs",starterHost,null],
  ];
  for (const [label,host,panel] of views) {
    const button = btn(label,()=>{
      currentPanel = panel || starterPanel;
      for (const [,pane] of views) pane.classList.toggle("on",pane===host);
      for (const tab of gearNav.children) {
        tab.className = tab===button ? "btn cyan" : "btn ghost";
        tab.setAttribute("aria-pressed",String(tab===button));
      }
      (panel || starterPanel).load().catch(ctx.showError);
    },panel===currentPanel?"cyan":"ghost");
    button.title = label === "Saved packs" ? "Add gear from saved packs or from your other saves" : label === "My shelf" ? "Reuse gear saved on this PC" : label;
    button.setAttribute("aria-pressed",String(panel===currentPanel));
    gearNav.append(button);
  }

  const lockerPane = frame.panes.get("locker");
  const lockerBar = el("div", "", "campaign-toolbar");
  const lockerSearch = el("input", "", "input", { type: "search", placeholder: "Filter locker by name, notes, or parts…" });
  const lockerBtns = el("div", "", "bag-tabs");
  const btnLockerImport = btn("Import a locker file…", ()=>importLocker().catch(ctx.showError), "ghost");
  const btnLockerExport = btn("Export selected (.wtl)…", ()=>exportLocker().catch(ctx.showError), "ghost");
  const btnLockerAddSave = btn("Add selected to save", ()=>addLockerToSave().catch(ctx.showError), "cyan");
  lockerBtns.append(btnLockerImport, btnLockerExport, btnLockerAddSave);
  lockerBar.append(lockerSearch, lockerBtns);
  const lockerStatus = el("p", "", "muted tiny", { role: "status" });
  const lockerRows = el("div", "", "locker-rows");
  lockerPane.append(lockerBar, lockerStatus, lockerRows);

  let lockerEntries = [];
  const lockerChecked = new Set();
  lockerSearch.addEventListener("input", renderLocker);

  async function loadLocker() {
    const res = await api("/api/bl1/locker");
    lockerEntries = res.entries || [];
    for (const id of lockerChecked) if (!lockerEntries.some(e=>e.id===id)) lockerChecked.delete(id);
    renderLocker();
  }

  function renderLocker() {
    const q = lockerSearch.value.trim().toLowerCase();
    const vis = lockerEntries.filter((e) => !q || [e.name, e.notes, e.gear_text, e.kind, e.code].filter(Boolean).join(" ").toLowerCase().includes(q));
    lockerStatus.textContent = `${vis.length} locker item(s) · ${lockerChecked.size} selected`;
    btnLockerAddSave.disabled = !ctx.state.ready || ctx.state.kind!=="character" || !lockerChecked.size;
    btnLockerExport.disabled = !lockerChecked.size;
    lockerRows.replaceChildren();
    if (!vis.length) {
      lockerRows.append(el("p", q ? "No matches. Clear the search to see all gear." : "Your Borderlands 1 Locker is empty. Store items from Gear or import a WillowTree locker file.", "muted tiny"));
      return;
    }
    for (const entry of vis) {
      const card = el("div", "", "ws-card locker-card");
      const head = el("div", "", "ws-card-head");
      const left = el("label", "", "locker-check-row");
      const chk = el("input", "", "", { type: "checkbox" });
      chk.checked = lockerChecked.has(entry.id);
      chk.onchange = () => {
        if (chk.checked) lockerChecked.add(entry.id);
        else lockerChecked.delete(entry.id);
        renderLocker();
      };
      left.append(chk, el("strong", entry.name || "Unnamed gear"));
      head.append(left, el("span", entry.rating ? `★ ${entry.rating}/5` : "", "muted tiny"));
      if (entry.notes) card.append(head, el("p", entry.notes, "muted tiny"));
      else card.append(head);
      const actions = el("div", "", "ws-card-actions");
      actions.append(
        btn("Edit name, rating & notes",()=>editLocker(entry).catch(ctx.showError)),
        btn("Copy WillowTree text",async()=>{
          try {
            await navigator.clipboard.writeText(entry.gear_text);
            ctx.status("Copied WillowTree text");
          } catch (err) { ctx.showError(err); }
        }),
        btn("Delete", async () => {
          if (!(await confirmBox("Delete locker item?", `Remove "${entry.name}" from Locker?`))) return;
          const res = await api("/api/bl1/locker", { body: { action: "remove", ids:[entry.id] } });
          if (res.ok) {
            lockerChecked.delete(entry.id);
            await loadLocker();
          }
        }, "pink")
      );
      card.append(actions);
      lockerRows.append(card);
    }
  }

  async function editLocker(entry) {
    const name = await modalPrompt("Locker entry","Name",entry.name);
    if (!name?.trim()) return;
    const rating = await modalPrompt("Rating","Choose a rating",String(entry.rating||0),
      {options:[0,1,2,3,4,5].map(n=>({value:String(n),label:n?"★".repeat(n):"Unrated"}))});
    if (rating==null) return;
    const notes = await modalPrompt("Notes","Describe the build or where it dropped.",entry.notes||"",{multiline:true});
    if (notes==null) return;
    await api("/api/bl1/locker",{body:{action:"update",id:entry.id,fields:{name:name.trim(),rating:Number(rating),notes}}});
    await loadLocker();
  }

  async function importLocker() {
    const picked = await api("/api/dialog/open", {
      body: { title: "Import WillowTree Locker", patterns: [["Locker file or text", "*.wtl;*.txt;*.xml"], ["All", "*.*"]] },
    });
    if (!picked.path) return;
    const file = await api("/api/io/read", { body: { path: picked.path } });
    if (!file.ok) return;
    const res = await api("/api/bl1/locker", { body: { action: "import_wtl", text: file.text } });
    if (res.ok) {
      await loadLocker();
      ctx.status("Imported into your Locker · "+res.skipped+" skipped");
    } else {
      await modalPrompt("Import failed", res.error || "Could not import locker file.", "", { input: false });
    }
  }

  async function exportLocker() {
    if (!lockerChecked.size) return;
    const picked = await api("/api/dialog/save", {
      body: { title: "Export WillowTree Locker", ext: ".wtl", patterns: [["WillowTree Locker", "*.wtl"], ["Text", "*.txt"]] },
    });
    if (!picked.path) return;
    const res = await api("/api/bl1/locker_export", { body: { ids: [...lockerChecked] } });
    if (!res.ok) return;
    await api("/api/io/write", { body: { path: picked.path, text: res.text } });
    ctx.status(`Exported ${lockerChecked.size} locker items`);
  }

  async function addLockerToSave() {
    const chosen = lockerEntries.filter((e) => lockerChecked.has(e.id));
    const codes = chosen.map((e) => e.code).filter(Boolean);
    if (!codes.length) return;
    const bags = ctx.state.bags.filter(b=>["bank","backpack"].includes(b));
    const bag = bags.length>1 ? await modalPrompt("Add Locker gear","Choose a destination",bags.includes(ctx.state.bag)?ctx.state.bag:bags[0],
      {options:bags.map(value=>({value,label:window.StudioAPI.bagLabel(value)}))}) : bags[0];
    if (!bag) return;
    if (!(await confirmBox(
      "Add gear to this character?",
      `Add ${codes.length} Locker item(s) to ${bag}? You can Undo in Review.`
    ))) return;
    const res = await ctx.applyItems({ bag, import_items: codes.map(code=>({code,bag})) });
    if (res?.ok) {
      lockerChecked.clear();
      renderLocker();
      ctx.pushStage?.(`Added ${codes.length} Locker item(s) to ${bag}`);
      lockerStatus.textContent = `Added ${codes.length} Locker item(s) to ${bag}. Install when ready.`;
    }
  }

  // ── 4. Campaign & WSG Tools ──────────────────────────────────────────
  const atlas = window.StudioUI.createWorldAtlas(frame.panes.get("atlas"), ctx, { game: "bl1" });

  const campPane = frame.panes.get("campaign");
  const campBar = el("div", "", "campaign-toolbar");
  const campTabs = el("nav", "", "bag-tabs", { "aria-label": "Campaign sections" });
  for (const [sec, lbl] of [
    ["missions", "Missions"],
    ["travel", "Fast Travel"],
    ["echoes", "ECHO Logs"],
    ["challenges", "Challenges"],
    ["skills", "Skills"],
    ["ammo", "Ammo"],
    ["details", "Save Details"],
  ]) {
    campTabs.append(el("button", lbl, "btn ghost", { type: "button", "data-campaign": sec }));
  }
  const campRight = el("div", "", "bag-tabs");
  const btnRestore = btn("Load a backup…", () => ctx.restoreBl1Backup().catch(ctx.showError), "ghost");
  const campApply = btn("Apply campaign edits", null, "cyan", { disabled: true });
  campRight.append(btnRestore, campApply);
  campBar.append(campTabs, campRight);
  const campStatus = el("p", "", "muted tiny", { role: "status" });
  const campHost = el("div");
  campPane.append(campBar, campStatus, campHost);

  const bl1Campaign = window.createBl1Campaign({
    api,
    confirm: confirmBox,
    content: campHost,
    notice: campStatus,
    applyButton: campApply,
    tabs: campTabs,
    canEdit: () => ctx.state.game === "bl1" && ctx.state.kind === "character" && ctx.state.ready,
    getPath: () => (ctx.state.game === "bl1" && ctx.state.kind === "character" && ctx.state.ready
      ? (ctx.state.working || ctx.state.source) : ""),
    onError: ctx.showError,
    apply: (path, changes) => ctx.runWrite(async () => {
      if (ctx.state.game !== "bl1" || path !== (ctx.state.working || ctx.state.source)) return false;
      const working = await ctx.ensureWorking();
      if (!working) return false;
      const res = await api("/api/bl1/campaign", { body: { path: working, changes } });
      if (!res.ok) {
        await modalPrompt("Campaign edits were not applied", res.error, "", { input: false });
        return false;
      }
      ctx.recordChanges(res);
      await ctx.refreshInspect(working);
      ctx.status("Campaign edits applied");
      return true;
    }),
  });

  // ── 5. Character Transfer & XP Runs ──────────────────────────────────────
  const studioPanel = window.StudioUI.mountStudioWorkflows(frame.panes.get("studio"), ctx, { game: "bl1" });

  // ── 6. Profile & Colors ──────────────────────────────────────────────
  const profilePanel = window.StudioUI.createProfilePanel(frame.panes.get("profile"), ctx, {
    game: "bl1",
    title: "GOTY Enhanced Profile & Character Colors",
    lede: "Change GOTY Enhanced profile settings or your character colours. Golden Keys are not changed.",
  });

  const toolsPane = frame.panes.get("tools");
  const playbookHost = el("div");
  const convertHost=el("div");
  toolsPane.append(convertHost, playbookHost);
  window.StudioUI.createConvertWizard(convertHost,ctx,{
    game:"bl1",title:"Convert a Classic character",
    lede:"Convert a Classic save between PC and console, or from Classic to GOTY Enhanced. You get a new file and your original is not changed. To use it on a console, put it back with your console save tool.",
    patterns:[["Character save","*.sav;*.wsg"],["All files","*.*"]],
    modes:[["classic-to-enhanced","Classic → GOTY Enhanced"],["pc-to-big","PC → console"],["big-to-pc","Console → PC"]]
  });
  const starterPanel = window.StudioUI.createStarterLibraryPanel(starterHost, ctx, "bl1");
  async function addBl1Gear() {
    const choice = await modalPrompt("Add gear", "Create new gear, open the Locker, or add from Saved packs.", "create", {
      options: [
        { value: "create", label: "Create new gear" },
        { value: "locker", label: "Open Locker" },
        { value: "packs", label: "Open Saved packs" },
      ],
    });
    if (choice === "create") [...document.querySelectorAll("#ws-pane-bl1-gear button")].find((button) => button.textContent.trim() === "Create gear")?.click();
    else if (choice === "locker") document.getElementById("ws-tab-bl1-locker")?.click();
    else if (choice === "packs") {
      [...gearNav.children].find((tab) => tab.textContent.includes("Saved packs"))?.click();
    }
  }
  window.StudioUI.createPlatformPlaybooks(playbookHost, ctx);

  function syncHeader() {
    const sel = ctx.state.selected;
    frame.setEmptyGuide?.(!sel, ctx.state.working, ctx.state.dirty);
    frame.subEl.textContent = sel
      ? `${sel.label} · ${ctx.state.kind === "profile" ? "Account profile" : "Character save"} · ${ctx.state.working ? (ctx.state.dirty ? "Changes ready for review" : "Working copy") : "Open to edit"}`
      : "Select a Borderlands 1 save from the Save Library, then Open to edit.";
    btnRestore.disabled = !sel || !ctx.state.ready;
    btnRestore.title = btnRestore.disabled
      ? "Select a Borderlands 1 character save first"
      : "Load a backup file into this edit. You can Undo in Review.";
  }

  return {
    async createHunter(){
      const edition=await modalPrompt("New character","Choose your Borderlands edition.","enhanced",{options:[{value:"enhanced",label:"GOTY Enhanced"},{value:"classic",label:"Classic"}]});
      if(edition)await characterCopy("create",edition);
    },
    onUpdate() {
      syncHeader();
      renderCharacter();
    },
    async onSaveLoaded() {
      syncHeader();
      renderCharacter();
      if (ctx.state.kind === "profile" && frame.getTab() === "character") {
        frame.setTab("profile");
      }
      const tab = frame.getTab();
      if (tab === "hybridSave") await loadHybrid();
      else if (tab === "gear") await currentPanel.load();
      else if (tab === "locker") await loadLocker();
      else if (tab === "atlas") await atlas.load();
      else if (tab === "campaign") await bl1Campaign.load();
      else if (tab === "studio") await studioPanel.load();
      else if (tab === "profile") await profilePanel.load();
      else if (tab === "tools") { /* Saved packs live on Items. */ }
    },
    unmount() {
      root.replaceChildren();
    },
  };
};
