"""Prepare PlayStation packages for the normal Studio open flow."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from engines import ps3_package, ps4_package, stfs_package, vita_save


def describe(path: str | Path) -> dict[str, Any] | None:
    return ps3_package.describe(path) or ps4_package.describe(path) or stfs_package.describe(path) or vita_save.describe(path)


def prepare(path: str | Path) -> dict[str, Any]:
    target = Path(path)
    ps3 = ps3_package.describe(target)
    if ps3 is None and target.is_file() and ps3_package.looks_like_save_name(target.name):
        ps3 = ps3_package.describe(target.parent)
    if ps3 is not None:
        return ps3_package.prepare(target if ps3_package.describe(target) else target.parent)
    sealed = ps4_package.describe(target)
    if sealed is not None:
        return {
            "ok": False,
            "sealed": True,
            "kind": "ps4-sealed",
            "game": sealed.get("game") or "",
            "games": sealed.get("games") or [],
            "error": ps4_package.blocked_message(sealed),
            "titleId": sealed.get("titleId") or "",
        }
    vita = vita_save.describe(target)
    if vita and vita.get("encrypted"):
        return {
            "ok": False,
            "sealed": True,
            "kind": "vita-encrypted",
            "game": "bl2",
            "games": ["bl2"],
            "error": vita_save.blocked_message(),
        }
    if stfs_package.looks_like(target):
        try:
            return stfs_package.prepare(target)
        except Exception as exc:
            return {"ok": False, "error": str(exc), "kind": "xbox360-stfs"}
    return {"ok": False, "passthrough": True}


def list_cards(game: str, folder: str | Path) -> list[dict[str, Any]]:
    cards = ps3_package.list_cards(game, folder)
    root = Path(folder)
    if not root.is_dir():
        return cards
    for path in list(root.glob("*.zip")) + list(root.glob("CUSA*")):
        info = ps4_package.describe(path)
        if not info:
            continue
        games = info.get("games") or []
        if game not in games:
            continue
        cards.append({
            "game": game,
            "kind": "character",
            "path": str(path),
            "label": path.stem,
            "detail": f"Locked PlayStation 4 save · {info.get('titleId') or path.name}",
        })
    return cards
