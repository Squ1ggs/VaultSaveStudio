"use strict";

window.StudioUI = window.StudioUI || {};

/** TPS Fusion — donor save merge with side-by-side preview. */
window.StudioUI.createFusionPanel = function createFusionPanel(container, ctx) {
  const { el, btn, api, modalPrompt, confirmBox } = window.StudioAPI;

  container.replaceChildren();
  const card = el("div", "", "ws-card");
  card.append(
    el("h3", "Fusion", "ws-card-title"),
    el("p", "Copy skills, backpack or bank items from another Pre-Sequel character into this one. You see a preview first. The other save is never changed.", "muted tiny")
  );

  const donorPath = el("input", "", "input", { type: "text", readonly: true, placeholder: "Other character's save…" });
  const layers = el("div", "", "atlas-filters");
  const checks = {
    class_skills: el("input", "", "", { type: "checkbox", checked: true }),
    backpack: el("input", "", "", { type: "checkbox", checked: true }),
    bank: el("input", "", "", { type: "checkbox" }),
  };
  for (const [id, label] of [
    ["class_skills", "Class / skill tree"],
    ["backpack", "Backpack"],
    ["bank", "Bank"],
  ]) {
    const lab = el("label", "", "locker-check-row");
    lab.append(checks[id], document.createTextNode(label));
    layers.append(lab);
  }

  const previewHost = el("pre", "Choose the other character to see a preview.", "meta-box tall");
  const actions = el("div", "", "ws-card-actions");
  const pickBtn = btn("Choose character…", async () => {
    const picked = await api("/api/dialog/open", {
      body: { title: "Choose another Pre-Sequel character", patterns: [["Pre-Sequel save", "*.sav"], ["All", "*.*"]] },
    });
    if (!picked.path) return;
    donorPath.value = picked.path;
    await runPreview();
  }, "ghost");
  const previewBtn = btn("Refresh preview", () => runPreview().catch(ctx.showError), "ghost");
  const applyBtn = btn("Apply Fusion", () => runApply().catch(ctx.showError), "cyan", { disabled: true });
  actions.append(pickBtn, previewBtn, applyBtn);

  const donorLab = el("label", "Copy from");
  donorLab.append(donorPath);
  card.append(donorLab, layers, actions, previewHost);
  container.append(card);

  let lastPreview = null;

  function selectedLayers() {
    return Object.entries(checks).filter(([, box]) => box.checked).map(([id]) => id);
  }

  async function runPreview() {
    applyBtn.disabled = true;
    lastPreview = null;
    const target = ctx.state.working || ctx.state.selected?.path;
    if (!target || !donorPath.value) {
      previewHost.textContent = "Open a Pre-Sequel character, then choose the other character.";
      return;
    }
    const res = await api("/api/tps/fusion", {
      body: { action: "preview", target, donor: donorPath.value, layers: selectedLayers() },
    });
    if (!res.ok) {
      previewHost.textContent = res.error || "Preview failed";
      return;
    }
    lastPreview = res;
    applyBtn.disabled = !res.canApply || !ctx.state.ready;
    const lines = [
      `This character: ${res.target?.name || "?"} (Lv ${res.target?.level ?? "—"}) · backpack ${res.target?.backpack ?? 0}`,
      `Copy from: ${res.donor?.name || "?"} (Lv ${res.donor?.level ?? "—"}) · backpack ${res.donor?.backpack ?? 0}`,
      `Copying: ${(res.layers || []).join(", ")}`,
      `Would add: ${res.itemCounts?.backpackAdd || 0} backpack · ${res.itemCounts?.bankAdd || 0} bank`,
    ];
    if (res.conflicts?.length) lines.push("", "Conflicts:", ...res.conflicts.map((c) => `• ${c}`));
    if (res.classDelta) {
      lines.push("", `Class: ${res.classDelta.from} → ${res.classDelta.to}`);
    }
    if (res.skillDelta?.length) {
      lines.push("", "Skill changes:");
      for (const row of res.skillDelta.slice(0, 30)) {
        const kind = row.kind && row.kind !== "rank" ? ` [${row.kind}]` : "";
        const tree = row.tree ? ` (${row.tree})` : "";
        lines.push(`• ${row.name || row.asset}${tree}${kind}: ${row.from} → ${row.to}`);
      }
      if (res.skillDelta.length > 30) lines.push(`• … ${res.skillDelta.length - 30} more`);
    }
    previewHost.textContent = lines.join("\n");
  }

  async function runApply() {
    if (!lastPreview?.canApply) return;
    if (!(await confirmBox(
      "Apply Fusion?",
      `Copy ${(lastPreview.layers || []).join(", ")} from the other character into this one? You can Undo in Review.`
    ))) return;
    const working = await ctx.ensureWorking();
    if (!working) return;
    const res = await api("/api/tps/fusion", {
      body: { action: "apply", target: working, donor: donorPath.value, layers: selectedLayers() },
    });
    if (!res.ok) {
      await modalPrompt("Fusion", res.error || "Fusion failed.", "", { input: false });
      return;
    }
    ctx.recordChanges(res, res.changes || ["Fusion applied"]);
    await ctx.refreshInspect(working);
    await runPreview();
    ctx.status("Fusion applied");
  }

  return {
    load() {
      applyBtn.disabled = !lastPreview?.canApply || !ctx.state.ready;
    },
  };
};
