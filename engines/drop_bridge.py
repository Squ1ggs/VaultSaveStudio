"""Drop Bridge — import external drop dumps into Vault Shelf with provenance.

Accepts Studio-owned JSON/CSV shapes only. Never embeds third-party UI or DBs.
"""

from __future__ import annotations

import csv
import io
import json
from typing import Any

from . import vault_shelf

GAMES = {"bl3", "ttwl"}


def _rows_from_json(text: str) -> list[dict[str, Any]]:
    data = json.loads(text)
    if isinstance(data, dict):
        if data.get("format") == "vault-save-studio-shelf-pack":
            return list(data.get("entries") or [])
        if data.get("format") == "vault-save-studio-drop-bridge":
            return list(data.get("drops") or data.get("entries") or [])
        for key in ("items", "drops", "entries", "results"):
            if isinstance(data.get(key), list):
                return list(data[key])
        raise ValueError("That file has no list of drops in it.")
    if isinstance(data, list):
        return list(data)
    raise ValueError("That file is not a drop list Studio can read.")


def _rows_from_csv(text: str) -> list[dict[str, Any]]:
    reader = csv.DictReader(io.StringIO(text))
    return [dict(row) for row in reader]


def parse_dump(text: str, filename: str = "") -> list[dict[str, Any]]:
    raw = str(text or "").strip()
    if not raw:
        raise ValueError("Choose a drop list file.")
    lower = (filename or "").lower()
    if lower.endswith(".csv") or ("Item - Code" in raw[:200] and "," in raw[:200]):
        return _rows_from_csv(raw)
    if raw[0] in "[{":
        return _rows_from_json(raw)
    # One code per line
    rows = []
    for line in raw.splitlines():
        code = line.strip()
        if code and not code.startswith("#"):
            rows.append({"serial": code, "code": code, "name": code[:32]})
    if not rows:
        raise ValueError("No item codes were found in that file.")
    return rows


def import_to_shelf(
    game: str,
    text: str,
    *,
    filename: str = "",
    source_label: str = "local-dump",
    collection_name: str = "",
) -> dict[str, Any]:
    game = str(game or "").casefold()
    if game not in GAMES:
        raise ValueError("Drop lists can be imported for Borderlands 3 and Wonderlands.")
    rows = parse_dump(text, filename)
    label = str(source_label or "local-dump").strip()[:80] or "local-dump"
    name = collection_name or f"Drops · {label}"[:80]
    existing = next(
        (row for row in vault_shelf.list_collections(game) if str(row.get("name", "")).casefold() == name.casefold()),
        None,
    )
    shelf = existing or vault_shelf.create_collection(game, name)
    imported = 0
    skipped = 0
    for row in rows:
        code = row.get("serial") or row.get("code") or row.get("Item - Code") or ""
        item_name = row.get("name") or row.get("Item - Name") or row.get("label") or ""
        try:
            vault_shelf.pin_entry(
                shelf["id"],
                serial=str(code),
                name=str(item_name or "Imported drop"),
                tags=[tag for tag in (row.get("tags") or []) if isinstance(tag, str)][:8],
                provenance=f"imported:{label}",
                notes=str(row.get("notes") or row.get("source") or "")[:400],
            )
            imported += 1
        except (ValueError, KeyError, TypeError):
            skipped += 1
    return {
        "ok": True,
        "imported": imported,
        "skipped": skipped,
        "collectionId": shelf["id"],
        "collectionName": shelf["name"],
        "provenance": f"imported:{label}",
    }
