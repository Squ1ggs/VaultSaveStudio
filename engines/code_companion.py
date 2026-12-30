"""Code Companion — paste/build/export item codes without opening a character save.

Thin local scope only. Feeds Vault Shelf; never a second full editor.
"""

from __future__ import annotations

from typing import Any

from . import oak_items, vault_shelf

GAMES = {"bl3", "ttwl"}


def normalize_code(code: str, game: str) -> dict[str, Any]:
    game = str(game or "").casefold()
    if game not in GAMES:
        raise ValueError("The item code checker works with Borderlands 3 and Wonderlands.")
    raw = str(code or "").strip()
    if not raw:
        raise ValueError("Paste an item code.")
    try:
        validated = oak_items.validated_code(raw, game)
        display = oak_items.serial_to_code(validated, "WL" if game == "ttwl" else "BL3")
        level = None
        name = ""
        try:
            ser = oak_items._parse(validated, game)
            level = getattr(ser, "level", None)
            name = getattr(ser, "_eng_name", None) or ""
        except Exception:
            pass
        return {
            "ok": True,
            "game": game,
            "code": display,
            "level": level,
            "name": name or display[:40],
            "valid": True,
        }
    except Exception as exc:
        return {
            "ok": True,
            "game": game,
            "code": raw,
            "level": None,
            "name": "",
            "valid": False,
            "error": str(exc),
        }


def pin_codes(
    game: str,
    codes: list[str],
    *,
    collection_name: str = "",
    provenance: str = "companion",
) -> dict[str, Any]:
    game = str(game or "").casefold()
    if game not in GAMES:
        raise ValueError("The item code checker can save to a Borderlands 3 or Wonderlands shelf.")
    name = collection_name or "Item code checker"
    existing = next(
        (row for row in vault_shelf.list_collections(game) if str(row.get("name", "")).casefold() == name.casefold()),
        None,
    )
    shelf = existing or vault_shelf.create_collection(game, name)
    pinned = 0
    skipped = 0
    rows = []
    for code in codes:
        info = normalize_code(code, game)
        if not info.get("valid"):
            skipped += 1
            continue
        entry = vault_shelf.pin_entry(
            shelf["id"],
            serial=info["code"],
            name=info.get("name") or "Checked item",
            provenance=f"companion:{provenance}"[:80],
            notes="Added from the item code checker.",
        )
        rows.append(entry)
        pinned += 1
    return {
        "ok": True,
        "pinned": pinned,
        "skipped": skipped,
        "collectionId": shelf["id"],
        "collectionName": shelf["name"],
        "entries": rows,
    }


def scope() -> dict[str, Any]:
    return {
        "ok": True,
        "decision": "thin-local",
        "games": sorted(GAMES),
        "capabilities": [
            "Paste and validate BL3/TTWL item codes without opening a save",
            "Pin validated codes into Vault Shelf with companion provenance",
            "Export remains Shelf pack export — no hosted gallery",
        ],
        "nonGoals": [
            "Mobile app center",
            "Full character editor without a save",
            "Hosted community uploads",
        ],
    }
