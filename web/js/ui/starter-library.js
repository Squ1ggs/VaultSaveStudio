"use strict";

window.StudioUI = window.StudioUI || {};

/** Starter Library — curated + community + My saves (harvest) packs. */
window.StudioUI.createStarterLibraryPanel = function createStarterLibraryPanel(container, ctx, game) {
  const { el, btn, api, modalPrompt, confirmBox } = window.StudioAPI;
  const gameId = String(game || ctx.state.game || "").toLowerCase();
  const communityKey = "vss.starterLibrary.includeCommunity";
  const mysavesKey = "vss.starterLibrary.includeMysaves";

  function readFlag(key, fallback) {
    try {
      const raw = localStorage.getItem(key);
      if (raw == null) return fallback;
      return raw !== "0" && raw !== "false";
    } catch (_) {
      return fallback;
    }
  }

  function writeFlag(key, value) {
    try {
      localStorage.setItem(key, value ? "1" : "0");
    } catch (_) {}
  }

  container.replaceChildren();
  const root = el("div", "", "ws-stack starter-library-root");

  // ── Harvest card ─────────────────────────────────────────────────────
  const harvestCard = el("div", "", "ws-card starter-lib-harvest");
  harvestCard.append(
    el("h3", "Find items in your saves", "ws-card-title"),
    el(
      "p",
      "Collect items from the saves on this PC, including backpacks, banks and lost loot. Studio checks the usual save folders, and you can pick another one. Items that work go into a pack called My saves, which you can refresh at any time.",
      "muted tiny"
    )
  );
  const harvestStatus = el("p", "", "muted tiny", { role: "status" });
  const harvestPreview = el("div", "", "starter-lib-harvest-preview muted tiny");
  harvestPreview.style.cssText = "white-space:pre-wrap;max-height:28vh;overflow:auto;";
  const harvestActions = el("div", "", "ws-card-actions");
  let lastPreview = null;
  let extraFolders = [];

  async function runScan() {
    harvestStatus.textContent = "Looking for saves…";
    const res = await api("/api/save_harvest", {
      body: { action: "scan", extraFolders },
    });
    const lines = (res.games || []).map((row) => {
      const note = row.note ? ` — ${row.note}` : "";
      return `${row.title}: ${row.saveCount} save file(s)${note}`;
    });
    harvestPreview.textContent = lines.join("\n") || "No saves found yet.";
    harvestStatus.textContent = `Found ${(res.games || []).reduce((n, row) => n + (row.saveCount || 0), 0)} save file(s) across all games.`;
    lastPreview = null;
  }

  async function runPreview() {
    harvestStatus.textContent = "Checking item codes (this can take a minute)…";
    const res = await api("/api/save_harvest", {
      body: { action: "preview", extraFolders },
    });
    lastPreview = res;
    const lines = (res.games || []).map((row) => {
      const st = row.stats || {};
      return (
        `${row.title}: ${row.kept || 0} new to keep` +
        ` · ${row.dropped || 0} skipped` +
        ` · from ${row.saveCount || 0} saves` +
        (st.dropped_already_in_library ? ` · ${st.dropped_already_in_library} already in library` : "") +
        (st.dropped_invalid_or_modded ? ` · ${st.dropped_invalid_or_modded} modded or unreadable` : "") +
        (st.dropped_duplicate ? ` · ${st.dropped_duplicate} duplicates` : "")
      );
    });
    const limits = (res.limits || []).slice(0, 6);
    harvestPreview.textContent =
      (lines.join("\n") || "Nothing to add.") +
      (limits.length ? `\n\nNotes:\n- ${limits.join("\n- ")}` : "");
    const kept = (res.games || []).reduce((n, row) => n + (row.kept || 0), 0);
    harvestStatus.textContent = kept
      ? `Preview ready — ${kept} new item(s) can go into My saves.`
      : "Nothing new to add.";
  }

  async function runApply() {
    if (!lastPreview) {
      await runPreview();
    }
    const kept = (lastPreview?.games || []).reduce((n, row) => n + (row.kept || 0), 0);
    if (!kept) {
      await modalPrompt("Nothing new", "There are no new items to add right now.", "", { input: false });
      return;
    }
    if (!(await confirmBox(
      "Add to My saves?",
      `Add ${kept} item(s) to the My saves pack? You can refresh this pack later.`
    ))) return;
    harvestStatus.textContent = "Saving My saves pack…";
    const res = await api("/api/save_harvest", {
      body: { action: "apply", extraFolders },
    });
    lastPreview = res;
    const total = (res.packs || []).reduce((n, row) => n + (row.kept || 0), 0);
    harvestStatus.textContent = `My saves updated — ${total} item(s) kept.`;
    const lines = (res.games || []).map((row) => `${row.title}: kept ${row.kept || 0}`);
    harvestPreview.textContent = lines.join("\n");
    await load();
  }

  async function pickFolder() {
    const picked = await api("/api/dialog/folder", { body: {} });
    const path = picked?.path || picked?.folder || "";
    if (!path) return;
    if (!extraFolders.includes(path)) extraFolders.push(path);
    harvestStatus.textContent = `Also looking in: ${extraFolders.join(" · ")}`;
    await runScan();
  }

  harvestActions.append(
    btn("Find saves", () => runScan().catch(ctx.showError), "ghost"),
    btn("Pick a folder…", () => pickFolder().catch(ctx.showError), "ghost"),
    btn("Preview what will be added", () => runPreview().catch(ctx.showError), "cyan"),
    btn("Add to My saves", () => runApply().catch(ctx.showError), "cyan")
  );
  harvestCard.append(harvestActions, harvestStatus, harvestPreview);

  // ── Search saves ─────────────────────────────────────────────────────
  const searchCard = el("div", "", "ws-card starter-lib-search");
  searchCard.append(
    el("h3", "Search saves", "ws-card-title"),
    el("p", "Find a gun or item in the saves on this PC. Searching never changes your saves. Copy a code, or open a save and add the item to it.", "muted tiny")
  );
  const searchRow = el("div", "", "form-grid");
  const searchQuery = el("input", "", "input", { type: "search", placeholder: "Name, part, character, or file", "aria-label": "Search saves" });
  const searchScope = el("select", "", "input", { "aria-label": "Search scope" });
  searchScope.add(new Option("This game", gameId));
  searchScope.add(new Option("All games", ""));
  searchRow.append(searchQuery, searchScope);
  const searchStatus = el("p", "", "muted tiny", { role: "status" });
  const searchResults = el("div", "", "starter-lib-search-results");
  searchResults.style.cssText = "display:grid;gap:8px;max-height:36vh;overflow:auto;";
  async function runSaveSearch() {
    const query = searchQuery.value.trim();
    if (query.length < 2) {
      searchStatus.textContent = "Enter at least two characters.";
      return;
    }
    searchStatus.textContent = "Searching saves… this can take a minute.";
    searchResults.replaceChildren();
    const res = await api("/api/save_search", {
      body: { query, game: searchScope.value, extraFolders },
    });
    if (!res.ok) {
      searchStatus.textContent = res.error || "Search failed.";
      return;
    }
    const hits = res.hits || [];
    searchStatus.textContent = hits.length
      ? `${hits.length} match${hits.length === 1 ? "" : "es"} in ${res.scanned || 0} save(s)${res.truncated ? " · first 200 shown" : ""}.`
      : `No matches in ${res.scanned || 0} save(s).`;
    for (const hit of hits) {
      const row = el("div", "", "ws-card");
      row.append(
        el("strong", hit.name || "Item"),
        el("div", [hit.game, hit.character, hit.file, hit.bag, hit.rarity, hit.level != null ? "Lv " + hit.level : ""]
          .filter(Boolean).join(" · "), "muted tiny")
      );
      if ((hit.parts || []).length) row.append(el("div", hit.parts.join(" · "), "muted tiny"));
      const actions = el("div", "", "ws-card-actions");
      if (hit.code) {
        actions.append(btn("Copy code", async () => {
          try {
            await navigator.clipboard.writeText(hit.code);
            ctx.status("Copied item code");
          } catch (error) {
            ctx.showError(error);
          }
        }, "ghost"));
        const addBtn = btn("Add to this save", async () => {
          if (!ctx.state.working || !ctx.state.ready || ctx.state.game !== (hit.game || gameId)) {
            await modalPrompt("Open a save first", "Pick a matching save, click Open to edit, then add this item.", "", { input: false });
            return;
          }
          const bag = ["bank", "stash", "lost_loot", "dlc_backpack"].includes(ctx.state.bag) ? ctx.state.bag : "backpack";
          if (!(await confirmBox("Add to your edit?", `Add ${hit.name || "this item"} to ${window.StudioAPI.bagLabel(bag)}? You can Undo in Review before Install.`))) return;
          const res = await ctx.applyItems({ bag, import_items: [{ code: hit.code, bag }] });
          if (res?.ok) ctx.status(`Added 1 item to ${window.StudioAPI.bagLabel(bag)}. Install when ready.`);
        }, "cyan");
        addBtn.title = "Add this found item to the open save";
        actions.append(addBtn);
      }
      row.append(actions);
      searchResults.append(row);
    }
    if ((res.skipped || []).length) {
      searchResults.append(el("p", `${res.skipped.length} file(s) could not be read.`, "muted tiny"));
    }
  }
  searchQuery.onkeydown = (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      runSaveSearch().catch(ctx.showError);
    }
  };
  searchCard.append(searchRow, el("div", "", "ws-card-actions"), searchStatus, searchResults);
  searchCard.querySelector(".ws-card-actions").append(btn("Search saves", () => runSaveSearch().catch(ctx.showError), "cyan"));

  // ── Library card ─────────────────────────────────────────────────────
  const card = el("div", "", "ws-card starter-library");
  card.append(
    el("h3", "Saved packs", "ws-card-title"),
    el(
      "p",
      "Search gear from saved packs, then add items to My shelf or this save.",
      "muted tiny"
    )
  );

  const attribution = el("p", "", "muted tiny starter-lib-attribution");
  const toolbar = el("div", "", "ws-card-actions starter-lib-toolbar");
  const search = el("input", "", "input", {
    type: "search",
    placeholder: "Search name, type, rarity, pack…",
    "aria-label": "Search saved packs",
  });
  const packSel = el("select", "", "input", { "aria-label": "Filter by pack" });
  const typeSel = el("select", "", "input", { "aria-label": "Filter by type" });
  const raritySel = el("select", "", "input", { "aria-label": "Filter by rarity" });
  const communityLab = el("label", "", "locker-check-row starter-lib-community-toggle");
  const communityChk = el("input", "", "", { type: "checkbox" });
  communityChk.checked = readFlag(communityKey, true);
  communityLab.append(communityChk, document.createTextNode(" Include community packs"));
  const mysavesLab = el("label", "", "locker-check-row starter-lib-mysaves-toggle");
  const mysavesChk = el("input", "", "", { type: "checkbox" });
  mysavesChk.checked = readFlag(mysavesKey, true);
  mysavesLab.append(mysavesChk, document.createTextNode(" Include My saves"));
  const refreshBtn = btn("Refresh", () => load().catch(ctx.showError), "ghost");
  toolbar.append(search, packSel, typeSel, raritySel, communityLab, mysavesLab, refreshBtn);

  const status = el("p", "", "muted tiny", { role: "status" });
  const empty = el("div", "", "ws-empty-guide tiny hidden");
  const list = el("div", "", "locker-rows starter-lib-list");
  list.style.cssText = "max-height:min(52vh,560px);overflow:auto;display:grid;gap:8px;";

  card.append(attribution, toolbar, status, empty, list);
  root.append(harvestCard, searchCard, card);
  container.append(root);

  // Drag-drop saves / folders onto harvest card
  harvestCard.addEventListener("dragover", (ev) => {
    ev.preventDefault();
    harvestCard.classList.add("drag-over");
  });
  harvestCard.addEventListener("dragleave", () => harvestCard.classList.remove("drag-over"));
  harvestCard.addEventListener("drop", (ev) => {
    ev.preventDefault();
    harvestCard.classList.remove("drag-over");
    const files = [...(ev.dataTransfer?.files || [])];
    const paths = files.map((f) => f.path).filter(Boolean);
    if (!paths.length) {
      harvestStatus.textContent = "Drop save files here, or choose Pick a folder…";
      return;
    }
    // Treat dropped paths: files go as paths on apply; parent folders as extras
    for (const p of paths) {
      if (/\.(sav|bin)$/i.test(p)) {
        // Keep parent folder for scan breadth
        const parent = p.replace(/[\\/][^\\/]+$/, "");
        if (parent && !extraFolders.includes(parent)) extraFolders.push(parent);
      } else if (!extraFolders.includes(p)) {
        extraFolders.push(p);
      }
    }
    harvestStatus.textContent = `Files added. Checking them now…`;
    runScan().catch(ctx.showError);
  });

  let ready = false;
  let entries = [];
  let selected = new Set();
  let filters = { types: [], rarities: [], packs: [] };
  let activePacks = [];

  function fillSelect(sel, label, values) {
    const previous = sel.value;
    sel.replaceChildren(new Option(label, ""));
    for (const value of values) {
      if (typeof value === "string") sel.add(new Option(value, value));
      else sel.add(new Option(value.label, value.value));
    }
    const ok = [...sel.options].some((opt) => opt.value === previous);
    if (ok) sel.value = previous;
  }

  function paintAttribution() {
    if (!activePacks.length) {
      attribution.textContent = "";
      return;
    }
    const bits = activePacks.map((pack) => {
      const lic = pack.license ? ` · ${pack.license}` : "";
      return `${pack.label}${lic}`;
    });
    attribution.textContent = `Packs shown: ${bits.join(" · ")}`;
  }

  function renderEmpty(message) {
    empty.classList.remove("hidden");
    empty.replaceChildren(
      el("p", message, "muted"),
      el("p", "Find items in your saves above, or add a saved pack for this game.", "muted tiny")
    );
    list.replaceChildren();
    toolbar.classList.add("hidden");
    attribution.textContent = "";
  }

  function renderRows() {
    empty.classList.add("hidden");
    toolbar.classList.remove("hidden");
    list.replaceChildren();
    if (!entries.length) {
      list.append(el("p", "No items match this search.", "muted tiny"));
      return;
    }
    for (const entry of entries) {
      const row = el("div", "", "ws-card starter-lib-row");
      const head = el("div", "", "ws-card-head");
      const checkLab = el("label", "", "locker-check-row");
      const chk = el("input", "", "", { type: "checkbox" });
      chk.checked = selected.has(entry.id);
      chk.onchange = () => {
        if (chk.checked) selected.add(entry.id);
        else selected.delete(entry.id);
        paintStatus();
      };
      const title = entry.name || "Item";
      const metaBits = [entry.itemType, entry.rarity, entry.manufacturer, entry.sourceKind === "studio" ? (entry.tags || []).join(" · ") : "", entry.level != null ? `Lv ${entry.level}` : ""]
        .filter(Boolean)
        .join(" · ");
      checkLab.append(chk, el("strong", title));
      head.append(checkLab);
      row.append(head);
      if (metaBits) row.append(el("p", metaBits, "muted tiny"));
      const sourceLine = [entry.packLabel || entry.source, entry.saveName ? `Save: ${entry.saveName}` : ""]
        .filter(Boolean)
        .join(" · ");
      if (sourceLine) row.append(el("p", sourceLine, "muted tiny"));
      if (entry.group) row.append(el("p", `Bag: ${entry.group}`, "muted tiny"));
      if (entry.license || entry.sourceUrl) {
        const cred = [entry.license, entry.sourceUrl].filter(Boolean).join(" · ");
        row.append(el("p", cred, "muted tiny"));
      }
      const actions = el("div", "", "ws-card-actions");
      actions.append(
        btn("Add to My shelf", () => addToShelf([entry]).catch(ctx.showError), "ghost"),
        btn("Add to this save", () => addToSave([entry]).catch(ctx.showError), "cyan")
      );
      row.append(actions);
      list.append(row);
    }
  }

  function paintStatus() {
    if (!ready) {
      status.textContent = "";
      return;
    }
    const packs = activePacks.map((pack) => pack.label).join(", ") || "none";
    status.textContent = `${entries.length} shown · ${selected.size} selected · packs: ${packs}`;
  }

  function selectedEntries() {
    return entries.filter((entry) => selected.has(entry.id));
  }

  async function addToShelf(rows) {
    const items = rows && rows.length ? rows : selectedEntries();
    if (!items.length) {
      await modalPrompt("Nothing selected", "Pick one or more saved-pack items first.", "", { input: false });
      return;
    }
    await window.StudioUI.pinShelfBatch(ctx, gameId, items.map(entry=>({
      serial:entry.serial, name:entry.name || "Starter item",
      tags:entry.tags || [entry.source || "Saved packs"],
      provenance:entry.provenance || "starter-library", notes:entry.notes || ""
    })), "Saved pack picks");
  }

  async function addToSave(rows) {
    const items = rows && rows.length ? rows : selectedEntries();
    if (!items.length) {
      await modalPrompt("Nothing selected", "Pick one or more saved-pack items first.", "", { input: false });
      return;
    }
    if (!ctx.state.working || !ctx.state.ready) {
      await modalPrompt(
        "Open a save first",
        "Pick a save on the left, click Open to edit, then add saved-pack items.",
        "",
        { input: false }
      );
      return;
    }
    const current = ctx.state.bag || "backpack";
    const bag = ["bank", "stash", "lost_loot", "dlc_backpack"].includes(current) ? current : "backpack";
    if (gameId === "tps" && !importLevel.reportValidity()) return;
    const level = gameId === "tps" && importLevel.value ? Number(importLevel.value) : null;
    if (!(await confirmBox(
      "Add to your edit?",
      `Add ${items.length} item(s) to ${bag}${level ? ` at level ${level}` : ""}? You can Undo in Review before Install.`
    ))) return;
    const codes = items.map((entry) => entry.serial).filter(Boolean);
    const res = await ctx.applyItems({ bag, import_items: codes.map((code) => ({ code, bag, ...(level ? { level } : {}) })) });
    if (res?.ok) {
      ctx.pushStage?.(`Saved packs: added ${codes.length} item(s) to ${bag}`);
      ctx.status(`Added ${codes.length} item${codes.length === 1 ? "" : "s"} to ${window.StudioAPI.bagLabel(bag)}. Install when ready.`);
      selected.clear();
      renderRows();
      paintStatus();
    }
  }

  const bulk = el("div", "", "ws-card-actions");
  const importLevel = el("input", "", "input", {type:"number", min:1, max:70, placeholder:"Keep levels"});
  if (gameId === "tps") {
    const levelLabel = el("label","Save import level (1–70)","guided-level");
    levelLabel.append(importLevel);
    bulk.append(levelLabel);
  }
  bulk.append(
    btn("Add selected to My shelf", () => addToShelf().catch(ctx.showError), "ghost"),
    btn("Add selected to save", () => addToSave().catch(ctx.showError), "cyan")
  );
  card.append(bulk);

  let request = 0;
  async function load() {
    const current = ++request;
    writeFlag(communityKey, !!communityChk.checked);
    writeFlag(mysavesKey, !!mysavesChk.checked);
    const res = await api("/api/starter_library", {
      body: {
        action: "list",
        game: gameId,
        query: search.value.trim(),
        itemType: typeSel.value,
        rarity: raritySel.value,
        packId: packSel.value,
        includeCommunity: !!communityChk.checked,
        includeMysaves: !!mysavesChk.checked,
        limit: 400,
      },
    });
    if (current !== request) return;
    ready = !!res.ready;
    if (!ready) {
      renderEmpty(res.message || "Coming when you add items for this game.");
      status.textContent = "";
      return;
    }
    entries = res.entries || [];
    filters = res.filters || { types: [], rarities: [], packs: [] };
    activePacks = res.packs || [];
    const packOptions = (filters.packs || []).map((pack) => ({
      label: `${pack.label} (${pack.count})`,
      value: pack.packId,
    }));
    fillSelect(packSel, "All packs", packOptions);
    fillSelect(typeSel, "All types", filters.types || []);
    fillSelect(raritySel, "All rarities", filters.rarities || []);
    selected = new Set([...selected].filter((id) => entries.some((entry) => entry.id === id)));
    paintAttribution();
    renderRows();
    paintStatus();
  }

  let timer = 0;
  search.oninput = () => {
    clearTimeout(timer);
    request++;
    timer = setTimeout(() => load().catch(ctx.showError), 220);
  };
  packSel.onchange = () => load().catch(ctx.showError);
  typeSel.onchange = () => load().catch(ctx.showError);
  raritySel.onchange = () => load().catch(ctx.showError);
  communityChk.onchange = () => load().catch(ctx.showError);
  mysavesChk.onchange = () => load().catch(ctx.showError);

  return {
    async load() {
      await load();
      runScan().catch(() => {});
    },
  };
};
