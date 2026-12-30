"use strict";

window.StudioWorkspaces = window.StudioWorkspaces || {};

window.StudioWorkspaces.bl3 = function createBl3Workspace(root, ctx) {
  const { el, btn, api, formatNum, modalPrompt, confirmBox, PRESET_DEFS, buildWorkspaceFrame } = window.StudioAPI;

  const frame = buildWorkspaceFrame(root, {
    gameId: "bl3",
    title: "Borderlands 3",
    badge: "Mayhem 11 · bank & gun rack",
    defaultTab: "character",
    tabs: [
      { id: "character", label: "Vault Hunter" },
      { id: "gear", label: "Gear" },
      { id: "atlas", label: "World Atlas" },
      { id: "campaign", label: "Campaign" },
      { id: "studio", label: "Studio", title: "Character Transfer and XP Runs" },
      { id: "profile", label: "Profile" },
      { id: "tools", label: "Tools" },
    ],
    onTabChange(id) {
      if (id === "gear") {
        gearBench.load().catch(ctx.showError);
        loadouts.load().catch(ctx.showError);
        if (gearView === "shelf") shelfPanel.load().catch(ctx.showError);
        if (gearView === "packs") starterPanel.load().catch(ctx.showError);
      }
      if (id === "atlas") atlas.load().catch(ctx.showError);
      if (id === "campaign") campaignCtrl.load().catch(ctx.showError);
      if (id === "studio") studioPanel.load().catch(ctx.showError);
      if (id === "profile") profilePanel.load().catch(ctx.showError);
      if (id === "tools") { /* Saved packs live on Items. */ }
    },
  });
  let gearView = "inv";

  // ── 1. Vault Hunter & Mayhem ─────────────────────────────────────────
  const charPane = frame.panes.get("character");
  const heroStats = el("div", "", "ws-kpi-grid");

  const charCard = el("div", "", "ws-card");
  charCard.append(el("h3", "Character Stats, Mayhem & Currencies", "ws-card-title"));
  const charGrid = el("div", "", "form-grid");
  const fields = {
    set_name: makeField("Name", "text", { maxlength: 32 }),
    set_level: makeField("Level", "number", { min: 1, max: 72 }),
    set_mayhem: makeField("Mayhem Level", "number", { min: 0, max: 11 }),
    set_skill_points: makeField("Skill Points", "number", { min: 0, max: 2147483647 }),
    set_money: makeField("Cash", "number", { min: 0, max: 2147483647 }),
    set_eridium: makeField("Eridium", "number", { min: 0, max: 2147483647 }),
    set_save_guid: makeField("Save ID", "text", { maxlength: 32 }),
    set_save_game_id: makeField("Save slot", "number", { min: 0, max: 2147483647 }),
  };
  for (const f of Object.values(fields)) charGrid.append(f.label);
  const classLabel = el("label", "Class");
  const classSelect = el("select", "", "input", { "aria-label": "Vault Hunter class" });
  classLabel.append(classSelect);
  charGrid.append(classLabel);
  const applyCharBtn = btn("Apply Vault Hunter edits", applyCharacter, "cyan");
  const charActions = el("div", "", "ws-card-actions");
  charActions.append(applyCharBtn);
  charCard.append(charGrid, charActions);

  const presetCard = el("div", "", "ws-card");
  presetCard.append(el("h3", "Quick Presets & Unlocks", "ws-card-title"));
  const lvRow = el("div", "", "level-row");
  const lvSlider = el("input", "", "", { type: "range", min: 1, max: 72, value: 72 });
  const lvVal = el("span", "72", "mono");
  lvSlider.oninput = () => { lvVal.textContent = lvSlider.value; };
  const lvBtn = btn("Set Level", () => ctx.applySimple({ set_level: Number(lvSlider.value) }), "cyan");
  lvRow.append(el("label", "Quick Level"), lvSlider, lvVal, lvBtn);

  const presetGrid = el("div", "", "chip-grid");
  const BL3_PRESETS = [
    "max_money", "max_premium", "max_skills", "unlock_mayhem",
    "unlock_tvhm_bl3", "unlock_slots_bl3", "max_backpack",
    "max_ammo_sdus_bl3", "refill_ammo_bl3", "items_to_level",
    "dedupe_backpack", "randomize_guid",
  ];
  for (const key of BL3_PRESETS) {
    const def = window.StudioAPI.characterPreset("bl3",key);
    if (!def) continue;
    presetGrid.append(btn(def[0], () => ctx.applySimple(def[1], {label:def[0]}), "ghost chip"));
  }
  presetCard.append(lvRow, presetGrid);
  const vehicles = el("details","","profile-options");
  const vehicleRow = el("div","","ws-card-actions");
  const family = el("select","","input",{"aria-label":"Vehicle"});
  ["Outrunner","Technical","Cyclone","Jetbeast (Bounty of Blood)"].forEach((label,i)=>family.add(new Option(label,i)));
  vehicleRow.append(family);
  for (const group of ["chassis","parts","skins"]) {
    const label = el("label","");
    label.append(el("input","","",{type:"checkbox",value:group})," "+group);
    vehicleRow.append(label);
  }
  vehicleRow.append(btn("Unlock selected",async()=>{
    const groups = [...vehicleRow.querySelectorAll("input:checked")].map(i=>i.value);
    if (!groups.length) return modalPrompt("Vehicle options","Choose chassis, parts or skins first.","",{input:false});
    const vehicle = Number(family.value);
    const file = ctx.state.selected;
    if (await confirmBox("Unlock vehicle options?",family.selectedOptions[0].text+" · "+groups.join(", ")+". Existing vehicle loadouts stay in place.") &&
        file===ctx.state.selected && ctx.state.game==="bl3" && ctx.state.kind==="character")
      await ctx.applySimple({vehicle_unlocks:{vehicle,groups}});
  },"ghost"));
  vehicles.append(el("summary","Catch-A-Ride · Vehicle unlocks"),vehicleRow);
  presetCard.append(vehicles);

  const charRaw = el("details", "", "raw-details");
  const charRawPre = el("pre", "", "meta-box");
  charRaw.append(el("summary", "All character details"), charRawPre);
  charPane.append(heroStats, charCard, presetCard, charRaw);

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
      actions[key] = (key === "set_name" || key === "set_save_guid") ? input.value.trim() : Number(input.value);
    }
    if (classSelect.value && classSelect.value !== classSelect.dataset.original) {
      actions.set_class = classSelect.value;
    }
    if (!Object.keys(actions).length) {
      await modalPrompt("Nothing to apply", "Change at least one character field first.", "", { input: false });
      return;
    }
    await ctx.applySimple(actions);
  }

  function renderCharacter() {
    const sum = ctx.state.summary || {};
    const ready = ctx.state.ready && ctx.state.kind === "character";
    vehicles.hidden = !ready;
    heroStats.replaceChildren();
    const kpis = [
      ["Vault Hunter", sum.name || "—"],
      ["Class", sum.character_class || sum.class_name || sum.class || "—"],
      ["Level", sum.level ?? "—"],
      ["Mayhem", sum.mayhem_level != null ? `M${sum.mayhem_level}` : "—"],
      ["Cash", formatNum(sum.money)],
      ["Eridium", formatNum(sum.eridium)],
    ];
    for (const [k, v] of kpis) {
      const box = el("div", "", "ws-kpi");
      box.append(el("span", k, "muted tiny"), el("strong", v));
      heroStats.append(box);
    }

    const vals = {
      set_name: sum.name ?? "",
      set_level: sum.level ?? "",
      set_mayhem: sum.mayhem_level ?? 0,
      set_skill_points: sum.skill_points ?? "",
      set_money: sum.money ?? "",
      set_eridium: sum.eridium ?? "",
      set_save_guid: sum.save_guid ?? "",
      set_save_game_id: sum.save_game_id ?? "",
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
    lvBtn.disabled = !ready;
    for (const b of presetGrid.querySelectorAll("button")) b.disabled = !ready;
    if (sum.level) { lvSlider.value = Math.min(72, sum.level); lvVal.textContent = lvSlider.value; }
    charRawPre.textContent = JSON.stringify(sum, null, 2);
  }

  // ── 2. Gear, Bank & Gun Rack ─────────────────────────────────────────
  const gearPane = frame.panes.get("gear");
  const gearSubNav = el("div", "", "ws-subnav");
  const btnSubInv = btn("Inventory, Parts & Anointments", () => setGearView("inv"), "cyan");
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
  gearPane.append(gearSubNav, invHost, loadHost, shelfHost, starterHost);

  function setGearView(view) {
    gearView = view;
    btnSubInv.className = `btn ${view === "inv" ? "cyan" : "ghost"}`;
    btnSubLoad.className = `btn ${view === "loadouts" ? "cyan" : "ghost"}`;
    btnSubShelf.className = `btn ${view === "shelf" ? "cyan" : "ghost"}`;
    btnSubPacks.className = `btn ${view === "packs" ? "cyan" : "ghost"}`;
    invHost.classList.toggle("on", view === "inv");
    loadHost.classList.toggle("on", view === "loadouts");
    shelfHost.classList.toggle("on", view === "shelf");
    starterHost.classList.toggle("on", view === "packs");
    if (view === "loadouts") loadouts.load().catch(ctx.showError);
    if (view === "shelf") shelfPanel.load().catch(ctx.showError);
    if (view === "packs") starterPanel.load().catch(ctx.showError);
  }

  const shelfPanel = window.StudioUI.createVaultShelfPanel(shelfHost, ctx, "bl3");
  const gearBench = window.StudioUI.createGearWorkbench(invHost, ctx, {
    game: "bl3",
    showExtraCol: true,
    extraColLabel: "Mh",
    codeColLabel: "BL3(…) Code",
    note: "Edit your Backpack, Equipped gear, Shared Bank, Lost Loot or Room Gun Rack. Add gear opens the catalog. New gear builds a custom item. If an item needs parts, use Choose parts.",
    hasLibrary: true,
    libraryEndpoint: "/api/bl3_library",
    libraryTitle: "Borderlands 3 Item catalog",
    librarySource: "Items marked Choose parts need parts before you can add them.",
    libraryLevelInput: true,
    hasVaultShelf: true,
    hasProvenanceGuard: true,
    onPinShelf: (item) => shelfPanel.pinCode(item).catch(ctx.showError),
  });
  const loadouts = window.StudioUI.createLoadoutsPanel(loadHost, ctx, "bl3");

  // ── 3. Campaign (Normal / TVHM) ──────────────────────────────────────
  const atlas = window.StudioUI.createWorldAtlas(frame.panes.get("atlas"), ctx, { game: "bl3" });

  const campPane = frame.panes.get("campaign");
  const campBar = el("div", "", "campaign-toolbar");
  const campTabs = el("nav", "", "bag-tabs", { "aria-label": "Campaign sections" });
  for (const [sec, lbl] of [
    ["missions", "Missions"],
    ["travel", "Fast Travel"],
    ["challenges", "Challenges"],
    ["echoes", "ECHO Logs"],
    ["skills", "Skills"],
    ["ammo", "Ammo & Resources"],
    ["details", "Save Details & Copy to TVHM"],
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
      game: "bl3",
      path: ctx.state.game === "bl3" && ctx.state.kind === "character" && ctx.state.ready
        ? (ctx.state.working || ctx.state.source) : "",
    }),
    onError: ctx.showError,
    apply: ({ game, path, changes }) => ctx.runWrite(async () => {
      if (game !== "bl3" || path !== (ctx.state.working || ctx.state.source)) return false;
      const working = await ctx.ensureWorking();
      if (!working) return false;
      const res = await api("/api/oak/campaign", { body: { game: "bl3", path: working, changes } });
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

  // ── 4. Profile & Guardian Rank ───────────────────────────────────────
  const profilePanel = window.StudioUI.createProfilePanel(frame.panes.get("profile"), ctx, {
    game: "bl3",
    title: "Profile, Vault Cards & Guardian Rank",
    lede: "Edit Diamond Keys, Vault Card keys and chests, Guardian Rank and tokens, Borderlands Science, and storage upgrades. Golden Keys are not changed.",
    showClearLost: true,
    showMaxProfileSDU: true,
    showBL3Science: true,
  });

  // ── 5. Tools (Duplicate & PC/PS Convert) ─────────────────────────────
  const toolsPane = frame.panes.get("tools");
  const dupCard = el("div", "", "ws-card");
  dupCard.append(
    el("h3", "Duplicate Character Save", "ws-card-title"),
    el("p", "Makes a copy of this character in a new save slot.", "muted tiny")
  );
  const dupBtn = btn("Duplicate character…", () => ctx.duplicateOakSave().catch(ctx.showError), "cyan");
  const createBtn = btn("New character…", () => ctx.createHunter().catch(ctx.showError), "ghost");
  dupCard.append(el("div", "", "ws-card-actions"));
  dupCard.lastChild.append(dupBtn, createBtn);
  dupCard.insertBefore(el("p", "New character creates a level-one hunter in an unused save slot. To turn the open character into another Vault Hunter, change Class.", "muted tiny"), dupCard.lastChild);

  const studioPanel = window.StudioUI.mountStudioWorkflows(frame.panes.get("studio"), ctx, { game: "bl3" });

  const convHost = el("div");
  const playbookHost = el("div");
  const companionHost = el("div");
  const starterPanel = window.StudioUI.createStarterLibraryPanel(starterHost, ctx, "bl3");
  toolsPane.append(dupCard, convHost, playbookHost, companionHost);
  window.StudioUI.createConvertWizard(convHost, ctx, {
    game: "bl3",
    title: "Convert a save · Borderlands 3",
    lede: "Makes a checked copy of your save for PC or PS4. PS4 saves must be unlocked with your console save tool first, and put back with it afterwards.",
    patterns: [["Borderlands 3 save", "*.sav"], ["All", "*.*"]],
    modes: [
      ["auto", "Detect automatically"],
      ["pc-to-ps4", "PC → PS4"],
      ["ps4-to-pc", "PS4 → PC"],
      ["pc-to-pc", "PC → PC (checked copy)"],
      ["ps4-to-ps4", "PS4 → PS4 (checked copy)"],
    ],
  });
  window.StudioUI.createPlatformPlaybooks(playbookHost, ctx);
  window.StudioUI.createCodeCompanion(companionHost, ctx, "bl3");

  function syncHeader() {
    const sel = ctx.state.selected;
    frame.setEmptyGuide?.(!sel, ctx.state.working, ctx.state.dirty);
    frame.subEl.textContent = sel
      ? `${sel.label} · ${ctx.state.kind === "profile" ? "Account profile" : "Character save"} · ${ctx.state.working ? (ctx.state.dirty ? "Changes ready for review" : "Working copy") : "Open to edit"}`
      : "Select a Borderlands 3 save from the Save Library, then Open to edit.";
    dupBtn.disabled = !ctx.state.ready || ctx.state.kind !== "character";
    dupBtn.title = dupBtn.disabled
      ? "Open a character to duplicate it"
      : "Make a copy of this character in a new save slot";
    createBtn.disabled = false;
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
      if (tab === "gear") {
        await gearBench.load();
        await loadouts.load();
        if (gearView === "shelf") await shelfPanel.load();
        if (gearView === "packs") await starterPanel.load();
      }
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
