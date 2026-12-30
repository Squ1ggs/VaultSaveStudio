"""Native Willow progression records specific to The Pre-Sequel."""
import re

from engines.willow_wire import read_protobuf, read_repeated_protobuf_value, write_protobuf, write_repeated_protobuf_value
from engines.willow_wire import wrap_float

from .willow_campaign import native_skill_rows, player_skill_tree

SDUS = {
    "rifle": ("Assault rifle", 7), "pistol": ("Pistol", 7), "launcher": ("Launcher", 7),
    "shotgun": ("Shotgun", 7), "smg": ("SMG", 7), "sniper": ("Sniper rifle", 7),
    "grenade": ("Grenade", 7), "backpack": ("Backpack", 9), "bank": ("Bank", 9), "laser": ("Laser", 7),
}
PRESETS = ("unlock_uvhm_tps", "unlock_slots_tps", "max_ammo_tps", "refill_ammo_tps", "max_bank_tps")
GEAR_SLOTS = ((5, "Shield"), (6, "Grenade mod"), (7, "Oz kit"), (8, "Class mod"))


def field(message, key, default=0):
    return message.get(key, [[0, default]])[0][1]


def sdu_ranks(player):
    return read_repeated_protobuf_value(field(player, 36, b""), 0)


def display_name(value):
    return re.sub(r"(?<=[a-z])(?=[A-Z])|_", " ", value).strip()


def gear_slot(type_name, character_class, *, game="tps"):
    asset = (type_name or "").casefold().split("_")
    relic = "artifact" if game in {"bl2", "aodk"} else "moonitem"
    categories = {"shield": 0, "grenademod": 1, relic: 2, "classmod": 3}
    category = categories.get(asset[0])
    if category is None:
        return None
    if category == 3:
        player = character_class.rsplit("_", 1)[-1].casefold().removesuffix("ganger")
        if len(asset) < 2 or asset[1].removesuffix("ganger") != player:
            return None
    return (7, "Relic") if game in {"bl2", "aodk"} and category == 2 else GEAR_SLOTS[category]


def summary(player):
    ranks = sdu_ranks(player)
    native = {row["asset"].casefold(): row for row in native_skill_rows(player_skill_tree(player, "tps"))}
    skills = []
    for _, data in player.get(8, []):
        skill = read_protobuf(data)
        path = field(skill, 1, b"").decode("utf-8", errors="replace")
        if not path:
            continue
        parts = path.split(".")
        group = parts[-2] if len(parts) > 2 else "Other"
        info = native.get(path.casefold(), {})
        skills.append({
            "path": path, "label": info.get("name", display_name(parts[-1].removeprefix("Skill_"))),
            "group": info.get("group", display_name(group)), "value": field(skill, 2),
            "max": max(field(skill, 2), info.get("cap", 1 if group.casefold() == "actionskill" else 5)),
        })
    return {
        "playthroughs_completed": field(player, 7),
        "sdus": [{"id": key, "label": label, "max": maximum, "value": ranks[index] if index < len(ranks) else 0}
                 for index, (key, (label, maximum)) in enumerate(SDUS.items())],
        "skills": skills,
    }


def has_actions(actions):
    return "tps_sdu_ranks" in actions or "tps_skills" in actions or any(actions.get(key) for key in PRESETS)


def bl2_upgrades(player):
    ranks = sdu_ranks(player)
    return [{"id": key, "label": label, "max": maximum, "value": ranks[i] if i<len(ranks) else 0}
            for i,(key,(label,maximum)) in enumerate(SDUS.items()) if key!="laser"]


def _set_sdus(player, actions, game="tps"):
    requested = dict(actions.get(game+"_sdu_ranks", {}))
    if requested.keys() - SDUS.keys() or (game=="bl2" and "laser" in requested):
        raise ValueError("Choose a Black Market upgrade available in this game")
    if game=="tps" and actions.get("max_bank_tps"):
        requested["bank"] = SDUS["bank"][1]
    if game=="tps" and actions.get("max_ammo_tps"):
        requested.update({key: maximum for key, (_, maximum) in SDUS.items() if key not in {"backpack", "bank"}})
    if not requested:
        return []
    ranks = sdu_ranks(player)
    ranks.extend([0] * max(0, len(SDUS) - int(game=="bl2") - len(ranks)))
    for index, (key, (label, maximum)) in enumerate(SDUS.items()):
        if key not in requested:
            continue
        rank = requested[key]
        if type(rank) is not int or not 0 <= rank <= maximum:
            raise ValueError(f"{label} upgrade level must be between 0 and {maximum}")
        ranks[index] = rank
    player[36] = [[2, write_repeated_protobuf_value(ranks, 0)]]
    if "backpack" in requested:
        sizes = read_protobuf(field(player, 13, b""))
        sizes[1] = [[0, 12 + 3 * requested["backpack"]]]
        player[13] = [[2, write_protobuf(sizes)]]
    if "bank" in requested:
        player[56] = [[0, 6 + 2 * requested["bank"]]]
    return [f"{SDUS[key][0]} upgrade level: {rank}" for key, rank in requested.items()]


def _refill(player, app):
    ranks = dict(zip(SDUS, sdu_ranks(player)))
    for resource in player.get(11, []):
        row = read_protobuf(resource[1])
        path = field(row, 1, b"").decode("latin1")
        kind = app.ammo_resource_lookup.get(path)
        if kind in app.black_market_ammo:
            amounts = app.black_market_ammo[kind]
            rank = min(ranks.get(kind, 0), len(amounts) - 1)
            row[3] = [wrap_float(float(amounts[rank]))]
            row[4] = [[0, rank]]
            resource[1] = write_protobuf(row)


def _set_skills(player, changes, *, set_points=False):
    options = {row["path"]: row["max"] for row in summary(player)["skills"]}
    updated = set()
    spent = 0
    for record in player.get(8, []):
        row = read_protobuf(record[1])
        path = field(row, 1, b"").decode("utf-8", errors="replace")
        if path not in changes:
            continue
        current = field(row, 2)
        rank = changes[path]
        maximum = options[path]
        if type(rank) is not int or not 0 <= rank <= maximum:
            raise ValueError(f"Skill rank must be between 0 and {maximum}")
        if path in updated:
            raise ValueError("This skill appears more than once in the save, so it can't be edited.")
        updated.add(path)
        spent += rank - current
        row[2] = [[0, rank]]
        record[1] = write_protobuf(row)
    if set(changes) != updated:
        raise ValueError("Choose one of this character's skills.")
    if not set_points:
        points = field(player, 4) - spent
        if not 0 <= points <= 2_147_483_647:
            raise ValueError("Lower your unspent skill points or your skill ranks first.")
        player[4] = [[0, points]]
    return [f"Updated {len(updated)} skill rank(s)"] if updated else []


def apply(player, actions, app, *, set_points=False):
    changes = _set_sdus(player, actions)
    if actions.get("unlock_uvhm_tps"):
        player[7] = [[0, max(2, field(player, 7))]]
        changes.append("Unlocked Ultimate Vault Hunter Mode")
    if actions.get("unlock_slots_tps"):
        sizes = read_protobuf(field(player, 13, b""))
        sizes[2] = [[0, 4]]
        player[13] = [[2, write_protobuf(sizes)]]
        changes.append("Unlocked all weapon slots")
    if actions.get("max_ammo_tps") or actions.get("refill_ammo_tps"):
        _refill(player, app)
        changes.append("Refilled ammo")
    if actions.get("tps_skills"):
        changes.extend(_set_skills(player, actions["tps_skills"], set_points=set_points))
    return changes
