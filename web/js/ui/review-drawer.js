"use strict";

window.StudioUI = window.StudioUI || {};

window.StudioUI.createReviewDrawer = function createReviewDrawer(dialogEl, ctx) {
  const { el, btn, api, modalPrompt, confirmBox } = window.StudioAPI;

  dialogEl.replaceChildren();
  const wrap = el("div", "", "review-drawer-body");
  const head = el("header", "", "parts-header");
  const titleBox = el("div");
  titleBox.append(el("p", "Edits & backups", "muted tiny"), el("h2", "Review"));
  const closeBtn = btn("Close", () => dialogEl.close(), "ghost");
  head.append(titleBox, closeBtn);

  const conflictEl = el(
    "p",
    "Your live save changed on disk while you were editing. Export your edits, or start over with a fresh Open to edit.",
    "ws-alert hidden"
  );
  const hintEl = el(
    "p",
    "Undo steps, backups, recipes, and party matching live here. Ctrl+Z / Ctrl+Y also undo and redo.",
    "muted tiny"
  );
  hintEl.title = "Transfers, saved items, World Atlas, Fusion, Visage, recipes, Party Sync and restored backups each count as one undo step.";

  function makeSection(title, lede, { open = false, className = "", tip = "" } = {}) {
    const d = el("details", "", `review-section ws-card ${className}`.trim());
    d.open = open;
    const sum = el("summary", title, "ws-card-title");
    if (tip) sum.title = tip;
    const ledeEl = el("p", lede, "muted tiny");
    if (tip) ledeEl.title = tip;
    d.append(sum, ledeEl);
    return d;
  }

  const histRow = el("div", "", "ws-card-actions");
  const undoBtn = btn("Undo", () => ctx.stepHistory("undo"), "ghost");
  const redoBtn = btn("Redo", () => ctx.stepHistory("redo"), "ghost");
  const histText = el("span", "", "muted tiny", { "aria-live": "polite" });
  histRow.append(undoBtn, redoBtn, histText);

  const scrubber = el("div", "", "history-scrubber");
  scrubber.append(el("div", "Edit history", "panel-label"));
  scrubber.title = "Jump to an earlier undo step without leaving Review.";
  const scrubList = el("ol", "", "history-scrub-list");
  scrubber.append(scrubList);

  const actionsRow = el("div", "", "ws-card-actions");
  const exportBtn = btn("Export edited save…", () => ctx.exportSave(), "cyan");
  exportBtn.title = "Save a copy of your current edits to a file you choose.";
  const dupOakBtn = btn("Duplicate character…", () => ctx.duplicateOakSave(), "ghost hidden");
  const createHunterBtn = btn("New character…", () => {dialogEl.close();ctx.createHunter().catch(ctx.showError)}, "ghost hidden");
  createHunterBtn.title = "Write a new level-one hunter. Existing saves stay untouched.";
  const freshBtn = btn("Start over…", () => ctx.openWorking(true), "ghost");
  freshBtn.title = "Discard your current edits and open the save again.";
  const bl1RestoreBtn = btn("Restore BL1 backup file…", () => ctx.restoreBl1Backup(), "ghost hidden");
  actionsRow.append(exportBtn, dupOakBtn, createHunterBtn, freshBtn, bl1RestoreBtn);

  const logEl = el("pre", "No changes yet.", "meta-box tall ok");

  // ── Backup Vault ────────────────────────────────────────────────────
  const vaultCard = makeSection(
    "Backup Vault",
    "A backup is made every time you Install. Restore loads a backup so you can check it. Your real save changes only when you Install.",
    {
      open: true,
      className: "review-vault",
      tip: "Every Install keeps a dated backup. Restore never changes your real save by itself.",
    }
  );
  const vaultList = el("div", "", "vault-list");
  const vaultStatus = el("p", "", "muted tiny", { role: "status" });
  const vaultActions = el("div", "", "ws-card-actions");
  const vaultRefresh = btn("Refresh backups", () => loadVault().catch(ctx.showError), "ghost");
  vaultActions.append(vaultRefresh);
  vaultCard.append(vaultActions, vaultStatus, vaultList);

  // ── Recipe Bench ────────────────────────────────────────────────────
  const recipeCard = makeSection(
    "Recipes",
    "Ready-made sets of edits. Preview first, then Apply. You can Undo before Install.",
    {
      className: "review-recipes",
      tip: "Each recipe counts as one undo step in Review.",
    }
  );
  const recipeSelect = el("select", "", "input");
  const recipePreview = el("pre", "Pick a recipe to preview.", "meta-box");
  const recipeActions = el("div", "", "ws-card-actions");
  const previewBtn = btn("Preview", () => previewRecipe().catch(ctx.showError), "ghost");
  const applyBtn = btn("Apply recipe", () => applyRecipe().catch(ctx.showError), "cyan");
  recipeActions.append(previewBtn, applyBtn);
  recipeCard.append(recipeSelect, recipeActions, recipePreview);

  // ── Party Sync ──────────────────────────────────────────────────────
  const partyCard = makeSection(
    "Party Sync",
    "Copy level, power tier, and gear levels from another character onto this one. Preview first, then Apply.",
    {
      className: "review-party",
      tip: "Apply counts as one undo step. Your real save changes only when you Install.",
    }
  );
  const donorPath = el("input", "", "input", { type: "text", readonly: true, placeholder: "Character to copy from…" });
  const partyChecks = el("div", "", "atlas-filters");
  const partyPolicy = {
    level: el("input", "", "", { type: "checkbox", checked: true }),
    power: el("input", "", "", { type: "checkbox", checked: true }),
    gear_level: el("input", "", "", { type: "checkbox", checked: true }),
  };
  for (const [id, label] of [
    ["level", "Match level"],
    ["power", "Match Mayhem / Chaos / Overpower"],
    ["gear_level", "Match backpack item levels"],
  ]) {
    const lab = el("label", "", "locker-check-row");
    lab.append(partyPolicy[id], document.createTextNode(label));
    partyChecks.append(lab);
  }
  const partyPreview = el("pre", "Choose a character to match.", "meta-box");
  const partyActions = el("div", "", "ws-card-actions");
  const pickDonor = btn("Choose character…", async () => {
    const picked = await api("/api/dialog/open", {
      body: { title: "Choose a character to match", patterns: [["Save", "*.sav;*.bin"], ["All", "*.*"]] },
    });
    if (!picked.path) return;
    donorPath.value = picked.path;
    await previewParty();
  }, "ghost");
  const runPartyPreview = btn("Preview", () => previewParty().catch(ctx.showError), "ghost");
  const applyParty = btn("Apply Party Sync", () => applyPartySync().catch(ctx.showError), "cyan");
  partyActions.append(pickDonor, runPartyPreview, applyParty);
  partyCard.append(donorPath, partyChecks, partyActions, partyPreview);

  // ── Vault Timeline ──────────────────────────────────────────────────
  const timelineCard = makeSection(
    "Timeline",
    "A list of installs, restored backups, recipes and Party Sync on this PC.",
    {
      className: "review-timeline",
      tip: "Nothing here is uploaded. Bookmarks stay on this PC.",
    }
  );
  const timelineList = el("div", "", "vault-list");
  const timelineStatus = el("p", "", "muted tiny", { role: "status" });
  const timelineActions = el("div", "", "ws-card-actions");
  timelineActions.append(btn("Refresh log", () => loadTimeline().catch(ctx.showError), "ghost"));
  timelineCard.append(timelineActions, timelineStatus, timelineList);

  const advanced=makeSection("Advanced · Raw fields & hex","Edit stored character values. Unusual combinations can break progression. Export a backup first.");
  const rawButton=btn("Open raw editor",()=>{dialogEl.close();window.studioRaw(ctx).catch(ctx.showError)},"ghost");
  const listsButton=btn("Collections",()=>{dialogEl.close();window.studioCollections(ctx).catch(ctx.showError)},"ghost");
  const advancedTools=el("div","","ws-card-actions");
  const hexButton=btn("Inspect hex",()=>{dialogEl.close();window.studioHex(ctx).catch(ctx.showError)},"ghost");
  advancedTools.append(rawButton,listsButton,hexButton);
  advanced.append(advancedTools);
  wrap.append(
    head, conflictEl, hintEl, histRow, scrubber, actionsRow, advanced,
    vaultCard, recipeCard, partyCard, timelineCard, logEl
  );
  dialogEl.append(wrap);

  let lastPreview = null;
  let lastParty = null;

  async function loadVault() {
    const s = ctx.state;
    vaultList.replaceChildren();
    if (!s.source && !s.selected) {
      vaultStatus.textContent = "Open a save to see its backups.";
      return;
    }
    const res = await api("/api/backup_vault", {
      body: {
        action: "list",
        game: s.game,
        source: s.source || s.selected?.path || "",
        limit: 12,
      },
    });
    const entries = res.entries || [];
    vaultStatus.textContent = entries.length
      ? `${entries.length} backup(s) · keeping up to ${res.maxGenerations || 12}`
      : "No backups yet. Your first Install makes one.";
    for (const entry of entries) {
      const row = el("div", "", "vault-row");
      const meta = el("div", "", "vault-meta");
      meta.append(
        el("strong", entry.label || entry.filename || "Backup"),
        el("span", `${entry.createdAt ? new Date(entry.createdAt).toLocaleString() : "—"}${entry.sha256 ? " · " + entry.sha256.slice(0, 12) : ""}`, "muted tiny")
      );
      if (!entry.exists) meta.append(el("span", "File is missing", "ws-alert tiny"));
      const rowActions = el("div", "", "ws-card-actions");
      const compareBtn = btn("Compare", () => compareEntry(entry).catch(ctx.showError), "ghost");
      const restoreBtn = btn("Restore", () => restoreEntry(entry).catch(ctx.showError), "cyan");
      compareBtn.disabled = !entry.exists;
      restoreBtn.disabled = !entry.exists || !s.selected;
      rowActions.append(compareBtn, restoreBtn);
      row.append(meta, rowActions);
      vaultList.append(row);
    }
  }

  async function compareEntry(entry) {
    const current = ctx.state.working || ctx.state.source || ctx.state.selected?.path;
    if (!current) return;
    const res = await api("/api/backup_vault", {
      body: { action: "compare", entryId: entry.id, current },
    });
    const lines = [
      res.summary || "",
      `Backup: ${res.backup?.size ?? "?"} bytes · SHA-256 ${res.backup?.sha256 || "—"}`,
      `Current save: ${res.current?.size ?? "?"} bytes · SHA-256 ${res.current?.sha256 || "—"}`,
      `Size difference: ${res.sizeDelta ?? 0} bytes`,
    ];
    await modalPrompt("Compare backup", lines.join("\n"), "", { input: false });
  }

  async function restoreEntry(entry) {
    const source = ctx.state.source || ctx.state.selected?.path;
    if (!source) return;
    if (!(await confirmBox(
      "Restore this backup?",
      `Load “${entry.label || entry.filename}” into your current edit. You can Undo before Install — your live save stays untouched until Install.`
    ))) return;
    const res = await ctx.runWrite(async () => {
      const out = await api("/api/backup_vault", {
        body: {
          action: "restore",
          game: ctx.state.game,
          source,
          entryId: entry.id,
          user_id: ctx.getUserId(),
        },
      });
      if (!out.ok) {
        await modalPrompt("Restore failed", out.error || "Could not restore that backup into your edit.", "", { input: false });
        return out;
      }
      ctx.state.working = out.working || ctx.state.working;
      ctx.recordChanges(out, out.changes || ["Backup restored into edit"]);
      await ctx.refreshInspect(ctx.state.working);
      ctx.status("Backup loaded into your edit — Install when ready");
      return out;
    });
    if (res?.ok) await loadVault();
  }

  async function loadRecipes() {
    recipeSelect.replaceChildren(new Option("Choose a recipe…", ""));
    const res = await api("/api/recipes", { body: { action: "list", game: ctx.state.game } });
    for (const recipe of res.recipes || []) {
      const tag = recipe.builtin ? "Built-in" : "Custom";
      recipeSelect.add(new Option(`${recipe.name} · ${tag}`, recipe.id));
    }
    recipePreview.textContent = "Pick a recipe to preview.";
    lastPreview = null;
  }

  async function previewRecipe() {
    const id = recipeSelect.value;
    if (!id) {
      recipePreview.textContent = "Pick a recipe to preview.";
      return;
    }
    const res = await api("/api/recipes", {
      body: {
        action: "preview",
        recipeId: id,
        game: ctx.state.game,
        summary: ctx.state.summary || {},
      },
    });
    lastPreview = res;
    const lines = [
      res.summary || res.recipe?.name || "Recipe",
      res.recipe?.description || "",
      "",
      ...((res.steps || []).map((s, i) => `${i + 1}. ${s.label}`)),
      "",
      `Changes: ${res.targetHint || "your current edit"}`,
    ];
    recipePreview.textContent = lines.filter((l, i) => l || i === 0).join("\n");
  }

  async function applyRecipe() {
    const id = recipeSelect.value;
    if (!id) {
      await modalPrompt("Recipes", "Choose a recipe first.", "", { input: false });
      return;
    }
    if (!lastPreview || lastPreview.recipe?.id !== id) await previewRecipe();
    const name = lastPreview?.recipe?.name || "recipe";
    if (!(await confirmBox(
      `Apply “${name}”?`,
      "Applies to your current edit. You can Undo before Install — your live save stays untouched until Install."
    ))) return;
    await ctx.runWrite(async () => {
      const path = await ctx.ensureWorking();
      if (!path) return;
      const res = await api("/api/recipes", {
        body: {
          action: "apply",
          game: ctx.state.game,
          path,
          recipeId: id,
          user_id: ctx.getUserId(),
        },
      });
      if (!res.ok) {
        await modalPrompt("Recipe failed", res.error || "Could not apply recipe.", "", { input: false });
        return;
      }
      ctx.recordChanges(res, res.changes || [`Recipe · ${name}`]);
      await ctx.refreshInspect(path);
      ctx.status(`Recipe “${name}” applied`);
    });
  }

  function selectedPolicies() {
    return Object.entries(partyPolicy)
      .filter(([, box]) => box.checked)
      .map(([k]) => k);
  }

  async function previewParty() {
    const donor = donorPath.value.trim();
    if (!donor) {
      partyPreview.textContent = "Choose a character to match.";
      lastParty = null;
      return;
    }
    const path = await ctx.ensureWorking();
    if (!path) return;
    const res = await api("/api/party_sync", {
      body: {
        action: "preview",
        game: ctx.state.game,
        donor,
        target: path,
        user_id: ctx.getUserId(),
        policies: selectedPolicies(),
      },
    });
    lastParty = res;
    if (!res.ok) {
      partyPreview.textContent = res.error || "Party Sync preview failed.";
      return;
    }
    const steps = res.steps || [];
    const lines = [
      res.summary || "Party Sync preview",
      `Copy from: ${res.donor?.name || "—"} · L${res.donor?.level ?? "—"}`,
      `This character: ${res.target?.name || "—"} · L${res.target?.level ?? "—"}`,
      "",
      ...steps.map((c, i) => `${i + 1}. ${c.label}: ${c.from ?? "—"} → ${c.to ?? "—"}`),
    ];
    if (!steps.length) lines.push("(Nothing to change. These characters already match.)");
    partyPreview.textContent = lines.join("\n");
  }

  async function applyPartySync() {
    const donor = donorPath.value.trim();
    if (!donor) {
      await modalPrompt("Party Sync", "Choose a character to match first.", "", { input: false });
      return;
    }
    if (!lastParty?.ok) await previewParty();
    if (!lastParty?.ok) {
      await modalPrompt("Party Sync", lastParty?.error || "Preview failed.", "", { input: false });
      return;
    }
    if (!(await confirmBox(
      "Apply Party Sync?",
      "Applies to your current edit. You can Undo before Install — your live save stays untouched until Install."
    ))) return;
    await ctx.runWrite(async () => {
      const path = await ctx.ensureWorking();
      if (!path) return;
      const res = await api("/api/party_sync", {
        body: {
          action: "apply",
          game: ctx.state.game,
          donor,
          target: path,
          user_id: ctx.getUserId(),
          policies: selectedPolicies(),
        },
      });
      if (!res.ok) {
        await modalPrompt("Party Sync failed", res.error || "Could not apply.", "", { input: false });
        return;
      }
      const labels = (res.steps || res.changes || []).map((c) => (typeof c === "string" ? c : c.label));
      ctx.recordChanges(res, labels.length ? labels : ["Party Sync applied"]);
      await ctx.refreshInspect(path);
      ctx.status("Party Sync applied");
      await loadTimeline();
    });
  }

  async function loadTimeline() {
    timelineList.replaceChildren();
    const res = await api("/api/timeline", {
      body: { action: "list", game: ctx.state.game, limit: 40 },
    });
    const events = res.entries || [];
    if (!events.length) {
      timelineStatus.textContent = "Nothing here yet. Installs and other changes will show up here.";
      return;
    }
    timelineStatus.textContent = `${events.length} recent event${events.length === 1 ? "" : "s"}.`;
    for (const ev of events) {
      const row = el("div", "", "vault-row");
      const when = String(ev.at || "").replace("T", " ").replace("Z", "").slice(0, 19);
      const label = ev.summary || ev.kind || "Event";
      const detail = [ev.game, ev.bookmark, ev.source && String(ev.source).split(/[/\\]/).pop()]
        .filter(Boolean).join(" · ");
      row.append(
        el("div", `${when} · ${label}`, "tiny"),
        el("div", detail || "—", "muted tiny")
      );
      const marked = !!(ev.bookmark && String(ev.bookmark).trim());
      const mark = btn(marked ? "Unmark" : "Bookmark", async () => {
        await api("/api/timeline", {
          body: {
            action: "bookmark",
            entryId: ev.id,
            bookmark: marked ? "" : "★",
          },
        });
        await loadTimeline();
      }, "ghost");
      row.append(mark);
      timelineList.append(row);
    }
  }

  function refresh() {
    const s = ctx.state;
    hexButton.disabled=!s.ready;
    listsButton.disabled=rawButton.disabled=!s.ready || s.kind==="profile";
    const hist = s.history || {};
    const { undo, redo } = hist;
    undoBtn.disabled = !s.working || !s.ready || !undo;
    redoBtn.disabled = !s.working || !s.ready || !redo;
    undoBtn.title = undo || "Ctrl+Z";
    redoBtn.title = redo || "Ctrl+Y";
    histText.textContent = [
      undo && `Undo: ${undo}`,
      redo && `Redo: ${redo}`,
      hist.length != null && `${(hist.cursor ?? 0) + 1}/${hist.length || 1}`,
    ].filter(Boolean).join("  ·  ");
    conflictEl.classList.toggle("hidden", !s.sourceChanged);
    exportBtn.disabled = !s.working || !s.ready;
    freshBtn.disabled = !s.working || !s.selected;
    dupOakBtn.classList.toggle("hidden", !["bl2", "tps", "aodk", "bl3", "ttwl"].includes(s.game) || s.kind === "profile");
    dupOakBtn.disabled = !s.selected || !s.ready;
    createHunterBtn.classList.toggle("hidden", !["bl2", "tps", "aodk", "bl3", "ttwl"].includes(s.game));
    createHunterBtn.disabled = false;
    bl1RestoreBtn.classList.toggle("hidden", s.game !== "bl1");
    bl1RestoreBtn.disabled = !s.selected || !s.ready;
    logEl.textContent = s.staged.length ? s.staged.join("\n") : "No changes yet.";

    scrubList.replaceChildren();
    const timeline = Array.isArray(hist.timeline) ? hist.timeline : [];
    if (!timeline.length) {
      scrubList.append(el("li", "Open a save to edit, then undo steps will show up here.", "muted tiny"));
    } else {
      for (const entry of timeline) {
        const li = el("li", "", entry.current ? "on" : "");
        const mark = entry.current ? "●" : "○";
        li.append(
          el("span", mark, "history-dot"),
          el("span", entry.label || "Edit", "history-label"),
          el("code", entry.hash || "", "mono tiny muted")
        );
        scrubList.append(li);
      }
    }
    applyParty.disabled = !s.working || !s.ready;
    runPartyPreview.disabled = !s.working || !s.ready;
    loadVault().catch(ctx.showError);
    loadRecipes().catch(ctx.showError);
    loadTimeline().catch(ctx.showError);
  }

  return {
    refresh,
    open() {
      refresh();
      if (!dialogEl.open) dialogEl.showModal();
    },
  };
};
