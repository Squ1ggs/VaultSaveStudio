"use strict";

window.StudioWorkspaces = window.StudioWorkspaces || {};

window.StudioWorkspaces.bl2 = function createBl2Workspace(root, ctx) {
  const { el, btn, api, formatNum, modalPrompt, confirmBox, PRESET_DEFS, buildWorkspaceFrame } = window.StudioAPI;

  const frame = buildWorkspaceFrame(root, {
    gameId: "bl2",
    title: "Borderlands 2",
    badge: "Overpower 10 · skill trees",
    defaultTab: "character",
    tabs: [
      { id: "character", label: "Vault Hunter" },
      { id: "hybrid", label: "Hybrid Save" },
      { id: "gear", label: "Gear" },
      { id: "skills", label: "Skill Trees" },
      { id: "atlas", label: "World Atlas" },
      { id: "campaign", label: "Campaign" },
      { id: "studio", label: "Studio", title: "Character Transfer and XP Runs" },
      { id: "profile", label: "Profile" },
      { id: "tools", label: "Tools" },
    ],
    onTabChange(id) {
      if (id === "hybrid") hybridPanel.load().catch(ctx.showError);
      if (id === "gear") { gearBench.load().catch(ctx.showError); loadouts.load().catch(ctx.showError); if (shelfHost.classList.contains("on")) shelfPanel.load().catch(ctx.showError); if (starterHost.classList.contains("on")) starterPanel.load().catch(ctx.showError); }
      if (id === "skills") skillTreeCtrl.load().catch(ctx.showError);
      if (id === "atlas") atlas.load().catch(ctx.showError);
      if (id === "campaign") campaignCtrl.load().catch(ctx.showError);
      if (id === "studio") studioPanel.load().catch(ctx.showError);
      if (id === "profile") profilePanel.load().catch(ctx.showError);
      if (id === "tools") { /* Saved packs live on Items. */ }
    },
  });

  // ── 1. Vault Hunter Tab ──────────────────────────────────────────────
  const charPane = frame.panes.get("character");
  const heroStats = el("div", "", "ws-kpi-grid");
  const charCard = el("div", "", "ws-card");
  charCard.append(
    el("h3", "Character Stats & Currencies", "ws-card-title"),
    el("p", "The normal Borderlands 2 level cap is 80. You can still write a level up to 99999.", "muted tiny"),
  );
  const charGrid = el("div", "", "form-grid");

  const fields = {
    set_name: makeField("Name", "text", { maxlength: 32 }),
    set_level: makeField("Level", "number", { min: 1, max: 99999 }),
    set_skill_points: makeField("Skill Points", "number", { min: 0, max: 2147483647 }),
    set_money: makeField("Cash", "number", { min: 0, max: 2147483647 }),
    set_eridium: makeField("Eridium", "number", { min: 0, max: 2147483647 }),
    set_seraph: makeField("Seraph Crystals", "number", { min: 0, max: 2147483647 }),
    set_torgue: makeField("Torgue Tokens", "number", { min: 0, max: 2147483647 }),
  };
  for (const f of Object.values(fields)) charGrid.append(f.label);
  const classLabel = el("label", "Class");
  const classSelect = el("select", "", "input", { "aria-label": "Vault Hunter class" });
  classLabel.append(classSelect);
  charGrid.append(classLabel);

  const applyCharBtn = btn("Apply Vault Hunter edits", applyCharacter, "cyan");
  const upgrades=el("details","","raw-details");
  const sduGrid=el("div","","form-grid");
  upgrades.append(el("summary","Black Market upgrades"),el("p",
    "Ammo goes from 0 to 7. Backpack and bank go from 0 to 9. Use Refill ammo to top up your ammo.","muted tiny"),sduGrid);
  charCard.append(charGrid, upgrades, el("div", "", "ws-card-actions"));
  charCard.lastChild.append(applyCharBtn);

  // Quick level slider + BL2 presets
  const presetCard = el("div", "", "ws-card");
  presetCard.append(el("h3", "Quick Presets & Unlocks", "ws-card-title"));
  const lvRow = el("div", "", "level-row");
  const lvSlider = el("input", "", "", { type: "range", min: 1, max: 80, value: 80 });
  const lvVal = el("span", "80", "mono");
  lvSlider.oninput = () => { lvVal.textContent = lvSlider.value; };
  const lvBtn = btn("Set Level", () => ctx.applySimple({ set_level: Number(lvSlider.value) }), "cyan");
  lvRow.append(el("label", "Quick Level"), lvSlider, lvVal, lvBtn);

  const presetGrid = el("div", "", "chip-grid");
  const BL2_PRESETS = [
    "max_money", "max_premium", "max_skills", "unlock_tvhm", "unlock_uvhm_bl2",
    "unlock_slots_bl2", "max_backpack", "max_bank_bl2",
    "max_ammo_bl2", "refill_ammo_bl2", "items_to_level", "dedupe_backpack",
  ];
  for (const key of BL2_PRESETS) {
    const def = window.StudioAPI.characterPreset("bl2",key);
    if (!def) continue;
    presetGrid.append(btn(def[0], () => ctx.applySimple(def[1], {label:def[0]}), "ghost chip"));
  }
  presetCard.append(lvRow, presetGrid);
  const vehicleUnlocks = el("div", "", "chip-grid");
  presetCard.append(el("p", "Vehicle unlocks add any missing vehicle type with its standard skins.", "muted tiny"), vehicleUnlocks);

  const opCard = el("div", "", "ws-card");
  opCard.append(el("h3", "Overpower Level", "ws-card-title"));
  opCard.append(el("p", "Borderlands 2 character Overpower level (0 = off, 1–10 = OP1–OP10).", "muted tiny"));
  const opRow = el("div", "", "level-row");
  const opSlider = el("input", "", "", { type: "range", min: 0, max: 10, value: 0 });
  const opVal = el("span", "OP0", "mono");
  opSlider.oninput = () => { opVal.textContent = opSlider.value === "0" ? "OP0 · off" : `OP${opSlider.value}`; };
  const opApply = btn("Apply Overpower", async () => {
    await ctx.applySimple({ set_overpower: Number(opSlider.value) }, { label: `Overpower ${opSlider.value}` });
  }, "cyan");
  opRow.append(el("label", "Overpower"), opSlider, opVal, opApply);
  opCard.append(opRow);


  const charRaw = el("details", "", "raw-details");
  const charRawPre = el("pre", "", "meta-box");
  charRaw.append(el("summary", "All character details"), charRawPre);
  charPane.append(heroStats, charCard, opCard, presetCard, charRaw);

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
    for (const input of sduGrid.querySelectorAll("input")) {
      if (input.value===input.dataset.original) continue;
      if (!input.reportValidity()) return;
      (actions.bl2_sdu_ranks ||= {})[input.name]=Number(input.value);
    }
    if (classSelect.value && classSelect.value !== classSelect.dataset.original) {
      actions.set_class = classSelect.value;
    }
    if (!Object.keys(actions).length) {
      await modalPrompt("Nothing to apply", "Change at least one character field first.", "", { input: false });
      return;
    }
    if (actions.set_level > 80) {
      const ok = await confirmBox("Level above 80", `Set level ${actions.set_level}? The normal Borderlands 2 cap is 80.`);
      if (!ok) return;
    }
    await ctx.applySimple(actions);
  }

  function renderCharacter() {
    const sum = ctx.state.summary || {};
    upgrades.hidden = !sum.sdus?.length;
    sduGrid.replaceChildren(...(sum.sdus || []).map(window.StudioAPI.numberField));
    const ready = ctx.state.ready && ctx.state.kind === "character";
    heroStats.replaceChildren();
    const kpis = [
      ["Vault Hunter", sum.name || "—"],
      ["Class", sum.character_class || sum.class_name || sum.class || "—"],
      ["Level", sum.level != null ? `${sum.level}${sum.overpower_level ? ` (OP${sum.overpower_level})` : ""}` : "—"],
      ["Cash", formatNum(sum.money)],
      ["Eridium", formatNum(sum.eridium)],
      ["Skill Points", formatNum(sum.skill_points)],
    ];
    for (const [k, v] of kpis) {
      const box = el("div", "", "ws-kpi");
      box.append(el("span", k, "muted tiny"), el("strong", v));
      heroStats.append(box);
    }

    const vals = {
      set_name: sum.name ?? "",
      set_level: sum.level ?? "",
      set_skill_points: sum.skill_points ?? "",
      set_money: sum.money ?? "",
      set_eridium: sum.eridium ?? "",
      set_seraph: sum.seraph ?? 0,
      set_torgue: sum.torgue ?? 0,
    };
    for (const [k, { input }] of Object.entries(fields)) {
      input.value = vals[k];
      input.dataset.original = String(vals[k]);
      input.disabled = !ready;
    }
    classSelect.replaceChildren();
    for (const row of sum.class_choices || []) classSelect.add(new Option(row.name, row.path));
    classSelect.value = sum.class_path || classSelect.value;
    classSelect.dataset.original = classSelect.value;
    classSelect.disabled = !ready;
    applyCharBtn.disabled = !ready;
    vehicleUnlocks.replaceChildren();
    for (const row of sum.vehicle_unlocks || []) {
      vehicleUnlocks.append(btn(row.unlocked ? `${row.name} unlocked` : `Unlock ${row.name}`, () => ctx.applySimple({ vehicle_unlocks: [row.name] }), row.unlocked ? "ghost chip" : "cyan chip", { disabled: !ready || row.unlocked }));
    }
    opSlider.value = String(sum.overpower_level ?? 0);
    opVal.textContent = Number(opSlider.value) ? `OP${opSlider.value}` : "OP0 · off";
    opApply.disabled = !ready;
    lvBtn.disabled = !ready;
    for (const b of presetGrid.querySelectorAll("button")) b.disabled = !ready;
    if (sum.level) { lvSlider.value = Math.min(80, sum.level); lvVal.textContent = lvSlider.value; }
    charRawPre.textContent = JSON.stringify(sum, null, 2);
  }

  // ── 2. Gear & Loadouts Tab ───────────────────────────────────────────
  const gearPane = frame.panes.get("gear");
  const gearSubNav = el("div", "", "ws-subnav");
  const btnSubInv = btn("Inventory & part editor", () => setGearView("inv"), "cyan");
  const btnSubLoad = btn("Named Loadouts", () => setGearView("loadouts"), "ghost");
  const btnSubShelf = btn("My shelf", () => setGearView("shelf"), "ghost");
  const btnSubPacks = btn("Saved packs", () => setGearView("packs"), "ghost");
  btnSubShelf.title = "Reuse gear saved on this PC";
  btnSubPacks.title = "Add gear from saved packs or from your other saves";
  gearSubNav.append(btnSubInv, btnSubLoad, btnSubShelf, btnSubPacks);
  const invHost = el("div", "", "ws-subpane on");
  const loadHost = el("div", "", "ws-subpane");
  const shelfHost = el("div", "", "ws-subpane");
  const starterHost = el("div", "", "ws-subpane");
  const shelfPanel = window.StudioUI.createVaultShelfPanel(shelfHost, ctx, "bl2");
  gearPane.append(gearSubNav, invHost, loadHost, shelfHost, starterHost);

  function setGearView(view) {
    btnSubInv.className = `btn ${view === "inv" ? "cyan" : "ghost"}`;
    btnSubLoad.className = `btn ${view === "loadouts" ? "cyan" : "ghost"}`;
    btnSubShelf.className = "btn " + (view === "shelf" ? "cyan" : "ghost");
    btnSubPacks.className = "btn " + (view === "packs" ? "cyan" : "ghost");
    shelfHost.classList.toggle("on", view === "shelf");
    starterHost.classList.toggle("on", view === "packs");
    if (view === "shelf") shelfPanel.load().catch(ctx.showError);
    if (view === "packs") starterPanel.load().catch(ctx.showError);
    invHost.classList.toggle("on", view === "inv");
    loadHost.classList.toggle("on", view === "loadouts");
    if (view === "loadouts") loadouts.load().catch(ctx.showError);
  }

  const gearBench = window.StudioUI.createGearWorkbench(invHost, ctx, {
    game: "bl2",
    hasVaultShelf: true,
    onPinShelf: (item) => shelfPanel.pinCode(item).catch(ctx.showError),
    codeColLabel: "BL2(…) Code",
    note: "Edit your Backpack, Equipped gear, Bank or Claptrap Stash. Add gear opens the catalog. New weapon and New item build custom gear. Import item codes adds a code you already have.",
    hasLibrary: true,
    libraryEndpoint: "/api/bl2_library",
    libraryTitle: "Borderlands 2 Item catalog",
    librarySource: "7,970 Borderlands 2 items",
    libraryLevelInput: true,
  });
  const loadouts = window.StudioUI.createLoadoutsPanel(loadHost, ctx, "bl2");

  // ── 3. Visual Skill Trees Tab ────────────────────────────────────────
  const skillsPane = frame.panes.get("skills");
  const skillBar = el("div", "", "campaign-toolbar");
  const skillStatus = el("p", "", "muted tiny", { role: "status" });
  const skillApply = btn("Apply skill tree edits", null, "cyan", { disabled: true });
  skillBar.append(skillStatus, skillApply);
  const skillHost = el("div");
  skillsPane.append(skillBar, skillHost);

  const applyWillowCampaign = ({ game, path, changes }) => ctx.runWrite(async () => {
    if (game !== "bl2" || path !== (ctx.state.working || ctx.state.source)) return false;
    const working = await ctx.ensureWorking();
    if (!working) return false;
    const res = await api("/api/willow/campaign", { body: { game: "bl2", path: working, changes } });
    if (!res.ok) {
      await modalPrompt("Campaign edits were not applied", res.error, "", { input: false });
      return false;
    }
    ctx.recordChanges(res);
    await ctx.refreshInspect(working);
    ctx.status("Borderlands 2 edits applied");
    return true;
  });

  const hybridPanel=window.StudioUI.createBl2Hybrid(frame.panes.get("hybrid"),ctx,applyWillowCampaign);

  const skillTreeCtrl = window.createWillowCampaign({
    api,
    confirm: confirmBox,
    host: skillHost,
    applyButton: skillApply,
    notice: skillStatus,
    tabs: null,
    initialSection: "skills",
    lockSection: "skills",
    context: () => ({
      game: "bl2",
      path: ctx.state.game === "bl2" && ctx.state.kind === "character" && ctx.state.ready
        ? (ctx.state.working || ctx.state.source) : "",
    }),
    onError: ctx.showError,
    apply: applyWillowCampaign,
  });

  // ── 4. Campaign Tab ──────────────────────────────────────────────────
  const atlas = window.StudioUI.createWorldAtlas(frame.panes.get("atlas"), ctx, { game: "bl2" });

  const campPane = frame.panes.get("campaign");
  const campBar = el("div", "", "campaign-toolbar");
  const campTabs = el("nav", "", "bag-tabs", { "aria-label": "Campaign sections" });
  for (const [sec, lbl] of [
    ["missions", "Missions"],
    ["travel", "Fast Travel"],
    ["challenges", "Challenges"],
    ["ammo", "Ammo"],
    ["details", "Save Details"],
  ]) {
    campTabs.append(el("button", lbl, "btn ghost", { type: "button", "data-section": sec }));
  }
  const campApply = btn("Apply campaign edits", null, "cyan", { disabled: true });
  campBar.append(campTabs, campApply);
  const campStatus = el("p", "", "muted tiny", { role: "status" });
  const campHost = el("div");
  campPane.append(campBar, campStatus, campHost);

  const campaignCtrl = window.createWillowCampaign({
    api,
    confirm: confirmBox,
    host: campHost,
    applyButton: campApply,
    notice: campStatus,
    tabs: campTabs,
    initialSection: "missions",
    context: () => ({
      game: "bl2",
      path: ctx.state.game === "bl2" && ctx.state.kind === "character" && ctx.state.ready
        ? (ctx.state.working || ctx.state.source) : "",
    }),
    onError: ctx.showError,
    apply: applyWillowCampaign,
  });

  // ── 5. Profile & Badass Rank Tab ─────────────────────────────────────
  const profilePanel = window.StudioUI.createProfilePanel(frame.panes.get("profile"), ctx, {
    game: "bl2",
    title: "Profile & Badass Rank",
    lede: "Edit Badass Rank, tokens and all 14 stat bonuses on your account profile. Golden Keys are not changed.",
    showMaxBl2Profile: true,
  });
  const studioPanel = window.StudioUI.mountStudioWorkflows(frame.panes.get("studio"), ctx, { game: "bl2" });
  const toolsPane = frame.panes.get("tools");
  const createCard = el("div", "", "ws-card");
  createCard.append(el("h3", "New Vault Hunter", "ws-card-title"), el("p", "Creates a level-one character in an unused save slot. Your other characters are not changed.", "muted tiny"));
  const createBtn = btn("New character…", () => ctx.createHunter().catch(ctx.showError), "cyan");
  createCard.append(el("div", "", "ws-card-actions"));
  createCard.lastChild.append(createBtn);
  const playbookHost = el("div");
  toolsPane.append(createCard, playbookHost);
  const starterPanel = window.StudioUI.createStarterLibraryPanel(starterHost, ctx, "bl2");
  window.StudioUI.createPlatformPlaybooks(playbookHost, ctx);

  function syncHeader() {
    const sel = ctx.state.selected;
    frame.setEmptyGuide?.(!sel, ctx.state.working, ctx.state.dirty);
    frame.subEl.textContent = sel
      ? `${sel.label} · ${ctx.state.kind === "profile" ? "Account profile" : "Character save"} · ${ctx.state.working ? (ctx.state.dirty ? "Changes ready for review" : "Working copy") : "Open to edit"}`
      : "Select a Borderlands 2 save from the Save Library, then Open to edit.";
  }

  return {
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
      if (tab === "hybrid") await hybridPanel.load();
      else if (tab === "gear") { await gearBench.load(); await loadouts.load(); if (shelfHost.classList.contains("on")) await shelfPanel.load(); if (starterHost.classList.contains("on")) await starterPanel.load(); }
      else if (tab === "skills") await skillTreeCtrl.load();
      else if (tab === "atlas") await atlas.load();
      else if (tab === "campaign") await campaignCtrl.load();
      else if (tab === "studio") await studioPanel.load();
      else if (tab === "profile") await profilePanel.load();
      else if (tab === "tools") { /* Saved packs live on Items. */ }
    },
    unmount() {
      root.replaceChildren();
    },
  };
};


/** Hybrid profile of mission records, independent of the account profile. */
window.StudioUI.createBl2Hybrid = function(host,ctx,apply) {
  const {el,btn,api}=window.StudioAPI;
  let request=0, paths;
  const current=()=>ctx.state.game==="bl2" && ctx.state.kind==="character" && ctx.state.ready &&
    (ctx.state.working || ctx.state.source);
  const control=(label,input)=>{
    const wrapper=el("label",label);
    input.setAttribute("aria-label",label);
    wrapper.append(input);
    return wrapper;
  };
  const select=()=>el("select","","input");
  const check=()=>el("input","","",{type:"checkbox"});
  const short=path=>path.split(".").pop();
  const fmt=n=>n.toLocaleString("en-US");
  async function load(){
    const token=++request,path=current();
    host.replaceChildren(el("p",path?"Reading missions…":"Open a Borderlands 2 character first.","muted"));
    if(!path)return;
    const data=await api("/api/bl2/hybrid?path="+encodeURIComponent(path));
    if(token!==request || current()!==path)return;
    if(!data.ok){host.replaceChildren(el("p",data.error || "The missions in this save could not be read."));return;}
    const overview=el("section","","ws-card");
    overview.append(el("h2","Hybrid save · Borderlands 2"),el("p","Level "+data.level+" · "+fmt(data.xp)+" XP · "+data.completed+" completed playthroughs · Current playthrough "+(data.active+1)),
      el("p","Most players keep a hybrid save as a backup and load it again for each run. The game can remove modded gear after you save or reload. Extra playthroughs already in the save are kept.","muted tiny"));
    const tables=el("details");
    tables.open=data.tables.length>3;
    tables.append(el("summary",data.tables.length+" playthroughs in this save"));
    for(const t of data.tables){
      tables.append(el("p","Index "+t.index+" · Stored ID "+(t.stored??"absent")+" · "+t.count+" missions · "+t.ready+" ready · "+t.pending+" pending rewards","muted"));
      if(t.fire && t.index===3)tables.append(el("p","Fire mission · "+(t.fire.status===3?"ready":"status "+t.fire.status)+" · stage "+fmt(t.fire.stage)+" · objectives "+t.fire.objectives.join(", ")));
    }
    overview.append(tables);
    const xp=el("section","","ws-card"),boost=check(),cap=select(),deficit=el("p","","muted");
    for(const level of [80,72,61,50])cap.add(new Option("Level "+level,level));
    let runSource="";
    const extraReady=data.rearm || data.restore;
    const supported=extraReady || (data.tables.length>=1 && data.tables.length<=3 && data.completed<=2 && data.active<=2);
    boost.disabled=!supported;
    boost.checked=supported;
    xp.append(el("h3","Extra playthrough"),control(data.rearm?"Reset the fire turn-in":data.restore?"Ready the fire turn-in":"Prepare fourth playthrough",boost),
      el("p",data.rearm?"Resets the fire mission only. To start completely fresh, use your original copy.":data.restore?"Makes Rock, Paper, Genocide · Fire! ready to turn in again on the extra playthrough.":supported?"Gets Rock, Paper, Genocide · Fire! ready to turn in to Marcus in Sanctuary. Your DLC progress and regions are kept. Experimental. Keep a backup.":"Needs one to three normal playthroughs, or an extra Sanctuary playthrough made this way. Other extra playthroughs are left alone."),
      el("p","Goal: the most XP from one turn-in. The game works out the reward. We haven't confirmed the exact XP or what happens after a reload. Use a spare private copy.","muted"),
      control("XP target for comparison",cap),deficit);
    if(!supported && data.tables[3]?.fire?.status===3 && data.tables[3].fire.stage===data.stage){
      xp.querySelector("label").firstChild.textContent="Fire turn-in already ready";
      xp.querySelector("p").textContent="Export a copy you can reuse before turning in to Marcus in Sanctuary.";
    }else if(supported && !extraReady){
      const summary=el("p","Run made by Studio","muted tiny");
      const choose=btn("Use a saved fourth run",async()=>{
        try{
          const picked=await api("/api/dialog/open",{body:{title:"Choose a Borderlands 2 character with a fourth run",patterns:[["Borderlands 2 character","*.sav;*.bak"]]}});
          if(!picked.path || current()!==path || token!==request)return;
          runSource=picked.path;
          summary.textContent="Copy fourth-run missions and regions from "+runSource+". Items and waiting rewards are not copied.";
        }catch(e){ctx.showError(e);}
      },"ghost");
      xp.append(choose,btn("Let Studio make it",()=>{runSource="";summary.textContent="Run made by Studio";},"ghost"),summary);
      const missing=3-data.tables.length;
      xp.append(el("p",(missing ? "Your latest missions are copied into the "+missing+" missing playthrough"+(missing===1?"":"s")+". " : "")+"Completed playthroughs: "+data.completed+" → 3.","muted"));
    }else if(!supported && (data.completed>2 || data.active>2)){
      xp.querySelector("p").textContent="This save already has an extra playthrough. It will be left alone.";
    }
    const gear=el("section","","ws-card"),include=check(),options=el("div","","ws-stack");
    const recipe=select(),table=select(),mission=select(),grade=el("input","","input",{type:"number",min:0,max:90});
    const details=el("details"),slots=el("div","","form-grid"),flags=el("p","","muted");
    details.append(el("summary","Inspect or change parts"),slots);
    data.gear.forEach((r,i)=>recipe.add(new Option(r.name,i)));
    for(const t of data.tables.slice(0,3).reverse()){
      if(t.eligible.length)table.add(new Option(["Normal","TVHM","UVHM"][t.index]+" · "+t.eligible.length+" free missions",t.index));
    }
    include.disabled=!table.options.length;
    const grid=el("div","","form-grid");
    grid.append(control("Build",recipe),control("Gear level",grade),control("Reward type",table),control("Completed mission",mission));
    const art=window.gearSketch?.("bl2","weapon");
    options.append(grid,flags);
    if(art)options.append(art);
    options.append(details);
    gear.append(el("h3","Black / hybrid gear"),control("Add a pending mission reward",include),
      el("p",include.disabled?"No completed main-game mission is free.":"Adds the item as a waiting reward on a completed mission. Your items and missions stay the same. We haven't confirmed that black-rarity gear keeps its effects or stays in the save.","muted"),options);
    const footer=el("section","","ws-card"),diff=el("p"),message=el("p","","muted",{role:"status"});
    const actions=el("div","","ws-card-actions");
    const save=btn("Apply to this save",async()=>{
      if(current()!==path || token!==request)return;
      const plan={boost:boost.checked,rearm:data.rearm,restore:data.restore};
      if(boost.checked && runSource)plan.run_source=runSource;
      if(include.checked)plan.gear={recipe:+recipe.value,table:+table.value,mission:mission.value,grade:+grade.value,
        parts:Object.fromEntries([...edits].map(([k,input])=>[k,input.value.trim()]))};
      busy=true;update();
      try{
        if((await apply({game:"bl2",path,changes:{revision:data.revision,bl2_hybrid:plan}}))===true){
          if(token===request)await load();
          if(current())ctx.status("Hybrid applied. Export a copy before you play so you can use it again.");
        }
      }catch(e){message.textContent=e.message;}
      finally{busy=false;update();}
    },"cyan");
    const snapshot=btn("Export reusable copy",async()=>{
      if(current()!==path)return;
      try{await ctx.exportSave();}catch(e){ctx.showError(e);}
    });
    snapshot.disabled=!ctx.state.working;
    actions.append(save,snapshot);
    footer.append(diff,actions,message,el("p","You can Undo this in Review. Export it under a new name and keep that copy safe. Make a fresh duplicate of it for each run.","muted tiny"));
    const edits=new Map();
    let busy=false;
    function update(){
      const goal=data.caps[cap.value];
      deficit.textContent=fmt(Math.max(0,goal-data.xp))+" XP short of "+fmt(goal)+" for this character. XP is not edited directly.";
      options.classList.toggle("hidden",!include.checked);
      const lines=[];
      if(boost.checked)lines.push(extraReady?"Reset the fire turn-in on the extra playthrough":"Add the extra playthrough · mission level "+fmt(data.stage)+" · region level "+fmt(data.regionStage)+" · keep your existing missions");
      if(include.checked){
        const parts=Object.fromEntries(data.slots[data.gear[+recipe.value].kind].map(([k,name])=>[name,edits.get(k).value.trim()]));
        art?.update({...parts,Maker:parts.Manufacturer,Description:Object.values(parts).join(" ")});
        if(art && grade.value && grade.validity.valid)
          art.resolveLocal("/api/bl2/reward_preview",{kind:data.gear[+recipe.value].kind,parts,grade:+grade.value});
        const fields=[...edits.values()].slice(3).map(input=>input.value.trim()).filter(Boolean);
        const repeated=fields.length-new Set(fields).size;
        flags.textContent=repeated+" repeated parts. You can mix parts freely. We can't check whether the game allows them or whether you own the DLC.";
        const base=data.gear[+recipe.value];
        const changed=[...edits].filter(([k,v])=>v.value.trim()!==(base.fields[k] || "")).length;
        if(changed)flags.textContent+=" Custom build · "+changed+" parts changed from the ready-made build.";
        lines.push("Add "+(changed ? short(parts.Balance) : recipe.selectedOptions[0].text)+" to "+short(mission.value)+" · grade "+grade.value);
      }
      diff.textContent=lines.join(" / ") || "Choose a change above.";
      save.disabled=busy || !lines.length || (include.checked && (!mission.value || !grade.value || !grade.validity.valid));
      snapshot.disabled=busy || !ctx.state.working;
    }
    function missions(){
      mission.replaceChildren();
      for(const id of data.tables[+table.value]?.eligible || [])mission.add(new Option(short(id),id));
      const wanted=data.gear[+recipe.value].mission;
      if([...mission.options].some(o=>o.value===wanted))mission.value=wanted;
    }
    function build(){
      const r=data.gear[+recipe.value];
      grade.value=r.fields[r.kind===2?17:16] || Math.min(80,Math.max(1,data.level));
      slots.replaceChildren();edits.clear();
      const ordered=data.slots[r.kind];
      for(const [key,name] of ordered){
        const input=el("input","","input",{type:"text"});
        input.value=r.fields[key] || "";
        const list=el("datalist","","",{id:"bl2hybrid"+key});
        input.setAttribute("list",list.id);
        const group={Balance:["BalanceDefs"],Manufacturer:["Manufacturers"],Type:[r.kind===2?"WeaponTypes":"ItemTypes"]}[name] || ["WeaponParts","ItemParts"];
        const filter=async()=>{
          paths ||= api("/api/bl2/hybrid_assets").catch(e=>{paths=null;throw e;});
          const db=await paths;
          const term=input.value.trim().toLowerCase();
          const results=group.flatMap(g=>db[g]).filter(p=>p.toLowerCase().includes(term)).slice(0,70);
          list.replaceChildren(...results.map(p=>new Option(short(p),p)));
        };
        input.onfocus=input.oninput=()=>filter().catch(ctx.showError);
        input.onmouseenter=()=>art?.highlight(name);
        input.onmouseleave=()=>art?.highlight("");
        edits.set(key,input);
        slots.append(control(name,input),list);
      }
      missions();update();
    }
    const reuse=el("details"),code=el("textarea","","input",{"aria-label":"Borderlands 2 reward build",rows:3});
    const feedback=el("p","","muted",{role:"status"});
    reuse.append(el("summary","Import or reuse a reward build"),
      el("p","Open the character that has the build and copy it below. Then paste it on the character you want it on and choose a free mission. Only the level and parts are copied.","muted"),code);
    const encode=p=>JSON.stringify({format:"vss-bl2-reward-1",base:data.gear[p.recipe].name,grade:p.grade,parts:p.parts});
    if(data.builds?.length){
      const existing=select();
      data.builds.forEach((p,i)=>existing.add(new Option((i+1)+" · "+p.name+" · grade "+p.grade,i)));
      reuse.append(control("Reward builds in this save",existing),btn("Show build text",()=>{
        code.value=encode(data.builds[+existing.value]);code.select();
        feedback.textContent="Copy the selected text with Ctrl+C.";
      }));
    }
    reuse.append(btn("Share current build",()=>{
      code.value=encode({recipe:+recipe.value,grade:+grade.value,parts:Object.fromEntries([...edits].map(([k,v])=>[k,v.value.trim()]))});
      code.select();feedback.textContent="Copy the selected text with Ctrl+C.";
    }),btn("Load into editor",async()=>{
      try{
        if(include.disabled)throw Error("Choose a character with a free completed mission.");
        if(code.value.length>32768)throw Error("Build text is too long.");
        const p=JSON.parse(code.value),i=data.gear.findIndex(r=>r.name===p.base);
        if(p.format!=="vss-bl2-reward-1" || i<0 || !Number.isInteger(p.grade) || p.grade<0 || p.grade>90 || !p.parts)throw Error("This doesn't look like a Borderlands 2 reward build with a level from 0 to 90.");
        const kind=data.gear[i].kind,order=data.slots[kind];
        paths ||= api("/api/bl2/hybrid_assets").catch(e=>{paths=null;throw e;});
        const db=await paths;
        if(token!==request || current()!==path || busy)return;
        if(Object.keys(p.parts).length!==order.length)throw Error("This build has the wrong number of parts.");
        order.forEach(([k,name],n)=>{
          const v=p.parts[k],groups=[["BalanceDefs"],["Manufacturers"],[kind===2?"WeaponTypes":"ItemTypes"]][n] || ["WeaponParts","ItemParts"];
          if(typeof v!=="string" || ((n<3 || v) && !groups.some(g=>db[g].includes(v))))throw Error("Check "+name+" in the pasted build.");
        });
        recipe.value=String(i);build();grade.value=p.grade;
        edits.forEach((input,k)=>input.value=p.parts[k]);
        boost.checked=false;include.checked=true;details.open=true;update();
        feedback.textContent="Build loaded. Check the mission before you apply. Fourth-run changes are off.";
      }catch(e){feedback.textContent=e instanceof SyntaxError?"Paste the whole Borderlands 2 reward text.":e.message;}
    }),feedback);
    gear.append(reuse);
    recipe.onchange=build;
    table.onchange=()=>{missions();update();};
    for(const section of [gear,xp])section.oninput=e=>{if(e.target!==recipe && e.target!==table)update();};
    const columns=el("div","","form-grid");
    columns.append(xp,gear);
    host.replaceChildren(overview,columns,footer);
    build();
  }
  return {load};
};
