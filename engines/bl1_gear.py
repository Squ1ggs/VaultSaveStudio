"""Portable BL1 gear records using the WillowTree text field order."""
from __future__ import annotations

import base64
import json
import re
import struct
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

EXTENDED_LEVEL = "gd_itemgrades.weapons.itemgrade_weapon_scorpio"
CODE = re.compile(r"BL1\(([A-Za-z0-9+/=]+)\)", re.IGNORECASE)
ITEM_SLOTS = ("Item grade", "Item type", "Body", "Left", "Right", "Material", "Manufacturer", "Prefix", "Title")
WEAPON_SLOTS = ("Weapon grade", "Manufacturer", "Weapon type", "Body", "Grip", "Magazine", "Barrel",
                "Sight", "Stock", "Action", "Accessory", "Material", "Prefix", "Title")
ITEM_BANK_ORDER = (1, 0, 6, 2, 3, 4, 5, 7, 8)


_GENERIC_TITLES = {
    "class mod", "repeater", "revolver", "shotgun", "smg", "sniper",
    "machine gun", "combat rifle", "rocket launcher", "shield",
    "grenade mod", "grenade", "artifact", "weapon", "item",
}


@lru_cache(maxsize=1)
def part_catalog():
    return json.loads((Path(__file__).parent / "data" / "bl1_parts.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=2)
def _gear_assets(edition):
    from .bl1_gear_stats import data_for

    return data_for(edition)["assets"]


@lru_cache(maxsize=1)
def _part_catalog_by_path():
    index = {}
    for entries in part_catalog().values():
        for key, label in entries.items():
            index.setdefault(str(key).casefold(), label)
    return index


def _catalog_part_label(path, slot=None):
    if not path:
        return None
    catalog = part_catalog()
    if slot:
        label = catalog.get(slot, {}).get(path) or catalog.get(slot, {}).get(str(path))
        if label:
            return label
    for entries in catalog.values():
        label = entries.get(path) or entries.get(str(path))
        if label:
            return label
    return _part_catalog_by_path().get(str(path).casefold())


def catalog_part_name(path, edition=None):
    """Return a Studio catalog display name for a BL1 asset path."""
    if not path or str(path).casefold() == "none":
        return None
    from .bl1_gear_stats import find_asset

    editions = (edition,) if edition in {"classic", "enhanced"} else ("enhanced", "classic")
    for current in editions:
        row = find_asset(_gear_assets(current), path)
        name = str((row or {}).get("name") or "").strip()
        if name:
            return name
    leaf = str(path).rsplit(".", 1)[-1]
    label = _catalog_part_label(path)
    if label and label != leaf:
        return label
    return None


def part_display_name(slot, path, edition=None):
    name = catalog_part_name(path, edition)
    if name:
        return name
    label = _catalog_part_label(path, slot)
    if label:
        return label
    return path.rsplit(".", 1)[-1] if path and "." in path else (path or "")


def catalog_display_name(parts, edition=None):
    """Compose the same prefix + title names used by the BL1 gear preview."""
    if not parts:
        return None
    title_path = parts[-1] if parts[-1] and str(parts[-1]).casefold() != "none" else ""
    prefix_path = parts[-2] if len(parts) > 1 and parts[-2] and str(parts[-2]).casefold() != "none" else ""
    definition_path = parts[2] if len(parts) == 14 else (parts[1] if len(parts) > 1 else "")
    title = catalog_part_name(title_path, edition) if title_path else None
    prefix = catalog_part_name(prefix_path, edition) if prefix_path else None
    definition = catalog_part_name(definition_path, edition) if definition_path else None
    fallback = None
    asset = title_path or (parts[0] if parts else "")
    if asset:
        value = str(asset).rsplit(".", 1)[-1].removeprefix("Title_")
        fallback = re.sub(r"_+|(?<=[a-z])(?=[A-Z])", " ", value).strip() or None
    chosen = title if title and title.casefold() not in _GENERIC_TITLES else None
    if chosen:
        if prefix and prefix.casefold() != chosen.casefold():
            return f"{prefix} {chosen}"
        return chosen
    if prefix and fallback:
        if prefix.casefold() not in fallback.casefold():
            return f"{prefix} {fallback}"
        return fallback
    return definition or fallback


def title_rarity(parts):
    """Unique and pearlescent BL1 titles confirmed on GOTY item records."""
    title = str(parts[-1] if parts else "").rsplit(".", 1)[-1].casefold()
    if "title_p_" in title or title.startswith("titlep"):
        return "Pearlescent"
    if "title_u_" in title or title.startswith("titleu"):
        return "Legendary"
    return None


def part_choices(label, observed, family):
    catalog = part_catalog()
    entries = {path: path.rsplit(".", 1)[-1] for path in observed if path}
    entries.update(catalog.get(label, {}))
    ordered = sorted(entries, key=lambda path: (not path.lower().startswith(family + "."), path.casefold()))
    return [{"value": path, "label": entries[path]} for path in ordered]


def build_gear(values, kind):
    if kind not in {"weapon", "item"}:
        raise ValueError("Choose a weapon or item type")
    count = len(WEAPON_SLOTS if kind == "weapon" else ITEM_SLOTS)
    if len(values) != count + 3:
        raise ValueError("Choose the weapon or item’s parts and values")
    level, quality, amount = map(int, values[count:])
    parts = tuple((str(part).strip() or "None") for part in values[:count])
    definition_slot = 2 if kind == "weapon" else 1
    if parts[definition_slot].lower() == "none":
        raise ValueError("Choose a weapon or item")
    gear = Gear(parts, 0, 0).edited(level=level, quality=quality, quantity=amount)
    return parse(gear.text())


@dataclass(frozen=True)
class Gear:
    parts: tuple[str, ...]
    quantity: int
    packed: int
    junk: int = 0
    locked: int = 0

    @property
    def kind(self):
        return "weapon" if len(self.parts) == 14 else "item"

    @property
    def name(self):
        catalog = catalog_display_name(self.parts)
        if catalog:
            return catalog
        title = self.parts[-1]
        asset = title if title and title.casefold() != "none" else self.parts[0]
        value = asset.rsplit(".", 1)[-1].removeprefix("Title_")
        return re.sub(r"_+|(?<=[a-z])(?=[A-Z])", " ", value).strip() or self.kind.title()

    @property
    def extended(self):
        return self.parts[0].casefold() == EXTENDED_LEVEL

    @property
    def level(self):
        return self.packed if self.extended else self.packed >> 16

    @property
    def quality(self):
        if self.extended:
            return 0
        return _signed_word(self.packed)

    def edited(self, parts=None, *, level=None, quality=None, quantity=None):
        gear = replace(self, parts=tuple(parts) if parts is not None else self.parts)
        level = self.level if level is None else int(level)
        quality = self.quality if quality is None else int(quality)
        quantity = self.quantity if quantity is None else int(quantity)
        if not 0 <= quantity <= 0xFFFFFFFF:
            raise ValueError("Quantity or loaded ammo must be between 0 and 4294967295")
        if gear.extended:
            if quality and quality != self.quality:
                raise ValueError("Scorpio gear has a fixed quality.")
            if not 0 <= level <= 0xFFFFFFFF:
                raise ValueError("That gear level is too high or too low.")
            packed = level
        else:
            if not 0 <= level <= 0xFFFF or not -32768 <= quality <= 32767:
                raise ValueError("That gear level or quality is too high or too low.")
            packed = (level << 16) | (quality & 0xFFFF)
        return replace(gear, quantity=quantity, packed=packed)

    def text(self):
        quantity = self.quantity if self.quantity < 1 << 31 else self.quantity - (1 << 32)
        values = (quantity, _signed_word(self.packed), 0, _signed_word(self.packed >> 16),
                  int(bool(self.junk)), int(bool(self.locked)))
        return "\r\n".join([*(part or "None" for part in self.parts), *map(str, values)]) + "\r\n"

    def code(self):
        return "BL1(" + base64.b64encode(self.text().encode("utf-8")).decode("ascii") + ")"

    def row_fields(self):
        code = self.code()
        from .bl1_recipes import estimate_rarity
        rarity = estimate_rarity(self.parts) or title_rarity(self.parts)
        return {"code": code, "serial": code, "gear_text": self.text(), "rarity": rarity,
                "level": self.level or None, "quality": self.quality, "quantity": self.quantity,
                "junk": bool(self.junk), "favorite": bool(self.locked)}

    def pack(self, endian, enhanced):
        strings = bytearray()
        for part in self.parts:
            part = part or "None"
            try:
                encoded = part.encode("cp1252") + b"\0"
                size = len(encoded)
            except UnicodeEncodeError:
                encoded = part.encode("utf-16-le" if endian == "<" else "utf-16-be") + b"\0\0"
                size = -(len(encoded) // 2)
            strings.extend(struct.pack(endian + "i", size))
            strings.extend(encoded)
        tail = struct.pack(endian + "III", self.quantity, self.packed, 0)
        if enhanced:
            tail += struct.pack(endian + "II", int(bool(self.junk)), int(bool(self.locked)))
        return bytes(strings) + tail


def _signed_word(value):
    value &= 0xFFFF
    return value - 65536 if value >= 32768 else value


def parse(text):
    value = text.strip()
    if match := CODE.fullmatch(value):
        if len(value) > 48_000:
            raise ValueError("This Borderlands gear code is too long")
        value = base64.b64decode(match.group(1), validate=True).decode("utf-8")
    lines = [line.strip() for line in value.strip("\r\n").splitlines()]
    count = 14 if len(lines) in (18, 20) else 9 if len(lines) in (13, 15) else 0
    if not count:
        raise ValueError("Paste one complete WillowTree item or a Borderlands item code.")
    parts = tuple(lines[:count])
    if any(len(part) > 2048 or (part and not part.isprintable()) for part in parts):
        raise ValueError("One of the part names is not valid.")
    if not parts[0] or parts[0].casefold() == "none" or parts[0].isdigit():
        raise ValueError("The item text must start with its item grade.")
    try:
        quantity, quality, equipped, level, *marks = map(int, lines[count:])
    except ValueError as exc:
        raise ValueError("The numbers in WillowTree item text must be whole numbers.") from exc
    if (not -2**31 <= quantity <= 0xFFFFFFFF or not -32768 <= quality <= 65535
            or not -32768 <= level <= 65535 or not 0 <= equipped <= (4 if count == 14 else 1)
            or any(mark not in (0, 1) for mark in marks)):
        raise ValueError("A number in the WillowTree item text is too high or too low.")
    packed = (level & 0xFFFF) << 16 | (quality & 0xFFFF)
    return Gear(parts, quantity & 0xFFFFFFFF, packed, *(marks or (0, 0)))
