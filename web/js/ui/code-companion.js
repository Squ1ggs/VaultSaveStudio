"use strict";

window.StudioUI = window.StudioUI || {};

/**
 * Code Companion — paste/build/export codes without opening a character save.
 * Product decision: thin local companion that feeds Vault Shelf only.
 */
window.StudioUI.createCodeCompanion = function createCodeCompanion(container, ctx, game) {
  const { el, btn, api, modalPrompt } = window.StudioAPI;
  const activeGame = game === "ttwl" ? "ttwl" : "bl3";

  container.replaceChildren();
  const card = el("div", "", "ws-card");
  card.append(
    el("h3", "Item code checker", "ws-card-title"),
    el("p", "Check item codes without opening a character. Codes that work can be saved to My shelf.", "muted tiny")
  );

  const gameSelect = el("select", "", "input");
  gameSelect.add(new Option("Borderlands 3", "bl3"));
  gameSelect.add(new Option("Wonderlands", "ttwl"));
  gameSelect.value = activeGame;

  const paste = el("textarea", "", "input meta-box tall", {
    rows: 8,
    placeholder: "One BL3(…) or WL(…) code per line…",
  });
  const status = el("p", "", "muted tiny", { role: "status" });
  const preview = el("ul", "", "companion-preview");
  const actions = el("div", "", "ws-card-actions");
  const validateBtn = btn("Check codes", () => validate().catch(ctx.showError), "ghost");
  const pinBtn = btn("Save working codes to My shelf", () => pin().catch(ctx.showError), "cyan");
  actions.append(validateBtn, pinBtn);

  const gameLab = el("label", "Game");
  gameLab.append(gameSelect);
  const pasteLab = el("label", "Codes");
  pasteLab.append(paste);
  card.append(gameLab, pasteLab, actions, status, preview);
  container.append(card);

  let lastValid = [];

  function lines() {
    return paste.value.split(/\r?\n/).map((line) => line.trim()).filter((line) => line && !line.startsWith("#"));
  }

  async function validate() {
    preview.replaceChildren();
    lastValid = [];
    const codes = lines();
    if (!codes.length) {
      status.textContent = "Paste at least one code.";
      return;
    }
    status.textContent = `Checking ${codes.length} code(s)…`;
    const gameId = gameSelect.value;
    for (const code of codes.slice(0, 200)) {
      const res = await api("/api/companion", { body: { action: "normalize", game: gameId, code } });
      const li = el("li", "");
      if (res.valid) {
        lastValid.push(res.code);
        li.append(el("strong", "ok"), document.createTextNode(` — ${res.name || res.code}`));
      } else {
        li.append(el("strong", "bad"), document.createTextNode(` — ${res.error || code}`));
      }
      preview.append(li);
    }
    status.textContent = `${lastValid.length} working · ${codes.length - lastValid.length} skipped`;
  }

  async function pin() {
    if (!lastValid.length) await validate();
    if (!lastValid.length) {
      await modalPrompt("Item code checker", "There are no working codes to save yet.", "", { input: false });
      return;
    }
    const res = await api("/api/companion", {
      body: {
        action: "pin",
        game: gameSelect.value,
        codes: lastValid,
        collection_name: "Item code checker",
        provenance: "paste",
      },
    });
    status.textContent = `Saved ${res.pinned} to “${res.collectionName}”. ${res.skipped} skipped.`;
    ctx.status?.(`Saved ${res.pinned} item code(s) to My shelf`);
  }

  return { validate, pin };
};
