"""Oak (BL3 / TTWL) item serial helpers via vendored apocalyptech datalib."""
from __future__ import annotations

import base64
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
TP = ROOT / "third_party"
if str(TP) not in sys.path:
    sys.path.insert(0, str(TP))

_DW = None
_TTWL_DW = None
_PART_NAMES: dict[str, str] | None = None
_LOC_NAMES: dict[str, str] | None = None
_CODE_RE = re.compile(r"^(BL3|WL|TTWL)\((.+)\)$", re.I)
_OAK_WEAPON_TYPES = (
    ("WT_PS_", "Pistol"),
    ("WT_SM_", "SMG"),
    ("WT_AR_", "Assault Rifle"),
    ("WT_SG_", "Shotgun"),
    ("WT_SR_", "Sniper"),
    ("WT_HW_", "Heavy"),
)


def oak_item_type_label(short: str) -> str:
    """Readable Oak card type. This is not an in-game part name."""
    text = str(short or "")
    for prefix, label in _OAK_WEAPON_TYPES:
        if text.startswith(prefix):
            return label
    if text.startswith("R_"):
        return text[2:].replace("_", " ") or text
    return text


def _part_names() -> dict[str, str]:
    global _PART_NAMES
    if _PART_NAMES is not None:
        return _PART_NAMES
    path = ROOT / "engines" / "data" / "oak_part_names.json"
    data: dict[str, str] = {}
    if path.is_file():
        try:
            import json
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except (OSError, ValueError):
            data = {}
    _PART_NAMES = data
    return _PART_NAMES


def _loc_names() -> dict[str, str]:
    global _LOC_NAMES
    if _LOC_NAMES is not None:
        return _LOC_NAMES
    path = ROOT / "engines" / "data" / "ttwl_loc_names.json"
    names: dict[str, str] = {}
    if path.is_file():
        try:
            import json
            loaded = json.loads(path.read_text(encoding="utf-8"))
            found = loaded.get("names") if isinstance(loaded, dict) else None
            if isinstance(found, dict):
                names = found
        except (OSError, ValueError):
            names = {}
    _LOC_NAMES = names
    return _LOC_NAMES


def oak_part_label(short: str) -> str:
    """Official locres part name when harvested, otherwise a readable asset token."""
    text = str(short or "").strip()
    mapped = _part_names().get(text) or _part_names().get(text.rsplit(".", 1)[-1])
    if mapped:
        return mapped
    if text.startswith("Part_"):
        text = text[5:]
    return text.replace("_", " ").strip() or str(short or "")


def oak_item_name(name: str) -> str:
    """Turn leftover Oak balance tokens into a readable card name."""
    text = str(name or "").strip()
    if not text:
        return text
    official = _loc_names().get(text.casefold())
    if official:
        return official
    if not (text.startswith(("InvBal_", "InvBalD_", "Balance_")) or ("_" in text and " " not in text)):
        return text
    text = re.sub(r"^(InvBalD?|Balance)_", "", text)
    text = text.replace("_", " ")
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    return re.sub(r"\s+", " ", text).strip() or str(name)


def _dw(game: str = "bl3"):
    global _DW, _TTWL_DW
    if game == "ttwl":
        if _TTWL_DW is None:
            from ttwlsave.datalib import DataWrapper

            _TTWL_DW = DataWrapper()
        from .ttwl_library import ensure_invkeys

        ensure_invkeys(_TTWL_DW)
        return _TTWL_DW
    if _DW is None:
        from bl3save.datalib import DataWrapper

        _DW = DataWrapper()
    from .bl3_library import ensure_invkeys

    ensure_invkeys(_DW)
    return _DW


def _serial_cls(game: str = "bl3"):
    if game == "ttwl":
        from ttwlsave.datalib import WLSerial

        return WLSerial
    from bl3save.datalib import BL3Serial

    return BL3Serial


def serial_to_code(raw: bytes | bytearray | str, prefix: str = "BL3") -> str:
    if isinstance(raw, str):
        raw_b = raw.encode("latin1", errors="ignore")
    else:
        raw_b = bytes(raw)
    return f"{prefix}({base64.b64encode(raw_b).decode('ascii')})"


def code_to_serial(code: str) -> bytes:
    s = code.strip()
    m = _CODE_RE.match(s)
    if m:
        return base64.b64decode(m.group(2))
    try:
        return base64.b64decode(s)
    except Exception:
        return s.encode("latin1", errors="ignore")


def _parse(raw: bytes | str, game: str = "bl3"):
    Serial = _serial_cls(game)
    if isinstance(raw, str):
        raw = raw.encode("latin1", errors="ignore")
    return Serial(bytes(raw), _dw(game))


def validated_code(code: str, game: str) -> bytes:
    value = str(code).strip()
    match = _CODE_RE.fullmatch(value)
    prefixes = {"WL", "TTWL"} if game == "ttwl" else {"BL3"}
    if match and match[1].upper() in prefixes:
        raw = base64.b64decode(match[2], validate=True)
        _parse(raw, game)  # Verifies serial version and checksum.
        return raw
    raise ValueError(f"Enter a {'WL' if game == 'ttwl' else 'BL3'} item code")


def part_editor(code: str, game: str, edit=None):
    ser = _parse(validated_code(code, game), game)
    if ser.level is None or not ser.can_parse_parts or not ser.parts_parsed:
        raise ValueError("Studio doesn't recognise the parts on this item, so it can't be edited.")
    db = ser.serial_db
    groups = [("parts", "Parts", ser._part_invkey, "_parts", 63),
              ("generic", "Enchantments" if game == "ttwl" else "Anointments and Mayhem",
               "InventoryGenericPartData", "_generic_parts", 15)]
    headers = [("balance", "Balance", "InventoryBalanceData"),
               ("invdata", "Item kind", "InventoryData"),
               ("manufacturer", "Manufacturer", "ManufacturerData")]
    rerolls = ser._rerolled is not None and (game == "ttwl" or ser.serial_version >= 4)
    mayhem = game == "bl3" and ser.can_have_mayhem()

    def options(category):
        return [{"value": i, "label": part.rsplit(".", 1)[-1], "path": part}
                for i, part in enumerate(db.db[category]["assets"], 1)]

    if edit is None:
        fields = []
        for key, label, category in headers:
            choices = options(category)
            if key == "balance":
                choices = [part for part in choices if ser.invkey_db.get(part["path"]) == ser._part_invkey]
            fields.append({"id": key, "label": label, "value": getattr(ser, f"_{key}_idx"), "options": choices})
        fields.append({"id": "level", "label": "Item level", "type": "number", "value": ser.level, "min": 1, "max": 127})
        if mayhem:
            fields.append({"id": "mayhem", "label": "Item Mayhem", "type": "number",
                           "value": ser.mayhem_level, "min": 0, "max": 10})
        if rerolls:
            fields.append({"id": "rerolls", "label": "Rerolls", "type": "number", "value": ser._rerolled, "min": 0, "max": 255})
        if game == "ttwl" and ser.can_have_chaos_level():
            choices = [
                {"value": i, "label": name} for i, name in enumerate(
                    ("Regular", "Chaotic", "Volatile", "Primordial", "Ascended")
                )
            ]
            if ser._chaos_level >= len(choices):
                choices.append({"value": ser._chaos_level, "label": f"Existing tier {ser._chaos_level}"})
            fields.append({"id": "chaos", "label": "Gear tier", "type": "select", "value": ser._chaos_level,
                           "options": choices})
        return {"fields": fields, "groups": [
            {"id": key, "label": label, "options": options(category), "max": maximum,
             "values": [index for _, index in getattr(ser, attr)]}
            for key, label, category, attr, maximum in groups
        ], "help": "Search for parts by name. Some combinations may still be rejected by the game."}

    fields = edit["fields"]
    selections = edit["groups"]
    seed = ser.orig_seed
    original_mayhem = ser.mayhem_level if mayhem else None
    for key, label, category in headers:
        index = int(fields[key])
        if index == getattr(ser, f"_{key}_idx"):
            continue
        part = db.get_part(category, index)
        if not part or (key == "balance" and ser.invkey_db.get(part) != ser._part_invkey):
            raise ValueError(f"Choose a compatible {label.lower()}")
        setattr(ser, f"_{key}_idx", index)
    for key, label, category, attr, maximum in groups:
        values = [int(index) for index in selections[key]]
        known_unknowns = {idx for name, idx in getattr(ser, attr) if not db.get_part(category, idx)}
        parts = [(db.get_part(category, index), index) for index in values]
        if any(name is None and index not in known_unknowns for name, index in parts):
            raise ValueError(f"{label} has a part Studio doesn't recognise.")
        if mayhem and key == "generic" and "mayhem" in fields and int(fields["mayhem"]) != original_mayhem:
            from .oak_maps import MAYHEM_LVL_TO_PART, MAYHEM_PART_LOWER_TO_LVL

            requested = int(fields["mayhem"])
            if not 0 <= requested <= 10:
                raise ValueError("Mayhem must be between 0 and 10")
            parts = [(name, index) for name, index in parts if (name or "").lower() not in MAYHEM_PART_LOWER_TO_LVL]
            if requested:
                asset = MAYHEM_LVL_TO_PART[requested]
                parts.append((asset, db.get_part_index(category, asset)))
        if len(parts) > maximum:
            raise ValueError(f"{label} can have {maximum} at most.")
        setattr(ser, attr, parts)
    for key, attr, lower, upper in [("level", "_level", 1, 127)] + (
        [("rerolls", "_rerolled", 0, 255)] if rerolls else []
    ):
        value = int(fields[key])
        if not lower <= value <= upper:
            raise ValueError(f"{key.title()} must be between {lower} and {upper}")
        setattr(ser, attr, value)
    if game == "ttwl" and "chaos" in fields and int(fields["chaos"]) != ser._chaos_level:
        tier = int(fields["chaos"])
        if not ser.can_have_chaos_level() or not 0 <= tier <= 4:
            raise ValueError("Choose a supported Wonderlands gear tier")
        ser._chaos_level = tier
    ser.changed_parts = True
    ser._deparse_serial()
    ser.orig_seed = seed
    raw = ser.get_serial_number(orig_seed=True)
    verified = _parse(raw, game)
    if verified.level != int(fields["level"]) or not verified.parts_parsed:
        raise ValueError("The edited item did not pass its check. Nothing was changed.")
    return serial_to_code(raw, "WL" if game == "ttwl" else "BL3")


def bonus_choices(game):
    """Offer only real generic bonuses, never Mayhem, test or dummy records."""
    if game not in ("bl3","ttwl"):
        raise ValueError("Choose Borderlands 3 or Wonderlands.")
    db = _dw(game).serial_db
    db.get_part("InventoryGenericPartData",1)
    rows = {}
    for index, path in enumerate(db.db["InventoryGenericPartData"]["assets"],1):
        name = path.rsplit(".",1)[-1]
        if name.startswith("GPart_") and "test" not in name.lower():
            rows[index] = path
    return rows


def change_bonus(raw, edit, game):
    choices = bonus_choices(game)
    mode, index = edit["mode"], edit.get("index")
    if mode not in ("append","replace","remove") or (mode!="remove" and
            (type(index) is not int or index not in choices)):
        raise ValueError("Choose a valid gear bonus.")
    try:
        ser = _parse(raw,game)
        if ser.level is None or not ser.parts_parsed or not ser.can_parse_parts:
            return None
        if mode!="remove" and not (ser.can_have_anointment() if game=="bl3" else ser.can_have_enchantment()):
            return None
    except (ValueError,AssertionError,IndexError,KeyError):
        return None
    def identity(item):
        return (item.level,item.orig_seed,item._balance_idx,item._invdata_idx,item._manufacturer_idx,
                tuple(item._parts),item._rerolled,getattr(item,"_chaos_level",None),
                tuple(getattr(item,"_additional_data",None) or ()))
    original=identity(ser)
    parts=list(ser._generic_parts)
    if mode!="append":
        parts=[p for p in parts if p[1] not in choices]
    if mode!="remove":
        parts.append((choices[index],index))
    if len(parts)>15:
        raise ValueError("One of the items would have more than 15 bonus effects. Nothing was changed.")
    if parts==ser._generic_parts:
        return raw
    ser._generic_parts=parts
    ser.changed_parts=True
    ser._deparse_serial()
    ser.orig_seed=original[1]
    encoded=ser.get_serial_number(orig_seed=True)
    check=_parse(encoded,game)
    if identity(check)!=original or list(check._generic_parts)!=parts:
        raise ValueError("The gear bonus did not pass its check. Nothing was changed.")
    return encoded


def set_rerolls(raw, count, game):
    """Return None for unsupported records. Verify the rest of the roll after encoding."""
    if type(count) is not int or not 0 <= count <= 255:
        raise ValueError("Rerolls must be a whole number between 0 and 255.")
    try:
        ser = _parse(raw, game)
        if ser.level is None or not ser.can_parse_parts or not ser.parts_parsed:
            return None
    except (ValueError, AssertionError, IndexError, KeyError):
        return None
    if ser._rerolled is None or (game == "bl3" and ser.serial_version < 4):
        return None
    if ser._rerolled == count:
        return raw

    def identity(item):
        return (item.level, item._balance_idx, item._invdata_idx, item._manufacturer_idx,
                tuple(item._parts), tuple(item._generic_parts), getattr(item, "_chaos_level", None),
                tuple(getattr(item, "_additional_data", None) or ()))

    original = identity(ser)
    seed = ser.orig_seed
    ser._rerolled = count
    ser.changed_parts = True
    ser._deparse_serial()
    ser.orig_seed = seed
    encoded = ser.get_serial_number(orig_seed=True)
    check = _parse(encoded, game)
    if identity(check) != original or check._rerolled != count or check.orig_seed != seed:
        raise ValueError("The rerolls did not pass their check. Nothing was changed.")
    return encoded


def read_level(raw: bytes | str, game: str = "bl3") -> int | None:
    try:
        return _parse(raw, game).level
    except Exception:
        return None


def set_level(raw: bytes | str, level: int, game: str = "bl3") -> bytes | None:
    try:
        ser = _parse(raw, game)
        if ser.level is None:
            return None
        ser.level = int(level)
        return ser.get_serial_number(orig_seed=True)
    except Exception:
        return None


def set_mayhem(raw: bytes | str, mayhem: int, game: str = "bl3") -> bytes | None:
    try:
        ser = _parse(raw, game)
        if not ser.can_have_mayhem():
            return None
        ser.mayhem_level = int(mayhem)
        return ser.get_serial_number(orig_seed=True)
    except Exception:
        return None


_RARITY_TOKENS = (
    ("legendary", "legendary"),
    ("veryrare", "epic"),
    ("very rare", "epic"),
    ("pearl", "pearl"),
    ("epic", "epic"),
    ("rare", "rare"),
    ("uncommon", "uncommon"),
    ("common", "common"),
)


def rarity_from_oak(ser, row: dict[str, Any] | None = None, balance: Any = None) -> str:
    """Studio-owned rarity from Oak balance and part tokens, not a display-name scan."""
    tokens = [
        str(balance or ""),
        str(getattr(ser, "balance_short", "") or ""),
        str(getattr(ser, "balance", "") or ""),
        str(getattr(ser, "_invdata", "") or getattr(ser, "invdata", "") or ""),
        str((row or {}).get("inventory_data_path") or ""),
    ]
    for pname, _pidx in list(getattr(ser, "_parts", None) or []) + list(getattr(ser, "_generic_parts", None) or []):
        tokens.append(str(pname))
    blob = " ".join(tokens).lower().replace("_", " ")
    for needle, rarity in _RARITY_TOKENS:
        if needle in blob:
            return rarity
    path_blob = " ".join(tokens).replace("\\", "/").lower()
    if "/_unique/" in path_blob or "/lgd_" in path_blob or "_lgd_" in path_blob:
        return "legendary"
    return ""


def enrich_item_row(row: dict[str, Any], *, prefix: str = "BL3", game: str = "bl3") -> dict[str, Any]:
    raw = row.get("serial")
    if raw is None:
        return row
    if isinstance(raw, str):
        raw_b = raw.encode("latin1", errors="ignore")
    else:
        raw_b = bytes(raw)
    out = dict(row)
    out["serial"] = raw if isinstance(raw, str) else raw.decode("latin1", errors="replace")
    out["code"] = serial_to_code(raw_b, prefix=prefix)
    try:
        ser = _parse(raw_b, game)
        lvl = ser.level
        if lvl is not None:
            out["level"] = lvl
        name = getattr(ser, "eng_name", None)
        if callable(name):
            name = ser.eng_name
        if name:
            out["name"] = oak_item_name(str(name))
            official = _loc_names().get(str(out["name"]).casefold())
            if official:
                out["name"] = official
            out["label"] = out["name"][:60]
        bal = getattr(ser, "balance_short", None)
        if callable(bal):
            bal = ser.balance_short
        if bal and not out.get("name"):
            out["name"] = oak_item_name(str(bal))
            out["label"] = out["name"][:60]
        mfr = getattr(ser, "_manufacturer", None)
        if mfr:
            out["manufacturer"] = str(mfr).split(".")[-1]
        inv = getattr(ser, "_invdata", None) or getattr(ser, "invdata", None)
        if inv:
            short = str(inv).split(".")[-1]
            out["item_type"] = oak_item_type_label(short.replace("InvData_", "").replace("InventoryData_", ""))
            out["inventory_data_path"] = str(inv)
        if ser.parts_parsed and ser._rerolled is not None and (game == "ttwl" or ser.serial_version >= 4):
            out["rerolls"] = ser._rerolled
        if game == "ttwl" and ser.parts_parsed:
            out["part_category"] = ser._part_invkey
        try:
            mh = ser.chaos_level if game == "ttwl" else ser.mayhem_level
            if mh is not None:
                out["mayhem"] = mh
                if game == "ttwl":
                    out["chaos"] = mh
        except Exception:
            pass
        rarity = rarity_from_oak(ser, out, bal)
        if rarity:
            out["rarity"] = rarity
        parts: list[dict[str, Any]] = []
        try:
            for pname, pidx in list(getattr(ser, "_parts", None) or []):
                short = str(pname).rsplit(".", 1)[-1]
                parts.append({"slot": "part", "name": short, "label": oak_part_label(short), "path": str(pname), "index": int(pidx)})
            for pname, pidx in list(getattr(ser, "_generic_parts", None) or []):
                short = str(pname).rsplit(".", 1)[-1]
                parts.append({"slot": "generic", "name": short, "label": oak_part_label(short), "path": str(pname), "index": int(pidx)})
        except Exception:
            parts = []
        if parts:
            out["parts"] = parts
            out["parts_editable"] = bool(getattr(ser, "can_parse_parts", False))
    except Exception:
        lvl = read_level(raw_b, game)
        if lvl is not None:
            out["level"] = lvl
        if not out.get("label"):
            out["label"] = out["code"][:48]
    flags = int(out.get("flags") or 0)
    out["favorite"] = bool(flags & 2) if flags else out.get("favorite", False)
    out["junk"] = bool(flags & 4) if flags else out.get("junk", False)
    return out
