"use strict";

window.StudioUI = window.StudioUI || {};

/** Provenance Guard — obtainable / modded verdicts with staged closest repair. */
const VERDICT_LABELS = { obtainable: "Looks normal", "npc-ok": "Unusual", modded: "Modded", unreadable: "Can't be read" };
window.StudioUI.verdictLabel = (verdict) => VERDICT_LABELS[verdict] || "Not checked";

window.StudioUI.createProvenanceGuard = function createProvenanceGuard(ctx, game) {
  const { el, btn, api, modalPrompt, confirmBox } = window.StudioAPI;

  function verdictClass(verdict) {
    return {
      obtainable: "guard-ok",
      "npc-ok": "guard-npc",
      modded: "guard-mod",
      unreadable: "guard-bad",
    }[verdict] || "";
  }

  const verdictLabel = window.StudioUI.verdictLabel;

  function renderReport(host, report, { onRepair } = {}) {
    host.replaceChildren();
    if (!report) {
      host.append(el("p", "Select an item to check its code.", "muted tiny"));
      return;
    }
    const card = el("div", "", `ws-card guard-card ${verdictClass(report.verdict)}`);
    const head = el("div", "", "ws-card-head");
    head.append(
      el("h4", report.meta?.name || "Item", "ws-card-title"),
      el("span", verdictLabel(report.verdict), `guard-pill ${verdictClass(report.verdict)}`)
    );
    card.append(head, el("p", report.summary, "muted tiny"));

    if (report.meta) {
      const metaBits = [
        report.meta.level != null && `Lv ${report.meta.level}`,
        report.meta.mayhem != null && `Mayhem ${report.meta.mayhem}`,
        report.meta.chaos != null && `Chaos ${report.meta.chaos}`,
        `${report.meta.partCount || 0} parts`,
        `${report.meta.genericCount || 0} bonus effects`,
      ].filter(Boolean);
      if (metaBits.length) card.append(el("p", metaBits.join(" · "), "tiny"));
    }

    if (report.issues?.length) {
      const list = el("ul", "", "guard-issues");
      for (const issue of report.issues) {
        list.append(el("li", issue.message));
      }
      card.append(list);
    }

    if (report.canRepair && onRepair) {
      const actions = el("div", "", "ws-card-actions");
      actions.append(btn("Suggest a fix…", () => onRepair(report), "cyan"));
      card.append(actions);
    }
    host.append(card);
  }

  async function inspectCode(code) {
    if (!code) return null;
    return api("/api/provenance", { body: { action: "inspect", game, code } });
  }

  async function proposeRepair(code) {
    return api("/api/provenance", { body: { action: "repair", game, code } });
  }

  async function scanItems(items) {
    return api("/api/provenance", { body: { action: "bag", game, items } });
  }

  async function stageRepair(item, bag) {
    const code = item.code || item.serial;
    if (!code) return;
    const proposal = await proposeRepair(code);
    if (!proposal.ok) {
      await modalPrompt("No fix available", proposal.error || "Studio couldn't find a fix for this item.", "", { input: false });
      return;
    }
    const changeLines = (proposal.changes || []).map((line) => `• ${line}`).join("\n") || "• Clean up the item code";
    const after = verdictLabel(proposal.after?.verdict);
    if (!(await confirmBox(
      "Apply this fix?",
      `${proposal.meta?.name || "Item"} · ${verdictLabel(proposal.verdict)}\n\nWhat will change:\n${changeLines}\n\nAfter the fix: ${after}\n\nYou can Undo in Review.`
    ))) return;

    const res = await ctx.applyItems({
      bag: bag || item.bag || ctx.state.bag || "backpack",
      replace_index: item.index,
      code: proposal.repairedCode,
    });
    if (res?.ok) {
      ctx.pushStage?.(`Fixed ${proposal.meta?.name || "item"}`);
      ctx.status(`Item fixed · ${after}`);
    }
    return proposal;
  }

  function mountInspector(host, item, { bag } = {}) {
    host.replaceChildren(el("p", "Checking item…", "muted tiny"));
    const code = item?.code || item?.serial;
    if (!code) {
      host.replaceChildren(el("p", "This item has no code to check.", "muted tiny"));
      return Promise.resolve(null);
    }
    return inspectCode(code).then((report) => {
      renderReport(host, report, {
        onRepair: async () => {
          const proposal = await stageRepair(item, bag);
          if (proposal?.repairedCode) {
            await mountInspector(host, { ...item, code: proposal.repairedCode, serial: proposal.repairedCode }, { bag });
          }
        },
      });
      return report;
    }).catch((error) => {
      host.replaceChildren(el("p", error.message || String(error), "muted tiny"));
      return null;
    });
  }

  function mountBatch(host, items) {
    host.replaceChildren(el("p", "Checking bag…", "muted tiny"));
    return scanItems(items).then((report) => {
      host.replaceChildren();
      const tallies = report.tallies || {};
      const card = el("div", "", "ws-card");
      card.append(
        el("h3", "Bag check", "ws-card-title"),
        el("p", [
          `${tallies.obtainable || 0} look normal`,
          `${tallies["npc-ok"] || 0} unusual`,
          `${tallies.modded || 0} modded`,
          `${tallies.unreadable || 0} unreadable`,
        ].join(" · "), "muted tiny")
      );
      const list = el("div", "", "locker-rows");
      for (const row of report.items || []) {
        if (row.verdict === "obtainable") continue;
        const line = el("div", "", `ws-card guard-mini ${verdictClass(row.verdict)}`);
        line.append(
          el("strong", row.name || `Item #${row.index}`),
          el("span", verdictLabel(row.verdict), `guard-pill ${verdictClass(row.verdict)}`),
          el("p", row.summary, "muted tiny")
        );
        if (row.canRepair) {
          line.append(btn("Fix…", () => {
            const item = items.find((it) => it.index === row.index) || row;
            return stageRepair({ ...item, code: row.code }, row.bag);
          }, "ghost"));
        }
        list.append(line);
      }
      if (!list.childElementCount) {
        list.append(el("p", "No modded or unreadable items in this bag.", "muted tiny"));
      }
      host.append(card, list);
      return report;
    }).catch((error) => {
      host.replaceChildren(el("p", error.message || String(error), "muted tiny"));
      return null;
    });
  }

  return { inspectCode, proposeRepair, scanItems, stageRepair, mountInspector, mountBatch, renderReport };
};
