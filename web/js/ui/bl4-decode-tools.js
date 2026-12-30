"use strict";

window.StudioUI = window.StudioUI || {};

/** BL4 Tools: deserializer, bulk deserializer, and named decoder. */
window.StudioUI.createBl4DecodeTools = function createBl4DecodeTools(container, ctx) {
  const { el, btn, api } = window.StudioAPI;
  const card = el("div", "", "ws-card");
  card.append(
    el("h3", "Item code reader", "ws-card-title"),
    el("p", "Paste one or more item codes. Show parts turns a code into readable text. Identify names the item, its parts and their stats.", "muted tiny")
  );

  const input = el("textarea", "", "input meta-box tall", {
    rows: 8,
    placeholder: "Paste item codes here. Borderlands 4 codes start with @U.",
    spellcheck: "false",
  });
  const status = el("p", "", "muted tiny", { role: "status" });
  const results = el("div", "", "bl4-decode-results");
  const actions = el("div", "", "ws-card-actions");

  async function run(action) {
    const text = input.value.trim();
    if (!text) {
      status.textContent = "Paste an item code first.";
      return;
    }
    status.textContent = "Working…";
    results.replaceChildren();
    const report = await api("/api/bl4/decode", { body: { action, text } });
    const items = report.items || [];
    status.textContent = items.length
      ? `${items.length} item${items.length === 1 ? "" : "s"} ready.`
      : (report.errors?.[0]?.error || report.error || "No items found in that text.");
    for (const item of items) {
      const row = el("div", "", "bl4-decode-row");
      if (window.StudioUI.renderItemCard) row.append(window.StudioUI.renderItemCard(item, "bl4"));
      const codes = el("div", "", "ws-stack");
      if (item.deserialized) {
        codes.append(el("div", "Part numbers", "panel-label"), el("code", item.deserialized, "gw-code-text mono tiny"));
      }
      if (item.code) {
        codes.append(el("div", "Item code", "panel-label"), el("code", item.code, "gw-code-text mono tiny"));
      }
      const copyRow = el("div", "", "ws-card-actions");
      if (item.deserialized) copyRow.append(btn("Copy part numbers", () => navigator.clipboard.writeText(item.deserialized), "ghost"));
      if (item.code) copyRow.append(btn("Copy item code", () => navigator.clipboard.writeText(item.code), "ghost"));
      row.append(codes, copyRow);
      results.append(row);
    }
    for (const err of report.errors || []) {
      results.append(el("p", err.error || "Could not read that code", "muted tiny"));
    }
  }

  actions.append(
    btn("Show parts", () => run("deserialize").catch(ctx.showError), "cyan"),
    btn("Show parts for all", () => run("bulk").catch(ctx.showError), "ghost"),
    btn("Identify", () => run("decode").catch(ctx.showError), "ghost"),
    btn("Turn into item code", () => run("encode").catch(ctx.showError), "ghost")
  );
  card.append(input, actions, status, results);
  container.append(card);
  return { card };
};
