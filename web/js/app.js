(() => {
  const GAMES_META = {
    bl1: ["BL1", "Borderlands"],
    bl2: ["BL2", "Borderlands 2"],
    tps: ["TPS", "The Pre-Sequel"],
    bl3: ["BL3", "Borderlands 3"],
    ttwl: ["WL", "Wonderlands"],
    bl4: ["BL4", "Borderlands 4"],
  };
  const GEAR_TIERS = ["Regular", "Chaotic", "Volatile", "Primordial", "Ascended"];
  const HERO_STATS = { strength: "Strength", dexterity: "Dexterity", intelligence: "Intelligence",
    wisdom: "Wisdom", constitution: "Constitution", luck: "Attunement" };

  const PRESET_DEFS = {
    max_money: ["Max money", { max_money: true }],
    max_premium: ["Max currency", { max_eridium: true, max_moonstone: true }],
    max_skills: ["Max skill points", { max_skill_points: true }],
    max_backpack: ["Max backpack / SDU", { max_backpack: true, unlock_sdu: true }],
    unlock_mayhem: ["Unlock Mayhem 10", { unlock_mayhem: true }],
    unlock_tvhm: ["Unlock TVHM / PT2", { unlock_tvhm: true }],
    items_to_level: ["Match ALL item levels to character", { items_to_level: true }],
    dedupe_backpack: ["De-dupe backpack serials", { dedupe_items: true, bag: "backpack" }],
    duplicate_backpack: ["Duplicate backpack bag", { duplicate_bag: true, bag: "backpack" }],
    randomize_guid: ["Randomize save GUID", { randomize_guid: true }],
    max_ammo_bl4: ["Refill ammo and repkits", { max_ammo_bl4: true }],
    max_sdu_bl4: ["Max all SDUs", { max_sdu_bl4: true }],
    unlock_specialization_bl4: ["Max specialization", { unlock_specialization_bl4: true }],
    unlock_postgame_bl4: ["Unlock postgame tiers", { unlock_postgame_bl4: true }],
    max_ammo_sdus_bl3: ["Max ammo SDUs", { max_ammo_sdus_bl3: true }],
    refill_ammo_bl3: ["Refill ammo", { refill_ammo_bl3: true }],
    unlock_slots_bl3: ["Unlock equipment slots", { unlock_slots_bl3: true }],
    unlock_tvhm_bl3: ["Unlock True Vault Hunter Mode", { unlock_tvhm: true }],
    unlock_uvhm_bl2: ["Unlock Ultimate Vault Hunter Mode", { unlock_uvhm_bl2: true }],
    unlock_slots_bl2: ["Unlock weapon slots", { unlock_slots_bl2: true }],
    max_ammo_bl2: ["Max ammo SDUs and refill", { max_ammo_bl2: true }],
    refill_ammo_bl2: ["Refill ammo", { refill_ammo_bl2: true }],
    max_bank_bl2: ["Max bank SDUs", { max_bank_bl2: true }],
    unlock_uvhm_tps: ["Unlock Ultimate Vault Hunter Mode", { unlock_uvhm_tps: true }],
    unlock_slots_tps: ["Unlock weapon slots", { unlock_slots_tps: true }],
    max_ammo_tps: ["Max ammo SDUs and refill", { max_ammo_tps: true }],
    refill_ammo_tps: ["Refill ammo", { refill_ammo_tps: true }],
    max_bank_tps: ["Max bank SDUs", { max_bank_tps: true }],
    unlock_pt2_bl1: ["Unlock Playthrough 2", { unlock_pt2: true }],
    unlock_slots_bl1: ["Unlock four weapon slots", { unlock_slots_bl1: true }],
    unlock_chaos_ttwl: ["Unlock Chaos 100", { unlock_chaos_ttwl: true }],
    unlock_slots_ttwl: ["Unlock equipment slots", { unlock_slots_ttwl: true }],
    unlock_feat_ttwl: ["Unlock class feat", { unlock_feat_ttwl: true }],
    unlock_multiclass_ttwl: ["Unlock multiclass and respec", { unlock_multiclass_ttwl: true }],
    max_ammo_ttwl: ["Max ammo SDUs and refill", { max_ammo_ttwl: true }],
  };

  const state = {
    game: "bl3",
    folder: "",
    cards: [],
    selected: null,
    working: null,
    source: null,
    kind: "character",
    bags: ["backpack"],
    bag: "backpack",
    items: [],
    focusItem: null,
    siblingProfile: "",
    staged: [],
    cfg: {},
    caps: {},
    gamesMeta: {},
    drafts: new Map(),
    dirty: false,
    sourceChanged: false,
    history: {},
    inspectRequest: 0,
    itemsRequest: 0,
    accountIds: {},
    ready: false,
    busy: false,
  };

  function caps() {
    return state.caps || {};
  }

  function hasCap(key) {
    const c = caps();
    return c[key] !== false && c[key] !== undefined ? !!c[key] : false;
  }

  const $ = (id) => document.getElementById(id);

  async function api(path, opts = {}) {
    const res = await fetch(path, {
      method: opts.method || (opts.body ? "POST" : "GET"),
      headers: opts.body ? { "Content-Type": "application/json" } : undefined,
      body: opts.body ? JSON.stringify(opts.body) : undefined,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok && data && data.error) throw new Error(data.error);
    return data;
  }

  function status(msg) {
    $("statusText").textContent = msg;
  }

  function showError(error) {
    status(error.message || String(error));
  }

  async function runWrite(task) {
    if (state.busy) return;
    state.busy = true;
    try {
      return await task();
    } catch (error) {
      showError(error);
      return { ok: false, error: error.message };
    } finally {
      state.busy = false;
    }
  }

  function pushStage(line) {
    state.staged.push(line);
    renderReview();
    setBadge();
  }

  function applyWorkingStatus(working) {
    state.dirty = working.dirty;
    state.sourceChanged = working.source_changed;
    state.history = working.history || {};
  }

  function recordChanges(result, fallback = []) {
    if (result.working_copy) applyWorkingStatus(result.working_copy);
    for (const message of result.changes || fallback) pushStage(message);
    setBadge();
  }

  function renderReview() {
    $("reviewLog").textContent = state.staged.length ? state.staged.join("\n") : "No changes yet.";
  }

  function setBadge() {
    const el = $("workBadge");
    if (state.working) {
      el.className = state.sourceChanged ? "badge badge-conflict" : "badge badge-work";
      el.textContent = state.sourceChanged ? "Original changed" : state.dirty ? "Uninstalled edits" : "Working copy";
      $("editorSub").textContent = `${state.selected.label} · ${state.kind === "profile" ? "Account profile" : "Character save"}`;
      $("editorSub").title = state.working;
    } else {
      el.className = "badge badge-idle";
      el.textContent = "No working copy";
      $("editorSub").textContent = state.selected?.label || "Choose a save from the library or browse for one";
      $("editorSub").title = "";
    }
    $("btnOpen").textContent = state.game === "bl4" ? "Open in Toolbox" : "Open working copy";
    $("btnOpen").disabled = !state.selected || !state.ready || (state.game !== "bl4" && !!state.working);
    $("btnInstall").disabled = !state.working || !state.ready || !state.dirty || state.sourceChanged;
    $("btnExportSave").disabled = !state.working || !state.ready;
    $("btnCaptureLoadout").disabled = !state.ready || state.kind !== "character";
    $("btnDuplicateOakSave").classList.toggle("hidden", !["bl2", "tps", "aodk", "bl3", "ttwl"].includes(state.game) || state.kind === "profile");
    $("btnDuplicateOakSave").disabled = !state.selected || !state.ready;
    $("btnFreshCopy").disabled = !state.working || !state.selected;
    $("btnBl1Restore").classList.toggle("hidden", state.game !== "bl1");
    $("btnBl1Restore").disabled = !state.selected || !state.ready;
    const { undo, redo } = state.history;
    $("btnUndo").disabled = !state.working || !state.ready || !undo;
    $("btnRedo").disabled = !state.working || !state.ready || !redo;
    $("btnUndo").title = undo || "";
    $("btnRedo").title = redo || "";
    $("historyNext").textContent = [undo && `Undo · ${undo}`, redo && `Redo · ${redo}`].filter(Boolean).join("  /  ");
    $("workConflict").classList.toggle("hidden", !state.sourceChanged);
    refreshToolboxControls();
  }

  function modalPrompt(title, body, initial = "", { input = true, multiline = false, options = null } = {}) {
    return new Promise((resolve) => {
      const modal = $("modal");
      $("modalTitle").textContent = title;
      $("modalBody").textContent = body || "";
      const area = $("modalInput");
      const select = $("modalSelect");
      select.setAttribute("aria-label", title);
      const field = options ? select : area;
      const showInput = input && body !== null;
      if (options) select.replaceChildren(...options.map((label, index) => new Option(label, index)));
      field.value = initial || "";
      area.rows = multiline ? 8 : 2;
      area.style.display = showInput && !options ? "block" : "none";
      select.classList.toggle("hidden", !showInput || !options);
      modal.classList.remove("hidden");
      const done = (val) => {
        modal.classList.add("hidden");
        $("modalOk").onclick = null;
        $("modalCancel").onclick = null;
        resolve(val);
      };
      $("modalCancel").onclick = () => done(null);
      $("modalOk").onclick = () => done(showInput ? field.value : true);
      if (showInput) field.focus();
    });
  }

  async function confirmBox(title, body) {
    return !!(await modalPrompt(title, body, "", { input: false }));
  }

  function uid() {
    return state.game === "bl4" ? $("userId").value.trim() || state.accountIds[state.source] || "" : "";
  }

  function escapeHtml(s) {
    return String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  async function ensureWorking() {
    if (!state.ready) return null;
    if (state.working) return state.working;
    if (!state.selected) {
      await modalPrompt("Open first", "Select a save in the library, then Open working copy.", "", { input: false });
      return null;
    }
    await openWorking();
    return state.working;
  }

  function applyGameCaps() {
    const c = caps();
    const meta = state.gamesMeta[state.game] || {};
    document.documentElement.dataset.game = state.game;
    document.querySelector('[data-tab="toolbox"]').classList.toggle("hidden", state.game !== "bl4");
    $("gameTitle").textContent = meta.title || "Vault Save Studio";
    document.querySelectorAll("[data-cap]").forEach((el) => {
      const key = el.getAttribute("data-cap");
      el.classList.toggle("hidden", !c[key]);
    });
    const flagsCluster = document.querySelector('[data-cap-group="flags"]');
    if (flagsCluster) flagsCluster.classList.toggle("hidden", !(c.favorite || c.junk));
    const pasteCluster = document.querySelector('.cluster[data-cap="paste_codes"]');
    if (pasteCluster) {
      const anyEdit = c.paste_codes || c.remove || c.duplicate || c.move_bag || c.copy_bag || c.replace_code;
      pasteCluster.classList.toggle("hidden", !anyEdit);
    }
    $("userIdBlock")?.classList.toggle("hidden", !c.needs_user_id);
    $("labName").classList.toggle("hidden", c.character_name === false);
    $("labSkills").classList.toggle("hidden", c.character_skills === false);
    $("labSkills").childNodes[0].textContent = {
      bl4: "Skill point budget ", tps: "Unspent skill points ", bl1: "Unspent skill points ",
    }[state.game] || "Skill points ";
    $("btnMaxProfileSDU").classList.toggle("hidden", !["bl3", "bl4", "ttwl"].includes(state.game));
    $("btnBL3Science").classList.toggle("hidden", state.game !== "bl3");
    $("btnBL4Shortcuts").classList.toggle("hidden", state.game !== "bl4");
    $("fLevel").max = meta.writable_character_level || meta.max_character_level || 80;
    $("fMayhem").max = state.game === "ttwl" ? 100 : 10;
    $("labEridium")?.classList.toggle("hidden", c.character_premium === false);
    $("labMayhem")?.classList.toggle("hidden", !c.character_mayhem);
    const tabConvert = document.querySelector('.tab[data-tab="convert"]');
    if (tabConvert) tabConvert.classList.toggle("hidden", !c.convert);
    const tabCos = document.querySelector('.tab[data-tab="cosmetics"]');
    if (tabCos) tabCos.classList.toggle("hidden", c.cosmetics === false);
    if ($("thLevel")) $("thLevel").textContent = c.level_column || "Lv";
    if ($("thExtra")) {
      const extra = c.extra_column;
      $("thExtra").textContent = extra || "";
      $("thExtra").classList.toggle("hidden", !extra);
    }
    if ($("thCode")) $("thCode").textContent = c.code_label || "Code";
    if ($("itemsGameNote")) $("itemsGameNote").textContent = c.notes || "";
    const gearTier = state.game === "ttwl";
    $("btnSetMayhem").textContent = gearTier ? "Set gear tier" : "Set Mayhem";
    $("btnMassMayhem").textContent = gearTier ? "Bulk gear tier" : "Bulk Mayhem";
    $("btnInspMayhem").textContent = gearTier ? "Gear tier" : "Set Mayhem";
    if ($("simpleLede")) {
      $("simpleLede").textContent = `${meta.title || state.game.toUpperCase()} presets · write the working copy, then Install.`;
    }
    if (meta.currency_label && $("labMoney")) {
      $("labMoney").childNodes[0].textContent = meta.currency_label + " ";
    }
    if (meta.premium_currency_label && $("labEridium") && c.character_premium !== false) {
      $("labEridium").childNodes[0].textContent = meta.premium_currency_label + " ";
    }
    if (meta.mayhem_label && $("labMayhem") && c.character_mayhem) {
      $("labMayhem").childNodes[0].textContent = meta.mayhem_label + " ";
    }
    const slider = $("levelSlider");
    if (slider && meta.max_character_level) {
      slider.max = String(meta.max_character_level);
      if (Number(slider.value) > meta.max_character_level) {
        slider.value = String(meta.max_character_level);
        $("levelVal").textContent = slider.value;
      }
    }
    renderSimpleChips();
    applyFileCaps();
  }

  function applyFileCaps() {
    const profile = state.kind === "profile";
    for (const game of ["bl2", "ttwl", "tps", "bl1"]) {
      document.querySelectorAll(`[data-${game}-character]`).forEach((field) => {
        field.classList.toggle("hidden", profile || state.game !== game);
      });
    }
    const active = document.querySelector(".tab.on")?.dataset.tab;
    for (const tab of document.querySelectorAll(".tab")) {
      if (["simple", "character"].includes(tab.dataset.tab)) tab.classList.toggle("hidden", profile);
      if (tab.dataset.tab === "campaign") tab.classList.toggle("hidden", profile || state.game !== "bl1");
      if (tab.dataset.tab === "willow") tab.classList.toggle("hidden", profile || !["bl2", "tps", "bl3", "ttwl"].includes(state.game));
      if (tab.dataset.tab === "locker") tab.classList.toggle("hidden", state.game !== "bl1");
      if (tab.dataset.tab === "loadouts") tab.classList.toggle("hidden", profile || !loadoutGames.has(state.game));
      if (tab.dataset.tab === "profile") tab.classList.toggle("hidden", !profile);
      if (tab.dataset.tab === "items") tab.classList.toggle("hidden", profile && state.game === "bl1");
      if (tab.dataset.tab === "cosmetics") tab.classList.toggle("hidden", !hasCap("cosmetics") || (profile && state.game === "bl1"));
    }
    $("btnClearLost").classList.toggle("hidden", !profile || !state.bags.includes("lost_loot"));
    $("btnUnlockFromProfile").classList.toggle("hidden", !hasCap("cosmetics") || state.game === "bl1");
    $("btnUnlockAllCos").classList.toggle("hidden", !profile || !hasCap("cosmetics"));
    $("labName").classList.toggle("hidden", caps().character_name === false || state.summary?.name_editable === false);
    if (active && document.querySelector(`.tab[data-tab="${active}"]`).classList.contains("hidden")) {
      switchTab(profile ? "profile" : "items");
    }
    updateBagControls();
  }

  function updateBagControls() {
    const readOnly = state.bag === "gun_rack";
    const equipped = state.bag === "equipped";
    const destinations = state.bags.filter((bag) => !["equipped", "gun_rack"].includes(bag) && bag !== state.bag);
    const flags = !readOnly && !(state.game === "bl3" && state.kind === "profile")
      && !(["bl2", "tps"].includes(state.game) && state.bag !== "backpack")
      && !(state.game === "bl1" && (state.bag !== "backpack" || !state.summary?.enhanced))
      && !(state.game === "ttwl" && state.bag === "lost_loot");
    const controls = {
      btnAddCode: hasCap("paste_codes") && !equipped, btnImport: hasCap("import_export") && !equipped && hasCap("paste_codes"),
      btnRemoveItems: hasCap("remove") && !equipped, btnDuplicate: hasCap("duplicate") && (!equipped || state.game !== "bl4"),
      btnMoveBag: hasCap("move_bag") && !equipped && destinations.length, btnCopyBag: hasCap("copy_bag") && destinations.length,
      btnInspMove: hasCap("move_bag") && !equipped && destinations.length, btnInspCopyBag: hasCap("copy_bag") && destinations.length,
      btnMatchLevel: hasCap("match_level") && state.kind !== "profile", btnFavorite: hasCap("favorite") && flags,
      btnJunk: hasCap("junk") && flags, btnClearFlags: (hasCap("favorite") || hasCap("junk")) && flags,
      btnSetLevel: hasCap("set_level"), btnMassLevel: hasCap("mass_level"), btnSetMayhem: hasCap("mayhem"),
      btnMassMayhem: hasCap("mayhem"), btnReplaceCode: hasCap("replace_code"), btnInspReplace: hasCap("replace_code"),
      btnInspLevel: hasCap("set_level"), btnInspMayhem: hasCap("mayhem"), btnInspDup: hasCap("duplicate") && (!equipped || state.game !== "bl4"),
      btnEditParts: hasCap("parts_edit"),
      btnBankCapacity: state.game === "bl1" && state.bag === "bank" && state.summary?.bank_capacity != null,
      btnBl1Build: state.game === "bl1" && !equipped && state.kind !== "profile",
      btnBl1Locker: state.game === "bl1" && state.kind !== "profile",
      btnGearLibrary: ["bl2", "bl3", "bl4"].includes(state.game) && !equipped,
    };
    for (const [id, visible] of Object.entries(controls)) {
      $(id)?.classList.toggle("hidden", readOnly || !visible);
      if ($(id)) $(id).disabled = !state.ready || (id.startsWith("btnInsp") || id === "btnEditParts") && !state.focusItem;
    }
    const equip = state.ready && state.bag === "backpack" && state.focusItem?.equip_options?.length;
    const unequip = state.ready && (
      (["bl3", "ttwl"].includes(state.game) && equipped && state.focusItem?.backpack_index >= 0) ||
      (["bl1", "bl2", "tps"].includes(state.game) && state.bag === "backpack" && state.focusItem?.equip_slot > 0)
    );
    $("equipSlotField").classList.toggle("hidden", !equip);
    $("btnEquipItem").classList.toggle("hidden", !equip);
    $("btnUnequipItem").classList.toggle("hidden", !unequip);
    if (equip) {
      const select = $("equipSlot");
      select.replaceChildren(...state.focusItem.equip_options.map(({ label, value }) => new Option(label, value)));
      if (state.focusItem.equip_options.some(({ value }) => value === state.focusItem.equip_slot)) {
        select.value = String(state.focusItem.equip_slot);
      }
    }
  }

  function renderSimpleChips() {
    const chips = $("simpleChips");
    if (!chips) return;
    chips.innerHTML = "";
    const keys = caps().simple_presets || Object.keys(PRESET_DEFS);
    for (const key of keys) {
      const def = PRESET_DEFS[key];
      if (!def) continue;
      const [label, actions] = def;
      const b = document.createElement("button");
      b.type = "button";
      b.className = "chip";
      const premium = state.gamesMeta[state.game]?.premium_currency_label;
      b.textContent = key === "max_premium" && premium ? `Max ${premium}` : label;
      b.onclick = () => applySimple({ ...actions });
      chips.appendChild(b);
    }
  }

  function renderGames(games) {
    const rail = $("gameRail");
    rail.innerHTML = "";
    for (const g of games) {
      state.gamesMeta[g.id] = g;
      const [short, blurb] = GAMES_META[g.id] || [g.title, ""];
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "game-tile" + (g.id === state.game ? " on" : "");
      btn.innerHTML = `<strong>${short}</strong><span>${blurb}</span>`;
      btn.dataset.game = g.id;
      btn.setAttribute("aria-pressed", String(g.id === state.game));
      btn.onclick = () => selectGame(g.id).catch(showError);
      rail.appendChild(btn);
    }
  }

  async function selectGame(id) {
    if (state.busy) return;
    state.game = id;
    state.ready = false;
    state.selected = null;
    state.working = null;
    state.dirty = false;
    state.sourceChanged = false;
    state.history = {};
    state.source = null;
    state.siblingProfile = "";
    state.staged = [];
    state.items = [];
    state.focusItem = null;
    state.summary = {};
    state.kind = "character";
    state.bag = "backpack";
    state.bags = [];
    $("userId").value = "";
    $("itemFilter").value = "";
    $("libSearch").value = "";
    $("charMeta").textContent = "";
    $("profileMeta").textContent = "";
    $("cosCategories").replaceChildren();
    $("cosApplied").textContent = "";
    $("btnOpenProfile").classList.add("hidden");
    renderBagTabs();
    renderItems();
    const gmeta = state.gamesMeta[id] || {};
    state.caps = gmeta.caps || {};
    setBadge();
    renderReview();
    renderGames(state.cfg._games || (await api("/api/games")).games);
    state.caps = (state.gamesMeta[id] || {}).caps || state.caps;
    applyGameCaps();
    switchTab(id === "bl4" ? "toolbox" : "items");
    state.cfg.last_game = id;
    const folders = state.cfg.game_folders || {};
    state.folder = folders[id] || "";
    $("libCards").replaceChildren();
    $("folderPath").textContent = state.folder || "No folder selected";
    $("libCount").textContent = "";
    await api("/api/config", { body: { last_game: id, game_folders: folders } });
    if (state.game !== id) return;
    if (!state.folder) await scanFolder(true);
    else await refreshLibrary();
    if (state.game === id && !state.selected) await refreshBags("character");
  }

  async function refreshBags(kind) {
    const game = state.game;
    const selected = state.selected;
    state.kind = kind || state.kind || "character";
    const bags = await api(
      `/api/item_bags?game=${encodeURIComponent(state.game)}&kind=${encodeURIComponent(state.kind)}`
    );
    if (game !== state.game || selected !== state.selected) return;
    state.bags = bags.bags || ["backpack"];
    if (!state.bags.includes(state.bag)) state.bag = state.bags[0];
    renderBagTabs();
    applyFileCaps();
  }

  async function scanFolder(silent = false) {
    const game = state.game;
    const data = await api(`/api/discover?game=${encodeURIComponent(game)}`);
    if (game !== state.game) return;
    const roots = data.roots || [];
    if (!roots.length) {
      if (!silent) await modalPrompt("Scan", "No default folders found. Choose a folder manually.", "", { input: false });
      return;
    }
    state.folder = roots[0];
    state.cfg.game_folders = state.cfg.game_folders || {};
    state.cfg.game_folders[state.game] = state.folder;
    await api("/api/config", { body: { game_folders: state.cfg.game_folders } });
    $("folderPath").textContent = state.folder;
    await refreshLibrary();
  }

  async function chooseFolder() {
    const game = state.game;
    const res = await api("/api/dialog/folder", { body: {} });
    if (!res.path || game !== state.game) return;
    state.folder = res.path;
    state.cfg.game_folders = state.cfg.game_folders || {};
    state.cfg.game_folders[state.game] = state.folder;
    await api("/api/config", { body: { game_folders: state.cfg.game_folders } });
    $("folderPath").textContent = state.folder;
    await refreshLibrary();
  }

  async function refreshLibrary() {
    $("folderPath").textContent = state.folder || "No folder";
    const list = $("libCards");
    list.innerHTML = "";
    if (!state.folder) {
      $("libCount").textContent = "";
      return;
    }
    const { game, folder } = state;
    const data = await api(
      `/api/saves?game=${encodeURIComponent(state.game)}&folder=${encodeURIComponent(state.folder)}`
    );
    if (game !== state.game || folder !== state.folder) return;
    list.replaceChildren();
    const q = ($("libSearch").value || "").trim().toLowerCase();
    state.cards = (data.saves || []).filter((c) => {
      if (!q) return true;
      return `${c.label} ${c.subtitle} ${c.path}`.toLowerCase().includes(q);
    });
    $("libCount").textContent = `${state.cards.length} save(s)`;
    for (const card of state.cards) {
      const el = document.createElement("button");
      el.type = "button";
      el.className = "save-card" + (state.selected && state.selected.path === card.path ? " on" : "");
      el.innerHTML = `
        <div class="title">${escapeHtml(card.label || card.path)}</div>
        <div class="sub">${escapeHtml(card.subtitle || card.path)}</div>
        <span class="kind ${card.kind === "profile" ? "profile" : ""}">${escapeHtml(card.kind || "character")}</span>`;
      el.onclick = () => selectCard(card).catch(showError);
      el.ondblclick = () => openWorking().catch(showError);
      list.appendChild(el);
    }
  }

  async function selectCard(card) {
    if (state.busy || state.selected?.path === card.path) return;
    const { game } = state;
    state.selected = card;
    state.working = null;
    state.dirty = false;
    state.sourceChanged = false;
    state.history = {};
    state.staged = [];
    state.source = card.path;
    state.siblingProfile = "";
    state.kind = card.kind || "character";
    if (game === "bl4") $("userId").value = state.accountIds[card.path] || "";
    state.ready = false;
    state.items = [];
    state.focusItem = null;
    state.summary = {};
    state.bag = state.kind === "profile" ? "bank" : "backpack";
    $("btnOpenProfile").classList.add("hidden");
    $("profileForm").classList.add("hidden");
    renderReview();
    renderItems();
    applyFileCaps();
    setBadge();
    const refreshing = refreshLibrary();
    const query = new URLSearchParams({ game, path: card.path });
    const previous = await api(`/api/working_copy?${query}`);
    if (game !== state.game || card !== state.selected) return;
    if (previous.working) {
      if (game === "bl4" && previous.user_id) state.accountIds[card.path] ||= previous.user_id;
      const cached = state.drafts.get(previous.working);
      state.working = previous.working;
      applyWorkingStatus(previous);
      state.staged = cached?.staged || [previous.dirty ? "Resumed previous edits" : "Resumed working copy"];
      state.siblingProfile = cached?.siblingProfile || "";
      state.drafts.set(previous.working, { staged: state.staged, siblingProfile: state.siblingProfile });
      renderReview();
      setBadge();
      if (!await showInspect(previous.working) && game === state.game && card === state.selected) {
        state.working = null;
        state.dirty = false;
        state.sourceChanged = false;
        state.history = {};
        state.staged = [];
        renderReview();
        await showInspect(card.path);
        if (game === state.game && card === state.selected && state.ready) {
          status("Previous working copy could not be opened. Viewing the original.");
        }
      }
    } else {
      await showInspect(card.path);
    }
    await refreshing;
  }

  async function showInspect(path) {
    const { game, selected } = state;
    const request = ++state.inspectRequest;
    state.itemsRequest++;
    const insp = await api(
      `/api/inspect?game=${encodeURIComponent(state.game)}&path=${encodeURIComponent(path)}&user_id=${encodeURIComponent(uid())}`
    );
    if (state.game !== game || state.selected !== selected || state.inspectRequest !== request) return false;
    if (!insp.ok) {
      state.ready = false;
      state.items = [];
      renderItems();
      setBadge();
      $("charMeta").textContent = insp.error || "Inspect failed";
      $("profileMeta").textContent = insp.error || "Inspect failed";
      status(insp.error || "Inspect failed");
      return false;
    }
    state.kind = insp.kind || state.kind;
    const sum = insp.summary || {};
    state.summary = sum;
    if (insp.working_copy) applyWorkingStatus(insp.working_copy);
    state.ready = true;
    if (state.game === "bl4" && sum.user_id) state.accountIds[state.source] = sum.user_id;
    state.siblingProfile = sum.sibling_profile || "";
    $("btnOpenProfile").classList.toggle("hidden", !(state.siblingProfile && state.kind === "character"));
    $("btnOpenProfile").textContent = game === "bl2" || game === "tps"
      ? "Open profile stash"
      : "Open sibling profile";
    $("btnFavorite").textContent = game === "bl1" ? "Lock gear" : "Favorite";
    $("btnCopyCode").textContent = game === "bl1" ? "Copy WillowTree text" : "Copy code";
    if (sum.bags) {
      state.bags = sum.bags;
      if (!state.bags.includes(state.bag)) state.bag = state.bags[0];
      renderBagTabs();
    }
    $("fName").value = sum.name || "";
    $("fLevel").value = sum.level != null ? sum.level : "";
    $("fMoney").value = sum.money != null ? sum.money : sum.cash != null ? sum.cash : "";
    $("fEridium").value = sum.eridium != null ? sum.eridium : "";
    $("fMayhem").value = sum.mayhem_level != null ? sum.mayhem_level : "";
    $("fSkills").value = sum.skill_points != null ? sum.skill_points : "";
    $("fOverpower").value = sum.overpower_level ?? "";
    $("fSeraph").value = sum.seraph ?? "";
    $("fTorgue").value = sum.torgue ?? "";
    $("fLostSouls").value = sum.lost_souls ?? "";
    $("heroStatFields").replaceChildren();
    renderGroupedFields($("bl1Progression"), sum.bl1_progression || []);
    if (sum.hero_stats) {
      for (const [key, label] of Object.entries(HERO_STATS)) {
        $("heroStatFields").append(numberField({ id: key, label, value: sum.hero_stats[key], min: 0, max: 2147483647 }));
      }
    }
    $("tpsSDUFields").replaceChildren(...(sum.sdus || []).map((field) => numberField({ ...field, min: 0 })));
    $("tpsSkillFields").replaceChildren();
    $("tpsSkills").classList.toggle("hidden", !sum.skills?.length);
    const skillGroups = new Map();
    for (const skill of sum.skills || []) {
      if (!skillGroups.has(skill.group)) {
        const section = document.createElement("section");
        const heading = document.createElement("h3");
        heading.textContent = skill.group;
        const grid = document.createElement("div");
        grid.className = "form-grid";
        section.append(heading, grid);
        $("tpsSkillFields").append(section);
        skillGroups.set(skill.group, grid);
      }
      skillGroups.get(skill.group).append(numberField({ ...skill, id: skill.path, min: 0 }));
    }
    for (const id of ["fName", "fLevel", "fMoney", "fEridium", "fMayhem", "fSkills", "fOverpower", "fSeraph", "fTorgue", "fLostSouls"]) {
      $(id).dataset.original = $(id).value;
    }
    $("charMeta").textContent = JSON.stringify(sum, null, 2);
    $("profileMeta").textContent = JSON.stringify(sum, null, 2);
    state.items = insp.items || [];
    renderItems();
    applyFileCaps();
    setBadge();
    if (state.kind === "profile") await loadProfile();
    if (state.game !== game || state.selected !== selected || state.inspectRequest !== request) return false;
    status(`Inspected ${insp.kind || "save"}`);
    if (state.game === "bl1" && $("pane-campaign").classList.contains("on")) {
      bl1Campaign.load().catch(showError);
    }
    if (["bl2", "tps", "bl3", "ttwl"].includes(state.game) && $("pane-willow").classList.contains("on")) {
      willowCampaign.load().catch(showError);
    }
    if (state.game === "bl1" && $("pane-locker").classList.contains("on")) renderBl1Locker();
    if (loadoutGames.has(state.game) && $("pane-loadouts").classList.contains("on")) renderLoadouts();
    return true;
  }

  async function openWorking(fresh = false) {
    if (!state.selected) {
      await modalPrompt("Select a save", "Click a library card first.", "", { input: false });
      return;
    }
    if ((!fresh && state.working) || !state.ready) return;
    const { game, selected } = state;
    const res = await api("/api/open", { body: { game, path: selected.path, user_id: uid() } });
    if (game !== state.game || selected !== state.selected) return;
    if (!res.ok) {
      await modalPrompt("Open failed", res.error || "Could not open working copy", "", { input: false });
      return;
    }
    state.working = res.working;
    state.dirty = false;
    state.sourceChanged = false;
    state.history = {};
    state.source = state.selected.path;
    state.staged = [`Opened working copy of ${state.selected.path}`];
    state.drafts.set(state.working, {
      staged: state.staged, siblingProfile: state.siblingProfile,
    });
    setBadge();
    renderReview();
    if (!await showInspect(state.working)) return;
    if (document.querySelector('.tab[data-tab="cosmetics"]').classList.contains("on")) await loadCosmetics();
    status("Working copy ready");
  }

  async function openSiblingProfile() {
    if (!state.siblingProfile) return;
    const card = {
      path: state.siblingProfile,
      kind: "profile",
      label: "Profile (sibling)",
      subtitle: state.siblingProfile,
    };
    await selectCard(card);
    if (state.selected?.path === card.path) await runWrite(openWorking);
    if (state.selected?.path !== card.path || !state.ready) return;
    if (state.game === "bl1") {
      switchTab("profile");
      return;
    }
    switchTab("items");
    state.bag = state.bags.includes("bank") ? "bank" : state.bags[0];
    renderBagTabs();
    await loadItems();
  }

  async function install() {
    if (!state.working || !state.source) {
      await modalPrompt("Install", "Open a working copy, edit, then Install.", "", { input: false });
      return;
    }
    const ok = await confirmBox(
      "Install now?",
      "Backup the live save and replace it with the working copy? Close the game first."
    );
    if (!ok) return;
    const res = await api("/api/install", {
      body: { game: state.game, working: state.working, source: state.source, user_id: uid() },
    });
    if (!res.ok) {
      await modalPrompt("Install failed", res.error || "Verify failed", "", { input: false });
      await showInspect(state.working);
      return;
    }
    state.dirty = false;
    state.sourceChanged = false;
    pushStage(`Installed → ${state.source}`);
    pushStage(`Backup: ${res.backup}`);
    await modalPrompt("Installed", `Backup:\n${res.backup}`, "", { input: false });
    status("Installed with backup");
  }

  function stepHistory(direction) {
    return runWrite(async () => {
      const path = state.working;
      if (!path || !state.ready || !state.history[direction]) return;
      const result = await api("/api/working_history", {
        body: { game: state.game, path, direction, user_id: uid() },
      });
      if (!result.ok) {
        await modalPrompt("Edit history", result.error, "", { input: false });
        return;
      }
      applyWorkingStatus(result.working_copy);
      const message = `${direction === "undo" ? "Undid" : "Redid"} · ${result.label}`;
      pushStage(message);
      state.focusItem = null;
      await showInspect(path);
      if (document.querySelector('[data-tab="cosmetics"]').classList.contains("on")) await loadCosmetics();
      status(message);
    });
  }

  async function applySimple(actions) {
    return runWrite(async () => {
    const path = await ensureWorking();
    if (!path) return;
    const res = await api("/api/apply_simple", {
      body: { game: state.game, path, actions, user_id: uid() },
    });
    if (!res.ok) {
      await modalPrompt("Apply failed", res.error || "Unknown error", "", { input: false });
      return;
    }
    recordChanges(res, ["Applied"]);
    await showInspect(path);
    status("Applied to working copy");
    return res;
    });
  }

  function numberField(field) {
    const label = document.createElement("label");
    label.textContent = field.label;
    const input = document.createElement("input");
    Object.assign(input, { className: "input", type: "number", value: field.value, name: field.id,
      min: field.min, max: field.max, step: field.step ?? 1, required: true });
    input.dataset.original = input.value;
    label.append(input);
    return label;
  }

  function renderGroupedFields(host, fields, defaultGrid = host) {
    const open = new Set([...host.querySelectorAll("details[open]")].map((section) => section.firstChild.textContent));
    host.replaceChildren();
    const groups = new Map();
    for (const field of fields) {
      if (field.group && !groups.has(field.group)) {
        const section = document.createElement("details");
        section.className = "profile-options";
        section.open = open.has(field.group);
        const summary = document.createElement("summary");
        summary.textContent = field.group;
        const grid = document.createElement("div");
        grid.className = "form-grid";
        section.append(summary, grid);
        host.append(section);
        groups.set(field.group, grid);
      }
      (groups.get(field.group) || defaultGrid).append(numberField(field));
    }
  }

  async function loadProfile() {
    const { game, selected } = state;
    const path = state.working || selected?.path;
    $("profileFields").replaceChildren();
    $("profileForm").classList.add("hidden");
    if (state.kind !== "profile" || !path) return;
    const query = new URLSearchParams({ game, path, user_id: uid() });
    try {
      const data = await api(`/api/profile?${query}`);
      if (game !== state.game || selected !== state.selected) return;
      renderGroupedFields($("profileExtraFields"), data.fields || [], $("profileFields"));
      $("profileForm").classList.toggle("hidden", !data.fields.length);
      $("profileLede").textContent = data.fields.length
        ? (game === "bl1" ? "Edit typed numeric settings on this GOTY Enhanced profile. Golden Keys stay as the game left them."
          : game === "ttwl" ? "Edit account settings and allocate Myth Points across the four constellations."
          : "Edit shared account settings. Account gear is in Items.")
        : "Open Items for the account bank and Cosmetics for unlocks.";
    } catch (error) {
      if (game === state.game && selected === state.selected) $("profileLede").textContent = error.message;
    }
  }

  async function applyCharacter() {
    const actions = {};
    for (const [id, key] of Object.entries({ fName: "set_name", fLevel: "set_level", fMoney: "set_money",
      fEridium: "set_eridium", fMayhem: "set_mayhem", fSkills: "set_skill_points",
      fOverpower: "set_overpower", fSeraph: "set_seraph", fTorgue: "set_torgue", fLostSouls: "set_lost_souls" })) {
      const field = $(id);
      if (field.parentElement.classList.contains("hidden") || field.value === field.dataset.original) continue;
      if (!field.value.trim() || !field.reportValidity()) return;
      actions[key] = id === "fName" ? field.value.trim() : Number(field.value);
    }
    const editGroups = {
      ttwl: { heroStatFields: "hero_stats" },
      tps: { tpsSDUFields: "tps_sdu_ranks", tpsSkillFields: "tps_skills" },
      bl1: { bl1Progression: "bl1_progression" },
    }[state.game] || {};
    for (const [id, key] of Object.entries(editGroups)) {
      const changed = [...$(id).querySelectorAll("input")].filter((field) => field.value !== field.dataset.original);
      if (!changed.every((field) => field.reportValidity())) return;
      const group = {};
      for (const field of changed) {
        const target = key === "bl1_progression" && field.name.startsWith("set_") ? actions : group;
        target[field.name] = Number(field.value);
      }
      if (Object.keys(group).length) actions[key] = group;
    }
    if (!Object.keys(actions).length) {
      await modalPrompt("Nothing to apply", "Fill at least one field.", "", { input: false });
      return;
    }
    await applySimple(actions);
  }

  function renderBagTabs() {
    const host = $("bagTabs");
    host.innerHTML = "";
    for (const b of state.bags) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "bag-tab" + (b === state.bag ? " on" : "");
      btn.textContent = b.replace(/_/g, " ");
      btn.onclick = () => {
        state.bag = b;
        state.focusItem = null;
        renderBagTabs();
        renderItems();
      };
      host.appendChild(btn);
    }
  }

  async function loadItems() {
    const { game, selected } = state;
    const request = ++state.itemsRequest;
    const path = state.working || (state.selected && state.selected.path);
    if (!path) {
      state.items = [];
      renderItems();
      return;
    }
    const data = await api(
      `/api/items?game=${encodeURIComponent(state.game)}&path=${encodeURIComponent(path)}&user_id=${encodeURIComponent(uid())}`
    );
    if (state.game !== game || state.selected !== selected || state.itemsRequest !== request) return;
    state.items = data.items || [];
    renderItems();
  }

  function visibleItems() {
    const q = ($("itemFilter").value || "").trim().toLowerCase();
    let rows = state.items.filter((it) => {
      let bag = String(it.bag || "backpack");
      if (bag === "bank_inventory_list") bag = "bank";
      if (bag === "lost_loot_inventory_list") bag = "lost_loot";
      if (bag === "inventory_items") bag = "backpack";
      if (state.bag && bag !== state.bag) {
        if (!(state.bag === "backpack" && (it.kind === "item" || it.kind === "weapon") && bag === "backpack")) {
          return false;
        }
      }
      if (!q) return true;
      return `${it.name || ""} ${it.label || ""} ${it.item_type || ""} ${it.manufacturer || ""} ${it.rarity || ""} ${it.legendary || ""} ${it.serial || ""} ${it.code || ""} ${it.mark || ""} ${it.equipped_slot ? "equipped " + it.equipped_slot : ""}`
        .toLowerCase()
        .includes(q);
    });
    const rarityRank = { pearlescent: 6, pearl: 6, legendary: 5, epic: 4, rare: 3, uncommon: 2, common: 1 };
    const sort = $("sortItems").value;
    rows = rows.slice().sort((a, b) => {
      if (sort === "level") return (b.level || 0) - (a.level || 0);
      if (sort === "rarity") {
        const ra = rarityRank[String(a.rarity || "").toLowerCase()] || 0;
        const rb = rarityRank[String(b.rarity || "").toLowerCase()] || 0;
        if (rb !== ra) return rb - ra;
        return String(a.name || "").localeCompare(String(b.name || ""));
      }
      if (sort === "name") return String(a.name || a.label || "").localeCompare(String(b.name || b.label || ""));
      if (sort === "type") return String(a.item_type || "").localeCompare(String(b.item_type || ""));
      return (a.index || 0) - (b.index || 0);
    });
    return rows;
  }

  function renderItems() {
    const body = $("itemsBody");
    body.innerHTML = "";
    const rows = visibleItems();
    $("chkAll").checked = false;
    const focused = state.focusItem && rows.find((item) => item.index === state.focusItem.index && item.bag === state.focusItem.bag);
    if (focused) showInspector(focused);
    else {
      state.focusItem = null;
      $("inspTitle").textContent = "Select an item";
      $("inspRarity")?.replaceChildren();
      $("inspParts").replaceChildren();
      $("itemInspector").textContent = "";
      updateBagControls();
    }
    const sum = state.summary || {};
    let cap = `${rows.length} shown · ${state.items.length} total`;
    if (sum.backpack != null) cap += ` · backpack ${sum.backpack}`;
    if (sum.golden_keys_available != null) cap += ` · keys ${sum.golden_keys_available}`;
    if (sum.badass_rank != null) cap += ` · BAR ${sum.badass_rank}`;
    if (sum.bank_items != null) cap += ` · bank ${sum.bank_items}`;
    if (state.bag === "bank" && sum.bank_capacity != null) cap = `${sum.bank_items} / ${sum.bank_capacity} bank slots`;
    $("capChip").textContent = cap;
    if (!rows.length) {
      const empty = body.insertRow().insertCell();
      empty.colSpan = 8;
      empty.className = "empty-items";
      empty.textContent = !state.selected ? "Choose a save to see its gear."
        : $("itemFilter").value ? "No gear matches your filter." : "This inventory is empty.";
    }
    for (const it of rows) {
      const tr = document.createElement("tr");
      tr.dataset.index = String(it.index);
      const rarity = (it.rarity || "").toLowerCase();
      if (rarity) tr.classList.add(`rarity-${rarity}`);
      const serial = it.code || it.serial || "";
      const mh = it.mayhem != null ? it.mayhem : it.chaos != null ? it.chaos : null;
      const titleName = it.name || it.label || "";
      const extraOn = !!caps().extra_column;
      tr.innerHTML = `
        <td class="check"><input type="checkbox" class="row-check" /></td>
        <td>${escapeHtml(it.index)}</td>
        <td>${it.level != null ? escapeHtml(it.level) : "—"}</td>
        <td class="col-extra${extraOn ? "" : " hidden"}">${mh != null
          ? escapeHtml(state.game === "ttwl" ? GEAR_TIERS[mh] ?? mh : mh) : "—"}</td>
        <td title="${escapeHtml(it.legendary || titleName)}">${escapeHtml(titleName)}</td>
        <td>${escapeHtml(it.item_type || it.kind || "")}</td>
        <td>${escapeHtml(it.manufacturer || "")}</td>
        <td class="serial" title="${escapeHtml(serial)}">${escapeHtml(serial)}</td>`;
      tr.onclick = (e) => {
        if (e.target.tagName === "INPUT") return;
        tr.classList.toggle("selected");
        tr.querySelector(".row-check").checked = tr.classList.contains("selected");
        showInspector(it);
      };
      tr.querySelector(".row-check").onchange = () => {
        tr.classList.toggle("selected", tr.querySelector(".row-check").checked);
        showInspector(it);
      };
      tr.ondblclick = () => {
        if (!$("btnEditParts").classList.contains("hidden")) openParts().catch(showError);
      };
      body.appendChild(tr);
    }
    $("itemCount").textContent = `${rows.length} shown · ${state.items.length} total`;
  }

  function showInspector(it) {
    state.focusItem = it;
    $("inspTitle").textContent = it.name || it.label || it.code || "Item";
    let chip = $("inspRarity");
    if (!chip) {
      chip = document.createElement("div");
      chip.id = "inspRarity";
      chip.className = "insp-rarity";
      $("inspTitle").insertAdjacentElement("afterend", chip);
    }
    const rarity = String(it.rarity || "").toLowerCase();
    chip.className = `insp-rarity${rarity ? ` on-${rarity}` : ""}`;
    chip.textContent = [rarity, it.legendary, it.equipped_slot ? `Equipped · ${it.equipped_slot}` : "",
      it.mark === "Normal" ? "" : it.mark].filter(Boolean).join(" · ");
    const partsHost = $("inspParts");
    if (partsHost) {
      partsHost.innerHTML = "";
      const parts = caps().parts_view === false ? [] : it.parts || [];
      if (!parts.length && caps().parts_view !== false) {
        partsHost.innerHTML = `<div class="muted tiny">No decoded parts for this row — use Replace code / level tools for edits.</div>`;
      } else {
        for (const p of parts.slice(0, 60)) {
          const row = document.createElement("div");
          row.className = "insp-part";
          row.innerHTML = `<span class="slot">${escapeHtml(p.slot || "part")}</span><span class="pname">${escapeHtml(
            p.name || p.path || p.id || ""
          )}</span>`;
          partsHost.appendChild(row);
        }
      }
    }
    const preview = {};
    for (const k of ["name", "level", "item_type", "manufacturer", "rarity", "legendary", "mayhem", "chaos", "bag", "deserialized", "code", "serial"]) {
      if (it[k] != null && it[k] !== "") preview[k] = it[k];
    }
    $("itemInspector").textContent = JSON.stringify(preview, null, 2);
    updateBagControls();
    $("btnEditParts").disabled = !(it.code || it.serial) || !state.ready;
  }

  async function replaceSelectedCode() {
    const idxs = selectedIndexes();
    if (idxs.length !== 1) {
      await modalPrompt("Replace code", "Select exactly one item to replace its serial/code.", "", { input: false });
      return;
    }
    const it = state.items.find((x) => Number(x.index) === idxs[0] && String(x.bag || state.bag) === String(state.bag)) || state.focusItem;
    const current = (it && (it.code || it.serial)) || "";
    const next = await modalPrompt("Replace code", "Paste the full replacement code/serial:", current, { multiline: true });
    if (next == null || !String(next).trim()) return;
    await itemOps({ replace_code: String(next).trim(), indexes: idxs, bag: state.bag });
  }

  async function promptMoveCopy(mode) {
    const idxs = selectedIndexes();
    if (!idxs.length) {
      await modalPrompt("Select items", "Select one or more rows first.", "", { input: false });
      return;
    }
    const bags = state.bags.filter((bag) => bag !== state.bag && !["equipped", "gun_rack"].includes(bag));
    if (!bags.length) {
      await modalPrompt("Bags", "No other bag available on this file.", "", { input: false });
      return;
    }
    const dest = bags.length === 1 ? (await confirmBox(
      mode === "move" ? "Move selected items" : "Copy selected items",
      `${idxs.length} selected item(s) to ${bags[0].replaceAll("_", " ")}?`
    ) ? bags[0] : null) : await modalPrompt(
      mode === "move" ? "Move to bag" : "Copy to bag",
      `Destination bag (${bags.join(", ")}):`,
      bags[0]
    );
    if (dest == null || !String(dest).trim()) return;
    const key = mode === "move" ? "move_to_bag" : "copy_to_bag";
    await itemOps({ [key]: String(dest).trim(), indexes: idxs, bag: state.bag });
  }

  function selectedIndexes() {
    return [...document.querySelectorAll("#itemsBody tr.selected")].map((tr) => Number(tr.dataset.index));
  }

  function selectFocused() {
    if (!state.focusItem) return false;
    document.querySelectorAll("#itemsBody tr[data-index]").forEach((row) => {
      const selected = Number(row.dataset.index) === state.focusItem.index;
      row.classList.toggle("selected", selected);
      row.querySelector(".row-check").checked = selected;
    });
    return true;
  }

  async function itemOps(ops) {
    return runWrite(async () => {
      const path = await ensureWorking();
      if (!path) return;
      const res = await api("/api/apply_items", {
        body: { game: state.game, path, ops, user_id: uid() },
      });
      if (!res.ok) {
        if (!ops.part_edit && !ops.build_bl1 && !$("gearLibrary").open) await modalPrompt("Items update failed", res.error, "", { input: false });
        return res;
      }
      recordChanges(res);
      if (ops.remove_indexes || ops.move_to_bag) state.focusItem = null;
      await showInspect(path);
      status("Items updated");
      return res;
    });
  }

  async function openParts(templateKind = "") {
    if (!state.ready || (!state.focusItem && !templateKind) || state.busy || $("partsDialog").open) return;
    const { game, focusItem: item, selected } = state;
    const path = state.working || selected.path;
    const bag = state.bag;
    const query = new URLSearchParams(templateKind
      ? { bag, kind: templateKind } : { game, path, bag, index: item.index, user_id: uid() });
    const model = await api(`${templateKind ? "/api/bl1/gear_template" : "/api/item_editor"}?${query}`);
    if (state.game !== game || state.selected !== selected || state.focusItem !== item) return;
    const fieldHost = $("partsFields");
    const groupHost = $("partsGroups");
    const dialog = $("partsDialog");
    const preview = $("bl1GearPreview");
    preview.classList.toggle("hidden", game !== "bl1");
    dialog.classList.toggle("has-gear-preview", game === "bl1");
    fieldHost.replaceChildren();
    groupHost.replaceChildren();
    $("guidedParts").replaceChildren();
    dialog.querySelector(".part-modes")?.remove();
    fieldHost.classList.remove("hidden");
    $("partsError").textContent = "";
    $("partsTitle").textContent = model.name;
    $("partsGame").textContent = state.gamesMeta[game].title;
    $("partsHelp").textContent = model.help;
    $("partsCreate").classList.toggle("hidden", !!templateKind);
    $("partsApply").textContent = templateKind ? "Add gear to " + bag : "Apply changes";

    function catalog(options, parent, assetPaths = false) {
      const id = `catalog-${dialog.querySelectorAll("datalist").length}`;
      const list = document.createElement("datalist");
      list.id = id;
      const names = new Map();
      for (const option of options || []) {
        const node = document.createElement("option");
        node.value = assetPaths ? option.value : `${option.label} [${option.value}]`;
        node.label = option.path || option.label;
        names.set(String(option.value), node.value);
        list.append(node);
      }
      parent.append(list);
      return { id, names };
    }

    function control(value, choices) {
      const input = document.createElement("input");
      input.className = "input";
      input.value = choices?.names.get(String(value)) ?? value ?? "";
      if (choices?.names.size) input.setAttribute("list", choices.id);
      return input;
    }

    function choiceValue(input) {
      const value = input.value.trim();
      return value.match(/\[(\d+)\]$/)?.[1] ?? value;
    }

    const catalogs = Object.fromEntries(Object.entries(model.catalogs || {}).map(
      ([key, options]) => [key, catalog(options, fieldHost)]
    ));
    const fields = model.fields.map((field) => {
      const label = document.createElement("label");
      label.textContent = field.label;
      const choices = catalogs[field.catalog] || (field.type !== "select" && field.options?.length
        ? catalog(field.options, label, game === "bl1") : null);
      const input = field.type === "textarea" || field.type === "select"
        ? document.createElement(field.type) : control(field.value, choices);
      input.className = "input";
      if (field.type === "select") {
        input.replaceChildren(...field.options.map(({ label, value }) => new Option(label, value)));
        input.value = field.value;
      } else if (field.type === "textarea") {
        label.className = "parts-wide";
        input.value = field.value;
        input.rows = 8;
        input.spellcheck = false;
      } else if (field.type === "number" && !choices) {
        input.type = "number";
        if (field.min != null) input.min = field.min;
        if (field.max != null) input.max = field.max;
      }
      label.append(input);
      if (field.type === "textarea" && choices) {
        const add = control("", choices);
        add.placeholder = "Find a named part to insert";
        add.setAttribute("aria-label", add.placeholder);
        const button = document.createElement("button");
        button.className = "btn ghost";
        button.type = "button";
        button.textContent = "Insert part";
        button.onclick = () => {
          const match = add.value.match(/\[(\{(?:(\d+):)?(\d+)\})\]$/);
          const token = match?.[1];
          if (!token) return;
          const familyList = match[2] && new RegExp(`\\{${match[2]}:\\[[^\\]]*\\]\\}`).exec(input.value);
          if (familyList) {
            const end = familyList.index + familyList[0].lastIndexOf("]");
            input.setRangeText(` ${match[3]}`, end, end, "end");
          } else {
            const end = input.value.trimEnd().lastIndexOf("|");
            if (end >= 0) input.setRangeText(` ${token} `, end, end, "end");
          }
          add.value = "";
          input.focus();
        };
        label.append(add, button);
      }
      fieldHost.append(label);
      return { id: field.id, value: () => field.type === "textarea" ? input.value : choiceValue(input) };
    });

    const groups = (model.groups || []).map((group) => {
      const region = document.createElement("section");
      region.className = "part-group";
      const title = document.createElement("h3");
      title.textContent = group.label;
      const rows = document.createElement("div");
      rows.className = "part-rows";
      const add = document.createElement("button");
      add.type = "button";
      add.className = "btn ghost";
      add.textContent = "Add part";
      const list = catalog(group.options, region);
      region.append(title, rows, add);
      groupHost.append(region);

      function append(value) {
        if (rows.children.length >= group.max) return;
        const row = document.createElement("div");
        row.className = "part-row";
        const input = control(value, list);
        input.placeholder = "Search name or enter asset ID";
        input.setAttribute("aria-label", group.label + " asset");
        input.required = true;
        const remove = document.createElement("button");
        remove.type = "button";
        remove.className = "btn ghost";
        remove.textContent = "Remove";
        remove.onclick = () => {
          row.remove();
          add.disabled = false;
        };
        row.append(input, remove);
        rows.append(row);
        add.disabled = rows.children.length >= group.max;
        return input;
      }
      group.values.forEach(append);
      add.onclick = () => append("")?.focus();
      return { id: group.id, values: () => [...rows.querySelectorAll("input")].map(choiceValue) };
    });

    let getGuided = null;
    if (model.guided) {
      const modeBar = document.createElement("div");
      modeBar.className = "tool-row part-modes";
      const modeButtons = ["Parts", "Decoded serial"].map((title) => {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = title;
        modeBar.append(button);
        return button;
      });
      const guided = $("guidedParts");
      fieldHost.before(modeBar);
      const partList = catalog(model.fields[0].options, guided);
      const levelLabel = document.createElement("label");
      levelLabel.className = "guided-level";
      levelLabel.textContent = "Item level";
      const level = control(model.guided.level);
      level.type = "number";
      level.required = true;
      levelLabel.append(level);
      guided.append(levelLabel);
      const lists = model.guided.parts.map((parts, index) => {
        const section = document.createElement("section");
        section.className = "part-group";
        const title = document.createElement("h3");
        title.textContent = model.guided.parts.length > 1 ? `Part section ${index + 1}` : "Item parts";
        const list = document.createElement("div");
        list.className = "part-rows";
        const add = document.createElement("button");
        add.type = "button";
        add.className = "btn ghost";
        add.textContent = "Add part";
        section.append(title, list, add);
        guided.append(section);
        function append(part) {
          const row = document.createElement("div");
          row.className = "part-row";
          const input = control(part, partList);
          input.required = true;
          input.placeholder = "Choose a named part or enter a token";
          input.setAttribute("aria-label", "Part");
          const remove = document.createElement("button");
          remove.type = "button";
          remove.className = "btn ghost";
          remove.textContent = "Remove";
          remove.onclick = () => row.remove();
          row.append(input, remove);
          list.append(row);
          return input;
        }
        parts.forEach(append);
        add.onclick = () => append("").focus();
        return list;
      });
      function setMode(useGuided) {
        guided.classList.toggle("hidden", !useGuided);
        fieldHost.classList.toggle("hidden", useGuided);
        guided.querySelectorAll("input").forEach((input) => { input.disabled = !useGuided; });
        modeButtons.forEach((button, i) => {
          const active = i === (useGuided ? 0 : 1);
          button.className = active ? "btn cyan" : "btn ghost";
          button.setAttribute("aria-pressed", active);
        });
        getGuided = useGuided ? () => ({
          level: Number(level.value),
          parts: lists.map((list) => [...list.querySelectorAll("input")].map((input) =>
            input.value.match(/\[(\{.*\})\]$/)?.[1] || input.value.trim())),
        }) : null;
      }
      modeButtons.forEach((button, i) => { button.onclick = () => setMode(i === 0); });
      setMode(true);
    }

    const form = $("partsForm");
    form.onsubmit = async (event) => {
      event.preventDefault();
      const create_item = event.submitter?.id === "partsCreate";
      $("partsApply").disabled = true;
      $("partsCreate").disabled = true;
      $("partsError").textContent = "";
      const part_edit = getGuided ? { guided: getGuided() } : groups.length ? {
        fields: Object.fromEntries(fields.map((field) => [field.id, field.value()])),
        groups: Object.fromEntries(groups.map((group) => [group.id, group.values()])),
      } : { values: fields.map((field) => field.value()) };
      try {
        const result = await itemOps(templateKind ? { bag, build_bl1: { kind: templateKind, values: part_edit.values } }
          : { bag: item.bag, indexes: [item.index], original_code: model.code, part_edit, create_item });
        if (result?.ok) dialog.close();
        else $("partsError").textContent = result?.error || "Open an editable working copy";
      } finally {
        $("partsApply").disabled = false;
        $("partsCreate").disabled = false;
      }
    };
    dialog.showModal();
    if (game === "bl1") {
      window.bindBl1GearPreview({
        api, dialog, form, host: preview, getValues: () => fields.map((field) => field.value()),
        kind: templateKind || model.gear_kind,
        edition: model.edition || (state.summary?.enhanced ? "enhanced" : "classic"),
        compare: !templateKind,
      });
    }
  }

  function openGearLibrary() {
    const dialog = $("gearLibrary");
    if (!state.ready || state.busy || dialog.open) return;
    const selected = new Map();
    const bag = state.bag;
    const game = state.game;
    $("gearLibraryTitle").textContent = `${state.gamesMeta[game].title} gear library`;
    $("gearLibrarySource").textContent = {
      bl2: "Sparfire’s catalog • oloko64 edition",
      bl3: "Studio BL3 builds",
      bl4: "Scooter’s Toolbox",
    }[game];
    $("gearLevelField").classList.toggle("hidden", game !== "bl2");
    $("gearLevel").disabled = game !== "bl2";
    $("gearLevel").value = "";
    let offset = 0;
    let request = 0;
    let timer;
    function updateSelection() {
      $("gearAdd").disabled = selected.size === 0;
      $("gearAdd").textContent = selected.size ? `Add ${selected.size} to ${bag.replaceAll("_", " ")}` : "Add selected gear";
    }
    async function render() {
      const current = ++request;
      const query = new URLSearchParams({ query: $("gearSearch").value.trim(), offset });
      try {
        const results = await api(`/api/${game}_library?${query}`);
        if (!dialog.open || current !== request) return;
        $("gearCount").textContent = results.total ? `${offset + 1}–${offset + results.items.length} of ${results.total}` : "No matching gear";
        $("gearPrev").disabled = offset === 0;
        $("gearNext").disabled = results.next === null;
        $("gearResults").replaceChildren();
        for (const item of results.items) {
          const row = document.createElement("label");
          row.className = "gear-result";
          const check = document.createElement("input");
          check.type = "checkbox";
          check.checked = selected.has(item.code);
          check.onchange = () => {
            if (check.checked) selected.set(item.code, item);
            else selected.delete(item.code);
            updateSelection();
          };
          const name = document.createElement("span");
          name.textContent = item.name;
          const detail = document.createElement("span");
          detail.className = "muted tiny";
          detail.textContent = `Lv ${item.level}`;
          row.append(check, name, detail);
          $("gearResults").append(row);
        }
      } catch (error) {
        if (current === request) $("gearStatus").textContent = error.message;
      }
    }
    $("gearSearch").value = "";
    $("gearStatus").textContent = "";
    $("gearCount").textContent = "";
    $("gearResults").replaceChildren();
    $("gearSearch").oninput = () => {
      offset = 0;
      request++;
      clearTimeout(timer);
      timer = setTimeout(render, 130);
    };
    $("gearPrev").onclick = () => { offset = Math.max(0, offset - 60); render(); };
    $("gearNext").onclick = () => { offset += 60; render(); };
    $("gearClose").onclick = () => { if (!state.busy) dialog.close(); };
    dialog.oncancel = (event) => { if (state.busy) event.preventDefault(); };
    $("gearForm").onsubmit = async (event) => {
      event.preventDefault();
      $("gearAdd").disabled = true;
      const level = $("gearLevel").value;
      const result = await itemOps({ bag, import_items: [...selected.values()].map(({ code }) => ({
        code, bag, ...(level ? { level: Number(level) } : {}),
      })) });
      if (result?.ok) dialog.close();
      else {
        $("gearStatus").textContent = result?.error || "Unable to add the selected gear";
        updateSelection();
      }
    };
    updateSelection();
    dialog.showModal();
    render();
  }

  async function loadCosmetics() {
    const { game, selected } = state;
    const path = state.working || (state.selected && state.selected.path);
    const host = $("cosCategories");
    host.innerHTML = "";
    $("colorForm").classList.add("hidden");
    if (!path) {
      $("cosApplied").textContent = "Open a working copy first.";
      return;
    }
    const data = await api(
      `/api/cosmetics?game=${encodeURIComponent(state.game)}&path=${encodeURIComponent(path)}&user_id=${encodeURIComponent(uid())}`
    );
    if (game !== state.game || selected !== state.selected) return;
    if (!data.ok && data.error) {
      $("cosApplied").textContent = data.error;
      return;
    }
    for (const c of data.categories || []) {
      const el = document.createElement("div");
      el.className = "cos-card";
      el.innerHTML = `<strong>${escapeHtml(c.label || c.id)}</strong><span>${escapeHtml(c.count)} entries</span>`;
      host.appendChild(el);
    }
    if (data.applied?.colors?.length === 3) {
      $("colorForm").classList.remove("hidden");
      const willow = ["bl2", "tps"].includes(game);
      $("willowAppearance").classList.toggle("hidden", !willow);
      if (willow) {
        $("willowHead").value = data.applied.head || "";
        $("willowSkin").value = data.applied.skin || "";
      }
      $("characterColors").querySelectorAll("input").forEach((input, index) => {
        input.value = "#" + data.applied.colors[index];
      });
    }
    $("cosApplied").textContent = JSON.stringify(
      { applied: data.applied || {}, note: data.note || "", total: data.total_entries },
      null,
      2
    );
  }

  function unlockCosmetics() {
    return runWrite(async () => {
      const path = await ensureWorking();
      if (!path) return;
      const res = await api("/api/cosmetics", {
        body: { game: state.game, path, actions: { unlock_all: true }, user_id: uid() },
      });
      if (!res.ok) {
        await modalPrompt("Cosmetics", res.error || "Failed", "", { input: false });
        return;
      }
      recordChanges(res, ["Cosmetics updated"]);
      await loadCosmetics();
      status("Cosmetics applied");
    });
  }

  let toolboxDraft = null;
  let toolboxReady;
  const willowCampaign = window.createWillowCampaign({
    api,
    confirm: confirmBox,
    context: () => ({
      game: state.game,
      path: ["bl2", "tps", "bl3", "ttwl"].includes(state.game) && state.kind === "character" && state.ready
        ? state.working || state.source : "",
    }),
    onError: showError,
    apply: ({ game, path, changes }) => runWrite(async () => {
      if (game !== state.game || path !== (state.working || state.source)) return false;
      const working = await ensureWorking();
      if (!working) return false;
      const family = ["bl3", "ttwl"].includes(game) ? "oak" : "willow";
      const result = await api(`/api/${family}/campaign`, { body: { game, path: working, changes } });
      if (!result.ok) {
        await modalPrompt("Campaign edits were not applied", result.error, "", { input: false });
        return false;
      }
      recordChanges(result);
      status("Campaign edits applied");
      return true;
    }),
  });
  const bl1Campaign = window.createBl1Campaign({
    api,
    canEdit: () => state.game === "bl1" && state.kind === "character" && state.ready,
    getPath: () => state.game === "bl1" && state.kind === "character" && state.ready
      ? state.working || state.source : "",
    onError: showError,
    confirm: confirmBox,
    apply: (path, changes) => runWrite(async () => {
      if (state.game !== "bl1" || path !== (state.working || state.source)) return false;
      const working = await ensureWorking();
      if (!working) return false;
      const result = await api("/api/bl1/campaign", { body: { path: working, changes } });
      if (!result.ok) {
        await modalPrompt("Campaign edits were not applied", result.error, "", { input: false });
        return false;
      }
      recordChanges(result);
      status("Campaign edits applied");
      return true;
    }),
  });

  function refreshToolboxControls() {
    const ready = state.game === "bl4" && state.ready && !!state.working;
    const attached = ready && toolboxDraft?.path === state.working;
    $("btnToolboxLoad").disabled = !ready;
    $("btnToolboxApply").disabled = !attached;
    $("toolboxStatus").textContent = attached
      ? `Editing ${toolboxDraft.name} · Apply to keep changes in Studio`
      : ready ? "Load the current working copy into Save / YAML." : "Open a working copy from the save library to edit it here.";
  }

  async function loadToolboxDraft() {
    const path = state.working;
    if (state.game !== "bl4" || !path || !state.ready) return;
    await toolboxReady;
    const frame = $("toolboxFrame").contentWindow;
    if (!frame?.stxEnsureFullAppScripts) throw new Error("Toolbox failed to load.");
    await frame.stxEnsureFullAppScripts();
    for (const id of ["savFileInput", "profileSavFileInput", "yamlFileInput"]) {
      const input = frame.document.getElementById(id);
      input?.addEventListener("change", detachToolboxDraft);
    }
    const current = frame.getYamlText().text;
    if (current && current !== toolboxDraft?.yaml
        && !await confirmBox("Replace Toolbox YAML?", "Loading this working copy will replace the YAML currently in Toolbox.")) return;
    const result = await api("/api/bl4/toolbox", { body: { path, user_id: uid() } });
    if (state.game !== "bl4" || path !== state.working) return;
    if (!result.ok) throw new Error(result.error);
    frame.setYamlText(result.yaml);
    const { el, text } = frame.getYamlText();
    el.dispatchEvent(new frame.Event("input", { bubbles: true }));
    toolboxDraft = { path, revision: result.revision, name: result.name, yaml: text };
    frame.stxOpenSaveYamlDrawer();
    refreshToolboxControls();
  }

  function detachToolboxDraft() {
    if (!this.files?.length) return;
    toolboxDraft = null;
    refreshToolboxControls();
  }

  async function applyToolboxDraft() {
    const path = state.working;
    if (state.game !== "bl4" || !state.ready || !path || toolboxDraft?.path !== path) return;
    const yaml = $("toolboxFrame").contentWindow.getYamlText().text;
    if (yaml === toolboxDraft.yaml) {
      status("No Toolbox changes to apply");
      return;
    }
    const result = await api("/api/bl4/toolbox", {
      body: { path, revision: toolboxDraft.revision, yaml, user_id: uid() },
    });
    if (!result.ok) {
      await modalPrompt("Toolbox edits were not applied", result.error, "", { input: false });
      return;
    }
    toolboxDraft = { ...toolboxDraft, revision: result.revision, yaml };
    recordChanges(result);
    await showInspect(path);
    status("Toolbox edits applied to the working copy");
  }

  function switchTab(name) {
    document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("on", t.dataset.tab === name));
    document.querySelectorAll(".pane").forEach((p) => p.classList.toggle("on", p.id === `pane-${name}`));
    document.documentElement.classList.toggle("toolbox-open", name === "toolbox");
    if (name === "toolbox") {
      const frame = $("toolboxFrame");
      if (!toolboxReady) {
        toolboxReady = new Promise((resolve) => frame.addEventListener("load", resolve, { once: true }));
        frame.src = "/toolbox/";
      }
      refreshToolboxControls();
    }
    if (name === "items") loadItems().catch(showError);
    if (name === "cosmetics") loadCosmetics().catch(showError);
    if (name === "campaign") bl1Campaign.load().catch(showError);
    if (name === "willow") willowCampaign.load().catch(showError);
    if (name === "locker") loadBl1Locker().catch(showError);
    if (name === "loadouts") loadEquipmentLoadouts().catch(showError);
  }

  const loadoutGames = new Set(["bl2", "tps", "bl3", "ttwl"]);
  let loadouts = [];
  let loadoutsGame = "";
  let loadoutRequest = 0;

  function renderLoadouts() {
    const host = $("loadoutCards");
    host.replaceChildren();
    const ready = state.ready && state.kind === "character";
    const filter = $("loadoutFilter").value.toLowerCase().trim();
    const saved = loadoutsGame === state.game ? loadouts : [];
    const visible = saved.filter((entry) => entry.name.toLowerCase().includes(filter));
    $("btnCaptureLoadout").disabled = !ready;
    $("loadoutStatus").textContent = !saved.length ? "Save a character’s equipped gear to build your loadout library."
      : !visible.length ? "No matching loadouts." : `${visible.length} loadout(s)`;
    for (const entry of visible) {
      const card = document.createElement("article");
      card.className = "loadout-card";
      const title = document.createElement("h3");
      title.textContent = entry.name;
      const slots = document.createElement("dl");
      slots.className = "loadout-slots";
      for (const slot of entry.slots) {
        const label = document.createElement("dt");
        label.textContent = slot.label;
        const item = document.createElement("dd");
        item.textContent = slot.item;
        slots.append(label, item);
      }
      const controls = document.createElement("div");
      controls.className = "bag-tabs";
      const option = document.createElement("label");
      const add = document.createElement("input");
      add.type = "checkbox";
      add.disabled = !ready;
      option.append(add, "Add missing gear to backpack");
      const button = (label, action, style = "ghost") => {
        const control = document.createElement("button");
        control.type = "button";
        control.className = "btn " + style;
        control.textContent = label;
        control.onclick = () => runWrite(action);
        return control;
      };
      const restore = button("Restore", async () => {
        if (state.game !== entry.game || !state.ready || state.kind !== "character") return;
        const path = await ensureWorking();
        if (!path) return;
        const result = await api("/api/loadouts", { body: { action: "restore", game: entry.game, id: entry.id, path, add_missing: add.checked } });
        if (!result.ok) return modalPrompt("Loadout could not be restored", result.error, "", { input: false });
        recordChanges(result);
        await showInspect(path);
        status(`Restored ${entry.name}`);
      }, "cyan");
      restore.disabled = !ready;
      controls.append(restore, option, button("Rename…", async () => {
        const name = await modalPrompt("Rename loadout", "Enter a new name.", entry.name);
        if (name?.trim() && name.trim() !== entry.name) await changeLoadouts(entry.game, { action: "rename", id: entry.id, name });
      }), button("Delete…", async () => {
        if (await confirmBox("Delete loadout?", `Remove “${entry.name}” from your loadout library?`)) {
          await changeLoadouts(entry.game, { action: "delete", id: entry.id });
        }
      }));
      card.append(title, slots, controls);
      host.append(card);
    }
  }

  async function loadEquipmentLoadouts() {
    const game = state.game;
    const request = ++loadoutRequest;
    if (game !== loadoutsGame) renderLoadouts();
    const result = await api(`/api/loadouts?game=${encodeURIComponent(game)}`);
    if (state.game !== game || request !== loadoutRequest) return;
    if (!result.ok) throw new Error(result.error);
    loadoutsGame = game;
    loadouts = result.loadouts;
    renderLoadouts();
  }

  async function changeLoadouts(game, values) {
    ++loadoutRequest;
    const result = await api("/api/loadouts", { body: { game, ...values } });
    if (!result.ok) return modalPrompt("Loadout could not be saved", result.error, "", { input: false });
    if (state.game !== game) return;
    loadoutsGame = game;
    loadouts = result.loadouts;
    renderLoadouts();
  }

  let bl1Locker = [];
  const lockerSelection = new Set();

  function renderBl1Locker() {
    $("lockerAddToSave").disabled = !lockerSelection.size || !state.ready || state.kind !== "character";
    $("lockerExport").disabled = !bl1Locker.length;
    const query = $("lockerSearch").value.trim().toLowerCase();
    const visible = bl1Locker.filter((row) => `${row.name} ${row.notes} ${row.kind}`.toLowerCase().includes(query));
    const statusText = bl1Locker.length
      ? `${visible.length} shown · ${lockerSelection.size} selected`
      : "Store gear from Items or import a WillowTree locker.";
    $("lockerStatus").textContent = statusText;
    const rows = $("lockerRows");
    rows.replaceChildren();
    for (const row of visible) {
      const card = document.createElement("article");
      card.className = "locker-card";
      const label = document.createElement("label");
      const select = document.createElement("input");
      select.type = "checkbox";
      select.checked = lockerSelection.has(row.id);
      select.onchange = () => {
        if (select.checked) lockerSelection.add(row.id);
        else lockerSelection.delete(row.id);
        $("lockerAddToSave").disabled = !lockerSelection.size || !state.ready || state.kind !== "character";
        $("lockerStatus").textContent = `${visible.length} shown · ${lockerSelection.size} selected`;
      };
      const name = document.createElement("h3");
      name.textContent = row.name;
      label.append(select, name);
      const info = document.createElement("div");
      const meta = document.createElement("p");
      meta.className = "muted tiny";
      meta.textContent = `Level ${row.level} · ${row.kind} · Rating ${row.rating}/5`;
      info.append(label, meta);
      if (row.notes) {
        const notes = document.createElement("p");
        notes.textContent = row.notes;
        info.append(notes);
      }
      const actions = document.createElement("div");
      actions.className = "bag-tabs";
      const controls = [
        ["Edit details…", async () => {
          const name = await modalPrompt("Gear name", "Name this locker entry.", row.name);
          if (!name?.trim()) return;
          const notes = await modalPrompt("Gear notes", "Add notes for this entry.", row.notes, { multiline: true });
          if (notes == null) return;
          const rating = await modalPrompt("Rating", "Choose a rating.", String(row.rating), { options: ["0", "1", "2", "3", "4", "5"] });
          if (rating != null) await changeBl1Locker({ action: "update", id: row.id, fields: { name, notes, rating: Number(rating) } });
        }],
        ["Copy code", async () => { await navigator.clipboard.writeText(row.code); status("Copied locker gear code"); }],
        ["Remove", async () => {
          if (await confirmBox("Remove locker entry?", row.name)) {
            lockerSelection.delete(row.id);
            await changeBl1Locker({ action: "remove", ids: [row.id] });
          }
        }],
      ];
      for (const [text, handler] of controls) {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "btn ghost";
        button.textContent = text;
        button.onclick = () => handler().catch(showError);
        actions.append(button);
      }
      card.append(info, actions);
      rows.append(card);
    }
  }

  async function loadBl1Locker() {
    const result = await api("/api/bl1/locker");
    if (state.game !== "bl1") return;
    bl1Locker = result.entries;
    renderBl1Locker();
  }

  async function changeBl1Locker(body) {
    const result = await api("/api/bl1/locker", { body });
    if (!result.ok) throw new Error(result.error || "Locker update failed");
    bl1Locker = result.entries;
    if (state.game === "bl1") renderBl1Locker();
    return result;
  }

  function wireUi() {
    $("loadoutFilter").oninput = renderLoadouts;
    $("btnCaptureLoadout").onclick = () => runWrite(async () => {
      const { game, working, source } = state;
      if (!loadoutGames.has(game) || !state.ready || state.kind !== "character" || !(working || source)) return;
      const name = await modalPrompt("Save equipped gear", "Name this loadout.", state.summary.name || "");
      if (name?.trim()) await changeLoadouts(game, { action: "capture", name, path: working || source });
    });
    $("lockerSearch").oninput = renderBl1Locker;
    $("btnBl1Locker").onclick = async () => {
      const indexes = new Set(selectedIndexes());
      const entries = (indexes.size ? state.items.filter((row) => row.bag === state.bag && indexes.has(row.index))
        : [state.focusItem]).filter((row) => row?.code).map(({ name, code }) => ({ name, code }));
      if (!entries.length) return status("Select gear to store in the locker");
      try {
        await changeBl1Locker({ action: "add", entries });
        status(`Stored ${entries.length} gear item(s) in Locker`);
      } catch (error) { showError(error); }
    };
    $("lockerImport").onclick = async () => {
      try {
        const picked = await api("/api/dialog/open", { body: { title: "Import WillowTree gear", patterns: [["WillowTree gear", "*.wtl *.xml"]] } });
        if (!picked.path) return;
        const file = await api("/api/io/read", { body: { path: picked.path } });
        const result = await changeBl1Locker({ action: "import_wtl", text: file.text });
        status(result.skipped ? `Locker imported · ${result.skipped} blank or invalid entries skipped` : "Locker imported");
      } catch (error) { showError(error); }
    };
    $("lockerExport").onclick = async () => {
      try {
        const picked = await api("/api/dialog/save", { body: { title: "Export WillowTree locker", ext: ".wtl", patterns: [["WillowTree locker", "*.wtl"]] } });
        if (!picked.path) return;
        const ids = lockerSelection.size ? [...lockerSelection] : bl1Locker.map((row) => row.id);
        const exported = await api("/api/bl1/locker_export", { body: { ids } });
        await api("/api/io/write", { body: { path: picked.path, text: exported.text } });
        status("Locker exported");
      } catch (error) { showError(error); }
    };
    $("lockerAddToSave").onclick = async () => {
      const destinations = state.bags.filter((bag) => bag === "bank" || bag === "backpack");
      const choice = destinations.length > 1
        ? await modalPrompt("Add locker gear", "Choose a destination in this character’s save.", "0",
          { options: destinations.map((bag) => bag === "bank" ? "Bank" : "Backpack") }) : "0";
      if (choice == null || !destinations[Number(choice)]) return;
      const bag = destinations[Number(choice)];
      const import_items = bl1Locker.filter((row) => lockerSelection.has(row.id)).map(({ code }) => ({ code, bag }));
      if (import_items.length && state.game === "bl1") await itemOps({ bag, import_items });
    };
    $("btnToolboxLibrary").onclick = () => switchTab("items");
    $("btnToolboxLoad").onclick = () => runWrite(loadToolboxDraft);
    $("btnToolboxApply").onclick = () => runWrite(applyToolboxDraft);
    $("btnScan").onclick = () => scanFolder(false).catch(showError);
    $("btnFolder").onclick = () => chooseFolder().catch(showError);
    $("btnOpen").onclick = () => runWrite(async () => {
      await openWorking();
      if (state.game !== "bl4" || !state.working || !state.ready) return;
      switchTab("toolbox");
      if (toolboxDraft?.path !== state.working) await loadToolboxDraft();
    });
    $("btnInstall").onclick = () => runWrite(install);
    $("btnUndo").onclick = () => stepHistory("undo");
    $("btnRedo").onclick = () => stepHistory("redo");
    document.addEventListener("keydown", (event) => {
      if (event.defaultPrevented || !event.ctrlKey || event.altKey || event.repeat
        || event.target.closest("input, textarea, select, [contenteditable]")
        || document.querySelector("dialog[open], #modal:not(.hidden)")) return;
      const key = event.key.toLowerCase();
      if (key !== "z" && key !== "y") return;
      const direction = key === "y" || event.shiftKey ? "redo" : "undo";
      if (!state.ready || !state.history[direction]) return;
      event.preventDefault();
      stepHistory(direction);
    });
    $("btnFreshCopy").onclick = () => runWrite(async () => {
      if (!state.working) return;
      if (await confirmBox("Start fresh copy?", "Copy the current original save. The previous copy stays in Exports.")) {
        await openWorking(true);
      }
    });
    $("btnBl1Restore").onclick = () => runWrite(async () => {
      if (state.game !== "bl1" || !state.ready || !state.source) return;
      const source = state.source;
      const patterns = state.kind === "profile" ? [["Profile backup", "*.bin"]] : [["Character backup", "*.sav"]];
      const picked = await api("/api/dialog/open", { body: { title: "Choose a backup to stage", patterns } });
      if (!picked.path) return;
      const result = await api("/api/bl1/restore_backup", { body: { source, backup: picked.path } });
      if (!result.ok) {
        await modalPrompt("Backup could not be staged", result.error, "", { input: false });
        return;
      }
      state.working = result.working;
      state.focusItem = null;
      state.staged = ["Staged a backup restore. Install to replace the original."];
      state.drafts.set(state.working, { staged: state.staged, siblingProfile: state.siblingProfile });
      applyWorkingStatus(result.working_copy);
      renderReview();
      await showInspect(state.working);
      status("Backup staged for review");
    });
    $("btnExportSave").onclick = () => runWrite(async () => {
      const { game, working } = state;
      if (!working) return;
      const ext = working.toLowerCase().endsWith(".bin") ? ".bin" : ".sav";
      const picked = await api("/api/dialog/save", { body: { title: "Export working save", ext } });
      if (!picked.path) return;
      const result = await api("/api/export_save", {
        body: { game, working, destination: picked.path, user_id: uid() },
      });
      if (!result.ok) return status(result.error);
      status(`Exported ${result.path}`);
    });
    $("btnDuplicateOakSave").onclick = () => runWrite(async () => {
      const { game, kind } = state;
      const source = state.working || state.source;
      if (!["bl2", "tps", "aodk", "bl3", "ttwl"].includes(game) || kind !== "character" || !source || !state.ready) return;
      const willow = ["bl2", "tps", "aodk"].includes(game);
      const picked = await api("/api/dialog/save", { body: {
        title: willow ? "Duplicate character to an unused slot, such as Save0002.sav" : "Duplicate character to an unused slot, such as A.sav", ext: ".sav",
        patterns: [["Character save", "*.sav"]],
      } });
      if (!picked.path || state.game !== game || (state.working || state.source) !== source) return;
      const result = await api(willow ? "/api/willow/duplicate" : "/api/oak/duplicate", { body: { game, source, destination: picked.path } });
      if (!result.ok) {
        await modalPrompt("Character could not be duplicated", result.error, "", { input: false });
        return;
      }
      await refreshLibrary();
      status(`Character duplicated to ${result.path}`);
    });
    $("btnReadAccount").onclick = () => {
      if (state.selected) showInspect(state.working || state.selected.path).catch(showError);
    };
    $("btnOpenFile").onclick = async () => {
      if (state.busy) return;
      const game = state.game;
      const result = await api("/api/dialog/open", {
        body: { title: `Open ${state.gamesMeta[game].title} save`, patterns: [
          ["Game saves and profiles", "*.sav *.bin"], ["All files", "*.*"],
        ] },
      });
      if (!result.path || game !== state.game) return;
      const label = result.path.split(/[\\/]/).pop();
      await selectCard({ path: result.path, label, kind: /^profile/i.test(label) ? "profile" : "character" });
    };
    $("btnEditParts").onclick = () => openParts().catch(showError);
    $("btnBl1Build").onclick = async () => {
      const choice = await modalPrompt("Build gear", "Choose which type of gear to build.", "0",
        { options: ["Weapon", "Item"] });
      if (choice != null) await openParts(choice === "0" ? "weapon" : "item").catch(showError);
    };
    $("btnEquipItem").onclick = () => {
      if (state.focusItem) itemOps({ bag: "backpack", indexes: [state.focusItem.index], equip_slot: Number($("equipSlot").value) });
    };
    $("btnUnequipItem").onclick = () => {
      if (state.focusItem) itemOps({ bag: state.bag, indexes: [state.focusItem.index], unequip: true });
    };
    $("btnGearLibrary").onclick = openGearLibrary;
    $("partsClose").onclick = () => { if (!state.busy) $("partsDialog").close(); };
    $("partsDialog").addEventListener("cancel", (event) => { if (state.busy) event.preventDefault(); });
    $("profileForm").onsubmit = (event) => {
      event.preventDefault();
      runWrite(async () => {
        const changed = [...$("profileForm").querySelectorAll("input")]
          .filter((input) => input.value !== input.dataset.original);
        if (!changed.length) return status("No profile changes to apply");
        if (!changed.every((input) => input.reportValidity())) return;
        const actions = Object.fromEntries(changed.map((input) => [input.name, Number(input.value)]));
        const path = await ensureWorking();
        if (!path) return;
        const result = await api("/api/profile", { body: { game: state.game, path, actions, user_id: uid() } });
        if (!result.ok) return status(result.error);
        recordChanges(result);
        await showInspect(path);
        status("Updated profile working copy");
      });
    };
    $("colorForm").onsubmit = (event) => {
      event.preventDefault();
      runWrite(async () => {
        const colors = [...$("characterColors").querySelectorAll("input")].map((input) => input.value);
        const actions = { colors };
        if (["bl2", "tps"].includes(state.game)) {
          actions.head = $("willowHead").value.trim();
          actions.skin = $("willowSkin").value.trim();
        }
        const path = await ensureWorking();
        if (!path) return;
        const result = await api("/api/cosmetics", {
          body: { game: state.game, path, user_id: uid(), actions },
        });
        if (!result.ok) return status(result.error);
        recordChanges(result);
        await loadCosmetics();
        status("Updated character appearance");
      });
    };
    $("btnOpenProfile").onclick = openSiblingProfile;
    $("btnHelp").onclick = () =>
      modalPrompt(
        "Help",
        "1) Pick a game\n2) Scan or choose saves folder\n3) Select a card → Open working copy\n4) Edit Items / Cosmetics / Character\n5) Review → Install (auto-backup)",
        "",
        { input: false }
      );
    $("libSearch").oninput = () => refreshLibrary();
    $("itemFilter").oninput = () => renderItems();
    $("sortItems").onchange = () => renderItems();
    $("chkAll").onchange = () => {
      const on = $("chkAll").checked;
      document.querySelectorAll("#itemsBody tr[data-index]").forEach((tr) => {
        tr.classList.toggle("selected", on);
        tr.querySelector(".row-check").checked = on;
      });
    };
    document.querySelectorAll(".tab").forEach((t) => {
      t.onclick = () => switchTab(t.dataset.tab);
    });
    $("levelSlider").oninput = () => {
      $("levelVal").textContent = $("levelSlider").value;
    };
    $("btnApplyLevel").onclick = () => applySimple({ set_level: Number($("levelSlider").value) });
    $("btnApplyChar").onclick = applyCharacter;
    $("btnClearLost").onclick = () => applySimple({ clear_lost_loot: true });
    $("btnMaxProfileSDU").onclick = () => applySimple({
      bl3: { max_profile_sdus_bl3: true }, bl4: { max_sdu_bl4: true }, ttwl: { max_profile_sdus_ttwl: true },
    }[state.game]);
    $("btnBL3Science").onclick = () => applySimple({ max_science_bl3: true });
    $("btnBL4Shortcuts").onclick = () => applySimple({ unlock_shortcuts_bl4: true });
    $("btnUnlockFromProfile").onclick = unlockCosmetics;
    $("btnUnlockAllCos").onclick = unlockCosmetics;
    $("btnRefreshCos").onclick = loadCosmetics;

    renderSimpleChips();

    $("btnAddCode").onclick = async () => {
      const code = await modalPrompt("Add items", state.game === "bl1"
        ? "Paste one WillowTree item or weapon, or one Studio gear code per line."
        : "Paste one code per line.", "", { multiline: true });
      if (code == null || !String(code).trim()) return;
      if (state.game === "bl1") {
        try {
          const result = await api("/api/parse_import", { body: { game: state.game, bag: state.bag, text: code } });
          await itemOps({ import_items: result.items, bag: state.bag });
        } catch (error) {
          await modalPrompt("Import failed", error.message, "", { input: false });
        }
        return;
      }
      const lines = String(code)
        .split(/\r?\n/)
        .map((s) => s.trim())
        .filter(Boolean);
      if (lines.length === 1) await itemOps({ add: lines[0], bag: state.bag });
      else
        await itemOps({
          import_items: lines.map((c) => ({ code: c, bag: state.bag })),
          bag: state.bag,
        });
    };
    $("btnRemoveItems").onclick = async () => {
      const idxs = selectedIndexes();
      if (!idxs.length) return modalPrompt("Select items", "Select one or more rows first.", "", { input: false });
      await itemOps({ remove_indexes: idxs, bag: state.bag });
    };
    $("btnDuplicate").onclick = async () => {
      const idxs = selectedIndexes();
      if (!idxs.length) return modalPrompt("Select items", "Select rows to duplicate.", "", { input: false });
      await itemOps({ duplicate: true, indexes: idxs, bag: state.bag });
    };
    $("btnMoveBag").onclick = () => promptMoveCopy("move");
    $("btnCopyBag").onclick = () => promptMoveCopy("copy");
    $("btnBankCapacity").onclick = async () => {
      const capacity = await modalPrompt("Bank capacity", "Enter the total number of bank slots, up to 5000.",
        String(state.summary.bank_capacity));
      if (capacity == null || !/^\d+$/.test(capacity.trim())) return;
      await itemOps({ bag: "bank", bank_capacity: Number(capacity) });
    };
    $("btnInspMove").onclick = () => {
      if (state.focusItem) {
        document.querySelectorAll("#itemsBody tr[data-index]").forEach((tr) => {
          const on = Number(tr.dataset.index) === Number(state.focusItem.index);
          tr.classList.toggle("selected", on);
          tr.querySelector(".row-check").checked = on;
        });
      }
      promptMoveCopy("move");
    };
    $("btnInspCopyBag").onclick = () => {
      if (state.focusItem) {
        document.querySelectorAll("#itemsBody tr[data-index]").forEach((tr) => {
          const on = Number(tr.dataset.index) === Number(state.focusItem.index);
          tr.classList.toggle("selected", on);
          tr.querySelector(".row-check").checked = on;
        });
      }
      promptMoveCopy("copy");
    };
    $("btnSetLevel").onclick = async () => {
      const idxs = selectedIndexes();
      if (!idxs.length) return modalPrompt("Select items", "Select rows first.", "", { input: false });
      const lvl = await modalPrompt("Set level", "Item level:", "50");
      if (lvl == null || lvl === "") return;
      await itemOps({ set_level: Number(lvl), indexes: idxs, bag: state.bag });
    };
    $("btnMassLevel").onclick = async () => {
      const lvl = await modalPrompt("Mass level", "Set ALL items in this bag to:", "50");
      if (lvl == null || lvl === "") return;
      await itemOps({ mass_level: Number(lvl), bag: state.bag });
    };
    $("btnMatchLevel").onclick = () => itemOps({ match_character_level: true, bag: state.bag });
    $("btnSetMayhem").onclick = async () => {
      const idxs = selectedIndexes();
      if (!idxs.length) return modalPrompt("Select items", "Select rows first.", "", { input: false });
      const wonderlands = state.game === "ttwl";
      const label = wonderlands ? "gear tier" : "Mayhem";
      const lvl = await modalPrompt(`Set ${label}`, wonderlands
        ? "Choose the tier for the selected gear." : "Mayhem level from 0 to 10.", wonderlands ? "4" : "10",
        { options: wonderlands ? GEAR_TIERS : null });
      if (lvl == null || lvl === "") return;
      await itemOps({ set_mayhem: Number(lvl), indexes: idxs, bag: state.bag });
    };
    $("btnMassMayhem").onclick = async () => {
      const wonderlands = state.game === "ttwl";
      const label = wonderlands ? "gear tier" : "Mayhem";
      const lvl = await modalPrompt(`Bulk ${label}`, wonderlands
        ? "Choose the tier for eligible gear in this bag." : "Mayhem level from 0 to 10.", wonderlands ? "4" : "10",
        { options: wonderlands ? GEAR_TIERS : null });
      if (lvl == null || lvl === "") return;
      await itemOps({ mass_mayhem: Number(lvl), bag: state.bag });
    };
    $("btnReplaceCode").onclick = () => replaceSelectedCode();
    $("btnInspReplace").onclick = () => {
      if (state.focusItem) {
        document.querySelectorAll("#itemsBody tr[data-index]").forEach((tr) => {
          const on = Number(tr.dataset.index) === Number(state.focusItem.index);
          tr.classList.toggle("selected", on);
          tr.querySelector(".row-check").checked = on;
        });
      }
      replaceSelectedCode();
    };
    $("btnInspMayhem").onclick = () => selectFocused() && $("btnSetMayhem").click();
    $("btnFavorite").onclick = async () => {
      const idxs = selectedIndexes();
      if (!idxs.length) return modalPrompt("Select items", "Select rows first.", "", { input: false });
      await itemOps({ favorite: true, indexes: idxs, bag: state.bag });
    };
    $("btnJunk").onclick = async () => {
      const idxs = selectedIndexes();
      if (!idxs.length) return modalPrompt("Select items", "Select rows first.", "", { input: false });
      await itemOps({ junk: true, indexes: idxs, bag: state.bag });
    };
    $("btnClearFlags").onclick = () => itemOps({ favorite: false, junk: false, indexes: selectedIndexes(), bag: state.bag });
    $("btnCopyCode").onclick = async () => {
      const it = state.focusItem;
      if (!it) return;
      const code = it.gear_text || it.code || it.serial || "";
      try {
        await navigator.clipboard.writeText(code);
        status(it.gear_text ? "Copied WillowTree text" : "Copied code");
      } catch {
        await modalPrompt("Code", code, "", { input: false });
      }
    };
    $("btnInspLevel").onclick = () => selectFocused() && $("btnSetLevel").click();
    $("btnInspDup").onclick = () => {
      if (state.focusItem) {
        document.querySelectorAll("#itemsBody tr[data-index]").forEach((tr) => {
          const on = Number(tr.dataset.index) === Number(state.focusItem.index);
          tr.classList.toggle("selected", on);
          tr.querySelector(".row-check").checked = on;
        });
      }
      $("btnDuplicate").click();
    };
    $("btnImport").onclick = async () => {
      const { game, selected, bag } = state;
      const active = () => game === state.game && selected === state.selected && bag === state.bag;
      try {
        const picked = await api("/api/dialog/open", { body: {
          title: "Import items", patterns: [["Item lists", "*.txt *.csv *.xml"], ["All", "*.*"]],
        } });
        if (!picked.path || !active()) return;
        const file = await api("/api/io/read", { body: { path: picked.path } });
        const parsed = await api("/api/parse_import", {
          body: { game, text: file.text, filename: picked.path, bag },
        });
        if (!active()) return;
        if (!parsed.items?.length) return modalPrompt("Import", "No items found.", "", { input: false });
        let keepBags = false;
        if (parsed.items.some((item) => item.bag !== bag)) {
          const writable = state.bags.filter((target) => !["equipped", "gun_rack"].includes(target));
          const matching = parsed.items.every((item) => writable.includes(item.bag));
          const target = `Import all to ${bag.replaceAll("_", " ")}`;
          const destination = await modalPrompt(
            "Import destination",
            matching ? "This file has items assigned to other bags." : "Some of the file’s bags are unavailable on this save.",
            "0",
            { options: matching ? [target, "Use the bags in the file"] : [target] }
          );
          if (destination == null || !active()) return;
          keepBags = destination === "1";
        }
        const items = keepBags ? parsed.items : parsed.items.map((item) => ({ ...item, bag }));
        await itemOps({ import_items: items, bag });
      } catch (error) {
        if (active()) await modalPrompt("Import failed", error.message, "", { input: false });
      }
    };
    $("btnExport").onclick = () => runWrite(async () => {
      const selected = new Set(selectedIndexes());
      const rows = visibleItems().filter((item) => (item.code || item.serial) && (!selected.size || selected.has(item.index)));
      if (!rows.length) return modalPrompt("Export", "Nothing to export.", "", { input: false });
      const picked = await api("/api/dialog/save", { body: {
        title: selected.size ? "Export selected items" : "Export visible items",
        ext: ".txt", patterns: [["Text", "*.txt"], ["CSV", "*.csv"], ["XML", "*.xml"]],
      } });
      if (!picked.path) return;
      const low = picked.path.toLowerCase();
      const fmt = low.endsWith(".csv") ? "csv" : low.endsWith(".xml") ? "xml" : "txt";
      const exported = await api("/api/export_text", { body: { items: rows, format: fmt } });
      await api("/api/io/write", { body: { path: picked.path, text: exported.text } });
      status(`Exported ${rows.length} item(s)`);
    });
    $("btnConvert").onclick = async () => {
      if (!["bl3", "bl4"].includes(state.game)) {
        return modalPrompt("Convert", "Convert is available for BL3 and BL4.", "", { input: false });
      }
      const src = await api("/api/dialog/open", {
        body: { title: "Source save", patterns: [["Save", "*.sav"], ["All", "*.*"]] },
      });
      if (!src.path) return;
      const dest = await api("/api/dialog/save", { body: { title: "Destination save", ext: ".sav" } });
      if (!dest.path) return;
      let from_id = "",
        to_id = "",
        mode = "pc-ps";
      if (state.game === "bl4") {
        from_id = $("convFrom").value.trim() || (await modalPrompt("From user id", "Steam/Epic id:", "")) || "";
        to_id = $("convTo").value.trim() || (await modalPrompt("To user id", "Steam/Epic id:", "")) || "";
        mode = "steam-epic";
      }
      const res = await api("/api/convert", {
        body: { game: state.game, src: src.path, dest: dest.path, from_id, to_id, mode },
      });
      $("convertMeta").textContent = res.ok ? (res.changes || ["OK"]).join("\n") : res.error || "Convert failed";
      if (res.ok) pushStage(`Converted → ${dest.path}`);
    };
  }

  async function boot() {
    wireUi();
    await api("/api/ensure_dirs", { body: {} });
    const meta = await api("/api/meta");
    $("versionText").textContent = `${meta.app} ${meta.version}`;
    const cfg = await api("/api/config");
    state.cfg = cfg || {};
    const games = (await api("/api/games")).games || [];
    state.cfg._games = games;
    state.game = cfg.last_game || games[0]?.id || "bl3";
    renderGames(games);
    state.caps = (state.gamesMeta[state.game] || games.find((g) => g.id === state.game) || {}).caps || {};
    applyGameCaps();
    if (state.game === "bl4") switchTab("toolbox");
    const folders = cfg.game_folders || {};
    state.folder = folders[state.game] || "";
    $("folderPath").textContent = state.folder || "No folder";
    renderBagTabs();
    renderReview();
    setBadge();
    if (!state.folder) await scanFolder(true);
    else await refreshLibrary();
    await refreshBags("character");
    status("Ready");
  }

  boot().catch((err) => {
    console.error(err);
    status(String(err));
  });
})();
