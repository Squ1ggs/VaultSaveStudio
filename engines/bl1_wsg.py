"""Borderlands 1 WSG (Willow Save Game) header parse + in-place Simple patches.

Format knowledge from public Gibbed/WillowTree WSG layout (reimplemented; not copied).
PC = little-endian; console packages often big-endian.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass
from .bl1_gear import Gear, ITEM_SLOTS, WEAPON_SLOTS, part_display_name

# XP required to reach each character level.
XP_TABLE: list[int] = [
    0, 0, 358, 1241, 2850, 5376, 8997, 13886, 20208, 28126, 37798,
    49377, 63016, 78861, 97061, 117757, 141092, 167207, 196238, 228322, 263595,
    302190, 344238, 389873, 439222, 492414, 549578, 610840, 676325, 746158, 820463,
    899363, 982980, 1071436, 1164850, 1263343, 1367034, 1476041, 1590483, 1710476, 1836137,
    1967582, 2104926, 2248285, 2397772, 2553561, 2715586, 2884139, 3059273, 3241098, 3429728,
    3628272, 3827841, 4037544, 4254492, 4478793, 4710557, 4949891, 5196904, 5451702, 5714395,
    5985086, 6263885, 6550897, 6846227, 7149982, 7462266, 7783184, 8112840, 8451340,
]

ENHANCED_REVISION = 0x27
MAX_CASH = 999999999
MAX_BACKPACK_CLASSIC = 69
MAX_BACKPACK_ENHANCED = 1000
MAX_SKILL_POINTS = 99


@dataclass
class WsgInfo:
    endian: str  # "<" or ">"
    version: int
    revision: int
    class_path: str
    level: int
    experience: int
    skill_points: int
    unknown1: int
    cash: int
    finished_pt1: int
    backpack_size: int | None
    equip_slots: int | None
    # byte offsets of int32 fields inside the raw buffer (for in-place patch)
    off_level: int
    off_experience: int
    off_skill_points: int
    off_cash: int
    off_finished_pt1: int
    off_backpack: int | None = None
    off_equip: int | None = None
    is_enhanced: bool = False
    skills: tuple[tuple[str, int], ...] = ()
    ammo: tuple[tuple[str, int], ...] = ()
    skill_start: int = 0
    skill_end: int = 0
    ammo_start: int = 0
    ammo_end: int = 0


class WsgError(ValueError):
    pass


def _u32(buf: memoryview | bytes, off: int, endian: str) -> int:
    return struct.unpack_from(endian + "I", buf, off)[0]


def _i32(buf: memoryview | bytes, off: int, endian: str) -> int:
    return struct.unpack_from(endian + "i", buf, off)[0]


def _write_u32(buf: bytearray, off: int, value: int, endian: str) -> None:
    struct.pack_into(endian + "I", buf, off, value & 0xFFFFFFFF)


def _read_string(data: memoryview, off: int, endian: str) -> tuple[str, int]:
    length = _i32(data, off, endian)
    off += 4
    if length == 0:
        return "", off
    if length < 0:
        byte_count = (-length) * 2
        if byte_count < 0 or byte_count > 8192 or off + byte_count > len(data):
            raise WsgError("Some text in this save could not be read.")
        raw = bytes(data[off : off + byte_count])
        off += byte_count
        text = raw.decode("utf-16-be" if endian == ">" else "utf-16-le", errors="replace")
        return text.split("\0", 1)[0], off
    if length < 0 or length > 8192 or off + length > len(data):
        raise WsgError("Some text in this save could not be read.")
    raw = bytes(data[off : off + length])
    off += length
    text = raw.decode("cp1252", errors="replace")
    return text.split("\0", 1)[0], off


def _skip_string(data: memoryview, off: int, endian: str) -> int:
    _, off = _read_string(data, off, endian)
    return off


def _detect_endian(data: bytes) -> str:
    if len(data) < 15:
        raise WsgError("file too small")
    if data[0:3] != b"WSG":
        raise WsgError("This is not a Borderlands save.")
    # Version sits at offset 3; PC saves use version 2 little-endian.
    le_ver = struct.unpack_from("<I", data, 3)[0]
    be_ver = struct.unpack_from(">I", data, 3)[0]
    if 1 <= le_ver <= 10 and data[7:11] == b"PLYR":
        return "<"
    if 1 <= be_ver <= 10 and data[7:11] == b"PLYR":
        return ">"
    # Some console dumps keep WSG + BE ints without ASCII alignment the same way —
    # fall back: if PLYR appears at 7, prefer LE when version looks sane.
    if data[7:11] == b"PLYR":
        return "<" if le_ver < be_ver else ">"
    raise WsgError("This Borderlands save could not be read.")


def xp_for_level(level: int) -> int:
    return XP_TABLE[max(1, min(int(level), 69))]


def parse_wsg(data: bytes) -> WsgInfo:
    endian = _detect_endian(data)
    mv = memoryview(data)
    off = 3
    version = _u32(mv, off, endian)
    off += 4
    if bytes(mv[off : off + 4]) != b"PLYR":
        raise WsgError("The character in this save could not be found.")
    off += 4
    revision = _u32(mv, off, endian)
    off += 4
    is_enhanced = revision >= ENHANCED_REVISION
    class_path, off = _read_string(mv, off, endian)

    off_level = off
    level = _u32(mv, off, endian)
    off += 4
    off_experience = off
    experience = _u32(mv, off, endian)
    off += 4
    off_skill_points = off
    skill_points = _u32(mv, off, endian)
    off += 4
    unknown1 = _u32(mv, off, endian)
    off += 4
    off_cash = off
    cash = _u32(mv, off, endian)
    off += 4
    off_finished = off
    finished_pt1 = _u32(mv, off, endian)
    off += 4

    skill_start = off
    n_skills = _u32(mv, off, endian)
    off += 4
    if n_skills > 512:
        raise WsgError("The skills in this save look damaged.")
    skills = []
    for _ in range(n_skills):
        name, off = _read_string(mv, off, endian)
        skills.append((name, off))
        off += 12  # level, exp, in_use

    skill_end = off
    # unknown2..5
    off += 16
    ammo_start = off
    n_pools = _u32(mv, off, endian)
    off += 4
    if n_pools > 64:
        raise WsgError("The ammo in this save looks damaged.")
    ammo = []
    for _ in range(n_pools):
        name, off = _read_string(mv, off, endian)
        off = _skip_string(mv, off, endian)
        ammo.append((name, off))
        off += 8  # float remaining + int level

    ammo_end = off
    n_items = _u32(mv, off, endian)
    off += 4
    if n_items > 5000:
        raise WsgError("The items in this save look damaged.")
    gear_tail = 12 if not is_enhanced else 20  # qty/level packing + quality/equip (+junk/lock)
    for _ in range(n_items):
        for _s in range(9):
            off = _skip_string(mv, off, endian)
        off += gear_tail

    if off + 8 > len(data):
        raise WsgError("truncated before backpack fields")
    off_backpack = off
    backpack = _u32(mv, off, endian)
    off += 4
    off_equip = off
    equip = _u32(mv, off, endian)

    return WsgInfo(
        endian=endian,
        version=version,
        revision=revision,
        class_path=class_path,
        level=level,
        experience=experience,
        skill_points=skill_points,
        unknown1=unknown1,
        cash=cash,
        finished_pt1=finished_pt1,
        backpack_size=backpack,
        equip_slots=equip,
        off_level=off_level,
        off_experience=off_experience,
        off_skill_points=off_skill_points,
        off_cash=off_cash,
        off_finished_pt1=off_finished,
        off_backpack=off_backpack,
        off_equip=off_equip,
        is_enhanced=is_enhanced,
        skills=tuple(skills),
        ammo=tuple(ammo),
        skill_start=skill_start,
        skill_end=skill_end,
        ammo_start=ammo_start,
        ammo_end=ammo_end,
    )


def _gear_level_offset(gear_start: int, endian: str) -> int:
    # After int32 qty: LE stores unk i16 then level i16; BE stores level i16 then unk i16
    return gear_start + 4 if endian == ">" else gear_start + 6


def gear_parts(data: bytes, index: int, values=None, *, row=None):
    if row is None:
        row = next((item for item in list_inventory(data) if item["index"] == index), None)
    if row is None:
        raise WsgError("The selected gear no longer exists")
    endian = _detect_endian(data)
    offset = row["block_start"]
    originals = []
    for _ in range(14 if row["kind"] == "weapon" else 9):
        start = offset
        value, offset = _read_string(memoryview(data), offset, endian)
        originals.append((value, data[start:offset]))
    if values is None:
        labels = WEAPON_SLOTS if row["kind"] == "weapon" else ITEM_SLOTS
        return {"fields": [{"label": label, "value": part} for label, (part, _) in zip(labels, originals)],
                "help": "Choose the parts for this item. Empty slots are allowed."}
    if len(values) != len(originals):
        raise WsgError(f"This item needs {len(originals)} parts.")
    encoded = []
    for value, (original, raw) in zip(values, originals):
        if value == original:
            encoded.append(raw)
        elif not value:
            encoded.append(struct.pack(endian + "i", 0))
        elif len(value) > 2048 or not value.isascii() or any(ord(ch) < 32 for ch in value):
            raise WsgError("One of the part names is not valid.")
        else:
            encoded.append(struct.pack(endian + "i", len(value) + 1) + value.encode("ascii") + b"\0")
    result = data[:row["block_start"]] + b"".join(encoded) + data[offset:]
    if len(list_inventory(result)) != len(list_inventory(data)):
        raise WsgError("The edited item did not pass its check. Nothing was changed.")
    return result


def read_gear_records(data, off, count, kind, endian, enhanced, start_index=0):
    if count > 5000:
        raise WsgError("The items in this save look damaged.")
    mv = memoryview(data)
    gear_tail = 20 if enhanced else 12
    rows = []
    for i in range(count):
        block_start = off
        parts = []
        for _s in range(14 if kind == "weapon" else 9):
            p, off = _read_string(mv, off, endian)
            parts.append(p)
        gear_start = off
        if gear_start + gear_tail > len(mv):
            raise WsgError("The items in this save are incomplete.")
        lvl_off = _gear_level_offset(gear_start, endian)
        quantity, packed, equipped = struct.unpack_from(endian + "III", mv, gear_start)
        junk, locked = struct.unpack_from(endian + "II", mv, gear_start + 12) if enhanced else (0, 0)
        gear = Gear(tuple(parts), quantity, packed, junk, locked)
        label = gear.name
        off += gear_tail
        part_rows = []
        for slot, p in zip(WEAPON_SLOTS if kind == "weapon" else ITEM_SLOTS, parts):
            if not p:
                continue
            short = part_display_name(slot, p, "enhanced" if enhanced else "classic")
            part_rows.append({"slot": slot, "name": short, "path": p})
        row = {
            "index": start_index + i,
            "bag": "backpack",
            "kind": kind,
            **gear.row_fields(),
            "part_paths": parts,
            "label": label[:60],
            "name": label[:60],
            "parts": part_rows,
            "level_offset": lvl_off,
            "block_start": block_start,
            "block_end": off,
            "equip_offset": gear_start + 8,
        }
        if equipped > 0:
            row["equip_slot"] = int(equipped)
            row["equipped_slot"] = ({1: "Up", 2: "Down", 3: "Left", 4: "Right"}.get(equipped, str(equipped))
                                    if kind == "weapon" else "Gear")
        rows.append(row)
    return rows, off


def list_inventory(data: bytes) -> list[dict]:
    """List items then weapons with part summary + level + byte offset for level i16."""
    endian = _detect_endian(data)
    mv = memoryview(data)
    info = parse_wsg(data)
    off = 3 + 4 + 4 + 4  # magic handled in parse; restart walk for gear
    # Re-walk to item block (same as parse_wsg)
    off = 3
    off += 4  # version
    off += 4  # PLYR
    off += 4  # revision
    _, off = _read_string(mv, off, endian)
    off += 4 * 6  # level..finished
    n_skills = _u32(mv, off, endian)
    off += 4
    for _ in range(n_skills):
        off = _skip_string(mv, off, endian)
        off += 12
    off += 16
    n_pools = _u32(mv, off, endian)
    off += 4
    for _ in range(n_pools):
        off = _skip_string(mv, off, endian)
        off = _skip_string(mv, off, endian)
        off += 8
    rows: list[dict] = []
    items_count_off = off
    n_items = _u32(mv, off, endian)
    off += 4
    rows, off = read_gear_records(data, off, n_items, "item", endian, info.is_enhanced)
    # backpack + equip already known sizes but we need weapon count after those fields
    off = info.off_backpack + 8
    weapons_count_off = off
    n_weapons = _u32(mv, off, endian)
    off += 4
    if n_weapons > 5000:
        raise WsgError("The weapons in this save look damaged.")
    weapons, off = read_gear_records(data, off, n_weapons, "weapon", endian, info.is_enhanced, len(rows))
    rows.extend(weapons)
    # stash section meta on first row for writers
    if rows:
        rows[0]["_items_count_off"] = items_count_off
        rows[0]["_weapons_count_off"] = weapons_count_off
        rows[0]["_endian"] = endian
    return rows


def remove_inventory_indexes(data: bytes, indexes: list[int]) -> tuple[bytes, int]:
    """Delete gear blocks by index (items then weapons). Returns (new_bytes, removed_count)."""
    rows = list_inventory(data)
    if not rows:
        return data, 0
    remove = set(int(i) for i in indexes)
    keep_items = [r for r in rows if r.get("kind") == "item" and int(r["index"]) not in remove]
    keep_weaps = [r for r in rows if r.get("kind") == "weapon" and int(r["index"]) not in remove]
    removed = len(rows) - len(keep_items) - len(keep_weaps)
    if removed <= 0:
        return data, 0
    endian = rows[0].get("_endian") or _detect_endian(data)
    items_count_off = int(rows[0]["_items_count_off"])
    weapons_count_off = int(rows[0]["_weapons_count_off"])
    # Item blocks live between count+4 and backpack field
    info = parse_wsg(data)
    item_rows = [r for r in rows if r.get("kind") == "item"]
    weap_rows = [r for r in rows if r.get("kind") == "weapon"]
    items_payload_start = items_count_off + 4
    items_payload_end = info.off_backpack if info.off_backpack is not None else items_payload_start
    weap_payload_start = weapons_count_off + 4
    weap_payload_end = weap_rows[-1]["block_end"] if weap_rows else weap_payload_start
    # After weapons: rest of file
    tail_start = weap_payload_end
    new_items = b"".join(data[int(r["block_start"]) : int(r["block_end"])] for r in keep_items)
    new_weaps = b"".join(data[int(r["block_start"]) : int(r["block_end"])] for r in keep_weaps)
    mid = data[items_payload_end:weap_payload_start]  # backpack/equip + weapon count placeholder area
    # Rebuild: head through items count, new count, new items, mid (includes old weapon count field), replace count, new weaps, tail
    head = bytearray(data[:items_count_off])
    out = bytearray()
    out += head
    out += struct.pack(endian + "I", len(keep_items))
    out += new_items
    # mid starts at backpack; includes backpack+equip+weapon count (4 bytes at start of weap section)
    # weapons_count_off is absolute; after size change, recompute
    # Safer: take bytes from backpack through weapons_count_off inclusive of the 4-byte count, then overwrite count
    mid_start = items_payload_end
    mid_bytes = bytearray(data[mid_start:weapons_count_off + 4])
    struct.pack_into(endian + "I", mid_bytes, len(mid_bytes) - 4, len(keep_weaps))
    out += mid_bytes
    out += new_weaps
    out += data[tail_start:]
    return bytes(out), removed


def duplicate_inventory_indexes(data: bytes, indexes: list[int]) -> tuple[bytes, int]:
    """Append copies of selected gear blocks to the end of their section."""
    rows = list_inventory(data)
    if not rows:
        return data, 0
    wanted = set(int(i) for i in indexes)
    copies = [r for r in rows if int(r["index"]) in wanted]
    if not copies:
        return data, 0
    # Implement as: keep all + append copies via remove/rebuild with extras
    endian = rows[0].get("_endian") or _detect_endian(data)
    items_count_off = int(rows[0]["_items_count_off"])
    weapons_count_off = int(rows[0]["_weapons_count_off"])
    info = parse_wsg(data)
    item_rows = [r for r in rows if r.get("kind") == "item"]
    weap_rows = [r for r in rows if r.get("kind") == "weapon"]
    items_payload_end = info.off_backpack if info.off_backpack is not None else items_count_off + 4
    weap_payload_end = weap_rows[-1]["block_end"] if weap_rows else weapons_count_off + 4
    def copy_block(row):
        start, end = row["block_start"], row["block_end"]
        copy = bytearray(data[start:end])
        struct.pack_into(endian + "I", copy, row["equip_offset"] - start, 0)
        return bytes(copy)

    extra_items = b"".join(copy_block(row) for row in copies if row["kind"] == "item")
    extra_weaps = b"".join(copy_block(row) for row in copies if row["kind"] == "weapon")
    n_items = len(item_rows) + sum(1 for r in copies if r.get("kind") == "item")
    n_weaps = len(weap_rows) + sum(1 for r in copies if r.get("kind") == "weapon")
    out = bytearray()
    out += data[:items_count_off]
    out += struct.pack(endian + "I", n_items)
    out += data[items_count_off + 4 : items_payload_end]
    out += extra_items
    mid = bytearray(data[items_payload_end : weapons_count_off + 4])
    struct.pack_into(endian + "I", mid, len(mid) - 4, n_weaps)
    out += mid
    out += data[weapons_count_off + 4 : weap_payload_end]
    out += extra_weaps
    out += data[weap_payload_end:]
    return bytes(out), len(copies)


def mass_set_item_levels(data: bytes, level: int, indexes: list[int] | None = None) -> tuple[bytes, int]:
    rows = list_inventory(data)
    buf = bytearray(data)
    endian = _detect_endian(data)
    n = 0
    lvl = max(1, min(int(level), 69))
    wanted = set(int(i) for i in indexes) if indexes is not None else None
    for row in rows:
        if wanted is not None and int(row["index"]) not in wanted:
            continue
        if "level_offset" not in row:
            continue
        off = int(row["level_offset"])
        struct.pack_into(endian + "H", buf, off, lvl)
        n += 1
    return bytes(buf), n


def character_appearance(data: bytes):
    """Locate appearance after the base backpack, challenges and mission records."""
    try:
        info = parse_wsg(data)
        rows = list_inventory(data)
        offset = max((row["block_end"] for row in rows if row["kind"] == "weapon"),
                     default=info.off_backpack + 12)
        endian = info.endian
        view = memoryview(data)

        def count(limit=5000):
            nonlocal offset
            number = _u32(view, offset, endian)
            offset += 4
            if number > limit:
                raise WsgError("Part of this save looks damaged.")
            return number

        offset += 4 + _u32(view, offset, endian)
        for _ in range(count()):
            offset = _skip_string(view, offset, endian)
        offset = _skip_string(view, offset, endian) + 32
        for _ in range(count(20)):
            offset = _skip_string(view, offset + 4, endian)
            for _ in range(count()):
                offset = _skip_string(view, offset, endian) + 12
                for _ in range(count()):
                    offset = _skip_string(view, offset, endian) + 4
        offset = _skip_string(view, offset + 4, endian)
        start = offset
        name, offset = _read_string(view, offset, endian)
        colors = [bytes(view[offset + i:offset + i + 3]).hex() for i in (0, 4, 8)]
        if offset + 16 > len(data):
            raise WsgError("The appearance in this save is incomplete.")
        return name, colors, start, offset
    except (WsgError, struct.error):
        return None



def apply_actions(data: bytes, actions: dict) -> tuple[bytes, list[str]]:
    info = parse_wsg(data)
    buf = bytearray(data)
    changes: list[str] = []
    e = info.endian

    raw_fields = actions.get("raw_fields") or {}
    mapped = {
        "level": "set_level",
        "experience": "set_experience_bl1",
        "skill_points": "set_skill_points",
        "cash": "set_money",
        "finished_pt1": "set_playthrough_bl1",
        "backpack": "set_backpack_bl1",
    }
    for key, action in mapped.items():
        if key in raw_fields and action not in actions:
            actions[action] = int(raw_fields[key])

    if "set_money" in actions and actions["set_money"] is not None:
        cash = max(0, int(actions["set_money"]))
        _write_u32(buf, info.off_cash, cash, e)
        changes.append(f"Cash → {cash}")
    elif actions.get("max_money") or actions.get("max_cash"):
        _write_u32(buf, info.off_cash, MAX_CASH, e)
        changes.append(f"Cash → {MAX_CASH}")

    if "set_skill_points" in actions and actions["set_skill_points"] is not None:
        sp = max(0, int(actions["set_skill_points"]))
        _write_u32(buf, info.off_skill_points, sp, e)
        changes.append(f"Skill points → {sp}")

    if "set_level" in actions and actions["set_level"] is not None:
        lvl = max(1, min(int(actions["set_level"]), 69))
        xp = xp_for_level(lvl)
        _write_u32(buf, info.off_level, lvl, e)
        _write_u32(buf, info.off_experience, xp, e)
        changes.append(f"Level → {lvl} (XP {xp})")

    for key, label, offset, minimum, maximum in (
        ("set_experience_bl1", "Experience", info.off_experience, 0, 0xFFFFFFFF),
        ("set_backpack_bl1", "Backpack slots", info.off_backpack, 0, 0xFFFFFFFF),
        ("set_weapon_slots_bl1", "Weapon slots", info.off_equip, 0, 4),
        ("set_playthrough_bl1", "Playthrough 2", info.off_finished_pt1, 0, 1),
    ):
        if key in actions:
            value = actions[key]
            if type(value) is not int or not minimum <= value <= maximum:
                raise WsgError(f"{label} must be between {minimum} and {maximum}")
            _write_u32(buf, offset, value, e)
            changes.append(f"{label} → {value}")

    if actions.get("max_skill_points"):
        _write_u32(buf, info.off_skill_points, MAX_SKILL_POINTS, e)
        changes.append(f"Skill points → {MAX_SKILL_POINTS}")

    if actions.get("unlock_tvhm") or actions.get("unlock_pt2") or actions.get("unlock_mayhem"):
        _write_u32(buf, info.off_finished_pt1, 1, e)
        changes.append("Unlocked Playthrough 2")

    if actions.get("unlock_slots_bl1"):
        _write_u32(buf, info.off_equip, 4, e)
        changes.append("Unlocked four weapon slots")

    if actions.get("max_backpack") or actions.get("unlock_sdu"):
        if info.off_backpack is None:
            raise WsgError("backpack offset missing")
        bp = MAX_BACKPACK_ENHANCED if info.is_enhanced else MAX_BACKPACK_CLASSIC
        _write_u32(buf, info.off_backpack, bp, e)
        changes.append(f"Backpack slots → {bp}")

    if not changes:
        # still validate by re-parse
        parse_wsg(bytes(buf))
        return bytes(buf), []

    # verify still parses
    parse_wsg(bytes(buf))
    return bytes(buf), changes


def class_short(class_path: str) -> str:
    if not class_path:
        return "?"
    name = class_path.rsplit(".", 1)[-1]
    if name.startswith("CharacterClass_"):
        name = name[len("CharacterClass_") :]
    return name
