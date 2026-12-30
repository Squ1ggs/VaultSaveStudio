"""Read-only gear search across discovered save folders.

Finds an item by name, type, part, character, or file without writing any save.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .registry import GAMES, get_engine

MAX_HITS = 200
MAX_FILES_PER_GAME = 200
_STEAMISH = re.compile(r"^\d{8,}$")


def _user_id_from_path(path: Path) -> str:
    for part in path.parts:
        if _STEAMISH.fullmatch(part):
            return part
    return ""


def _haystack(row: dict[str, Any], character: str, filename: str, bag: str) -> str:
    parts = []
    for part in row.get("parts") or []:
        if isinstance(part, dict):
            parts.append(str(part.get("name") or part.get("label") or part.get("id") or ""))
        else:
            parts.append(str(part))
    return " ".join(
        str(value or "")
        for value in (
            row.get("name"),
            row.get("label"),
            row.get("item_type"),
            row.get("type_name"),
            row.get("manufacturer"),
            row.get("rarity"),
            row.get("legendary"),
            row.get("code") or row.get("serial") or row.get("gear_text"),
            character,
            filename,
            bag,
            *parts,
        )
    ).casefold()


def _inspect(game: str, path: Path):
    engine = get_engine(game)
    if game == "bl4":
        return engine.inspect(path, user_id=_user_id_from_path(path))
    return engine.inspect(path)


def _configured_roots(game: str) -> list[Path]:
    engine = get_engine(game)
    roots = list(engine.discover_roots())
    try:
        from config import load_config

        extra = ((load_config() or {}).get("game_folders") or {}).get(game)
        if extra:
            path = Path(str(extra))
            if path.is_dir() and path not in roots:
                roots.append(path)
    except Exception:
        pass
    return roots


def _files_for_game(game: str, extra_folders: list[str] | None = None) -> list[Path]:
    engine = get_engine(game)
    found: list[Path] = []
    seen: set[str] = set()

    def add(path: Path) -> None:
        try:
            key = str(path.resolve()).casefold()
        except OSError:
            return
        if key in seen or not path.is_file():
            return
        seen.add(key)
        found.append(path)

    for root in _configured_roots(game):
        try:
            for card in engine.list_saves(root):
                add(Path(card.path))
        except Exception:
            continue
    for folder in extra_folders or []:
        path = Path(str(folder or "").strip())
        if not path.is_dir():
            continue
        try:
            for card in engine.list_saves(path):
                add(Path(card.path))
        except Exception:
            continue
    return found[:MAX_FILES_PER_GAME]


def search(query: str = "", *, game: str = "", extra_folders: list[str] | None = None) -> dict[str, Any]:
    needle = str(query or "").strip()
    if len(needle) < 2:
        return {"ok": False, "error": "Enter at least two characters to search saves.", "hits": [], "skipped": []}
    words = [word for word in needle.casefold().split() if word]
    wanted = str(game or "").strip().casefold()
    games = [wanted] if wanted else [engine.id for engine in GAMES]
    hits: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    scanned = 0

    for game_id in games:
        for path in _files_for_game(game_id, extra_folders):
            try:
                info = _inspect(game_id, path)
            except Exception as exc:
                skipped.append({"path": str(path), "reason": str(exc)})
                continue
            scanned += 1
            if not info.ok:
                skipped.append({"path": str(path), "reason": info.error or "Could not open save."})
                continue
            summary = info.summary if isinstance(info.summary, dict) else {}
            character = str(summary.get("name") or path.stem)
            for item in info.items or []:
                bag = str(item.get("bag") or "")
                text = _haystack(item, character, path.name, bag)
                if not all(word in text for word in words):
                    continue
                hits.append({
                    "game": game_id,
                    "character": character,
                    "file": path.name,
                    "path": str(path),
                    "bag": bag,
                    "name": item.get("name") or item.get("label") or "Item",
                    "level": item.get("level"),
                    "rarity": item.get("rarity"),
                    "item_type": item.get("item_type") or item.get("type_name"),
                    "manufacturer": item.get("manufacturer"),
                    "code": item.get("code") or item.get("serial") or item.get("gear_text") or "",
                    "parts": [
                        (part.get("name") if isinstance(part, dict) else str(part))
                        for part in (item.get("parts") or [])[:8]
                    ],
                })
                if len(hits) >= MAX_HITS:
                    return {
                        "ok": True,
                        "query": needle,
                        "game": wanted,
                        "scanned": scanned,
                        "hits": hits,
                        "skipped": skipped[:20],
                        "truncated": True,
                    }

    return {
        "ok": True,
        "query": needle,
        "game": wanted,
        "scanned": scanned,
        "hits": hits,
        "skipped": skipped[:20],
        "truncated": False,
    }
