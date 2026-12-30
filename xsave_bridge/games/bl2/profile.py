"""Borderlands 2 Xbox UserProfile.dat: SHA1 + size + zlib, then typed settings."""

from __future__ import annotations

from typing import Any

from xsave_bridge.games.bl1.profile import (
    ProfileError,
    compress_profile,
    decompress_profile,
    read_entries,
)
from xsave_bridge.games.bl2.badass import FIELDS, LABELS, SAFE_MAX, bonuses, update

ID_GOLDEN_KEYS = 26
ID_GOLDEN_KEYS_USED = 27
ID_BADASS_RANK = 136
ID_BADASS_RANK_B = 137
ID_BADASS_TOKENS_EARNED = 138
ID_BADASS_TOKENS = 139
ID_BADASS_BONUSES = 143

STAT_FIELDS = (
    ("badass_rank", ID_BADASS_RANK, "Badass Rank", 0, 2_147_483_647),
    ("badass_tokens", ID_BADASS_TOKENS, "Badass tokens", 0, 2_147_483_647),
    ("badass_tokens_earned", ID_BADASS_TOKENS_EARNED, "Badass tokens earned", 0, 2_147_483_647),
    ("golden_keys", ID_GOLDEN_KEYS, "Golden keys earned", 0, 255),
    ("golden_keys_used", ID_GOLDEN_KEYS_USED, "Golden keys used", 0, 255),
)


class Bl2ProfileError(ValueError):
    pass


def _bonus_text(entry: dict[str, Any] | None) -> str:
    if not entry:
        return ""
    value = entry.get("value")
    if isinstance(value, bytes):
        return value.decode("ascii", errors="replace")
    return str(value or "")


def summarize_profile(raw: bytes) -> dict[str, Any]:
    try:
        plain, kind = decompress_profile(raw)
        entries, _ = read_entries(plain)
    except ProfileError as exc:
        raise Bl2ProfileError(str(exc)) from exc
    by_id = {int(e["id"]): e for e in entries if "id" in e}
    rank = int(by_id.get(ID_BADASS_RANK, {}).get("value") or 0)
    tokens = int(by_id.get(ID_BADASS_TOKENS, {}).get("value") or 0)
    keys = int(by_id.get(ID_GOLDEN_KEYS, {}).get("value") or 0)
    used = int(by_id.get(ID_GOLDEN_KEYS_USED, {}).get("value") or 0)
    bonus_entry = by_id.get(ID_BADASS_BONUSES)
    encoded = _bonus_text(bonus_entry)
    bonus_rows = []
    decoded = {}
    writable = bool(bonus_entry and bonus_entry.get("kind") == "str")
    if writable:
        try:
            decoded = bonuses(encoded)
        except ValueError:
            decoded = {}
            writable = False
    for key, label in zip(FIELDS, LABELS):
        bonus_rows.append(
            {
                "id": key,
                "label": label,
                "value": decoded.get(key),
                "min": 0,
                "max": SAFE_MAX,
                "writable": writable and key in decoded,
            }
        )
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
        "badass_rank": rank,
        "badass_tokens": tokens,
        "badass_tokens_earned": int(by_id.get(ID_BADASS_TOKENS_EARNED, {}).get("value") or 0),
        "golden_keys": keys,
        "golden_keys_used": used,
        "golden_keys_available": max(0, keys - used),
        "stats": stats,
        "bonuses": bonus_rows,
        "note": "Badass Rank lives on UserProfile.dat and applies to every character.",
    }


MAX_BONUS_PRACTICAL = 99_999.0
KEEP_FIRE_RATE = 300.0
KEEP_RECOIL = 300.0


def max_all_changes(raw: bytes) -> dict[str, Any]:
    """Max the Badass bonus bar only. Leave rank, tokens, and keys as they are."""
    summarize_profile(raw)
    changes: dict[str, Any] = {}
    for key in FIELDS:
        if key == "bonus_fire_rate":
            changes[key] = KEEP_FIRE_RATE
        elif key == "bonus_recoil_reduction":
            changes[key] = KEEP_RECOIL
        else:
            changes[key] = MAX_BONUS_PRACTICAL
    return changes


def apply_profile_patch(raw: bytes, changes: dict[str, Any]) -> tuple[bytes, list[str]]:
    if changes.get("max_all"):
        changes = max_all_changes(raw)
    try:
        plain, kind = decompress_profile(raw)
        entries, consumed = read_entries(plain)
    except ProfileError as exc:
        raise Bl2ProfileError(str(exc)) from exc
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
            raise Bl2ProfileError(f"{label} is missing from this profile")
        number = int(value)
        if not minimum <= number <= maximum:
            raise Bl2ProfileError(f"{label} must be between {minimum} and {maximum}")
        import struct

        struct.pack_into(">i", buf, int(entry["value_off"]), number)
        notes.append(f"{label} → {number}")
        if key == "badass_rank":
            twin = by_id.get(ID_BADASS_RANK_B)
            if twin and twin.get("kind") == "int" and "value_off" in twin:
                struct.pack_into(">i", buf, int(twin["value_off"]), number)
    bonus_changes = {key: changes[key] for key in FIELDS if key in changes and changes[key] is not None}
    new_plain = bytes(buf)
    if bonus_changes:
        entry = by_id.get(ID_BADASS_BONUSES)
        encoded = _bonus_text(entry)
        if entry is None or entry.get("kind") != "str" or "start" not in entry:
            raise Bl2ProfileError("This profile has no writable Badass bonus record")
        try:
            updated = update(encoded, bonus_changes)
        except ValueError as exc:
            raise Bl2ProfileError(str(exc)) from exc
        new_plain = _replace_bonus_string(new_plain, int(entry["start"]), updated)
        notes.extend(f"{LABELS[FIELDS.index(key)]} → {bonus_changes[key]}" for key in bonus_changes)
    if not notes:
        raise Bl2ProfileError("Choose at least one profile change")
    if consumed < len(plain) and len(new_plain) == len(plain):
        new_plain = new_plain[:consumed] + plain[consumed:]
    read_entries(new_plain)
    try:
        return compress_profile(new_plain, kind), notes
    except ProfileError as exc:
        raise Bl2ProfileError(str(exc)) from exc


def _replace_bonus_string(plain: bytes, start: int, encoded: str) -> bytes:
    import struct

    if start < 0 or start + 11 > len(plain) or plain[start : start + 2] != b"\x00\x02":
        raise Bl2ProfileError("Could not find the Badass bonus string to rewrite")
    if plain[start + 6] != 4:
        raise Bl2ProfileError("Badass bonus record is not a string")
    old_n = struct.unpack(">I", plain[start + 7 : start + 11])[0]
    payload_off = start + 11
    if payload_off + old_n > len(plain):
        raise Bl2ProfileError("Badass bonus string is truncated")
    new = encoded.encode("ascii")
    return plain[: start + 7] + struct.pack(">I", len(new)) + new + plain[payload_off + old_n :]
