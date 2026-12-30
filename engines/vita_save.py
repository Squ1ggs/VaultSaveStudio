"""Identify PlayStation Vita Borderlands 2 saves.

The checked xcier Vita files are still encrypted. A decrypted Vita save is a
Willow payload and can open directly. Studio does not invent Vita keys.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any


def looks_encrypted(path: str | Path) -> bool:
    target = Path(path)
    if not target.is_file() or target.stat().st_size < 16:
        return False
    text = str(target).replace("\\", "/").casefold()
    if "psvita" not in text and "vita" not in text:
        return False
    head = target.read_bytes()[:8]
    if head[:3] in {b"WSG", b"PSG"} or head.startswith(b"GVAS") or head[:4] in {b"CON ", b"LIVE", b"PIRS"}:
        return False
    return True


def describe(path: str | Path) -> dict[str, Any] | None:
    target = Path(path)
    if not looks_encrypted(target):
        if "psvita" in str(target).replace("\\", "/").casefold() and target.is_file():
            head = target.read_bytes()[:4]
            if head[:3] in {b"WSG", b"PSG"}:
                return {
                    "kind": "vita-decrypted",
                    "game": "bl2",
                    "games": ["bl2"],
                    "source": str(target),
                }
        return None
    return {
        "kind": "vita-encrypted",
        "game": "bl2",
        "games": ["bl2"],
        "source": str(target),
        "encrypted": True,
    }


def blocked_message() -> str:
    return (
        "This PlayStation Vita save is locked. Unlock it with a Vita save tool first, then open it here."
    )
