"""Portable named equipment sets backed by local item serials."""

import json
import os
import tempfile
import uuid
from pathlib import Path

from config import ROOT
from .common import PatchResult

GAMES = {"bl1", "bl2", "tps", "bl3", "ttwl", "aodk"}
STORE = ROOT / "loadouts.json"


def _read():
    try:
        entries = json.loads(STORE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    if not isinstance(entries, list):
        raise ValueError("Your saved loadouts could not be read.")
    return entries


def list_for_game(game):
    return [row for row in _read() if row["game"] == game]


def get(game, identifier):
    for row in list_for_game(game):
        if row["id"] == identifier:
            return row
    raise ValueError("That loadout no longer exists")


def update(game, action, *, name="", identifier="", slots=None):
    rows = _read()
    current = next((row for row in rows if row["id"] == identifier and row["game"] == game), None)
    if action in ("capture", "rename"):
        name = name.strip()
        if not name or len(name) > 60 or not name.isprintable():
            raise ValueError("Enter a loadout name between 1 and 60 characters")
        if any(row is not current and row["game"] == game and row["name"].casefold() == name.casefold() for row in rows):
            raise ValueError("This game already has a loadout with that name")
    if action == "capture":
        rows.append({"id": uuid.uuid4().hex, "game": game, "name": name, "slots": slots})
    elif current is None:
        raise ValueError("That loadout no longer exists")
    elif action == "rename":
        current["name"] = name
    elif action == "delete":
        rows.remove(current)
    else:
        raise ValueError("Choose a loadout action")
    with tempfile.TemporaryDirectory(dir=STORE.parent) as folder:
        temp = Path(folder) / STORE.name
        temp.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temp, STORE)
    return [row for row in rows if row["game"] == game]


def _equipment(result, game):
    if not result.ok or result.kind != "character":
        raise ValueError(result.error or "Open a character save to use loadouts")
    gear = {}
    if game in ("bl1", "bl2", "tps", "aodk"):
        for row in result.items:
            if row["bag"] != "backpack" or not row.get("equipped_slot"):
                continue
            slot = row.get("equip_slot")
            if slot not in {choice["value"] for choice in row.get("equip_options", [])}:
                continue
            if str(slot) in gear:
                raise ValueError("The character has multiple items assigned to the same equipment slot")
            gear[str(slot)] = (slot, row["index"], row)
    else:
        backpack = {row["index"]: row for row in result.items if row["bag"] == "backpack"}
        for row in result.items:
            key = row.get("slot_key", "").casefold()
            if row["bag"] != "equipped" or not key or not row["enabled"]:
                continue
            if key in gear:
                raise ValueError("The character has duplicate equipment slots")
            gear[key] = (row["index"], row["backpack_index"], row)
            item = backpack.get(row["backpack_index"])
            if item:
                choice = next((choice for choice in item.get("equip_options", []) if choice["value"] == row["index"]), None)
                if choice:
                    row = {**row, "equipped_slot": choice["label"]}
                    gear[key] = (row["index"], row["backpack_index"], row)
    return gear


def capture(inspected, game):
    slots = []
    for key, (_, _, row) in _equipment(inspected, game).items():
        if not row.get("code"):
            continue
        serial_identity(game, row["code"])
        slots.append({"slot": key, "label": row["equipped_slot"], "code": row["code"],
                      "item": row.get("name") or row.get("label") or row["equipped_slot"]})
    if not slots:
        raise ValueError("Equip some gear before saving a loadout")
    return slots


def serial_identity(game, code):
    if game == "bl1":
        from .bl1_gear import parse
        gear = parse(code)
        # Ignore loaded ammunition and marks when reusing an existing weapon.
        return tuple(p.casefold() for p in gear.parts), gear.packed, gear.quantity if gear.kind=="item" else None
    if game in ("bl2", "tps", "aodk"):
        from engines.willow_wire import replace_raw_item_key
        from .willow_items import validated_code

        codec_game = "bl2" if game == "aodk" else game
        return replace_raw_item_key(validated_code(code, codec_game), 0)
    from .oak_items import validated_code

    return validated_code(code, game)


def _plan(game, inspected, slots):
    equipped = _equipment(inspected, game)
    if game == "bl1":
        from .bl1_gear import parse
        from .bl1_equipment import choices
        from types import SimpleNamespace
        info = SimpleNamespace(**inspected.summary)
        for slot in slots:
            if int(slot["slot"]) not in choices(parse(slot["code"]).parts,info):
                raise ValueError(f"{slot['label']} is locked or incompatible with this Vault Hunter.")
    identities = {slot["slot"]: serial_identity(game, slot["code"]) for slot in slots}
    possible = set(identities.values())
    candidates = {}
    current = {item[1] for item in equipped.values()}
    for row in inspected.items:
        if row["bag"] != "backpack" or not row.get("code") or not row.get("equip_options"):
            continue
        try:
            identity = serial_identity(game, row["code"])
        except ValueError:
            continue
        if identity in possible:
            candidates.setdefault(identity, []).append(row)

    assignments, missing, used = {}, [], set()
    for slot in slots:
        key = slot["slot"]
        if game in ("bl1", "bl2", "tps", "aodk"):
            native = int(key)
        else:
            if key not in equipped:
                raise ValueError(f"{slot['label']} is missing or locked on this character")
            native = equipped[key][0]
        for row in candidates.get(identities[key], []):
            if key in equipped and row["index"] == equipped[key][1] and row["index"] not in used and any(
                choice["value"] == native for choice in row["equip_options"]
            ):
                assignments[key] = {"slot": native, "index": row["index"]}
                used.add(row["index"])
                break

    for slot in slots:
        key = slot["slot"]
        if key in assignments:
            continue
        native = int(key) if game in ("bl1", "bl2", "tps", "aodk") else equipped[key][0]
        available = candidates.get(identities[key], [])
        viable = [row for row in available if row["index"] not in used and
                  any(choice["value"] == native for choice in row["equip_options"])]
        if not viable:
            missing.append(slot)
            continue
        found = min(viable, key=lambda row: (row["index"] in current, row["index"]))
        assignments[key] = {"slot": native, "index": found["index"]}
        used.add(found["index"])
    return list(assignments.values()), missing, identities


def diff(engine, path, loadout):
    """Compare a saved loadout against the character's current backpack / equipped gear."""
    game = engine.id
    slots = loadout.get("slots") or []
    inspected = engine.inspect(path)
    if not inspected.ok or inspected.kind != "character":
        raise ValueError(inspected.error or "Open a character save to compare a loadout")
    equipped = _equipment(inspected, game)
    _assignments, missing, identities = _plan(game, inspected, slots)
    missing_keys = {row["slot"] for row in missing}
    rows = []
    for slot in slots:
        key = slot["slot"]
        identity = identities.get(key)
        current = equipped.get(key)
        current_code = current[2].get("code") if current else ""
        current_name = (current[2].get("name") or current[2].get("label") or "") if current else ""
        if key in missing_keys:
            status = "missing"
        elif current and current_code and identity and serial_identity(game, current_code) == identity:
            status = "equipped"
        elif identity and any(
            row["bag"] == "backpack" and row.get("code")
            and serial_identity(game, row["code"]) == identity
            for row in inspected.items
        ):
            status = "in-backpack"
        else:
            status = "missing"
        rows.append({
            "slot": key,
            "label": slot.get("label") or key,
            "wanted": slot.get("item") or slot.get("label") or "",
            "wantedCode": slot.get("code") or "",
            "current": current_name,
            "currentCode": current_code or "",
            "status": status,
        })
    tallies = {"equipped": 0, "in-backpack": 0, "missing": 0}
    for row in rows:
        tallies[row["status"]] = tallies.get(row["status"], 0) + 1
    return {"ok": True, "name": loadout.get("name") or "", "rows": rows, "tallies": tallies,
            "ready": tallies["missing"] == 0}


def restore(engine, path, payload):
    loadout = payload["loadout"]
    slots = loadout["slots"]
    game = engine.id
    try:
        inspected = engine.inspect(path)
        assignments, missing, expected = _plan(game, inspected, slots)
        if missing and not payload.get("add_missing"):
            names = ", ".join(slot["label"] for slot in missing)
            raise ValueError(f"Matching backpack gear is missing or incompatible in {names}")
        added = len(missing)
        if missing:
            imported = engine.apply_items(path, {"bag": "backpack",
                                                 "import_items": [{"code": slot["code"]} for slot in missing]})
            if not imported.ok:
                return imported
            assignments, missing, expected = _plan(game, engine.inspect(path), slots)
            if missing:
                raise ValueError(f"{missing[0]['label']} is locked or the gear is incompatible with this character")
        result = engine.apply_items(path, {"bag": "backpack", "equip_assignments": assignments})
        if not result.ok:
            return result
        verified = _equipment(engine.inspect(path), game)
        if any(not verified.get(key, (0, 0, {}))[2].get("code") or
               serial_identity(game, verified[key][2]["code"]) != identity for key, identity in expected.items()):
            raise ValueError("The equipment did not pass its check. Nothing was changed.")
        label = f"Restored loadout {loadout['name']}"
        if added:
            label += f" and added {added} missing item(s)"
        return PatchResult(True, [label])
    except (OSError, ValueError, TypeError, KeyError, IndexError) as exc:
        return PatchResult(False, error=str(exc))
