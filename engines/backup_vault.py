"""Backup Vault — multi-generation timestamped install backups with restore/compare.

Restores stage onto a Studio working copy as one undoable history step.
Does not silently overwrite the live save; Install remains a separate action.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

from config import BACKUPS, ROOT
from .common import ensure_dir, sha256_file

INDEX = BACKUPS / "vault_index.json"
MAX_GENERATIONS = 12
PACK_VERSION = 1


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _empty() -> dict:
    return {"version": PACK_VERSION, "entries": []}


def _read() -> dict:
    ensure_dir(BACKUPS)
    try:
        data = json.loads(INDEX.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return _empty()
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        raise ValueError("The backup list is damaged and could not be read.")
    return data


def _write(data: dict) -> None:
    ensure_dir(BACKUPS)
    with tempfile.TemporaryDirectory(dir=BACKUPS) as folder:
        temp = Path(folder) / INDEX.name
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temp, INDEX)


def _source_key(game: str, source: str | Path) -> str:
    return f"{str(game).casefold()}::{str(Path(source).resolve()).casefold()}"


def register(
    *,
    game: str,
    source: str | Path,
    backup_dir: str | Path,
    label: str = "",
    reason: str = "install",
) -> dict[str, Any]:
    """Record a backup folder created by install_replace / backup_tree."""
    src = Path(source).resolve()
    folder = Path(backup_dir).resolve()
    saved = folder / src.name
    if not saved.is_file():
        # Some backups nest oddly; take first file.
        files = [p for p in folder.rglob("*") if p.is_file()]
        if not files:
            raise ValueError("That backup folder has no save file in it.")
        saved = files[0]
    digest = sha256_file(saved)
    entry = {
        "id": str(uuid.uuid4()),
        "game": str(game).casefold(),
        "source": str(src),
        "sourceKey": _source_key(game, src),
        "filename": saved.name,
        "path": str(saved),
        "folder": str(folder),
        "sha256": digest,
        "size": saved.stat().st_size,
        "createdAt": _now(),
        "label": (label or f"{game.upper()} · {src.stem}").strip()[:120],
        "reason": reason,
    }
    data = _read()
    data["entries"].insert(0, entry)
    data["entries"] = _prune(data["entries"], entry["sourceKey"])
    _write(data)
    return {"ok": True, "entry": entry}


def _prune(entries: list[dict], source_key: str) -> list[dict]:
    kept: list[dict] = []
    per_source = 0
    for entry in entries:
        if entry.get("sourceKey") == source_key:
            if per_source >= MAX_GENERATIONS:
                # Drop older generation file if still under Backups/
                try:
                    path = Path(entry.get("path") or "")
                    folder = Path(entry.get("folder") or "")
                    if path.is_file() and BACKUPS.resolve() in path.resolve().parents:
                        path.unlink(missing_ok=True)
                    if folder.is_dir() and BACKUPS.resolve() in folder.resolve().parents:
                        shutil.rmtree(folder, ignore_errors=True)
                except OSError:
                    pass
                continue
            per_source += 1
        kept.append(entry)
    return kept


def list_entries(*, game: str = "", source: str = "", limit: int = 50) -> dict[str, Any]:
    data = _read()
    game_f = str(game or "").casefold()
    source_f = str(Path(source).resolve()).casefold() if source else ""
    rows = []
    for entry in data["entries"]:
        if game_f and entry.get("game") != game_f:
            continue
        if source_f and str(entry.get("source") or "").casefold() != source_f:
            continue
        path = Path(entry.get("path") or "")
        rows.append({
            **entry,
            "exists": path.is_file(),
        })
        if len(rows) >= max(1, int(limit)):
            break
    return {
        "ok": True,
        "entries": rows,
        "maxGenerations": MAX_GENERATIONS,
        "root": str(BACKUPS),
    }


def get_entry(entry_id: str) -> dict[str, Any]:
    data = _read()
    for entry in data["entries"]:
        if entry.get("id") == entry_id:
            path = Path(entry.get("path") or "")
            if not path.is_file():
                raise ValueError("That backup file is missing.")
            return entry
    raise ValueError("That backup could not be found.")


def compare(entry_id: str, current: str | Path) -> dict[str, Any]:
    entry = get_entry(entry_id)
    cur = Path(current).resolve(strict=True)
    bak = Path(entry["path"]).resolve(strict=True)
    bak_hash = sha256_file(bak)
    cur_hash = sha256_file(cur)
    return {
        "ok": True,
        "entryId": entry_id,
        "same": bak_hash == cur_hash,
        "backup": {
            "path": str(bak),
            "sha256": bak_hash,
            "size": bak.stat().st_size,
            "createdAt": entry.get("createdAt"),
            "label": entry.get("label"),
        },
        "current": {
            "path": str(cur),
            "sha256": cur_hash,
            "size": cur.stat().st_size,
        },
        "sizeDelta": cur.stat().st_size - bak.stat().st_size,
        "summary": (
            "This backup is the same as your current save."
            if bak_hash == cur_hash
            else "This backup is different from your current save. Restore loads it so you can check it before you Install."
        ),
    }


def resolve_backup_path(entry_id: str) -> Path:
    entry = get_entry(entry_id)
    return Path(entry["path"]).resolve(strict=True)
