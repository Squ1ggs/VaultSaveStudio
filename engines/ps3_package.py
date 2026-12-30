"""Open and rewrite PlayStation 3 Borderlands save packages.

A package is PARAM.PFD, PARAM.SFO, and the save files in one folder or zip.
Studio decrypts a working copy, leaves the original package untouched, and
writes an edited save into a new package copy with an updated PARAM.PFD.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import shutil
import struct
import tempfile
import zipfile
from pathlib import Path
from typing import Any

from config import EXPORTS

# Public savedata portability constants used to read and update PARAM.PFD.
_SYSCON = bytes.fromhex("D413B89663E1FE9F75143D3BB4565274")
_KEYGEN = bytes.fromhex("6B1ACEA246B745FD8F93763B920594CD53483B82")
_SFO_HASH = bytes.fromhex("0C08000E090504040D010F000406020209060D03")

_TITLE = re.compile(r"\b([A-Z]{4}\d{5})\b")
_SAVE_NAME = re.compile(r"^SAVE[0-9A-F]+\.SAV$", re.I)

# Title id -> game. Secure file ids are the published Borderlands savedata ids.
_TITLES: dict[str, str] = {}
_SECURE: dict[str, bytes] = {}


def _register(game: str, titles: str, secure_hex: str, profile_hex: str = "") -> None:
    secure = bytes.fromhex(secure_hex)
    profile = bytes.fromhex(profile_hex) if profile_hex else b""
    for title in titles.split("/"):
        _TITLES[title] = game
        _SECURE[title] = secure
        if profile:
            _SECURE[title + "-PROFILE"] = profile


_register(
    "bl1",
    "BLUS30386/NPUB30413/BLES00697/BLES00698/NPEB00458/BLKS20145/BLJM60279/BLAS50267/BLJS10170/NPUB90081",
    "0A0B01070D06010C09050206090C0A01",
)
_register(
    "bl2",
    "BLUS30982/NPUB30898/BLES01680/BLES01684/BLES01965/NPEB01144/BLJS10190/BLAS50509/BLJS10251/BLES01813",
    "02010508040102010508030A0F070C0D",
    "0A0B01070D06010C09050206090C0A01",
)
_register(
    "tps",
    "BLUS31445/NPUB31519/BLES02997/NPEB02061/BLES02058/NPJB00645/BLJS10281",
    "02010508040102010508030A0F070C0D",
    "0A0B01070D06010C09050206090C0A01",
)


def title_game(title_id: str) -> str:
    return _TITLES.get((title_id or "").upper(), "")


def looks_like_save_name(name: str) -> bool:
    return bool(_SAVE_NAME.match(Path(name).name))


def _rd64(buf: bytes, off: int) -> int:
    return struct.unpack_from(">Q", buf, off)[0]


def _wr64(buf: bytearray, off: int, value: int) -> None:
    struct.pack_into(">Q", buf, off, value)


def _hmac(key: bytes, data: bytes) -> bytes:
    return hmac.new(key, data, hashlib.sha1).digest()


def _aes_cbc(key: bytes, iv: bytes, data: bytes, encrypt: bool) -> bytes:
    from Crypto.Cipher import AES

    cipher = AES.new(key, AES.MODE_CBC, iv)
    return cipher.encrypt(data) if encrypt else cipher.decrypt(data)


def sfo_labels(data: bytes) -> dict[str, str]:
    if len(data) < 20 or data[:4] != b"\x00PSF":
        return {}
    keys, values, count = struct.unpack_from("<III", data, 8)
    if not (20 + count * 16 <= keys <= values <= len(data)) or count > 512:
        return {}
    labels = {}
    for i in range(count):
        name, fmt, length, capacity, offset = struct.unpack_from("<HHIII", data, 20 + i * 16)
        end = data.find(b"\0", keys + name, min(values, keys + name + 65))
        if end < 0 or fmt != 0x0204 or not 0 < length <= min(capacity, 1024):
            continue
        key = data[keys + name : end].decode("ascii", "replace")
        start = values + offset
        if start + length > len(data):
            continue
        value = data[start : start + length].split(b"\0", 1)[0].decode("utf-8", "replace").strip()
        if value:
            labels[key] = value[:128]
    return labels


def title_id_from(text: str, labels: dict[str, str] | None = None) -> str:
    labels = labels or {}
    for key in ("TITLE_ID", "SAVEDATA_DIRECTORY"):
        match = _TITLE.search((labels.get(key) or "").upper())
        if match:
            return match.group(1)
    match = _TITLE.search((text or "").upper())
    return match.group(1) if match else ""


class Pfd:
    def __init__(self, data: bytes):
        if len(data) < 0x8000 or data[4:8] != b"PFDB":
            raise ValueError("This is not a complete PlayStation 3 save.")
        self.data = bytearray(data)
        self.version = _rd64(self.data, 8)
        if self.version not in (3, 4):
            raise ValueError("This kind of PlayStation 3 save can't be opened.")
        self.capacity = _rd64(self.data, 96)
        self.reserved = _rd64(self.data, 104)
        self.used = _rd64(self.data, 112)
        if not (1 <= self.capacity <= 4096 and self.used <= self.reserved <= 8192):
            raise ValueError("This PlayStation 3 save could not be read.")
        self.header_size = 24 + self.capacity * 8
        self.entry_off = 96 + self.header_size
        self.sig_off = self.entry_off + self.reserved * 272
        if self.sig_off + self.capacity * 20 > len(self.data):
            raise ValueError("This PlayStation 3 save is incomplete.")
        signature = _aes_cbc(_SYSCON, bytes(self.data[16:32]), bytes(self.data[32:96]), False)
        stored = signature[40:60]
        self.hash_key = _hmac(_KEYGEN, stored) if self.version == 4 else stored

    def entries(self) -> list[dict[str, Any]]:
        rows = []
        for index in range(self.used):
            entry = self._entry(index)
            name = bytes(entry[8:73]).split(b"\0", 1)[0].decode("ascii", "replace")
            rows.append({"index": index, "name": name, "size": _rd64(entry, 264)})
        return rows

    def find(self, name: str) -> int | None:
        want = name.casefold()
        for row in self.entries():
            if row["name"].casefold() == want:
                return row["index"]
        return None

    def _entry(self, index: int) -> memoryview:
        start = self.entry_off + index * 272
        return memoryview(self.data)[start : start + 272]

    def _bucket(self, name: str) -> int:
        value = 0
        for byte in name.encode("ascii", "replace"):
            value = (value * 31 + byte) & 0xFFFFFFFFFFFFFFFF
        return value % self.capacity

    def file_hash_key(self, name: str, title_id: str, profile: bool = False) -> bytes:
        if name.casefold() == "param.sfo":
            return _SFO_HASH
        key_name = title_id + ("-PROFILE" if profile else "")
        secure = _SECURE.get(key_name) or _SECURE.get(title_id)
        if not secure:
            raise ValueError("Studio can't open PlayStation 3 saves from this game.")
        out = bytearray(20)
        cursor = 0
        for index in range(20):
            if index == 1:
                out[index] = 11
            elif index == 2:
                out[index] = 15
            elif index == 5:
                out[index] = 14
            elif index == 8:
                out[index] = 10
            else:
                out[index] = secure[cursor]
                cursor += 1
        return bytes(out)

    def decrypt_file(self, name: str, blob: bytes, title_id: str, profile: bool = False) -> bytes:
        index = self.find(name)
        if index is None:
            raise ValueError(f"This PlayStation 3 save is missing information about {name}.")
        entry = self._entry(index)
        size = _rd64(entry, 264)
        aligned = (size + 15) & ~15
        if len(blob) < aligned:
            raise ValueError(f"{name} in this PlayStation 3 save is incomplete.")
        key = self._unwrap(entry, self.file_hash_key(name, title_id, profile))
        plain = _file_crypt(blob[:aligned], key, False)
        return plain[:size]

    def encrypt_file(self, name: str, plain: bytes, title_id: str, profile: bool = False) -> bytes:
        index = self.find(name)
        if index is None:
            raise ValueError(f"This PlayStation 3 save is missing information about {name}.")
        entry = self._entry(index)
        hash_key = self.file_hash_key(name, title_id, profile)
        key = self._unwrap(entry, hash_key)
        aligned = (len(plain) + 15) & ~15
        padded = plain + bytes(aligned - len(plain))
        packed = _file_crypt(padded, key, True)
        start = self.entry_off + index * 272
        _wr64(self.data, start + 264, len(plain))
        self.data[start + 144 : start + 164] = _hmac(hash_key, packed)
        self.resign()
        return packed

    def protect_plain(self, name: str, plain: bytes, title_id: str, profile: bool = False) -> None:
        index = self.find(name)
        if index is None:
            return
        hash_key = self.file_hash_key(name, title_id, profile)
        start = self.entry_off + index * 272
        _wr64(self.data, start + 264, len(plain))
        self.data[start + 144 : start + 164] = _hmac(hash_key, plain)
        self.resign()

    def _unwrap(self, entry: memoryview, hash_key: bytes) -> bytes:
        wrapped = _aes_cbc(_SYSCON, hash_key[:16], bytes(entry[80:144]), False)
        return wrapped[:16]

    def resign(self) -> None:
        empty = _hmac(self.hash_key, b"")
        for bucket in range(self.capacity):
            head = _rd64(self.data, 120 + bucket * 8)
            slot = self.sig_off + bucket * 20
            if head >= self.reserved:
                self.data[slot : slot + 20] = empty
                continue
            digest = hmac.new(self.hash_key, digestmod=hashlib.sha1)
            cursor = head
            steps = 0
            while cursor < self.reserved and steps <= self.reserved:
                entry = self._entry(cursor)
                digest.update(entry[8:73])
                digest.update(entry[80:272])
                cursor = _rd64(entry, 0)
                steps += 1
            self.data[slot : slot + 20] = digest.digest()
        signature = bytearray(_aes_cbc(_SYSCON, bytes(self.data[16:32]), bytes(self.data[32:96]), False))
        signature[0:20] = _hmac(self.hash_key, bytes(self.data[self.sig_off : self.sig_off + self.capacity * 20]))
        signature[20:40] = _hmac(self.hash_key, bytes(self.data[96 : 96 + self.header_size]))
        self.data[32:96] = _aes_cbc(_SYSCON, bytes(self.data[16:32]), bytes(signature), True)

    def bytes(self) -> bytes:
        return bytes(self.data)


def _file_crypt(data: bytes, key: bytes, encrypt: bool) -> bytes:
    from Crypto.Cipher import AES

    aes = AES.new(key, AES.MODE_ECB)
    out = bytearray(len(data))
    for index in range(len(data) // 16):
        counter = bytearray(16)
        struct.pack_into(">Q", counter, 0, index)
        stream = aes.encrypt(bytes(counter))
        block = data[index * 16 : (index + 1) * 16]
        if encrypt:
            mixed = bytes(a ^ b for a, b in zip(block, stream))
            out[index * 16 : (index + 1) * 16] = aes.encrypt(mixed)
        else:
            plain = aes.decrypt(block)
            out[index * 16 : (index + 1) * 16] = bytes(a ^ b for a, b in zip(plain, stream))
    return bytes(out)


def _willow(raw: bytes) -> bool:
    return len(raw) >= 25 and hashlib.sha1(raw[20:]).digest() == raw[:20]


def _plain_payload(raw: bytes) -> bool:
    return raw[:3] in (b"WSG", b"PSG") or _willow(raw)


def package_root(path: str | Path) -> Path | None:
    target = Path(path)
    if target.is_file() and target.name.upper() in {"PARAM.PFD", "PARAM.SFO"}:
        target = target.parent
    elif target.is_file() and looks_like_save_name(target.name) and (target.parent / "PARAM.PFD").is_file():
        target = target.parent
    if target.is_dir() and (target / "PARAM.PFD").is_file() and (target / "PARAM.SFO").is_file():
        return target
    return None


def is_ps3_zip(path: str | Path) -> bool:
    target = Path(path)
    if not target.is_file() or target.suffix.lower() != ".zip":
        return False
    try:
        with zipfile.ZipFile(target) as archive:
            names = [Path(name).name.upper() for name in archive.namelist()]
    except (OSError, zipfile.BadZipFile):
        return False
    return "PARAM.PFD" in names and "PARAM.SFO" in names


def describe(path: str | Path) -> dict[str, Any] | None:
    target = Path(path)
    if is_ps3_zip(target):
        with zipfile.ZipFile(target) as archive:
            sfo_name = next(name for name in archive.namelist() if Path(name).name.upper() == "PARAM.SFO")
            labels = sfo_labels(archive.read(sfo_name))
            saves = [Path(name).name for name in archive.namelist() if Path(name).suffix.lower() == ".sav"]
        title = title_id_from(target.name + " " + labels.get("SAVEDATA_DIRECTORY", ""), labels)
        return {
            "kind": "ps3-package",
            "titleId": title,
            "game": title_game(title),
            "labels": labels,
            "saves": saves,
            "source": str(target),
        }
    root = package_root(target)
    if root is None:
        return None
    labels = sfo_labels((root / "PARAM.SFO").read_bytes())
    title = title_id_from(root.name + " " + labels.get("SAVEDATA_DIRECTORY", ""), labels)
    saves = [item.name for item in root.glob("*.sav")] + [item.name for item in root.glob("*.SAV")]
    return {
        "kind": "ps3-package",
        "titleId": title,
        "game": title_game(title),
        "labels": labels,
        "saves": sorted(set(saves)),
        "source": str(root),
    }


def _safe_extract(archive: zipfile.ZipFile, dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    root = dest.resolve()
    for info in archive.infolist():
        name = info.filename.replace("\\", "/")
        if name.endswith("/") or name.startswith("/") or ".." in Path(name).parts:
            continue
        out = (dest / name).resolve()
        if root not in out.parents and out != root:
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(archive.read(info))


def _package_dir(root: Path) -> Path:
    if (root / "PARAM.PFD").is_file():
        return root
    matches = [path.parent for path in root.rglob("PARAM.PFD")]
    if len(matches) != 1:
        raise ValueError("This is not a complete PlayStation 3 save. Choose the whole folder or zip.")
    return matches[0]


def _inner_save(folder: Path) -> Path:
    saves = [path for path in folder.iterdir() if path.is_file() and path.suffix.lower() == ".sav"]
    if not saves:
        raise ValueError("There is no save file in this PlayStation 3 save.")
    saves.sort(key=lambda path: (path.name.upper() == "PARAM.SFO", path.name))
    return saves[0]


def prepare(path: str | Path) -> dict[str, Any]:
    target = Path(path).resolve()
    info = describe(target)
    if info is None and target.is_file() and looks_like_save_name(target.name):
        info = describe(target.parent)
        target = target.parent
    if info is None:
        raise ValueError("Choose a PlayStation 3 save.")
    source = Path(info["source"])
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest() if source.is_file() else ""
    EXPORTS.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=f"ps3-{source.stem}-", dir=EXPORTS))
    if source.is_file():
        with zipfile.ZipFile(source) as archive:
            _safe_extract(archive, work / "package")
        folder = _package_dir(work / "package")
    else:
        folder = work / "package" / source.name
        shutil.copytree(source, folder)
    save = _inner_save(folder)
    raw = save.read_bytes()
    encrypted = not _plain_payload(raw)
    title = info["titleId"]
    profile = "PROFILE" in folder.name.upper() or save.name.upper() == "PAYLOAD"
    if encrypted:
        pfd = Pfd((folder / "PARAM.PFD").read_bytes())
        raw = pfd.decrypt_file(save.name, raw, title, profile)
        if not _plain_payload(raw):
            raise ValueError("This PlayStation 3 save was unlocked, but what's inside could not be read.")
        save.write_bytes(raw)
    sidecar = {
        "kind": "ps3",
        "source": str(source),
        "sourceSha256": source_hash,
        "package": str(folder),
        "save": save.name,
        "encrypted": encrypted,
        "titleId": title,
        "game": info["game"],
        "profile": profile,
    }
    (save.parent / "studio-ps3.json").write_text(json.dumps(sidecar, indent=2), encoding="utf-8")
    if source.is_file() and hashlib.sha256(source.read_bytes()).hexdigest() != source_hash:
        raise ValueError("The PlayStation 3 save changed while it was being opened. Try again.")
    label = info["labels"].get("SUB_TITLE") or info["labels"].get("TITLE") or save.stem
    return {
        "ok": True,
        "path": str(save),
        "game": info["game"],
        "label": label,
        "kind": "profile" if profile else "character",
        "platform": "ps3",
        "titleId": title,
        "source": str(source),
    }


def package_marker(path: str | Path) -> dict[str, Any] | None:
    target = Path(path)
    for folder in (target.parent, target.parent.parent):
        marker = folder / "studio-ps3.json"
        if marker.is_file():
            try:
                data = json.loads(marker.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return None
            if data.get("kind") == "ps3":
                return data
    return None


def write_back(edited: str | Path, marker: dict[str, Any] | None = None) -> dict[str, Any]:
    edited_path = Path(edited).resolve()
    marker = marker or package_marker(edited_path)
    if not marker:
        raise ValueError("This is not a PlayStation 3 save.")
    source = Path(marker["source"])
    before = hashlib.sha256(source.read_bytes()).hexdigest() if source.is_file() else ""
    if marker.get("sourceSha256") and before and before != marker["sourceSha256"]:
        raise ValueError("The original PlayStation 3 save changed. Open it again before you save.")
    payload = edited_path.read_bytes()
    EXPORTS.mkdir(parents=True, exist_ok=True)
    out_dir = Path(tempfile.mkdtemp(prefix=f"ps3-write-{source.stem}-", dir=EXPORTS))
    package = out_dir / "package"
    shutil.copytree(marker["package"], package)
    save = package / marker["save"]
    pfd_path = package / "PARAM.PFD"
    pfd = Pfd(pfd_path.read_bytes())
    listed = pfd.find(marker["save"]) is not None
    if marker.get("encrypted"):
        packed = pfd.encrypt_file(marker["save"], payload, marker.get("titleId") or "", bool(marker.get("profile")))
        save.write_bytes(packed)
        pfd_path.write_bytes(pfd.bytes())
    else:
        save.write_bytes(payload)
        if listed and marker["save"].upper() != "PARAM.SFO":
            pfd.protect_plain(marker["save"], payload, marker.get("titleId") or "", bool(marker.get("profile")))
            pfd_path.write_bytes(pfd.bytes())
    zip_path = out_dir / f"{source.stem}-studio.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for file in sorted(package.rglob("*")):
            if file.is_file() and file.name != "studio-ps3.json":
                archive.write(file, file.relative_to(package).as_posix())
    if source.is_file() and hashlib.sha256(source.read_bytes()).hexdigest() != before:
        raise ValueError("The original PlayStation 3 save changed while the new copy was being written. Try again.")
    # Confirm the new package opens to the edited payload.
    check = prepare(zip_path)
    if Path(check["path"]).read_bytes() != payload:
        raise ValueError("The new PlayStation 3 save did not pass its check, so it was not kept.")
    return {"ok": True, "package": str(zip_path), "folder": str(package), "source": str(source)}


def list_cards(game: str, folder: str | Path) -> list[dict[str, Any]]:
    root = Path(folder)
    if not root.is_dir():
        return []
    cards = []
    candidates = [root] if describe(root) else []
    candidates.extend(path for path in root.iterdir() if path.is_file() and path.suffix.lower() == ".zip")
    candidates.extend(path for path in root.iterdir() if path.is_dir() and describe(path))
    seen = set()
    for path in candidates:
        info = describe(path)
        if not info or info.get("game") != game:
            continue
        key = str(path.resolve())
        if key in seen:
            continue
        seen.add(key)
        label = info["labels"].get("SUB_TITLE") or info["labels"].get("TITLE") or path.stem
        cards.append({
            "game": game,
            "kind": "character",
            "path": str(path),
            "label": label,
            "detail": f"PlayStation 3 save · {info.get('titleId') or path.name}",
        })
    return cards
