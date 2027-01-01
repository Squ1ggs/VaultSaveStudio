"use strict";

window.StudioWorkspaces = window.StudioWorkspaces || {};

window.StudioWorkspaces.aodk = function createAodkWorkspace(root, ctx) {
  const { el, btn, api, formatNum, modalPrompt, confirmBox, PRESET_DEFS, buildWorkspaceFrame } = window.StudioAPI;

  const frame = buildWorkspaceFrame(root, {
    gameId: "aodk",
    title: "Assault on Dragon Keep",
    badge: "One-shot Adventure · Level 35",
    defaultTab: "character",
    tabs: [
      { id: "character", label: "Vault Hunter" },
      { id: "gear", label: "Gear & Loadouts" },
      { id: "skills", label: "Skill Trees" },
      { id: "atlas", label: "World Atlas" },
      { id: "campaign", label: "Campaign" },
      { id: "studio", label: "Studio", title: "Character Transfer and XP Runs" },
      { id: "profile", label: "Profile & Badass Rank" },
      { id: "tools", label: "Tools" },
    ],
    onTabChange(id) {
      if (id === "gear") { gearBench.load().catch(ctx.showError); loadouts.load().catch(ctx.showError); if (shelfHost.classList.contains("on")) shelfPanel.load().catch(ctx.showError); if (starterHost.classList.contains("on")) starterPanel.load().catch(ctx.showError); }
      if (id === "skills") skillTreeCtrl.load().catch(ctx.showError);
      if (id === "atlas") atlas.load().catch(ctx.showError);
      if (id === "campaign") campaignCtrl.load().catch(ctx.showError);
      if (id === "studio") studioPanel.load().catch(ctx.showError);
      if (id === "profile") profilePanel.load().catch(ctx.showError);
      if (id === "tools") { /* Saved packs live on Items. */ }
    },
  });

  const charPane = frame.panes.get("character");
  const heroStats = el("div", "", "ws-kpi-grid");
  const backpackCard = el("div", "", "ws-card");
  const backpackList = el("div", "", "ws-stack-sm");
  backpackCard.append(
    el("h3", "Backpack", "ws-card-title"),
    el("p", "Gear on this character. Full item cards and the catalog are on Gear & Loadouts.", "muted tiny"),
    backpackList,
  );
  const charCard = el("div", "", "ws-card");
  const aodkValidate = el("p", "", "muted tiny", { role: "status" });
  charCard.append(
    el("h3", "Character Stats", "ws-card-title"),
    el("p", "The normal level cap in Assault on Dragon Keep is 35. You can go up to 99999, but gear only works when its level is at or below the character's.", "muted tiny"),
    aodkValidate
  );
  const charGrid = el("div", "", "form-grid");
  const fields = {
    set_name: makeField("Name", "text", { maxlength: 32 }),
    set_level: makeField("Level", "number", { min: 1, max: 99999 }),
    set_skill_points: makeField("Skill Points", "number", { min: 0, max: 2147483647 }),
    set_money: makeField("Cash", "number", { min: 0, max: 2147483647 }),
    set_eridium: makeField("Eridium", "number", { min: 0, max: 2147483647 }),
    set_seraph: makeField("Seraph Crystals", "number", { min: 0, max: 2147483647 }),
  };
  for (const f of Object.values(fields)) charGrid.append(f.label);
  const classLabel = el("label", "Class");
  const classSelect = el("select", "", "input", { "aria-label": "Vault Hunter class" });
  classLabel.append(classSelect);
  charGrid.append(classLabel);
  const applyCharBtn = btn("Apply Vault Hunter edits", applyCharacter, "cyan");
  const upgrades = el("details", "", "raw-details");
  const sduGrid = el("div", "", "form-grid");
  upgrades.append(el("summary", "Black Market upgrades"), el("p",
    "Shown when this save has storage upgrades. Ammo goes from 0 to 7. Backpack and bank go from 0 to 9.", "muted tiny"), sduGrid);
  charCard.append(charGrid, upgrades, el("div", "", "ws-card-actions"));
  charCard.lastChild.append(applyCharBtn);

  const presetCard = el("div", "", "ws-card");
  presetCard.append(el("h3", "Quick Presets", "ws-card-title"));
  const lvRow = el("div", "", "level-row");
  const lvSlider = el("input", "", "", { type: "range", min: 1, max: 35, value: 35 });
  const lvVal = el("span", "35", "mono");
  lvSlider.oninput = () => { lvVal.textContent = lvSlider.value; };
  const lvBtn = btn("Set Level", () => ctx.applySimple({ set_level: Number(lvSlider.value) }, { label: `Level ${lvSlider.value}` }), "cyan");
  lvRow.append(el("label", "Quick Level"), lvSlider, lvVal, lvBtn);
  const presetGrid = el("div", "", "chip-grid");
  for (const key of ["max_money", "max_premium", "max_skills", "max_backpack", "unlock_tvhm", "items_to_level", "dedupe_backpack"]) {
    const def = window.StudioAPI.characterPreset("aodk",key);
    if (!def) continue;
    presetGrid.append(btn(def[0], () => ctx.applySimple(def[1], { label: def[0] }), "ghost chip"));
  }
  presetCard.append(lvRow, presetGrid);
  const boostInfo = "Creates a separate level 99,999 local character in the source format with True Vault Hunter selected. This extra playthrough may appear in the game menu. Targets stage 35 for lower saved regions and missions in this run. Kills and missions may give slightly more XP, not instant levels. The game can reset scaling. No guaranteed lobby XP or OP levels.";
  const boost = btn("Add boosted XP save", async () => {
    const source = ctx.state.working || ctx.state.selected?.path;
    if (!source || !ctx.state.ready || ctx.state.kind !== "character") return;

    const confirmed = await confirmBox(
      "Create a boosted Dragon Keep copy?",
      boostInfo + "\n\nStudio will add this as the next free save slot. Your current character stays unchanged."
    );
    if (!confirmed) return;
    if (ctx.state.game !== "aodk" || source !== (ctx.state.working || ctx.state.selected?.path)) return;

    const result = await ctx.runWrite(() => api("/api/aodk/boost", { body: { source } }));
    if (!result?.ok) {
      return modalPrompt("Could not add the save", result?.error || "Try again with this character open.", "", { input: false });
    }

    ctx.status("Created " + result.path);
    const openCopy = await confirmBox(
      "Boosted copy created",
      result.path + "\n\nRegions raised: " + result.regions + " · Missions raised: " + result.missions + ". Only stored stages can be changed.\n\nOpen this copy now?"
    );
    if (openCopy) await ctx.openCreatedCharacter("aodk", result);
  }, "cyan", { title: boostInfo, disabled: true });
  const boostRow = el("div","","ws-card-actions");
  boostRow.append(boost,el("span","New local slot · Level 99,999 · Experimental XP scaling","muted tiny"));
  charPane.append(heroStats, boostRow, charCard, presetCard, backpackCard);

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
      if (input.value === input.dataset.original) continue;
      if (!input.reportValidity()) return;
      (actions.aodk_sdu_ranks ||= {})[input.name] = Number(input.value);
    }
    if (classSelect.value && classSelect.value !== classSelect.dataset.original) {
      actions.set_class = classSelect.value;
    }
    if (!Object.keys(actions).length) {
      await modalPrompt("Nothing to apply", "Change at least one character field first.", "", { input: false });
      return;
    }
    if (actions.set_level > 35) {
      const ok = await confirmBox("Level above 35", `Set level ${actions.set_level}? The normal Assault on Dragon Keep cap is 35. Gear above the character's level can't be used.`);
      if (!ok) return;
    }
    await ctx.applySimple(actions);
  }

  function renderCharacter() {
    const sum = ctx.state.summary || {};
    const ready = ctx.state.ready && ctx.state.kind === "character";
    heroStats.replaceChildren();
    for (const [label, value] of [
      ["Level", sum.level ?? "—"],
      ["Cash", formatNum(sum.money)],
      ["Eridium", formatNum(sum.eridium ?? sum.premium)],
      ["Skill pts", formatNum(sum.skill_points)],
      ["Backpack", ready ? String((ctx.state.items || []).filter((item) => (item.bag || "backpack") === "backpack").length) : "—"],
    ]) {
      const kpi = el("div", "", "ws-kpi");
      kpi.append(el("span", label, "ws-kpi-label"), el("strong", String(value ?? "—"), "ws-kpi-value"));
      heroStats.append(kpi);
    }
    backpackList.replaceChildren();
    const gear = (ctx.state.items || []).filter((item) => (item.bag || "backpack") === "backpack");
    if (!ready) {
      backpackList.append(el("p", "Open an Assault on Dragon Keep character to see backpack gear.", "muted tiny"));
    } else if (!gear.length) {
      backpackList.append(el("p", "This backpack is empty.", "muted tiny"));
    } else {
      for (const item of gear) {
        const row = el("div", "", "ws-kpi");
        row.append(
          el("span", item.name || item.label || "Item", "ws-kpi-label"),
          el("strong", `Lv ${item.level ?? "—"}`, "ws-kpi-value"),
        );
        backpackList.append(row);
      }
    }
    const map = {
      set_name: sum.name, set_level: sum.level, set_skill_points: sum.skill_points,
      set_money: sum.money, set_eridium: sum.eridium ?? sum.premium, set_seraph: sum.seraph ?? 0,
    };
    for (const [key, val] of Object.entries(map)) {
      const input = fields[key].input;
      input.value = val ?? "";
      input.dataset.original = input.value;
      input.disabled = !ready;
    }
    classSelect.replaceChildren();
    for (const row of sum.class_choices || []) classSelect.add(new Option(row.name, row.path));
    classSelect.value = sum.class_path || classSelect.value;
    classSelect.dataset.original = classSelect.value;
    classSelect.disabled = !ready;
    upgrades.hidden = !(sum.sdus || []).length;
    sduGrid.replaceChildren(...(sum.sdus || []).map(window.StudioAPI.numberField));
    boost.disabled = !ready;
    applyCharBtn.disabled = !ready;
    for (const b of presetGrid.querySelectorAll("button")) b.disabled = !ready;
  }

  const gearPane = frame.panes.get("gear");
  const gearSubNav = el("div", "", "ws-subnav");
  const btnSubInv = btn("Inventory", () => setGearView("inv"), "cyan");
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
  const shelfPanel = window.StudioUI.createVaultShelfPanel(shelfHost, ctx, "aodk");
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
    game: "aodk",
    hasVaultShelf: true,
    onPinShelf: (item) => shelfPanel.pinCode(item).catch(ctx.showError),
    codeColLabel: "Item code",
    note: "Add gear opens the catalog. New weapon and New item build custom gear. Import item codes adds a code you already have. Gear stays at or below level 35 unless you raise the character's level.",
    hasLibrary: true,
    libraryEndpoint: "/api/aodk_library",
    libraryTitle: "Dragon Keep Item catalog",
    librarySource: "Borderlands 2 gear plus Creeper, Cluster Fun, Bigg Thumppr and Stray Kite · Choose a level from 1 to 35.",
    libraryLevelInput: true,
  });
  const loadouts = window.StudioUI.createLoadoutsPanel(loadHost, ctx, "aodk");

  const skillHost = frame.panes.get("skills");
  const skillApply = btn("Apply skill tree edits", null, "cyan", { disabled: true });
  const skillStatus = el("p", "", "muted tiny", { role: "status" });
  const skillBar = el("div", "", "campaign-toolbar");
  skillBar.append(skillApply);
  skillHost.append(skillBar, skillStatus, el("div"));
  const skillTreeCtrl = window.createWillowCampaign({
    api, confirm: confirmBox, host: skillHost.lastChild, applyButton: skillApply, notice: skillStatus,
    tabs: null, lockSection: "skills", initialSection: "skills",
    context: () => ({
      game: "aodk",
      path: ctx.state.game === "aodk" && ctx.state.kind === "character" && ctx.state.ready
        ? (ctx.state.working || ctx.state.source) : "",
    }),
    onError: ctx.showError,
    apply: ({ game, path, changes }) => ctx.runWrite(async () => {
      if (game !== "aodk" || path !== (ctx.state.working || ctx.state.source)) return false;
      const working = await ctx.ensureWorking();
      if (!working) return false;
      const res = await api("/api/willow/campaign", { body: { game: "aodk", path: working, changes } });
      if (!res.ok) {
        await modalPrompt("Skill edits were not applied", res.error, "", { input: false });
        return false;
      }
      ctx.recordChanges(res);
      await ctx.refreshInspect(working);
      ctx.status("Skill tree edits applied");
      return true;
    }),
  });

  const atlas = window.StudioUI.createWorldAtlas(frame.panes.get("atlas"), ctx, { game: "aodk" });

  const campPane = frame.panes.get("campaign");
  const campBar = el("div", "", "campaign-toolbar");
  const campTabs = el("nav", "", "bag-tabs", { "aria-label": "Campaign sections" });
  for (const [sec, lbl] of [
    ["missions", "Missions"], ["travel", "Fast Travel"], ["challenges", "Challenges"],
    ["skills", "Skill Ranks"], ["ammo", "Ammo"], ["details", "Save Details"],
  ]) campTabs.append(el("button", lbl, "btn ghost", { type: "button", "data-section": sec }));
  const campApply = btn("Apply campaign edits", null, "cyan", { disabled: true });
  campBar.append(campTabs, campApply);
  const campStatus = el("p", "", "muted tiny", { role: "status" });
  const campHost = el("div");
  campPane.append(campBar, campStatus, campHost);
  const campaignCtrl = window.createWillowCampaign({
    api, confirm: confirmBox, host: campHost, applyButton: campApply, notice: campStatus,
    tabs: campTabs, initialSection: "missions",
    context: () => ({
      game: "aodk",
      path: ctx.state.game === "aodk" && ctx.state.kind === "character" && ctx.state.ready
        ? (ctx.state.working || ctx.state.source) : "",
    }),
    onError: ctx.showError,
    apply: ({ game, path, changes }) => ctx.runWrite(async () => {
      if (game !== "aodk" || path !== (ctx.state.working || ctx.state.source)) return false;
      const working = await ctx.ensureWorking();
      if (!working) return false;
      const res = await api("/api/willow/campaign", { body: { game: "aodk", path: working, changes } });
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

  const profilePanel = window.StudioUI.createProfilePanel(frame.panes.get("profile"), ctx, {
    game: "aodk",
    title: "Profile & Badass Rank",
    lede: "Edit Badass Rank, tokens and bonuses on your Assault on Dragon Keep account profile. Token writes stop at 62,530. Stats can go up to 9,975,792.3, with a warning. You can use the full max at your own caution. Golden Keys are not changed.",
    showWillowPreset: true,
  });
  const studioPanel = window.StudioUI.mountStudioWorkflows(frame.panes.get("studio"), ctx, { game: "aodk" });
  const toolsPane = frame.panes.get("tools");
  const createCard = el("div", "", "ws-card");
  createCard.append(el("h3", "New Vault Hunter", "ws-card-title"), el("p", "Creates a level-one character in an unused save slot. Your other characters are not changed.", "muted tiny"));
  const createBtn = btn("New character…", () => ctx.createHunter().catch(ctx.showError), "cyan");
  createCard.append(el("div", "", "ws-card-actions"));
  createCard.lastChild.append(createBtn);
  const playbookHost = el("div");
  toolsPane.append(createCard, playbookHost);
  const starterPanel = window.StudioUI.createStarterLibraryPanel(starterHost, ctx, "aodk");
  window.StudioUI.createPlatformPlaybooks(playbookHost, ctx);

  function syncHeader() {
    const sel = ctx.state.selected;
    frame.setEmptyGuide?.(!sel, ctx.state.working, ctx.state.dirty);
    frame.subEl.textContent = sel
      ? `${sel.label} · ${ctx.state.kind === "profile" ? "Account profile" : "Character save"} · ${ctx.state.working ? (ctx.state.dirty ? "Changes ready for review" : "Working copy") : "Open to edit"}`
      : "Select an Assault on Dragon Keep save from the Save Library, then Open to edit.";
  }

  return {
    onUpdate() { syncHeader(); renderCharacter(); },
    async onSaveLoaded() {
      syncHeader();
      renderCharacter();
      if (ctx.state.kind === "profile" && frame.getTab() === "character") frame.setTab("profile");
      const path = ctx.state.working || ctx.state.source;
      if (path && ctx.state.kind === "character") {
        try {
          const report = await api(`/api/aodk/validate?path=${encodeURIComponent(path)}`);
          const bits = [];
          if (report.issues?.length) bits.push(`Problems found: ${report.issues.join("; ")}`);
          if (report.warnings?.length) bits.push(`Check: ${report.warnings.join("; ")}`);
          aodkValidate.textContent = bits.join(" · ")
            || `No problems found · level ${report.level ?? "—"} of ${report.maxLevel}`;
        } catch (err) {
          aodkValidate.textContent = "This character could not be checked.";
        }
      } else {
        aodkValidate.textContent = "Open an Assault on Dragon Keep character to check it for problems.";
      }
      const tab = frame.getTab();
      if (tab === "gear") { await gearBench.load(); await loadouts.load(); if (shelfHost.classList.contains("on")) await shelfPanel.load(); if (starterHost.classList.contains("on")) await starterPanel.load(); }
      else if (tab === "skills") await skillTreeCtrl.load();
      else if (tab === "atlas") await atlas.load();
      else if (tab === "campaign") await campaignCtrl.load();
      else if (tab === "studio") await studioPanel.load();
      else if (tab === "profile") await profilePanel.load();
      else if (tab === "tools") { /* Saved packs live on Items. */ }
    },
    unmount() { root.replaceChildren(); },
  };
};
