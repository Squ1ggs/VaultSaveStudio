"""GVAS + Oak XOR wrapper used by BL3 / TTWL (algorithm published by Gibbed / apocalyptech)."""
from __future__ import annotations

import struct
from pathlib import Path

# Character save magics (BL3Save / TTWLSave)
CHAR_PREFIX_MAGIC = bytearray(
    [
        0x71, 0x34, 0x36, 0xB3, 0x56, 0x63, 0x25, 0x5F,
        0xEA, 0xE2, 0x83, 0x73, 0xF4, 0x98, 0xB8, 0x18,
        0x2E, 0xE5, 0x42, 0x2E, 0x50, 0xA2, 0x0F, 0x49,
        0x87, 0x24, 0xE6, 0x65, 0x9A, 0xF0, 0x7C, 0xD7,
    ]
)
CHAR_XOR_MAGIC = bytearray(
    [
        0x7C, 0x07, 0x69, 0x83, 0x31, 0x7E, 0x0C, 0x82,
        0x5F, 0x2E, 0x36, 0x7F, 0x76, 0xB4, 0xA2, 0x71,
        0x38, 0x2B, 0x6E, 0x87, 0x39, 0x05, 0x02, 0xC6,
        0xCD, 0xD8, 0xB1, 0xCC, 0xA1, 0x33, 0xF9, 0xB6,
    ]
)

# Profile magics (BL3Profile / TTWLProfile) — different from character!
PROFILE_PREFIX_MAGIC = bytearray(
    [
        0xD8, 0x04, 0xB9, 0x08, 0x5C, 0x4E, 0x2B, 0xC0,
        0x61, 0x9F, 0x7C, 0x8D, 0x5D, 0x34, 0x00, 0x56,
        0xE7, 0x7B, 0x4E, 0xC0, 0xA4, 0xD6, 0xA7, 0x01,
        0x14, 0x15, 0xA9, 0x93, 0x1F, 0x27, 0x2C, 0x8F,
    ]
)
PROFILE_XOR_MAGIC = bytearray(
    [
        0xE8, 0xDC, 0x3A, 0x66, 0xF7, 0xEF, 0x85, 0xE0,
        0xBD, 0x4A, 0xA9, 0x73, 0x57, 0x99, 0x30, 0x8C,
        0x94, 0x63, 0x59, 0xA8, 0xC9, 0xAE, 0xD9, 0x58,
        0x7D, 0x51, 0xB0, 0x1E, 0xBE, 0xD0, 0x77, 0x43,
    ]
)

# Xbox Series format used by BL3 and Wonderlands.
XBOX_CHAR_PREFIX_MAGIC = bytearray.fromhex(
    "0ed0b3fbdd019e02ef97ea0effbccc8d1baa2ae3f662a46adf9fa5f21daa49b9"
)
XBOX_CHAR_XOR_MAGIC = bytearray.fromhex(
    "7e4ac50e26dbad535dbf124a95eb0bb058bc34720b7ff86390401f8544c61caf"
)
# BL3 and Wonderlands share one Xbox profile key. Real profiles re-save byte for byte with it.
XBOX_PROFILE_PREFIX_MAGIC = bytearray.fromhex(
    "47670e0ef41de53ae1940b653e67b7ae86de64d9f295c0b710005fb50ed1333f"
)
XBOX_PROFILE_XOR_MAGIC = bytearray.fromhex(
    "78cce3111a731c5ebf150dfefa5b22f543874d677c2f2dbb70eeb2a780bde247"
)
# Back-compat aliases
PREFIX_MAGIC = CHAR_PREFIX_MAGIC
XOR_MAGIC = CHAR_XOR_MAGIC


def _read_int(buf: memoryview, off: list[int]) -> int:
    v = struct.unpack_from("<I", buf, off[0])[0]
    off[0] += 4
    return v


def _read_short(buf: memoryview, off: list[int]) -> int:
    v = struct.unpack_from("<H", buf, off[0])[0]
    off[0] += 2
    return v


def _read_str(buf: memoryview, off: list[int]) -> str:
    length = _read_int(buf, off)
    if length == 0:
        return ""
    raw = bytes(buf[off[0] : off[0] + length])
    off[0] += length
    if raw.endswith(b"\x00"):
        raw = raw[:-1]
    return raw.decode("utf-8", errors="replace")


def _read_guid(buf: memoryview, off: list[int]) -> bytes:
    g = bytes(buf[off[0] : off[0] + 16])
    off[0] += 16
    return g


def is_profile_sg_type(sg_type: str) -> bool:
    t = (sg_type or "").lower()
    return "profile" in t


def magics_for(sg_type: str) -> tuple[bytearray, bytearray]:
    if is_profile_sg_type(sg_type):
        return PROFILE_PREFIX_MAGIC, PROFILE_XOR_MAGIC
    return CHAR_PREFIX_MAGIC, CHAR_XOR_MAGIC


def magic_candidates(sg_type: str) -> list[tuple[bytearray, bytearray]]:
    pc = magics_for(sg_type)
    if is_profile_sg_type(sg_type):
        return [
            pc,
            (XBOX_PROFILE_PREFIX_MAGIC, XBOX_PROFILE_XOR_MAGIC),
        ]
    return [pc, (XBOX_CHAR_PREFIX_MAGIC, XBOX_CHAR_XOR_MAGIC)]


def _protobuf_header_ok(buf: bytes, limit: int = 32) -> bool:
    i = 0
    end = min(len(buf), limit)
    while i < end:
        key = 0
        shift = 0
        while True:
            if i >= len(buf):
                return False
            b = buf[i]
            i += 1
            key |= (b & 0x7F) << shift
            if b < 0x80:
                break
            shift += 7
            if shift > 28:
                return False
        field, wire = key >> 3, key & 7
        if field == 0 or wire not in {0, 1, 2, 5}:
            return False
        if wire == 0:
            steps = 0
            while True:
                if i >= len(buf):
                    return False
                b = buf[i]
                i += 1
                steps += 1
                if b < 0x80:
                    break
                if steps > 5:
                    return False
        elif wire == 1:
            i += 8
        elif wire == 5:
            i += 4
        else:
            length = 0
            shift = 0
            while True:
                if i >= len(buf):
                    return False
                b = buf[i]
                i += 1
                length |= (b & 0x7F) << shift
                if b < 0x80:
                    break
                shift += 7
                if shift > 28:
                    return False
            i += length
        if i > len(buf):
            return False
    return True


def _looks_decrypted(protobuf: bytes, *, profile: bool = False) -> bool:
    if b"/Game/" not in protobuf:
        return False
    if profile:
        return _protobuf_header_ok(protobuf)
    return True


def decrypt_payload(data: bytearray, *, prefix_magic: bytearray | None = None, xor_magic: bytearray | None = None) -> bytearray:
    prefix = prefix_magic or CHAR_PREFIX_MAGIC
    xor_m = xor_magic or CHAR_XOR_MAGIC
    out = bytearray(data)
    for i in range(len(out) - 1, -1, -1):
        if i < 32:
            b = prefix[i]
        else:
            b = out[i - 32]
        b ^= xor_m[i % 32]
        out[i] ^= b
    return out


def encrypt_payload(data: bytearray, *, prefix_magic: bytearray | None = None, xor_magic: bytearray | None = None) -> bytearray:
    prefix = prefix_magic or CHAR_PREFIX_MAGIC
    xor_m = xor_magic or CHAR_XOR_MAGIC
    out = bytearray(data)
    for i in range(len(out)):
        if i < 32:
            b = prefix[i]
        else:
            b = out[i - 32]
        b ^= xor_m[i % 32]
        out[i] ^= b
    return out


class GvasFile:
    def __init__(self, path: Path, *, raw: bytes | None = None):
        self.path = path
        if raw is None:
            raw = path.read_bytes()
        if raw[:4] != b"GVAS":
            raise ValueError("This is not a Borderlands 3 or Wonderlands save.")
        buf = memoryview(raw)
        off = [4]
        self.sg_version = _read_int(buf, off)
        self.pkg_version = _read_int(buf, off)
        self.engine_major = _read_short(buf, off)
        self.engine_minor = _read_short(buf, off)
        self.engine_patch = _read_short(buf, off)
        self.engine_build = _read_int(buf, off)
        self.build_id = _read_str(buf, off)
        self.fmt_version = _read_int(buf, off)
        fmt_count = _read_int(buf, off)
        self.custom_format_data: list[tuple[bytes, int]] = []
        for _ in range(fmt_count):
            guid = _read_guid(buf, off)
            entry = _read_int(buf, off)
            self.custom_format_data.append((guid, entry))
        self.sg_type = _read_str(buf, off)
        self._header = raw[:off[0]]
        remaining = _read_int(buf, off)
        end = off[0] + remaining
        if end > len(raw):
            raise ValueError("This save is incomplete.")
        self._trailer = raw[end:]
        payload = bytearray(buf[off[0]:end])
        chosen = None
        fallback = None
        decrypted = b""
        profile = is_profile_sg_type(self.sg_type)
        for prefix, xor_m in magic_candidates(self.sg_type):
            plain = bytes(decrypt_payload(bytearray(payload), prefix_magic=prefix, xor_magic=xor_m))
            if _looks_decrypted(plain, profile=profile):
                chosen = (prefix, xor_m)
                decrypted = plain
                break
            # A new profile has no asset paths yet, so fall back to a readable header.
            readable = profile and _protobuf_header_ok(plain)
            if fallback is None or (readable and not fallback[0]):
                fallback = (readable, (prefix, xor_m), plain)
        if chosen is None:
            _, chosen, decrypted = fallback
        self._prefix_magic, self._xor_magic = chosen
        self.protobuf = decrypted

    @property
    def is_xbox(self) -> bool:
        return self._prefix_magic in (XBOX_CHAR_PREFIX_MAGIC, XBOX_PROFILE_PREFIX_MAGIC)

    def match_character(self, reference: "GvasFile") -> None:
        """Use the encryption of an existing save from the same download."""
        if is_profile_sg_type(self.sg_type):
            raise ValueError("Choose a character save.")
        if is_profile_sg_type(reference.sg_type):
            if reference.is_xbox:
                self._prefix_magic, self._xor_magic = XBOX_CHAR_PREFIX_MAGIC, XBOX_CHAR_XOR_MAGIC
            return
        self._prefix_magic, self._xor_magic = reference._prefix_magic, reference._xor_magic
        if (reference.sg_type, reference.custom_format_data) == (self.sg_type, self.custom_format_data):
            self._header = reference._header

    def write(self, path: Path, protobuf: bytes) -> None:
        enc = encrypt_payload(bytearray(protobuf), prefix_magic=self._prefix_magic, xor_magic=self._xor_magic)
        path.write_bytes(self._header + struct.pack("<I", len(enc)) + bytes(enc) + self._trailer)
