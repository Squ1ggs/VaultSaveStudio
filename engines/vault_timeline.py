"""Vault Timeline — local append-only journal of Studio edits across sessions."""

from __future__ import annotations

import json
import os
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

from config import ROOT

STORE = ROOT / "vault_timeline.json"
PACK_VERSION = 1
MAX_ENTRIES = 400


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _empty() -> dict:
    return {"version": PACK_VERSION, "entries": []}


def _read() -> dict:
    try:
        data = json.loads(STORE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return _empty()
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        raise ValueError("Your timeline could not be read.")
    return data


def _write(data: dict) -> None:
    with tempfile.TemporaryDirectory(dir=STORE.parent) as folder:
        temp = Path(folder) / STORE.name
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temp, STORE)


def record(
    *,
    kind: str,
    game: str = "",
    summary: str = "",
    source: str = "",
    working: str = "",
    bookmark: str = "",
    details: dict | None = None,
) -> dict[str, Any]:
    entry = {
        "id": str(uuid.uuid4()),
        "at": _now(),
        "kind": str(kind or "event")[:64],
        "game": str(game or "").casefold()[:16],
        "summary": str(summary or "")[:240],
        "source": str(source or "")[:400],
        "working": str(working or "")[:400],
        "bookmark": str(bookmark or "")[:80],
        "details": details or {},
    }
    data = _read()
    data["entries"].insert(0, entry)
    data["entries"] = data["entries"][:MAX_ENTRIES]
    _write(data)
    return {"ok": True, "entry": entry}


def list_entries(*, game: str = "", limit: int = 80, bookmark: str = "") -> dict[str, Any]:
    game_f = str(game or "").casefold()
    bookmark_f = str(bookmark or "").casefold()
    rows = []
    for entry in _read()["entries"]:
        if game_f and entry.get("game") != game_f:
            continue
        if bookmark_f and str(entry.get("bookmark") or "").casefold() != bookmark_f:
            continue
        rows.append(entry)
        if len(rows) >= max(1, int(limit)):
            break
    return {"ok": True, "entries": rows, "root": str(STORE)}


def set_bookmark(entry_id: str, bookmark: str) -> dict[str, Any]:
    label = str(bookmark or "").strip()[:80]
    data = _read()
    for entry in data["entries"]:
        if entry.get("id") == entry_id:
            entry["bookmark"] = label
            _write(data)
            return {"ok": True, "entry": entry}
    raise ValueError("That timeline entry could not be found.")
