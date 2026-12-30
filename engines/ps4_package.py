"""Detect sealed PlayStation 4 save packages and decrypted payloads.

Sealed packages are a PFS image plus a 96-byte sealed key. Studio opens a
sealed package only after a PC unseal reproduces a decrypted sibling save.
"""
from __future__ import annotations

import struct
import zipfile
from pathlib import Path
from typing import Any

_PFS_MAGIC = 0x01332A0B
_SD_KEY_OFF = 0x36C

# Handsome Collection shares CUSA01401 and CUSA01446 across Borderlands 2 and TPS.
_TITLES = {
    "CUSA10455": ["bl1"],
    "CUSA10468": ["bl1"],
    "CUSA01401": ["bl2", "tps"],
    "CUSA01446": ["bl2", "tps"],
    "CUSA07823": ["bl3"],
    "CUSA08025": ["bl3"],
    "CUSA30035": ["aodk"],
    "CUSA30036": ["aodk"],
    "CUSA23766": ["ttwl"],
    "CUSA23767": ["ttwl"],
}


def sealed_key(data: bytes) -> bool:
    return len(data) == 96 and data[:8] == b"pfsSKKey"


def pfs_image(data: bytes) -> bool:
    if len(data) < 0x400:
        return False
    magic = struct.unpack_from("<Q", data, 8)[0]
    return magic == _PFS_MAGIC


def sd_key_ver(data: bytes) -> int | None:
    if not pfs_image(data) or len(data) < _SD_KEY_OFF + 4:
        return None
    return struct.unpack_from("<I", data, _SD_KEY_OFF)[0]


def _title_from_name(name: str) -> str:
    upper = name.upper()
    for title in _TITLES:
        if title in upper:
            return title
    if upper.startswith("CUSA") and len(upper) >= 8:
        return upper[:8] if upper[4:8].isdigit() else ""
    return ""


def _games_for(title: str, member_names: list[str], path: Path) -> list[str]:
    games = list(_TITLES.get(title, []))
    blob = " ".join(member_names).upper() + " " + str(path).upper()
    if "BL2-SAVE" in blob:
        return ["bl2"]
    if "BLX-SAVE" in blob or "PRE-SEQUEL" in blob or "PRESEQUEL" in blob:
        return ["tps"]
    if "DRAGON KEEP" in blob or "AODK" in blob:
        return ["aodk"]
    if "WONDERLANDS" in blob:
        return ["ttwl"]
    if "BORDERLANDS 3" in blob:
        return ["bl3"]
    if "BORDERLANDS 1" in blob or "GOTY" in blob:
        return ["bl1"]
    return games


def _zip_members(path: Path) -> list[tuple[str, int, bytes]]:
    rows = []
    with zipfile.ZipFile(path) as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            head = archive.read(info)[:96] if info.file_size <= 96 else b""
            rows.append((info.filename, info.file_size, head if head else archive.open(info).read(0x400)))
    return rows


def describe(path: str | Path) -> dict[str, Any] | None:
    target = Path(path)
    members: list[tuple[str, int, bytes]] = []
    if target.is_file() and target.suffix.lower() == ".zip":
        try:
            members = _zip_members(target)
        except (OSError, zipfile.BadZipFile):
            return None
    elif target.is_file() and target.stat().st_size == 96 and sealed_key(target.read_bytes()):
        members = [(target.name, 96, target.read_bytes())]
        sibling = target.with_suffix("")
        if sibling.is_file():
            members.append((sibling.name, sibling.stat().st_size, sibling.read_bytes()[:0x400]))
    elif target.is_file() and target.stat().st_size >= 0x400:
        head = target.read_bytes()[:0x400]
        if pfs_image(head):
            members = [(target.name, target.stat().st_size, head)]
            key = Path(str(target) + ".bin")
            if key.is_file() and key.stat().st_size == 96:
                members.append((key.name, 96, key.read_bytes()))
    elif target.is_dir():
        for item in target.iterdir():
            if not item.is_file():
                continue
            size = item.stat().st_size
            if size == 96 or size >= 0x400:
                head = item.read_bytes()[: 96 if size == 96 else 0x400]
                members.append((item.name, size, head))
    else:
        return None

    keys = [name for name, size, head in members if size == 96 and sealed_key(head)]
    images = [name for name, size, head in members if size >= 0x400 and pfs_image(head)]
    if not keys or not images:
        return None
    title = _title_from_name(target.name) or _title_from_name(" ".join(name for name, _, _ in members))
    games = _games_for(title, [name for name, _, _ in members], target)
    image_head = next(head for name, size, head in members if name == images[0])
    key_head = next(head for name, size, head in members if name == keys[0])
    return {
        "kind": "ps4-sealed",
        "titleId": title,
        "games": games,
        "game": games[0] if len(games) == 1 else "",
        "images": images,
        "keys": keys,
        "keyset": struct.unpack_from("<H", key_head, 8)[0],
        "sdKeyVer": sd_key_ver(image_head),
        "source": str(target),
    }


def unseal_proof(sealed: str | Path, decrypted: str | Path) -> dict[str, Any]:
    """Try to prove a PC unseal by matching a decrypted sibling. Block when it cannot."""
    info = describe(sealed)
    sibling = Path(decrypted)
    if info is None:
        return {"ok": False, "sealed": True, "reason": "This is not a locked PlayStation 4 save."}
    if not sibling.is_file():
        return {
            "ok": False,
            "sealed": True,
            "reason": "This PlayStation 4 save is locked. Unlock it with a console save tool first.",
            **info,
        }
    # Revision 9 save images need a content key that is not available for a PC unseal.
    # Without that key the image cannot be opened and compared with the sibling.
    version = info.get("sdKeyVer")
    return {
        "ok": False,
        "sealed": True,
        "matched": False,
        "reason": (
            "This PlayStation 4 save is locked. Unlock it with a console save tool first."
        ),
        "sibling": str(sibling),
        "siblingBytes": sibling.stat().st_size,
        **info,
    }


def blocked_message(info: dict[str, Any] | None = None) -> str:
    return (
        "This PlayStation 4 save is locked. Unlock it with a console save tool first, "
        "then open the unlocked copy here."
    )
