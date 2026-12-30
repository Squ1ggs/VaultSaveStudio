"use strict";

window.StudioUI = window.StudioUI || {};

/** XP Runs — mission-state / level desks for XP farming (honest about reward XP). */
window.StudioUI.createXpRuns = function createXpRuns(container, ctx, options = {}) {
  const { el, btn, api, modalPrompt, confirmBox } = window.StudioAPI;
  const gameHint = options.game || "";

  const card = el("div", "", "ws-card xp-runs");
  card.append(
    el("h3", "XP Runs", "ws-card-title"),
    el(
      "p",
      "Get missions ready to turn in, or set your level, for XP farming. The game decides how much XP each mission gives. Studio only changes missions, playthrough and level.",
      "muted tiny"
    )
  );
  if ((options.game || "") === "bl3") {
    card.append(el("p", "Other players in your Borderlands 3 lobby may not get XP from this.", "muted tiny"));
  }

  const guide = el(
    "p",
    "Open a character, pick a setup, Preview, then Apply.",
    "ws-empty-guide tiny"
  );

  const presetHost = el("div", "", "atlas-filters");
  const playthrough = el("input", "", "input", { type: "number", min: 0, max: 2, value: 0 });
  const levelInput = el("input", "", "input", { type: "number", min: 1, max: 80, value: 69 });
  const previewHost = el("pre", "Pick a setup to preview.", "meta-box tall");
  const statusEl = el("p", "", "muted tiny", { role: "status" });
  const actions = el("div", "", "ws-card-actions");
  const previewBtn = btn("Preview", () => runPreview().catch(ctx.showError), "ghost");
  const applyBtn = btn("Apply XP Run", () => runApply().catch(ctx.showError), "cyan", { disabled: true });
  actions.append(previewBtn, applyBtn);

  const ptLab = el("label", "Playthrough (0 = Normal)");
  ptLab.append(playthrough);
  const lvLab = el("label", "Target level");
  lvLab.append(levelInput);

  card.append(
    guide,
    el("p", "Setups", "panel-label"),
    presetHost,
    ptLab,
    lvLab,
    actions,
    statusEl,
    previewHost
  );
  container.append(card);

  let presets = [];
  let selected = "";
  let lastPlan = null;
  const radios = {};

  async function ensurePresets() {
    const game = gameHint || ctx.state.game;
    const res = await api(`/api/xp_runs?game=${encodeURIComponent(game)}`);
    presets = res.presets || [];
    presetHost.replaceChildren();
    selected = "";
    for (const key of Object.keys(radios)) delete radios[key];
    if (!presets.length) {
      presetHost.append(el("p", "No XP runs are available for this game.", "muted tiny"));
      return;
    }
    for (const row of presets) {
      const box = el("input", "", "", { type: "radio", name: "xpRunPreset", value: row.id });
      radios[row.id] = box;
      box.onchange = () => {
        selected = row.id;
        levelInput.disabled = selected !== "level_desk";
        playthrough.disabled = selected === "level_desk";
      };
      const lab = el("label", "", "locker-check-row");
      lab.title = row.detail || "";
      lab.append(box, document.createTextNode(row.label));
      presetHost.append(lab);
    }
    const first = presets[0];
    if (first) {
      radios[first.id].checked = true;
      selected = first.id;
      levelInput.disabled = selected !== "level_desk";
      playthrough.disabled = selected === "level_desk";
    }
  }

  function syncChrome() {
    const ready = !!ctx.state.ready && !!ctx.state.working && ctx.state.kind === "character";
    guide.classList.toggle("hidden", ready);
    statusEl.textContent = ready
      ? "Your character is ready."
      : "Open a character to edit to use XP Runs.";
    previewBtn.disabled = !ready;
    applyBtn.disabled = !ready || !lastPlan?.canApply;
  }

  async function runPreview() {
    applyBtn.disabled = true;
    lastPlan = null;
    if (!selected) {
      previewHost.textContent = "Pick a setup first.";
      syncChrome();
      return;
    }
    if (ctx.state.kind !== "character") {
      previewHost.textContent = "Open a character to edit to use XP Runs.";
      syncChrome();
      return;
    }
    const path = await ctx.ensureWorking();
    if (!path) return;
    try {
      const res = await api("/api/xp_runs", {
        body: {
          action: "preview",
          game: gameHint || ctx.state.game,
          path,
          preset: selected,
          playthrough: Number(playthrough.value) || 0,
          level: Number(levelInput.value) || undefined,
          user_id: ctx.getUserId(),
        },
      });
      lastPlan = res;
      const lines = [
        res.summary || "XP Runs preview",
        `Character: ${res.character?.name || "—"} · L${res.character?.level ?? "—"}`,
        "",
        ...((res.steps || []).map((s, i) => `${i + 1}. ${s.label}: ${s.from ?? "—"} → ${s.to ?? "—"}`)),
      ];
      if ((res.warnings || []).length) {
        lines.push("", "Good to know:");
        for (const w of res.warnings) lines.push(`• ${w}`);
      }
      if ((res.conflicts || []).length) {
        lines.push("", "Blocked:");
        for (const c of res.conflicts) lines.push(`• ${c}`);
      }
      if ((res.limits || []).length) {
        lines.push("", ...res.limits.map((n) => `· ${n}`));
      }
      previewHost.textContent = lines.join("\n");
    } catch (err) {
      previewHost.textContent = `Preview failed: ${err?.message || err}`;
      lastPlan = null;
    }
    syncChrome();
  }

  async function runApply() {
    if (!selected) {
      await modalPrompt("XP Runs", "Pick a setup first.", "", { input: false });
      return;
    }
    if (!lastPlan?.canApply) await runPreview();
    if (!lastPlan?.canApply) {
      await modalPrompt("XP Runs", (lastPlan?.conflicts || []).join("\n") || "This run can't be applied.", "", {
        input: false,
      });
      return;
    }
    if (!(await confirmBox(
      "Apply XP Run?",
      "Changes the character you have open. You can Undo in Review. Your real save changes only when you Install."
    ))) return;
    await ctx.runWrite(async () => {
      const path = await ctx.ensureWorking();
      if (!path) return;
      const res = await api("/api/xp_runs", {
        body: {
          action: "apply",
          game: gameHint || ctx.state.game,
          path,
          preset: selected,
          playthrough: Number(playthrough.value) || 0,
          level: Number(levelInput.value) || undefined,
          user_id: ctx.getUserId(),
        },
      });
      if (!res.ok) {
        await modalPrompt("XP Runs failed", res.error || "Could not apply.", "", { input: false });
        return;
      }
      ctx.recordChanges(res, res.changes || ["XP Runs applied"]);
      await ctx.refreshInspect(path);
      ctx.status("XP Runs applied");
      await runPreview();
    });
  }

  return {
    async load() {
      await ensurePresets().catch(ctx.showError);
      syncChrome();
    },
  };
};
