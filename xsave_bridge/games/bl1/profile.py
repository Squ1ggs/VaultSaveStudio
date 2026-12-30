"""Borderlands GOTY Enhanced profile: SHA1 + size + zlib (Xbox) or LZO (PC)."""

from __future__ import annotations

import hashlib
import struct
import zlib
from typing import Any

ID_GOLDEN_KEYS = 130
ID_GOLDEN_KEYS_SPENT = 131
ID_SHOTS_FIRED = 134
ID_TOTAL_KILLS = 135
ID_MAX_LEVEL = 136
ID_TOTAL_ITEMS = 137
ID_LEGENDARY_ITEMS = 138

STAT_FIELDS = (
    ("golden_keys", ID_GOLDEN_KEYS, "Golden keys earned", 0, 0x7FFFFFFF),
    ("golden_keys_spent", ID_GOLDEN_KEYS_SPENT, "Golden keys spent", 0, 0x7FFFFFFF),
    ("max_level", ID_MAX_LEVEL, "Highest character level", 1, 69),
    ("shots_fired", ID_SHOTS_FIRED, "Shots fired", 0, 0x7FFFFFFF),
    ("total_kills", ID_TOTAL_KILLS, "Total kills", 0, 0x7FFFFFFF),
    ("total_items", ID_TOTAL_ITEMS, "Items found", 0, 0x7FFFFFFF),
    ("legendary_items", ID_LEGENDARY_ITEMS, "Legendary items found", 0, 0x7FFFFFFF),
)


class ProfileError(ValueError):
    pass


def decompress_profile(raw: bytes) -> tuple[bytes, str]:
    if len(raw) < 24:
        raise ProfileError("profile too small")
    if raw[:20] != hashlib.sha1(raw[20:]).digest():
        raise ProfileError("profile SHA1 mismatch")
    body = raw[20:]
    size = struct.unpack(">I", body[:4])[0]
    payload = body[4:]
    try:
        plain = zlib.decompress(payload)
        kind = "zlib"
    except zlib.error:
        try:
            import lzokay
        except ImportError as exc:
            raise ProfileError("PC LZO profile needs the lzokay package") from exc
        try:
            plain = bytes(lzokay.decompress(payload, size))
        except Exception as exc:
            raise ProfileError(f"profile decompress failed: {exc}") from exc
        kind = "lzo"
    if size and len(plain) != size:
        raise ProfileError(f"profile size mismatch ({len(plain)} != {size})")
    return plain, kind


def compress_profile(plain: bytes, kind: str = "zlib") -> bytes:
    if kind == "lzo":
        try:
            import lzokay
        except ImportError as exc:
            raise ProfileError("PC LZO profile needs the lzokay package") from exc
        packed = bytes(lzokay.compress(plain))
    else:
        packed = zlib.compress(plain)
    body = struct.pack(">I", len(plain)) + packed
    return hashlib.sha1(body).digest() + body


def read_entries(data: bytes) -> tuple[list[dict[str, Any]], int]:
    if len(data) < 4:
        raise ProfileError("decompressed profile too small")
    count = struct.unpack(">I", data[:4])[0]
    off = 4
    entries: list[dict[str, Any]] = []
    if off + 10 <= len(data) and data[off : off + 2] == b"\x02\x00":
        off += 2
        pid = struct.unpack(">I", data[off : off + 4])[0]
        off += 4
        val = struct.unpack(">I", data[off : off + 4])[0]
        off += 4
        entries.append({"id": pid, "kind": "hdr", "value": val, "_hdr": True})
    elif off + 10 <= len(data) and data[off] == 1 and data[off + 5] == 1:
        entries.append({"kind": "header_bytes", "raw": data[off : off + 10]})
        off += 10
    while off + 7 <= len(data) and len(entries) < count + 2:
        if data[off : off + 2] != b"\x00\x02":
            nxt = data.find(b"\x00\x02", off + 1)
            if nxt < 0:
                break
            off = nxt
            continue
        start = off
        off += 2
        pid = struct.unpack(">I", data[off : off + 4])[0]
        off += 4
        vtype = data[off]
        off += 1
        if vtype == 1:
            val = struct.unpack(">i", data[off : off + 4])[0]
            value_off = off
            off += 4
            entries.append({"id": pid, "kind": "int", "value": int(val), "value_off": value_off, "start": start})
        elif vtype == 4:
            n = struct.unpack(">I", data[off : off + 4])[0]
            off += 4
            raw = bytes(data[off : off + n])
            off += n
            entries.append({"id": pid, "kind": "str", "value": raw, "start": start})
        elif vtype == 6:
            n = struct.unpack(">I", data[off : off + 4])[0]
            off += 4
            raw = bytes(data[off : off + n])
            off += n
            entries.append({"id": pid, "kind": "blob", "value": raw, "n": n, "start": start})
        elif vtype == 8:
            val = data[off]
            value_off = off
            off += 1
            entries.append({"id": pid, "kind": "byte", "value": int(val), "value_off": value_off, "start": start})
        else:
            raise ProfileError(f"unsupported profile value type {vtype} for setting {pid}")
    return entries, off


def summarize_profile(raw: bytes) -> dict[str, Any]:
    plain, kind = decompress_profile(raw)
    entries, _ = read_entries(plain)
    by_id = {int(e["id"]): e for e in entries if "id" in e}
    keys = int(by_id.get(ID_GOLDEN_KEYS, {}).get("value") or 0)
    spent = int(by_id.get(ID_GOLDEN_KEYS_SPENT, {}).get("value") or 0)
    stats = []
    for key, setting_id, label, minimum, maximum in STAT_FIELDS:
        entry = by_id.get(setting_id)
        stats.append(
            {
                "id": key,
                "setting_id": setting_id,
                "label": label,
                "value": int(entry.get("value") or 0) if entry else None,
                "min": minimum,
                "max": maximum,
                "writable": bool(entry and entry.get("kind") == "int"),
            }
        )
    return {
        "compression": kind,
        "golden_keys": keys,
        "golden_keys_spent": spent,
        "golden_keys_available": max(0, keys - spent),
        "max_level": int(by_id.get(ID_MAX_LEVEL, {}).get("value") or 0),
        "shots_fired": int(by_id.get(ID_SHOTS_FIRED, {}).get("value") or 0),
        "total_kills": int(by_id.get(ID_TOTAL_KILLS, {}).get("value") or 0),
        "total_items": int(by_id.get(ID_TOTAL_ITEMS, {}).get("value") or 0),
        "legendary_items": int(by_id.get(ID_LEGENDARY_ITEMS, {}).get("value") or 0),
        "stats": stats,
        "note": "Borderlands 1 has no Badass Rank. GOTY Enhanced stores golden keys and lifetime stats on ProfileData.",
    }


def apply_profile_patch(raw: bytes, changes: dict[str, Any]) -> tuple[bytes, list[str]]:
    plain, kind = decompress_profile(raw)
    entries, consumed = read_entries(plain)
    by_id = {int(e["id"]): e for e in entries if "id" in e}
    buf = bytearray(plain)
    notes: list[str] = []
    field_map = {key: (setting_id, label, minimum, maximum) for key, setting_id, label, minimum, maximum in STAT_FIELDS}
    for key, value in changes.items():
        if key not in field_map or value is None:
            continue
        setting_id, label, minimum, maximum = field_map[key]
        entry = by_id.get(setting_id)
        if entry is None or entry.get("kind") != "int" or "value_off" not in entry:
            raise ProfileError(f"{label} is missing from this profile")
        number = int(value)
        if not minimum <= number <= maximum:
            raise ProfileError(f"{label} must be between {minimum} and {maximum}")
        struct.pack_into(">i", buf, int(entry["value_off"]), number)
        notes.append(f"{label} → {number}")
    if not notes:
        raise ProfileError("Choose at least one profile change")
    new_plain = bytes(buf)
    if consumed < len(plain):
        new_plain = new_plain[:consumed] + plain[consumed:]
    read_entries(new_plain)
    return compress_profile(new_plain, kind), notes


def build_minimal_profile(**stats: int) -> bytes:
    header = bytes.fromhex("01000000020100000000")
    values = {
        ID_GOLDEN_KEYS: stats.get("golden_keys", 10),
        ID_GOLDEN_KEYS_SPENT: stats.get("golden_keys_spent", 2),
        ID_MAX_LEVEL: stats.get("max_level", 12),
        ID_SHOTS_FIRED: stats.get("shots_fired", 100),
        ID_TOTAL_KILLS: stats.get("total_kills", 20),
        ID_TOTAL_ITEMS: stats.get("total_items", 8),
        ID_LEGENDARY_ITEMS: stats.get("legendary_items", 1),
    }
    parts = [struct.pack(">I", 1 + len(values)), header]
    for setting_id, value in values.items():
        parts.append(b"\x00\x02")
        parts.append(struct.pack(">I", setting_id))
        parts.append(b"\x01")
        parts.append(struct.pack(">i", int(value)))
    parts.append(b"\x00")
    return compress_profile(b"".join(parts), "zlib")
