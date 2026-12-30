"""Saved character skills, weapon proficiencies and ammo pools in BL1."""
import math
import re
import struct

from .bl1_wsg import WsgError, parse_wsg


def _name(path):
    name = path.rsplit(".", 1)[-1].removeprefix("Skill_").removeprefix("Ammo_")
    return re.sub(r"(?<=[a-z])(?=[A-Z])|_", " ", name).replace("SMGProficiency", "SMG Proficiency")


def _fields(info):
    for index, (path, offset) in enumerate(info.skills):
        proficiency = ".weaponproficiencyskills." in path.casefold()
        group = "Weapon proficiencies" if proficiency else "Saved skill ranks"
        action = "actionskill" in path.casefold()
        yield (f"skill_{index}", _name(path), group, offset, "I", 50 if proficiency else 1 if action else 5,
               not proficiency)
        if proficiency:
            yield (f"skill_xp_{index}", f"{_name(path)} XP", group, offset + 4, "I", 2_147_483_647, False)
    for index, (path, offset) in enumerate(info.ammo):
        yield (f"ammo_{index}", f"{_name(path)} remaining", "Ammo pools", offset, "f", 2_147_483_647, False)
        yield (f"ammo_sdu_{index}", f"{_name(path)} upgrade level", "Ammo pools", offset + 4, "I", 6, False)


def progression_fields(raw, info):
    rows = [
        {"id": key, "label": name, "value": getattr(info, field), "min": 0,
         "max": max(maximum, getattr(info, field)), "group": "Character limits"}
        for key, name, field, maximum in [
            ("set_experience_bl1", "Exact XP", "experience", 0xFFFFFFFF),
            ("set_backpack_bl1", "Backpack slots", "backpack_size", 0xFFFFFFFF),
            ("set_weapon_slots_bl1", "Unlocked weapon slots", "equip_slots", 4),
            ("set_playthrough_bl1", "Playthrough 2 unlocked (0 or 1)", "finished_pt1", 1),
        ]
    ]
    for key, name, group, offset, fmt, maximum, _ in _fields(info):
        value = struct.unpack_from(info.endian + fmt, raw, offset)[0]
        if not math.isfinite(value):
            continue
        rows.append({"id": key, "label": name, "value": value, "group": group,
                     "min": 0, "max": max(value, maximum), "step": "any" if fmt == "f" else 1})
    return rows


def apply_progression(raw, changes, *, explicit_points=False):
    if not changes:
        raise WsgError("Choose at least one change to character progression")
    info = parse_wsg(raw)
    available = {row[0]: row for row in _fields(info)}
    if changes.keys() - available.keys():
        raise WsgError("The character changed. Open it again and retry.")
    result = bytearray(raw)
    spent = 0
    for key, value in changes.items():
        _, name, _, offset, fmt, maximum, spends_points = available[key]
        previous = struct.unpack_from(info.endian + fmt, raw, offset)[0]
        if type(value) not in ((float, int) if fmt == "f" else (int,)):
            raise WsgError(f"{name} must be a number.")
        if not 0 <= value <= max(maximum, previous):
            raise WsgError(f"{name} must be between 0 and {max(maximum, previous)}")
        struct.pack_into(info.endian + fmt, result, offset, value)
        if spends_points:
            spent += value - previous
    if not explicit_points and spent:
        points = info.skill_points - spent
        if not 0 <= points <= 2_147_483_647:
            raise WsgError("Lower your unspent skill points or your skill ranks first.")
        struct.pack_into(info.endian + "I", result, info.off_skill_points, points)
    return bytes(result), f"Updated {len(changes)} character value(s)"
