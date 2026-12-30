"use strict";

window.StudioWorkspaces = window.StudioWorkspaces || {};

window.StudioWorkspaces.tps = function createTpsWorkspace(root, ctx) {
  const { el, btn, api, formatNum, numberField, modalPrompt, confirmBox, PRESET_DEFS, buildWorkspaceFrame } = window.StudioAPI;

  const frame = buildWorkspaceFrame(root, {
    gameId: "tps",
    title: "Borderlands: The Pre-Sequel",
    badge: "Elpis · Oz Kits & Lasers",
    defaultTab: "character",
    tabs: [
      { id: "character", label: "Vault Hunter" },
      { id: "hybrid", label: "Hybrid Save" },
      { id: "gear", label: "Gear & Loadouts" },
      { id: "skills", label: "Skill Trees" },
      { id: "atlas", label: "World Atlas" },
      { id: "fusion", label: "Fusion" },
      { id: "studio", label: "Studio", title: "Character Transfer and XP Runs" },
      { id: "campaign", label: "Campaign" },
      { id: "profile", label: "Profile & Badass Rank" },
      { id: "tools", label: "Tools" },
    ],
    onTabChange(id) {
      if (id === "hybrid") hybridPanel.load().catch(ctx.showError);
      if (id === "gear") { gearBench.load().catch(ctx.showError); loadouts.load().catch(ctx.showError); if (shelfHost.classList.contains("on")) shelfPanel.load().catch(ctx.showError); if (starterHost.classList.contains("on")) starterPanel.load().catch(ctx.showError); }
      if (id === "skills") skillTreeCtrl.load().catch(ctx.showError);
      if (id === "atlas") atlas.load().catch(ctx.showError);
      if (id === "fusion") fusionPanel.load();
      if (id === "studio") studioPanel.load().catch(ctx.showError);
      if (id === "campaign") campaignCtrl.load().catch(ctx.showError);
      if (id === "profile") profilePanel.load().catch(ctx.showError);
    },
  });

  // ── 1. Vault Hunter Tab ──────────────────────────────────────────────
  const charPane = frame.panes.get("character");
  const heroStats = el("div", "", "ws-kpi-grid");

  const charCard = el("div", "", "ws-card");
  charCard.append(
    el("h3", "Character Stats & Currencies", "ws-card-title"),
    el("p", "The normal Pre-Sequel level cap is 70. You can still write a level up to 99999.", "muted tiny"),
  );
  const charGrid = el("div", "", "form-grid");
  const fields = {
    set_name: makeField("Name", "text", { maxlength: 32 }),
    set_level: makeField("Level", "number", { min: 1, max: 99999 }),
    set_skill_points: makeField("Skill Points", "number", { min: 0, max: 2147483647 }),
    set_money: makeField("Cash", "number", { min: 0, max: 2147483647 }),
    set_eridium: makeField("Moonstones", "number", { min: 0, max: 2147483647 }),
  };
  for (const f of Object.values(fields)) charGrid.append(f.label);
  const classLabel = el("label", "Class");
  const classSelect = el("select", "", "input", { "aria-label": "Vault Hunter class" });
  classLabel.append(classSelect);
  charGrid.append(classLabel);

  // Black Market SDUs (including 10th Laser SDU!)
  const sduCard = el("div", "", "ws-card");
  sduCard.append(el("h3", "Black Market upgrades (including lasers)", "ws-card-title"));
  const sduGrid = el("div", "", "form-grid");
  sduCard.append(sduGrid);

  const applyCharBtn = btn("Apply Vault Hunter & upgrade edits", applyCharacter, "cyan");
  const charActions = el("div", "", "ws-card-actions");
  charActions.append(applyCharBtn);
  charCard.append(charGrid, charActions);

  // Presets
  const presetCard = el("div", "", "ws-card");
  presetCard.append(el("h3", "Quick Presets & Unlocks", "ws-card-title"));
  const lvRow = el("div", "", "level-row");
  const lvSlider = el("input", "", "", { type: "range", min: 1, max: 70, value: 70 });
  const lvVal = el("span", "70", "mono");
  lvSlider.oninput = () => { lvVal.textContent = lvSlider.value; };
  const lvBtn = btn("Set Level", () => ctx.applySimple({ set_level: Number(lvSlider.value) }), "cyan");
  lvRow.append(el("label", "Quick Level"), lvSlider, lvVal, lvBtn);

  const presetGrid = el("div", "", "chip-grid");
  const TPS_PRESETS = [
    "max_money", "max_premium", "max_skills", "unlock_tvhm", "unlock_uvhm_tps",
    "unlock_slots_tps", "max_backpack", "max_bank_tps",
    "max_ammo_tps", "refill_ammo_tps", "items_to_level", "dedupe_backpack",
  ];
  for (const key of TPS_PRESETS) {
    const def = window.StudioAPI.characterPreset("tps",key);
    if (!def) continue;
    presetGrid.append(btn(def[0], () => ctx.applySimple(def[1], {label:def[0]}), "ghost chip"));
  }
  presetCard.append(lvRow, presetGrid);
  const vehicleUnlocks = el("div", "", "chip-grid");
  presetCard.append(el("p", "Vehicle unlocks add any missing vehicle type with its standard skins.", "muted tiny"), vehicleUnlocks);


  const charRaw = el("details", "", "raw-details");
  const charRawPre = el("pre", "", "meta-box");
  charRaw.append(el("summary", "All character details"), charRawPre);
  charPane.append(heroStats, charCard, sduCard, presetCard, charRaw);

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
    const changedSdus = [...sduGrid.querySelectorAll("input")].filter((i) => i.value !== i.dataset.original);
    if (changedSdus.length) {
      if (!changedSdus.every((i) => i.reportValidity())) return;
      actions.tps_sdu_ranks = {};
      for (const inp of changedSdus) actions.tps_sdu_ranks[inp.name] = Number(inp.value);
    }
    if (classSelect.value && classSelect.value !== classSelect.dataset.original) {
      actions.set_class = classSelect.value;
    }
    if (!Object.keys(actions).length) {
      await modalPrompt("Nothing to apply", "Change at least one character or upgrade field first.", "", { input: false });
      return;
    }
    if (actions.set_level > 70) {
      const ok = await confirmBox("Level above 70", `Set level ${actions.set_level}? The normal Pre-Sequel cap is 70.`);
      if (!ok) return;
    }
    await ctx.applySimple(actions);
  }

  function renderCharacter() {
    const sum = ctx.state.summary || {};
    const ready = ctx.state.ready && ctx.state.kind === "character";
    heroStats.replaceChildren();
    const kpis = [
      ["Vault Hunter", sum.name || "—"],
      ["Class", sum.character_class || sum.class_name || sum.class || "—"],
      ["Level", sum.level ?? "—"],
      ["Cash", formatNum(sum.money)],
      ["Moonstones", formatNum(sum.eridium)],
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
    };
    for (const [k, { input }] of Object.entries(fields)) {
      input.value = vals[k];
      input.dataset.original = String(vals[k]);
      input.disabled = !ready;
    }
    sduGrid.replaceChildren(...(sum.sdus || []).map((f) => numberField({ ...f, min: 0 })));
    sduCard.classList.toggle("hidden", !(sum.sdus || []).length);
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
    lvBtn.disabled = !ready;
    for (const b of presetGrid.querySelectorAll("button")) b.disabled = !ready;
    if (sum.level) { lvSlider.value = Math.min(70, sum.level); lvVal.textContent = lvSlider.value; }
    charRawPre.textContent = JSON.stringify(sum, null, 2);
  }

  // ── 2. Gear & Loadouts Tab ───────────────────────────────────────────
  const gearPane = frame.panes.get("gear");
  const gearSubNav = el("div", "", "ws-subnav");
  const btnSubInv = btn("Inventory & part editor", () => setGearView("inv"), "cyan");
  const btnSubLoad = btn("Named Loadouts", () => setGearView("loadouts"), "ghost");
  const btnSubLibrary = btn("Saved packs", () => setGearView("library"), "ghost");
  const btnSubShelf = btn("My shelf", () => setGearView("shelf"), "ghost");
  btnSubLibrary.title = "Add gear from saved packs or from your other saves";
  btnSubShelf.title = "Reuse gear saved on this PC";
  gearSubNav.append(btnSubInv, btnSubLoad, btnSubShelf, btnSubLibrary);
  const invHost = el("div", "", "ws-subpane on");
  const loadHost = el("div", "", "ws-subpane");
  const starterHost = el("div", "", "ws-subpane");
  const shelfHost = el("div", "", "ws-subpane");
  const shelfPanel = window.StudioUI.createVaultShelfPanel(shelfHost, ctx, "tps");
  gearPane.append(gearSubNav, invHost, loadHost, shelfHost, starterHost);

  function setGearView(view) {
    btnSubInv.className = `btn ${view === "inv" ? "cyan" : "ghost"}`;
    btnSubLoad.className = `btn ${view === "loadouts" ? "cyan" : "ghost"}`;
    btnSubLibrary.className = `btn ${view === "library" ? "cyan" : "ghost"}`;
    btnSubShelf.className = "btn " + (view === "shelf" ? "cyan" : "ghost");
    shelfHost.classList.toggle("on", view === "shelf");
    if (view === "shelf") shelfPanel.load().catch(ctx.showError);
    invHost.classList.toggle("on", view === "inv");
    loadHost.classList.toggle("on", view === "loadouts");
    starterHost.classList.toggle("on", view === "library");
    if (view === "loadouts") loadouts.load().catch(ctx.showError);
    if (view === "library") starterPanel.load().catch(ctx.showError);
  }

  const gearBench = window.StudioUI.createGearWorkbench(invHost, ctx, {
    game: "tps",
    hasLibrary: true,
    libraryEndpoint: "/api/tps_library",
    libraryTitle: "Pre-Sequel Item catalog",
    librarySource: "Search by gear, maker, element or DLC. Choose a level from 1 to 70. DLC gear may need that DLC.",
    libraryLevelInput: true,
    hasVaultShelf: true,
    onPinShelf: (item) => shelfPanel.pinCode(item).catch(ctx.showError),
    codeColLabel: "BLOZ(…) Code",
    note: "Add gear opens the catalog. New weapon and New item build custom gear. Import item codes adds a code you already have. You can equip shields, grenades, Oz Kits and class mods that fit your character.",
  });
  const loadouts = window.StudioUI.createLoadoutsPanel(loadHost, ctx, "tps");

  // ── 3. Visual Skill Trees Tab ────────────────────────────────────────
  const skillsPane = frame.panes.get("skills");
  const skillBar = el("div", "", "campaign-toolbar");
  const skillStatus = el("p", "", "muted tiny", { role: "status" });
  const skillApply = btn("Apply skill tree edits", null, "cyan", { disabled: true });
  skillBar.append(skillStatus, skillApply);
  const skillHost = el("div");
  skillsPane.append(skillBar, skillHost);

  const applyWillowCampaign = ({ game, path, changes }) => ctx.runWrite(async () => {
    if (game !== "tps" || path !== (ctx.state.working || ctx.state.source)) return false;
    const working = await ctx.ensureWorking();
    if (!working) return false;
    const res = await api("/api/willow/campaign", { body: { game: "tps", path: working, changes } });
    if (!res.ok) {
      await modalPrompt("Campaign edits were not applied", res.error, "", { input: false });
      return false;
    }
    ctx.recordChanges(res);
    await ctx.refreshInspect(working);
    ctx.status("Pre-Sequel edits applied");
    return true;
  });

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
      game: "tps",
      path: ctx.state.game === "tps" && ctx.state.kind === "character" && ctx.state.ready
        ? (ctx.state.working || ctx.state.source) : "",
    }),
    onError: ctx.showError,
    apply: applyWillowCampaign,
  });

  const hybridPanel = window.StudioUI.createTpsHybrid(frame.panes.get("hybrid"), ctx, applyWillowCampaign);

  // ── 4. Campaign Tab ──────────────────────────────────────────────────
  const atlas = window.StudioUI.createWorldAtlas(frame.panes.get("atlas"), ctx, { game: "tps" });
  const fusionPanel = window.StudioUI.createFusionPanel(frame.panes.get("fusion"), ctx);
  const studioPanel = window.StudioUI.mountStudioWorkflows(frame.panes.get("studio"), ctx, { game: "tps" });

  const campPane = frame.panes.get("campaign");
  const campBar = el("div", "", "campaign-toolbar");
  const campTabs = el("nav", "", "bag-tabs", { "aria-label": "Campaign sections" });
  for (const [sec, lbl] of [
    ["missions", "Missions"],
    ["travel", "Fast Travel (Per Playthrough)"],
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
      game: "tps",
      path: ctx.state.game === "tps" && ctx.state.kind === "character" && ctx.state.ready
        ? (ctx.state.working || ctx.state.source) : "",
    }),
    onError: ctx.showError,
    apply: applyWillowCampaign,
  });

  // ── 5. Profile & Badass Rank Tab ─────────────────────────────────────
  const profilePanel = window.StudioUI.createProfilePanel(frame.panes.get("profile"), ctx, {
    game: "tps",
    title: "Profile & Badass Rank",
    showMaxBl2Profile: true,
    lede: "Edit Badass Rank, tokens and all 14 stat bonuses on your account profile. Golden Keys are not changed.",
  });
  const toolsPane = frame.panes.get("tools");
  const createCard = el("div", "", "ws-card");
  createCard.append(el("h3", "New Vault Hunter", "ws-card-title"), el("p", "Creates a level-one character, including Aurelia, in an unused save slot. Your other characters are not changed.", "muted tiny"));
  const createBtn = btn("New character…", () => ctx.createHunter().catch(ctx.showError), "cyan");
  createCard.append(el("div", "", "ws-card-actions"));
  createCard.lastChild.append(createBtn);
  const playbookHost = el("div");
  toolsPane.append(createCard, playbookHost);
  const starterPanel = window.StudioUI.createStarterLibraryPanel(starterHost, ctx, "tps");
  window.StudioUI.createPlatformPlaybooks(playbookHost, ctx);

  function syncHeader() {
    const sel = ctx.state.selected;
    frame.setEmptyGuide?.(!sel, ctx.state.working, ctx.state.dirty);
    frame.subEl.textContent = sel
      ? `${sel.label} · ${ctx.state.kind === "profile" ? "Account profile" : "Character save"} · ${ctx.state.working ? (ctx.state.dirty ? "Changes ready for review" : "Working copy") : "Open to edit"}`
      : "Select a Pre-Sequel save from the Save Library, then Open to edit.";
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
        await loadouts.load(); if (shelfHost.classList.contains("on")) await shelfPanel.load();
        if (starterHost.classList.contains("on")) await starterPanel.load();
      }
      else if (tab === "hybrid") await hybridPanel.load();
      else if (tab === "skills") await skillTreeCtrl.load();
      else if (tab === "atlas") await atlas.load();
      else if (tab === "fusion") fusionPanel.load();
      else if (tab === "studio") await studioPanel.load();
      else if (tab === "campaign") await campaignCtrl.load();
      else if (tab === "profile") await profilePanel.load();
    },
    unmount() {
      root.replaceChildren();
    },
  };
};

window.StudioUI.createTpsHybrid = function(host, ctx, apply) {
  const { el, btn, api } = window.StudioAPI;
  let request = 0;
  const current = () => ctx.state.game === "tps" && ctx.state.kind === "character" && ctx.state.ready &&
    (ctx.state.working || ctx.state.source);
  const check = () => el("input", "", "", { type: "checkbox" });
  const fmt = n => n.toLocaleString("en-US");
  async function load() {
    const token = ++request, path = current();
    host.replaceChildren(el("p", path ? "Reading missions…" : "Open a Pre-Sequel character first.", "muted"));
    if (!path) return;
    const data = await api("/api/tps/hybrid?path=" + encodeURIComponent(path));
    if (token !== request || current() !== path) return;
    if (!data.ok) { host.replaceChildren(el("p", data.error || "The missions in this save could not be read.")); return; }
    const overview = el("section", "", "ws-card");
    overview.append(el("h2", "Hybrid save · The Pre-Sequel"),
      el("p", "Level " + data.level + " · " + fmt(data.xp) + " XP · " + data.completed + " completed playthroughs · Current playthrough " + (data.active + 1)),
      el("p", "Most players keep a hybrid save as a backup and load it again for each run. The game can remove modded gear after you save or reload. Extra playthroughs already in the save are kept.", "muted tiny"));
    const tables = el("details");
    tables.open = data.tables.length > 3;
    tables.append(el("summary", data.tables.length + " playthroughs in this save"));
    for (const t of data.tables) {
      tables.append(el("p", "Index " + t.index + " · Stored ID " + (t.stored ?? "absent") + " · " + t.count + " missions · " + t.ready + " ready · " + t.pending + " pending rewards", "muted"));
      if (t.toro && t.index === 3) tables.append(el("p", "Torgue-o! Torgue-o! · " + (t.toro.status === 3 ? "ready" : "status " + t.toro.status) + " · stage " + fmt(t.toro.stage) + " · objectives " + t.toro.objectives.join(", ")));
    }
    overview.append(tables);
    const xp = el("section", "", "ws-card"), boost = check();
    const extraReady = data.rearm || data.restore;
    const supported = extraReady || (data.tables.length >= 1 && data.tables.length <= 3);
    boost.disabled = !supported;
    boost.checked = supported;
    const boostLabel = el("label", extraReady ? (data.rearm ? "Reset the Torgue-o! Torgue-o! turn-in" : "Ready the Torgue-o! Torgue-o! turn-in") : "Prepare fourth playthrough");
    boost.setAttribute("aria-label", boostLabel.textContent);
    boostLabel.append(boost);
    xp.append(el("h3", "Extra playthrough"),
      boostLabel,
      el("p", data.rearm ? "Makes Torgue-o! Torgue-o! ready to turn in again on the extra playthrough." : data.restore ? "Makes Torgue-o! Torgue-o! ready to turn in again on the extra playthrough." : supported ? "Gets Torgue-o! Torgue-o! ready to turn in at Springs' bounty board or the Torgue rocket, on an extra level 497 playthrough." : "Needs one to three normal playthroughs, or an extra playthrough made this way. Other extra playthroughs are left alone."),
      el("p", "Your playthrough progress stays the same. The game works out the reward. Use a spare private copy.", "muted"));
    const footer = el("section", "", "ws-card"), message = el("p", "", "muted", { role: "status" });
    const actions = el("div", "", "ws-card-actions");
    let busy = false;
    const save = btn("Apply to this save", async () => {
      if (busy || !supported || !boost.checked || current() !== path || token !== request) return;
      busy = true; save.disabled = true;
      try {
        if ((await apply({ game: "tps", path, changes: { revision: data.revision, tps_hybrid: { boost: boost.checked, rearm: data.rearm, restore: data.restore } } })) === true) {
          if (token === request) await load();
          if (current()) ctx.status("Hybrid applied. Export a copy before you play so you can use it again.");
        }
      } catch (e) { message.textContent = e.message; }
      finally { busy = false; save.disabled = !boost.checked; }
    }, "cyan");
    save.disabled = !supported;
    boost.onchange = () => { save.disabled = busy || !supported || !boost.checked; };
    const snapshot = btn("Export reusable copy", async () => {
      if (current() !== path) return;
      try { await ctx.exportSave(); } catch (e) { ctx.showError(e); }
    });
    snapshot.disabled = !ctx.state.working;
    if (!supported && data.tables[3]?.toro?.status === 3 && data.tables[3].toro.stage === data.stage) {
      boostLabel.firstChild.textContent = "Turn-in already ready";
      xp.querySelector("p").textContent = "Torgue-o! Torgue-o! is ready at level 497. Export a copy before you play and keep it safe.";
    } else if (supported && !extraReady && data.tables.length < 3) {
      xp.append(el("p","Studio will copy your latest missions into " + (3-data.tables.length) + " missing playthroughs before adding the fourth run.","muted"));
    }
    actions.append(save, snapshot);
    footer.append(actions, message, el("p", "You can Undo this in Review. Export it under a new name and keep that copy safe.", "muted tiny"));
    host.replaceChildren(overview, xp, footer);
  }
  return { load };
};
