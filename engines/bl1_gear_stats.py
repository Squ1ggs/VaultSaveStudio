"""Read-only calculations for BL1 inventory and weapon definitions."""

import json
import re
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from .bl1_gear import ITEM_SLOTS, WEAPON_SLOTS


STATS = {
    "WeaponDamage": ("Damage", "", 0),
    "WeaponSpread": ("Accuracy", "", 1),
    "WeaponFireRate": ("Fire rate", "shots/s", 2),
    "WeaponClipSize": ("Magazine", "rounds", 0),
    "WeaponReloadSpeed": ("Reload time", "s", 2),
    "WeaponProjectilesPerShot": ("Projectiles", "per shot", 0),
    "WeaponPerShotAccuracyImpulse": ("Recoil", "", 2),
    "ShieldMaxValue": ("Shield capacity", "", 0),
    "ShieldOnIdleRegenerationRate": ("Recharge rate", "/s", 1),
    "ShieldOnIdleRegenerationDelay": ("Recharge delay", "s", 2),
    "TechLevel": ("Elemental tech", "pts", 0),
}
SHIELD_STATS = ("ShieldMaxValue", "ShieldOnIdleRegenerationRate", "ShieldOnIdleRegenerationDelay")
DISPLAY_EFFECTS = {
    "WeaponFireRate": "Shot interval",
    "WeaponSpread": "Spread",
    "AccuracyMinValue": "Minimum accuracy penalty",
    "AccuracyMaxValue": "Maximum accuracy penalty",
    "AccuracyOnIdleRegenerationRate": "Accuracy recovery",
    "WeaponPerShotAccuracyImpulse": "Recoil",
    "PlayerCriticalHitBonus": "Critical hit bonus",
    "HealthOnIdleRegenerationRate": "Health regeneration",
}
MODIFIERS = ("PreAdd", "Scale", "PostAdd")
LEVEL_ATTRIBUTES = {"WeaponLevel", "ShieldItemLevel", "UnownedItemLevel", "GrenadeModItemLevel"}


@lru_cache(maxsize=2)
def data_for(edition):
    if edition not in ("classic", "enhanced"):
        raise ValueError("Choose Classic or GOTY Enhanced gear.")
    return json.loads((Path(__file__).parent / "data" / f"bl1_gear_{edition}.json").read_text(encoding="utf-8"))


def find_asset(assets, path):
    seen = set()
    current = path.casefold()
    while current in assets and current not in seen:
        row = assets[current]
        if "redirect" not in row:
            return row
        seen.add(current)
        current = row["redirect"]
    return None


def resolve(value, level, curves):
    if not isinstance(value, list):
        return value
    constant, scale, attr, curve = value
    if attr and (curve or attr not in LEVEL_ATTRIBUTES):
        return None
    if (curve or attr) and level is None:
        return None
    if curve:
        if curve not in curves:
            return None
        multiplier, power, offset = curves[curve]
        return (constant + multiplier * (level ** power + offset)) * scale
    return (constant + (level if attr else 0)) * scale


def adjusted(base, modifiers):
    if base is None or any(value is None or op not in MODIFIERS for op, value in modifiers):
        return None
    totals = defaultdict(float)
    for op, amount in modifiers:
        totals[op] += amount
    scale = totals["Scale"]
    factor = 1 + scale if scale >= 0 else 1 / (1 - scale)
    return max(0, (base + totals["PreAdd"]) * factor + totals["PostAdd"])


def effect_name(attribute):
    if attribute in DISPLAY_EFFECTS:
        return DISPLAY_EFFECTS[attribute]
    if attribute in STATS:
        return STATS[attribute][0]
    return re.sub(r"(?<=[a-z])(?=[A-Z])|_+", " ", attribute)


def preview(edition, kind, values):
    if kind not in ("weapon", "item"):
        raise ValueError("Choose a weapon or item.")
    slots = WEAPON_SLOTS if kind == "weapon" else ITEM_SLOTS
    if (not isinstance(values, list) or len(values) != len(slots) + 3
            or any(not isinstance(path, str) or len(path) > 2048 for path in values[:-3])
            or any(type(value) not in (str, int) for value in values[-3:-1])):
        raise ValueError("Choose valid gear parts and values.")
    paths = [value.strip() for value in values[:-3]]
    try:
        level, quality = map(int, values[-3:-1])
    except (ValueError, TypeError, OverflowError):
        raise ValueError("Choose a whole gear level and quality.") from None
    if not 0 <= level <= 0xFFFFFFFF or not -32768 <= quality <= 32767:
        raise ValueError("That gear level or quality is too high or too low.")

    data = data_for(edition)
    assets = data["assets"]
    definitions = [find_asset(assets, path) for path in paths]
    grade, manufacturer, definition = ((definitions[0], definitions[1], definitions[2]) if kind == "weapon"
                                        else (definitions[0], definitions[6], definitions[1]))
    type_slot = 2 if kind == "weapon" else 1
    maker_path = paths[1 if kind == "weapon" else 6]
    maker = maker_path.rpartition(".")[2] if maker_path else ""
    resolved_level = level or None
    if level == 0 and edition == "classic" and grade is not None:
        resolved_level = grade.get("levels", {}).get(f"{maker.casefold()}:{quality}") or None
    if resolved_level and resolved_level > 65535:
        resolved_level = None
    title = (definitions[-1] or {}).get("name")
    prefix = (definitions[-2] or {}).get("name")
    name = (f"{prefix} {title}" if prefix and title and prefix != title else title) or (definition or {}).get("name")
    unknown = [slot for slot, path, row in zip(slots, paths, definitions)
               if path and path.casefold() != "none" and row is None]
    base = dict((definition or {}).get("base", {}))
    effects = defaultdict(list)
    sources = []
    tech = 0
    for path, slot, row in zip(paths, slots, definitions):
        if row is None:
            continue
        tech += row.get("tech", 0)
        part_effects = []
        for attribute, operator, expression, zoom in row.get("effects", []):
            value = resolve(expression, resolved_level, data["curves"])
            part_effects.append({"name": effect_name(attribute), "operator": operator, "value": value, "zoom": zoom})
            if not zoom:
                effects[attribute].append((operator, value))
        if part_effects:
            sources.append({"slot": slot, "name": row.get("name") or path.rpartition(".")[2], "effects": part_effects})

    if definition and kind == "weapon":
        base["TechLevel"] = tech
    if definition and kind == "item":
        base = {stat: 0 for stat in SHIELD_STATS if stat in effects}
    measurements = []
    for key, (label, unit, digits) in STATS.items():
        if key not in base:
            continue
        value = adjusted(resolve(base[key], resolved_level, data["curves"]), effects[key])
        if key == "WeaponFireRate" and value is not None:
            value = 1 / value if value else None
        if key == "WeaponSpread" and value is not None:
            value = max(0, 100 - 12 * value)
        measurements.append({"id": key, "label": label, "unit": unit, "digits": digits,
                             "value": None if value is None else round(value, digits)})
    from .bl1_recipes import estimate_rarity
    return {"rarity": estimate_rarity(paths), "name": name, "type": (definition or {}).get("name"), "manufacturer": (manufacturer or {}).get("name"),
            "has_type": bool(paths[type_slot] and paths[type_slot].casefold() != "none"),
            "level": resolved_level, "stats": measurements, "sources": sources, "unknown": unknown}
