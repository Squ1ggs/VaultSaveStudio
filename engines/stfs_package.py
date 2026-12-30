"""Open and rewrite Xbox 360 STFS save packages.

CON, LIVE, and PIRS packages store the inner Borderlands save as a file table
entry. Studio extracts a working copy, edits that payload, and writes a new
package with updated block hashes. CON packages keep the original console
certificate. A matching console private key resigns the rewritten header.
LIVE and PIRS packages stay Microsoft-signed, so Studio extracts them and
does not write a replacement package.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import struct
import tempfile
from pathlib import Path
from typing import Any

from config import EXPORTS

_MAGICS = {b"CON ", b"LIVE", b"PIRS"}
_HEADER = 0x971A
_BLOCK = 0x1000
_HASH = 0x18
_BLOCKS_PER_TABLE = 0xAA
_TITLE_GAMES = {
    0x545407E7: "bl1",
    0x545407E0: "bl1",
    0x5454082B: "bl2",
    0x54540861: "tps",
    0x5454086D: "tps",
    0x545408A7: "bl3",
}


def looks_like(path: str | Path) -> bool:
    target = Path(path)
    if not target.is_file() or target.stat().st_size < _HEADER:
        return False
    with target.open("rb") as handle:
        return handle.read(4) in _MAGICS


def _align(value: int, unit: int = _BLOCK) -> int:
    return (value + unit - 1) & ~(unit - 1)


def _sha1(data: bytes) -> bytes:
    return hashlib.sha1(data).digest()


def _backing_block(block: int) -> int:
    """Physical block index, counting the hash tables that sit between data blocks."""
    if block < _BLOCKS_PER_TABLE:
        return block
    extra = (block // _BLOCKS_PER_TABLE) + 1
    if block >= _BLOCKS_PER_TABLE * _BLOCKS_PER_TABLE:
        extra += (block // (_BLOCKS_PER_TABLE * _BLOCKS_PER_TABLE)) + 1
    return block + extra


class StfsPackage:
    def __init__(self, raw: bytes):
        if len(raw) < _HEADER or raw[:4] not in _MAGICS:
            raise ValueError("This is not an Xbox 360 save.")
        self.raw = bytearray(raw)
        self.magic = bytes(raw[:4])
        self.header_size = struct.unpack_from(">I", raw, 0x340)[0]
        if self.header_size != _HEADER:
            raise ValueError("This kind of Xbox 360 save can't be opened.")
        self.content_type = struct.unpack_from(">I", raw, 0x344)[0]
        self.title_id = struct.unpack_from(">I", raw, 0x360)[0]
        desc = raw[0x379:0x379 + 0x24]
        if len(desc) < 0x24 or desc[0] != 0x24:
            raise ValueError("This Xbox 360 save could not be read.")
        self.separation = desc[2]
        self.file_table_blocks = struct.unpack_from("<H", desc, 3)[0]
        self.file_table_block = int.from_bytes(desc[5:8], "little")
        self.top_hash = bytes(desc[8:28])
        self.allocated = struct.unpack_from(">I", desc, 0x1C)[0]
        # Header pads to 0xA000, then two 0x1000 hash-table copies, then data.
        self.data_base = _align(self.header_size) + (_BLOCK * 2)
        self.files = self._read_files()

    def block_offset(self, block: int) -> int:
        return self.data_base + _backing_block(block) * _BLOCK

    def hash_table_offset(self) -> int:
        # The first hash table sits immediately before the data blocks.
        return _align(self.header_size)

    def read_block(self, block: int) -> bytes:
        start = self.block_offset(block)
        chunk = bytes(self.raw[start:start + _BLOCK])
        if len(chunk) < _BLOCK:
            chunk += bytes(_BLOCK - len(chunk))
        return chunk

    def _read_files(self) -> list[dict[str, Any]]:
        table = b"".join(self.read_block(self.file_table_block + index) for index in range(max(1, self.file_table_blocks)))
        rows = []
        for offset in range(0, len(table), 0x40):
            entry = table[offset:offset + 0x40]
            if len(entry) < 0x40 or entry[0] == 0:
                break
            name = entry[:0x28].split(b"\0", 1)[0].decode("ascii", errors="replace")
            flags = entry[0x28]
            blocks = int.from_bytes(entry[0x29:0x2C], "little")
            start = int.from_bytes(entry[0x2F:0x32], "little")
            size = struct.unpack_from(">I", entry, 0x34)[0]
            rows.append({
                "name": name,
                "directory": bool(flags & 0x02) or bool(flags & 0x01 and not size),
                "blocks": blocks,
                "start": start,
                "size": size,
                "entry": offset,
            })
        return rows

    def payload_file(self) -> dict[str, Any]:
        files = [row for row in self.files if not row["directory"] and row["size"]]
        if not files:
            raise ValueError("There is no save inside this Xbox 360 file.")
        named = [row for row in files if row["name"].lower().endswith((".sav", ".bin", ".dat"))]
        return (named or files)[0]

    def extract(self, row: dict[str, Any] | None = None) -> bytes:
        row = row or self.payload_file()
        data = bytearray()
        block = row["start"]
        remaining = row["size"]
        for _ in range(row["blocks"]):
            chunk = self.read_block(block)
            take = min(_BLOCK, remaining)
            data.extend(chunk[:take])
            remaining -= take
            block += 1
        if len(data) != row["size"]:
            raise ValueError("This Xbox 360 save is incomplete.")
        return bytes(data)

    def verify_hashes(self) -> None:
        table = self.raw[self.hash_table_offset():self.hash_table_offset() + _BLOCK]
        if _sha1(bytes(table)) != self.top_hash:
            raise ValueError("This Xbox 360 save is damaged.")
        for block in range(self.allocated):
            entry = table[block * _HASH:(block + 1) * _HASH]
            if len(entry) < 20:
                break
            if entry[:20] != _sha1(self.read_block(block)):
                raise ValueError("This Xbox 360 save is damaged.")

    def replace_payload(self, payload: bytes) -> None:
        row = self.payload_file()
        needed = max(1, (len(payload) + _BLOCK - 1) // _BLOCK)
        if needed > row["blocks"]:
            self._grow(row, needed)
            row = self.payload_file()
        block = row["start"]
        padded = payload + bytes(needed * _BLOCK - len(payload))
        for index in range(needed):
            start = self.block_offset(block + index)
            end = start + _BLOCK
            if end > len(self.raw):
                self.raw.extend(bytes(end - len(self.raw)))
            self.raw[start:end] = padded[index * _BLOCK:(index + 1) * _BLOCK]
        self._write_entry(row, len(payload), needed)
        self._rehash()

    def _write_entry(self, row: dict[str, Any], size: int, blocks: int) -> None:
        table_off = self.block_offset(self.file_table_block) + row["entry"]
        packed = blocks.to_bytes(3, "little")
        self.raw[table_off + 0x29:table_off + 0x2C] = packed
        self.raw[table_off + 0x2C:table_off + 0x2F] = packed
        struct.pack_into(">I", self.raw, table_off + 0x34, size)

    def _grow(self, row: dict[str, Any], needed: int) -> None:
        extra = needed - row["blocks"]
        last = row["start"] + row["blocks"]
        insert_at = self.block_offset(last)
        self.raw[insert_at:insert_at] = bytes(extra * _BLOCK)
        self.allocated += extra
        struct.pack_into(">I", self.raw, 0x379 + 0x1C, self.allocated)

    def _rehash(self) -> None:
        table = bytearray(self.raw[self.hash_table_offset():self.hash_table_offset() + _BLOCK])
        if len(table) < _BLOCK:
            table.extend(bytes(_BLOCK - len(table)))
        for block in range(self.allocated):
            digest = _sha1(self.read_block(block))
            start = block * _HASH
            status = table[start + 20] if start + 20 < len(table) else 0x80
            table[start:start + 20] = digest
            table[start + 20] = status or 0x80
        self.raw[self.hash_table_offset():self.hash_table_offset() + _BLOCK] = table
        self.top_hash = _sha1(bytes(table))
        self.raw[0x379 + 8:0x379 + 28] = self.top_hash
        self.refresh_header_hash()

    def header_digest(self) -> bytes:
        return _sha1(bytes(self.raw[0x344:self.hash_table_offset()]))

    def refresh_header_hash(self) -> None:
        self.raw[0x32C:0x340] = self.header_digest()

    def _swap_qwords(self, data: bytes) -> bytes:
        out = bytearray()
        for index in range(0, len(data), 8):
            out.extend(data[index:index + 8][::-1])
        return bytes(out)

    def public_key(self) -> tuple[int, int] | None:
        if self.magic != b"CON ":
            return None
        exponent = int.from_bytes(self.raw[0x28:0x2C], "big")
        modulus = int.from_bytes(self._swap_qwords(bytes(self.raw[0x2C:0xAC])), "little")
        if exponent <= 1 or modulus <= 1:
            return None
        return exponent, modulus

    def signature(self) -> bytes:
        return bytes(self.raw[0x1AC:0x22C])

    def verify_signature(self) -> bool:
        key = self.public_key()
        if key is None:
            return False
        exponent, modulus = key
        decoded = pow(int.from_bytes(self.signature(), "little"), exponent, modulus).to_bytes(0x80, "big")
        digest = _sha1(bytes(self.raw[0x22C:0x344]))
        return decoded.startswith(b"\x00\x01") and digest in decoded and self.header_digest() == bytes(self.raw[0x32C:0x340])

    def resign(self, private_exponent: int, modulus: int | None = None) -> None:
        key = self.public_key()
        if self.magic != b"CON " or key is None:
            raise ValueError("This kind of Xbox 360 save can't be signed.")
        exponent, package_modulus = key
        modulus = package_modulus if modulus is None else modulus
        if modulus != package_modulus:
            raise ValueError("The console key doesn't match this save.")
        self.refresh_header_hash()
        digest = _sha1(bytes(self.raw[0x22C:0x344]))
        prefix = bytes.fromhex("3021300906052b0e03021a05000414")
        body = b"\x00\x01" + b"\xff" * (0x80 - 3 - len(prefix) - len(digest)) + b"\x00" + prefix + digest
        signature = pow(int.from_bytes(body, "big"), private_exponent, modulus).to_bytes(0x80, "little")
        self.raw[0x1AC:0x22C] = signature
        if not self.verify_signature():
            raise ValueError("The signed Xbox 360 save did not pass its check.")

    def bytes(self) -> bytes:
        return bytes(self.raw)


def describe(path: str | Path) -> dict[str, Any] | None:
    target = Path(path)
    if not looks_like(target):
        return None
    package = StfsPackage(target.read_bytes())
    try:
        package.verify_hashes()
        hashes_ok = True
    except ValueError:
        hashes_ok = False
    payload = package.payload_file()
    game = _TITLE_GAMES.get(package.title_id, "")
    return {
        "kind": "xbox360-stfs",
        "magic": package.magic.decode("ascii").strip(),
        "titleId": f"{package.title_id:08X}",
        "game": game,
        "games": [game] if game else [],
        "file": payload["name"],
        "size": payload["size"],
        "hashesOk": hashes_ok,
        "signed": package.verify_signature() if package.magic == b"CON " else False,
        "source": str(target),
    }


def _key_candidates(source: Path) -> list[Path]:
    names = ("kv.bin", "KV.bin", "stfs.key", "xbox360.key")
    roots = [source.parent, source.parent.parent, Path(__file__).resolve().parents[1]]
    found = []
    for root in roots:
        for name in names:
            path = root / name
            if path.is_file():
                found.append(path)
    return found


def _swap_qwords(data: bytes) -> bytes:
    out = bytearray()
    for index in range(0, len(data), 8):
        out.extend(data[index:index + 8][::-1])
    return bytes(out)


def _load_private_key(path: Path) -> tuple[int, int] | None:
    raw = path.read_bytes()
    if len(raw) == 0x80:
        return int.from_bytes(raw, "big"), 0
    adder = 0x10 if len(raw) == 0x4000 else 0
    if len(raw) >= adder + 0x298 + 0x100:
        n = int.from_bytes(_swap_qwords(raw[adder + 0x298:adder + 0x318]), "big")
        p = int.from_bytes(_swap_qwords(raw[adder + 0x318:adder + 0x358]), "big")
        q = int.from_bytes(_swap_qwords(raw[adder + 0x358:adder + 0x398]), "big")
        if p > 1 and q > 1 and n == p * q:
            phi = (p - 1) * (q - 1)
            return pow(0x10001, -1, phi), n
    return None


def prepare(path: str | Path) -> dict[str, Any]:
    source = Path(path).resolve(strict=True)
    info = describe(source)
    if info is None:
        raise ValueError("Choose an Xbox 360 save.")
    package = StfsPackage(source.read_bytes())
    package.verify_hashes()
    payload = package.extract()
    EXPORTS.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix=f"stfs-{source.stem}-", dir=EXPORTS))
    inner = folder / (package.payload_file()["name"] or "SaveGame.sav")
    inner.write_bytes(payload)
    marker = {
        "kind": "stfs",
        "source": str(source),
        "sourceSha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "package": str(source),
        "save": inner.name,
        "magic": info["magic"],
        "titleId": info["titleId"],
        "game": info["game"],
    }
    (folder / "studio-stfs.json").write_text(json.dumps(marker, indent=2), encoding="utf-8")
    game = info["game"]
    if not game:
        from engines.registry import get_engine

        opened = [name for name in ("bl1", "bl2", "tps", "aodk", "bl3", "ttwl") if get_engine(name).inspect(inner).ok]
        game = opened[0] if len(opened) == 1 else ""
    return {
        "ok": True,
        "path": str(inner),
        "game": game,
        "label": source.stem,
        "kind": "character",
        "platform": "xbox360",
        "titleId": info["titleId"],
        "source": str(source),
    }


def package_marker(path: str | Path) -> dict[str, Any] | None:
    target = Path(path)
    for folder in (target.parent, target.parent.parent):
        marker = folder / "studio-stfs.json"
        if marker.is_file():
            try:
                data = json.loads(marker.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return None
            if data.get("kind") == "stfs":
                return data
    return None


def write_back(edited: str | Path, marker: dict[str, Any] | None = None) -> dict[str, Any]:
    edited_path = Path(edited).resolve()
    marker = marker or package_marker(edited_path)
    if not marker:
        raise ValueError("This is not an Xbox 360 save.")
    source = Path(marker["source"])
    before = hashlib.sha256(source.read_bytes()).hexdigest() if source.is_file() else ""
    if marker.get("sourceSha256") and before and before != marker["sourceSha256"]:
        raise ValueError("The original Xbox 360 save changed. Open it again before you save.")
    package = StfsPackage(source.read_bytes())
    if package.magic != b"CON ":
        raise ValueError("This kind of Xbox 360 save can't be put back together here. Use Export edited save instead.")
    package.replace_payload(edited_path.read_bytes())
    package.refresh_header_hash()
    resigned = False
    for key_path in _key_candidates(source):
        loaded = _load_private_key(key_path)
        if not loaded:
            continue
        private, modulus = loaded
        try:
            package.resign(private, modulus or None)
            resigned = True
            break
        except ValueError:
            continue
    package.verify_hashes()
    EXPORTS.mkdir(parents=True, exist_ok=True)
    out_dir = Path(tempfile.mkdtemp(prefix=f"stfs-write-{source.stem}-", dir=EXPORTS))
    written = out_dir / source.name
    written.write_bytes(package.bytes())
    if source.is_file() and hashlib.sha256(source.read_bytes()).hexdigest() != before:
        raise ValueError("The original Xbox 360 save changed while the new copy was being written. Try again.")
    return {
        "ok": True,
        "package": str(written),
        "signed": resigned or package.verify_signature(),
        "kind": "stfs",
    }
