"use strict";

window.bindBl1GearPreview = function ({ api, dialog, form, host, getValues, kind, edition, compare, fieldLabels=[] }) {
  const status = host.querySelector("[role=status]");
  const card = host.querySelector("#bl1GearPreviewCard");
  const lifecycle = new AbortController();
  let timer;
  let request = 0;
  let baseline;


  function element(tag, text = "", className = "") {
    const node = document.createElement(tag);
    node.textContent = text;
    node.className = className;
    return node;
  }

  const format = (value, digits) => value.toLocaleString(undefined, { maximumFractionDigits: digits });
  const signed = (value, digits) => `${value > 0 ? "+" : ""}${format(value, digits)}`;

  const tiers=["Common","Uncommon","Rare","Epic","Legendary","Pearlescent"];
  function paint(tier){
    card.classList.remove("bl1-colour",...tiers.map(window.StudioAPI.rarityTone));
    if(tier)card.classList.add("bl1-colour",window.StudioAPI.rarityTone(tier));
  }

  let sketch, previewTier="";
  function render(model) {
    const open = card.querySelector("details")?.open || false;
    paint(null); card.replaceChildren();
    if (!model.has_type) {
      status.textContent = `Choose a ${kind} to see its stats.`;
      return;
    }
    const description={Type:model.type,Maker:model.manufacturer,Title:model.name,
      ...Object.fromEntries(getValues().map((value,i)=>[fieldLabels[i] || "Part "+i,value]))};
    paint(model.rarity);
    const parts = Object.values(description).filter((value, index, all) => value && all.indexOf(value) === index);
    if (window.StudioUI?.renderItemCard) {
      const itemCard = window.StudioUI.renderItemCard({
        name: model.name || model.type,
        rarity: model.rarity,
        level: model.level,
        manufacturer: model.manufacturer,
        type_name: model.type,
        parts: parts.map((name) => ({ name })),
      }, "bl1");
      itemCard.classList.add("bl1-live-card");
      card.append(itemCard);
    } else if (model.rarity) {
      card.append(element("strong", model.rarity + " · estimated", "bl1-tier"));
    }
    if (!model.rarity && kind === "weapon") {
      const picker=element("select","","input");
      picker.setAttribute("aria-label","Preview rarity colour");
      picker.add(new Option("Unknown rarity · preview colour only",""));
      for(const tier of tiers)picker.add(new Option(tier,tier));
      picker.value=previewTier; paint(previewTier);
      picker.oninput=e=>e.stopPropagation();
      picker.onchange=e=>{e.stopPropagation();previewTier=picker.value;paint(previewTier);};
      card.append(picker);
    }
    card.append(element("p","Live estimated stats from the selected parts.","muted tiny"));
    const context = [edition === "classic" ? "Classic" : "GOTY Enhanced", model.manufacturer, model.type, model.level == null ? "" : `Gear level ${model.level}`].filter(Boolean);
    if (context.length) card.append(element("p", context.join(" · "), "muted tiny gear-preview-context"));
    const unresolved = model.stats.some((stat) => stat.value == null);
    if (model.unknown.length) {
      status.textContent = `Some stats are missing. Nothing known about ${model.unknown.join(", ")}.`;
    } else if (!model.stats.length && !model.sources.length) {
      status.textContent = "No stats are available for these parts.";
    } else {
      status.textContent = unresolved && model.level == null
        ? "Set a gear level to compare level-scaled stats."
        : unresolved ? "Some effects need the game to calculate a value." : "Estimates from the selected parts.";
    }

    if (model.stats.length) {
      const stats = element("dl", "", "gear-preview-stats");
      for (const stat of model.stats) {
        const row = element("div", "", "gear-preview-stat");
        const label = element("dt", stat.label);
        const amount=stat.value;
        const reading = element("dd", amount == null ? "—" : format(amount, stat.digits));
        if (stat.unit && amount != null) reading.append(element("span", stat.unit, "muted tiny"));
        const saved = baseline?.stats.find((other) => other.id === stat.id);
        const original = saved?.value;
        if (original != null && amount != null && original !== amount) {
          const delta = element("small", signed(amount - original, stat.digits), "gear-preview-delta");
          delta.title = `Saved value ${format(original, stat.digits)}`;
          delta.setAttribute("aria-label", `Change from saved value ${delta.textContent}`);
          reading.append(delta);
        }
        row.append(label, reading);
        stats.append(row);
      }
      card.append(stats);
    }
    if (model.sources.length) {
      const list = element("details", "", "gear-part-effects");
      list.open = open;
      list.append(element("summary", "Part effects"));
      for (const part of model.sources) {
        const group = element("div", "", "gear-part-effect");
        group.append(element("strong", `${part.slot} · ${part.name}`));
        for (const effect of part.effects) {
          const row = element("div", "", "gear-part-effect-row");
          const value = effect.value == null ? "Game-calculated" : effect.operator === "Scale"
            ? `${signed(effect.value * 100, 2)}%` : signed(effect.value, 2);
          row.append(element("span", `${effect.name}${effect.zoom ? " (aiming)" : ""}`), element("span", value));
          group.append(row);
        }
        list.append(group);
      }
      card.append(list);
    }
  }

  function fetchPreview(values) {
    return api("/api/bl1/gear_preview", { body: { edition, kind, values } });
  }

  const initial = getValues();
  const first = fetchPreview(initial).catch(() => null);
  async function refresh(isInitial = false) {
    const current = ++request;
    try {
      const loaded = await Promise.all([first, isInitial ? first : fetchPreview(getValues())]);
      if (!dialog.open || current !== request || lifecycle.signal.aborted) return;
      baseline = compare ? loaded[0] : null;
      if (!loaded[1]?.ok) throw new Error("Gear estimates are unavailable.");
      render(loaded[1]);
    } catch (error) {
      if (current !== request || lifecycle.signal.aborted || !dialog.open) return;
      paint(null); card.replaceChildren();
      status.textContent = error.message;
    }
  }

  function schedule() {
    request++;
    clearTimeout(timer);
    timer = setTimeout(refresh, 160);
  }

  paint(null); card.replaceChildren();
  status.textContent = "Reading gear stats…";
  form.addEventListener("input", schedule, { signal: lifecycle.signal });
  form.addEventListener("change", schedule, { signal: lifecycle.signal });
  dialog.addEventListener("close", () => {
    clearTimeout(timer);
    paint(null); lifecycle.abort();
  }, { once: true });
  refresh(true);
};

