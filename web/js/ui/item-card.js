"use strict";

window.StudioUI = window.StudioUI || {};

/** Shared item card used as the main gear preview for every game. */
window.StudioUI.renderItemCard = function renderItemCard(item, game, options = {}) {
  const doc = options.document || document;
  const card = doc.createElement("article");
  const bl4 = game === "bl4";
  card.className = "studio-item-card" + (options.compact ? " compact" : "") + (bl4 ? " bl4-item-card" : "");
  const rarity = String(item.rarity || "");
  const tone = rarity.toLowerCase();
  const color = [
    ["legend", "#ffad46"],
    ["pearl", "#72eee8"],
    ["seraph", "#ff55d8"],
    ["epic", "#d3a0ff"],
    ["uncommon", "#8fdd6b"],
    ["rare", "#71baff"],
    ["common", "#d8e7f5"],
  ].find(([key]) => tone.includes(key));
  if (color) card.style.setProperty("--loot", color[1]);
  if (tone) card.dataset.rarity = tone.replace(/[^a-z]+/g, "");

  const add = (parent, tag, cls, value) => {
    if (value == null || value === "") return null;
    const node = doc.createElement(tag);
    if (cls) node.className = cls;
    node.textContent = value;
    parent.append(node);
    return node;
  };

  const nice = window.StudioAPI?.niceName || String;
  const partLabel = (part) => {
    if (typeof part === "string") return nice(part);
    const name = nice(part.label || part.name || "");
    if ((game==="bl3" || game==="ttwl") && part.name && name!==part.name) return name+" · "+part.name;
    if (!name) return part.id != null && part.id !== "" ? "Unknown part " + part.id : "";
    const id = part.id != null && part.id !== "" && !name.includes(String(part.id)) ? " [" + part.id + "]" : "";
    return (part.slot && part.slot !== name ? part.slot + " · " : "") + name + id;
  };

  const top = doc.createElement("div");
  top.className = "loot-top";
  add(top, "span", "loot-rarity", rarity ? (game === "bl1" ? rarity + " · estimated" : rarity) : (game === "bl1" ? "Rarity unknown" : "Gear"));
  add(top, "span", "loot-level", item.level != null && item.level !== "" ? "Level " + item.level : "");
  card.append(top);

  const kind = nice(item.type_name || item.item_type || item.type || item.kind || "Item");
  const name = String(item.legendary || item.name || "").replace(/^Lv\s+\d+\s+/i, "");
  add(card, "strong", "loot-name", name && !String(name).startsWith("@U") && !String(name).startsWith("BL") ? name : kind);
  add(card, "div", "loot-sub", [item.manufacturer, kind !== name ? kind : ""].filter(Boolean).join(" · "));

  const facts = doc.createElement("div");
  facts.className = "loot-facts";
  const extras = [
    String(item.slot || "").replace(/^slot_/, "Slot "),
    item.favorite ? "Favorite" : "",
    item.junk ? "Junk" : "",
    item.equipped_slot || "",
    item.mayhem != null ? (game === "ttwl" ? "Chaos " + item.mayhem : "Mayhem " + item.mayhem) : "",
    item.chaos != null && item.mayhem == null ? "Chaos " + item.chaos : "",
    item.tier != null ? "Tier " + item.tier : "",
    item.rerolls != null ? item.rerolls + " rerolls" : "",
    item.element || "",
  ];
  for (const label of extras.filter(Boolean)) add(facts, "span", "", label);
  if (facts.children.length) card.append(facts);

  const stats = Array.isArray(item.stats) ? item.stats : [];
  if ((bl4 || game === "bl1") && stats.length) {
    const grid = doc.createElement("div");
    grid.className = "loot-stats";
    for (const stat of stats.slice(0, options.compact ? 4 : 8)) {
      const cell = doc.createElement("div");
      cell.className = "loot-stat";
      const label = stat.label || stat.name || "";
      add(cell, "span", "loot-stat-label", game === "bl1" && label ? label + " · estimated" : label);
      add(cell, "strong", "loot-stat-value", stat.value == null ? "" : String(stat.value) + (stat.unit ? " " + stat.unit : ""));
      grid.append(cell);
    }
    card.append(grid);
  }

  if (item.red_text) add(card, "p", "loot-red", item.red_text);

  const parts = [];
  const source = Array.isArray(item.parts) ? item.parts : Array.isArray(item.parts_preview) ? item.parts_preview : [];
  for (const part of source) {
    const label = partLabel(part);
    if (label) parts.push(label);
  }
  if (Array.isArray(item.choices)) parts.push(...item.choices.filter(Boolean));
  if (parts.length) {
    const list = doc.createElement("ul");
    list.className = "loot-parts";
    const shown = options.compact ? parts.slice(0, 6) : parts;
    for (const part of shown) add(list, "li", "", part);
    if (options.compact && parts.length > shown.length) add(list, "li", "loot-parts-more", "+" + (parts.length - shown.length) + " more");
    card.append(list);
  }

  const code = item.code || item.serial || item.gear_text || "";
  if (item.deserialized && bl4) {
    const details = doc.createElement("details");
    details.className = "loot-serial";
    const summary = doc.createElement("summary");
    summary.textContent = "Part numbers";
    const pre = doc.createElement("code");
    pre.textContent = item.deserialized;
    details.append(summary, pre);
    card.append(details);
  }
  if (code) {
    const details = doc.createElement("details");
    details.className = "loot-serial";
    const summary = doc.createElement("summary");
    summary.textContent = game === "bl1" ? "WillowTree item text" : "Item code";
    const pre = doc.createElement("code");
    pre.textContent = code;
    details.append(summary, pre);
    card.append(details);
  }
  return card;
};
