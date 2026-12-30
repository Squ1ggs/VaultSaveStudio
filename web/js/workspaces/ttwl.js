"use strict";

window.StudioWorkspaces = window.StudioWorkspaces || {};

window.StudioWorkspaces.ttwl = function createTtwlWorkspace(root, ctx) {
  const { el, btn, api, formatNum, numberField, modalPrompt, confirmBox, HERO_STATS, PRESET_DEFS, buildWorkspaceFrame } = window.StudioAPI;

  const frame = buildWorkspaceFrame(root, {
    gameId: "ttwl",
    title: "Tiny Tina’s Wonderlands",
    badge: "Chaos 100 · Myth Rank",
    defaultTab: "character",
    tabs: [
      { id: "character", label: "Fatemaker" },
      { id: "gear", label: "Gear" },
      { id: "visage", label: "Visage" },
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
      if (id === "visage") visagePanel.load().catch(ctx.showError);
      if (id === "atlas") atlas.load().catch(ctx.showError);
      if (id === "campaign") campaignCtrl.load().catch(ctx.showError);
      if (id === "studio") studioPanel.load().catch(ctx.showError);
      if (id === "profile") profilePanel.load().catch(ctx.showError);
      if (id === "tools") { /* Saved packs live on Items. */ }
    },
  });
  let gearView = "inv";

  // ── 1. Fatemaker & Hero Stats ────────────────────────────────────────
  const charPane = frame.panes.get("character");
  const heroKpis = el("div", "", "ws-kpi-grid");

  const charCard = el("div", "", "ws-card");
  charCard.append(el("h3", "Fatemaker Stats & Currencies", "ws-card-title"));
  const charGrid = el("div", "", "form-grid");
  const fields = {
    set_name: makeField("Name", "text", { maxlength: 32 }),
    set_level: makeField("Level", "number", { min: 1, max: 40 }),
    set_mayhem: makeField("Chaos Level", "number", { min: 0, max: 100 }),
    set_skill_points: makeField("Skill Points", "number", { min: 0, max: 2147483647 }),
    set_money: makeField("Gold", "number", { min: 0, max: 2147483647 }),
    set_eridium: makeField("Moon Orbs", "number", { min: 0, max: 2147483647 }),
    set_lost_souls: makeField("Lost Souls", "number", { min: 0, max: 2147483647 }),
    set_save_guid: makeField("Save ID", "text", { maxlength: 32 }),
    set_save_game_id: makeField("Save slot", "number", { min: 0, max: 2147483647 }),
  };
  for (const f of Object.values(fields)) charGrid.append(f.label);
  const classLabel = el("label", "Class");
  const classSelect = el("select", "", "input", { "aria-label": "Fatemaker class" });
  classLabel.append(classSelect);
  charGrid.append(classLabel);

  // Six Hero Stats card
  const heroCard = el("div", "", "ws-card");
  heroCard.append(
    el("h3", "Hero Stats", "ws-card-title"),
    el("p", "Allocate Strength, Dexterity, Intelligence, Wisdom, Constitution, and Attunement.", "muted tiny")
  );
  const heroGrid = el("div", "", "form-grid");
  heroCard.append(heroGrid);

  const applyCharBtn = btn("Apply Fatemaker & Hero Stats", applyCharacter, "cyan");
  const charActions = el("div", "", "ws-card-actions");
  charActions.append(applyCharBtn);
  charCard.append(charGrid, charActions);

  // Presets
  const presetCard = el("div", "", "ws-card");
  presetCard.append(el("h3", "Quick Presets & Class Unlocks", "ws-card-title"));
  const lvRow = el("div", "", "level-row");
  const lvSlider = el("input", "", "", { type: "range", min: 1, max: 40, value: 40 });
  const lvVal = el("span", "40", "mono");
  lvSlider.oninput = () => { lvVal.textContent = lvSlider.value; };
  const lvBtn = btn("Set Level", () => ctx.applySimple({ set_level: Number(lvSlider.value) }), "cyan");
  lvRow.append(el("label", "Quick Level"), lvSlider, lvVal, lvBtn);

  const presetGrid = el("div", "", "chip-grid");
  const WL_PRESETS = [
    "max_money", "max_premium", "max_skills", "unlock_chaos_ttwl",
    "unlock_slots_ttwl", "unlock_feat_ttwl", "unlock_multiclass_ttwl",
    "max_backpack", "max_ammo_ttwl", "items_to_level", "dedupe_backpack",
    "randomize_guid",
  ];
  for (const key of WL_PRESETS) {
    const def = window.StudioAPI.characterPreset("ttwl",key);
    if (!def) continue;
    presetGrid.append(btn(def[0], () => ctx.applySimple(def[1], {label:def[0]}), "ghost chip"));
  }
  presetCard.append(lvRow, presetGrid);


  const charRaw = el("details", "", "raw-details");
  const charRawPre = el("pre", "", "meta-box");
  charRaw.append(el("summary", "All character details"), charRawPre);
  charPane.append(heroKpis, charCard, heroCard, presetCard, charRaw);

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
    const changedHero = [...heroGrid.querySelectorAll("input")].filter((i) => i.value !== i.dataset.original);
    if (changedHero.length) {
      if (!changedHero.every((i) => i.reportValidity())) return;
      actions.hero_stats = {};
      for (const inp of changedHero) actions.hero_stats[inp.name] = Number(inp.value);
    }
    if (classSelect.value && classSelect.value !== classSelect.dataset.original) {
      actions.set_class = classSelect.value;
    }
    if (!Object.keys(actions).length) {
      await modalPrompt("Nothing to apply", "Change at least one Fatemaker or Hero Stat field first.", "", { input: false });
      return;
    }
    await ctx.applySimple(actions);
  }

  function renderCharacter() {
    const sum = ctx.state.summary || {};
    const ready = ctx.state.ready && ctx.state.kind === "character";
    heroKpis.replaceChildren();
    const kpis = [
      ["Fatemaker", sum.name || "—"],
      ["Level", sum.level ?? "—"],
      ["Chaos", sum.mayhem_level != null ? `C${sum.mayhem_level}` : "—"],
      ["Gold", formatNum(sum.money)],
      ["Moon Orbs", formatNum(sum.eridium)],
      ["Lost Souls", formatNum(sum.lost_souls)],
    ];
    for (const [k, v] of kpis) {
      const box = el("div", "", "ws-kpi");
      box.append(el("span", k, "muted tiny"), el("strong", v));
      heroKpis.append(box);
    }

    const vals = {
      set_name: sum.name ?? "",
      set_level: sum.level ?? "",
      set_mayhem: sum.mayhem_level ?? 0,
      set_skill_points: sum.skill_points ?? "",
      set_money: sum.money ?? "",
      set_eridium: sum.eridium ?? "",
      set_lost_souls: sum.lost_souls ?? 0,
      set_save_guid: sum.save_guid ?? "",
      set_save_game_id: sum.save_game_id ?? "",
    };
    for (const [k, { input }] of Object.entries(fields)) {
      input.value = vals[k];
      input.dataset.original = String(vals[k]);
      input.disabled = !ready;
    }
    heroGrid.replaceChildren();
    if (sum.hero_stats) {
      for (const [key, label] of Object.entries(HERO_STATS)) {
        heroGrid.append(numberField({ id: key, label, value: sum.hero_stats[key], min: 0, max: 2147483647 }));
      }
    }
    heroCard.classList.toggle("hidden", !sum.hero_stats);
    classSelect.replaceChildren();
    for (const row of sum.class_choices || []) classSelect.add(new Option(row.name, row.path));
    classSelect.value = sum.class_path || classSelect.value;
    classSelect.dataset.original = classSelect.value;
    classSelect.disabled = !ready;
    applyCharBtn.disabled = !ready;
    lvBtn.disabled = !ready;
    for (const b of presetGrid.querySelectorAll("button")) b.disabled = !ready;
    if (sum.level) { lvSlider.value = Math.min(40, sum.level); lvVal.textContent = lvSlider.value; }
    charRawPre.textContent = JSON.stringify(sum, null, 2);
  }

  // ── 2. Gear & Loadouts ───────────────────────────────────────────────
  const gearPane = frame.panes.get("gear");
  const gearSubNav = el("div", "", "ws-subnav");
  const btnSubInv = btn("Inventory, Enchantments & Tiers", () => setGearView("inv"), "cyan");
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

  const shelfPanel = window.StudioUI.createVaultShelfPanel(shelfHost, ctx, "ttwl");
  const gearBench = window.StudioUI.createGearWorkbench(invHost, ctx, {
    game: "ttwl",
    isWonderlands: true,
    showExtraCol: true,
    extraColLabel: "Tier",
    codeColLabel: "WL(…) Code",
    note: "Equip Guns, Melee, Wards, Spells, Armor, Rings and Amulets. A second spell slot depends on your class. Add gear opens the catalog. New gear builds a custom item. If an item needs parts, use Choose parts.",
    hasVaultShelf: true,
    hasProvenanceGuard: true,
    hasLibrary: true,
    libraryEndpoint: "/api/ttwl_library",
    libraryTitle: "Wonderlands Item catalog",
    librarySource: "Items marked Choose parts need parts before you can add them. Check created gear in game.",
    libraryLevelInput: true,
    onPinShelf: (item) => shelfPanel.pinCode(item).catch(ctx.showError),
  });
  const loadouts = window.StudioUI.createLoadoutsPanel(loadHost, ctx, "ttwl");

  // ── 3. Campaign & Overworld ──────────────────────────────────────────
  const visagePanel = window.StudioUI.createVisagePanel(frame.panes.get("visage"), ctx);
  const atlas = window.StudioUI.createWorldAtlas(frame.panes.get("atlas"), ctx, { game: "ttwl" });

  const campPane = frame.panes.get("campaign");
  const campBar = el("div", "", "campaign-toolbar");
  const campTabs = el("nav", "", "bag-tabs", { "aria-label": "Campaign sections" });
  for (const [sec, lbl] of [
    ["missions", "Story Missions"],
    ["travel", "Overworld & Fast Travel"],
    ["challenges", "Challenges"],
    ["echoes", "Lore / ECHO Logs"],
    ["skills", "Skills"],
    ["ammo", "Ammo & Resources"],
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
      game: "ttwl",
      path: ctx.state.game === "ttwl" && ctx.state.kind === "character" && ctx.state.ready
        ? (ctx.state.working || ctx.state.source) : "",
    }),
    onError: ctx.showError,
    apply: ({ game, path, changes }) => ctx.runWrite(async () => {
      if (game !== "ttwl" || path !== (ctx.state.working || ctx.state.source)) return false;
      const working = await ctx.ensureWorking();
      if (!working) return false;
      const res = await api("/api/oak/campaign", { body: { game: "ttwl", path: working, changes } });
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

  // ── 4. Profile & Myth Rank ───────────────────────────────────────────
  const profilePanel = window.StudioUI.createProfilePanel(frame.panes.get("profile"), ctx, {
    game: "ttwl",
    title: "Profile & 28-Node Myth Rank",
    lede: "Edit bank and lost loot upgrades, and spend Myth Points across all four constellations. Skeleton Keys are not changed.",
    showClearLost: true,
    showMaxProfileSDU: true,
  });

  // ── 5. Tools (Duplicate) ─────────────────────────────────────────────
  const toolsPane = frame.panes.get("tools");
  const dupCard = el("div", "", "ws-card");
  dupCard.append(
    el("h3", "Duplicate Fatemaker Save", "ws-card-title"),
    el("p", "Makes a copy of this character in a new save slot.", "muted tiny")
  );
  const dupBtn = btn("Duplicate character…", () => ctx.duplicateOakSave().catch(ctx.showError), "cyan");
  const createBtn = btn("New Fatemaker…", () => ctx.createHunter().catch(ctx.showError), "ghost");
  dupCard.append(el("div", "", "ws-card-actions"));
  dupCard.lastChild.append(dupBtn, createBtn);
  dupCard.insertBefore(el("p", "New Fatemaker creates a level-one character in an unused save slot. To turn the open character into another class, change Class.", "muted tiny"), dupCard.lastChild);
  const studioPanel = window.StudioUI.mountStudioWorkflows(frame.panes.get("studio"), ctx, { game: "ttwl" });

  const playbookHost = el("div");
  const companionHost = el("div");
  const starterPanel = window.StudioUI.createStarterLibraryPanel(starterHost, ctx, "ttwl");
  toolsPane.append(dupCard, playbookHost, companionHost);
  window.StudioUI.createPlatformPlaybooks(playbookHost, ctx);
  window.StudioUI.createCodeCompanion(companionHost, ctx, "ttwl");

  function syncHeader() {
    const sel = ctx.state.selected;
    frame.setEmptyGuide?.(!sel, ctx.state.working, ctx.state.dirty);
    frame.subEl.textContent = sel
      ? `${sel.label} · ${ctx.state.kind === "profile" ? "Account profile" : "Fatemaker"} · ${ctx.state.working ? (ctx.state.dirty ? "Changes ready for review" : "Working copy") : "Open to edit"}`
      : "Select a Wonderlands save from the Save Library, then Open to edit.";
    dupBtn.disabled = !ctx.state.ready || ctx.state.kind !== "character";
    dupBtn.title = dupBtn.disabled
      ? "Open a Fatemaker to duplicate it"
      : "Make a copy of this Fatemaker in a new save slot";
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
      else if (tab === "visage") await visagePanel.load();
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
