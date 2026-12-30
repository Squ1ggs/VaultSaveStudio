"use strict";

window.StudioUI = window.StudioUI || {};

/** Character Transfer — pick donor layers, preview a diff, apply via Review/undo. */
window.StudioUI.createHybridBuilder = function createHybridBuilder(container, ctx, options = {}) {
  const { el, btn, api, modalPrompt, confirmBox } = window.StudioAPI;
  const gameHint = options.game || "";

  const wrap = el("div", "", "ws-stack hybrid-builder-wrap");
  container.append(wrap);

  // ── Character Transfer ────────────────────────────────────────────────
  const card = el("div", "", "ws-card hybrid-builder");
  card.append(
    el("h3", "Character Transfer", "ws-card-title"),
    el(
      "p",
      "Copy skills, stats, backpack, bank, missions, travel or ammo from another character in the same game. You see a preview first. The other save is never changed.",
      "muted tiny"
    )
  );

  const emptyGuide = el(
    "p",
    "Open a character, choose the character to copy from, pick what to copy, then Preview.",
    "ws-empty-guide tiny"
  );

  const donorPath = el("input", "", "input", {
    type: "text",
    readonly: true,
    placeholder: "Character to copy from…",
  });
  const layerHost = el("div", "", "atlas-filters");
  const layerBoxes = {};
  const previewHost = el("pre", "Choose a character to copy from.", "meta-box tall");
  const statusEl = el("p", "", "muted tiny", { role: "status" });
  const actions = el("div", "", "ws-card-actions");
  const pickBtn = btn("Choose character…", async () => {
    const picked = await api("/api/dialog/open", {
      body: {
        title: "Choose a character to copy from",
        patterns: [["Save", "*.sav"], ["All", "*.*"]],
      },
    });
    if (!picked.path) return;
    donorPath.value = picked.path;
    await runPreview();
  }, "ghost");
  const previewBtn = btn("Preview", () => runPreview().catch(ctx.showError), "ghost");
  const applyBtn = btn("Apply transfer", () => runApply().catch(ctx.showError), "cyan", { disabled: true });
  actions.append(pickBtn, previewBtn, applyBtn);

  const donorLab = el("label", "Copy from");
  donorLab.append(donorPath);
  card.append(emptyGuide, donorLab, el("p", "What to copy", "panel-label"), layerHost, actions, statusEl, previewHost);

  // ── Account profile Hybrid (separate file) ──────────────────────────
  const profileCard = el("div", "", "ws-card hybrid-builder-profile");
  profileCard.append(
    el("h3", "Copy account profile settings", "ws-card-title"),
    el(
      "p",
      "Copies settings from one account profile to another. Open your account profile, choose the profile to copy from, preview, then apply. Characters are not changed.",
      "muted tiny"
    )
  );
  const profileDonor = el("input", "", "input", {
    type: "text",
    readonly: true,
    placeholder: "Account profile to copy from…",
  });
  const profileLayers = el("div", "", "atlas-filters");
  const profileBoxes = {};
  const profilePreview = el("pre", "Open your account profile to use this.", "meta-box");
  const profileStatus = el("p", "", "muted tiny", { role: "status" });
  const profileActions = el("div", "", "ws-card-actions");
  const profilePick = btn("Choose profile…", async () => {
    const picked = await api("/api/dialog/open", {
      body: {
        title: "Choose an account profile to copy from",
        patterns: [["Profile", "profile.bin;profile.sav;*.bin;*.sav"], ["All", "*.*"]],
      },
    });
    if (!picked.path) return;
    profileDonor.value = picked.path;
    await runProfilePreview();
  }, "ghost");
  const profilePreviewBtn = btn("Preview profile", () => runProfilePreview().catch(ctx.showError), "ghost");
  const profileApplyBtn = btn("Apply profile transfer", () => runProfileApply().catch(ctx.showError), "cyan", {
    disabled: true,
  });
  profileActions.append(profilePick, profilePreviewBtn, profileApplyBtn);
  const profileLab = el("label", "Copy from");
  profileLab.append(profileDonor);
  profileCard.append(
    profileLab,
    el("p", "What to copy", "panel-label"),
    profileLayers,
    profileActions,
    profileStatus,
    profilePreview
  );

  wrap.append(card, profileCard);

  let lastPlan = null;
  let lastProfilePlan = null;
  let layerMeta = [];
  let profileMeta = [];

  function selectedLayers(boxes) {
    return Object.entries(boxes)
      .filter(([, box]) => box.checked)
      .map(([id]) => id);
  }

  function fillLayerHost(host, boxes, rows, checkedDefault = true) {
    host.replaceChildren();
    for (const key of Object.keys(boxes)) delete boxes[key];
    if (!rows.length) {
      host.append(el("p", "Nothing can be copied for this game.", "muted tiny"));
      return;
    }
    for (const row of rows) {
      const box = el("input", "", "", { type: "checkbox", checked: checkedDefault });
      boxes[row.id] = box;
      const lab = el("label", "", "locker-check-row");
      lab.title = row.detail || "";
      lab.append(box, document.createTextNode(row.label));
      host.append(lab);
    }
  }

  async function ensureLayers() {
    const game = gameHint || ctx.state.game;
    const res = await api(`/api/hybrid?game=${encodeURIComponent(game)}`);
    layerMeta = res.layers || [];
    profileMeta = res.profileLayers || [];
    fillLayerHost(layerHost, layerBoxes, layerMeta);
    fillLayerHost(profileLayers, profileBoxes, profileMeta);
  }

  function syncChrome() {
    const ready = !!ctx.state.ready && !!ctx.state.working;
    const isChar = ctx.state.kind === "character";
    const isProfile = ctx.state.kind === "profile";
    emptyGuide.classList.toggle("hidden", ready && isChar);
    if (!ready) {
      statusEl.textContent = "Open a save to edit first.";
      profileStatus.textContent = "Open your account profile to edit first.";
    } else if (isChar) {
      statusEl.textContent = "Your character is ready.";
      profileStatus.textContent =
        ctx.state.summary?.sibling_profile
          ? `Your account profile was found too. Open it separately to copy profile settings.`
          : "To change shared account items, open your account profile.";
    } else if (isProfile) {
      statusEl.textContent = "Your account profile is open. Use Copy account profile settings below.";
      profileStatus.textContent = "Your account profile is ready.";
    }
    applyBtn.disabled = !lastPlan?.canApply || !ready || !isChar;
    previewBtn.disabled = !ready || !isChar;
    pickBtn.disabled = !ready || !isChar;
    profileApplyBtn.disabled = !lastProfilePlan?.canApply || !ready || !isProfile;
    profilePreviewBtn.disabled = !ready || !isProfile;
    profilePick.disabled = !ready || !isProfile;
    profileCard.classList.toggle("dimmed", ready && isChar);
    card.classList.toggle("dimmed", ready && isProfile);
  }

  async function runPreview() {
    applyBtn.disabled = true;
    lastPlan = null;
    const donor = donorPath.value.trim();
    if (!donor) {
      previewHost.textContent = "Choose a character to copy from.";
      syncChrome();
      return;
    }
    if (ctx.state.kind !== "character") {
      previewHost.textContent = "Open a character to edit before using Character Transfer.";
      syncChrome();
      return;
    }
    const path = await ctx.ensureWorking();
    if (!path) return;
    if (!layerMeta.length) await ensureLayers();
    try {
      const res = await api("/api/hybrid", {
        body: {
          action: "preview",
          kind: "character",
          game: gameHint || ctx.state.game,
          target: path,
          donor,
          layers: selectedLayers(layerBoxes),
          user_id: ctx.getUserId(),
        },
      });
      lastPlan = res;
      const lines = [
        res.summary || "Transfer preview",
        `Copy from: ${res.donor?.name || "—"} · L${res.donor?.level ?? "—"} · ${res.donor?.class || "—"}`,
        `This character: ${res.target?.name || "—"} · L${res.target?.level ?? "—"} · ${res.target?.class || "—"}`,
        "",
        ...((res.steps || []).map((s, i) => `${i + 1}. ${s.label}: ${s.from ?? "—"} → ${s.to ?? "—"}`)),
      ];
      if (!(res.steps || []).length) lines.push("(Nothing to change.)");
      if ((res.warnings || []).length) {
        lines.push("", "Warnings:");
        for (const w of res.warnings) lines.push(`• ${w}`);
      }
      if ((res.conflicts || []).length) {
        lines.push("", "Blocked:");
        for (const c of res.conflicts) lines.push(`• ${c}`);
      }
      if ((res.notes || []).length) lines.push("", ...res.notes.map((n) => `· ${n}`));
      previewHost.textContent = lines.join("\n");
    } catch (err) {
      previewHost.textContent = `Preview failed: ${err?.message || err}`;
      lastPlan = null;
    }
    syncChrome();
  }

  async function runApply() {
    const donor = donorPath.value.trim();
    if (!donor) {
      await modalPrompt("Character Transfer", "Choose a character to copy from first.", "", { input: false });
      return;
    }
    if (!lastPlan?.canApply) await runPreview();
    if (!lastPlan?.canApply) {
      await modalPrompt("Character Transfer", (lastPlan?.conflicts || []).join("\n") || "This can't be copied.", "", {
        input: false,
      });
      return;
    }
    if (!(await confirmBox(
      "Apply transfer?",
      "Changes the character you have open. You can Undo in Review. Your real save changes only when you Install. The other save is not changed."
    ))) return;
    await ctx.runWrite(async () => {
      const path = await ctx.ensureWorking();
      if (!path) return;
      const res = await api("/api/hybrid", {
        body: {
          action: "apply",
          kind: "character",
          game: gameHint || ctx.state.game,
          target: path,
          donor,
          layers: selectedLayers(layerBoxes),
          user_id: ctx.getUserId(),
        },
      });
      if (!res.ok) {
        await modalPrompt("Transfer failed", res.error || "Could not apply transfer.", "", { input: false });
        return;
      }
      ctx.recordChanges(res, res.changes || ["Transfer applied"]);
      await ctx.refreshInspect(path);
      ctx.status("Transfer applied");
      await runPreview();
    });
  }

  async function runProfilePreview() {
    profileApplyBtn.disabled = true;
    lastProfilePlan = null;
    const donor = profileDonor.value.trim();
    if (!donor) {
      profilePreview.textContent = "Choose a profile to copy from.";
      syncChrome();
      return;
    }
    if (ctx.state.kind !== "profile") {
      profilePreview.textContent = "Open your account profile to use this.";
      syncChrome();
      return;
    }
    const path = await ctx.ensureWorking();
    if (!path) return;
    if (!profileMeta.length) await ensureLayers();
    try {
      const res = await api("/api/hybrid", {
        body: {
          action: "preview",
          kind: "profile",
          game: gameHint || ctx.state.game,
          target: path,
          donor,
          layers: selectedLayers(profileBoxes),
          user_id: ctx.getUserId(),
        },
      });
      lastProfilePlan = res;
      const lines = [
        res.summary || "Profile transfer preview",
        `Copy from: ${res.donor?.name || donor}`,
        `This profile: ${res.target?.name || path}`,
        "",
        ...((res.steps || []).map((s, i) => `${i + 1}. ${s.label}: ${s.from ?? "—"} → ${s.to ?? "—"}`)),
      ];
      if ((res.warnings || []).length) {
        lines.push("", "Notes:");
        for (const w of res.warnings) lines.push(`• ${w}`);
      }
      if ((res.conflicts || []).length) {
        lines.push("", "Blocked:");
        for (const c of res.conflicts) lines.push(`• ${c}`);
      }
      profilePreview.textContent = lines.join("\n");
    } catch (err) {
      profilePreview.textContent = `Preview failed: ${err?.message || err}`;
      lastProfilePlan = null;
    }
    syncChrome();
  }

  async function runProfileApply() {
    const donor = profileDonor.value.trim();
    if (!donor) {
      await modalPrompt("Profile transfer", "Choose a profile to copy from first.", "", { input: false });
      return;
    }
    if (!lastProfilePlan?.canApply) await runProfilePreview();
    if (!lastProfilePlan?.canApply) {
      await modalPrompt(
        "Profile transfer",
        (lastProfilePlan?.conflicts || []).join("\n") || "This can't be copied.",
        "",
        { input: false }
      );
      return;
    }
    if (!(await confirmBox(
      "Apply profile transfer?",
      "Changes your account profile only. Characters are not changed."
    ))) return;
    await ctx.runWrite(async () => {
      const path = await ctx.ensureWorking();
      if (!path) return;
      const res = await api("/api/hybrid", {
        body: {
          action: "apply",
          kind: "profile",
          game: gameHint || ctx.state.game,
          target: path,
          donor,
          layers: selectedLayers(profileBoxes),
          user_id: ctx.getUserId(),
        },
      });
      if (!res.ok) {
        await modalPrompt("Profile transfer failed", res.error || "Could not apply.", "", { input: false });
        return;
      }
      ctx.recordChanges(res, res.changes || ["Profile transfer applied"]);
      await ctx.refreshInspect(path);
      ctx.status("Profile transfer applied");
      await runProfilePreview();
    });
  }

  return {
    async load() {
      await ensureLayers().catch(ctx.showError);
      syncChrome();
    },
  };
};
