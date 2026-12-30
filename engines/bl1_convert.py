"""Convert a Classic Borderlands 1 WSG into a GOTY Enhanced character."""

from __future__ import annotations

import struct

from .bl1_bank import BANK_ID, SECONDARY_PACK_ID, Bank, Backpack, dlc_sections
from .bl1_campaign import Campaign
from .bl1_character import CLASSIC_REVISION, verify
from .bl1_console import convert as convert_endian
from .bl1_wsg import ENHANCED_REVISION, WsgError, _u32, list_inventory, parse_wsg, read_gear_records

CLASSIC_GEAR_TAIL = 12
ENHANCED_GEAR_TAIL = 20
ENHANCED_APPEARANCE_EXTRA = 85
ENHANCED_FOOTER = 80
EXTRA_COUNTERS = (275, 276, 277)


def _expand_gear_block(raw: bytes, start: int, count: int, kind: str, endian: str) -> tuple[bytes, int]:
    rows, end = read_gear_records(raw, start, count, kind, endian, False)
    out = bytearray()
    for row in rows:
        block = raw[row["block_start"] : row["block_end"]]
        if len(block) < CLASSIC_GEAR_TAIL:
            raise WsgError("An item in this Classic save is incomplete.")
        out += block + bytes(ENHANCED_GEAR_TAIL - CLASSIC_GEAR_TAIL)
    return bytes(out), end


def _inventory_count_offset(raw: bytes) -> int:
    info = parse_wsg(raw)
    rows = list_inventory(raw)
    if rows:
        return int(rows[0]["_items_count_off"])
    return info.off_backpack - 4


def _expand_inventory(raw: bytes, endian: str) -> tuple[bytes, int]:
    info = parse_wsg(raw)
    off = _inventory_count_offset(raw)
    n_items = _u32(raw, off, endian)
    items, off = _expand_gear_block(raw, off + 4, n_items, "item", endian)
    if off != info.off_backpack:
        raise WsgError("The backpack in this Classic save could not be read.")
    backpack = raw[off : off + 8]
    off += 8
    n_weapons = _u32(raw, off, endian)
    weapons, weapons_end = _expand_gear_block(raw, off + 4, n_weapons, "weapon", endian)
    rebuilt = (
        struct.pack(endian + "I", n_items)
        + items
        + backpack
        + struct.pack(endian + "I", n_weapons)
        + weapons
    )
    return rebuilt, weapons_end


def _expand_challenges(raw: bytes, start: int, endian: str) -> tuple[bytes, int]:
    stats_length = _u32(raw, start, endian)
    block_end = start + 4 + stats_length
    if stats_length < 10 or block_end > len(raw):
        raise WsgError("The challenges in this Classic save are incomplete.")
    marker, length, count = struct.unpack_from(endian + "IIH", raw, start + 4)
    if marker != 3 or length != stats_length - 8 or length != 2 + count * 7:
        raise WsgError("The challenges in this Classic save could not be read.")
    records = raw[start + 14 : start + 14 + count * 7]
    present = set()
    for index in range(count):
        stat_id, _kind, _value = struct.unpack_from(endian + "HBi", records, index * 7)
        present.add(stat_id)
    extra = bytearray()
    for key in EXTRA_COUNTERS:
        encoded = 0x600 + key
        if encoded not in present:
            extra += struct.pack(endian + "HBi", encoded, 1, 0)
    new_count = count + (len(extra) // 7)
    new_length = 2 + new_count * 7
    new_stats = 8 + new_length
    rebuilt = (
        struct.pack(endian + "I", new_stats)
        + struct.pack(endian + "IIH", 3, new_length, new_count)
        + records
        + extra
    )
    return rebuilt, block_end


def _expand_secondary(raw: bytes, section_start: int, section_end: int, endian: str) -> bytes:
    payload = raw[section_start:section_end]
    if not payload:
        raise WsgError("This Classic save has no DLC backpack.")
    if payload[0] == 0:
        return bytes([3]) + payload[1:]
    if len(payload) < 9:
        raise WsgError("The DLC backpack in this Classic save is incomplete.")
    offset = 1
    n_items = _u32(payload, offset, endian)
    items, offset = _expand_gear_block(payload, offset + 4, n_items, "item", endian)
    n_weapons = _u32(payload, offset, endian)
    weapons, offset = _expand_gear_block(payload, offset + 4, n_weapons, "weapon", endian)
    if offset > len(payload):
        raise WsgError("The DLC backpack in this Classic save looks damaged.")
    return (
        bytes([3])
        + struct.pack(endian + "I", n_items)
        + items
        + struct.pack(endian + "I", n_weapons)
        + weapons
        + payload[offset:]
    )


def convert_classic_to_enhanced(raw: bytes) -> bytes:
    info = parse_wsg(raw)
    if info.is_enhanced:
        verify(raw, allow_console=True)
        return raw
    if info.version != 2 or info.revision != CLASSIC_REVISION:
        raise WsgError("Choose a Classic Borderlands save.")
    if info.endian == ">":
        raw = convert_endian(raw, "big-to-pc")
        info = parse_wsg(raw)
    if info.endian != "<":
        raise WsgError("This Classic save could not be converted.")
    verify(raw, allow_console=True)
    endian = info.endian
    camp = Campaign(raw)
    if camp.echoes is None:
        raise WsgError("The ECHO logs in this Classic save could not be read.")

    inventory, weapons_end = _expand_inventory(raw, endian)
    challenges, challenge_end = _expand_challenges(raw, weapons_end, endian)
    head_end = camp.appearance[3] + 16
    if head_end > len(raw):
        raise WsgError("The appearance in this Classic save is incomplete.")

    body = bytearray(raw[: _inventory_count_offset(raw)])
    body += inventory
    body += challenges
    body += raw[challenge_end:head_end]
    body += bytes(ENHANCED_APPEARANCE_EXTRA)
    body += raw[head_end:]

    # Header and campaign revision both store 0x23 on Classic saves.
    struct.pack_into(endian + "I", body, 11, ENHANCED_REVISION)
    slot_shift = (len(inventory) - (weapons_end - _inventory_count_offset(raw))) + (len(challenges) - (challenge_end - weapons_end))
    revision_off = camp.save_slot_offset + 4 + slot_shift
    stored_revision = _u32(body, revision_off, endian)
    if stored_revision != CLASSIC_REVISION:
        raise WsgError("The campaign in this Classic save could not be read.")
    struct.pack_into(endian + "I", body, revision_off, ENHANCED_REVISION)

    converted = bytes(body)
    sections = dlc_sections(converted)
    if BANK_ID not in sections or SECONDARY_PACK_ID not in sections:
        raise WsgError("The converted save has no bank or DLC backpack, so it was not kept.")

    # Rewrite DLC sections from the end so earlier offsets stay valid.
    pack = sections[SECONDARY_PACK_ID]
    converted = pack.replace(converted, _expand_secondary(converted, pack.start, pack.end, endian), endian)
    sections = dlc_sections(converted)
    bank = sections[BANK_ID]
    bank_body = bytearray(converted[bank.start : bank.end])
    if not bank_body:
        raise WsgError("The converted bank is empty.")
    bank_body[0] = 2
    converted = bank.replace(converted, bytes(bank_body), endian)
    converted += bytes(ENHANCED_FOOTER)

    checked = verify(converted, allow_console=True)
    if not checked.info.is_enhanced or checked.info.revision != ENHANCED_REVISION:
        raise WsgError("The save could not be converted to GOTY Enhanced.")
    Backpack(converted)
    Bank(converted)
    Campaign(converted)
    return converted


def convert_save_file(source, destination) -> dict:
    raw = source.read_bytes() if hasattr(source, "read_bytes") else open(source, "rb").read()
    converted = convert_classic_to_enhanced(raw)
    if hasattr(destination, "write_bytes"):
        destination.write_bytes(converted)
    else:
        with open(destination, "wb") as handle:
            handle.write(converted)
    info = parse_wsg(converted)
    camp = Campaign(converted)
    return {
        "ok": True,
        "name": camp.appearance[0],
        "class_path": info.class_path,
        "level": info.level,
        "revision": info.revision,
        "enhanced": info.is_enhanced,
        "size": len(converted),
        "slot": camp.save_slot,
    }
