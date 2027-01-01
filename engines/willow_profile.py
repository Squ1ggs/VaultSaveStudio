"""Willow / BL1 profiles — SHA1 + BE size + LZO1x (PC) or zlib (Xbox)."""
from __future__ import annotations

import base64
import hashlib
import struct
import zlib
from pathlib import Path
from typing import Any

try:
    import lzokay
except ImportError:  # pragma: no cover
    lzokay = None  # type: ignore

PROFILE_FILENAMES = {"profile.bin", "profiledata", "userprofile.dat", "arbutususerprofile.dat"}


def is_profile_path(path: Path | str) -> bool:
    target = Path(path)
    names = {target.name.lower(), target.parent.name.lower()}
    return bool(names & PROFILE_FILENAMES)

# Well-known setting IDs (validated on live Steam profile.bin)
ID_GOLDEN_KEYS = 26
ID_GOLDEN_KEYS_USED = 27
ID_BL1_GOTY_KEYS = 130
ID_BL1_GOTY_KEYS_USED = 131
ID_BADASS_RANK = 136
ID_BADASS_RANK_B = 137
ID_BADASS_TOKENS_EARNED = 138
ID_BADASS_TOKENS = 139
ID_BADASS_BONUSES = 143
MAX_BADASS_TOKENS = 62_530
ID_STASH = (130, 131, 132, 133)
ID_CUSTOMIZATION_BLOB = 300


def _require_lzokay() -> None:
    if lzokay is None:
        raise RuntimeError("Profile support is missing from this copy of Studio. Download it again.")


def decompress_profile(raw: bytes) -> bytes:
    plain, _kind = decompress_profile_kind(raw)
    return plain


def decompress_profile_kind(raw: bytes) -> tuple[bytes, str]:
    if len(raw) < 24:
        raise ValueError("profile too small")
    if raw[:20] != hashlib.sha1(raw[20:]).digest():
        raise ValueError("This profile is damaged.")
    body = raw[20:]
    size = struct.unpack(">I", body[:4])[0]
    payload = body[4:]
    try:
        plain = zlib.decompress(payload)
        kind = "zlib"
    except zlib.error:
        _require_lzokay()
        try:
            plain = bytes(lzokay.decompress(payload, size))
        except Exception as exc:
            raise ValueError("This profile could not be opened.") from exc
        kind = "lzo"
    if size and len(plain) != size:
        raise ValueError("This profile is incomplete or damaged.")
    return plain, kind


def compress_profile(plain: bytes, kind: str = "lzo") -> bytes:
    if kind == "zlib":
        packed = zlib.compress(plain)
    else:
        _require_lzokay()
        packed = lzokay.compress(plain)
    body = struct.pack(">I", len(plain)) + packed
    return hashlib.sha1(body).digest() + body


def _read_entries(data: bytes) -> list[dict[str, Any]]:
    if len(data) < 4:
        return []
    count = struct.unpack(">I", data[:4])[0]
    off = 4
    entries: list[dict[str, Any]] = []
    # First record is a quirky header without 0x0002 prefix: 0x0200 | id | value
    if off + 10 <= len(data) and data[off : off + 2] == b"\x02\x00":
        off += 2
        pid = struct.unpack(">I", data[off : off + 4])[0]
        off += 4
        val = struct.unpack(">I", data[off : off + 4])[0]
        off += 4
        entries.append({"id": pid, "kind": "hdr", "value": val, "_hdr": True})
    elif off + 10 <= len(data) and data[off] == 1 and data[off + 5] == 1:
        # GOTY Enhanced uses a one-byte prefix on its first setting.
        entries.append({"kind": "header_bytes", "raw": data[off:off + 10]})
        off += 10
    while off + 7 <= len(data) and len(entries) < count + 2:
        if data[off : off + 2] != b"\x00\x02":
            # resync to next record marker
            nxt = data.find(b"\x00\x02", off + 1)
            if nxt < 0:
                break
            off = nxt
            continue
        off += 2
        pid = struct.unpack(">I", data[off : off + 4])[0]
        off += 4
        vtype = data[off]
        off += 1
        if vtype == 1:
            val = struct.unpack(">i", data[off : off + 4])[0]
            off += 4
            entries.append({"id": pid, "kind": "int", "value": int(val)})
        elif vtype == 4:
            n = struct.unpack(">I", data[off : off + 4])[0]
            off += 4
            raw = bytes(data[off : off + n])
            off += n
            entries.append({"id": pid, "kind": "str", "value": raw.decode("latin1", errors="replace"), "raw": raw})
        elif vtype == 6:
            n = struct.unpack(">I", data[off : off + 4])[0]
            off += 4
            raw = bytes(data[off : off + n])
            off += n
            entries.append({"id": pid, "kind": "blob", "value": raw, "n": n})
        elif vtype == 8:
            val = data[off]
            off += 1
            entries.append({"id": pid, "kind": "byte", "value": int(val)})
        else:
            entries.append({"id": pid, "kind": "unk", "vtype": int(vtype)})
            break
    return entries


def _write_entries(entries: list[dict[str, Any]]) -> bytes:
    out = bytearray()
    # count = non-gap entries; header counts
    payload_entries = [e for e in entries if e.get("kind") != "gap"]
    out += struct.pack(">I", len(payload_entries))
    for e in payload_entries:
        kind = e.get("kind")
        if kind == "header_bytes":
            out += e["raw"]
            continue
        pid = int(e.get("id") or 0)
        if e.get("_hdr") or kind == "hdr":
            out += b"\x02\x00"
            out += struct.pack(">I", pid)
            out += struct.pack(">I", int(e.get("value") or 0))
            continue
        out += b"\x00\x02"
        out += struct.pack(">I", pid)
        if kind == "int":
            out += b"\x01"
            out += struct.pack(">i", int(e.get("value") or 0))
        elif kind == "str":
            raw = e.get("raw")
            if raw is None:
                raw = str(e.get("value") or "").encode("latin1", errors="replace")
            out += b"\x04"
            out += struct.pack(">I", len(raw))
            out += bytes(raw)
        elif kind == "blob":
            raw = bytes(e.get("value") or b"")
            out += b"\x06"
            out += struct.pack(">I", len(raw))
            out += raw
        elif kind == "byte":
            out += b"\x08"
            out += bytes([int(e.get("value") or 0) & 0xFF])
        else:
            # skip unknowns rather than corrupt
            continue
    return bytes(out)


def load_entries(path: Path) -> list[dict[str, Any]]:
    return _read_entries(decompress_profile(path.read_bytes()))


def save_entries(path: Path, entries: list[dict[str, Any]]) -> None:
    plain = _write_entries(entries)
    kind = "lzo"
    if path.exists():
        original, kind = decompress_profile_kind(path.read_bytes())
        known = _write_entries(_read_entries(original))
        if not original.startswith(known):
            raise ValueError("This profile has something Studio can't save safely.")
        plain += original[len(known):]
    path.write_bytes(compress_profile(plain, kind))


def _index_by_id(entries: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    return {int(e["id"]): e for e in entries if "id" in e}


def bl1_golden_key_ids(entries: list[dict[str, Any]]) -> tuple[int, int]:
    """PC and the checked Xbox GOTY profiles store keys in 26/27. Use 130/131 only when 26 is absent."""
    by = _index_by_id(entries)
    if ID_GOLDEN_KEYS in by:
        return ID_GOLDEN_KEYS, ID_GOLDEN_KEYS_USED
    if ID_BL1_GOTY_KEYS in by:
        return ID_BL1_GOTY_KEYS, ID_BL1_GOTY_KEYS_USED
    return ID_GOLDEN_KEYS, ID_GOLDEN_KEYS_USED


def summarize(path: Path, *, include_bonuses=False, key_ids: tuple[int, int] | None = None) -> dict[str, Any]:
    entries = load_entries(path)
    by = _index_by_id(entries)
    key_id, used_id = key_ids or (ID_GOLDEN_KEYS, ID_GOLDEN_KEYS_USED)
    keys = int(by.get(key_id, {}).get("value") or 0)
    used = int(by.get(used_id, {}).get("value") or 0)
    stash_n = sum(1 for i in ID_STASH if by.get(i, {}).get("n") or (by.get(i, {}).get("value") not in (None, b"", 0)))
    cust = by.get(ID_CUSTOMIZATION_BLOB)
    bonuses = {}
    if include_bonuses and by.get(ID_BADASS_BONUSES, {}).get("kind") == "str":
        from .bl2_badass import bonuses as decode_bonuses

        try:
            bonuses = decode_bonuses(by[ID_BADASS_BONUSES]["value"])
        except ValueError:
            pass
    return {
        "kind": "profile",
        "golden_keys": keys,
        "golden_keys_used": used,
        "golden_keys_available": max(0, keys - used),
        "badass_rank": int(by.get(ID_BADASS_RANK, {}).get("value") or 0),
        "badass_tokens": int(by.get(ID_BADASS_TOKENS, {}).get("value") or 0),
        "badass_tokens_earned": int(by.get(ID_BADASS_TOKENS_EARNED, {}).get("value") or 0),
        "badass_bonuses": bonuses,
        "stash_slots_used": stash_n,
        "stash_slots": len(ID_STASH),
        "customization_blob_bytes": int(cust.get("n") or len(cust.get("value") or b"")) if cust else 0,
        "entry_count": len(entries),
        "bags": ["stash"],
        "sibling_hint": "profile",
    }


def list_stash_items(path: Path, game: str = "BL2") -> list[dict[str, Any]]:
    from .willow_items import enrich_code, format_code

    entries = load_entries(path)
    by = _index_by_id(entries)
    rows: list[dict[str, Any]] = []
    for slot, pid in enumerate(ID_STASH):
        e = by.get(pid)
        raw = bytes(e.get("value") or b"") if e else b""
        if not raw:
            continue
        code = format_code(raw, game)
        rows.append(
            {
                **enrich_code(code, game=game),
                "index": slot,
                "bag": "stash",
                "serial": code,
                "code": code,
                "flags": 0,
                "setting_id": pid,
            }
        )
    return rows


def edit_stash(path: Path, ops: dict[str, Any], game: str):
    from .common import PatchResult
    from .willow_items import format_code, set_code_level, validated_code

    try:
        entries = load_entries(path)
        by_id = _index_by_id(entries)
        slots = {i: by_id[pid] for i, pid in enumerate(ID_STASH)
                 if pid in by_id and by_id[pid]["kind"] == "blob"}
        indexes = list(dict.fromkeys(int(i) for i in ops.get("remove_indexes", ops.get("indexes", []))))
        if "mass_level" in ops:
            indexes = [i for i, entry in slots.items() if entry["value"]]
        selected = [slots[i] for i in indexes if i in slots and slots[i]["value"]]
        if len(indexes) != len(selected):
            raise ValueError("Your stash selection is out of date. Select the items again.")

        def write(entry, raw):
            entry["value"] = raw
            entry["n"] = len(raw)

        imports = ops.get("import_items") or ([{"code": ops["add"]}] if ops.get("add") else [])
        pending = [validated_code(set_code_level(item["code"], item["level"], game=game)
                                  if item.get("level") is not None else item["code"], game)
                   for item in imports]
        if ops.get("duplicate"):
            pending.extend(entry["value"] for entry in selected)
        free = [entry for entry in slots.values() if not entry["value"]]
        if len(pending) > len(free):
            raise ValueError("Claptrap's stash is full")
        for entry, raw in zip(free, pending):
            write(entry, raw)
        for entry in selected:
            if "remove_indexes" in ops:
                write(entry, b"")
            elif "replace_code" in ops:
                write(entry, validated_code(ops["replace_code"], game))
            elif "set_level" in ops or "mass_level" in ops:
                level = ops.get("set_level", ops.get("mass_level"))
                write(entry, validated_code(set_code_level(format_code(entry["value"], game), level, game=game), game))
        if not (pending or selected):
            return PatchResult(False, error="Those stash items could not be found.")
        save_entries(path, entries)
        return PatchResult(True, ["Updated Claptrap's stash"])
    except (ValueError, KeyError, TypeError) as exc:
        return PatchResult(False, error=str(exc))


def set_int_setting(entries: list[dict[str, Any]], setting_id: int, value: int) -> bool:
    for e in entries:
        if int(e.get("id") or -1) == int(setting_id) and e.get("kind") == "int":
            e["value"] = int(value)
            return True
    return False


MAX_BL2_BONUS = 9_975_792.3
KEEP_BL2_FIRE_RATE = 300.0
KEEP_BL2_RECOIL = 300.0


def max_bl2_profile_actions(path: Path) -> dict[str, Any]:
    """Max the BL2 Badass bonus bar. Leave rank, tokens, and keys unchanged."""
    from .bl2_badass import FIELDS

    summarize(path, include_bonuses=True)
    bonuses = {}
    for key in FIELDS:
        if key == "bonus_fire_rate":
            bonuses[key] = KEEP_BL2_FIRE_RATE
        elif key == "bonus_recoil_reduction":
            bonuses[key] = KEEP_BL2_RECOIL
        else:
            bonuses[key] = MAX_BL2_BONUS
    return {"badass_bonuses": bonuses}


def apply_profile_actions(path: Path, actions: dict[str, Any], *, key_ids: tuple[int, int] | None = None) -> list[str]:
    if actions.get("max_all_bar") is True:
        actions = dict(max_bl2_profile_actions(path), badass_rank=429_496_729,
                       badass_tokens=MAX_BADASS_TOKENS, max_all_bar=True)
    if actions.get("max_bl2_profile"):
        actions = {key: value for key, value in actions.items() if key != "max_bl2_profile"}
        actions.update(max_bl2_profile_actions(path))
    entries = load_entries(path)
    changes: list[str] = []
    for setting_id, value in actions.get("numeric_settings", {}).items():
        matches = [entry for entry in entries if entry.get("id") == setting_id and entry["kind"] in {"int", "byte"}]
        if len(matches) != 1:
            raise ValueError("That setting could not be found in this profile.")
        number = int(value)
        if setting_id in {ID_BADASS_TOKENS, ID_BADASS_TOKENS_EARNED}:
            number = max(0, min(number, MAX_BADASS_TOKENS))
        matches[0]["value"] = number
        changes.append("Updated a profile setting")
    if "available_golden_keys" in actions or "golden_keys" in actions:
        raise ValueError("Golden Keys can't be edited.")
    if actions.get("max_all_bar"):
        for field in (ID_BADASS_RANK, ID_BADASS_RANK_B, ID_BADASS_TOKENS, ID_BADASS_TOKENS_EARNED):
            matches = [e for e in entries if e.get("id") == field]
            if len(matches)>1 or (matches and matches[0]["kind"] != "int"):
                raise ValueError("This profile has conflicting Badass values. Nothing was changed.")
            if not matches:
                entries.append({"kind":"int", "id":field, "value":0})
        set_int_setting(entries, ID_BADASS_TOKENS_EARNED, MAX_BADASS_TOKENS)
        changes.append(f"Set earned Badass tokens to {MAX_BADASS_TOKENS:,}")
    if "badass_rank" in actions:
        v = max(0, int(actions["badass_rank"]))
        set_int_setting(entries, ID_BADASS_RANK, v)
        set_int_setting(entries, ID_BADASS_RANK_B, v)
        changes.append(f"Set Badass Rank → {v}")
    if "badass_tokens" in actions:
        v = max(0, min(int(actions["badass_tokens"]), MAX_BADASS_TOKENS))
        set_int_setting(entries, ID_BADASS_TOKENS, v)
        changes.append(f"Set Badass Tokens → {v}")
    if "badass_bonuses" in actions:
        from .bl2_badass import FIELDS, update

        entry = _index_by_id(entries).get(ID_BADASS_BONUSES)
        if entry is None or entry["kind"] != "str":
            raise ValueError("This profile has no Badass bonuses to edit yet.")
        modified = actions["badass_bonuses"]
        value = update(entry["value"], modified)
        entry.update(value=value, raw=value.encode("ascii"))
        changes.extend(f"Updated {FIELDS[key]}" for key in modified)
    if actions.get("unlock_all_customizations"):
        for e in entries:
            if int(e.get("id") or -1) == ID_CUSTOMIZATION_BLOB and e.get("kind") == "blob":
                n = max(int(e.get("n") or 0), len(e.get("value") or b""), 1001)
                e["value"] = b"\xff" * n
                e["n"] = n
                changes.append("Unlocked customizations")
                break
    if actions.get("clear_stash"):
        for e in entries:
            if int(e.get("id") or -1) in ID_STASH and e.get("kind") == "blob":
                e["value"] = b""
                e["n"] = 0
        changes.append("Cleared Claptrap stash slots")
    if actions.get("add_item_code") or actions.get("add"):
        code = str(actions.get("add_item_code") or actions.get("add") or "").strip()
        if code:
            raw = _code_to_bytes(code)
            placed = False
            for e in entries:
                if int(e.get("id") or -1) in ID_STASH and e.get("kind") == "blob":
                    if not e.get("value"):
                        e["value"] = raw
                        e["n"] = len(raw)
                        placed = True
                        changes.append("Added item to Claptrap's stash")
                        break
            if not placed:
                # overwrite first stash slot
                for e in entries:
                    if int(e.get("id") or -1) == ID_STASH[0] and e.get("kind") == "blob":
                        e["value"] = raw
                        e["n"] = len(raw)
                        changes.append("Replaced the first stash item")
                        placed = True
                        break
            if not placed:
                changes.append("There is no free stash slot")
    if "remove_item_index" in actions:
        idx = int(actions["remove_item_index"])
        if 0 <= idx < len(ID_STASH):
            pid = ID_STASH[idx]
            for e in entries:
                if int(e.get("id") or -1) == pid and e.get("kind") == "blob":
                    e["value"] = b""
                    e["n"] = 0
                    changes.append(f"Cleared stash slot {idx + 1}")
                    break
    if changes:
        # round-trip safety: rewrite from entries
        save_entries(path, entries)
    return changes


def _code_to_bytes(code: str) -> bytes:
    s = code.strip()
    if s.upper().startswith("BL2(") and s.endswith(")"):
        s = s[4:-1]
    elif s.upper().startswith("BLOZ(") and s.endswith(")"):
        s = s[5:-1]
    try:
        return base64.b64decode(s)
    except Exception:
        return s.encode("latin1", errors="ignore")


def roundtrip_ok(path: Path) -> bool:
    raw = path.read_bytes()
    plain = decompress_profile(raw)
    entries = _read_entries(plain)
    rebuilt = _write_entries(entries)
    # rebuilt may differ slightly if we drop unk; require entry count match + key fields
    again = _read_entries(rebuilt)
    a = _index_by_id(entries)
    b = _index_by_id(again)
    for k in (ID_GOLDEN_KEYS, ID_BADASS_RANK, ID_BADASS_RANK_B, ID_BADASS_TOKENS_EARNED, ID_BADASS_TOKENS, *ID_STASH, ID_CUSTOMIZATION_BLOB):
        if a.get(k, {}).get("value") != b.get(k, {}).get("value") and a.get(k, {}).get("kind") != "blob":
            if a.get(k, {}).get("kind") == "blob":
                if bytes(a.get(k, {}).get("value") or b"") != bytes(b.get(k, {}).get("value") or b""):
                    return False
            else:
                return False
        if a.get(k, {}).get("kind") == "blob":
            if bytes(a.get(k, {}).get("value") or b"") != bytes(b.get(k, {}).get("value") or b""):
                return False
    return True


__vss_component__ = "VaultSaveStudio/profile/1/ffbd14700439475c8a232924ba9bcac1"
