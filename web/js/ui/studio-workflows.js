"use strict";

window.StudioUI = window.StudioUI || {};

/** Shared Studio tab: Character Transfer + XP Runs with one guided lead. */
window.StudioUI.mountStudioWorkflows = function mountStudioWorkflows(container, ctx, options = {}) {
  const { el } = window.StudioAPI;
  container.replaceChildren();

  const lead = el("div", "", "ws-card studio-workflows-lead");
  lead.append(
    el("h3", "Transfers and XP runs", "ws-card-title"),
    el(
      "p",
      "Character Transfer copies parts of another character from the same game. XP Runs gets missions or levels ready. Preview first, then Apply. You can Undo before Install.",
      "muted tiny"
    )
  );

  const hybridHost = el("div", "", "studio-workflow-slot");
  const xpHost = el("div", "", "studio-workflow-slot");
  container.append(lead, hybridHost, xpHost);

  const hybrid =
    options.hybrid === false
      ? null
      : window.StudioUI.createHybridBuilder(hybridHost, ctx, options);
  const xp =
    options.xp === false
      ? null
      : window.StudioUI.createXpRuns(xpHost, ctx, options);

  return {
    async load() {
      if (hybrid?.load) await hybrid.load();
      if (xp?.load) await xp.load();
    },
  };
};
