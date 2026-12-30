"use strict";

(() => {
  const { api, el, btn, escapeHtml, modalPrompt, confirmBox, GAMES_META } = window.StudioAPI;
  const $ = (id) => document.getElementById(id);

  const state = {
    game: "bl2",
    folder: "",
    cards: [],
    selected: null,
    working: null,
    source: null,
    kind: "character",
    bags: ["backpack"],
    bag: "backpack",
    items: [],
    summary: {},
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
    accountIds: {},
    ready: false,
    busy: false,
    libraryOpen: true,
    softEdit: "sandbox",
    comparePick: null,
  };

  let activeWorkspace = null;
  let reviewDrawer = null;
  let safetyStrip = null;

  const BULK_PRESET_KEYS = new Set([
    "max_money", "max_eridium", "max_moonstone", "max_skill_points", "max_backpack",
    "items_to_level", "dedupe_items", "duplicate_bag", "randomize_guid",
    "unlock_mayhem", "unlock_tvhm", "unlock_uvhm_bl2", "unlock_uvhm_tps",
    "unlock_chaos_ttwl", "unlock_pt2", "unlock_slots_bl1", "unlock_slots_bl2",
    "unlock_slots_tps", "unlock_slots_bl3", "unlock_slots_ttwl",
    "max_ammo_bl2", "max_ammo_tps", "max_ammo_sdus_bl3", "max_ammo_ttwl",
    "max_ammo_bl4", "max_sdu_bl4", "unlock_specialization_bl4", "unlock_postgame_bl4",
    "max_bank_bl2", "max_bank_tps", "unlock_feat_ttwl", "unlock_multiclass_ttwl",
  ]);

  function status(msg) {
    $("statusText").classList.remove("status-error");
    $("statusText").title = $("statusText").textContent = msg;
  }

  function showError(err) {
    status(err?.message || String(err));
    $("statusText").classList.add("status-error");
  }

  function getUserId() {
    if (state.source && Object.hasOwn(state.accountIds,state.source)) return state.accountIds[state.source];
    if (state.game==="bl4" && state.source && /[\\/]\d{10,}[\\/]/.test(state.source)) return "";
    return state.accountIds.__manual || "";
  }

  function setUserId(val) {
    state.accountIds.__manual = val || "";
    if (state.source) state.accountIds[state.source] = val || "";
  }

  async function runWrite(task) {
    if (state.busy) return { ok: false, error: "Busy" };
    state.busy = true;
    document.body.classList.add("writing");
    try {
      return await task();
    } catch (error) {
      showError(error);
      return { ok: false, error: error.message };
    } finally {
      state.busy = false;
      document.body.classList.remove("writing");
    }
  }

  function applyWorkingStatus(working) {
    state.dirty = !!working.dirty;
    state.sourceChanged = !!working.source_changed;
    state.history = working.history || {};
  }

  function pushStage(line) {
    state.staged.push(line);
    updateShellChrome();
  }

  function recordChanges(result, fallback = []) {
    if (result?.working_copy) applyWorkingStatus(result.working_copy);
    for (const msg of result?.changes || fallback) pushStage(msg);
    updateShellChrome();
  }

  function setLibraryOpen(open) {
    state.libraryOpen = !!open;
    document.documentElement.classList.toggle("library-collapsed", !state.libraryOpen);
    const toggle = $("btnToggleLibrary");
    if (toggle) {
      toggle.setAttribute("aria-pressed", String(state.libraryOpen));
      toggle.textContent = state.libraryOpen ? "Hide" : "Save library";
      toggle.title = state.libraryOpen ? "Hide the Save Library" : "Show the Save Library";
      const top = document.querySelector(".quick-actions");
      const head = document.querySelector("#libraryDrawer .library-head-row");
      if (state.libraryOpen && head && toggle.parentElement !== head) head.append(toggle);
      else if (!state.libraryOpen && top && toggle.parentElement !== top) top.insertBefore(toggle, top.querySelector(".quick-divider"));
    }
  }

  function toggleLibrary() {
    setLibraryOpen(!state.libraryOpen);
  }

  function xboxCopy() {
    return state.selected ? !!state.selected.xboxCopy : !!state.folder && state.folder === state.xboxFolder;
  }

  function paintCloudBanner(cloud) {
    const host = $("cloudHost");
    if (!host) return;
    host.replaceChildren();
    if (!cloud) return;
    const banner = el("div", "", "cloud-banner", { role: "status" });
    banner.append(
      el("strong", "Cloud save"),
      el("span", "This is a downloaded Xbox cloud save. Install locally saves this copy on this PC. Upload is a separate Xbox Cloud Saves step.")
    );
    host.append(banner);
  }

  function paintFolderPath() {
    const node = $("folderPath");
    if (!node) return;
    if (!state.folder) {
      node.textContent = "No folder selected";
      return;
    }
    const cloud = !!state.xboxFolder && state.folder === state.xboxFolder;
    node.textContent = cloud ? "Cloud save · " + state.folder : state.folder;
    node.title = cloud ? "Cloud save folder · " + state.folder : state.folder;
  }

  function gameTitle(id) {
    return (GAMES_META[id] && GAMES_META[id].name) || (state.gamesMeta[id] && state.gamesMeta[id].title) || String(id || "").toUpperCase();
  }

  async function switchToGame(game, card, folder) {
    await selectGame(game);
    if (state.game !== game) return false;
    if (folder) {
      state.folder = folder;
      await refreshLibrary();
    } else if (card?.path) {
      const parent = card.path.replace(/[\\/][^\\/]+$/, "");
      if (parent && !state.cards.some((item) => item.path === card.path)) {
        state.folder = parent;
        await refreshLibrary();
      }
    }
    if (state.folder) {
      state.cfg.game_folders = state.cfg.game_folders || {};
      state.cfg.game_folders[game] = state.folder;
      await api("/api/config", { body: { game_folders: state.cfg.game_folders } });
    }
    if (!card?.path) return true;
    const match = state.cards.find((item) => item.path === card.path) || card;
    await selectCard(match, { skipDetect: true });
    return true;
  }

  async function guardDetectedSave(card) {
    let report;
    try {
      report = await api("/api/save_detect", { body: { path: card.path } });
    } catch (error) {
      return true;
    }
    const games = report.games || [];
    if (!games.length) return true;
    if (report.game === state.game || (games.includes(state.game) && report.certain)) return true;
    if (games.includes(state.game)) {
      return confirmBox(
        "Confirm this game",
        (report.reason || "Studio cannot tell these games apart from this file.") +
          "\n\nContinue as " + gameTitle(state.game) + "?"
      );
    }
    const target = report.game || (games.length === 1 ? games[0] : "");
    if (!target) {
      await modalPrompt(
        "Choose the matching game",
        (report.reason || "This save belongs to a different game.") +
          "\n\nPossible games: " + games.map(gameTitle).join(", ") + ".",
        "",
        { input: false }
      );
      return false;
    }
    const switchTo = await confirmBox(
      "This save belongs to " + gameTitle(target),
      (report.reason || "Opening it under " + gameTitle(state.game) + " will not work.") +
        "\n\nSwitch to " + gameTitle(target) + " and open this save?"
    );
    if (!switchTo) return false;
    await switchToGame(target, card);
    return false;
  }

  async function guardDetectedFolder(folder) {
    let report;
    try {
      report = await api("/api/save_detect", { body: { folder } });
    } catch (error) {
      return { ok: true };
    }
    const games = report.games || [];
    if (!games.length || report.game === state.game || games.includes(state.game)) {
      if (games.includes(state.game) && !report.certain && games.length > 1) {
        const keep = await confirmBox(
          "Confirm this folder",
          (report.reason || "Studio cannot tell these games apart from this folder.") +
            "\n\nUse it as " + gameTitle(state.game) + "?"
        );
        return { ok: keep };
      }
      return { ok: true };
    }
    const target = report.game || (games.length === 1 ? games[0] : "");
    if (!target) return { ok: true };
    const switchTo = await confirmBox(
      "This folder belongs to " + gameTitle(target),
      (report.reason || "These saves will not open correctly under " + gameTitle(state.game) + ".") +
        "\n\nSwitch to " + gameTitle(target) + " and use this folder?"
    );
    if (!switchTo) return { ok: false };
    await switchToGame(target, null, folder);
    return { ok: false, switched: true };
  }

  function updateShellChrome() {
    const badge = $("workBadge");
    if (state.working) {
      badge.className = state.sourceChanged ? "badge badge-conflict" : "badge badge-work";
      badge.textContent = state.sourceChanged
        ? "Live save changed"
        : state.dirty
          ? "Edits not installed"
          : "Editing";
    } else if (state.selected) {
      badge.className = "badge badge-idle";
      badge.textContent = "Selected";
    } else {
      badge.className = "badge badge-idle";
      badge.textContent = "Nothing open";
    }

    const cloud = xboxCopy();
    badge.classList.toggle("badge-cloud", cloud);
    badge.style.color = "";
    if (cloud) badge.textContent = "Cloud save · " + (state.selected ? badge.textContent : "Local library");
    badge.title = cloud ? "This is a cloud save. Install locally, then review and upload in Xbox Cloud Saves." : "";
    paintCloudBanner(cloud);
    paintFolderPath();
    const { undo, redo } = state.history || {};
    $("btnTopUndo").disabled = !state.working || !state.ready || !undo;
    $("btnTopRedo").disabled = !state.working || !state.ready || !redo;
    $("btnTopUndo").title = undo ? `Undo: ${undo}` : "Nothing to undo";
    $("btnTopRedo").title = redo ? `Redo: ${redo}` : "Nothing to redo";

    const openBtn = $("btnOpen");
    openBtn.textContent = "Open to edit";
    openBtn.disabled = !state.selected || !state.ready || !!state.working;
    if (!state.selected) openBtn.title = "Pick a save in the Save Library first";
    else if (!state.ready) openBtn.title = "Wait for the save to finish loading";
    else if (state.working) openBtn.title = "Already open — edit in the workspace, then Install when ready";
    else openBtn.title = "Open this save for editing. Your live file stays untouched until Install.";

    const installBtn = $("btnInstall");
    installBtn.disabled = !state.working || !state.ready || !state.dirty || state.sourceChanged;
    if (!state.working) installBtn.title = "Open a save to edit, make a change, then Install";
    else if (!state.ready) installBtn.title = "Save is still loading";
    else if (state.sourceChanged) installBtn.title = "Your live save changed on disk — export or start over before Install";
    else if (!state.dirty) installBtn.title = "Nothing to install yet — your edit matches the live save";
    else installBtn.title = "Write your edits to the live save (Studio backs it up first)";
    installBtn.textContent = cloud ? "Install locally" : "Install";
    if (cloud) installBtn.title = badge.title;

    $("btnReview").textContent = state.staged.length > 1
      ? `Review (${state.staged.length})`
      : "Review";
    $("btnReview").title = "Undo, backups, advanced raw fields, recipes, Party Sync, and Timeline";

    const softSel = $("softEditMode");
    if (softSel && softSel.value !== state.softEdit) softSel.value = state.softEdit;

    if (reviewDrawer) reviewDrawer.refresh();
    if (activeWorkspace?.onUpdate) activeWorkspace.onUpdate();
  }

  async function ensureWorking() {
    if (state.working) return state.ready ? state.working : null;
    if (!state.selected) {
      await modalPrompt("Select a save", "Choose a save from the Save Library first.", "", { input: false });
      return null;
    }
    const source = state.selected;
    await openWorking(false);
    return source === state.selected && state.ready ? state.working : null;
  }

  async function showInspect(path) {
    const { game, selected } = state;
    const req = ++state.inspectRequest;
    const insp = await api(
      `/api/inspect?game=${encodeURIComponent(state.game)}&path=${encodeURIComponent(path)}&user_id=${encodeURIComponent(getUserId())}`
    );
    if (state.game !== game || state.selected !== selected || state.inspectRequest !== req) return false;
    if (!insp.ok) {
      state.ready = false;
      state.items = [];
      state.summary = {};
      updateShellChrome();
      status(insp.error || "Could not open save");
      activeWorkspace?.onOpenError?.(insp.error || "Could not open this save.");
      return false;
    }
    state.kind = insp.kind || state.kind;
    const sum = insp.summary || {};
    state.summary = sum;
    if (insp.working_copy) applyWorkingStatus(insp.working_copy);
    state.ready = true;
    if (state.game === "bl4" && sum.user_id) state.accountIds[state.source] = sum.user_id;
    state.siblingProfile = sum.sibling_profile || "";
    if (Array.isArray(sum.bags) && sum.bags.length) {
      state.bags = sum.bags;
      if (!state.bags.includes(state.bag)) state.bag = state.bags[0];
    }
    state.items = insp.items || [];
    updateShellChrome();
    if (activeWorkspace?.onSaveLoaded) await activeWorkspace.onSaveLoaded();
    await refreshSafety();
    if (state.game!==game || state.selected!==selected || state.inspectRequest!==req) return false;
    status(xboxCopy()
      ? `Editing cloud save · ${state.selected?.label || path} · Install locally, then review upload.`
      : `Loaded ${state.selected?.label || path} (${state.kind})`);
    return true;
  }

  async function openWorking(fresh = false) {
    if (!state.selected) {
      await modalPrompt("Select a save", "Click a save card in the Save Library first.", "", { input: false });
      return;
    }
    if (!state.ready) return;
    if (!fresh && state.working) {
      return;
    }
    const { game, selected } = state;
    if ($("btnOpen").getAttribute("aria-busy") === "true") return;
    $("btnOpen").setAttribute("aria-busy", "true");
    let res;
    try {
      res = await api("/api/open", { body: { game, path: selected.path, user_id: getUserId() } });
    } finally {
      $("btnOpen").removeAttribute("aria-busy");
    }
    if (game !== state.game || selected !== state.selected) return;
    if (!res.ok) {
      await modalPrompt("Open failed", res.error || "Could not open this save for editing", "", { input: false });
      return;
    }
    safetyStrip?.reset();
    state.working = res.working;
    state.ready = false;
    state.dirty = false;
    state.sourceChanged = false;
    state.history = {};
    state.source = state.selected.path;
    state.staged = [`Opened for editing: ${state.selected.label || state.selected.path}`];
    state.drafts.set(state.working, { staged: state.staged, siblingProfile: state.siblingProfile });
    updateShellChrome();
    if (!(await showInspect(state.working))) return;
    setLibraryOpen(false);
    if (activeWorkspace?.onOpenWorking && !(await activeWorkspace.onOpenWorking())) return;
    status("Working copy ready");
  }

  let selectionRequest = 0;
  async function selectCard(card, options = {}) {
    if (state.busy) return;
    if (activeWorkspace?.canLeave && !(await activeWorkspace.canLeave())) return;
    const selection = ++selectionRequest;
    const workspace = activeWorkspace;
    if (card?.path && !options.preparedPackage) {
      const prepared = await api("/api/playstation/prepare", { body: { path: card.path } });
      if (selection !== selectionRequest || activeWorkspace !== workspace) return;
      if (prepared.ok && prepared.path) {
        if (prepared.game && prepared.game !== state.game) {
          await selectGame(prepared.game);
          if (state.game !== prepared.game || selection !== selectionRequest) return;
        }
        card = {
          path: prepared.path,
          label: prepared.label || card.label,
          kind: prepared.kind || card.kind || "character",
          detail: prepared.source || prepared.path,
        };
        options = { ...options, preparedPackage: true };
      } else if (prepared.sealed) {
        const title = prepared.kind === "vita-encrypted" ? "This PlayStation Vita save is locked" : "This PlayStation 4 save is locked";
        await modalPrompt(title, prepared.error || "Studio can't open this save.", "", { input: false });
        return;
      } else if (prepared.error && prepared.kind === "xbox360-stfs") {
        await modalPrompt("This Xbox 360 save could not be opened", prepared.error, "", { input: false });
        return;
      }
    }
    const currentWorkspace = activeWorkspace;
    if (!options.skipDetect && card?.path) {
      const allowed = await guardDetectedSave(card);
      if (!allowed) return;
    }
    if (selection !== selectionRequest || currentWorkspace !== activeWorkspace) return;
    safetyStrip?.reset();
    state.summary = {};
    state.items = [];
    state.siblingProfile = "";
    state.selected = card;
    if (!state.cards.some(row=>row.path===card.path)) {
      state.cards.unshift(card);
      $("libSearch").value = $("libKind").value = "";
    }
    state.source = card.path;
    state.kind = card.kind || "character";
    state.working = null;
    state.dirty = false;
    state.sourceChanged = false;
    state.history = {};
    state.ready = false;
    state.staged = [];
    status(`Opening ${card.label}…`);
    updateShellChrome();
    renderLibraryCards();

    const { game } = state;
    const existing = await api(`/api/working_copy?game=${encodeURIComponent(game)}&path=${encodeURIComponent(card.path)}`);
    if (state.game !== game || state.selected !== card) return;
    if (existing.xbox_copy) card.xboxCopy = true;
    if (existing.working) {
      state.working = existing.working;
      applyWorkingStatus(existing);
      const draft = state.drafts.get(existing.working);
      state.staged = draft?.staged || [`Reopened your edited copy of ${card.path}`];
    }
    await refreshBags(state.kind);
    if (state.game !== game || state.selected !== card) return;
    await showInspect(state.working || card.path);
  }

  async function refreshBags(kind) {
    const { game, selected } = state;
    state.kind = kind || state.kind || "character";
    const bags = await api(
      `/api/item_bags?game=${encodeURIComponent(state.game)}&kind=${encodeURIComponent(state.kind)}`
    );
    if (game !== state.game || selected !== state.selected) return;
    state.bags = bags.bags || ["backpack"];
    if (!state.bags.includes(state.bag)) state.bag = state.bags[0];
  }

  async function openSiblingProfile() {
    if (!state.siblingProfile) return;
    const card = {
      path: state.siblingProfile,
      label: state.siblingProfile.split(/[\\/]/).pop() || "Profile",
      kind: "profile",
      detail: "Account profile",
    };
    await selectCard(card);
  }

  async function refreshSafety() {
    if (!safetyStrip) return null;
    try {
      return await safetyStrip.refresh();
    } catch (error) {
      showError(error);
      return null;
    }
  }

  async function install() {
    return runWrite(async () => {
      if (!state.working || !state.source) return;
      const preflight = await (safetyStrip?.preflightInstall?.() || refreshSafety());
      if (!preflight?.coach || !preflight.sentinel) {
        await modalPrompt("Install paused", "The safety check did not finish. Check the selected save and try again.", "", {input:false});
        return;
      }
      const coach = preflight.coach;
      const sentinel = preflight?.sentinel;
      if (coach && coach.canInstall === false) {
        const blockers = (coach.blockers || []).join("\n") || coach.banner || "Not ready to install yet.";
        await modalPrompt("Not ready to install", blockers, "", { input: false });
        return;
      }
      const coachLines = [
        ...(coach?.warnings || []),
        ...(sentinel?.notes || []).slice(0, 3),
      ].filter(Boolean);
      const body = [
        `Studio will back up, then replace:\n${state.source}`,
        "",
        coach?.banner || "",
        sentinel?.summary || "",
        coachLines.length ? `\nBefore you continue:\n- ${coachLines.join("\n- ")}` : "",
      ].filter(Boolean).join("\n");
      const cloud = xboxCopy();
      if (!(await confirmBox(cloud ? "Install to the local cloud save?" : "Install to your live save?",
        cloud ? "This saves locally. To update Xbox Cloud, open Xbox Cloud Saves, prepare the upload and review the files.\n\n" + body : body))) return;
      const res = await api("/api/install", {
        body: { game: state.game, working: state.working, source: state.source, user_id: getUserId() },
      });
      if (!res.ok) {
        await modalPrompt("Install failed", res.error || "Could not write your edits to the live save.", "", { input: false });
        return;
      }
      recordChanges(res, res.changes || [`Installed to ${state.source}`]);
      await showInspect(state.working);
      await refreshSafety();
      status(res.package ? `Saved a new package to ${res.package}` : cloud ? "Saved locally. To sync, choose Xbox Cloud Saves → Prepare upload → Review upload." : "Installed. Your old save was backed up first.");
    });
  }

  async function stepHistory(direction) {
    return runWrite(async () => {
      if (!state.working) return;
      const res = await api("/api/working_history", {
        body: { game: state.game, path: state.working, direction, user_id: getUserId() },
      });
      if (!res.ok) {
        await modalPrompt("History", res.error || "Could not step history.", "", { input: false });
        return;
      }
      recordChanges(res, [`${direction === "undo" ? "Undid" : "Redid"} change`]);
      await showInspect(state.working);
      status(direction === "undo" ? "Undid last change" : "Redid change");
    });
  }

  async function exportSave() {
    if (!state.working) return;
    const picked = await api("/api/dialog/save", {
      body: { title: "Export edited save", ext: ".sav", patterns: [["Save file", "*.sav;*.bin"], ["All", "*.*"]] },
    });
    if (!picked.path) return;
    const res = await api("/api/export_save", {
      body: { game: state.game, working: state.working, destination: picked.path, user_id: getUserId() },
    });
    if (!res.ok) {
      await modalPrompt("Export failed", res.error || "Could not export save.", "", { input: false });
      return;
    }
    status(`Exported to ${picked.path}`);
  }

  async function duplicateOakSave() {
    if (!state.selected || state.kind !== "character" || !["bl2", "tps", "aodk", "bl3", "ttwl"].includes(state.game)) return;
    const game = state.game;
    const willow = ["bl2", "tps", "aodk"].includes(game);
    const src = state.working || state.selected.path;
    const picked = await api("/api/dialog/save", {
      body: { title: willow ? "Duplicate to an unused slot, such as Save0002.sav" : "Duplicate character save as", ext: ".sav", patterns: [["Character save", "*.sav"]] },
    });
    if (!picked.path || state.game !== game || (state.working || state.selected?.path) !== src) return;
    const res = await api(willow ? "/api/willow/duplicate" : "/api/oak/duplicate", {
      body: { game, source: src, destination: picked.path },
    });
    if (!res.ok) {
      await modalPrompt("Duplicate failed", res.error || "Could not duplicate character.", "", { input: false });
      return;
    }
    await refreshLibrary();
    status(`Duplicated character to ${picked.path}`);
  }

  async function restoreBl1Backup() {
    if (!state.selected || state.game !== "bl1") return;
    const picked = await api("/api/dialog/open", {
      body: { title: "Choose Borderlands 1 backup save", patterns: [["Save", "*.sav"], ["All", "*.*"]] },
    });
    if (!picked.path) return;
    return runWrite(async () => {
      const res = await api("/api/bl1/restore_backup", {
        body: { source: state.selected.path, backup: picked.path },
      });
      if (!res.ok) {
        await modalPrompt("Restore failed", res.error || "Could not load the backup.", "", { input: false });
        return;
      }
      state.working = res.working;
      recordChanges(res, [`Backup loaded from ${picked.path}`]);
      await showInspect(state.working);
      status("Backup loaded. Install when ready.");
    });
  }

  async function applySimple(actions, options = {}) {
    const keys = Object.keys(actions || {});
    const bulk = keys.some((k) => BULK_PRESET_KEYS.has(k));
    const cleanup = actions.dedupe_items && state.game!=="bl4";
    if (bulk && !cleanup && options.confirm !== false) {
      const label = options.label || keys.slice(0, 3).join(", ");
      if (!(await confirmBox(
        "Apply this change?",
        `Apply “${label}” to this save? You can Undo from Review before Install.`
      ))) return { ok: false, error: "Cancelled" };
    }
    return runWrite(async () => {
      const path = await ensureWorking();
      if (!path) return { ok: false };
      const gated = await api("/api/soft_edit", {
        body: { action: "gate_simple", mode: state.softEdit, actions },
      });
      if (!gated.ok) {
        await modalPrompt("Edit limits blocked this change", gated.error || "Change Edit limits to All edits.", "", { input: false });
        return gated;
      }
      const payload = gated.actions || actions;
      if (cleanup) {
        if (!payload.dedupe_items) {
          await modalPrompt("Backpack cleanup","Change Edit limits to All edits to remove duplicates.","",{input:false});
          return {ok:false};
        }
        const game = state.game;
        const plan = await api("/api/backpack_duplicates",{body:{game,path}});
        if (!plan.indexes.length) {
          await modalPrompt("Backpack cleanup","No spare duplicates found. Favorites, equipped gear and stacks are protected.","",{input:false});
          return {ok:false};
        }
        const lines = plan.names.join("\n")+"\nFavorites, equipped gear and stacks stay in your backpack. Undo is available in Review.";
        if (!await confirmBox(plan.indexes.length===1 ? "Remove 1 spare copy?" : "Remove "+plan.indexes.length+" spare copies?",lines) ||
            game!==state.game || path!==state.working) return {ok:false};
        payload.revision = plan.revision;
      }
      if (!Object.keys(payload).length) {
        await modalPrompt("Edit limits", "Nothing left to apply under the current Edit limits.", "", { input: false });
        return { ok: false, error: "Edit limits blocked every change" };
      }
      const res = await api("/api/apply_simple", {
        body: { game: state.game, path, actions: payload, user_id: getUserId() },
      });
      if (!res.ok) {
        await modalPrompt("Edit failed", res.error || "Could not apply edits.", "", { input: false });
        return res;
      }
      const changes = [...(res.changes || ["Applied character edits"]), ...(gated.warnings || [])];
      recordChanges({ ...res, changes }, changes);
      await showInspect(path);
      status("Changes applied. Install when ready.");
      return res;
    });
  }

  async function applyProfile(actions) {
    return runWrite(async () => {
      const path = await ensureWorking();
      if (!path) return { ok: false };
      const res = await api("/api/profile", {
        body: { game: state.game, path, actions, user_id: getUserId() },
      });
      if (!res.ok) {
        await modalPrompt("Profile edit failed", res.error || "Could not apply profile changes.", "", { input: false });
        return res;
      }
      recordChanges(res, ["Applied profile edits"]);
      await showInspect(path);
      status("Profile updated. Install when ready.");
      return res;
    });
  }

  async function applyCosmetics(actions) {
    return runWrite(async () => {
      const path = await ensureWorking();
      if (!path) return { ok: false };
      const res = await api("/api/cosmetics", {
        body: { game: state.game, path, actions, user_id: getUserId() },
      });
      if (!res.ok) {
        await modalPrompt("Cosmetics", res.error || "Could not apply cosmetic edits.", "", { input: false });
        return res;
      }
      recordChanges(res, ["Cosmetics updated"]);
      await showInspect(path);
      status("Cosmetics applied");
      return res;
    });
  }

  async function applyItems(ops) {
    return runWrite(async () => {
      const path = await ensureWorking();
      if (!path) return { ok: false };
      if (state.softEdit==="legit") {
        const gate = await api("/api/soft_edit",{body:{action:"gate_items",mode:state.softEdit,ops}});
        if (!gate.ok) {
          await modalPrompt("Edit limits",gate.error,"",{input:false});
          return gate;
        }
      }
      const res = await api("/api/apply_items", {
        body: { game: state.game, path, ops, user_id: getUserId() },
      });
      if (!res.ok) {
        if (!ops.part_edit && !ops.build_bl1 && !$("gearLibrary").open) {
          await modalPrompt("Item edit failed", res.error || "Could not change that item.", "", { input: false });
        }
        return res;
      }
      recordChanges(res, ["Inventory updated"]);
      await showInspect(path);
      status("Items updated. Install when ready.");
      return res;
    });
  }

  function renderGames(games) {
    const rail = $("gameRail");
    rail.replaceChildren();
    for (const g of games) {
      state.gamesMeta[g.id] = g;
      const meta = GAMES_META[g.id] || { short: g.id.toUpperCase(), name: g.title, subtitle: "" };
      const b = document.createElement("button");
      b.type = "button";
      b.className = "game-tile" + (g.id === state.game ? " on" : "");
      b.dataset.game = g.id;
      b.setAttribute("aria-pressed", String(g.id === state.game));
      b.innerHTML = `<strong>${escapeHtml(meta.short)}</strong><span>${escapeHtml(meta.name)}</span>`;
      b.onclick = () => selectGame(g.id).catch(showError);
      rail.append(b);
    }
  }

  function renderLibraryCards() {
    const q = ($("libSearch").value || "").trim().toLowerCase();
    const kind = $("libKind").value;
    const host = $("libCards");
    host.replaceChildren();
    const visible = state.cards.filter((c) =>
      (!kind || (c.kind === "profile" ? "profile" : "character") === kind) &&
      (!q || [c.label, c.detail, c.subtitle, c.kind, c.path, c.xboxCopy ? "cloud save" : ""].filter(Boolean).join(" ").toLowerCase().includes(q))
    );
    const cloudLib = !!state.xboxFolder && state.folder === state.xboxFolder;
    $("libCount").textContent = cloudLib
      ? `${visible.length} cloud save${visible.length === 1 ? "" : "s"}`
      : `${visible.length} save${visible.length === 1 ? "" : "s"}`;
    const rosterHead = el("div", "", "roster-head");
    const compareHint = el("span", "", "muted tiny");
    const compareBtn = btn(
      state.comparePick ? "Cancel compare" : "Compare two…",
      () => {
        state.comparePick = state.comparePick
          ? null
          : { waiting: true, left: state.selected || null };
        renderLibraryCards();
      },
      "ghost"
    );
    compareHint.textContent = state.comparePick ? (state.comparePick.left ? "Choose the second save" : "Choose the first save") : "Select to preview";
    if (state.cards.length > 1 || state.comparePick) {
      rosterHead.append(compareHint, compareBtn);
      host.append(rosterHead);
    }
    if (!visible.length && (q || kind)) {
      const empty = el("div", "", "lib-empty");
      empty.append(el("p", "No saves match these filters.", "muted"),
        btn("Clear filters", () => {
          $("libSearch").value = $("libKind").value = "";
          renderLibraryCards();
          $("libSearch").focus();
        }, "ghost"));
      host.append(empty);
      return;
    }
    if (!visible.length) {
      const empty = el("div", "", "lib-empty");
      empty.append(
        el("p", state.folder
          ? "No saves in this folder yet."
          : "No folder selected for this game yet.", "muted"),
        el("p", state.game === "bl1"
          ? "Classic Borderlands and GOTY Enhanced use different folders. Scan defaults, Choose folder, Browse save, or Xbox Cloud Saves."
          : "Scan defaults, Choose folder, Browse save, or Xbox Cloud Saves to get started.", "muted tiny")
      );
      const actions = el("div", "", "ws-card-actions");
      actions.append(
        btn("Scan defaults", () => scanFolder(false).catch(showError), "cyan"),
        btn("Choose folder", () => chooseFolder().catch(showError), "ghost"),
        btn("Browse save…", () => browseSingleFile().catch(showError), "ghost"),
      );
      if (state.game !== "bl4") {
        const xboxBtn = btn("Xbox Cloud Saves", () => $("btnXbox").click(), "ghost");
        xboxBtn.title = "Download Xbox cloud saves for this game";
        actions.append(xboxBtn);
      } else {
        empty.append(el("p", "Xbox cloud is not available for Borderlands 4 yet.", "muted tiny"));
      }
      empty.append(actions);
      host.append(empty);
      return;
    }
    for (const card of visible) {
      const node = document.createElement("button");
      node.type = "button";
      const on = state.selected?.path === card.path;
      const pickOn = state.comparePick?.left?.path === card.path;
      node.className = "save-card" + (on || pickOn ? " on" : "");
      const kindLabel = card.xboxCopy ? "cloud save" : (card.kind === "profile" ? "profile" : "character");
      const kindClass = card.xboxCopy ? "cloud" : (card.kind === "profile" ? "profile" : "character");
      const detail = card.xboxCopy
        ? ["Cloud save", card.kind === "profile" ? "profile" : "character", card.detail || card.subtitle].filter(Boolean).join(" · ")
        : (card.detail || card.subtitle || "");
      node.innerHTML = `
        <div class="save-card-top">
          <strong>${escapeHtml(card.label)}</strong>
          <span class="save-kind ${escapeHtml(kindClass)}">${escapeHtml(kindLabel)}</span>
        </div>
        <div class="muted tiny save-detail">${escapeHtml(detail)}</div>
      `;
      node.setAttribute("aria-pressed", String(on || pickOn));
      node.title = (card.xboxCopy ? "Cloud save · " : "") + (card.label || "Save") + " · " + (card.path || "");
      node.onclick = () => {
        if (state.comparePick?.waiting) {
          runRosterCompare(card).catch(showError);
          return;
        }
        selectCard(card).catch(showError);
      };
      node.ondblclick = () => {
        if (state.comparePick) return;
        selectCard(card).then(() => openWorking(false)).catch(showError);
      };
      host.append(node);
    }
  }

  async function runRosterCompare(rightCard) {
    const left = state.comparePick?.left || state.selected;
    if (!left?.path) {
      state.comparePick = { waiting: true, left: rightCard };
      status("Compare · pick another save");
      renderLibraryCards();
      return;
    }
    if (left.path === rightCard.path) {
      state.comparePick = { waiting: true, left };
      status("Compare · pick a different save");
      renderLibraryCards();
      return;
    }
    const res = await api("/api/roster", {
      body: {
        action: "compare",
        game: state.game,
        left: left.path,
        right: rightCard.path,
        user_id: getUserId(),
      },
    });
    state.comparePick = null;
    renderLibraryCards();
    if (!res.ok) {
      await modalPrompt("Compare characters", res.error || "Could not compare saves.", "", { input: false });
      return;
    }
    const lines = [
      res.summary || "Character comparison",
      `${res.left?.name || "Left"}  vs  ${res.right?.name || "Right"}`,
      "",
      ...((res.rows || []).map((row) => {
        const mark = row.same ? "=" : "≠";
        return `${mark} ${row.label}: ${row.left ?? "—"}  |  ${row.right ?? "—"}`;
      })),
    ];
    await modalPrompt("Compare characters", lines.join("\n"), "", { input: false });
  }

  let libraryRequest = 0;
  async function refreshLibrary() {
    const game = state.game;
    const folder = state.folder;
    if (!state.folder) {
      libraryRequest++;
      $("libCards").removeAttribute("aria-busy");
      state.cards = [];
      renderLibraryCards();
      return;
    }
    const request = ++libraryRequest;
    $("libCards").setAttribute("aria-busy", "true");
    $("libCount").textContent = "Reading saves…";
    let data;
    try {
      data = await api(`/api/saves?game=${encodeURIComponent(game)}&folder=${encodeURIComponent(state.folder)}`);
    } catch (error) {
      if (request !== libraryRequest) return;
      $("libCount").textContent = "Could not read saves";
      throw error;
    } finally {
      if (request === libraryRequest) $("libCards").removeAttribute("aria-busy");
    }
    if (request !== libraryRequest || state.game !== game || state.folder !== folder) return;
    state.xboxFolder = data.xbox_library ? folder : null;
    state.cards = data.saves || [];
    if (data.xbox_library) for (const card of state.cards) card.xboxCopy = true;
    updateShellChrome();
    renderLibraryCards();
  }

  async function scanFolder(silent = false) {
    const game = state.game;
    const data = await api(`/api/discover?game=${encodeURIComponent(game)}`);
    if (game !== state.game) return;
    const roots = data.roots || [];
    if (!roots.length) {
      if (!silent) await modalPrompt("Scan defaults", "No default save folders found for this game. Choose a folder manually.", "", { input: false });
      return;
    }
    state.folder = roots[0];
    state.cfg.game_folders = state.cfg.game_folders || {};
    state.cfg.game_folders[state.game] = state.folder;
    await api("/api/config", { body: { game_folders: state.cfg.game_folders } });
    paintFolderPath();
    await refreshLibrary();
  }

  async function chooseFolder() {
    const game = state.game;
    const res = await api("/api/dialog/folder", { body: {} });
    if (!res.path || game !== state.game) return;
    const guarded = await guardDetectedFolder(res.path);
    if (!guarded.ok) return;
    state.folder = res.path;
    state.cfg.game_folders = state.cfg.game_folders || {};
    state.cfg.game_folders[game] = state.folder;
    await api("/api/config", { body: { game_folders: state.cfg.game_folders } });
    paintFolderPath();
    await refreshLibrary();
  }

  async function browseSingleFile(source="file") {
    const picked = source==="psfolder" ? await api("/api/dialog/folder",{body:{}}) : await api("/api/dialog/open", {
      body: { title: source==="psfile" ? "Choose a PS3 package or decrypted PlayStation save" : "Open save or check console format", patterns: [["Save files", "*.sav;*.bin;*.wsg;*.psg;*.sfo;*.pfd;*.zip"], ["All", "*.*"]] },
    });
    if (!picked.path) return;
    const prepared = await api("/api/playstation/prepare", { body: { path: picked.path } });
    if (prepared.ok && prepared.path) {
      if (prepared.game && prepared.game !== state.game) {
        await selectGame(prepared.game);
        if (prepared.game !== state.game) return;
      }
      await selectCard({
        path: prepared.path,
        label: prepared.label || prepared.path.split(/[\\/]/).pop() || "Save",
        kind: prepared.kind || "character",
        detail: prepared.source || prepared.path,
      }, {preparedPackage:true});
      return;
    }
    if (prepared.sealed) {
      const title = prepared.kind === "vita-encrypted" ? "This PlayStation Vita save is locked" : "This PlayStation 4 save is locked";
      await modalPrompt(title, prepared.error || "Studio can't open this save.", "", { input: false });
      return;
    }
    if (prepared.error && prepared.kind === "xbox360-stfs") {
      await modalPrompt("Cannot open Xbox 360 save",prepared.error,"",{input:false});
      return;
    }
    if (source==="psfolder") {
      await modalPrompt("Cannot open this package", prepared.error || "Choose the PS3 folder with PARAM.SFO, PARAM.PFD and the save file. For decrypted saves, choose a file instead.", "", {input:false});
      return;
    }
    const report=await api("/api/playbooks",{body:{path:picked.path}});
    const packageOnly=["xbox360-stfs","ps4-sfo","playstation-sfo","ps3-param","ps3-save","ps4-sealed","bl3-ps4-unsupported"].includes(report.kind);
    if(packageOnly){
      const details=[...(report.notes||[]),...(report.steps||[]).map(s=>s.detail)];
      await modalPrompt(report.kind === "ps4-sealed" ? "This PlayStation 4 save is locked" : "Choose an unlocked save", details.join("\n\n"), "", { input: false });
      return;
    }
    const card = {
      path: picked.path,
      label: picked.path.split(/[\\/]/).pop() || "Save",
      kind: /profile|arbutus/i.test(picked.path) ? "profile" : "character",
      detail: picked.path,
    };
    await selectCard(card);
  }

  const ctx = {
    state,
    api,
    status,
    showError,
    getUserId,
    setUserId,
    runWrite,
    recordChanges,
    pushStage,
    ensureWorking,
    openWorking,
    refreshInspect: showInspect,
    async openCreatedCharacter(game, result) {
      if (state.game !== game || state.busy) return;
      $("libKind").value = $("libSearch").value = "";
      const card = {path: result.path, label: result.name, kind:"character",
        detail: "Level "+result.level+" · Slot "+result.slot+" · "+result.path};
      state.cards = [card,...state.cards.filter(c=>c.path!==card.path)];
      await selectCard(card);
      if (state.selected === card && state.ready) await openWorking(false);
    },
    reloadCurrentSave: async () => {
      if (!state.selected) return false;
      return showInspect(state.working || state.selected.path);
    },
    openSiblingProfile,
    install,
    stepHistory,
    exportSave,
    duplicateOakSave,
    async createHunter() {
      const game = state.game;
      if (!["bl2", "tps", "aodk", "bl3", "ttwl"].includes(game)) return;
      const willow = ["bl2", "tps", "aodk"].includes(game);
      const catalog = willow
        ? (game === "tps"
          ? [["GD_Gladiator.Character.CharClass_Gladiator","Athena"],["GD_Enforcer.Character.CharClass_Enforcer","Wilhelm"],["GD_Lawbringer.Character.CharClass_Lawbringer","Nisha"],["GD_Prototype.Character.CharClass_Prototype","Claptrap"],["Quince_Doppel.Character.charclass_doppelganger","Jack"],["Crocus_Baroness.Character.CharClass_Baroness","Aurelia"]]
          : [["GD_Soldier.Character.CharClass_Soldier","Axton"],["GD_Assassin.Character.CharClass_Assassin","Zer0"],["GD_Siren.Character.CharClass_Siren","Maya"],["GD_Mercenary.Character.CharClass_Mercenary","Salvador"],["GD_Tulip_Mechromancer.Character.CharClass_Mechromancer","Gaige"],["GD_Lilac_PlayerClass.Character.CharClass_LilacPlayerClass","Krieg"]])
        : ((await api(`/api/oak/classes?game=${encodeURIComponent(game)}`)).classes || []).map(row => [row.path, row.name]);
      const classPath = await modalPrompt("New character", "Choose a level-one Vault Hunter. Studio writes a new save and leaves existing hunters untouched.", "", {
        options: catalog.map(([value, label]) => ({ value, label })),
      });
      if (!classPath) return;
      const name = (await modalPrompt("Character name", "Use 1–32 characters.", catalog.find(([value]) => value === classPath)?.[1] || "Hunter"))?.trim();
      if (!name) return;
      const picked = await api("/api/dialog/save", {
        body: { title: willow ? "Save as an unused slot, such as Save0002.sav" : "Save in an unused slot. Use a name such as A.sav.", ext: ".sav", patterns: [["Character save", "*.sav"]] },
      });
      if (!picked.path || state.game !== game) return;
      const res = await api(willow ? "/api/willow/create" : "/api/oak/create", {
        body: { game, class_path: classPath, name, destination: picked.path },
      });
      if (!res.ok) {
        await modalPrompt("Character could not be created", res.error || "Could not create this character.", "", { input: false });
        return;
      }
      if(state.game!==game)return;
      await refreshLibrary();
      await ctx.openCreatedCharacter(game, res);
      if(state.game!==game)return;
      status(`Created ${res.name} at ${res.path}`);
    },
    restoreBl1Backup,
    applySimple,
    applyProfile,
    applyCosmetics,
    applyItems,
    toggleLibrary,
    setLibraryOpen,
    openReview: () => reviewDrawer?.open(),
    refreshSafety,
  };

  async function selectGame(id) {
    if (state.busy) return;
    if (activeWorkspace?.canLeave && !(await activeWorkspace.canLeave())) return;
    if (activeWorkspace?.unmount) {
      activeWorkspace.unmount();
      activeWorkspace = null;
    }

    state.game = id;
    status(gameTitle(id) + " · Select a save or browse this PC");
    libraryRequest++;
    $("libCards").removeAttribute("aria-busy");
    state.comparePick = null;
    $("libKind").value = "";
    safetyStrip?.reset();
    $("quickProfile").textContent = ({
      bl2:"Badass Rank & Profile", tps:"Badass Rank & Profile", aodk:"Badass Rank & Profile",
      bl3:"Guardian Rank & Profile", ttwl:"Myth Rank & Profile"
    })[id] || "Account profile";
    $("quickHybrid").hidden = !["bl2","tps"].includes(id);
    $("btnXbox").hidden = id === "bl4";
    const blocked = $("xboxBlockedNote");
    if (blocked) {
      blocked.hidden = id !== "bl4";
      blocked.classList.toggle("hidden", id !== "bl4");
    }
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
    state.summary = {};
    state.kind = "character";
    state.bag = "backpack";
    state.bags = ["backpack"];
    $("libSearch").value = "";

    const games = state.cfg._games || (await api("/api/games")).games;
    state.cfg._games = games;
    renderGames(games);
    state.caps = (state.gamesMeta[id] || {}).caps || {};

    // Mount the dedicated game workspace!
    const factory = window.StudioWorkspaces?.[id];
    const host = $("workspaceHost");
    if (factory) {
      activeWorkspace = factory(host, ctx);
    } else {
      host.replaceChildren(el("p", `No workspace registered for ${id}.`, "muted"));
    }

    // Keep Save Library visible on first entry for every game (including BL4).
    setLibraryOpen(true);
    updateShellChrome();

    state.cfg.last_game = id;
    const folders = state.cfg.game_folders || {};
    state.folder = folders[id] || "";
    state.xboxFolder = null;
    updateShellChrome();
    paintFolderPath();
    $("libCount").textContent = "";
    state.cards = [];
    renderLibraryCards();
    await api("/api/config", { body: { last_game: id, game_folders: folders } });
    if (state.game !== id) return;
    if (!state.folder) await scanFolder(true);
    else await refreshLibrary();
    if (state.game === id && !state.cards.length) renderLibraryCards();
    if (state.game === id && !state.selected) await refreshBags("character");
  }

  async function quickEdit(tab) {
    if (state.busy) return;
    const game = state.game;
    const profile = tab === "profile";
    if (!state.selected || (state.kind === "profile") !== profile) {
      if (state.dirty) {
        await modalPrompt("Unsaved edits", "Install or undo your edits before switching saves.", "", {input:false});
        return;
      }
      const matches = state.cards.filter(c => (c.kind === "profile") === profile);
      if (profile && state.selected && state.siblingProfile) await openSiblingProfile();
      else if (matches.length === 1) await selectCard(matches[0]);
      else if (matches.length > 1) {
        setLibraryOpen(true);
        $("libKind").value = profile ? "profile" : "character";
        $("libSearch").value = "";
        renderLibraryCards();
        status("Select a " + (profile ? "profile" : "character") + " in the library, then choose " + (profile ? "Profile" : tab === "gear" ? "Items" : "Character") + ".");
        return;
      } else await browseSingleFile();
    }
    if (game !== state.game || !state.selected || !state.ready || (state.kind === "profile") !== profile) return;
    const card = state.selected;
    if (!state.working) await openWorking();
    if (state.selected === card && state.working && game === state.game) $("ws-tab-" + game + "-" + tab)?.click();
  }

  function wireShell() {
    document.querySelectorAll(".quick-actions [data-edit]").forEach(b => b.onclick = () => quickEdit(b.dataset.edit).catch(showError));
    window.wireXbox({state, $, api, btn, el, showError, status, modalPrompt, browseSingleFile, selectGame, refreshLibrary, selectCard, openWorking});
    safetyStrip = window.StudioUI.createSafetyStrip($("safetyHost"), ctx);
    reviewDrawer = window.StudioUI.createReviewDrawer($("reviewDrawer"), ctx);
    $("btnToggleLibrary").onclick = () => toggleLibrary();
    $("btnTopUndo").onclick = () => stepHistory("undo").catch(showError);
    $("btnTopRedo").onclick = () => stepHistory("redo").catch(showError);
    document.addEventListener("keydown", (event) => {
      if (event.defaultPrevented || !(event.ctrlKey || event.metaKey) || event.altKey || event.repeat
        || event.target.closest("input, textarea, select, [contenteditable]")
        || document.querySelector("dialog[open], #modal:not(.hidden)")) return;
      const key = event.key.toLowerCase();
      if (key === "f" && !$("ws-pane-bl4-advanced")?.classList.contains("on")) {
        event.preventDefault();
        setLibraryOpen(true);
        $("libSearch").focus();
        $("libSearch").select();
        return;
      }
      if (key !== "z" && key !== "y") return;
      const direction = key === "y" || event.shiftKey ? "redo" : "undo";
      if (!state.ready || !state.working || !state.history?.[direction]) return;
      event.preventDefault();
      stepHistory(direction).catch(showError);
    });
    $("btnReview").onclick = () => reviewDrawer.open();
    $("btnOpenFile").onclick = () => browseSingleFile().catch(showError);
    const sources=$("saveSources");
    $("btnAddSave").onclick=()=>{
      if(state.busy)return;
      $("sourceNote").textContent=gameTitle(state.game)+" · Choose where the save comes from.";
      sources.querySelector('[data-source=new]').hidden=state.game==="bl4";
      sources.querySelector('[data-source=xbox]').hidden=state.game==="bl4";
      sources.querySelector('[data-source=duplicate]').hidden=!(state.ready && state.kind==="character" && !xboxCopy() && ["bl2","tps","aodk","bl3","ttwl"].includes(state.game));
      $("platformLimits").textContent=state.game==="bl4"
        ? "BL4 accepts supported PC saves and PS5 dumps. Xbox Cloud Saves is unavailable."
        : "Opening a file does not install it. Console packaging and conversion depend on the game.";
      sources.showModal();
    };
    for(const button of sources.querySelectorAll("[data-source]")){
      button.onclick=()=>{
        sources.close();
        const source=button.dataset.source;
        if(source==="new")return (state.game==="bl1" ? activeWorkspace.createHunter() : ctx.createHunter()).catch(showError);
        if(source==="xbox")return $("btnXbox").click();
        const action=source==="library"?chooseFolder():source==="duplicate"?duplicateOakSave():browseSingleFile(source);
        action.catch(showError);
      };
    }
    $("btnOpen").onclick = () => openWorking(false).catch(showError);
    $("btnInstall").onclick = () => install().catch(showError);
    $("btnScan").onclick = () => scanFolder(false).catch(showError);
    $("btnFolder").onclick = () => chooseFolder().catch(showError);
    $("libKind").onchange = renderLibraryCards;
    $("libSearch").oninput = () => renderLibraryCards();
    $("showLicences").onclick=async()=>{
      const list=$("licList"), text=$("licText");
      $("licences").showModal();
      if(list.options.length)return;
      text.textContent="Loading credits…";
      try{
        const response=await fetch("/credits.json");
        if(!response.ok)throw Error("The credits file is missing.");
        const entries=await response.json();
        list.replaceChildren(...entries.map(([name],i)=>new Option(name,i)));
        list.onchange=()=>{text.textContent=entries[list.selectedIndex][1];text.scrollTop=0;};
        list.onchange();
      }catch(err){text.textContent="Unable to load credits. "+err.message;}
    };
    $("btnHelp").onclick = async () => {
      $("showLicences").hidden=false;
      try{await modalPrompt(
      "Vault Save Studio",
      "1 · Choose a save\nPick a save on this PC, or use Xbox Cloud Saves. Xbox edits stay on this PC until you upload them.\n\n2 · Open it\nChoose a save in the Save Library, then Open to edit. Your real save is not touched until you Install.\n\n3 · Edit\nUse Character, Items and Profile. On Items, Add gear opens the item catalog. New weapon, New item, New gear or Create gear builds a custom item. Import item codes adds codes from another editor. To change an item, select it and choose Edit parts & stats. Sync parts copies one item's parts onto other selected items of the same kind. Saved packs and My shelf are beside Inventory.\n\n4 · Review\nSee your changes, undo them, or load a backup.\n\n5 · Install\nInstall saves your edits to the real save and makes a backup first. For Xbox, choose Install locally, then Xbox Cloud Saves → Prepare upload → Review upload → Upload to Xbox.\n\n6 · If something looks wrong\nClose the game, reopen the save, and use Undo or Backup Vault.\n\nEdit limits\nAll edits allows everything. Everyday blocks the biggest changes, such as maximum money. Vanilla also blocks mass gear changes and adding item codes.",
      "",
      { input: false }
    );}finally{$("showLicences").hidden=true;}
    };
    const softSel = $("softEditMode");
    if (softSel) {
      softSel.value = state.softEdit;
      softSel.onchange = () => {
        state.softEdit = softSel.value || "sandbox";
        status(`Edit limits · ${softSel.selectedOptions[0]?.text || state.softEdit}`);
        updateShellChrome();
      };
    }
  }

  async function boot() {
    wireShell();
    const [meta, cfg, gamesRes] = await Promise.all([
      api("/api/meta"),
      api("/api/config"),
      api("/api/games"),
    ]);
    $("versionText").textContent = `${meta.app} v${meta.version}`;
    state.cfg = cfg || {};
    state.cfg._games = gamesRes.games || [];
    const startGame = state.cfg.last_game && GAMES_META[state.cfg.last_game] ? state.cfg.last_game : "bl2";
    await selectGame(startGame);
  }

  window.addEventListener("DOMContentLoaded", () => boot().catch(showError));
})();

