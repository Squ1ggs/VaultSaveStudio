"""Character-bank records in the BL1 WSG DLC section."""
from __future__ import annotations

import struct
from dataclasses import dataclass
from .bl1_gear import Gear, ITEM_BANK_ORDER, ITEM_SLOTS as BACKPACK_ITEM_SLOTS, WEAPON_SLOTS, part_display_name

from .bl1_wsg import (
    WsgError, _read_string, _skip_string, _u32, character_appearance, gear_parts,
    list_inventory, parse_wsg, read_gear_records,
)

BANK_ID = 0x43211234
SECONDARY_PACK_ID = 0x234BA901
ITEM_SLOTS = tuple(BACKPACK_ITEM_SLOTS[index] for index in ITEM_BANK_ORDER)


@dataclass(frozen=True)
class Section:
    outer_size: int
    size_offset: int
    start: int
    end: int

    def replace(self, raw: bytes, body: bytes, endian: str) -> bytes:
        delta = len(body) - (self.end - self.start)
        result = bytearray(raw[:self.start] + body + raw[self.end:])
        _write_int(result, self.size_offset, len(body), endian)
        _write_int(result, self.outer_size, _u32(raw, self.outer_size, endian) + delta, endian)
        return bytes(result)


def _write_int(buffer, offset, value, endian):
    struct.pack_into(endian + "I", buffer, offset, value)


def dlc_sections(raw: bytes) -> dict[int, Section]:
    appearance = character_appearance(raw)
    if appearance is None:
        return {}
    info = parse_wsg(raw)
    endian = info.endian
    view = memoryview(raw)
    offset = appearance[3] + 16 + (85 if info.is_enhanced else 0)

    def count(limit=10_000):
        nonlocal offset
        n = _u32(view, offset, endian)
        offset += 4
        if n > limit:
            raise WsgError("The DLC part of this save looks damaged.")
        return n

    for _ in range(2):
        entries = count()
        offset += entries * 4
    for _ in range(count(50)):
        offset += 4
        for _ in range(count()):
            offset = _skip_string(view, offset, endian) + 8
    outer_size = offset
    end = outer_size + 4 + count(len(raw))
    if end > len(raw):
        raise WsgError("The DLC part of this save is incomplete.")
    sections = {}
    while offset < end:
        start = offset + 8
        if start > end:
            raise WsgError("The DLC part of this save is incomplete.")
        kind, size = struct.unpack_from(endian + "II", view, offset)
        if kind in sections or start + size > end:
            raise WsgError("The DLC part of this save looks damaged.")
        sections[kind] = Section(outer_size, offset + 4, start, start + size)
        offset = start + size
    return sections


@dataclass(frozen=True)
class BankItem:
    weapon: bool
    parts: tuple[str, ...]
    part_bytes: tuple[bytes, ...]
    packed_level: bytes
    footer: bytes

    def encode(self, endian: str, parts=None, level=None, duplicate=False, *, quantity=None, quality=None) -> bytes:
        result = bytearray([1 if self.weapon else 2])
        if parts is None:
            parts = self.parts
        if len(parts) != len(self.parts):
            raise WsgError(f"This bank item needs {len(self.parts)} parts.")
        for index, (value, old, original) in enumerate(zip(parts, self.parts, self.part_bytes)):
            if value == old:
                result += original
            else:
                result += encode_part(value, endian)
            if index == 2:
                if value in ("None", ""):
                    raise WsgError("This part can't be left empty on a bank item.")
                bits = _u32(self.packed_level, 0, endian)
                gear = self.gear(endian)
                grade = parts[0 if self.weapon else 1]
                if level is not None or quality is not None or grade.casefold() != gear.parts[0].casefold():
                    bits = gear.edited((grade, *gear.parts[1:]), level=level, quality=quality).packed
                result += struct.pack(endian + "I", bits)
        footer = bytearray(self.footer)
        if quantity is not None:
            value = int(quantity)
            if self.weapon:
                if not 0 <= value <= 0xFFFFFFFF:
                    raise WsgError("Loaded ammo must be between 0 and 4294967295")
                struct.pack_into(endian + "I", footer, 12 if len(footer) == 16 else 10, value)
            elif not 0 <= value <= 255:
                raise WsgError("Bank item quantity must be between 0 and 255")
            else:
                footer[10] = value
        if duplicate:
            footer[8] = 0
        return bytes(result + footer)

    def gear(self, endian):
        parts = self.parts if self.weapon else tuple(self.parts[ITEM_BANK_ORDER.index(i)] for i in range(9))
        enhanced = len(self.footer) in (13, 16)
        if self.weapon:
            quantity = _u32(self.footer, 12 if enhanced else 10, endian)
            junk, locked = self.footer[10:12] if enhanced else (0, 0)
        else:
            quantity = self.footer[10]
            junk, locked = self.footer[11:13] if enhanced else (0, 0)
        return Gear(parts, quantity, _u32(self.packed_level, 0, endian), junk, locked)

    def row(self, index: int, endian: str) -> dict:
        slots = WEAPON_SLOTS if self.weapon else ITEM_SLOTS
        gear = self.gear(endian)
        label = gear.name
        return {
            "index": index, "bag": "bank", "name": label, "label": label,
            "kind": "weapon" if self.weapon else "item", **gear.row_fields(),
            "part_paths": list(self.parts),
            "parts": [{"slot": slot, "path": part, "name": part_display_name(slot, part)}
                      for slot, part in zip(slots, self.parts) if part not in ("", "None")],
        }


def encode_part(value: str, endian: str) -> bytes:
    if value in ("None", ""):
        return bytes(25)
    fields = value.split(".")
    if not 1 <= len(fields) <= 6 or any(not field or not field.isprintable() for field in fields):
        raise WsgError("That part name is not valid.")
    result = bytearray(b"\x20" + bytes(4 * (6 - len(fields))))
    for field in fields:
        encoded = field.encode("cp1252") + b"\0"
        if len(encoded) > 1024:
            raise WsgError("That part name is too long.")
        result += struct.pack(endian + "I", len(encoded)) + encoded
    return bytes(result)


def _parts_at(data, offset, endian):
    kind = data[offset]
    if kind not in (1, 2):
        raise WsgError("The bank has an item Studio doesn't recognise.")
    offset += 1
    parts, part_bytes = [], []
    level = b""
    for index in range(14 if kind == 1 else 9):
        start = offset
        marker = data[offset]
        offset += 1
        if marker == 0:
            offset += 24
            value = "None"
        elif marker == 32:
            padding = 0
            while padding < 5 and _u32(data, offset, endian) == 0:
                padding += 1
                offset += 4
            names = []
            for _ in range(6 - padding):
                part, offset = _read_string(data, offset, endian)
                if not part:
                    raise WsgError("A bank item has an empty part name.")
                names.append(part)
            value = ".".join(names)
        else:
            raise WsgError("The bank has a part Studio doesn't recognise.")
        parts.append(value)
        part_bytes.append(bytes(data[start:offset]))
        if index == 2:
            if marker == 0 or offset + 4 > len(data):
                raise WsgError("A bank item has no level.")
            level = bytes(data[offset:offset + 4])
            offset += 4
    if offset + 10 > len(data) or data[offset + 9] != 1:
        raise WsgError("The bank has an item Studio doesn't recognise.")
    return kind == 1, tuple(parts), tuple(part_bytes), level, offset


class Bank:
    def __init__(self, raw: bytes):
        self.raw = raw
        info = parse_wsg(raw)
        self.endian = info.endian
        self.section = dlc_sections(raw).get(BANK_ID)
        self.items: list[BankItem] = []
        if self.section is None:
            return
        section = self.section
        data = memoryview(raw)[section.start:section.end]
        self.capacity, count = struct.unpack_from(self.endian + "II", data, 1)
        if count > 5000:
            raise WsgError("The bank in this save looks damaged.")
        # Enhanced saves can carry the older footer on migrated entries.
        records = {9: []}
        for _ in range(count):
            next_records = {}
            for offset, items in records.items():
                try:
                    weapon, parts, fields, level, footer_at = _parts_at(data, offset, self.endian)
                except (WsgError, struct.error, IndexError):
                    continue
                lengths = ((16, 14) if weapon else (13, 11)) if info.is_enhanced else ((14,) if weapon else (11,))
                for size in lengths:
                    after = footer_at + size
                    if after <= len(data):
                        footer = bytes(data[footer_at:after])
                        next_records.setdefault(after, items + [BankItem(weapon, parts, fields, level, footer)])
            records = next_records
            if not records or len(records) > 32:
                raise WsgError("The bank in this save could not be read.")
        end = max(records)
        self.items = records[end]
        self.suffix = bytes(data[end:])

    def rows(self):
        return [item.row(i, self.endian) for i, item in enumerate(self.items)]

    def save(self, records: list[bytes], capacity=None):
        if self.section is None:
            raise WsgError("Unlock the bank on this character before editing it")
        cap = self.capacity if capacity is None else int(capacity)
        floor = len(records) if capacity is not None else 0
        if not floor <= cap <= 5000 or len(records) > max(cap, len(self.items)):
            raise WsgError("Bank capacity must fit its gear and be at most 5000")
        body = bytes([self.raw[self.section.start]]) + struct.pack(self.endian + "II", cap, len(records))
        raw = self.section.replace(self.raw, body + b"".join(records) + self.suffix, self.endian)
        check = Bank(raw)
        if [item.encode(self.endian) for item in check.items] != records or check.suffix != self.suffix:
            raise WsgError("The bank did not pass its check. Nothing was changed.")
        return raw


class Backpack:
    def __init__(self, raw: bytes):
        self.raw = raw
        self.info = parse_wsg(raw)
        self.endian = self.info.endian
        self.primary = list_inventory(raw)
        self.secondary = []
        self.section = dlc_sections(raw).get(SECONDARY_PACK_ID)
        if self.section and raw[self.section.start]:
            offset = self.section.start + 1
            items, offset = read_gear_records(raw, offset + 4, _u32(raw, offset, self.endian), "item",
                                              self.endian, self.info.is_enhanced, len(self.primary))
            weapons, offset = read_gear_records(raw, offset + 4, _u32(raw, offset, self.endian), "weapon",
                                                self.endian, self.info.is_enhanced, len(self.primary) + len(items))
            if offset > self.section.end:
                raise WsgError("The DLC backpack in this save looks damaged.")
            self.secondary = items + weapons
            self.secondary_end = offset
            self.secondary_enabled = True
        else:
            self.secondary_enabled = False
        self.items = self.primary + self.secondary

    def _block(self, row):
        return self.raw[row["block_start"]:row["block_end"]]

    def _group(self, rows, removed, additions):
        groups = {"item": [], "weapon": []}
        for row in rows:
            if row["index"] not in removed:
                groups[row["kind"]].append(self._block(row))
        for kind, block in additions:
            groups[kind].append(block)
        return tuple(struct.pack(self.endian + "I", len(entries)) + b"".join(entries) for entries in groups.values())

    def save(self, removed=(), additions=()):
        removed = set(removed)
        primary, secondary = [], []
        for kind, block, needs_secondary in additions:
            (secondary if self.secondary_enabled and needs_secondary else primary).append((kind, block))
        raw = self.raw
        if self.secondary_enabled and (secondary or removed.intersection(row["index"] for row in self.secondary)):
            section = self.section
            item_data, weapon_data = self._group(self.secondary, removed, secondary)
            payload = raw[section.start:section.start + 1] + item_data + weapon_data + raw[self.secondary_end:section.end]
            raw = section.replace(raw, payload, self.endian)
        if primary or removed.intersection(row["index"] for row in self.primary):
            first = self.primary[0] if self.primary else {}
            start = first.get("_items_count_off", self.info.off_backpack - 4)
            weapons_end = max((row["block_end"] for row in self.primary if row["kind"] == "weapon"),
                              default=self.info.off_backpack + 12)
            item_data, weapon_data = self._group(self.primary, removed, primary)
            raw = (raw[:start] + item_data + raw[self.info.off_backpack:self.info.off_backpack + 8]
                   + weapon_data + raw[weapons_end:])
        if len(Backpack(raw).items) != len(self.items) - len(removed) + len(additions):
            raise WsgError("The DLC backpack did not pass its check. Nothing was changed.")
        return raw

    def to_bank(self, row):
        return self.bank_item(self.gear(row))

    def gear(self, row):
        offset = row["equip_offset"] - 8
        quantity, packed = struct.unpack_from(self.endian + "II", self.raw, offset)
        junk, locked = (struct.unpack_from(self.endian + "II", self.raw, offset + 12)
                        if self.info.is_enhanced else (0, 0))
        return Gear(tuple(row["part_paths"]), quantity, packed, junk, locked)

    def bank_item(self, gear):
        parts = tuple(part or "None" for part in gear.parts)
        weapon = gear.kind == "weapon"
        if not weapon:
            parts = tuple(parts[index] for index in ITEM_BANK_ORDER)
        if parts[2] == "None":
            raise WsgError("This gear can't be stored in the bank.")
        quantity = gear.quantity
        footer = bytes(9) + b"\x01"
        enhanced = self.info.is_enhanced
        junk, locked = gear.junk, gear.locked
        if weapon:
            if enhanced:
                footer += bytes([bool(junk), bool(locked)])
            footer += struct.pack(self.endian + "I", quantity)
        else:
            if quantity > 255:
                raise WsgError("There are too many of this item to store in the bank.")
            footer += bytes([quantity])
            if enhanced:
                footer += bytes([bool(junk), bool(locked)])
        return BankItem(weapon, parts, tuple(encode_part(part, self.endian) for part in parts),
                        struct.pack(self.endian + "I", gear.packed), footer)

    def from_bank(self, item: BankItem):
        parts = item.parts
        kind = "weapon" if item.weapon else "item"
        if not item.weapon:
            parts = tuple(parts[ITEM_BANK_ORDER.index(i)] for i in range(len(ITEM_BANK_ORDER)))
        block = bytearray()
        for part in parts:
            value = (part or "None").encode("cp1252") + b"\0"
            block += struct.pack(self.endian + "I", len(value)) + value
        footer = item.footer
        enhanced = len(footer) in (13, 16)
        if item.weapon:
            quantity = _u32(footer, 12 if enhanced else 10, self.endian)
            junk, locked = footer[10:12] if enhanced else (0, 0)
        else:
            quantity = footer[10]
            junk, locked = footer[11:13] if enhanced else (0, 0)
        block += struct.pack(self.endian + "I", quantity) + item.packed_level + bytes(4)
        if self.info.is_enhanced:
            block += struct.pack(self.endian + "II", junk, locked)
        level = item.gear(self.endian).level
        return kind, bytes(block), bool(level or parts[0].casefold().startswith("dlc"))

    def edit(self, row, parts, **metadata):
        result = gear_parts(self.raw, row["index"], parts, row=row)
        delta = len(result) - len(self.raw)
        gear = self.gear(row)
        if metadata or (parts[0] or "").casefold() != gear.parts[0].casefold():
            updated = gear.edited(parts, **metadata)
            patched = bytearray(result)
            struct.pack_into(self.endian + "II", patched, row["equip_offset"] - 8 + delta,
                             updated.quantity, updated.packed)
            result = bytes(patched)
        if row in self.secondary:
            corrected = bytearray(result)
            for offset in (self.section.size_offset, self.section.outer_size):
                _write_int(corrected, offset, _u32(self.raw, offset, self.endian) + delta, self.endian)
            result = bytes(corrected)
        if len(Backpack(result).items) != len(self.items):
            raise WsgError("That part did not pass its check. Nothing was changed.")
        return result
