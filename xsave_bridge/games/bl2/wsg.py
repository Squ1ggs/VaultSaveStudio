"""Xbox Borderlands 2 character saves: WSG + Huffman protobuf.

Xbox atoms start at the inner WSG payload. PC files wrap that payload in
SHA1 + size + LZO.
"""

from __future__ import annotations

import binascii
import hashlib
import struct
from typing import Any

from xsave_bridge.games.bl2.bitstreams import ReadBitstream, WriteBitstream
from xsave_bridge.games.bl2.huffman import (
    huffman_compress,
    huffman_decompress,
    invert_tree,
    make_huffman_tree,
    read_huffman_tree,
    write_huffman_tree,
)
from xsave_bridge.games.bl2.protobuf import (
    first_value,
    read_fields,
    read_packed_varints,
    replace_first,
    write_fields,
    write_packed_varints,
)

MAX_LEVEL = 80
MAX_MONEY = 99_999_999
CLASS_NAMES = {
    "CharClass_Soldier": "Axton",
    "CharClass_Assassin": "Zer0",
    "CharClass_Siren": "Maya",
    "CharClass_Mercenary": "Salvador",
    "CharClass_Mechromancer": "Gaige",
    "CharClass_LilacPlayerClass": "Krieg",
}
XP_TABLE = [
    0, 358, 1241, 2850, 5376, 8997, 13886, 20208, 28126, 37798,
    49377, 63016, 78861, 97061, 117757, 141092, 167206, 196238, 228322, 263595,
    302190, 344238, 389873, 439222, 492414, 549578, 610840, 676325, 746158, 820463,
    899363, 982980, 1071435, 1164850, 1263343, 1367034, 1476041, 1590483, 1710476, 1836137,
    1967582, 2104926, 2248285, 2397772, 2553501, 2715586, 2884139, 3059273, 3241098, 3429728,
    3625271, 3827840, 4037543, 4254491, 4478792, 4710556, 4949890, 5196902, 5451701, 5714393,
    5985086, 6263885, 6550897, 6846227, 7149982, 7462266, 7783184, 8112840, 8451340, 8798786,
    9155282, 9520931, 9895837, 10280103, 10673830, 11077120, 11490077, 11912801, 12345393, 12787955,
    13241480,
]


class Bl2WsgError(ValueError):
    pass


def xp_for_level(level: int) -> int:
    index = max(1, min(int(level), MAX_LEVEL)) - 1
    return XP_TABLE[index]


def class_short(class_path: str) -> str:
    tail = (class_path or "").rsplit(".", 1)[-1]
    return CLASS_NAMES.get(tail, tail.removeprefix("CharClass_") or "Unknown")


def _inner_payload(raw: bytes) -> bytes:
    if raw[:3] == b"WSG":
        return raw
    if len(raw) >= 24 and raw[:20] == hashlib.sha1(raw[20:]).digest():
        body = raw[20:]
        size = struct.unpack(">I", body[:4])[0]
        packed = body[4:]
        try:
            import zlib

            plain = zlib.decompress(packed)
        except zlib.error:
            try:
                import lzokay
            except ImportError as exc:
                raise Bl2WsgError("PC BL2 saves need the lzokay package") from exc
            try:
                plain = bytes(lzokay.decompress(packed, size))
            except Exception as exc:
                raise Bl2WsgError(f"PC save decompress failed: {exc}") from exc
        if size and len(plain) != size:
            raise Bl2WsgError("PC save size mismatch")
        if len(plain) >= 7 and plain[4:7] == b"WSG":
            return plain[4:]
        if plain[:3] == b"WSG":
            return plain
        raise Bl2WsgError("PC save did not contain a WSG payload")
    raise Bl2WsgError("not a Borderlands 2 WSG save")


def unwrap_player(raw: bytes) -> bytes:
    payload = _inner_payload(raw)
    data = struct.pack(">I", len(payload) + 15) + payload
    size, wsg, version = struct.unpack(">I3sI", data[:11])
    if wsg != b"WSG":
        raise Bl2WsgError("WSG marker missing")
    if version == 2:
        crc, player_size = struct.unpack(">II", data[11:19])
    elif version == 0x02000000:
        crc, player_size = struct.unpack("<II", data[11:19])
    else:
        raise Bl2WsgError(f"unknown save version {version}")
    bitstream = ReadBitstream(data[19:])
    tree = read_huffman_tree(bitstream)
    player = huffman_decompress(tree, bitstream, player_size)
    if (binascii.crc32(player) & 0xFFFFFFFF) != crc:
        raise Bl2WsgError("CRC check failed")
    if size and size != len(payload) + 15:
        # Size is informational on some dumps; CRC is the real check.
        pass
    return player


def wrap_player(player: bytes) -> bytes:
    crc = binascii.crc32(player) & 0xFFFFFFFF
    bitstream = WriteBitstream()
    tree = make_huffman_tree(player)
    write_huffman_tree(tree, bitstream)
    huffman_compress(invert_tree(tree), player, bitstream)
    body = bitstream.getvalue() + b"\x00\x00\x00\x00"
    header = b"WSG" + struct.pack("<III", 2, crc, len(player))
    return header + body


def _decode_text(value: Any) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value or "")


def character_summary(raw: bytes) -> dict[str, Any]:
    player = unwrap_player(raw)
    fields = read_fields(player)
    class_path = _decode_text(first_value(fields, 1, b""))
    currency_raw = first_value(fields, 6, b"") or b""
    currency = read_packed_varints(currency_raw) if currency_raw else []
    level = int(first_value(fields, 2, 1) or 1)
    return {
        "class_path": class_path,
        "class_name": class_short(class_path),
        "level": level,
        "experience": int(first_value(fields, 3, 0) or 0),
        "skill_points": int(first_value(fields, 4, 0) or 0),
        "cash": int(currency[0]) if currency else 0,
        "eridium": int(currency[1]) if len(currency) > 1 else 0,
        "label": f"{class_short(class_path)} Lv{level}",
        "playthroughs": sum(1 for number, _wire, _value in fields if number == 18),
    }


def apply_character_patch(raw: bytes, changes: dict[str, Any]) -> tuple[bytes, list[str]]:
    player = unwrap_player(raw)
    fields = read_fields(player)
    notes: list[str] = []
    if "level" in changes and changes["level"] is not None:
        level = int(changes["level"])
        if not 1 <= level <= MAX_LEVEL:
            raise Bl2WsgError(f"Level must be between 1 and {MAX_LEVEL}")
        replace_first(fields, 2, 0, level)
        if "experience" not in changes:
            xp = xp_for_level(level)
            replace_first(fields, 3, 0, xp)
            notes.append(f"Level → {level} (XP {xp})")
        else:
            notes.append(f"Level → {level}")
    if "experience" in changes and changes["experience"] is not None:
        xp = int(changes["experience"])
        if xp < 0:
            raise Bl2WsgError("XP must be 0 or higher")
        replace_first(fields, 3, 0, xp)
        notes.append(f"XP → {xp}")
    if "skill_points" in changes and changes["skill_points"] is not None:
        points = int(changes["skill_points"])
        if points < 0:
            raise Bl2WsgError("Skill points must be 0 or higher")
        replace_first(fields, 4, 0, points)
        notes.append(f"Skill points → {points}")
    currency_raw = first_value(fields, 6, b"") or b""
    currency = read_packed_varints(currency_raw) if currency_raw else [0, 0]
    currency_changed = False
    if "cash" in changes and changes["cash"] is not None:
        cash = int(changes["cash"])
        if not 0 <= cash <= MAX_MONEY:
            raise Bl2WsgError(f"Cash must be between 0 and {MAX_MONEY}")
        if not currency:
            currency = [cash]
        else:
            currency[0] = cash
        currency_changed = True
        notes.append(f"Cash → {cash}")
    if "eridium" in changes and changes["eridium"] is not None:
        eridium = int(changes["eridium"])
        if eridium < 0:
            raise Bl2WsgError("Eridium must be 0 or higher")
        while len(currency) < 2:
            currency.append(0)
        currency[1] = eridium
        currency_changed = True
        notes.append(f"Eridium → {eridium}")
    if currency_changed:
        replace_first(fields, 6, 2, write_packed_varints(currency))
    if not notes:
        raise Bl2WsgError("Choose at least one character change")
    wrapped = wrap_player(write_fields(fields))
    unwrap_player(wrapped)
    return wrapped, notes
