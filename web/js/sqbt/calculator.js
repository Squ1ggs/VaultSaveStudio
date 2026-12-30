'use strict';
const modules=Object.create(null),cache=Object.create(null);
function load(id) {
 const name=id.split('/').pop();
 if (!cache[name]) {
   const module={exports:{}};
   cache[name]=module;
   modules[name](module,load);
 }
 return cache[name].exports;
}
modules["nexus_card_stats"]=function(module,require){
"use strict";

/**
 * Offline weapon/equipment card stats via Nexus data (closest to live BaseValues).
 * Uses mined LegitItems tables — not the coarse SQBT part-table estimate.
 */




function ensureStatData(){return catalog[0]}
function ensureNamingData(){return catalog[1]}
function sharedNamingRootsForSet(set) {
  const s = String(set || "").toLowerCase();
  if (/_shield$/.test(s)) return ["energy_shield", "armor_shield", "shield"];
  if (/_grenade_gadget$/.test(s)) return ["grenade_gadget"];
  if (/_repair_kit$/.test(s)) return ["repair_kit"];
  if (/_enhancement$/.test(s)) return ["enhancement"];
  if (/^classmod/.test(s)) return ["classmod"];
  if (/_hw$/.test(s)) return ["heavy_weapon_gadget", "weapon"];
  return ["weapon"];
}

const GENERIC_ITEM_NAME_RE =
  /^(?:@U|#|★)|^(?:[\w'-]+\s+)?(?:pistol|shotgun|assault\s*rifle|smg|submachine\s*gun|sniper(?:\s*rifle)?|heavy\s*weapon|shield|repkit|repair\s*kit|enhancement|class\s*mod|grenade|ordnance|gadget)$/i;

/** Full in-game name (licensed / stat / passive prefixes + title) from the complete part list. */
function computeFullItemName(data, set, partNames, namingFactors, decodedName) {
  const naming = ensureNamingData();
  if (!naming || !data?.invRoots || !set) return "";
  const partRefs = [];
  const hasPart = (root, key) => Boolean(data.invRoots.get(root)?.parts?.has(key));
  const kindRoots = sharedNamingRootsForSet(set);
  for (const raw of partNames || []) {
    const s = String(raw || "").trim().toLowerCase().replace(/^"+|"+$/g, "");
    if (!s) continue;
    const dot = s.lastIndexOf(".");
    const key = dot > 0 ? s.slice(dot + 1) : s;
    let root = dot > 0 ? s.slice(0, dot) : set;
    if (!hasPart(root, key)) root = hasPart(set, key) ? set : kindRoots.find((r) => hasPart(r, key)) || set;
    partRefs.push({ root, key });
  }
  const decoded = String(decodedName || "").replace(/^\[(?:legit|modded)\]\s*/i, "").trim();
  const fallbackTitle = decoded && !GENERIC_ITEM_NAME_RE.test(decoded) ? decoded : "";
  try {
    const { buildItemName } = require("./nexus/item_naming");
    const out = buildItemName(data, naming, { set, partRefs, namingFactors, fallbackTitle });
    return out.title && !GENERIC_ITEM_NAME_RE.test(out.title) ? out.name : "";
  } catch {
    return "";
  }
}

function splitPartRef(raw, fallbackSet) {
  const s = String(raw || "")
    .trim()
    .toLowerCase()
    .replace(/^"+|"+$/g, "");
  if (!s) return null;
  const leaf = s.includes(".") ? s.slice(s.lastIndexOf(".") + 1) : s;
  let root = s.includes(".") ? s.slice(0, s.lastIndexOf(".")) : String(fallbackSet || "").toLowerCase();
  // Keep real inv roots (mal_sm, weapon.part_cryo, classmod_*, shields…).
  // Manufacturer labels like "jakobs.part_barrel_01" are NOT roots — fall back to set.
  const isRealInvRoot =
    /_(ps|sg|sm|smg|ar|sr|hw)$/i.test(root) ||
    /_(?:shield|repair_kit|grenade_gadget)$/i.test(root) ||
    /^(?:weapon|shield|energy_shield|armor_shield|repair_kit|grenade_gadget|gadget)$/i.test(root) ||
    /^classmod/i.test(root);
  if (root && !isRealInvRoot && fallbackSet) {
    root = String(fallbackSet).toLowerCase();
  }
  if (!leaf) return null;
  return { root: root || String(fallbackSet || "").toLowerCase(), key: leaf.replace(/^part_/, "part_") };
}

function inferClassmodSet(partNames) {
  for (const raw of partNames || []) {
    const s = String(raw || "")
      .trim()
      .replace(/^"+|"+$/g, "");
    if (!s) continue;
    const root = s.includes(".") ? s.slice(0, s.lastIndexOf(".")) : s;
    const low = root.toLowerCase();
    if (low.startsWith("classmod_") || low === "classmod") return low;
    // CLASSMOD_CORPOHACKER → classmod_corpohacker
    if (/^classmod_/i.test(root)) return low;
  }
  return "";
}

/** Prefer explicit inv roots from part codes (jak_shield.part_*, mal_repair_kit.*, …). */
function isUsableInvSet(set) {
  const s = String(set || "")
    .trim()
    .toLowerCase();
  if (!s || s === "none" || s === "weapon" || s === "item" || s === "unknown") return false;
  // Manufacturer display names are not inv roots (jakobs ≠ jak_ps).
  if (
    /^(jakobs|maliwan|tediore|torgue|vladof|daedalus|atlas|hyperion|order|ripper|borg|cov)$/.test(
      s
    )
  ) {
    return false;
  }
  if (/^(jak|mal|ted|tor|vla|ord|dad|bor|borg|cov|hyp|atl)_/.test(s)) return true;
  if (/^classmod_/.test(s)) return true;
  if (
    /^(shield|energy_shield|armor_shield|repair_kit|grenade_gadget|gadget|heavy_weapon_gadget|turret_gadget|terminal_gadget|enhancement|classmod)$/.test(
      s
    )
  ) {
    return true;
  }
  // Other set-like tokens (shared pools, DLC roots) — require an underscore, not part_/comp_.
  if (/_/.test(s) && !/^(part_|comp_)/.test(s)) return true;
  return false;
}

function inferSetFromParts(partNames) {
  const roots = [];
  for (const raw of partNames || []) {
    const s = String(raw || "")
      .trim()
      .replace(/^"+|"+$/g, "");
    if (!s || !s.includes(".")) continue;
    const root = s.slice(0, s.lastIndexOf(".")).toLowerCase();
    if (!isUsableInvSet(root)) continue;
    roots.push(root);
  }
  if (!roots.length) return "";
  // Classmod + foreign pearl hook ({7:54} → TED_SG.comp_06_pearl_*) must keep
  // the classmod root — manufacturer gun sets used to rank higher and paint a shotgun card.
  const hasClassmod = roots.some((r) => /^classmod_/.test(r));
  const ranked = [...roots].sort((a, b) => {
    const score = (r) => {
      if (/^classmod_/.test(r)) return 0;
      // Pearl-only gun family hooks are decoys when a classmod root is present.
      if (hasClassmod && /_(?:ps|sg|sm|ar|sr|hw)$/.test(r)) return 3;
      if (/^(jak|mal|ted|tor|vla|ord|dad|bor|borg|cov|hyp|atl)_/.test(r)) return 1;
      return 2;
    };
    return score(a) - score(b) || a.length - b.length;
  });
  return ranked[0] || "";
}

function inferItemTypeFromParts(partNames) {
  const blob = (partNames || []).join(" ").toLowerCase();
  if (!blob.trim()) return "";
  if (/classmod_|class_mod|class\s*mod/.test(blob)) return "Classmod";
  // Pearl rarity id after || often resolves as TED_SG / DAD_SG comps. If the
  // rest of the serial is classmod body / passives, keep Classmod — not Shotgun.
  if (
    /(?:leg_body_|passive_(?:blue|green|red)|part_unv_|part_sec_|skilltree|progressgraph)/.test(
      blob
    ) &&
    /comp_06_pearl|(?:^|[._])(?:ps|sg|sm|ar|sr|hw)(?:[._]|$)/.test(blob) &&
    !/\.(?:part_barrel|part_body|part_grip|part_mag|part_stock|part_sight)_/.test(blob)
  ) {
    return "Classmod";
  }
  if (/repair_kit|repkit/.test(blob)) return "Repkit";
  if (/enhancement/.test(blob)) return "Enhancement";
  // Manufacturer gun sets win over shared shield/gadget tokens that can co-exist in thin lists.
  if (/(?:^|[._])(?:ps|sg|sm|ar|sr|hw)(?:[._]|$)/.test(blob) && !/grenade_gadget|repair_kit|classmod_/.test(blob)) {
    if (/(?:^|[._])hw(?:[._]|$)/.test(blob)) return "Heavy Weapon";
    if (/(?:^|[._])sg(?:[._]|$)/.test(blob)) return "Shotgun";
    if (/(?:^|[._])sm(?:[._]|$)/.test(blob)) return "SMG";
    if (/(?:^|[._])ar(?:[._]|$)/.test(blob)) return "Assault Rifle";
    if (/(?:^|[._])ps(?:[._]|$)/.test(blob)) return "Pistol";
    if (/(?:^|[._])sr(?:[._]|$)/.test(blob)) return "Sniper";
  }
  if (/grenade_gadget|turret_gadget|terminal_gadget|heavy_weapon_gadget/.test(blob)) return "Ordnance";
  if (/energy_shield|armor_shield|[._]shield(?:[._]|$)|shield\./.test(blob)) return "Shield";
  if (/weapon_meathead|meathead_/.test(blob)) return "Heavy Gun Ordnance";
  if (/(?:^|[._])hw(?:[._]|$)/.test(blob)) return "Heavy Weapon";
  if (/(?:^|[._])sg(?:[._]|$)/.test(blob)) return "Shotgun";
  if (/(?:^|[._])sm(?:[._]|$)/.test(blob)) return "SMG";
  if (/(?:^|[._])ar(?:[._]|$)/.test(blob)) return "Assault Rifle";
  if (/(?:^|[._])ps(?:[._]|$)/.test(blob)) return "Pistol";
  if (/(?:^|[._])sr(?:[._]|$)/.test(blob)) return "Sniper";
  return "";
}

function canonItemType(itemType, partNames) {
  const t = String(itemType || "").trim();
  const lower = t.toLowerCase();
  const fromParts = inferItemTypeFromParts(partNames);
  const hasClassmodRoot = (partNames || []).some((part) =>
    /(?:^|["'])classmod_[a-z0-9_]+\./i.test(String(part || "").trim())
  );
  // Explicit Class Mod / equipment from the Editor UI must win — pearl rarity hooks
  // can inject foreign gun-family tokens ({7:54} TED_SG) that would otherwise
  // make inferItemTypeFromParts report Shotgun.
  if (/class\s*mod|classmod/.test(lower) || hasClassmodRoot) return "Classmod";
  // A decoded serial-header weapon type is authoritative for modded guns. Their
  // part lists can intentionally contain shield/gadget/classmod parts.
  if (lower.includes("assault") || lower === "ar") return "Assault Rifle";
  if (lower.includes("shotgun") || lower === "sg") return "Shotgun";
  if (lower.includes("submachine") || lower === "smg" || lower === "sm") return "SMG";
  if (lower.includes("sniper") || lower === "sr") return "Sniper";
  if (lower.includes("pistol") || lower === "ps") return "Pistol";
  if (/heavy\s*gun\s*ordnance/.test(lower)) return "Heavy Gun Ordnance";
  if (lower.includes("heavy") || lower === "hw") return "Heavy Weapon";
  // Part-rooted pearl classmod is only a fallback when no explicit type exists.
  if (fromParts === "Classmod") return "Classmod";
  if (/repair\s*kit|rep\s*kit|repkit/.test(lower)) return "Repkit";
  if (/enhancement/.test(lower)) return "Enhancement";
  if (/grenade|ordnance|gadget/.test(lower) && !/heavy/.test(lower)) return "Ordnance";
  if (/shield|energy|armor/.test(lower) && !/class/.test(lower)) return "Shield";
  // Part roots are the source of truth for GZO/Serials thin labels (Grenade vs Shield).
  if (fromParts) return fromParts;
  if (!lower) return "";
  if (t === "Shield" || t === "Ordnance" || t === "Repkit" || t === "Enhancement") return t;
  return t;
}

function inferSet(manufacturer, itemType, partNames) {
  const classmodHint = /class\s*mod|classmod/i.test(String(itemType || ""));
  const classmodSet = inferClassmodSet(partNames);
  // Class Mod crafts must not adopt a gun set from a foreign pearl hook (e.g. ted_sg).
  if (classmodHint && classmodSet) return classmodSet;
  if (classmodSet && (classmodHint || inferItemTypeFromParts(partNames) === "Classmod")) {
    return classmodSet;
  }
  const fromParts = inferSetFromParts(partNames);
  if (fromParts && !(classmodHint && /_(?:ps|sg|sm|ar|sr|hw)$/i.test(fromParts))) return fromParts;
  if (classmodSet && classmodHint) return classmodSet;
  if (classmodSet && !String(itemType || "").trim()) return classmodSet;
  const mfrMap = {
    jakobs: "jak",
    daedalus: "dad",
    tediore: "ted",
    torgue: "tor",
    order: "ord",
    vladof: "vla",
    maliwan: "mal",
    ripper: "bor",
    borg: "bor",
    atlas: "atl",
    hyperion: "hyp",
    cov: "cov",
  };
  // Gun short codes + equipment set suffixes (jak_shield, mal_repair_kit, …).
  const typeMap = {
    pistol: "ps",
    shotgun: "sg",
    smg: "sm",
    "submachine gun": "sm",
    "assault rifle": "ar",
    sniper: "sr",
    "sniper rifle": "sr",
    "heavy weapon": "hw",
    "heavy gun ordnance": "hw",
    heavy: "hw",
    shield: "shield",
    shields: "shield",
    energy: "shield",
    armor: "shield",
    repkit: "repair_kit",
    "rep kit": "repair_kit",
    "repair kit": "repair_kit",
    grenade: "grenade_gadget",
    grenades: "grenade_gadget",
    ordnance: "grenade_gadget",
    gadget: "grenade_gadget",
    gadgets: "grenade_gadget",
  };
  let pref = "";
  const m = String(manufacturer || "").toLowerCase();
  for (const [name, code] of Object.entries(mfrMap)) {
    if (m.includes(name)) {
      pref = code;
      break;
    }
  }
  let suf = "";
  const t = String(itemType || "").toLowerCase();
  for (const [name, code] of Object.entries(typeMap)) {
    if (t.includes(name) || t === code) {
      suf = code;
      break;
    }
  }
  if (!pref || !suf) {
    const blob = (partNames || []).join(" ").toLowerCase();
    for (const [name, code] of Object.entries(mfrMap)) {
      if (!pref && blob.includes(name)) pref = code;
    }
    // Short manufacturer prefixes in part codes (jak_ps / mal_shield).
    if (!pref) {
      const short = blob.match(
        /\b(jak|mal|ted|tor|vla|ord|dad|bor|borg|cov|hyp|atl)_(?:ps|sg|sm|ar|sr|hw|shield|repair_kit|grenade_gadget)\b/
      );
      if (short) pref = short[1] === "borg" ? "bor" : short[1];
    }
    if (/(?:^|[._])sg(?:[._]|$)|shotgun/.test(blob)) suf = suf || "sg";
    else if (/(?:^|[._])sm(?:[._]|$)|smg/.test(blob)) suf = suf || "sm";
    else if (/(?:^|[._])ar(?:[._]|$)|assault/.test(blob)) suf = suf || "ar";
    else if (/(?:^|[._])ps(?:[._]|$)|pistol/.test(blob)) suf = suf || "ps";
    else if (/(?:^|[._])sr(?:[._]|$)|sniper/.test(blob)) suf = suf || "sr";
    else if (/(?:^|[._])hw(?:[._]|$)|heavy/.test(blob)) suf = suf || "hw";
    else if (/_shield|shield\./.test(blob)) suf = suf || "shield";
    else if (/repair_kit|repkit/.test(blob)) suf = suf || "repair_kit";
    else if (/grenade_gadget|ordnance|grenade/.test(blob)) suf = suf || "grenade_gadget";
  }
  return pref && suf ? `${pref}_${suf}` : "";
}

/**
 * Manufacturer grenade sets keep Cooldown/Radius/Charges on part_<mfr>
 * (inherits grenade_attr_base_values + GrenadeMod_Manufacturer_Init row).
 */
function ensureGrenadeManufacturerPart(data, set, partNames) {
  const host = String(set || "").toLowerCase();
  const m = host.match(/^([a-z]+)_grenade_gadget$/i);
  if (!m) return partNames;
  const manu = m[1].toLowerCase();
  const key = `part_${manu}`;
  const bag = data?.invRoots?.get?.(host);
  if (!bag?.parts?.has?.(key)) return partNames;
  const already = (partNames || []).some((raw) => {
    const s = String(raw || "").toLowerCase();
    return s === key || s.endsWith(`.${key}`) || new RegExp(`(?:^|\\.)${key}$`, "i").test(s);
  });
  if (already) return partNames;
  return [...partNames, `${host}.${key}`];
}

function rarityCompForSet(data, set, rarityHint) {
  const hint = String(rarityHint || "")
    .trim()
    .toLowerCase();
  if (!hint || !set || !data?.invRoots?.get(set)) return "";
  const parts = data.invRoots.get(set).parts;
  const named = {
    common: "comp_01_common",
    white: "comp_01_common",
    uncommon: "comp_02_uncommon",
    green: "comp_02_uncommon",
    rare: "comp_03_rare",
    blue: "comp_03_rare",
    epic: "comp_04_epic",
    purple: "comp_04_epic",
    legendary: "comp_05_legendary",
    orange: "comp_05_legendary",
    pearlescent: "comp_06_pearl",
    pearl: "comp_06_pearl",
  };
  const preferred = named[hint];
  if (preferred && parts.has(preferred)) return preferred;
  // Pearl comps are often named comp_06_pearl_<gun>.
  if (/pearl/.test(hint)) {
    const pearl = [...parts.keys()].find((k) => /^comp_06_pearl/i.test(k));
    if (pearl) return pearl;
  }
  if (/legend/.test(hint) && parts.has("comp_05_legendary")) return "comp_05_legendary";
  if (/epic|purple/.test(hint) && parts.has("comp_04_epic")) return "comp_04_epic";
  if (/rare|blue/.test(hint) && parts.has("comp_03_rare")) return "comp_03_rare";
  if (/uncommon|green/.test(hint) && parts.has("comp_02_uncommon")) return "comp_02_uncommon";
  if (parts.has("comp_01_common")) return "comp_01_common";
  return "";
}

/** Prefer skill/passive parts so heavy classmods still paint glyphs when lists truncate. */
function prioritizeClassmodPartNames(partNames, hostSet) {
  const host = String(hostSet || "").toLowerCase();
  const scored = [];
  for (const raw of partNames || []) {
    const s = String(raw || "").trim();
    if (!s) continue;
    const low = s.toLowerCase();
    const root = low.includes(".") ? low.slice(0, low.lastIndexOf(".")) : "";
    const leaf = low.includes(".") ? low.slice(low.lastIndexOf(".") + 1) : low;
    let score = 5;
    if (/passive_|skilltree|progressgraph|skill/.test(leaf)) score = 1;
    else if (/^body_|^leg_body_/.test(leaf)) score = 0;
    else if (/part_unv_|part_sec_|part_stat_|firmware/.test(leaf)) score = 2;
    else if (/comp_05_|comp_06_pearl|pearl_/.test(leaf)) score = 0;
    // Foreign gun-family pearl hooks are decoys — keep last (or remap below).
    else if (root && /_(?:ps|sg|sm|ar|sr|hw)$/.test(root) && root !== host) score = 9;
    scored.push({ raw: s, score, root, leaf });
  }
  scored.sort((a, b) => a.score - b.score);
  // Cap assembly size; skill-first order keeps ClassModPassivesAspect fed.
  const out = [];
  const seen = new Set();
  for (const row of scored) {
    let ref = row.raw;
    // Remap foreign gun pearl leaves onto the classmod host set.
    if (
      host &&
      row.score >= 9 &&
      /comp_06_pearl|pearl_/.test(row.leaf)
    ) {
      ref = `${host}.${row.leaf}`;
    } else if (row.score >= 9) {
      // Drop non-pearl foreign gun parts entirely for classmod cards.
      continue;
    }
    const key = ref.toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    out.push(ref);
    if (out.length >= 96) break;
  }
  return out;
}

/**
 * @param {object} props
 * @returns {{ ok: boolean, stats: Array<{label:string,value:string}>, raw: object, source: string, error?: string }}
 */
function evaluateNexusCardStats(props) {
  const base = props && typeof props === "object" ? props : {};
  const data = ensureStatData();
  if (!data) {
    return { ok: false, stats: [], raw: {}, source: "none", error: _dataError || "no_data" };
  }
  const rawType = String(base.itemType || base.item_type || base.type_label || base.type || "").trim();
  let partNames = Array.isArray(base.part_names) ? [...base.part_names] : [];
  // Editor/Serials/GZO often leave itemType blank or as Grenade/Gadget — canon + parts.
  const itemType = canonItemType(rawType, partNames);
  const isClassmod = itemType === "Classmod" || /class\s*mod/i.test(itemType);
  let set = String(base.set || "").trim().toLowerCase();
  // Ignore garbage catalog sets ("weapon", "jakobs") — re-infer from parts / mfr+type.
  if (!isUsableInvSet(set)) set = "";
  if (!set) set = inferSet(base.manufacturer, isClassmod ? "Class Mod" : itemType, partNames);
  if (!set && isClassmod) set = inferClassmodSet(partNames);
  // Never let a pearl rarity gun-family root (ted_sg / dad_sg) own a classmod card.
  if (isClassmod && set && /_(?:ps|sg|sm|ar|sr|hw)$/i.test(set)) {
    set = inferClassmodSet(partNames) || "";
  }
  if (!set && !isClassmod) set = inferSetFromParts(partNames);
  if (!set || !partNames.length) {
    return { ok: false, stats: [], raw: {}, source: "none", error: "missing_set_or_parts" };
  }
  // Guns need a rarity composition for inv_stat damage scales. Thin serials /
  // catalog rows often omit comp_0N — inject from the card rarity label.
  if (!isClassmod && !partNames.some((p) => /\.comp_0[1-6]_/i.test(String(p || "")))) {
    const comp = rarityCompForSet(data, set, base.rarity || base.raw?.rarity || "");
    if (comp) partNames = [...partNames, `${set}.${comp}`];
  }
  // Grenade manufacturer body (part_ord / part_dad / …) carries
  // GrenadeMod_Manufacturer_Init → Cooldown / Radius / Charges. Thin catalogs
  // and dump-only part lists often omit it and paint 0s / 0cm.
  if (!isClassmod) {
    partNames = ensureGrenadeManufacturerPart(data, set, partNames);
  }
  // Naming needs every part (classmod body + all passives), not the capped card list.
  const namingPartNames = [...partNames];
  if (isClassmod) {
    partNames = prioritizeClassmodPartNames(partNames, set);
  }
  const part_keys = [];
  const part_roots = [];
  for (const raw of partNames) {
    const split = splitPartRef(raw, set);
    if (!split || !split.key) continue;
    part_keys.push(split.key);
    // Keep true inv roots from the part ref (Weapon.part_cryo, classmod_*, mal_sm.*, shields).
    const rawRoot = String(raw || "")
      .trim()
      .replace(/^"+|"+$/g, "");
    const explicitRoot = rawRoot.includes(".")
      ? rawRoot.slice(0, rawRoot.lastIndexOf(".")).toLowerCase()
      : "";
    // Classmod cards must not assemble TED_SG / DAD_SG etc. as part roots.
    if (
      isClassmod &&
      explicitRoot &&
      /_(?:ps|sg|sm|ar|sr|hw)$/.test(explicitRoot) &&
      !explicitRoot.startsWith("classmod")
    ) {
      part_roots.push(set);
      continue;
    }
    const keepRoot =
      explicitRoot &&
      (explicitRoot === "weapon" ||
        explicitRoot === "enhancement" ||
        explicitRoot === "classmod" ||
        explicitRoot.startsWith("classmod") ||
        /_(?:shield|repair_kit|grenade_gadget|hw|ps|sg|sm|ar|sr)$/.test(explicitRoot) ||
        /^(?:shield|energy_shield|armor_shield|repair_kit|grenade_gadget|gadget)$/.test(
          explicitRoot
        ));
    part_roots.push(keepRoot ? explicitRoot : split.root || set);
  }
  if (!part_keys.length) {
    return { ok: false, stats: [], raw: {}, source: "none", error: "no_part_keys" };
  }
  let level = Number(base.level);
  if (!Number.isFinite(level) || level <= 0) level = 70;
  const element = String(base.element || base.damage_type || "").trim();
  const card = {
    item_type: itemType,
    set,
    part_keys,
    part_roots,
    level,
    element,
    human: "",
  };
  try {
    const { attachStatsToCard, GUN_TYPES } = require("./nexus/serial_card_stats");
    if (!GUN_TYPES.has(itemType)) {
      card.item_type = itemType === "Class Mod" ? "Classmod" : itemType;
    }
    attachStatsToCard(card, data);
  } catch (error) {
    return {
      ok: false,
      stats: [],
      raw: {},
      source: "none",
      error: String(error && error.message ? error.message : error),
    };
  }
  const stats = [];
  const push = (label, value, fmt) => {
    if (value == null || !Number.isFinite(Number(value))) return;
    const n = Number(value);
    // Never publish Damage/DPS 0 — that paints "0" and blocks the estimate fallback.
    if ((label === "Damage" || label === "DPS") && n <= 0) return;
    let text;
    if (fmt === "pct") text = `${Math.round(n * 10) / 10}%`;
    else if (fmt === "rate") text = String(Math.round(n * 100) / 100);
    else if (fmt === "reload") text = `${Math.round(n * 100) / 100}s`;
    else text = String(Math.round(n));
    stats.push({ label, value: text });
  };
  // Match the live card's visible weapon rows. DPS remains available in raw for
  // comparisons but is not painted as a synthetic headline.
  push("Damage", card.damage);
  push("Magazine", card.magazine);
  push("Fire Rate", card.fire_rate, "rate");
  push("Accuracy", card.accuracy, "pct");
  push("Reload", card.reload, "reload");
  const equipment = card.native_equipment || null;
  const hasEquip = Boolean(
    equipment &&
      ((equipment.groups?.primary || []).length ||
        (equipment.groups?.secondary || []).length ||
        (equipment.groups?.headline || []).length ||
        (equipment.groups?.text || []).length)
  );
  const ok = (Boolean(card.stats_ok) && stats.length > 0) || hasEquip;
  const fullName = computeFullItemName(
    data,
    set,
    namingPartNames,
    card.naming_factors || null,
    base.display_name || base.title || ""
  );
  return {
    ok,
    stats,
    full_name: fullName,
    native_equipment: equipment,
    native_secondary: Array.isArray(card.native_secondary) ? card.native_secondary : [],
    native_firmware: Array.isArray(card.native_firmware) ? card.native_firmware : [],
    native_text: Array.isArray(card.native_text) ? card.native_text : [],
    native_groups: card.native_groups && typeof card.native_groups === "object" ? card.native_groups : {},
    firmware_block: card.firmware_block || null,
    red_text: Array.isArray(card.red_text) ? card.red_text : [],
    raw: {
      damage: Number.isFinite(card.damage) && card.damage > 0 ? card.damage : null,
      damage_per_projectile:
        Number.isFinite(card.damage_per_projectile) && card.damage_per_projectile > 0
          ? card.damage_per_projectile
          : null,
      dps: Number.isFinite(card.dps) && card.dps > 0 ? card.dps : null,
      crit: card.crit,
      magazine: card.magazine,
      fire_rate: card.fire_rate,
      accuracy: card.accuracy,
      reload: card.reload,
      element_text: card.element_text || "",
      element_text2: card.element_text2 || "",
      element_dps: card.element_dps,
      element_dps2: card.element_dps2,
      element_chance: card.element_chance,
      value: card.value,
      damage_radius: card.damage_radius,
      projectile_count: card.projectile_count,
      shot_cost: card.shot_cost,
      stats_blocked: card.stats_blocked || [],
      naming_factors: card.naming_factors || null,
      full_name: fullName,
      native_equipment: equipment,
      native_secondary: Array.isArray(card.native_secondary) ? card.native_secondary : [],
      native_firmware: Array.isArray(card.native_firmware) ? card.native_firmware : [],
      native_text: Array.isArray(card.native_text) ? card.native_text : [],
      native_groups: card.native_groups && typeof card.native_groups === "object" ? card.native_groups : {},
      firmware_block: card.firmware_block || null,
      red_text: Array.isArray(card.red_text) ? card.red_text : [],
      set,
      item_type: card.item_type || itemType,
      level,
    },
    source: card.stats_source || (ok ? "offline_nexus" : "none"),
    error: ok ? "" : (card.stats_blocked || []).slice(0, 4).join(",") || "stats_incomplete",
  };
}

module.exports={evaluateNexusCardStats};
};
modules["item_naming"]=function(module,require){
"use strict";

/**
 * Full in-game item names (prefixes + title) from mined Nexus naming data.
 *
 * Mirrors the game's naming strategies:
 * - OakWeaponNamingStrategy: licensed mag/barrel prefix (or Tediore payload) +
 *   stat prefix from naming-attribute thresholds + barrel/unique title.
 * - OakHeavyWeaponNamingStrategy: body-mod prefix table + title.
 * - OakShieldNamingStrategy: ShieldNameTable primary / secondary / both.
 * - ClassModNamingStrategy: highest-points passive display name + body title.
 * - OakEnhancementNamingStrategy: stat combination + single stat + core title.
 * - No strategy (repkits, grenades, …): prefixpartlist names + title.
 */




const RARITY_ORDER = ["01_common", "02_uncommon", "03_rare", "04_epic", "05_legendary"];

function readJson(filePath) {
  try {
    return JSON.parse(fs.readFileSync(filePath, "utf8"));
  } catch {
    return null;
  }
}

function nexusText(value) {
  const s = String(value || "");
  const parts = s.split(",");
  return parts.length >= 3 ? parts.slice(2).join(",").trim() : s.trim();
}

function refKey(ref, kind) {
  const s = String(ref || "");
  const m = s.match(new RegExp(`${kind}'([^']+)'`, "i"));
  return String(m ? m[1] : s).trim().toLowerCase();
}

function columnKey(name) {
  return String(name || "")
    .trim()
    .toLowerCase()
    .replace(/_\d+_[0-9a-f]{32}$/i, "");
}

function tagNames(list) {
  const out = [];
  for (const entry of list || []) {
    if (entry && typeof entry === "object") out.push(...Object.keys(entry).map((k) => k.toLowerCase()));
    else if (entry) out.push(String(entry).toLowerCase());
  }
  return out;
}

function eachRecordEntry(payload, rootKey, fn) {
  for (const rec of payload?.[rootKey]?.records || []) {
    for (const ent of rec.entries || []) {
      if (!ent || typeof ent !== "object") continue;
      for (const [k, v] of Object.entries(ent)) {
        if (!k.startsWith("__")) fn(k, v);
      }
    }
  }
}

function loadNamingData(legitItems) {
  const nameParts = new Map();
  const strategies = new Map();
  const tables = new Map();
  if (!legitItems || !fs.existsSync(legitItems)) return { nameParts, strategies, tables };
  const files = fs.readdirSync(legitItems);
  for (const name of files) {
    if (!/^Nexus-Data-inv_name_part\d*\.json$/.test(name)) continue;
    eachRecordEntry(readJson(path.join(legitItems, name)), "inv_name_part", (k, v) => {
      if (!v || typeof v !== "object") return;
      nameParts.set(k.toLowerCase(), {
        text: nexusText(v.partname),
        priority: Number(v.priority) || 0,
        minRarity: refKey(v.minrarity, "rarity"),
        maxRarity: refKey(v.maxrarity, "rarity"),
        manufacturer: refKey(v.requiredmanufacturer, "manufacturer"),
        requiredTags: tagNames(v.requiredbasetags),
        excludedTags: tagNames(v.excludedbasetags),
      });
    });
  }
  const refs = new Map();
  for (const name of files) {
    if (!/^Nexus-Data-inv_name_strategy\d*\.json$/.test(name)) continue;
    eachRecordEntry(readJson(path.join(legitItems, name)), "inv_name_strategy", (k, v) => {
      if (!v || typeof v !== "object") return;
      if (v.namingstrategy) strategies.set(k.toLowerCase(), v.namingstrategy);
      else if (v.ref) refs.set(k.toLowerCase(), String(v.ref).toLowerCase());
    });
  }
  for (const [k, target] of refs) {
    if (!strategies.has(k) && strategies.has(target)) strategies.set(k, strategies.get(target));
  }
  for (const name of files) {
    if (!/^Nexus-Data-gbx_ue_data_table\d*\.json$/.test(name)) continue;
    eachRecordEntry(readJson(path.join(legitItems, name)), "gbx_ue_data_table", (k, v) => {
      if (!v || typeof v !== "object" || !Array.isArray(v.data)) return;
      const rows = new Map();
      for (const row of v.data) {
        if (!row || !row.row_name || !row.row_value || typeof row.row_value !== "object") continue;
        const cells = {};
        for (const [ck, cv] of Object.entries(row.row_value)) cells[columnKey(ck)] = cv;
        rows.set(String(row.row_name).toLowerCase(), cells);
      }
      tables.set(String(v.gbx_ue_data_table || k).toLowerCase(), rows);
    });
  }
  return { nameParts, strategies, tables };
}

function tableFor(naming, ref) {
  return naming.tables.get(refKey(ref, "gbx_ue_data_table")) || null;
}

function rarityFromKeys(keys) {
  for (const key of keys) {
    const m = String(key).match(/comp_0([1-5])_/);
    if (m) return RARITY_ORDER[Number(m[1]) - 1];
  }
  return "";
}

/** Assemble part defs, tags and naming aspects for one item. */
function assembleParts(statData, set, partRefs) {
  const roots = statData.invRoots;
  const host = roots.get(set) || null;
  const parts = [];
  const tags = new Set();
  for (const ref of partRefs) {
    const root = String(ref.root || set).toLowerCase();
    const key = String(ref.key || "").toLowerCase();
    if (!key) continue;
    const def = roots.get(root)?.parts.get(key) || host?.parts.get(key) || null;
    if (!def) continue;
    parts.push({ root, key, def });
    for (const t of tagNames(def.addtags)) tags.add(t);
    for (const t of tagNames(def.basetags)) tags.add(t);
  }
  const manufacturer = refKey(host?.root?.manufacturer, "manufacturer");
  const rarity = rarityFromKeys(parts.map((p) => p.key));
  return { set, host, parts, tags, manufacturer, rarity };
}

function namePartAllowed(np, ctx) {
  if (!np || !np.text) return false;
  if (np.manufacturer && ctx.manufacturer && np.manufacturer !== ctx.manufacturer) return false;
  if ((np.minRarity || np.maxRarity) && ctx.rarity) {
    const r = RARITY_ORDER.indexOf(ctx.rarity);
    if (np.minRarity && r < RARITY_ORDER.indexOf(np.minRarity)) return false;
    if (np.maxRarity && RARITY_ORDER.indexOf(np.maxRarity) >= 0 && r > RARITY_ORDER.indexOf(np.maxRarity)) return false;
  }
  if (np.requiredTags.length && !np.requiredTags.every((t) => ctx.tags.has(t))) return false;
  if (np.excludedTags.some((t) => ctx.tags.has(t))) return false;
  return true;
}

function collectNameParts(naming, ctx) {
  const titles = [];
  const prefixes = [];
  const rows = [];
  for (const part of ctx.parts) {
    for (const aspect of part.def.aspects || []) {
      if (!/InventoryNamingAspect/i.test(String(aspect?.structtype || ""))) continue;
      if (aspect.datatablerowname) rows.push({ row: String(aspect.datatablerowname).toLowerCase(), part });
      for (const [list, sink] of [
        [aspect.titlepartlist, titles],
        [aspect.prefixpartlist, prefixes],
      ]) {
        for (const ref of list || []) {
          const np = naming.nameParts.get(refKey(ref, "inv_name_part"));
          if (namePartAllowed(np, ctx)) sink.push({ ...np, part });
        }
      }
    }
  }
  return { titles, prefixes, rows };
}

function bestTitle(titles) {
  let best = null;
  for (const t of titles) if (!best || t.priority > best.priority) best = t;
  return best ? best.text : "";
}

function joinName(words) {
  let out = "";
  for (const raw of words) {
    const w = String(raw || "").trim();
    if (!w) continue;
    out = w.startsWith("-") && out ? `${out}${w}` : out ? `${out} ${w.replace(/^-/, "")}` : w.replace(/^-/, "");
  }
  return out.replace(/\s+/g, " ").trim();
}

// --- Weapons ---------------------------------------------------------------

function attributeLevel(factor, threshold) {
  const first = Math.fround(Number(threshold.firstthreshold));
  const second = Math.fround(Number(threshold.secondthreshold));
  if (!Number.isFinite(factor) || !Number.isFinite(first)) return 0;
  const value = Math.fround(factor);
  // Spread / reload / zoom time: lower is better (thresholds below 1).
  // Strict compare: 1.5 × 0.8 elemental = exactly 1.2 does not earn Damage.
  const lowerBetter = first < 1;
  const passes = (limit) => (lowerBetter ? value < limit : value > limit);
  if (Number.isFinite(second) && passes(second)) return 2;
  return passes(first) ? 1 : 0;
}

function weaponStatPrefix(strategy, factors) {
  if (!factors) return "";
  const levels = new Map();
  for (const t of strategy.namingattributethresholds || []) {
    const name = String(t.attributename || "");
    levels.set(name, attributeLevel(Number(factors[name]), t));
  }
  let best = null;
  const offer = (entry) => {
    const np = entry?.namepart;
    if (!np) return;
    const priority = Number(np.priority) || 0;
    if (!best || priority > best.priority) best = { priority, text: nexusText(np.partname) };
  };
  for (const e of strategy.combinationnames || []) {
    if ((levels.get(e.firstattributename) || 0) >= 1 && (levels.get(e.secondattributename) || 0) >= 1) offer(e);
  }
  for (const e of strategy.doublenames || []) {
    if ((levels.get(e.firstattributename) || 0) >= 2) offer(e);
  }
  for (const e of strategy.singlenames || []) {
    if ((levels.get(e.firstattributename) || 0) >= 1) offer(e);
  }
  return best ? best.text : "";
}

function pickRow(table, tags, fallback = "default") {
  if (!table) return null;
  for (const [row, cells] of table) {
    if (row !== fallback && tags.has(row)) return cells;
  }
  return table.get(fallback) || null;
}

function pickCell(cells, tags, columns) {
  if (!cells) return "";
  for (const col of columns) {
    if (tags.has(col) && cells[col]) return nexusText(cells[col]);
  }
  return cells.default ? nexusText(cells.default) : "";
}

function payloadPrefix(naming, strategy, tags) {
  const table = tableFor(naming, strategy.payloaddeliverydatatable);
  if (!table) return "";
  const kinds = ["ted_shooting", "ted_mirv", "ted_combo", "ted_replicator"].filter((t) => tags.has(t));
  let cells = null;
  if (kinds.length >= 2) cells = table.get(`${kinds[0]}+${kinds[1]}`) || table.get(`${kinds[1]}+${kinds[0]}`);
  if (!cells && kinds.length) cells = table.get(kinds[0]);
  if (!cells) cells = table.get("default");
  return pickCell(cells, tags, ["ted_javelin", "ted_homing", "ted_legs"]);
}

function weaponLicensedPrefix(naming, strategy, tags) {
  const table = tableFor(naming, strategy.magbarreldatatable);
  const cells = pickRow(table, tags);
  if (!cells) return "";
  const mag = pickCell(cells, tags, ["borg_mag", "cov_mag", "tor_mag"]);
  if (String(cells.use_payload_prefix || "").toLowerCase() === "true") {
    const payload = payloadPrefix(naming, strategy, tags);
    return payload ? joinName([payload, mag]) : mag;
  }
  return mag;
}

function nameWeapon(naming, strategy, ctx, collected, factors) {
  return joinName([
    weaponLicensedPrefix(naming, strategy, ctx.tags),
    weaponStatPrefix(strategy, factors),
    bestTitle(collected.titles),
  ]);
}

function nameHeavyWeapon(naming, strategy, ctx, collected) {
  const mods = [...ctx.tags].filter((t) => /^body_mod_[a-z]$/.test(t)).sort();
  let prefix = "";
  const table = tableFor(naming, strategy.bodyprefixmodnamedatatable);
  if (table && mods.length) {
    const rowKey = mods.length >= 3 ? `${mods[0]}.${mods[1]}` : mods[0];
    const extra = mods.length >= 2 ? mods[mods.length - 1].slice(-1) : "";
    const cells = table.get(rowKey);
    if (cells) prefix = nexusText(extra ? cells[`mod${extra}`] : cells.singleornomod);
  }
  ctx.resolvedTitle = heavyBarrelTitle(naming, strategy, ctx, collected);
  return joinName([prefix, ctx.resolvedTitle]);
}

function heavyBarrelTitle(naming, strategy, ctx, collected) {
  const unique = collected.titles.filter((t) => t.priority > 0);
  if (unique.length) return bestTitle(unique);
  const barrel = ctx.tags.has("barrel_02") ? 2 : ctx.tags.has("barrel_01") ? 1 : 0;
  const table = tableFor(naming, barrel === 2 ? strategy.barreltwomodnamedatatable : strategy.barrelonemodnamedatatable);
  if (!barrel || !table) return bestTitle(collected.titles);
  const mods = new Set();
  for (const t of ctx.tags) {
    const m = t.match(/^barrel_mod_([a-d])$/);
    if (m) mods.add(m[1]);
  }
  for (const part of ctx.parts) {
    const m = part.key.match(/^part_barrel_0\d_([a-d])x?([a-d])$/);
    if (m) mods.add(m[1]).add(m[2]);
  }
  const sorted = [...mods].sort();
  let text = "";
  if (!sorted.length) text = nexusText(table.get("no_mod")?.singleornomod);
  else {
    const cells = table.get(`barrel_mod_${sorted[0]}`);
    text = nexusText(sorted.length >= 2 ? cells?.[`mod${sorted[sorted.length - 1]}`] : cells?.singleornomod);
  }
  return text || bestTitle(collected.titles);
}

// --- Shields / class mods / enhancements -----------------------------------

function nameShield(naming, strategy, ctx, collected) {
  const table = tableFor(naming, strategy.namingcombinationdatatable);
  let primary = "";
  let secondary = "";
  for (const { row, part } of collected.rows) {
    const side = /_secondary$/.test(part.key) || part.def.secondary_augment ? "secondary" : "primary";
    if (side === "primary" && !primary) primary = row;
    if (side === "secondary" && !secondary) secondary = row;
  }
  const words = [];
  if (table && primary && primary === secondary) {
    words.push(nexusText(table.get(primary)?.both));
  } else if (table) {
    if (primary) words.push(nexusText(table.get(primary)?.primary));
    if (secondary) words.push(nexusText(table.get(secondary)?.secondary));
  }
  return joinName([...words, bestTitle(collected.titles)]);
}

function passiveKey(p) {
  return `${refKey(p?.progressgraph, "progress_graph")}|${String(p?.nodename || "").toLowerCase()}`;
}

/** Body title np for a ClassModPassiveAndDisplayName row (leg_body_06 -> Teen Witch). */
function classmodBodyTitle(naming, ctx, row) {
  const host = ctx.host;
  if (!host) return "";
  const titles = [];
  for (const def of host.parts.values()) {
    for (const aspect of def.aspects || []) {
      if (!/InventoryNamingAspect/i.test(String(aspect?.structtype || ""))) continue;
      if (String(aspect.datatablerowname || "").toLowerCase() !== row) continue;
      for (const ref of aspect.titlepartlist || []) {
        const np = naming.nameParts.get(refKey(ref, "inv_name_part"));
        if (np?.text) titles.push(np);
      }
    }
  }
  return bestTitle(titles);
}

function nameClassmod(naming, strategy, ctx, collected) {
  const table = tableFor(naming, strategy.passiveanddisplaynamedatatable);
  const points = new Map();
  const firstIndex = new Map();
  for (const part of ctx.parts) {
    const serialIndex = Number(part.def.serialindex?.index ?? 99999);
    for (const aspect of part.def.aspects || []) {
      if (!/ClassModPassivesAspect/i.test(String(aspect?.structtype || ""))) continue;
      const pts = Number(aspect.points) || 1;
      for (const p of aspect.passives || []) {
        const key = passiveKey(p);
        points.set(key, (points.get(key) || 0) + pts);
        firstIndex.set(key, Math.min(firstIndex.get(key) ?? 99999, serialIndex));
      }
    }
  }
  const hostSet = ctx.host ? ctx.set : "";
  const ownRows = collected.rows.filter((r) => !hostSet || r.part.root === hostSet);
  let bodyRow = ownRows[0]?.row || "";
  const ownTitles = collected.titles.filter((t) => !t.part || !hostSet || t.part.root === hostSet);
  let title = bestTitle(ownTitles.length ? ownTitles : collected.titles);
  if (table && (!bodyRow || !table.has(bodyRow))) {
    // Body-less legendary codes: the game names them from the body whose passives they carry.
    let bestScore = 0;
    for (const [row, rowCells] of table) {
      let score = 0;
      for (const slot of ["passive1", "passive2", "passive3", "passive4"]) {
        if (rowCells[slot]?.passive) score += points.get(passiveKey(rowCells[slot].passive)) || 0;
      }
      if (score > bestScore || (score && score === bestScore && /^leg_/.test(row) && !/^leg_/.test(bodyRow))) {
        bestScore = score;
        bodyRow = row;
      }
    }
    if (bestScore) title = classmodBodyTitle(naming, ctx, bodyRow) || title;
  }
  ctx.resolvedTitle = title;
  const cells = table?.get(bodyRow) || null;
  let prefix = "";
  if (cells) {
    let best = 0;
    let bestIndex = 99999;
    for (const slot of ["passive1", "passive2", "passive3", "passive4"]) {
      const entry = cells[slot];
      if (!entry?.passive) continue;
      const key = passiveKey(entry.passive);
      const pts = points.get(key) || 0;
      const idx = firstIndex.get(key) ?? 99999;
      if (pts > best || (pts && pts === best && idx < bestIndex)) {
        best = pts;
        bestIndex = idx;
        prefix = nexusText(entry.displayname);
      }
    }
  }
  return title ? joinName([prefix, title]) : "";
}

function nameEnhancement(naming, strategy, ctx, collected) {
  const stats = [];
  let core = "";
  const cores = [];
  for (const { row, part } of collected.rows) {
    if (/^part_core_/.test(row)) cores.push(row);
    else if (/^part_stat/.test(row)) stats.push({ row, slot: Number((part.key.match(/^part_stat(\d)?_/) || [])[1] || 1) });
  }
  stats.sort((a, b) => a.slot - b.slot);
  const combo = naming.tables.get("enhancementnamingstatcombinationstable");
  const words = [];
  if (stats.length >= 2 && combo) {
    const [a, b] = stats;
    words.push(nexusText(combo.get(a.row)?.[b.row] || combo.get(b.row)?.[a.row]));
  }
  const single = stats.length >= 3 ? stats[2] : stats.length === 1 ? stats[0] : null;
  if (single) {
    const hit = (strategy.singlestatnames || []).find((e) => String(e.firstattributename || "").toLowerCase() === single.row);
    words.push(hit ? nexusText(hit.namepart?.partname) : nexusText(combo?.get(single.row)?.single));
  }
  const coreTable = naming.tables.get("enhancementnamingcorecombinationstable");
  if (cores.length && coreTable) {
    core = nexusText(
      cores.length >= 2
        ? coreTable.get(cores[0])?.[cores[1]] || coreTable.get(cores[1])?.[cores[0]]
        : coreTable.get(cores[0])?.single
    );
  }
  // Core table names the item (headringer = Pounder; bouncepass + sequencer = Hat Trick).
  const title = core || bestTitle(collected.titles);
  ctx.resolvedTitle = title;
  return joinName([...words, title]);
}

function nameGeneric(ctx, collected) {
  const prefixes = [...collected.prefixes].sort((a, b) => b.priority - a.priority);
  const seen = new Set();
  const words = [];
  for (const p of prefixes) {
    const k = p.text.toLowerCase();
    if (seen.has(k)) continue;
    seen.add(k);
    words.push(p.text);
  }
  return joinName([...words, bestTitle(collected.titles)]);
}

/**
 * @param {object} statData   loadStatData() output (needs invRoots)
 * @param {object} naming     loadNamingData() output
 * @param {{set:string, partRefs:Array<{root:string,key:string}>, namingFactors?:object}} item
 * @returns {{ name: string, title: string, strategy: string }}
 */
function buildItemName(statData, naming, item) {
  const set = String(item?.set || "").toLowerCase();
  if (!statData?.invRoots || !naming || !set) return { name: "", title: "", strategy: "" };
  const ctx = assembleParts(statData, set, item.partRefs || []);
  const collected = collectNameParts(naming, ctx);
  const fallbackTitle = String(item.fallbackTitle || "").trim();
  if (!collected.titles.length && fallbackTitle) {
    collected.titles.push({ text: fallbackTitle, priority: 0 });
  }
  const title = bestTitle(collected.titles);
  // Manufacturer roots (ord_shield, tor_enhancement) inherit the shared root's strategy.
  let strategyRef = ctx.host?.root?.namingstrategydef;
  if (!strategyRef) {
    for (const part of ctx.parts) {
      strategyRef = statData.invRoots.get(part.root)?.root?.namingstrategydef;
      if (strategyRef) break;
    }
  }
  const strategyKey = refKey(strategyRef, "inv_name_strategy");
  const strategy = strategyKey ? naming.strategies.get(strategyKey) : null;
  const kind = String(strategy?.structtype || "");
  let name = "";
  if (/OakWeaponNamingStrategy/i.test(kind)) name = nameWeapon(naming, strategy, ctx, collected, item.namingFactors);
  else if (/HeavyWeaponNamingStrategy/i.test(kind)) name = nameHeavyWeapon(naming, strategy, ctx, collected);
  else if (/ShieldNamingStrategy/i.test(kind)) name = nameShield(naming, strategy, ctx, collected);
  else if (/ClassModNamingStrategy/i.test(kind)) name = nameClassmod(naming, strategy, ctx, collected);
  else if (/EnhancementNamingStrategy/i.test(kind)) name = nameEnhancement(naming, strategy, ctx, collected);
  else name = nameGeneric(ctx, collected);
  return { name, title: ctx.resolvedTitle ?? title, strategy: strategyKey };
}

module.exports = { loadNamingData, buildItemName };

};
modules["native_equipment_card"]=function(module,require){
"use strict";
const {reference} = require("./native_item_sources");
const {resolveStatModifierDisplayValue} = require("./stat_modifier_display");
const TYPES = new Set(["Shield","Ordnance","Repkit","Enhancement","Classmod","Class Mod"]);
const truth = value => value === true || value === "true";
function localized(value) {
  return String(value || "").replace(/^[^,]*,\s*[a-f0-9]{16,32},\s*/i,"");
}
function iconUrl(value) {
  const s = String(value || "");
  // serve skill glyphs from the extracted Cohtml pack via coui://.
  // Base-game Siren/etc. live under Game/uiresources; DLC under Game/DLC/*/uiresources
  // (protocol falls back into native_card_ui/DLC/*/uiresources).
  const asset = s.match(/'\/Game\/(?:DLC\/[^'/]+\/)?(uiresources\/[^']+)'/i)?.[1];
  if (asset) return "coui://" + asset.split(".")[0] + ".png";
  // Rare fallback when Nexus has no Game path (editor-only stems).
  const baseMatch =
    s.match(/\/([^/']+)\.\1'\s*$/i) ||
    s.match(/\/([^/'.]+)\.[^']*'\s*$/i);
  if (baseMatch) {
    const base = baseMatch[1];
    if (/augment/i.test(s) || /_augment_/i.test(base)) {
      return `sqbt-asset:///img/classmod-perks/${base}.png`;
    }
    if (/firmware/i.test(s) || /_firmware_/i.test(base)) {
      return `sqbt-asset:///img/classmod-firmware/${base}.png`;
    }
    if (/passive|Passives|skilltree|skill_tree/i.test(s) || /passive_/i.test(base)) {
      return `sqbt-asset:///img/classmod-passive/${base}.png`;
    }
  }
  return "";
}
/** White skill glyphs need .red/.blue/.green on the wrapper or they vanish on the card. */
function classmodTreeColor(...parts) {
  const hay = parts.map((p) => String(p || "").toLowerCase()).join(" ");
  if (!hay.trim()) return "blue";
  if (/(?:^|[^a-z])red(?:[^a-z]|$)|passive_red|_red_/.test(hay)) return "red";
  if (/(?:^|[^a-z])green(?:[^a-z]|$)|passive_green|_green_/.test(hay)) return "green";
  if (/(?:^|[^a-z])blue(?:[^a-z]|$)|passive_blue|_blue_/.test(hay)) return "blue";
  return "blue";
}
function classmodSkillName(data, skill, definition) {
  const tooltipKey = reference(skill?.tooltip, "uitooltipdata");
  const tooltip = tooltipKey ? data.uiTooltips?.get(tooltipKey) : null;
  return (
    localized(tooltip?.header) ||
    String(definition?.alias || skill?.name || "").trim()
  );
}
function classmodPerkStem(name) {
  const stem = String(name || "")
    .toLowerCase()
    .replace(/\[[^\]]+\]/g, "")
    .replace(/[^a-z0-9]+/g, "");
  return {
    legerdamain: "legerdemain",
    toothofnail: "toothandnail",
    fromgloamtoglow: "fromgloamtillglow",
  }[stem] || stem;
}
function classmodSkillIcon(skill, name) {
  const raw = String(skill?.icon || "");
  // Cowbell/C4SH coui paths are not in the extracted base UI pack. The editor
  // ships the same named skill glyphs, so use those instead of painting blanks.
  if (/\/DLC\/Cowbell\/|c4sh_passive_/i.test(raw)) {
    const stem = classmodPerkStem(name);
    if (stem) return `sqbt-asset:///img/classmod-perks/${stem}.png`;
  }
  return iconUrl(raw);
}
function buildEquipmentCard(card,data,api) {
  if (!data || !TYPES.has(card.item_type)) return null;
  const ctx = api.buildStatContext(data,{set:card.set,partKeys:card.part_keys,partRoots:card.part_roots,level:card.level,element:card.element});
  const missing = new Set(), values = {};
  const attr = ref => {
    const key = reference(ref,"attribute") || String(ref || "").toLowerCase();
    const value = api.resolveAttribute(key,ctx);
    if (value == null || Number.isNaN(value)) {missing.add(key);return null;}
    values[key] = value;return value;
  };
  const format = node => {
    if (!node) return "";
    if (/NumericDisplayValue/.test(node.structtype || "")) {
      // bShowStatModifier paints the InventoryStatModifier contribution (e.g.
      // Explosive +20.6%), not the fully resolved attribute.
      let value;
      if (truth(node.bshowstatmodifier)) {
        value = resolveStatModifierDisplayValue(node, ctx, reference);
        if (value == null) {
          missing.add(
            "modifier_display:" +
              (reference(node.attributedef, "attribute") || String(node.attributedef || ""))
          );
          return "—";
        }
      } else {
        value = attr(node.attributedef);
        if (value == null) return "—";
      }
      if (truth(node.bdisplayasoneminus)) value = 1 - value;
      // Reduction math expresses a multiplicative bonus as its fractional change.
      if (truth(node.bcalculatewithreductionmath) && value > 0) value -= 1;
      if (node.signstyle === "OppositeSign") value *= -1;
      if (node.signstyle === "Positive") value = Math.abs(value);
      if (node.signstyle === "Negative") value = -Math.abs(value);
      if (truth(node.bdisplayaspercentage)) value *= 100;
      // Unreal card values are floats. Deliberately overstacked modded items
      // overflow to Infinity and the live card paints that as "infM".
      if (value === Infinity) return "infM";
      if (value === -Infinity) return "-infM";
      if (node.roundingmode === "RoundToInt") value = Math.round(value);
      if (node.roundingmode === "FloorToInt") value = Math.floor(value);
      if (node.roundingmode === "CeilToInt") value = Math.ceil(value);
      const explicitDecimals=Number(node.maximumfractionaldigits),floatPrecision=Number(node.floatprecision);
      // Live cards usually paint whole percents (Amp drain 28%, not 27.5%).
      const decimals=Number.isFinite(explicitDecimals) ? explicitDecimals
        : Number.isFinite(floatPrecision) ? (truth(node.bdisplayaspercentage) ? Math.max(0,floatPrecision-1) : floatPrecision)
        : (truth(node.bdisplayaspercentage) ? 0 : 1);
      let text = value.toLocaleString("en-US",{
        minimumFractionDigits:Number.isFinite(floatPrecision) && !truth(node.bdisplayaspercentage)
          ? Math.max(0,Math.min(decimals,6)) : 0,
        maximumFractionDigits:Math.max(0,Math.min(decimals,6))
      });
      if (truth(node.bdisplayplussign) && value > 0) text = "+" + text;
      if (truth(node.bdisplayaspercentage)) text += "%";
      return truth(node.buseformattext) && node.formattext ? localized(node.formattext).replaceAll("$VALUE$",text) : text;
    }
    if (!/StringDisplayValue/.test(node.structtype || "")) {missing.add("display:"+(node.structtype || "unknown"));return "—";}
    let text = localized(node.formattext);
    const pairs = node.argsmap?.pairs || {};
    for (const row of Object.values(pairs)) if (row?.key && text.includes("{"+row.key+"}"))
      text = text.replaceAll("{"+row.key+"}",format(row.value));
    return text.replace(/\{[^{}]+\}/g,token=>{missing.add("argument:"+token);return "—";});
  };
  const condition = cond => {
    if (!cond?.attributedef) return true;
    const value = attr(cond.attributedef), compare = Number(cond.comparevalue || 0);
    if (value == null) return false;
    switch(cond.comparetype || "Equal") {
      case "Equal":return value===compare;case "NotEqual":return value!==compare;
      case "GreaterThan":return value>compare;case "GreaterOrEqual":return value>=compare;
      case "LessThan":return value<compare;case "LessOrEqual":return value<=compare;
      default:missing.add("condition:"+cond.comparetype);return false;
    }
  };
  const refs = [...ctx.assembled.uiStats.map(row=>row.reference)];
  const excluded = new Set();
  for(const row of ctx.assembled.aspects) {
    refs.push(...(row.definition.uistatstoinclude || []));
    for(const ref of row.definition.uistatstoexclude || []) excluded.add(reference(ref,"ui_stat"));
  }
  const groups = {};
  for(const key of new Set(refs.map(ref=>reference(ref,"ui_stat")))) {
    if(excluded.has(key))continue;
    const stat = data.uiStats.get(key);
    if(!stat){missing.add("ui_stat:"+key);continue;}
    if(!condition(stat.displaycondition))continue;
    const group = reference(stat.displaygroup,"ui_stat_group");
    (groups[group] ||= []).push({
      ident: key,
      image: iconUrl(stat.staticon),
      value: format(stat.statvalue),
      loc_text: format(stat.statlabel),
      comparison: "",
      comparison_id: String(stat.comparisonidentifier || "").trim(),
      tier: Number((String(key).match(/_(\d+)$/) || [])[1]) || 0,
      priority: Number(stat.sortingpriority || 0),
    });
  }
  for(const rows of Object.values(groups))rows.sort((a,b)=>a.priority-b.priority);
  // A repair kit's headline is the sum of its initial and timed healing. The
  // shared BalanceFormula evaluator's nonzero-offset behavior is not yet
  // validated, so use the two independently resolved native heal attributes.
  if (card.item_type === "Repkit" && groups.headline?.length) {
    const instant=attr("repair_kit_health_instant_value"),timed=attr("repair_kit_health_over_time_value");
    const total=instant == null || timed == null ? null : instant+timed;
    values.calc_ui_repair_kit_health_total=total;
    groups.headline[0].value=total == null ? "—" : Math.round(total).toLocaleString("en-US");
  }
  // Native class-mod parts add points to graph nodes. Preserve repeated tier
  // parts, but show one icon with their summed rank for each distinct node.
  const passives=new Map(),skillIcons=new Map();
  for(const tree of data.skillTrees?.values() || []) {
    const walk=node=>{
      if(!node || typeof node!=="object")return;
      if(node.progressgraph && node.tiers) for(const tier of node.tiers)
        for(const skill of tier.nodes || [])skillIcons.set(reference(node.progressgraph,"progress_graph")+":"+skill.name,{...skill,hunter:tree.vaulthuntername});
      for(const child of Object.values(node))if(typeof child==="object")walk(child);
    };
    walk(tree);
  }
  const graphNode=(graph,name,seen=new Set())=>{
    if(seen.has(graph))return {};
    seen.add(graph);
    const def=data.progressGraphs?.get(graph);
    if(!def)return {};
    const inherited=graphNode(reference(def.parent,"progress_graph"),name,seen);
    return {...inherited,...Object.values(def.nodes?.pairs || {}).find(row=>row?.key===name)?.value};
  };
  for(const row of ctx.assembled.aspects)if(/ClassModPassivesAspect/.test(row.definition.structtype || "")) {
    for(const passive of row.definition.passives || []) {
      const graph=reference(passive.progressgraph,"progress_graph"),key=graph+":"+passive.nodename;
      const skill=skillIcons.get(key),definition=graphNode(graph,passive.nodename);
      const points=Number(row.definition.points);
      if(!Number.isFinite(points)){missing.add("passive_points:"+key);continue;}
      if(!skill?.icon)missing.add("passive_icon:"+key);
      // Part id encodes tree colour (passive_blue_mid / passive_green_left / …).
      const color = classmodTreeColor(row.source, skill?.icon, definition.alias, passive.nodename, key);
      const skillName=classmodSkillName(data,skill,definition) || passive.nodename;
      const current=passives.get(key) || {ident:key,image:classmodSkillIcon(skill,skillName),name:skillName,points:0,hunter:skill?.hunter,comparison:color};
      current.points+=points;
      if(!current.comparison) current.comparison = color;
      passives.set(key,current);
    }
  }
  // In-game classmod cards show +N next to each skill icon (Trackstar-style).
  // Keep skill name so overflow (past the 3×3 glyph cap) can spill as text.
  if(passives.size)groups.primary=[...passives.values()].map(row=>({
    image:row.image,
    value:`+${Math.max(1,Math.min(5,row.points||1))}`,
    name:row.name || "",
    // Bound onto item_card_class_mod_inner_wrapper — tree colour for glyph + label.
    comparison:row.comparison || classmodTreeColor(row.image, row.name, row.ident) || "blue",
  }));
  // Price is an item formula, with every repeated part's native price modifier.
  const priceRef = ctx.assembled.sources.filter(row=>row.kind==="item").map(row=>row.definition.monetaryvalue?.attribute).filter(Boolean).at(-1);
  let price = priceRef ? attr(priceRef) : null;
  for(const ref of ctx.priceModAttrs) {
    const factor = attr(ref);
    price = price != null && factor != null ? price*factor : null;
  }
  if(price != null)price=Math.fround(Math.min(2147483647,Math.round(price)));
  const type = groups.typeline?.[0];
  return {groups,values,price,type_label:type?.value || card.item_type,thumbnail:type?.image || "",missing:[...missing]};
}
module.exports = {TYPES,buildEquipmentCard,localized,iconUrl,classmodTreeColor};

};
modules["native_item_sources"]=function(module,require){
"use strict";

// Native definition traversal shared by the offline calculator and diagnostics.
// This collects source data; it does not infer native selection/stacking rules.
function reference(value, table) {
  const match = String(value || "").match(new RegExp(`^${table}'([^']+)'$`, "i"));
  return match ? match[1].toLowerCase() : "";
}

function mergeDefinition(parent, child) {
  if (!parent || typeof parent !== "object" || Array.isArray(parent)) return structuredClone(child);
  const result = structuredClone(parent);
  for (const [key, value] of Object.entries(child || {})) {
    if (value && typeof value === "object" && !Array.isArray(value) && result[key] && typeof result[key] === "object" && !Array.isArray(result[key]))
      result[key] = mergeDefinition(result[key], value);
    else result[key] = structuredClone(value);
  }
  return result;
}

function resolveAspect(aspect, definitions, trail = []) {
  if (!aspect || typeof aspect !== "object") throw new Error("Missing aspect definition");
  const parent = reference(aspect.parent, "inv_aspect");
  if (!parent) return structuredClone(aspect);
  if (trail.includes(parent)) throw new Error(`Aspect inheritance cycle: ${[...trail, parent].join(" -> ")}`);
  if (!definitions.has(parent)) throw new Error(`Missing inherited aspect: ${parent}`);
  return mergeDefinition(resolveAspect(definitions.get(parent), definitions, [...trail, parent]), aspect);
}

function collectItemSources(data, {set, partKeys, partRoots}) {
  const sources = [], errors = [];
  const host = String(set || "").toLowerCase();
  function inheritedPart(definition, trail = []) {
    const base = reference(definition.basecomposition, "inv");
    if (!base) return definition;
    if (trail.includes(base)) throw new Error(`Composition inheritance cycle: ${[...trail, base].join(" -> ")}`);
    const split = base.indexOf(".");
    const parent = data.invRoots.get(base.slice(0, split))?.parts.get(base.slice(split + 1));
    if (!parent) throw new Error(`Missing base composition: ${base}`);
    const parentMerged = inheritedPart(parent, [...trail, base]);
    const merged = mergeDefinition(parentMerged, definition);
    // Composition stacks aspects. mergeDefinition replaces arrays, which drops
    // legendary Shield_Rarity_Init (and similar) when a unique comp only adds
    // Material/wear aspects on top of energy_shield.comp_05_legendary.
    const parentAspects = Array.isArray(parentMerged.aspects) ? parentMerged.aspects : [];
    const childAspects = Array.isArray(definition.aspects) ? definition.aspects : [];
    if (parentAspects.length || childAspects.length) {
      merged.aspects = [
        ...parentAspects.map((row) => structuredClone(row)),
        ...childAspects.map((row) => structuredClone(row)),
      ];
    }
    return merged;
  }
  function rootChain(key, trail = []) {
    if (trail.includes(key)) {errors.push(`Item inheritance cycle: ${[...trail, key].join(" -> ")}`); return;}
    const row = data.invRoots.get(key)?.root;
    if (!row) {errors.push(`Missing item definition: ${key}`); return;}
    const base = reference(row.basetype, "inv");
    if (base) rootChain(base, [...trail, key]);
    sources.push({kind: "item", id: key, definition: row});
  }
  rootChain(host);
  // Each typed part retains its own definition scope. Foreign parts do not
  // turn the host into an additional weapon/manufacturer. Never use a Set here.
  for (let index = 0; index < (partKeys || []).length; index++) {
    const root = String(partRoots?.[index] || host).toLowerCase();
    const key = String(partKeys[index] || "").toLowerCase();
    const definition = data.invRoots.get(root)?.parts.get(key);
    if (!definition) {errors.push(`Missing part definition: ${root}.${key} (serial position ${index})`); continue;}
    try { sources.push({kind: "part", id: `${root}.${key}`, index, root, key, definition: inheritedPart(definition)}); }
    catch (error) { errors.push(error.message); }
  }
  return {sources, errors};
}

function resolveStatDefinition(key, definitions, trail = []) {
  key = String(key).toLowerCase();
  if (trail.includes(key)) throw new Error(`Stat inheritance cycle: ${[...trail, key].join(" -> ")}`);
  const row = definitions.get(key);
  if (!row) throw new Error(`Missing stat definition: ${key}`);
  const parent = reference(row.parent, "inv_stat");
  const base = parent ? resolveStatDefinition(parent, definitions, [...trail, key]) : {attributes: new Map(), categories: new Map(), lineage: []};
  // Nexus subtable records are keyed patches: Order's base multiplier augments
  // Weapon's damage definition, rather than replacing that entire definition.
  for (const [field, inner] of [["attributes", "attribute"], ["categories", "category"]]) {
    for (const wrapper of row[field]?.[inner] || []) {
      for (const [name, value] of Object.entries(wrapper)) {
        const id = name.toLowerCase();
        base[field].set(id, mergeDefinition(base[field].get(id), value));
      }
    }
  }
  base.lineage.push(key);
  return base;
}

/**
 * FirmwareAspect rows carry firmware'fw_*' but no uistatstoinclude. Live cards
 * still paint the Firmware widget from matching ui_stat comparison ids — inject
 * those keys so offline equipment/guns get the same firmware group.
 */
function firmwareIdFromAspect(definition) {
  if (!definition || typeof definition !== "object") return "";
  if (!/FirmwareAspect/i.test(String(definition.structtype || ""))) return "";
  const raw =
    reference(definition.firmware, "firmware") ||
    String(definition.firmware || "")
      .replace(/^firmware'/i, "")
      .replace(/'$/, "")
      .trim()
      .toLowerCase();
  if (!raw) return "";
  return raw.startsWith("fw_") ? raw : `fw_${raw}`;
}

function firmwareUiStatKeys(definition, data) {
  const fwId = firmwareIdFromAspect(definition);
  if (!fwId) return [];
  const keys = [];
  const seen = new Set();
  // Prefer explicit ui_stat refs from Nexus-Data-Firmware* tiers when bundled.
  const fwRow = data?.firmware?.get?.(fwId);
  if (fwRow && Array.isArray(fwRow.bonusaugmentdefs)) {
    for (const tier of fwRow.bonusaugmentdefs) {
      const ref = reference(tier?.uistat, "ui_stat") || String(tier?.uistat || "")
        .replace(/^ui_stat'/i, "")
        .replace(/'$/, "")
        .trim()
        .toLowerCase();
      if (ref && !seen.has(ref)) {
        seen.add(ref);
        keys.push(ref);
      }
    }
  }
  if (!data?.uiStats) return keys;
  for (const [key, stat] of data.uiStats) {
    if (String(stat?.comparisonidentifier || "").trim().toLowerCase() !== fwId) continue;
    if (seen.has(key)) continue;
    seen.add(key);
    keys.push(key);
  }
  return keys;
}

function assembleItemDefinitions(data, item) {
  const {sources, errors} = collectItemSources(data, item);
  const aspects = [], uiStats = [];
  let statKey = "", namingStrategy = "";
  for (const source of sources) {
    // Only the host's inheritance chain supplies item-level configuration.
    // Part definitions contribute their own aspects and UI stat references.
    if (source.kind === "item") {
      statKey = reference(source.definition.stats, "inv_stat") || statKey;
      namingStrategy = reference(source.definition.namingstrategydef, "inv_name_strategy") || namingStrategy;
    }
    for (const uiStat of source.definition.uistats || []) uiStats.push({source: source.id, reference: uiStat});
    for (const [index, aspect] of (source.definition.aspects || []).entries()) {
      try {
        const definition = resolveAspect(aspect, data.invAspects);
        // Expand templates after inheritance: a child can change just the row
        // while inheriting the table, columns and template-enabled flag.
        if (String(definition.battributeeffecttemplateset).toLowerCase() === "true") {
          const tablePatch = definition.attributeeffecttemplate?.modifiervalue?.datatablevalue;
          if (tablePatch) {
            // Nexus mis-wires some legendary uniques (Triple Bypass → Unique_AdrenalinePump
            // Healing_Scale 0.25). Prefer Unique_<stem> from part_augment_unique_<stem>
            // when that row exists on Table_RepKit_Uniques.
            const patched = { ...tablePatch };
            const srcId = String(source.id || "").toLowerCase();
            const m = srcId.match(/(?:^|\.)part_augment_unique_([a-z0-9_]+)$/);
            const tableName = String(patched.datatable || "").toLowerCase();
            if (m && /table_repkit_uniques/.test(tableName)) {
              const want = `unique_${m[1]}`;
              const table = data.tables && data.tables.get("table_repkit_uniques");
              const cur = String(patched.rowname || "").toLowerCase();
              if (table && table.has(want) && cur.startsWith("unique_") && cur !== want) {
                patched.rowname = want;
              }
            }
            const patch = (node) => {
              if (!node || typeof node !== "object") return;
              if (node.datatablevalue) node.datatablevalue = { ...node.datatablevalue, ...patched };
              for (const [key, child] of Object.entries(node)) {
                if (key !== "datatablevalue") patch(child);
              }
            };
            patch(definition.attributeeffects);
            patch(definition.usemodeattributeeffects);
          }
        }
        // FirmwareAspect has no uistatstoinclude in Nexus — synthesize the widget rows.
        const fwKeys = firmwareUiStatKeys(definition, data);
        if (fwKeys.length) {
          const existing = Array.isArray(definition.uistatstoinclude)
            ? definition.uistatstoinclude.map((ref) => reference(ref, "ui_stat") || String(ref || "").toLowerCase())
            : [];
          const seen = new Set(existing.filter(Boolean));
          const merged = Array.isArray(definition.uistatstoinclude)
            ? [...definition.uistatstoinclude]
            : [];
          for (const key of fwKeys) {
            if (seen.has(key)) continue;
            seen.add(key);
            merged.push(`ui_stat'${key}'`);
          }
          definition.uistatstoinclude = merged;
        }
        aspects.push({source: source.id, serialIndex: source.index ?? null, aspectIndex: index, definition});
      } catch (error) { errors.push(`${source.id}: ${error.message}`); }
    }
  }
  let stats = null;
  if (statKey) {
    try { stats = resolveStatDefinition(statKey, data.invStats); }
    catch (error) { errors.push(error.message); }
  } else errors.push("Missing item stat configuration");
  // All candidates remain present with their native selection priorities and
  // use-mode masks. This stage must not guess which conflicting behaviors win.
  return {sources, aspects, uiStats, statKey, stats, namingStrategy, errors};
}

module.exports = {
  reference,
  mergeDefinition,
  resolveAspect,
  collectItemSources,
  resolveStatDefinition,
  assembleItemDefinitions,
  firmwareIdFromAspect,
  firmwareUiStatKeys,
};

};
modules["native_stat_context"]=function(module,require){
"use strict";

const {assembleItemDefinitions} = require("./native_item_sources");
const {collectStatModifiers} = require("./native_stat_modifiers");

function className(ref) { return String(ref || "").split(".").pop().replace(/'$/, ""); }
function attrKey(ref) {
  if (ref == null) return "";
  const s = String(ref);
  const m = s.match(/attribute'([^']+)'/i) || s.match(/^'?([^']+)'?$/);
  return String(m ? m[1] : s).trim().toLowerCase();
}
function propertyValue(object, propertyPath) {
  let value = object;
  for (const part of String(propertyPath || "").split(".")) {
    if (!value || typeof value !== "object") return undefined;
    const key = Object.keys(value).find(key => key.toLowerCase() === part.toLowerCase());
    if (key == null) return undefined;
    value = value[key];
  }
  return value;
}

/** primary / secondary / both for each InventoryAugmentAspect tag on assembled parts. */
function collectAugmentModes(assembled) {
  const sideBySource = new Map();
  for (const source of assembled.sources || []) {
    if (source.kind !== "part") continue;
    const def = source.definition || {};
    let side = "";
    if (def.primary_augment || (def.addtags || []).some((row) => row && row.primary_augment != null)) {
      side = "primary";
    } else if (def.secondary_augment || (def.addtags || []).some((row) => row && row.secondary_augment != null)) {
      side = "secondary";
    } else if (/_primary$/i.test(String(source.key || ""))) {
      side = "primary";
    } else if (/_secondary$/i.test(String(source.key || ""))) {
      side = "secondary";
    }
    if (side) sideBySource.set(source.id, side);
  }
  const modes = new Map();
  for (const row of assembled.aspects || []) {
    const tag = String(row.definition?.augment?.tag || "").trim().toLowerCase();
    if (!tag) continue;
    const side = sideBySource.get(row.source);
    if (!side) continue;
    const prev = modes.get(tag);
    if (!prev) modes.set(tag, side);
    else if (prev !== side) modes.set(tag, "both");
  }
  return modes;
}

/** Install OverrideBaseValue mods from def_globals_shield.shieldaugmentpartdata. */
function installShieldAugmentValues(ctx, data, api) {
  const rows = data.globals?.get("def_globals_shield")?.shieldaugmentpartdata;
  if (!Array.isArray(rows) || !ctx.augmentModes?.size) return;
  for (const row of rows) {
    const tag = String(row?.tagname || "").trim().toLowerCase();
    const mode = ctx.augmentModes.get(tag);
    if (!mode) continue;
    const attr = attrKey(row.attributetomodify);
    if (!attr) continue;
    const node = mode === "both"
      ? row.bothpartsvalue
      : mode === "secondary"
        ? row.secondarypartvalue
        : row.primarypartvalue;
    const value = api.resolveValueNode(node, ctx);
    if (!Number.isFinite(value)) {
      ctx.unresolved.push({source: `augment:${tag}`, attribute: attr, reason: "augment_value"});
      continue;
    }
    api.addModifier(ctx.modifiers, row.attributetomodify, row.modifiertype || "OverrideBaseValue", value);
  }
  // Element Resist row reads InventoryStatsContainer offline as null. When a
  // Resistant augment is present, mirror its magnitude onto the compare attr so
  // the Element group paints (same number the Resistant secondary describes).
  if (ctx.augmentModes.has("unv_resistant")) {
    const resist = api.resolveValueNode({attribute: "attribute'shield_unv_resistant_value'"}, ctx);
    if (Number.isFinite(resist)) {
      api.addModifier(
        ctx.modifiers,
        "attribute'shield_elemental_damage_reduction'",
        "OverrideBaseValue",
        Math.abs(resist)
      );
    }
  }
  ctx.cache.clear();
}

function createNativeContext(data, item, api) {
  const assembled = assembleItemDefinitions(data, item);
  const hasRepairBehavior = assembled.aspects.some(row =>
    /WeaponBehavior_Repair/.test(String(row.definition?.behavior?.behaviorclass || ""))
  );
  const ctx = {
    tables:data.tables, attributes:data.attributes, statusDefaults:data.statusDefaults,
    globals:data.globals, element:String(item.element || "").toLowerCase(), cache:new Map(), resolving:new Set(),
    injected:{
      weapon_level:Number(item.level),
      weapon_wear:0,
      weapon_rust:0,
      weapon_dirt:0,
      weapon_sun_damage:0,
      // GbxCondition_WeaponPartValue Reload=4 selects the CoV repair/overheat
      // branch. The extracted condition is non-numeric, so derive it from the
      // selected native repair behavior.
      ...(hasRepairBehavior ? {weapon_reload_four:1} : {}),
    },
    // The additive critical property starts at zero in the captured native
    // DamageModifierData; item and stat modifiers then contribute separately.
    propertyBases:new Map([
      ["weapon_damage_modifier_add_critical_hit",0],
      ["weapon_shot_cost",1],
      ["weapon_projectile_per_shot",1],
      // BurstFireDelay is often absent on FireProjectile defs; null breaks
      // weapon_burst_fire_rate (= auto_burst_count / (... + delay)) and blanks
      // the Fire Rate row even when weapon_fire_rate resolves correctly.
      ["weapon_burst_fire_delay",0],
    ]),
    modifiers:new Map(), namingModifiers:new Map(), priceModAttrs:[], assembled, errors:[...assembled.errors], unresolved:[],
    augmentModes: collectAugmentModes(assembled),
  };
  // Shield Capacity/Amp/Resistant (etc.) ScaleMultiply refs resolve through
  // InventoryAugmentAttributeValueResolver — seed those OverrideBaseValues
  // before part attributeeffects are evaluated.
  installShieldAugmentValues(ctx, data, api);
  const priorities = Object.fromEntries(Object.entries(data.behaviorRules?.enums?.EInventoryAspectSelectionPriority || {})
    .map(([value,name]) => [name,Number(value)]));
  const priority = row => priorities[row.definition.selectionpriority || "Default"] ?? 0;
  const parents = data.behaviorRules?.behaviorParents || {};
  const itemClass = assembled.sources.filter(row=>row.kind==="item").map(row=>className(row.definition.class)).filter(Boolean).at(-1);
  const itemDefaults = data.equipmentDefaults?.classes?.[itemClass];
  if (itemDefaults) for (const [key,attribute] of data.attributes) {
    const resolver = className(attribute.context?.structtype);
    const relevant = resolver === "InventoryContextResolver" || resolver === "ShieldAttributeContextResolver" && itemClass === "Shield"
      || resolver === "RepairKitContextResolver" && itemClass === "RepairKit" || resolver === "EnhancementContextResolver" && itemClass === "Enhancement";
    const property = String(attribute.value?.property?.propertypath || "").toLowerCase();
    if(relevant && Number.isFinite(itemDefaults[property]))ctx.propertyBases.set(key,itemDefaults[property]);
  }
  function isA(child, parent) {
    const seen = new Set();
    while (child && !seen.has(child)) {
      if (child === parent) return true;
      seen.add(child); child = parents[child];
    }
    return false;
  }
  const aspects = assembled.aspects.filter(row => !Number(row.definition.usemodebitmask || 0) || Number(row.definition.usemodebitmask) & 1);
  const behaviorCandidates = aspects.filter(row => row.definition.behavior && row.definition.bremovefromusemodes !== "true")
    .sort((a,b) => priority(b)-priority(a));
  // Primary use modes select the first highest-priority behavior. Attribute
  // contexts resolve through its actual extracted class inheritance.
  for (const [key, attribute] of data.attributes) {
    if (!/PropertyValueResolver/.test(attribute.value?.structtype || "")) continue;
    const wanted = className(attribute.context?.behaviortypetofurtherresolveto);
    if (!wanted) continue;
    const matches = behaviorCandidates.filter(row => isA(className(row.definition.behavior.behaviorclass), wanted)
      && propertyValue(row.definition.behavior,attribute.value.property?.propertypath) !== undefined);
    if (!matches.length) continue;
    // Prefer the highest resolved property value across matching behaviors.
    // Taking only the first priority match left multi-pellet barrels stuck at 1
    // when a secondary fire / underbarrel also exposed ProjectilesPerShot.
    let best = null;
    let bestSource = null;
    for (const candidate of matches) {
      const node = propertyValue(candidate.definition.behavior,attribute.value.property.propertypath);
      const value = api.resolveValueNode(node,ctx);
      if (!Number.isFinite(value)) continue;
      if (best == null || value > best) {
        best = value;
        bestSource = candidate.source;
      }
    }
    if (best != null) ctx.propertyBases.set(key,best);
    else ctx.unresolved.push({source:bestSource || matches[0].source,attribute:key,reason:"behavior_value"});
    ctx.cache.clear();
  }
  // Attribute effects are applied in native aspect-priority order. Keep every
  // occurrence; later lower-priority override effects remain meaningful.
  const effects = [];
  for (const row of [...aspects].sort((a,b) => priority(b)-priority(a))) {
    for (const effect of row.definition.attributeeffects || []) effects.push({...effect,source:row.source});
    for (const mode of row.definition.usemodeattributeeffects || []) {
      if (mode.usemodebitmask != null && !(Number(mode.usemodebitmask) & 1)) continue;
      for (const effect of mode.attributeeffects || []) effects.push({...effect,source:row.source});
    }
  }
  // Resolve initialization values against the unmodified weapon, then install
  // the modifiers together. This avoids order-dependent cache contamination.
  //
  // Skip WeaponType_Init Damage_Scale → weapon_damage. That ScaleMultiply is
  // authored on the type root (Shotgun = 1.25, Sniper = 1.05, …) but live item
  // cards do not include it — applying it here overshoots in-game Damage/DPS
  // by exactly that factor (4523 vs 3618 on shotguns).
  const isTypeInitDamageScale = (effect) => {
    const dt = effect?.modifiervalue?.datatablevalue;
    if (!dt || typeof dt !== "object") return false;
    const table = String(dt.datatable || "").toLowerCase();
    const col = String(dt.columnname || "").toLowerCase();
    const attr = String(effect.attributetomodify || "").toLowerCase();
    return /weapontype_init/.test(table) && /^damage_scale/.test(col) && /weapon_damage'/.test(attr);
  };
  const resolved = effects.map(effect => ({...effect,value:api.resolveValueNode(effect.modifiervalue,ctx)}));
  for (const effect of resolved) {
    if (isTypeInitDamageScale(effect)) {
      // Item names still rate Damage against the type scale (Shotgun 1.25).
      if (Number.isFinite(effect.value)) api.addModifier(ctx.namingModifiers, effect.attributetomodify, effect.modifiertype, effect.value);
      continue;
    }
    if (Number.isFinite(effect.value)) {
      // Nexus dumps omit ModifierType on repair_kit_augment_attr_init.
      // Unique table scales are ScaleAdd (0 = no-op, 0.25 = +25%, 1.5 duration → 6→15s).
      let modType = effect.modifiertype;
      if (!modType) {
        const attr = String(effect.attributetomodify || "").toLowerCase();
        const table = String(effect.modifiervalue?.datatablevalue?.datatable || "").toLowerCase();
        if (
          /table_repkit_uniques|repkit_augmentdata/.test(table) &&
          /repair_kit_(?:health|duration|cooldown)'/.test(attr)
        ) {
          modType = "ScaleAdd";
        }
      }
      api.addModifier(ctx.modifiers, effect.attributetomodify, modType || effect.modifiertype, effect.value);
      api.addModifier(ctx.namingModifiers, effect.attributetomodify, modType || effect.modifiertype, effect.value);
    }
    else ctx.unresolved.push({source:effect.source,attribute:effect.attributetomodify,reason:"modifier_value"});
  }
  ctx.cache.clear();
  ctx.statModifiers = collectStatModifiers(assembled,data,node => api.resolveValueNode(node,ctx));
  for (const modifier of ctx.statModifiers.modifiers) {
    api.addModifier(ctx.modifiers,modifier.attributetomodify,modifier.modifiertype,modifier.modifiervalue.constant);
    api.addModifier(ctx.namingModifiers,modifier.attributetomodify,modifier.modifiertype,modifier.modifiervalue.constant);
  }
  ctx.errors.push(...ctx.statModifiers.errors);
  for (const source of assembled.sources) {
    const price = source.definition.monetaryvaluemodifier;
    if (price?.attribute) ctx.priceModAttrs.push(price.attribute);
  }
  ctx.cache.clear();
  return ctx;
}

module.exports = {createNativeContext,className,propertyValue};

};
modules["native_stat_modifiers"]=function(module,require){
"use strict";

const {reference} = require("./native_item_sources");

// Native StatModifierAspect -> inv_stat conversion. This is separate from
// behavior selection and character/equipment buffs. The supplied resolver must
// read extracted table cells; missing inputs remain errors rather than zeroes.
function collectStatModifiers(assembled, data, resolveValue, useMode = 0) {
  const errors = [], ignored = [], points = new Map(), modifiers = [];
  const pointGroups = new Map([["inventory",new Map()],["use_mode",new Map()]]);
  const mask = 1 << useMode;
  const rarityKeys = [...new Set(assembled.sources.map(source => reference(source.definition.rarity, "rarity")).filter(Boolean))];
  let rarityScale = null;
  const rarityScales = [];
  for (const rarityKey of rarityKeys) {
    const rarity = data.rarities.get(rarityKey);
    const handle = rarity?.raritybalancetablerowhandle;
    const scale = handle && rarity.statmultipliercolumnname
      ? resolveValue({datatablevalue:{...handle,columnname:rarity.statmultipliercolumnname}}) : null;
    if (!Number.isFinite(scale)) errors.push(`Missing rarity stat scale: ${rarityKey}`);
    else rarityScales.push(scale);
  }
  if (rarityScales.length && new Set(rarityScales).size === 1 && !errors.length) rarityScale = rarityScales[0];
  else errors.push("Missing or conflicting rarity stat scales");
  for (const row of assembled.aspects) {
    const aspect = row.definition;
    const useModeMask = Number(aspect.usemodebitmask || 0);
    if (useModeMask && !(useModeMask & mask)) continue;
    const group = pointGroups.get(useModeMask ? "use_mode" : "inventory");
    for (const modifier of aspect.statmodifiers || []) {
      const tag = String(modifier.stattagname || "").toLowerCase();
      if (!tag || tag === "none") {ignored.push({source:row.source,reason:"No stat tag"}); continue;}
      const value = resolveValue(modifier.modifiervalue);
      if (!Number.isFinite(value)) {errors.push(`Unresolved stat amount: ${row.source}:${tag}`); continue;}
      points.set(tag, (points.get(tag) || 0) + value);
      group.set(tag, (group.get(tag) || 0) + value);
    }
  }
  if (!assembled.stats) errors.push("Missing native stat definition");
  // Inventory-wide and use-mode stat bonuses form separate conversions. The
  // mixed Ichor native reference verifies their products for damage and radius;
  // flattening the points first loses both multipliers' cross term.
  if (Number.isFinite(rarityScale)) for (const [group,groupPoints] of pointGroups) for (const [key, definition] of assembled.stats?.attributes || []) {
    const stat = String(definition.stat || "").toLowerCase();
    const amount = groupPoints.get(stat);
    if (amount == null || amount === 0) continue;
    const scalar = resolveValue(definition.stattoattributemodifierscalar);
    const base = definition.basemultiplier == null ? 1 : resolveValue(definition.basemultiplier);
    if (!Number.isFinite(scalar) || !Number.isFinite(base)) {errors.push(`Missing stat conversion: ${key}`); continue;}
    const type = definition.modifiertype || "ScaleMultiply";
    const delta = amount * rarityScale * scalar * base;
    const zeroIsBetter = String(definition.bzeroisbetter).toLowerCase() === "true";
    const additive = ["PreAdd", "PostAdd", "ScaleAdd"].includes(type);
    const value = additive ? (zeroIsBetter ? -delta : delta) : Math.max(0, 1 + (zeroIsBetter ? -delta : delta));
    if (!definition.definition) {errors.push(`Missing attribute for stat: ${key}`); continue;}
    // The read-only Roulette reference has zero spread/sway when stat points
    // exceed the zero-is-better range, rather than a negative property value.
    modifiers.push({key,group,stat,amount,rarityScale,scalar,base,attributetomodify:definition.definition,
      modifiertype:type,modifiervalue:{constant:value},roundingMode:definition.roundingmode || "None"});
  }
  return {rarity:rarityKeys[0] || "",rarityScale,points,pointGroups,modifiers,ignored,errors};
}

module.exports = {collectStatModifiers};

};
modules["serial_card_stats"]=function(module,require){
"use strict";

/**
 * Phase B — offline weapon card stats from mined Nexus data only.
 *
 * Game paths mirrored (do not invent):
 * - BalanceFormulaValueResolver: Multiplier * (Level ^ Power) * Scalar + Offset
 *   (Gbx ValueFormula; field wiring from Nexus attribute defs)
 * - PropertyValueResolver leaves from assembled part behaviors (FireRate, Damage, …)
 * - inv_aspect attributeeffecttemplate expansion (Resident column→attribute maps)
 * - GbxExpressionValueResolver / GbxConditionalAttributeValueResolver from attribute JSON
 * - weapon_dps_estimate expression from Nexus-Data-attribute0.json
 *
 * Leaves null when a required mined resolver/input cannot be evaluated.
 */




const GUN_TYPES = new Set([
  "Pistol",
  "Shotgun",
  "Assault Rifle",
  "SMG",
  "Sniper",
  "Heavy Weapon",
  "Heavy Gun Ordnance"
]);

function readJson(filePath) {
  try {
    if (!filePath || !fs.existsSync(filePath)) return null;
    return JSON.parse(fs.readFileSync(filePath, "utf8"));
  } catch {
    return null;
  }
}

function attrKey(ref) {
  if (ref == null) return "";
  const s = String(ref);
  const m = s.match(/attribute'([^']+)'/i) || s.match(/^'?([^']+)'?$/);
  return String(m ? m[1] : s).trim().toLowerCase();
}

function aspectKey(ref) {
  if (ref == null) return "";
  const s = String(ref);
  const m = s.match(/inv_aspect'([^']+)'/i);
  return String(m ? m[1] : s).trim().toLowerCase();
}

function normalizeDatatableName(ref) {
  if (!ref || typeof ref !== "string") return "";
  return ref.replace(/^gbx_ue_data_table'/i, "").replace(/'$/, "").trim();
}

function parseNum(x) {
  if (x == null || x === "") return NaN;
  if (typeof x === "number" && Number.isFinite(x)) return x;
  const n = parseFloat(String(x));
  return Number.isFinite(n) ? n : NaN;
}

function unwrapNexus(value) {
  if (Array.isArray(value)) return value.map(unwrapNexus);
  if (!value || typeof value !== "object") return value;
  if (Object.prototype.hasOwnProperty.call(value, "__typeFlags") && Object.prototype.hasOwnProperty.call(value, "value")) {
    return unwrapNexus(value.value);
  }
  const out = {};
  for (const [k, v] of Object.entries(value)) out[k] = unwrapNexus(v);
  return out;
}

function loadKeyedRecords(legitItems, filePrefix, rootKey) {
  const map = new Map();
  if (!legitItems || !fs.existsSync(legitItems)) return map;
  for (const name of fs.readdirSync(legitItems)) {
    if (!name.startsWith(filePrefix) || !name.endsWith(".json")) continue;
    const payload = readJson(path.join(legitItems, name));
    if (!payload) continue;
    const roots = rootKey ? [rootKey] : Object.keys(payload);
    for (const rk of roots) {
      const block = payload[rk];
      if (!block || !Array.isArray(block.records)) continue;
      for (const rec of block.records) {
        for (const ent of rec.entries || []) {
          if (!ent || typeof ent !== "object") continue;
          for (const [k, v] of Object.entries(ent)) {
            if (k.startsWith("__") || v == null) continue;
            // DLC reference-only records must not erase a concrete base row.
            if (typeof v !== "object" || Array.isArray(v)) continue;
            const fields = Object.keys(v).filter(field => !field.startsWith("__") && field !== rk);
            if (!fields.length && map.has(String(k).toLowerCase())) continue;
            map.set(String(k).toLowerCase(), v);
          }
        }
      }
    }
  }
  return map;
}

/** Firmware shards are typed wrappers; unwrap for name / tier lookups. */
function loadFirmwareRecords(legitItems) {
  const raw = loadKeyedRecords(legitItems, "Nexus-Data-Firmware", "firmware");
  const map = new Map();
  for (const [key, row] of raw) {
    map.set(key, unwrapNexus(row));
  }
  return map;
}

function localizedFirmwareName(value) {
  const text = String(value || "");
  const parts = text.split(",");
  if (parts.length >= 3 && /^\s*[0-9A-Fa-f]{32}\s*$/.test(parts[1] || "")) {
    return parts.slice(2).join(",").trim();
  }
  return text.replace(/^[^,]*,\s*[a-f0-9]{16,32},\s*/i, "").trim();
}

function firmwareMetaFromTable(firmwareMap, fwId) {
  if (!firmwareMap || !fwId) return null;
  const row = firmwareMap.get(String(fwId).toLowerCase());
  if (!row || typeof row !== "object") return null;
  const name = localizedFirmwareName(row.name) || "";
  const tiers = Array.isArray(row.bonusaugmentdefs) ? row.bonusaugmentdefs.length : 0;
  const uiKeys = [];
  for (const tier of row.bonusaugmentdefs || []) {
    const ref = String(tier?.uistat || "").match(/^ui_stat'([^']+)'$/i);
    if (ref) uiKeys.push(ref[1].toLowerCase());
  }
  return {name, tierCount: Math.max(1, Math.min(3, tiers || 1)), uiKeys, id: String(fwId).toLowerCase()};
}

function loadDatatables(legitItems, rowDefaultsPath) {
  /** @type {Map<string, Map<string, Record<string, number>>>} */
  const tables = new Map();
  const rowDefaults = readJson(rowDefaultsPath || path.join(legitItems, "native_table_row_defaults.json"))?.definitions || {};
  const raw = loadKeyedRecords(legitItems, "Nexus-Data-gbx_ue_data_table", "gbx_ue_data_table");
  for (const [tableName, entry] of raw) {
    const rows = new Map();
    const rowStruct = rowDefaults[String(entry.row_struct || "").toLowerCase()] || {};
    const floatColumns = new Set((rowStruct.properties || [])
      .filter(property => property.Type === "FloatProperty")
      .map(property => normalizeDatatableColumnKey(property.Name) || String(property.Name).toLowerCase()));
    for (const row of entry.data || []) {
      if (!row || row.row_name == null) continue;
      // Cooked Nexus rows omit cells equal to their Unreal row-struct default.
      // Populate only defaults actually extracted from that exact struct.
      // Track which keys came from the sparse row so ModifierValue Constant can
      // win when a column was omitted (see resolveValueNode).
      const cells = {};
      const explicit = new Set();
      const defaults = rowStruct.defaults || {};
      for (const [ck, cv] of Object.entries(defaults)) {
        if (typeof cv === "number" && Number.isFinite(cv)) cells[normalizeDatatableColumnKey(ck) || String(ck).toLowerCase()] = cv;
      }
      const rv = row.row_value || {};
      for (const [ck, cv] of Object.entries(rv)) {
        const n = parseNum(cv);
        if (!Number.isNaN(n)) {
          const key = normalizeDatatableColumnKey(ck) || String(ck).toLowerCase();
          cells[key] = n;
          explicit.add(key);
        }
      }
      for (const key of floatColumns) if (Object.hasOwn(cells, key)) cells[key] = Math.fround(cells[key]);
      cells.__explicit = explicit;
      rows.set(String(row.row_name).toLowerCase(), cells);
    }
    tables.set(tableName.toLowerCase(), rows);
  }
  return tables;
}

function loadInvRoots(legitItems) {
  /** @type {Map<string, { root: object, parts: Map<string, object> }>} */
  const bySet = new Map();
  if (!legitItems || !fs.existsSync(legitItems)) return bySet;

  const ensure = (rootKey) => {
    const key = String(rootKey || "").toLowerCase();
    if (!key) return null;
    if (!bySet.has(key)) bySet.set(key, { root: null, parts: new Map() });
    return bySet.get(key);
  };

  const ingestDeps = (bucket, entry) => {
    if (!bucket) return;
    for (const dep of entry.__dep_entries || []) {
      if (!dep || typeof dep !== "object") continue;
      for (const [pk, part] of Object.entries(dep)) {
        if (
          pk.startsWith("__")
          || pk === "depTableName"
          || pk === "depTableId"
          || pk === "depIndex"
        ) {
          continue;
        }
        if (!part || typeof part !== "object") continue;
        const partKey = String(pk).toLowerCase();
        if (!bucket.parts.has(partKey)) bucket.parts.set(partKey, part);
      }
    }
  };

  for (const name of fs.readdirSync(legitItems)) {
    if (!name.startsWith("Nexus-Data-inv") || !name.endsWith(".json")) continue;
    if (name.includes("inv_name") || name.includes("inv_stat") || name.includes("inv_custom")) continue;
    const payload = readJson(path.join(legitItems, name));
    const records = (((payload || {}).inv || {}).records) || [];
    for (const rec of records) {
      for (const entry of rec.entries || []) {
        if (!entry || typeof entry !== "object") continue;
        // Live root body (ord_ps: { ... }) and null wrappers (ord_ps: null + __dep_entries)
        // both carry part aspects; uniques like Roulette live on the null wrappers.
        for (const [k, v] of Object.entries(entry)) {
          if (k.startsWith("__")) continue;
          const bucket = ensure(k);
          if (!bucket) continue;
          if (v && typeof v === "object") bucket.root = bucket.root || v;
          ingestDeps(bucket, entry);
          if (v && typeof v === "object") ingestDeps(bucket, v);
        }
      }
    }
  }
  return bySet;
}

/**
 * Nexus dumps store friendly cell keys (firerate_value). Inv behavior graphs often
 * still reference the cooked UE export name (FireRate_Value_36_<32-hex GUID>).
 * Strip that suffix so PropertyValueResolver datatable leaves resolve.
 */
function normalizeDatatableColumnKey(columnName) {
  const raw = String(columnName || "").trim().toLowerCase();
  if (!raw || raw === "none") return "";
  const stripped = raw.replace(/_\d+_[0-9a-f]{32}$/i, "");
  return stripped || raw;
}

function findDatatableRow(tables, tableRef, rowName) {
  const tableName = normalizeDatatableName(tableRef).toLowerCase();
  if (!tableName || tableName === "none") return null;
  const table = tables.get(tableName);
  if (!table) return null;
  const wantRow = String(rowName || "").toLowerCase();
  let row = table.get(wantRow);
  if (!row && wantRow) {
    for (const [rk, rv] of table) {
      if (rk.toLowerCase() === wantRow) {
        row = rv;
        break;
      }
    }
  }
  return row || null;
}

function lookupRowCell(row, columnName, {explicitOnly = false} = {}) {
  if (!row) return null;
  const ck = String(columnName || "").toLowerCase();
  if (!ck || ck === "none") {
    const vals = Object.entries(row)
      .filter(([k]) => k !== "__explicit")
      .map(([, v]) => v);
    return vals.length === 1 ? vals[0] : null;
  }
  const explicit = row.__explicit instanceof Set ? row.__explicit : null;
  const allow = (key) => !explicitOnly || !explicit || explicit.has(key);
  if (Object.prototype.hasOwnProperty.call(row, ck) && ck !== "__explicit" && allow(ck)) return row[ck];
  const friendly = normalizeDatatableColumnKey(ck);
  if (friendly && Object.prototype.hasOwnProperty.call(row, friendly) && allow(friendly)) return row[friendly];
  for (const [k, v] of Object.entries(row)) {
    if (k === "__explicit") continue;
    const lk = k.toLowerCase();
    if ((lk === ck || (friendly && lk === friendly)) && allow(k)) return v;
    if ((lk.startsWith(`${ck}_`) || (friendly && lk.startsWith(`${friendly}_`))) && allow(k)) return v;
  }
  return null;
}

function getDatatableCell(tables, tableRef, rowName, columnName, options) {
  return lookupRowCell(findDatatableRow(tables, tableRef, rowName), columnName, options);
}

function cloneEffect(effect, templateDt) {
  const out = JSON.parse(JSON.stringify(effect));
  const patchValue = (node) => {
    if (!node || typeof node !== "object") return;
    if (node.datatablevalue && typeof node.datatablevalue === "object") {
      if (templateDt.datatable) node.datatablevalue.datatable = templateDt.datatable;
      if (templateDt.rowname) node.datatablevalue.rowname = templateDt.rowname;
    }
    for (const v of Object.values(node)) {
      if (v && typeof v === "object") patchValue(v);
    }
  };
  patchValue(out.modifiervalue);
  return out;
}

function expandTemplateEffects(aspectDef, templateModValue) {
  const dt = (((templateModValue || {}).datatablevalue) || {});
  if (!dt.datatable && !dt.rowname) return [];
  const effects = [];
  for (const block of aspectDef.usemodeattributeeffects || []) {
    for (const eff of block.attributeeffects || []) {
      effects.push(cloneEffect(eff, dt));
    }
  }
  for (const eff of aspectDef.attributeeffects || []) {
    effects.push(cloneEffect(eff, dt));
  }
  return effects;
}

function collectEffectsFromAspect(aspect, invAspects, sink) {
  if (!aspect || typeof aspect !== "object") return;
  if (String(aspect.battributeeffecttemplateset || "").toLowerCase() === "true") {
    const parent = aspectKey(aspect.parent);
    const def = invAspects.get(parent);
    const templateVal = (aspect.attributeeffecttemplate || {}).modifiervalue;
    if (def && templateVal) {
      for (const eff of expandTemplateEffects(def, templateVal)) sink.push(eff);
    }
  }
  for (const block of aspect.usemodeattributeeffects || []) {
    for (const eff of block.attributeeffects || []) sink.push(eff);
  }
  for (const eff of aspect.attributeeffects || []) sink.push(eff);
}

function walkBehaviorBindings(aspect, sink) {
  const behavior = aspect && aspect.behavior;
  if (!behavior || typeof behavior !== "object") return;
  const map = {
    firerate: "weapon_fire_rate",
    damage: "weapon_damage",
    reloadtime: "weapon_reload_time",
    maxloadedammo: "weapon_max_loaded_ammo",
    projectilespershot: "weapon_projectile_per_shot",
    chargetime: "weapon_charge_time",
    shotammocost: "weapon_shot_cost"
  };
  for (const [prop, attr] of Object.entries(map)) {
    if (behavior[prop] != null) {
      sink.push({
        attr,
        value: behavior[prop],
        postscale: parseNum(behavior[prop].postscale)
      });
    }
  }
}

function emptyMods() {
  return { override: null, preAdd: [], scales: [], postAdd: [], scaleSimple: [], ordered: [] };
}

function addModifier(bag, attr, modType, value) {
  if (!attr || value == null || Number.isNaN(value)) return;
  const key = attrKey(attr);
  if (!key) return;
  if (!bag.has(key)) bag.set(key, emptyMods());
  const slot = bag.get(key);
  const t = String(modType || "").toLowerCase();
  let kind = "scaleSimple";
  if (t === "overridebasevalue" || t === "override") kind = "override";
  else if (t === "preadd") kind = "preAdd";
  else if (t === "postadd") kind = "postAdd";
  else if (t === "scaleadd" || t === "scalesimple" || !t) kind = "scaleSimple";
  else if (t === "scalemultiply" || t === "scale" || t === "premultiply") kind = "scales";
  slot.ordered.push({ kind, value });
  // Keep bag fields for naming_factors / diagnostics (last override wins).
  if (kind === "override") slot.override = value;
  else if (kind === "preAdd") slot.preAdd.push(value);
  else if (kind === "postAdd") slot.postAdd.push(value);
  else if (kind === "scaleSimple") slot.scaleSimple.push(value);
  else if (kind === "scales") slot.scales.push(value);
}

function applyMods(base, mods) {
  const f32 = (value) => (Number.isFinite(value) ? Math.fround(value) : value);
  if (!mods) return f32(base);
  const ordered = Array.isArray(mods.ordered) && mods.ordered.length ? mods.ordered : null;
  // Ordered path: OverrideBaseValue mid-stream replaces the running value and
  // clears prior scale/pre channels (GBX: override resets the base; later parts
  // like magazine init must not be zeroed by an earlier ScaleAdd -1).
  if (ordered) {
    let v = f32(base);
    let preAdd = [];
    let scales = [];
    let scaleSimple = [];
    let postAdd = [];
    const flush = () => {
      if (v == null || Number.isNaN(v)) return;
      for (const a of preAdd) v = f32(v + f32(a));
      for (const s of scales) v = f32(v * f32(s));
      const simple = scaleSimple.reduce((sum, value) => f32(sum + f32(value)), 0);
      v = f32(v * f32(1 + simple));
      for (const a of postAdd) v = f32(v + f32(a));
      preAdd = [];
      scales = [];
      scaleSimple = [];
      postAdd = [];
    };
    for (const step of ordered) {
      if (step.kind === "override") {
        // OverrideBaseValue replaces the running base. Drop PostAdds aimed at the
        // pre-override base, and drop full ScaleAdd -1 dumps (Abyss/charge barrels
        // zero the mag before PostAdd+2 — that must not wipe a later mag Override).
        // Fractional ScaleAdds (e.g. reload -0.5) still apply on the new base.
        postAdd = [];
        scaleSimple = scaleSimple.filter((s) => Number(s) > -1 + 1e-6);
        v = f32(step.value);
        continue;
      }
      if (step.kind === "preAdd") preAdd.push(step.value);
      else if (step.kind === "postAdd") postAdd.push(step.value);
      else if (step.kind === "scaleSimple") scaleSimple.push(step.value);
      else if (step.kind === "scales") scales.push(step.value);
    }
    flush();
    return v == null || Number.isNaN(v) ? null : v;
  }
  let v = f32(base);
  if (mods.override != null && !Number.isNaN(mods.override)) v = f32(mods.override);
  if (v == null || Number.isNaN(v)) return null;
  for (const a of mods.preAdd) v = f32(v + f32(a));
  for (const s of mods.scales) v = f32(v * f32(s));
  const simpleScale = mods.scaleSimple.reduce((sum, value) => f32(sum + f32(value)), 0);
  v = f32(v * f32(1 + simpleScale));
  for (const a of mods.postAdd) v = f32(v + f32(a));
  return v;
}

function resolveValueNode(node, ctx, depth = 0) {
  if (node == null || depth > 24) return null;
  if (typeof node === "number") return node;
  if (typeof node === "string") {
    const n = parseNum(node);
    return Number.isNaN(n) ? null : n;
  }
  if (typeof node !== "object") return null;

  if (
    node.constant != null
    && (node.datatablevalue == null || normalizeDatatableName(node.datatablevalue.datatable) === "none")
  ) {
    const c = parseNum(node.constant);
    if (!Number.isNaN(c)) {
      const ps = parseNum(node.postscale);
      return Number.isNaN(ps) ? c : c * ps;
    }
  }
  if (node.datatablevalue && typeof node.datatablevalue === "object") {
    const dt = node.datatablevalue;
    const withPost = (value) => {
      const ps = parseNum(node.postscale);
      return Number.isNaN(ps) ? value : value * ps;
    };
    // Prefer cells actually present on the sparse Nexus row. Omitted columns are
    // Unreal-default; ModifierValue.Constant is the authored fallback (e.g. Acc
    // Uistat SwayMax stays at struct default 1 in the table dump but the SMG
    // weight aspect still carries Constant 15 — matching live/ncs-lookup cards).
    const explicit = getDatatableCell(ctx.tables, dt.datatable, dt.rowname, dt.columnname, {
      explicitOnly: true
    });
    if (explicit != null) return withPost(explicit);
    if (node.constant != null && normalizeDatatableName(dt.datatable) !== "none") {
      const c = parseNum(node.constant);
      if (!Number.isNaN(c)) return withPost(c);
    }
    const cell = getDatatableCell(ctx.tables, dt.datatable, dt.rowname, dt.columnname);
    if (cell != null) return withPost(cell);
  }
  if (node.attribute) {
    const v = resolveAttribute(attrKey(node.attribute), ctx, depth + 1);
    if (v != null) {
      const ps = parseNum(node.postscale);
      return Number.isNaN(ps) ? v : v * ps;
    }
  }
  return null;
}

function evalBalanceFormula(valueDef, ctx, depth) {
  if (!valueDef || typeof valueDef !== "object") return null;
  const mult = resolveValueNode(valueDef.multiplier, ctx, depth + 1);
  const level = resolveValueNode(valueDef.level, ctx, depth + 1);
  const power = resolveValueNode(valueDef.power, ctx, depth + 1);
  const scalar = valueDef.scalar != null ? resolveValueNode(valueDef.scalar, ctx, depth + 1) : 1;
  const offset = valueDef.offset != null ? resolveValueNode(valueDef.offset, ctx, depth + 1) : 0;
  if (mult == null || level == null || power == null) return null;
  const s = scalar == null || Number.isNaN(scalar) ? 1 : scalar;
  const o = offset == null || Number.isNaN(offset) ? 0 : offset;
  return mult * (level ** power) * s + o;
}

function evalExpression(expr, ctx, depth) {
  if (expr == null) return null;
  if (typeof expr === "string") {
    const replaced = expr.replace(/attr\(([^)]+)\)/gi, (_, name) => {
      const v = resolveAttribute(attrKey(name), ctx, depth + 1);
      return v == null ? "NaN" : String(v);
    });
    if (/NaN/.test(replaced)) return null;
    if (!/^[\d\s.+\-*/()<>=!&|]+$/.test(replaced)) return null;
    try {
      // eslint-disable-next-line no-new-func
      const v = Function(`"use strict"; return (${replaced});`)();
      return typeof v === "boolean" ? Number(v) : Number.isFinite(v) ? v : null;
    } catch {
      return null;
    }
  }
  if (typeof expr === "object" && expr.formula) {
    const vars = {};
    const pairs = ((((expr.variables || {}).variablevalues || {}).pairs) || {});
    for (const pair of Object.values(pairs)) {
      if (!pair || !pair.key) continue;
      const raw = pair.value && pair.value.value ? pair.value.value : pair.value;
      let v = null;
      if (raw && raw.type === "Attribute") {
        v = resolveAttribute(attrKey(raw.value), ctx, depth + 1);
      } else {
        v = resolveValueNode(raw, ctx, depth + 1);
      }
      if (v == null) return null;
      vars[pair.key] = v;
    }
    let formula = String(expr.formula).replace(/attr\(([^)]+)\)/gi, (_, name) => {
      const value = resolveAttribute(attrKey(name), ctx, depth + 1);
      return value == null ? "NaN" : String(value);
    });
    for (const [k, v] of Object.entries(vars)) {
      formula = formula.replace(new RegExp(`\\b${k}\\b`, "g"), String(v));
    }
    if (!/^[\d\s.+\-*/()<>=!&|]+$/.test(formula)) return null;
    try {
      // eslint-disable-next-line no-new-func
      const v = Function(`"use strict"; return (${formula});`)();
      if (typeof v === "boolean") return v ? 1 : 0;
      return Number.isFinite(v) ? v : null;
    } catch {
      return null;
    }
  }
  return null;
}

function evalConditional(valueDef, ctx, depth) {
  for (const row of valueDef.conditionalvalues || []) {
    const cond = row.condition || {};
    let ok = false;
    if (cond.externalattribute) {
      const v = resolveAttribute(attrKey(cond.externalattribute), ctx, depth + 1);
      ok = Boolean(v);
    } else if (cond.type === "ValueResolver" && cond.inlinestruct) {
      const v = evalExpression(cond.inlinestruct.expression, ctx, depth + 1);
      ok = Boolean(v);
    }
    if (ok) return resolveValueNode(row.value, ctx, depth + 1);
  }
  if (valueDef.defaultvalue) return resolveValueNode(valueDef.defaultvalue, ctx, depth + 1);
  return 0;
}

/** Wear/dirt/rust/sun live in InventoryStatsContainer; offline cards treat unset as 0 (new item). */
const WEAR_CONTAINER_DEFAULTS = {
  weapon_wear: 0,
  weapon_rust: 0,
  weapon_dirt: 0,
  weapon_sun_damage: 0
};

function priceAttrForItemType(itemType) {
  switch (String(itemType || "")) {
    case "Pistol":
      return "attr_calc_price_gun_pistol";
    case "Shotgun":
      return "attr_calc_price_gun_shotgun";
    case "Assault Rifle":
      return "attr_calc_price_gun_assault";
    case "SMG":
      return "attr_calc_price_gun_smg";
    case "Sniper":
      return "attr_calc_price_gun_sniper";
    case "Heavy Weapon":
    case "Heavy Gun Ordnance":
      return "attr_calc_price_heavy_weapon";
    default:
      return "";
  }
}

function resolveAttribute(name, ctx, depth = 0) {
  const key = attrKey(name);
  if (!key || depth > 32) return null;
  if (ctx.cache.has(key)) return ctx.cache.get(key);
  if (ctx.resolving.has(key)) return null;
  ctx.resolving.add(key);

  let base = null;
  if (Object.prototype.hasOwnProperty.call(ctx.injected, key)) {
    base = ctx.injected[key];
  } else if (ctx.propertyBases.has(key)) {
    base = ctx.propertyBases.get(key);
  } else {
    const def = ctx.attributes.get(key);
    const valueDef = def && def.value;
    const st = String((valueDef && valueDef.structtype) || "");
    if (valueDef) {
      if (/BalanceFormulaValueResolver/i.test(st)) {
        base = evalBalanceFormula(valueDef, ctx, depth);
      } else if (/GbxExpressionValueResolver/i.test(st)) {
        base = evalExpression(valueDef.expression, ctx, depth);
      } else if (/GbxConditionalAttributeValueResolver/i.test(st)) {
        base = evalConditional(valueDef, ctx, depth);
      } else if (/OakStatusEffectApplicationDefaultsValueResolver/i.test(st)) {
        // These table cells are structured status-application records, not
        // ordinary numeric columns. Only the resolved primary element is known.
        if (!Number(valueDef.index || 0) && ctx.element) {
          const row = ctx.statusDefaults?.data?.find(row => String(row.row_name).toLowerCase() === ctx.element);
          const field = row?.row_value?.[String(valueDef.property || "").toLowerCase()];
          const value = parseNum(field?.value);
          if (Number.isFinite(value)) base = Math.fround(value);
        }
      } else if (/GbxConstantAttributeValueResolver/i.test(st)) {
        base = resolveValueNode(valueDef.attributeinit || valueDef, ctx, depth);
      } else if (/PropertyValueResolver/i.test(st)) {
        base = ctx.propertyBases.has(key) ? ctx.propertyBases.get(key) : null;
      } else if (/BalanceStateValueResolver/i.test(st)) {
        if (
          /ExperienceLevel/i.test(String(valueDef.valuetoresolve || ""))
          && ctx.injected.weapon_level != null
        ) {
          base = ctx.injected.weapon_level;
        }
      } else if (/InventoryStatsContainerValueResolver/i.test(st)) {
        // Accuracy / sway weights with no mods stay null (need live containers).
        // Wear attrs are injected as 0. Compounding-style PreAdd-only attrs
        // (grenade_spring_compound_*_pct) start at 0 offline so mods apply.
        if (Object.prototype.hasOwnProperty.call(ctx.injected, key)) {
          base = ctx.injected[key];
        } else {
          const pending = ctx.modifiers.get(key);
          const hasMods = Boolean(
            pending &&
              (pending.override != null ||
                (pending.preAdd && pending.preAdd.length) ||
                (pending.scales && pending.scales.length) ||
                (pending.scaleSimple && pending.scaleSimple.length) ||
                (pending.postAdd && pending.postAdd.length) ||
                (pending.ordered && pending.ordered.length))
          );
          base = hasMods ? 0 : null;
        }
      } else if (valueDef.constant != null || valueDef.datatablevalue || valueDef.attribute) {
        base = resolveValueNode(valueDef, ctx, depth);
      }
    }
  }

  const mods = ctx.modifiers.get(key) || emptyMods();
  // A magazine override initializes capacity. Apply flat capacity bonuses
  // after that initialization, except when a part explicitly emptied the magazine.
  const flatCapacity = key === "weapon_max_loaded_ammo" && mods?.override != null &&
    !mods.ordered.some(m => m.kind === "scaleSimple" && m.value <= -1);
  const final = applyMods(base, flatCapacity
    ? {...mods, ordered:[...mods.ordered.filter(m=>m.kind!=="postAdd"),...mods.ordered.filter(m=>m.kind==="postAdd")]}
    : mods);
  ctx.cache.set(key, final);
  ctx.resolving.delete(key);
  return final;
}

function buildStatContext(data, item) {
  return require("./native_stat_context").createNativeContext(data, item, {resolveValueNode, addModifier});
}

/**
 * weapon_projectile_per_shot defaults to 1. If the FireProjectile behavior's
 * ProjectilesPerShot failed to install into propertyBases (missing inheritance
 * match, datatable miss, etc.), scan assembled behaviors and take the best
 * resolved pellet count so multi-pellet cards don't paint bare per-pellet Damage.
 */
function recoverProjectilesPerShot(ctx) {
  let best = Number(ctx.propertyBases.get("weapon_projectile_per_shot"));
  if (!Number.isFinite(best) || best < 1) best = 1;
  const aspects = ctx.assembled?.aspects || [];
  for (const row of aspects) {
    const behavior = row?.definition?.behavior;
    if (!behavior || typeof behavior !== "object") continue;
    const node =
      behavior.projectilespershot ||
      behavior.ProjectilesPerShot ||
      behavior.projectilesPerShot;
    if (node == null) continue;
    const value = resolveValueNode(node, ctx);
    if (Number.isFinite(value) && value > best) best = value;
  }
  // Part attribute effects can ScaleAdd/PreAdd pellets onto the base.
  const fromAttr = resolveAttribute("weapon_projectile_per_shot", ctx, 0);
  if (Number.isFinite(fromAttr) && fromAttr > best) best = fromAttr;
  if (Number.isFinite(best) && best > 1) {
    ctx.propertyBases.set("weapon_projectile_per_shot", best);
    ctx.cache.delete("weapon_projectile_per_shot");
  }
  return best;
}

function roundStat(value, mode) {
  if (value == null || Number.isNaN(value)) return null;
  if (mode === "int") return Math.round(value);
  if (mode === "1") return Math.round(value * 10) / 10;
  return value;
}

function evaluateWeaponCardStats(card, data) {
  const empty = {
    dps: null,
    damage: null,
    accuracy: null,
    reload: null,
    fire_rate: null,
    magazine: null,
    crit: null,
    value: null,
    stats_ok: false,
    stats_source: "none",
    stats_blocked: [],
    native_secondary: [],
    native_firmware: [],
    native_text: [],
    native_groups: {},
    red_text: [],
  };
  if (!card || !GUN_TYPES.has(card.item_type)) return empty;
  if (!data || !card.set || !Array.isArray(card.part_keys) || !card.part_keys.length) {
    return { ...empty, stats_blocked: ["missing_set_or_parts"] };
  }

  const levelMatch = String(card.human || "").match(/^\s*\d+\s*,\s*\d+\s*,\s*\d+\s*,\s*(\d+)/);
  const level = Number(card.level != null ? card.level : (levelMatch ? levelMatch[1] : NaN));
  if (!Number.isFinite(level) || level <= 0) {
    return { ...empty, stats_blocked: ["missing_level"] };
  }

  const ctx = buildStatContext(data, {
    set: card.set,
    partKeys: card.part_keys,
    partRoots: card.part_roots,
    element: card.element,
    level
  });
  // Install pellet count before Damage UI rows / need() so multi-pellet guns
  // select uistat_damage_and_projectile_count and paint total shot Damage.
  recoverProjectilesPerShot(ctx);

  const blocked = [...ctx.errors];
  const need = (name, label, { positive = false } = {}) => {
    const v = resolveAttribute(name, ctx, 0);
    if (v == null || Number.isNaN(v) || (positive && v <= 0)) {
      blocked.push(label || name);
      return null;
    }
    return v;
  };

  // Real guns never resolve to 0 Damage/DPS — treat non-positive as missing so UI can fall back.
  const damage = need("weapon_damage", "weapon_damage", { positive: true });
  // Burst-fire compare blanks when BurstFireDelay is missing; fall back to FireRate.
  let fireRate = resolveAttribute("weapon_compare_burst_fire_rate", ctx, 0);
  if (fireRate == null || Number.isNaN(fireRate) || fireRate <= 0) {
    fireRate = resolveAttribute("weapon_fire_rate", ctx, 0);
  }
  if (fireRate == null || Number.isNaN(fireRate) || fireRate <= 0) {
    blocked.push("fire_rate");
    fireRate = null;
  }
  const reload = need("weapon_compare_reload_time", "reload", { positive: true });
  const magazine = need("weapon_compare_shots_until_reload", "magazine", { positive: true });
  const dps = need("weapon_dps_estimate", "dps", { positive: true });
  const crit = resolveAttribute("weapon_damage_modifier_add_critical_hit", ctx, 0);
  const accuracy = resolveAttribute("weapon_accuracy_ui_compare", ctx, 0);
  const elementDps = resolveAttribute("weapon_ui_elemental_dps", ctx);
  const elementChance = resolveAttribute("weapon_damage_modifier_base_status_effect_chance", ctx);
  const elementDps2 = resolveAttribute("weapon_ui_elemental_dps_mode02", ctx);
  const namingFactors = {};
  const namingAttrs = data.globals?.get("def_globals_oak_inventory")?.inventorynamingattributes?.pairs || {};
  for (const row of Object.values(namingAttrs)) {
    const key = attrKey(row.value);
    const mods = (ctx.namingModifiers || ctx.modifiers).get(key) || emptyMods();
    // Naming uses the assembled modifier contribution, before the weapon's
    // base damage/level is applied. Base overrides are initialization values.
    namingFactors[row.key] = applyMods(1, {
      ...mods,
      override: null,
      ordered: (mods.ordered || []).filter((step) => step.kind !== "override"),
    });
    if (ctx.unresolved.some(error => attrKey(error.attribute) === key)) namingFactors[row.key] = null;
  }

  // Sell: inv.monetaryvalue → attr_calc_price_gun_* (BalanceFormula) × part monetaryvaluemodifier scales.
  let value = null;
  const priceAttr = ctx.assembled.sources.filter(source => source.kind === "item")
    .map(source => source.definition.monetaryvalue?.attribute).filter(Boolean).at(-1)
    || priceAttrForItemType(card.item_type);
  if (priceAttr) {
    let basePrice = resolveAttribute(priceAttr, ctx, 0);
    if (basePrice != null && !Number.isNaN(basePrice)) {
      for (const ref of ctx.priceModAttrs || []) {
        const modKey = attrKey(ref);
        if (!modKey) continue;
        const scale = resolveAttribute(modKey, ctx, 0);
        if (scale == null || Number.isNaN(scale)) {
          blocked.push(`price_mod:${modKey}`);
          basePrice = null;
          break;
        }
        basePrice *= scale;
      }
      if (basePrice != null && Number.isFinite(basePrice) && basePrice >= 0) {
        // The native card receives a float representation of the capped signed
        // integer price (INT_MAX consequently displays as 2,147,483,648).
        value = Math.fround(Math.min(2147483647,Math.round(basePrice)));
      }
    } else {
      blocked.push(priceAttr);
    }
  }

  if (accuracy == null) blocked.push("weapon_accuracy_ui_compare");

  const perPelletDamage = roundStat(damage, "int");
  const projectileCount = roundStat(resolveAttribute("weapon_projectile_per_shot", ctx), "int");
  // Live primary Damage is per-pellet (or "N x M"). DPS already uses
  // weapon_damage_per_shot (= damage × projectiles) inside weapon_dps_estimate.
  // Do not store the product as damage — that inflated the primary row / fallbacks.

  const out = {
    dps: roundStat(dps, "int"),
    damage: perPelletDamage,
    damage_per_projectile: perPelletDamage,
    accuracy: accuracy == null ? null : Math.round(accuracy * 100),
    reload: roundStat(reload, "1"),
    fire_rate: roundStat(fireRate, "1"),
    magazine: roundStat(magazine, "int"),
    crit: crit == null || Number.isNaN(crit) ? null : roundStat(crit * 100, "1"),
    value,
    stats_ok: false,
    stats_source: "none",
    stats_blocked: blocked,
    naming_factors: namingFactors,
    native_naming_ready: ctx.assembled.errors.length === 0 && Number.isFinite(ctx.statModifiers.rarityScale),
    damage_radius: roundStat(resolveAttribute("weapon_damage_radius", ctx), "int"),
    shot_cost: roundStat(resolveAttribute("weapon_shot_cost", ctx), "int"),
    projectile_count: projectileCount
  };
  out.element_dps = roundStat(elementDps,"int");
  out.element_chance = Number.isFinite(elementChance) ? Math.ceil(elementChance*100) : null;
  out.element_text = elementDps > 0 && out.element_chance != null
    ? `${out.element_dps.toLocaleString("en-US")} DMG/s | ${out.element_chance}% Chance` : "";
  out.element_dps2 = roundStat(elementDps2, "int");
  out.element_text2 =
    elementDps2 > 0 && out.element_chance != null
      ? `${out.element_dps2.toLocaleString("en-US")} DMG/s | ${out.element_chance}% Chance`
      : "";
  // When weapon_dps_estimate fails but Damage + Fire Rate resolved, paint a
  // shot-total DPS so shotguns/multi-pellet guns are not left blank.
  if (out.dps == null && out.damage != null && out.fire_rate != null && out.fire_rate > 0) {
    const pellets = Number(out.projectile_count) > 0 ? Number(out.projectile_count) : 1;
    const shot = out.damage * pellets;
    out.dps = roundStat(shot * out.fire_rate, "int");
  }
  if (
    out.dps != null
    || out.damage != null
    || out.fire_rate != null
    || out.reload != null
    || out.magazine != null
    || out.value != null
  ) {
    out.stats_ok = true;
    out.stats_source = out.dps != null ? "offline_nexus_stats" : "partial_nexus";
  }
  // Legendary perks / alt-fire / red text / firmware / manu text come from assembled UI stats.
  try {
    const ui = collectWeaponUiLines(card, data, ctx);
    out.native_secondary = ui.secondary;
    out.native_firmware = ui.firmware;
    out.native_text = ui.text;
    out.native_groups = ui.groups;
    out.red_text = ui.red_text;
  } catch {
    out.native_secondary = [];
    out.native_firmware = [];
    out.native_text = [];
    out.native_groups = {};
    out.red_text = [];
  }
  return out;
}

/** Native card groups from Nexus ui_stat rows attached to the assembled gun. */
function collectWeaponUiLines(card, data, ctx) {
  const { reference } = require("./native_item_sources");
  const { localized, iconUrl } = require("./native_equipment_card");
  const { resolveStatModifierDisplayValue } = require("./stat_modifier_display");
  const truth = (value) => value === true || value === "true";
  const attr = (ref) => {
    const key = reference(ref, "attribute") || String(ref || "").toLowerCase();
    return resolveAttribute(key, ctx);
  };
  const format = (node) => {
    if (!node) return "";
    if (/NumericDisplayValue/.test(node.structtype || "")) {
      let value;
      if (truth(node.bshowstatmodifier)) {
        value = resolveStatModifierDisplayValue(node, ctx, reference);
        if (value == null) return "—";
      } else {
        value = attr(node.attributedef);
        if (value == null) return "—";
      }
      if (truth(node.bdisplayasoneminus)) value = 1 - value;
      if (truth(node.bcalculatewithreductionmath) && value > 0) value -= 1;
      if (node.signstyle === "OppositeSign") value *= -1;
      if (node.signstyle === "Positive") value = Math.abs(value);
      if (node.signstyle === "Negative") value = -Math.abs(value);
      if (truth(node.bdisplayaspercentage)) value *= 100;
      if (value === Infinity) return "infM";
      if (value === -Infinity) return "-infM";
      if (node.roundingmode === "RoundToInt") value = Math.round(value);
      if (node.roundingmode === "FloorToInt") value = Math.floor(value);
      if (node.roundingmode === "CeilToInt") value = Math.ceil(value);
      const explicitDecimals = Number(node.maximumfractionaldigits);
      const floatPrecision = Number(node.floatprecision);
      // Live cards usually paint whole percents (Amp drain 28%, not 27.5%).
      const decimals = Number.isFinite(explicitDecimals)
        ? explicitDecimals
        : Number.isFinite(floatPrecision)
          ? truth(node.bdisplayaspercentage)
            ? Math.max(0, floatPrecision - 1)
            : floatPrecision
          : truth(node.bdisplayaspercentage)
            ? 0
            : 1;
      let text = value.toLocaleString("en-US", {
        minimumFractionDigits:
          Number.isFinite(floatPrecision) && !truth(node.bdisplayaspercentage)
            ? Math.max(0, Math.min(decimals, 6))
            : 0,
        maximumFractionDigits: Math.max(0, Math.min(decimals, 6)),
      });
      if (truth(node.bdisplayplussign) && value > 0) text = "+" + text;
      if (truth(node.bdisplayaspercentage)) text += "%";
      return truth(node.buseformattext) && node.formattext
        ? localized(node.formattext).replaceAll("$VALUE$", text)
        : text;
    }
    if (!/StringDisplayValue/.test(node.structtype || "")) return "";
    let text = localized(node.formattext);
    const pairs = node.argsmap?.pairs || {};
    for (const row of Object.values(pairs)) {
      if (row?.key && text.includes("{" + row.key + "}")) {
        text = text.replaceAll("{" + row.key + "}", format(row.value));
      }
    }
    return text.replace(/\{[^{}]+\}/g, "—");
  };
  const condition = (cond) => {
    if (!cond?.attributedef) return true;
    const attrName = reference(cond.attributedef, "attribute") || attrKey(cond.attributedef);
    const value = attr(cond.attributedef);
    const compare = Number(cond.comparevalue || 0);
    if (value == null) {
      // Part-value resolvers are selection flags, not numeric stats. If a UI stat
      // was included by the selected aspect, an unavailable extracted flag must
      // not suppress that row (for example Torgue's sticky-mode description).
      const resolver = String(data.attributes.get(attrName)?.value?.structtype || "");
      return /WeaponPartValueResolver/.test(resolver);
    }
    switch (cond.comparetype || "Equal") {
      case "Equal":
      case "equal":
        return value === compare;
      case "NotEqual":
        return value !== compare;
      case "GreaterThan":
        return value > compare;
      case "GreaterOrEqual":
        return value >= compare;
      case "LessThan":
        return value < compare;
      case "LessOrEqual":
        return value <= compare;
      default:
        return false;
    }
  };
  const refs = [...(ctx.assembled.uiStats || []).map((row) => row.reference)];
  const excluded = new Set();
  for (const row of ctx.assembled.aspects || []) {
    refs.push(...(row.definition.uistatstoinclude || []));
    for (const ref of row.definition.uistatstoexclude || []) {
      excluded.add(reference(ref, "ui_stat"));
    }
  }
  const groups = {};
  const red_text = [];
  const seen = new Set();
  for (const key of new Set(refs.map((ref) => reference(ref, "ui_stat")).filter(Boolean))) {
    if (excluded.has(key)) continue;
    const stat = data.uiStats.get(key);
    if (!stat) continue;
    if (!condition(stat.displaycondition)) continue;
    const group = reference(stat.displaygroup, "ui_stat_group");
    let value = format(stat.statvalue);
    if (key === "uistat_accuracy") {
      const accuracy = resolveAttribute("weapon_accuracy_ui_compare", ctx);
      if (accuracy != null && !Number.isNaN(accuracy)) value = `${Math.round(accuracy * 100)}%`;
    }
    // Magazine / Ammo / shots-to-overheat are whole rounds on the live card.
    if (/^uistat_magazine_size|^uistat_shots_to_overheat|^uistat_ammo/i.test(key)) {
      const n = Number(String(value || "").replace(/,/g, ""));
      if (Number.isFinite(n) && n > 0) value = String(Math.round(n));
    }
    // Keep live "N x M" Damage format (per-pellet × pellets). Do not collapse to
    // the product — in-game primary shows the same multi form / first number.
    if (!value || value === "—") continue;
    const dedupe = `${group}:${value.toLowerCase()}`;
    if (seen.has(dedupe)) continue;
    seen.add(dedupe);
    const label = format(stat.statlabel);
    const row = {
      image: iconUrl(stat.staticon) || "",
      value,
      label: label || "",
      comparison: "",
      priority: Number(stat.sortingpriority || 0),
      ident: key,
      comparison_id: String(stat.comparisonidentifier || "").trim(),
      tier: Number((String(key).match(/_(\d+)$/) || [])[1]) || 0,
    };
    if (group === "redtext") {
      red_text.push(value.replace(/\[\/?(?:rarity_\w+|primary|secondary)\]/gi, "").trim());
    } else if (group) {
      (groups[group] ||= []).push(row);
    }
  }
  for (const rows of Object.values(groups)) rows.sort((a, b) => a.priority - b.priority);
  const legend =
    "coui://uiresources/_shared/assets/ico_ui_art_discovery/ico_misc_legendaries.png";
  const mapRow = (row) => {
    const { image, value, comparison, label, comparison_id, tier, ident, priority } = row;
    let painted = value;
    // Firmware tiers often resolve to bare bonus text — keep a Firmware title when label exists.
    if (label && !/firmware/i.test(value) && /firmware/i.test(label)) {
      painted = `[secondary]${label}[/secondary] — ${value}`;
    } else if (label && value && !value.includes(label) && /firmware/i.test(String(label))) {
      painted = `[secondary]${label}[/secondary] — ${value}`;
    }
    return {
      image: image || legend,
      value: painted,
      label: label || "",
      comparison: comparison || "",
      comparison_id: comparison_id || "",
      tier: Number(tier) || 0,
      ident: ident || "",
      priority: Number(priority) || 0,
    };
  };
  const secondaryRows = [
    ...(groups.secondary || []),
    ...(groups.augments || []),
    ...(groups.legendary || []),
  ].sort((a, b) => a.priority - b.priority);
  const mappedGroups = {};
  for (const [group, rows] of Object.entries(groups)) {
    mappedGroups[group] = rows.map(mapRow);
  }
  mappedGroups.secondary = secondaryRows.map(mapRow);
  return {
    groups: mappedGroups,
    secondary: mappedGroups.secondary || [],
    firmware: mappedGroups.firmware || [],
    text: (groups.text || []).map(({ value }) => String(value || "").trim()).filter(Boolean),
    red_text: red_text.filter(Boolean).slice(0, 3),
  };
}

function defaultLegitItems(sourceRoot) {
  return path.join(sourceRoot || process.cwd(), "resources", "LegitItems");
}

function loadStatData(options = {}) {
  const legitItems = options.legitItemsPath || defaultLegitItems(options.sourceRoot);
  return {
    legitItems,
    attributes: loadKeyedRecords(legitItems, "Nexus-Data-attribute", "attribute"),
    globals: loadKeyedRecords(legitItems, "Nexus-Data-Resident", "globals"),
    uiStats: loadKeyedRecords(legitItems, "Nexus-Data-ui_stat", "ui_stat"),
    tables: loadDatatables(legitItems, options.rowDefaultsPath),
    statusDefaults: loadKeyedRecords(legitItems,"Nexus-Data-gbx_ue_data_table","gbx_ue_data_table").get("status_application_defaults"),
    invAspects: loadKeyedRecords(legitItems, "Nexus-Data-Resident", "inv_aspect"),
    invStats: loadKeyedRecords(options.cardRulesPath || legitItems, "Nexus-Data-inv_stat", "inv_stat"),
    rarities: loadKeyedRecords(options.cardRulesPath || legitItems, "Nexus-Data-Rarity", "rarity"),
    behaviorRules: readJson(path.join(legitItems, "native_behavior_rules.json")),
    equipmentDefaults: readJson(path.join(legitItems, "native_equipment_defaults.json")),
    progressGraphs: loadKeyedRecords(legitItems,"Nexus-Data-progress_graph","progress_graph"),
    skillTrees: loadKeyedRecords(legitItems,"Nexus-Data-skilltrees_data","skilltrees_data"),
    uiTooltips: loadKeyedRecords(legitItems,"Nexus-Data-uitooltipdata","uitooltipdata"),
    firmware: loadFirmwareRecords(legitItems),
    invRoots: loadInvRoots(legitItems)
  };
}

function buildFirmwareBlockFromRows(rows, firmwareMap) {
  if (!Array.isArray(rows) || !rows.length) return null;
  const tiers = rows
    .map((row) => ({
      ...row,
      tier:
        Number(row.tier) ||
        Number((String(row.ident || "").match(/_(\d+)$/) || [])[1]) ||
        1,
    }))
    .sort((a, b) => b.tier - a.tier);
  const best = tiers[0];
  const count = Math.max(1, Math.min(3, best.tier || tiers.length));
  let name = String(best.label || best.loc_text || "")
    .replace(/<[^>]+>/g, "")
    .replace(/\s+\d+\s*$/, "")
    .trim();
  let ident = String(best.comparison_id || "").trim();
  if (!ident) {
    const fromIdent = String(best.ident || "")
      .replace(/^uistat_firmware_/, "fw_")
      .replace(/_\d+$/, "")
      .trim();
    ident = fromIdent.startsWith("fw_") ? fromIdent : "";
  }
  if (!ident) {
    const guess = String(best.comparison_id || best.ident || "")
      .replace(/^uistat_firmware_/, "fw_")
      .replace(/_\d+$/, "")
      .trim();
    if (guess.startsWith("fw_")) ident = guess;
  }
  const meta = firmwareMetaFromTable(firmwareMap, ident);
  if (meta?.name) name = meta.name;
  const finalCount = Math.max(1, Math.min(3, Math.max(count, meta?.tierCount || 0)));
  if (!name) {
    const fromId = String(ident || best.ident || "")
      .replace(/^uistat_firmware_/, "fw_")
      .replace(/^fw_/, "")
      .replace(/_\d+$/, "")
      .replace(/_/g, " ")
      .trim();
    name = fromId.replace(/\b\w/g, (c) => c.toUpperCase()) || "Firmware";
  }
  // Never invent fw_jacked — blank ident means secondary text should paint instead.
  if (!ident) return null;
  return {
    firmwareident: ident,
    firmware: { loc_text: name, comparison: "" },
    firmwarestring: `${finalCount}/3`,
    firmwarecount: finalCount,
    firmwaretransfered: false,
  };
}

function attachStatsToCard(card, data) {
  if (!card || typeof card !== "object") return card;
  const equipment = require("./native_equipment_card").buildEquipmentCard(card,data,{buildStatContext,resolveAttribute});
  if (equipment) {
    card.native_equipment = equipment;
    card.value = equipment.price;
    card.stats_ok = Object.keys(equipment.values).length > 0;
    card.stats_source = "offline_native_equipment";
    card.stats_blocked = equipment.missing;
    const fwRows = Array.isArray(equipment.groups?.firmware) ? equipment.groups.firmware : [];
    card.native_firmware = fwRows;
    card.firmware_block = buildFirmwareBlockFromRows(fwRows, data.firmware);
    return card;
  }
  const stats = evaluateWeaponCardStats(card, data);
  card.dps = stats.dps;
  card.damage = stats.damage;
  card.damage_per_projectile = stats.damage_per_projectile;
  card.accuracy = stats.accuracy;
  card.reload = stats.reload;
  card.fire_rate = stats.fire_rate;
  card.magazine = stats.magazine;
  card.crit = stats.crit;
  card.value = stats.value;
  card.stats_ok = stats.stats_ok;
  card.stats_source = stats.stats_source;
  card.stats_blocked = stats.stats_blocked;
  card.naming_factors = stats.naming_factors;
  card.native_naming_ready = stats.native_naming_ready;
  card.damage_radius = stats.damage_radius;
  card.shot_cost = stats.shot_cost;
  card.projectile_count = stats.projectile_count;
  card.element_dps = stats.element_dps;
  card.element_chance = stats.element_chance;
  card.element_text = stats.element_text;
  card.element_dps2 = stats.element_dps2;
  card.element_text2 = stats.element_text2;
  card.native_secondary = stats.native_secondary || [];
  card.native_firmware = stats.native_firmware || [];
  card.native_text = stats.native_text || [];
  card.native_groups = stats.native_groups || {};
  card.red_text = stats.red_text || [];
  // Compact live firmware widget fields (icon class + name + 1–3 pips).
  card.firmware_block = buildFirmwareBlockFromRows(card.native_firmware, data.firmware);
  return card;
}

module.exports = {
  loadStatData,
  evaluateWeaponCardStats,
  attachStatsToCard,
  buildFirmwareBlockFromRows,
  loadFirmwareRecords,
  firmwareMetaFromTable,
  getDatatableCell,
  evalBalanceFormula,
  GUN_TYPES,
  buildStatContext, resolveAttribute, resolveValueNode, addModifier, applyMods, emptyMods
};

};
modules["stat_modifier_display"]=function(module,require){
"use strict";

/**
 * Raw InventoryStatModifier contribution for NumericDisplayValue nodes with
 * bShowStatModifier (Explosive +20.6%, gun secondary "increased by +X%", …).
 * Returns null when no StatModifier rows target the attribute.
 */
function resolveStatModifierDisplayValue(node, ctx, referenceFn) {
  if (!node || !ctx) return null;
  const reference = typeof referenceFn === "function" ? referenceFn : null;
  const key = reference
    ? reference(node.attributedef, "attribute") || String(node.attributedef || "").toLowerCase()
    : String(node.attributedef || "")
        .replace(/^attribute'/i, "")
        .replace(/'$/, "")
        .toLowerCase();
  if (!key) return null;
  const rows = (ctx.statModifiers?.modifiers || []).filter((row) => {
    const attr = reference
      ? reference(row.attributetomodify, "attribute")
      : String(row.attributetomodify || "")
          .replace(/^attribute'/i, "")
          .replace(/'$/, "")
          .toLowerCase();
    return attr === key;
  });
  if (!rows.length) return null;
  let scale = 1;
  let additive = 0;
  let sawScale = false;
  for (const row of rows) {
    const c = Number(row.modifiervalue?.constant);
    if (!Number.isFinite(c)) continue;
    if (/scalemultiply/i.test(String(row.modifiertype || ""))) {
      scale *= c;
      sawScale = true;
    } else {
      additive += c;
    }
  }
  const value = sawScale ? scale : additive;
  return Number.isFinite(value) ? value : null;
}

module.exports = { resolveStatModifierDisplayValue };

};