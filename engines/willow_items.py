"""BL2 / TPS item-code helpers — unwrap via published Gibbed/borderlands bit layout."""
from __future__ import annotations

import base64
import json
import re
import struct
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "third_party") not in sys.path:
    sys.path.insert(0, str(ROOT / "third_party"))

from engines.willow_wire import replace_raw_item_key, rotate_data_right, xor_data

# Willow inventory field widths, in bits
_ITEM_SIZES = (
    (8, 17, 20, 11, 7, 7, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16),
    (8, 13, 20, 11, 7, 7, 17, 17, 17, 17, 17, 17, 17, 17, 17, 17, 17),
)
_HEADER_SIZES = (
    (("type", 8), ("balance", 10), ("manufacturer", 7)),
    (("type", 6), ("balance", 10), ("manufacturer", 7)),
)
_PART_SLOTS = (
    ("Alpha", "Beta", "Gamma", "Delta", "Epsilon", "Zeta", "Eta", "Theta", "Material", "Prefix", "Title"),
    ("Body", "Grip", "Barrel", "Sight", "Stock", "Element", "Accessory 1", "Accessory 2", "Material", "Prefix", "Title"),
)
_WEAPON_SLOT_MATCH = (
    r"body", r"grip|frontgrip", r"barrel", r"sight|scope", r"stock|exhaust", r"elemental|element",
    r"accessory|accessories|acc", r"accessory|accessories|acc|attachment",
    r"material|materials|mat", r"prefix|prefixes", r"title|titles",
)


def _item_sizes(game: str) -> tuple:
    return _ITEM_SIZES


def code_to_bytes(code: str) -> bytes | None:
    s = str(code or "").strip()
    if not s:
        return None
    for prefix in ("BL2(", "BLOZ(", "TPS(", "BPS("):
        if s.upper().startswith(prefix.upper()) and s.endswith(")"):
            s = s[len(prefix) : -1]
            break
    try:
        return base64.b64decode(s, validate=True)
    except Exception:
        return None


def _unpack_values(is_weapon: int, data: bytes, sizes) -> list[int | None]:
    number = int.from_bytes(data, "little")
    position = 0
    fields = []
    for width in sizes[is_weapon]:
        end = position + width
        fields.append((number >> position) & ((1 << width)-1) if end <= 8*len(data) else None)
        position = end
    return fields


def unwrap_item_info(raw: bytes, *, game: str = "BL2") -> dict[str, Any]:
    version_type, key = struct.unpack(">Bi", raw[:5])
    is_weapon = version_type >> 7
    body = rotate_data_right(xor_data(raw[5:], key >> 5), key & 31)
    sizes = _item_sizes(game)
    item = _unpack_values(is_weapon, body[2:], sizes)
    data: dict[str, Any] = {
        "is_weapon": is_weapon,
        "key": key,
        "set": item[0] if item else None,
        "level": (item[4], item[5]) if len(item) > 5 else (None, None),
        "parts": item[6:],
    }
    for i, (k, bits) in enumerate(_HEADER_SIZES[is_weapon]):
        x = item[1 + i] if len(item) > 1 + i else None
        if x is None:
            data[k] = {"lib": None, "asset": None}
            continue
        lib = x >> bits
        asset = x & ~(lib << bits)
        data[k] = {"lib": lib, "asset": asset}
    return data


def _name_game(game: str) -> str:
    if _is_tps(game):
        return "tps"
    if _is_aodk(game):
        return "aodk"
    return "bl2"


@lru_cache(maxsize=3)
def _asset_names(game: str) -> dict[str, dict[str, str]]:
    path = Path(__file__).resolve().parent / "data" / f"{game}_asset_names.json"
    if game == "aodk" and not path.is_file():
        path = Path(__file__).resolve().parent / "data" / "bl2_asset_names.json"
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=3)
def _part_names(game: str) -> dict[str, str]:
    path = Path(__file__).resolve().parent / "data" / f"{_name_game(game)}_part_names.json"
    if not path.is_file() and _name_game(game) == "aodk":
        path = Path(__file__).resolve().parent / "data" / "bl2_part_names.json"
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {str(key): str(value) for key, value in data.items() if key and value}


_ASSET_WIDTHS = {
    "WeaponTypes": (13, 6), "ItemTypes": (17, 8), "BalanceDefs": (20, 10),
    "Manufacturers": (11, 7), "WeaponParts": (17, 11), "ItemParts": (16, 10),
}


def _lookup_asset(kind: str, set_id: int, lib: int | None, asset: int | None, game: str) -> str | None:
    if lib is None or asset is None:
        return None
    width, asset_bits = _ASSET_WIDTHS[kind]
    set_flag = 1 << (width - asset_bits - 1)
    sid = set_id if lib & set_flag else 0
    table = _asset_names(_name_game(game))[kind]
    return table.get(f"{sid}:{lib & (set_flag - 1)}:{asset}")


@lru_cache(maxsize=80)
def _catalog(game: str, group: str, active_set: int):
    width, bits = _ASSET_WIDTHS[group]
    options = []
    for identity, path in _asset_names(game)[group].items():
        content, library, asset = map(int, identity.split(":"))
        if content not in {0, active_set} or library >= 1 << (width - bits - 1) or asset >= 1 << bits:
            continue
        value = library << bits | asset
        if content:
            value |= 1 << (width - 1)
        options.append({"value": value, "label": display_asset_name(path, game) or path.rsplit(".", 1)[-1], "path": path})
    options.sort(key=lambda option: option["label"].casefold())
    return [{"value": (1 << width) - 1, "label": "None"}, *options]


def _humanize_asset(name: str | None) -> str | None:
    if not name:
        return None
    s = str(name)
    for prefix in ("WeaponType_", "WT_", "ItemType_", "IT_"):
        if s.startswith(prefix):
            s = s[len(prefix) :]
    s = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", s)
    s = s.replace("_", " ").strip()
    # Collapse double spaces
    while "  " in s:
        s = s.replace("  ", " ")
    return s


def _clean_balance_name(name: str | None) -> str | None:
    if not name:
        return None
    leaf = str(name).rsplit(".", 1)[-1]
    low = leaf.casefold()
    for prefix in ("baldef_", "itemgrade_"):
        if low.startswith(prefix):
            leaf = leaf[len(prefix) :]
            break
    pretty = _humanize_asset(leaf)
    if not pretty:
        return pretty
    for prefix in ("Bal Def ", "Item Grade "):
        if pretty.startswith(prefix):
            pretty = pretty[len(prefix) :]
            break
    return pretty


_UNIQUE_TITLE_MARKERS = ("unique", "legendary", "seraph", "pearl", "effervescent")
_UNIQUE_TITLE_PREFIXES = (
    "Title__Unique_", "Title_Unique_", "Title_Legendary_", "Title_Seraph_",
    "Title_Pearl_", "Title_Pearlescent_", "Title_Effervescent_",
)


def _is_unique_title(name: str | None) -> bool:
    low = str(name or "").rsplit(".", 1)[-1].lower()
    if not low.startswith("title"):
        return False
    return any(marker in low for marker in _UNIQUE_TITLE_MARKERS)


def display_asset_name(name: str | None, game: str = "BL2") -> str | None:
    if not name:
        return None
    leaf = str(name).rsplit(".", 1)[-1]
    mapped = _part_names(game).get(leaf)
    if mapped:
        return mapped
    if _is_unique_title(leaf):
        return _unique_title_name(leaf)
    return _clean_balance_name(leaf) or _humanize_asset(leaf)


def _unique_title_name(name: str | None) -> str | None:
    if not name:
        return None
    leaf = str(name).rsplit(".", 1)[-1]
    for prefix in _UNIQUE_TITLE_PREFIXES:
        if leaf.startswith(prefix):
            leaf = leaf[len(prefix) :]
            break
    if leaf.endswith("_Title"):
        leaf = leaf[: -len("_Title")]
    for token in ("Orchid_Seraph_", "Seraph_"):
        if leaf.startswith(token):
            leaf = leaf[len(token) :]
    return _humanize_asset(leaf)


def _infer_willow_rarity(balance_name: str | None, title_name: str | None = None) -> str | None:
    blob = " ".join(part for part in (balance_name, title_name) if part)
    if not blob:
        return None
    low = blob.lower().replace("-", "_")
    if "pearl" in low or "_6_" in low or "_06_" in low:
        return "pearlescent"
    # Balance codes encode rarity as _5_ or _05_Legendary.
    m = re.search(r"_0?([1-6])_", blob)
    if m:
        return {
            "1": "common",
            "2": "uncommon",
            "3": "rare",
            "4": "epic",
            "5": "legendary",
            "6": "pearlescent",
        }.get(m.group(1))
    if "veryrare" in low.replace("_", "") or "very rare" in low.replace("_", " "):
        return "epic"
    for needle, rarity in (
        ("legendary", "legendary"),
        ("seraph", "legendary"),
        ("effervescent", "legendary"),
        ("uncommon", "uncommon"),
        ("common", "common"),
        ("rare", "rare"),
        ("epic", "epic"),
    ):
        if needle in low:
            return rarity
    title_low = str(title_name or "").lower()
    if "legendary" in title_low or "seraph" in title_low or "effervescent" in title_low:
        return "legendary"
    if "pearl" in title_low:
        return "pearlescent"
    return None


def _is_tps(game: str) -> bool:
    return str(game).upper() in {"TPS", "BLOZ", "BPS"}


def _is_aodk(game: str) -> bool:
    return str(game).upper() in {"AODK", "TTAODK"}


def serial_codec(game: str):
    from engines.willow_codec import WillowCodec as BaseApp

    return BaseApp("tps" if _is_tps(game) else "bl2")


def format_code(raw: bytes, game: str) -> str:
    prefix = "BLOZ" if _is_tps(game) else "BL2"
    return f"{prefix}({base64.b64encode(raw).decode('ascii')})"


def validated_code(code: str, game: str) -> bytes:
    raw = code_to_bytes(code)
    if not raw or not 16 <= len(raw) <= 39 or raw[0] & 127 != serial_codec(game).item_struct_version:
        raise ValueError(f"Enter a valid {'BLOZ' if _is_tps(game) else 'BL2'} item code")
    if replace_raw_item_key(raw, int.from_bytes(raw[1:5], "big", signed=True)) != raw:
        raise ValueError("This item code has a typo or is incomplete.")
    return raw


def part_editor(code: str, game: str, values=None):
    raw = validated_code(code, game)
    app = serial_codec(game)
    weapon, original, key = app.unwrap_item(raw)
    labels = ("DLC", "Type", "Balance", "Manufacturer", "Grade", "Game stage") + _PART_SLOTS[weapon]
    widths = app.item_sizes[weapon]
    if values is not None:
        if len(values) != len(original):
            raise ValueError("This item has a different number of parts. Open the editor again.")
        updated = []
        last = max(i for i, value in enumerate(values) if value != "")
        for index, (value, width) in enumerate(zip(values, widths)):
            if value == "" and index >= 6:
                updated.append((1 << width) - 1 if index < last else None)
                continue
            number = int(value)
            if not 0 <= number < 1 << width:
                raise ValueError(f"{labels[index]} is too high or too low.")
            updated.append(number)
        return format_code(app.wrap_item(is_weapon=weapon, values=updated, key=key), game)

    part_group = "WeaponParts" if weapon else "ItemParts"
    groups = {1: "WeaponTypes" if weapon else "ItemTypes", 2: "BalanceDefs", 3: "Manufacturers",
              **{i: part_group for i in range(6, len(labels))}}
    active_set = original[0]
    game_id = _name_game(game)
    catalogs = {group: _catalog(game_id, group, active_set) for group in groups.values()}
    fields = []
    for i, (name, value) in enumerate(zip(labels, original)):
        field = {"label": name, "value": "" if value is None else value, "type": "number"}
        if i in groups:
            field["catalog"] = groups[i]
            if weapon and i >= 6:
                rule = re.compile(rf"(?:^|[._])(?:{_WEAPON_SLOT_MATCH[i - 6]})(?:[._]|$)", re.IGNORECASE)
                name = f"weapon_{i}"
                catalogs[name] = [option for option in catalogs[part_group]
                                  if "path" not in option or option["value"] == value or rule.search(option["path"])]
                field["catalog"] = name
        fields.append(field)
    if weapon:
        del catalogs[part_group]
    return {"fields": fields, "catalogs": catalogs,
            "help": "Search for parts by name. Start with parts that match your kind of item."}


def set_code_level(code: str, level: int, *, game: str = "BL2") -> str | None:
    """Rewrite a BL2/TPS paste code to a new game stage / grade level."""
    try:
        raw = validated_code(code, game)
        app = serial_codec(game)
        is_weapon, item, key = app.unwrap_item(raw)
        if not item or len(item) < 6:
            return None
        lvl = max(1, min(100, int(level)))
        values = list(item)
        values[4] = lvl
        values[5] = lvl
        new_raw = app.wrap_item(is_weapon=is_weapon, values=values, key=key)
        prefix = "BLOZ" if _is_tps(game) else "BL2"
        s = str(code or "").strip()
        for p in ("BL2", "BLOZ", "TPS", "BPS"):
            if s.upper().startswith(p + "("):
                prefix = p
                break
        return f"{prefix}({base64.b64encode(new_raw).decode('ascii')})"
    except Exception:
        return None


def enrich_code(code: str, *, game: str = "BL2") -> dict[str, Any]:
    raw = code_to_bytes(code)
    out: dict[str, Any] = {
        "code": code,
        "name": None,
        "level": None,
        "item_type": None,
        "label": None,
        "rarity": None,
        "manufacturer": None,
    }
    if not raw or len(raw) < 6:
        return out
    try:
        info = unwrap_item_info(raw, game=game)
        is_weapon = bool(info.get("is_weapon"))
        lvl = info.get("level") or (None, None)
        stage = None
        if isinstance(lvl, (list, tuple)) and len(lvl) >= 2:
            stage = lvl[1] if lvl[1] is not None else lvl[0]
        out["level"] = int(stage) if stage is not None else None
        out["item_type"] = "Weapon" if is_weapon else "Item"
        bal = info.get("balance") or {}
        typ = info.get("type") or {}
        mfr = info.get("manufacturer") or {}
        sid = int(info.get("set") or 0)
        bal_name = _lookup_asset("BalanceDefs", sid, bal.get("lib"), bal.get("asset"), game)
        mfr_name = _lookup_asset("Manufacturers", sid, mfr.get("lib"), mfr.get("asset"), game)
        type_kind = "WeaponTypes" if is_weapon else "ItemTypes"
        type_name = _lookup_asset(type_kind, sid, typ.get("lib"), typ.get("asset"), game)
        bal_name, mfr_name, type_name = (name.rsplit(".", 1)[-1] if name else None
                                         for name in (bal_name, mfr_name, type_name))
        if mfr_name:
            out["manufacturer"] = _humanize_asset(mfr_name)
        if type_name:
            out["item_type"] = _humanize_asset(type_name) or out["item_type"]
        group = "WeaponParts" if is_weapon else "ItemParts"
        width, bits = _ASSET_WIDTHS[group]
        title_leaf = None
        resolved_parts: list[tuple[str, int, str | None]] = []
        for slot, packed in zip(_PART_SLOTS[is_weapon], info["parts"]):
            if packed in (None, (1 << width) - 1):
                continue
            asset = packed & ((1 << bits) - 1)
            path = _lookup_asset(group, sid, packed >> bits, asset, game)
            resolved_parts.append((slot, packed, path))
            if slot == "Title" and path:
                title_leaf = path.rsplit(".", 1)[-1]
        unique_name = None
        if title_leaf and (_is_unique_title(title_leaf) or _part_names(game).get(title_leaf)):
            unique_name = display_asset_name(title_leaf, game) or _unique_title_name(title_leaf)
        pretty = unique_name or display_asset_name(bal_name, game) or _clean_balance_name(bal_name) or _humanize_asset(type_name) or out["item_type"]
        material_leaf = next((path.rsplit(".", 1)[-1] for slot, _packed, path in resolved_parts if slot == "Material" and path), None)
        out["rarity"] = _infer_willow_rarity(" ".join(part for part in (bal_name, material_leaf) if part), title_leaf)
        if out["level"] is not None and pretty:
            out["name"] = f"Lv {out['level']} {pretty}"
        else:
            out["name"] = pretty or out["item_type"]
        if out.get("manufacturer") and pretty and out["manufacturer"].lower() not in pretty.lower():
            out["name"] = f"{out['name']} ({out['manufacturer']})"
        out["label"] = out["name"]
        out["balance"] = bal
        out["balance_name"] = bal_name
        out["type"] = typ
        out["type_name"] = type_name
        out["manufacturer_ids"] = mfr
        # Readable part summary for inspector (libs from Gibbed layout)
        parts: list[dict[str, Any]] = []
        if bal_name or bal.get("lib") is not None:
            parts.append(
                {
                    "slot": "balance",
                    "name": display_asset_name(bal_name, game) or bal_name or f"{bal.get('lib')}/{bal.get('asset')}",
                    "lib": bal.get("lib"),
                    "asset": bal.get("asset"),
                }
            )
        if type_name or typ.get("lib") is not None:
            parts.append(
                {
                    "slot": "type",
                    "name": display_asset_name(type_name, game) or type_name or f"{typ.get('lib')}/{typ.get('asset')}",
                    "lib": typ.get("lib"),
                    "asset": typ.get("asset"),
                }
            )
        if mfr_name or mfr.get("lib") is not None:
            parts.append(
                {
                    "slot": "manufacturer",
                    "name": display_asset_name(mfr_name, game) or mfr_name or f"{mfr.get('lib')}/{mfr.get('asset')}",
                    "lib": mfr.get("lib"),
                    "asset": mfr.get("asset"),
                }
            )
        for slot, packed, path in resolved_parts:
            leaf = path.rsplit(".", 1)[-1] if path else str(packed)
            parts.append({"slot": slot, "name": display_asset_name(path, game) or leaf, "path": path})
        out["parts"] = parts
    except Exception as e:
        out["error"] = str(e)
    return out
