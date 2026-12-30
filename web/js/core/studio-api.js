"use strict";

window.StudioAPI = (() => {
  const GAMES_META = {
    bl1: { short: "BL1", name: "Borderlands", subtitle: "Classic & GOTY Enhanced", accent: "bl1" },
    bl2: { short: "BL2", name: "Borderlands 2", subtitle: "Overpower 10 · 6 Vault Hunters", accent: "bl2" },
    aodk: { short: "AODK", name: "Assault on Dragon Keep", subtitle: "Standalone adventure · Level 35", accent: "bl2" },
    tps: { short: "TPS", name: "The Pre-Sequel", subtitle: "Elpis · Oz Kits · Lasers", accent: "tps" },
    bl3: { short: "BL3", name: "Borderlands 3", subtitle: "Mayhem · Guardian Rank · Vault Cards", accent: "bl3" },
    ttwl: { short: "WL", name: "Wonderlands", subtitle: "Chaos 100 · Hero & Myth Rank", accent: "ttwl" },
    bl4: { short: "BL4", name: "Borderlands 4", subtitle: "Vault Hunter · Gear · Profile", accent: "bl4" },
  };

  /** Turn a leftover game ID (WT_Bandit_Launcher) into words. Names with spaces are left alone. */
  function niceName(value) {
    const text = String(value ?? "");
    if (!/^\w+(\.\w+)*$/.test(text) || /^[\d.]+$/.test(text)) return text;
    const words = text.split(".").pop()
      .replace(/^(WeaponType|WT|ItemType|IT|ItemGrade|Unlockable|Char|GPart|M|MA|GD)_/i, "")
      .replace(/_(FT|Z|0\d)(?=_|$)/g, "")
      .replace(/_?(OneWay|1way)(?=_|$)/i, " (one way)")
      .replace(/_+/g, " ")
      .replace(/([a-z])([A-Z])/g, "$1 $2")
      .trim();
    return words || text;
  }

  const GEAR_TIERS = ["Regular", "Chaotic", "Volatile", "Primordial", "Ascended"];

  const HERO_STATS = {
    strength: "Strength",
    dexterity: "Dexterity",
    intelligence: "Intelligence",
    wisdom: "Wisdom",
    constitution: "Constitution",
    luck: "Attunement",
  };

  const PRESET_DEFS = {
    max_money: ["Max money", { max_money: true }],
    max_premium: ["Max currency", { max_eridium: true, max_moonstone: true }],
    max_skills: ["Max skill points", { max_skill_points: true }],
    max_backpack: ["Max backpack / SDU", { max_backpack: true, unlock_sdu: true }],
    unlock_mayhem: ["Unlock Mayhem 10", { unlock_mayhem: true }],
    unlock_tvhm: ["Unlock TVHM / PT2", { unlock_tvhm: true }],
    items_to_level: ["Match ALL item levels to character", { items_to_level: true }],
    dedupe_backpack: ["Remove duplicate backpack items", { dedupe_items: true, bag: "backpack" }],
    duplicate_backpack: ["Duplicate everything in the backpack", { duplicate_bag: true, bag: "backpack" }],
    randomize_guid: ["Give this save a new ID", { randomize_guid: true }],
    max_ammo_bl4: ["Refill ammo and repkits", { max_ammo_bl4: true }],
    max_sdu_bl4: ["Max all SDUs", { max_sdu_bl4: true }],
    unlock_specialization_bl4: ["Max specialization", { unlock_specialization_bl4: true }],
    unlock_postgame_bl4: ["Unlock postgame tiers", { unlock_postgame_bl4: true }],
    max_ammo_sdus_bl3: ["Max ammo SDUs", { max_ammo_sdus_bl3: true }],
    refill_ammo_bl3: ["Refill ammo", { refill_ammo_bl3: true }],
    unlock_slots_bl3: ["Unlock equipment slots", { unlock_slots_bl3: true }],
    unlock_tvhm_bl3: ["Unlock True Vault Hunter Mode", { unlock_tvhm: true }],
    unlock_uvhm_bl2: ["Unlock Ultimate Vault Hunter Mode", { unlock_uvhm_bl2: true }],
    unlock_slots_bl2: ["Unlock weapon slots", { unlock_slots_bl2: true }],
    max_ammo_bl2: ["Max ammo SDUs and refill", { max_ammo_bl2: true }],
    refill_ammo_bl2: ["Refill ammo", { refill_ammo_bl2: true }],
    max_bank_bl2: ["Max bank SDUs", { max_bank_bl2: true }],
    unlock_uvhm_tps: ["Unlock Ultimate Vault Hunter Mode", { unlock_uvhm_tps: true }],
    unlock_slots_tps: ["Unlock weapon slots", { unlock_slots_tps: true }],
    max_ammo_tps: ["Max ammo SDUs and refill", { max_ammo_tps: true }],
    refill_ammo_tps: ["Refill ammo", { refill_ammo_tps: true }],
    max_bank_tps: ["Max bank SDUs", { max_bank_tps: true }],
    unlock_pt2_bl1: ["Unlock Playthrough 2", { unlock_pt2: true }],
    unlock_slots_bl1: ["Unlock four weapon slots", { unlock_slots_bl1: true }],
    unlock_chaos_ttwl: ["Unlock Chaos 100", { unlock_chaos_ttwl: true }],
    unlock_slots_ttwl: ["Unlock equipment slots", { unlock_slots_ttwl: true }],
    unlock_feat_ttwl: ["Unlock class feat", { unlock_feat_ttwl: true }],
    unlock_multiclass_ttwl: ["Unlock multiclass and respec", { unlock_multiclass_ttwl: true }],
    max_ammo_ttwl: ["Max ammo SDUs and refill", { max_ammo_ttwl: true }],
  };

  function characterPreset(game,key) {
    if (key==="unlock_tvhm") return [game==="aodk" ? "Unlock True Vault Hunter Mode" : "Unlock True Vault Hunter Mode",{unlock_tvhm:true}];
    if (key==="max_premium") {
      if (game==="tps") return ["Max Moonstones",{max_moonstone:true}];
      return [game==="ttwl"?"Max Moon Orbs":"Max Eridium",{max_eridium:true}];
    }
    if (key==="dedupe_backpack") return ["Review backpack duplicates…",{dedupe_items:true,bag:"backpack"}];
    if (key==="max_backpack") return ["Max backpack",{max_backpack:true}];
    if (key==="items_to_level" && ["bl3","ttwl"].includes(game))
      return ["Match backpack levels to character",{items_to_level:true}];
    return PRESET_DEFS[key];
  }

  async function api(path, opts = {}) {
    const res = await fetch(path, {
      method: opts.method || (opts.body ? "POST" : "GET"),
      headers: opts.body ? { "Content-Type": "application/json" } : undefined,
      body: opts.body ? JSON.stringify(opts.body) : undefined,
    });
    const data = await res.json().catch(() => { throw new Error("Studio could not read the response. Reopen the working copy to check your changes."); });
    if (!res.ok) throw new Error(data.error || "Studio could not complete the request (" + res.status + ").");
    return data;
  }

  function escapeHtml(s) {
    return String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function el(tag, text = "", className = "", attrs = null) {
    const node = document.createElement(tag);
    if (text !== "" && text !== null && text !== undefined) node.textContent = String(text);
    if (className) node.className = className;
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v === undefined || v === null) continue;
        if (k in node && k !== "list" && k !== "for") node[k] = v;
        else node.setAttribute(k, String(v));
      }
    }
    return node;
  }

  function btn(text, onClick, variant = "ghost", attrs = null) {
    const node = el("button", text, `btn ${variant}`, { type: "button", ...(attrs || {}) });
    if (onClick) node.addEventListener("click", onClick);
    return node;
  }

  function formatNum(value) {
    if (value === null || value === undefined || value === "") return "—";
    const num = Number(value);
    return Number.isFinite(num) ? num.toLocaleString() : String(value);
  }

  function bagLabel(bag) {
    const map = {
      backpack: "Backpack",
      equipped: "Equipped",
      bank: "Bank",
      stash: "Claptrap Stash",
      lost_loot: "Lost Loot",
      wall: "Room Gun Rack",
      gun_rack: "Room Gun Rack",
      dlc_backpack: "DLC Backpack",
      bank_inventory_list: "Bank",
      lost_loot_inventory_list: "Lost Loot",
      inventory_items: "Backpack",
    };
    return map[bag] || String(bag || "backpack").replace(/_/g, " ");
  }

  function normalizeBag(bag) {
    const b = String(bag || "backpack");
    if (b === "bank_inventory_list") return "bank";
    if (b === "lost_loot_inventory_list") return "lost_loot";
    if (b === "inventory_items") return "backpack";
    return b;
  }

  function rarityTone(rarity) {
    const r = String(rarity || "").toLowerCase();
    if (r.includes("black")) return "rar-black";
    if (r.includes("pearl") || r.includes("cyan")) return "rar-pearl";
    if (r.includes("seraph") || r.includes("effervescent") || r.includes("rainbow")) return "rar-seraph";
    if (r.includes("legend") || r.includes("orange")) return "rar-legendary";
    if (r.includes("epic") || r.includes("purple") || r.includes("e-tech") || r.includes("magenta")) return "rar-epic";
    if (r.includes("rare") || r.includes("blue") || r.includes("unique")) return "rar-rare";
    if (r.includes("uncommon") || r.includes("green")) return "rar-uncommon";
    return "rar-common";
  }

  function numberField(field) {
    return fieldControl(field);
  }

  function fieldControl(field) {
    const label = document.createElement("label");
    label.textContent = field.label;
    const kind = field.type || "number";
    if (kind === "select") {
      const select = document.createElement("select");
      select.className = "input";
      select.name = field.id;
      for (const option of field.options || []) {
        const value = typeof option === "object" ? option.value : option;
        const text = typeof option === "object" ? option.label : option;
        select.add(new Option(text, value));
      }
      select.value = field.value ?? "";
      select.dataset.original = select.value;
      label.append(select);
      return label;
    }
    const input = document.createElement("input");
    if (kind === "checkbox") {
      Object.assign(input, { type: "checkbox", name: field.id, checked: !!field.value });
      input.dataset.original = input.checked ? "1" : "0";
      label.classList.add("check-row");
      label.append(input);
      return label;
    }
    Object.assign(input, {
      className: "input",
      type: kind === "text" ? "text" : "number",
      value: field.value ?? "",
      name: field.id,
    });
    if (kind === "text") {
      input.maxLength = field.maxlength || 180;
    } else {
      Object.assign(input, {
        min: field.min ?? 0,
        max: field.max ?? 2147483647,
        step: field.step ?? 1,
        required: true,
      });
    }
    input.dataset.original = input.value;
    label.append(input);
    return label;
  }

  function renderGroupedFields(host, fields, defaultGrid = host) {
    const open = new Set([...host.querySelectorAll("details[open]")].map((s) => s.firstChild?.textContent));
    host.replaceChildren();
    const groups = new Map();
    for (const field of fields || []) {
      if (field.group && !groups.has(field.group)) {
        const section = document.createElement("details");
        section.className = "profile-options";
        section.open = open.has(field.group) || groups.size === 0;
        const summary = document.createElement("summary");
        summary.textContent = field.group;
        const grid = document.createElement("div");
        grid.className = "form-grid";
        section.append(summary, grid);
        host.append(section);
        groups.set(field.group, grid);
      }
      (groups.get(field.group) || defaultGrid).append(fieldControl(field));
    }
  }

  function modalPrompt(title, body, initial = "", { input = true, multiline = false, options = null } = {}) {
    return new Promise((resolve) => {
      const modal = document.getElementById("modal");
      const inp = document.getElementById("modalInput");
      const sel = document.getElementById("modalSelect");
      document.getElementById("modalTitle").textContent = title;
      document.getElementById("modalBody").textContent = body;
      modal.setAttribute("aria-labelledby", "modalTitle");
      modal.setAttribute("aria-describedby", "modalBody");
      const useSelect = Array.isArray(options);
      inp.classList.toggle("hidden", !input || useSelect);
      sel.classList.toggle("hidden", !useSelect);
      if (useSelect) {
        sel.replaceChildren(...options.map((opt) =>
          typeof opt === "object" ? new Option(opt.label, opt.value) : new Option(opt, opt)
        ));
        sel.value = initial || sel.options[0]?.value || "";
      } else {
        inp.value = initial;
        inp.rows = multiline ? 7 : 2;
      }
      inp.setAttribute("aria-label", title);
      modal.classList.remove("hidden");
      modal.showModal();
      if (useSelect) sel.focus();
      else if (input) inp.focus();
      else document.getElementById("modalCancel").focus();

      const onKey = (event) => {
        if(document.getElementById("licences")?.open)return;
        if (event.key === "Escape") {
          event.preventDefault();
          done(null);
        }
      };

      const done = (val) => {
        modal.close();
        modal.classList.add("hidden");
        document.getElementById("modalOk").onclick = null;
        document.getElementById("modalCancel").onclick = null;
        document.removeEventListener("keydown", onKey);
        resolve(val);
      };
      document.addEventListener("keydown", onKey);
      document.getElementById("modalOk").onclick = () => done(useSelect ? sel.value : input ? inp.value : true);
      document.getElementById("modalCancel").onclick = () => done(null);
    });
  }

  async function confirmBox(title, body) {
    return !!(await modalPrompt(title, body, "", { input: false }));
  }

  function buildWorkspaceFrame(root, { gameId, title, badge, tabs, defaultTab, onTabChange }) {
    root.replaceChildren();
    const wrap = el("div", "", `ws-root ws-${gameId}`);
    const header = el("div", "", "ws-header");
    const titleBlock = el("div", "", "ws-title-block");
    const titleRow = el("div", "", "ws-title-row");
    const h2 = el("h2", title, "ws-title");
    const pill = el("span", badge || "", "ws-pill");
    const sub = el("p", "Select a save from the Save Library to begin editing.", "ws-sub muted tiny");
    titleRow.append(h2, pill);
    titleBlock.append(titleRow, sub);

    const flow = el("ol", "", "ws-flow", { "aria-label": "Editing flow" });
    for (const [n, label] of [
      ["1", "Open"],
      ["2", "Edit"],
      ["3", "Review"],
      ["4", "Install"],
    ]) {
      const li = el("li", "");
      li.append(el("span", n, "ws-flow-num"), el("span", label, "ws-flow-label"));
      flow.append(li);
    }

    const emptyGuide = el("div", "", "ws-empty-guide");
    const primary = ["character", "gear", "profile"];
    const rank = ({bl2:"Badass Rank", tps:"Badass Rank", aodk:"Badass Rank", bl3:"Guardian Rank", ttwl:"Myth Rank"})[gameId];
    const labels = {character:"Character", gear:"Items", profile:rank ? "Profile & " + rank : "Profile"};
    tabs = [...primary.flatMap(id => tabs.filter(t => t.id === id)), ...tabs.filter(t => !primary.includes(t.id))];
    const introductions = {
      character:"Choose a character to edit level, currency and progression.",
      gear:"Open a character, then choose Add gear or Item catalog. New weapon, New item, New gear or Create gear builds a custom item. Import item codes adds codes you already have. To change an item, select it and choose Edit parts & stats. Sync parts copies parts onto other selected items of the same kind.",
      profile:rank ? "Open your account profile to edit " + rank + " and shared settings." : "Open a profile to edit shared account settings."
    };
    const hint = el("p", introductions[defaultTab] || introductions.character, "muted");
    emptyGuide.append(hint, btn("Browse save", () => document.getElementById("btnOpenFile").click(), "cyan"));

    const nav = el("nav", "", "ws-tabs", { role: "tablist", "aria-label": `${title} sections` });
    const body = el("div", "", "ws-body");
    const panes = new Map();
    const tabButtons = new Map();
    let activeTab = defaultTab || tabs[0].id;

    for (const t of tabs) {
      const b = el("button", labels[t.id] || t.label, "ws-tab", {
        type: "button",
        role: "tab",
        "data-ws-tab": t.id,
        id: `ws-tab-${gameId}-${t.id}`,
        "aria-controls": `ws-pane-${gameId}-${t.id}`,
        title: t.title || t.label,
      });
      const pane = el("section", "", "ws-pane", {
        role: "tabpanel",
        "data-ws-pane": t.id,
        id: `ws-pane-${gameId}-${t.id}`,
        "aria-labelledby": `ws-tab-${gameId}-${t.id}`,
      });
      b.addEventListener("click", () => setTab(t.id));
      nav.append(b);
      body.append(pane);
      panes.set(t.id, pane);
      tabButtons.set(t.id, b);
    }

    nav.addEventListener("keydown", (event) => {
      const tabIds = [...tabButtons].filter(([,b]) => !b.classList.contains("hidden") && !b.disabled).map(([id]) => id);
      const idx = tabIds.indexOf(activeTab);
      if (idx < 0) return;
      let next = idx;
      if (event.key === "ArrowRight" || event.key === "ArrowDown") next = (idx + 1) % tabIds.length;
      else if (event.key === "ArrowLeft" || event.key === "ArrowUp") next = (idx - 1 + tabIds.length) % tabIds.length;
      else if (event.key === "Home") next = 0;
      else if (event.key === "End") next = tabIds.length - 1;
      else return;
      event.preventDefault();
      setTab(tabIds[next]);
      tabButtons.get(tabIds[next])?.focus();
    });

    header.append(titleBlock, flow, nav);
    wrap.append(header, emptyGuide, body);
    root.append(wrap);

    function setTab(id) {
      if (!panes.has(id)) return;
      const changed = activeTab !== id;
      activeTab = id;
      hint.textContent = introductions[id] || "Choose a save, then select Open to edit.";
      for (const [k, b] of tabButtons) {
        const on = k === id;
        b.classList.toggle("on", on);
        b.setAttribute("aria-selected", String(on));
        b.setAttribute("tabindex", on ? "0" : "-1");
      }
      for (const [k, p] of panes) p.classList.toggle("on", k === id);
      if (changed) body.scrollTop = 0;
      if (onTabChange) onTabChange(id, panes.get(id));
    }

    function setEmptyGuide(visible, working, dirty) {
      emptyGuide.classList.toggle("hidden", !visible);
      body.classList.toggle("ws-body-ready", !visible);
      flow.classList.add("ws-flow-ready");
      const step = dirty ? 2 : working ? 1 : 0;
      [...flow.children].forEach((li, i) => {
        li.classList.toggle("done", i < step);
        li.classList.toggle("current", i === step);
      });
    }

    setTab(activeTab);
    setEmptyGuide(true);

    return {
      wrap,
      header,
      titleEl: h2,
      pillEl: pill,
      subEl: sub,
      emptyGuide,
      setEmptyGuide,
      nav,
      body,
      panes,
      tabButtons,
      getTab: () => activeTab,
      setTab,
      setTabVisible(id, visible) {
        const b = tabButtons.get(id);
        if (b) b.classList.toggle("hidden", !visible);
      },
    };
  }

  return {
    GAMES_META,
    niceName,
    GEAR_TIERS,
    HERO_STATS,
    PRESET_DEFS,
    characterPreset,
    api,
    escapeHtml,
    el,
    btn,
    formatNum,
    bagLabel,
    normalizeBag,
    rarityTone,
    numberField,
    fieldControl,
    renderGroupedFields,
    modalPrompt,
    confirmBox,
    buildWorkspaceFrame,
  };
})();

