"use strict";

window.StudioUI = window.StudioUI || {};

/** Platform Playbooks — detect container type and guide supported convert paths. */
window.StudioUI.createPlatformPlaybooks = function createPlatformPlaybooks(container, ctx) {
  const { el, btn, api, modalPrompt } = window.StudioAPI;

  container.replaceChildren();
  const card = el("div", "", "ws-card");
  card.append(
    el("h3", "Check a save file", "ws-card-title"),
    el("p", "See whether Studio can open or convert a save, and what to do next. PC, PlayStation and Xbox 360 saves are recognised. Locked PlayStation Vita and PlayStation 4 saves can't be opened.", "muted tiny")
  );

  const pathInput = el("input", "", "input", { type: "text", readonly: true, placeholder: "Choose a save file…" });
  const status = el("p", "", "muted tiny", { role: "status" });
  const steps = el("ol", "", "playbook-steps");
  const notes = el("ul", "", "playbook-notes");
  const actions = el("div", "", "ws-card-actions");
  const pickBtn = btn("Choose file…", async () => {
    const picked = await api("/api/dialog/open", {
      body: { title: "Choose a save to check", patterns: [["Saves", "*.sav;*.bin;*.pfd;*.sfo"], ["All", "*.*"]] },
    });
    if (!picked.path) return;
    pathInput.value = picked.path;
    await inspect(picked.path);
  }, "ghost");
  const currentBtn = btn("Check the open save", async () => {
    const path = ctx.state.selected?.path || ctx.state.source || ctx.state.working;
    if (!path) {
      await modalPrompt("Check a save file", "Open or select a save first.", "", { input: false });
      return;
    }
    pathInput.value = path;
    await inspect(path);
  }, "cyan");
  actions.append(pickBtn, currentBtn);

  const pathLab = el("label", "File");
  pathLab.append(pathInput);
  card.append(pathLab, actions, status, el("h4", "What to do", "ws-card-title"), steps, el("h4", "Good to know", "ws-card-title"), notes);
  container.append(card);

  async function inspect(path) {
    status.textContent = "Checking the file…";
    steps.replaceChildren();
    notes.replaceChildren();
    const res = await api("/api/playbooks", { body: { path } });
    if (!res.ok) {
      status.textContent = res.error || "That file could not be checked.";
      return;
    }
    status.textContent = `${res.filename} · ${Number(res.size || 0).toLocaleString()} bytes`
      + (res.canOpen ? " · Studio can open this" : " · Studio can't open this")
      + (res.canConvert ? " · can be converted" : "");
    for (const step of res.steps || []) {
      const li = el("li", "");
      li.append(el("strong", step.title || "Step"), document.createTextNode(` — ${step.detail || ""}`));
      steps.append(li);
    }
    for (const note of res.notes || []) notes.append(el("li", note));
    if (res.games?.length) notes.append(el("li", `Works with: ${res.games.map((id) => window.StudioAPI.GAMES_META[id]?.name || id).join(", ")}`));
  }

  return {
    inspectCurrent: async () => {
      const path = ctx.state.selected?.path || ctx.state.source || ctx.state.working;
      if (path) {
        pathInput.value = path;
        await inspect(path);
      }
    },
  };
};
