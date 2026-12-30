"""Named BL2/TPS/AODK cosmetics from bundled CustomizationDefinition catalogs."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from .willow_profile import ID_CUSTOMIZATION_BLOB, load_entries, save_entries

CATALOG_GAME = {"bl2": "bl2", "tps": "tps", "aodk": "aodk"}


@lru_cache(maxsize=4)
def catalog(game: str) -> dict[str, Any]:
    key = CATALOG_GAME.get(str(game or "").casefold())
    if not key:
        return {"entries": []}
    path = Path(__file__).resolve().parent / "data" / f"{key}_cosmetics.json"
    if not path.is_file():
        return {"entries": []}
    return json.loads(path.read_text(encoding="utf-8"))


def _blob(path: Path) -> bytes:
    for entry in load_entries(path):
        if int(entry.get("id") or -1) == ID_CUSTOMIZATION_BLOB and entry.get("kind") == "blob":
            return bytes(entry.get("value") or b"")
    return b""


def _status(row: dict[str, Any], blob: bytes) -> str:
    if row.get("default") or row.get("index") is None:
        return "Default"
    index = int(row["index"])
    if 0 <= index < len(blob) and blob[index]:
        return "Unlocked"
    return "Locked"


def inspect_catalog(path: Path, game: str) -> dict[str, Any]:
    data = catalog(game)
    blob = _blob(path)
    owners = _index_owners(game)
    entries = []
    categories: dict[str, int] = {}
    unlocked = locked = defaults = 0
    for row in data.get("entries") or []:
        status = _status(row, blob)
        item = {**row, "status": status}
        if status=="Locked" and len(owners.get(row.get("index"),[]))>1:
            item["shared"]=True
        entries.append(item)
        category = str(item.get("category") or "Other")
        categories[category] = categories.get(category, 0) + 1
        if status == "Unlocked":
            unlocked += 1
        elif status == "Locked":
            locked += 1
        else:
            defaults += 1
    return {
        "entries": entries,
        "categories": [
            {"id": category, "label": category, "count": count}
            for category, count in sorted(categories.items())
        ],
        "unlocked": unlocked,
        "locked": locked,
        "defaults": defaults,
        "can_unlock": any(e.get("id")==ID_CUSTOMIZATION_BLOB and e.get("kind")=="blob" for e in load_entries(path)),
        "blob_bytes": len(blob),
    }


def _write_indexes(path: Path, indexes: list[int]) -> list[str]:
    if not indexes:
        return ["No new cosmetics to unlock"]
    entries = load_entries(path)
    target = next(
        (entry for entry in entries if int(entry.get("id") or -1) == ID_CUSTOMIZATION_BLOB and entry.get("kind") == "blob"),
        None,
    )
    if target is None:
        raise ValueError("This profile has no cosmetics to unlock yet.")
    blob = bytearray(target.get("value") or b"")
    need = max(indexes) + 1
    if len(blob) < need:
        blob.extend(b"\x00" * (need - len(blob)))
    changed = 0
    for index in indexes:
        if index < 0:
            raise ValueError("One of those cosmetics could not be found.")
        if not blob[index]:
            blob[index] = 1
            changed += 1
    if not changed:
        return ["Selected cosmetics are already unlocked"]
    target["value"] = bytes(blob)
    target["n"] = len(blob)
    save_entries(path, entries)
    return [f"Unlocked {changed} cosmetics"]


def _index_owners(game: str) -> dict[int, list[str]]:
    owners: dict[int, list[str]] = {}
    for row in catalog(game).get("entries") or []:
        if row.get("default") or row.get("index") is None:
            continue
        owners.setdefault(int(row["index"]), []).append(row["id"])
    return owners


def unlock_selected(path: Path, game: str, selection: Any) -> list[str]:
    if not isinstance(selection, list) or not selection or any(not isinstance(item, str) for item in selection):
        raise ValueError("Choose cosmetics from the list.")
    rows = {row["id"]: row for row in catalog(game).get("entries") or []}
    owners = _index_owners(game)
    indexes = []
    for item_id in selection:
        row = rows.get(item_id)
        if not row or row.get("default") or row.get("index") is None:
            raise ValueError("Choose cosmetics from the list.")
        index = int(row["index"])
        if len(owners.get(index) or []) > 1:
            raise ValueError("That cosmetic unlocks together with another one. Use Unlock all for it.")
        indexes.append(index)
    return _write_indexes(path, indexes)


def unlock_all_named(path: Path, game: str) -> list[str]:
    indexes = [
        int(row["index"])
        for row in catalog(game).get("entries") or []
        if not row.get("default") and row.get("index") is not None
    ]
    if not indexes:
        from .willow_profile import apply_profile_actions

        return apply_profile_actions(path, {"unlock_all_customizations": True})
    return _write_indexes(path, indexes)
