"""Local-first Vault Shelf: user item-code collections beside the app.

Shelf is Studio's own offline library. Share packs are user-exported JSON
manifests only — nothing is uploaded automatically.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import threading
import time
import uuid
from pathlib import Path

from config import ROOT

GAMES = {"bl1", "bl2", "aodk", "tps", "bl3", "ttwl", "bl4"}
STORE = ROOT / "vault_shelf.json"
PACK_VERSION = 1
_LOCK = threading.RLock()
_OAK_CODE_RE = re.compile(r"^(BL3|WL|TTWL)\((.+)\)$", re.I)
_WILLOW_CODE_RE = re.compile(r"^(BL2|BLOZ|TPS|BPS)\((.+)\)$", re.I)


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _empty() -> dict:
    return {"version": 1, "collections": []}


def _read() -> dict:
    try:
        data = json.loads(STORE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return _empty()
    if not isinstance(data, dict) or not isinstance(data.get("collections"), list):
        raise ValueError("Your saved shelves could not be read.")
    return data


def _write(data: dict) -> None:
    with tempfile.TemporaryDirectory(dir=STORE.parent) as folder:
        temp = Path(folder) / STORE.name
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temp, STORE)


def _validate_game(game: str) -> str:
    game = str(game or "").casefold()
    if game not in GAMES:
        raise ValueError("My shelf isn't available for this game.")
    return game


def _validate_name(name: str, label: str = "name", maximum: int = 80) -> str:
    name = str(name or "").strip()
    if not name or len(name) > maximum or not name.isprintable():
        raise ValueError(f"Enter a {label} between 1 and {maximum} characters.")
    return name


def _normalize_code(game: str, code: str) -> str:
    value = str(code or "").strip()
    if game in {"bl3", "ttwl"}:
        from . import oak_items

        match = _OAK_CODE_RE.fullmatch(value)
        if not match:
            prefixes = {"ttwl": "WL", "bl3": "BL3"}
            value = f"{prefixes[game]}({value})"
        oak_items.validated_code(value, game)
        match = _OAK_CODE_RE.fullmatch(value.strip())
        prefix = "WL" if game == "ttwl" else "BL3"
        return f"{prefix}({match.group(2)})"
    if game in {"bl2", "aodk", "tps"}:
        from . import willow_items

        willow_game = "tps" if game == "tps" else "bl2"
        match = _WILLOW_CODE_RE.fullmatch(value)
        if match and (match[1].upper() == "BL2") != (willow_game == "bl2"):
            raise ValueError("Choose an item code for this game.")
        if not match:
            prefix = "BLOZ" if willow_game == "tps" else "BL2"
            value = f"{prefix}({value})"
        raw = willow_items.validated_code(value, willow_game)
        return willow_items.format_code(raw, willow_game)
    if game == "bl4":
        from . import bl4_serial

        if not bl4_serial.looks_like_userial(value):
            raise ValueError("Enter a valid Borderlands 4 item code. It starts with @U.")
        # Round-trip decode to confirm the serial is readable.
        decoded = bl4_serial.deserialize_serial(value)
        if not decoded.get("complete") and decoded.get("level") is None and not decoded.get("tokens"):
            raise ValueError("That Borderlands 4 item code could not be read.")
        return value
    if game == "bl1":
        from . import bl1_gear

        parsed = bl1_gear.parse(value)
        if not parsed:
            raise ValueError("Enter a valid Borderlands 1 item code.")
        return parsed.code()
    raise ValueError("My shelf isn't available for this game.")


def _collection(data: dict, collection_id: str) -> dict:
    for row in data["collections"]:
        if row.get("id") == collection_id:
            return row
    raise ValueError("That shelf no longer exists.")


def _entry_snapshot(entry: dict) -> dict:
    return {
        "id": entry["id"],
        "serial": entry["serial"],
        "gameId": entry["gameId"],
        "name": entry.get("name") or "",
        "tags": list(entry.get("tags") or []),
        "provenance": entry.get("provenance") or "",
        "notes": entry.get("notes") or "",
        "createdAt": entry.get("createdAt") or "",
        "manufacturer": entry.get("manufacturer") or "",
        "rarity": entry.get("rarity") or "",
        "itemType": entry.get("itemType") or "",
        "level": entry.get("level"),
        "mark": entry.get("mark") or "",
    }


def _collection_snapshot(row: dict) -> dict:
    entries = [_entry_snapshot(entry) for entry in row.get("entries") or []]
    return {
        "id": row["id"],
        "gameId": row["gameId"],
        "name": row["name"],
        "createdAt": row.get("createdAt") or "",
        "updatedAt": row.get("updatedAt") or "",
        "entryCount": len(entries),
        "entries": entries,
    }


def list_collections(game: str | None = None) -> list[dict]:
    data = _read()
    rows = data["collections"]
    if game:
        game = _validate_game(game)
        rows = [row for row in rows if row.get("gameId") == game]
    return [_collection_snapshot(row) for row in rows]


def create_collection(game: str, name: str) -> dict:
    data = _read()
    row = _new_collection(data, game, name)
    _write(data)
    return _collection_snapshot(row)


def _new_collection(data, game, name):
    game = _validate_game(game)
    name = _validate_name(name, "shelf name")
    if any(row.get("gameId") == game and str(row.get("name", "")).casefold() == name.casefold()
           for row in data["collections"]):
        raise ValueError("This game already has a shelf with that name.")
    stamp = _now()
    row = {
        "id": uuid.uuid4().hex,
        "gameId": game,
        "name": name,
        "createdAt": stamp,
        "updatedAt": stamp,
        "entries": [],
    }
    data["collections"].append(row)
    return row


def rename_collection(collection_id: str, name: str) -> dict:
    name = _validate_name(name, "shelf name")
    data = _read()
    row = _collection(data, collection_id)
    if any(other is not row and other.get("gameId") == row["gameId"]
           and str(other.get("name", "")).casefold() == name.casefold()
           for other in data["collections"]):
        raise ValueError("This game already has a shelf with that name.")
    row["name"] = name
    row["updatedAt"] = _now()
    _write(data)
    return _collection_snapshot(row)


def delete_collection(collection_id: str) -> list[dict]:
    data = _read()
    row = _collection(data, collection_id)
    game = row["gameId"]
    data["collections"].remove(row)
    _write(data)
    return list_collections(game)


def _enrich_meta(game: str, code: str) -> dict:
    meta = {"manufacturer": "", "rarity": "", "itemType": "", "level": None, "name": ""}
    try:
        if game in {"bl3", "ttwl"}:
            from . import oak_items

            raw = oak_items.validated_code(code, game)
            row = oak_items.enrich_item_row({"serial": raw}, prefix="WL" if game == "ttwl" else "BL3", game=game)
            meta["manufacturer"] = str(row.get("manufacturer") or "")
            meta["rarity"] = str(row.get("rarity") or "")
            meta["itemType"] = str(row.get("item_type") or row.get("type_name") or "")
            meta["level"] = row.get("level")
            meta["name"] = str(row.get("name") or row.get("label") or "")
        elif game in {"bl2", "aodk", "tps"}:
            from . import willow_items

            willow_game = "tps" if game == "tps" else "bl2"
            row = willow_items.enrich_code(code, game=willow_game)
            meta["manufacturer"] = str(row.get("manufacturer") or "")
            meta["rarity"] = str(row.get("rarity") or "")
            meta["itemType"] = str(row.get("item_type") or "")
            meta["level"] = row.get("level")
            meta["name"] = str(row.get("name") or row.get("label") or "")
        elif game == "bl4":
            from . import bl4_serial

            identity = bl4_serial.enrich_serial_identity(code) or {}
            decoded = bl4_serial.deserialize_serial(code)
            meta["manufacturer"] = str(identity.get("manufacturer") or "")
            meta["rarity"] = str(identity.get("rarity") or "")
            meta["itemType"] = str(identity.get("itemType") or identity.get("type") or "")
            meta["level"] = decoded.get("level")
            meta["name"] = str(identity.get("name") or "")
    except Exception:
        pass
    return meta


def pin_entry(
    collection_id: str,
    *,
    serial: str,
    name: str = "",
    tags: list | None = None,
    provenance: str = "",
    notes: str = "",
) -> dict:
    data = _read()
    row = _collection(data, collection_id)
    entry = _append(row, serial, name, tags, provenance, notes)
    _write(data)
    return _entry_snapshot(entry)


def _append(row, serial, name, tags, provenance, notes):
    game = _validate_game(row["gameId"])
    code = _normalize_code(game, serial)
    clean_tags = []
    for tag in tags or []:
        value = str(tag or "").strip()
        if value and value.isprintable() and len(value) <= 32 and value.casefold() not in {t.casefold() for t in clean_tags}:
            clean_tags.append(value[:32])
        if len(clean_tags) >= 12:
            break
    notes = str(notes or "")[:400]
    provenance = str(provenance or "pinned-from-workbench")[:120]
    meta = _enrich_meta(game, code)
    display = _validate_name(name or meta["name"] or "Shelf item", "item name", 120)
    entry = {
        "id": uuid.uuid4().hex,
        "serial": code,
        "gameId": game,
        "name": display,
        "tags": clean_tags,
        "provenance": provenance,
        "notes": notes,
        "createdAt": _now(),
        "manufacturer": meta["manufacturer"],
        "rarity": meta["rarity"],
        "itemType": meta["itemType"],
        "level": meta["level"],
    }
    row.setdefault("entries", []).append(entry)
    row["updatedAt"] = _now()
    return entry


def pin_many(game, entries, collection_id="", name="", *, skip_invalid=False):
    """Validate the batch in memory before replacing the shelf file once."""
    game = _validate_game(game)
    if not isinstance(entries, list) or not entries:
        raise ValueError("Select at least one item to save.")
    data = _read()
    shelf = _collection(data, collection_id) if collection_id else _new_collection(data, game, name)
    if shelf["gameId"] != game:
        raise ValueError("Choose a shelf for the current game.")
    added = 0
    for index, item in enumerate(entries, 1):
        try:
            if not isinstance(item, dict):
                raise ValueError("One of the items could not be read.")
            _append(shelf, item.get("serial"), item.get("name"), item.get("tags"),
                    item.get("provenance") or ("imported-shelf-pack" if skip_invalid else ""), item.get("notes"))
            added += 1
        except (TypeError, ValueError, KeyError) as exc:
            if not skip_invalid:
                raise ValueError(f"Item {index} could not be saved. {exc}") from exc
    if not added:
        raise ValueError("No valid items for this game were found.")
    _write(data)
    return {"ok": True, "imported": added, "skipped": len(entries) - added,
            "collectionId": shelf["id"], "name": shelf["name"]}


def remove_entry(collection_id: str, entry_id: str) -> dict:
    data = _read()
    row = _collection(data, collection_id)
    entries = row.get("entries") or []
    match = next((entry for entry in entries if entry.get("id") == entry_id), None)
    if match is None:
        raise ValueError("That shelf item no longer exists.")
    entries.remove(match)
    row["updatedAt"] = _now()
    _write(data)
    return _collection_snapshot(row)


def mark_entry(collection_id: str, entry_id: str, mark: str = "") -> dict:
    """Set a Shelf mark: favorite, trash, or clear (\"\")."""
    value = str(mark or "").casefold().strip()
    if value not in {"", "favorite", "trash"}:
        raise ValueError("Choose Favorite, Trash or no mark.")
    data = _read()
    row = _collection(data, collection_id)
    match = next((entry for entry in (row.get("entries") or []) if entry.get("id") == entry_id), None)
    if match is None:
        raise ValueError("That shelf item no longer exists.")
    if value:
        match["mark"] = value
    else:
        match.pop("mark", None)
    row["updatedAt"] = _now()
    _write(data)
    return _entry_snapshot(match)


def search(game: str, query: str = "", collection_id: str = "") -> dict:
    game = _validate_game(game)
    words = [word for word in str(query or "").casefold().split() if word]
    collections = list_collections(game)
    if collection_id:
        collections = [row for row in collections if row["id"] == collection_id]
    hits = []
    for shelf in collections:
        for entry in shelf["entries"]:
            hay = " ".join([
                entry.get("name") or "",
                entry.get("serial") or "",
                entry.get("manufacturer") or "",
                entry.get("rarity") or "",
                entry.get("itemType") or "",
                entry.get("provenance") or "",
                entry.get("notes") or "",
                " ".join(entry.get("tags") or []),
                shelf["name"],
            ]).casefold()
            if words and not all(word in hay for word in words):
                continue
            hits.append({**entry, "collectionId": shelf["id"], "collectionName": shelf["name"]})
    hits.sort(key=lambda row: (row.get("name") or "").casefold())
    return {"ok": True, "game": game, "total": len(hits), "entries": hits[:500]}


def export_pack(collection_id: str, entry_ids: list[str] | None = None) -> dict:
    data = _read()
    row = _collection(data, collection_id)
    entries = row.get("entries") or []
    if entry_ids:
        wanted = set(entry_ids)
        entries = [entry for entry in entries if entry.get("id") in wanted]
    if not entries:
        raise ValueError("Choose at least one shelf item to export.")
    pack = {
        "format": "vault-save-studio-shelf-pack",
        "version": PACK_VERSION,
        "exportedAt": _now(),
        "gameId": row["gameId"],
        "collectionName": row["name"],
        "entries": [
            {
                "serial": entry["serial"],
                "name": entry.get("name") or "",
                "tags": list(entry.get("tags") or []),
                "provenance": entry.get("provenance") or "",
                "notes": entry.get("notes") or "",
            }
            for entry in entries
        ],
    }
    return {"ok": True, "filename": f"vault-shelf-{row['gameId']}-{row['name']}.json", "pack": pack,
            "text": json.dumps(pack, ensure_ascii=False, indent=2)}


def import_pack(game: str, text: str, collection_name: str = "") -> dict:
    game = _validate_game(game)
    try:
        pack = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError("Choose a shelf pack exported by Studio.") from exc
    if not isinstance(pack, dict) or pack.get("format") != "vault-save-studio-shelf-pack":
        raise ValueError("Choose a shelf pack exported by Studio.")
    if pack.get("gameId") and pack["gameId"] != game:
        raise ValueError("This pack is for a different game.")
    name = _validate_name(collection_name or pack.get("collectionName") or "Imported shelf")
    result = pin_many(game, pack.get("entries"), name=name, skip_invalid=True)
    return {**result, "collection": list_collections(game)}


def update(body: dict) -> dict:
    with _LOCK:
        return _dispatch(body)


def _dispatch(body):
    action = str(body.get("action") or "").casefold()
    game = body.get("game") or body.get("gameId") or ""
    if action in ("list", "collections"):
        return {"ok": True, "collections": list_collections(game or None)}
    if action == "search":
        return search(game, body.get("query") or "", body.get("collection_id") or body.get("collectionId") or "")
    if action == "create":
        return {"ok": True, "collection": create_collection(game, body.get("name") or "")}
    if action == "rename":
        return {"ok": True, "collection": rename_collection(body["collection_id"], body.get("name") or "")}
    if action == "delete_collection":
        return {"ok": True, "collections": delete_collection(body["collection_id"])}
    if action == "pin_many":
        return pin_many(game, body.get("entries"), body.get("collection_id"), body.get("name"))
    if action == "pin":
        return {"ok": True, "entry": pin_entry(
            body["collection_id"],
            serial=body.get("serial") or body.get("code") or "",
            name=body.get("name") or "",
            tags=body.get("tags"),
            provenance=body.get("provenance") or "",
            notes=body.get("notes") or "",
        )}
    if action == "remove":
        return {"ok": True, "collection": remove_entry(body["collection_id"], body["entry_id"])}
    if action == "mark":
        return {"ok": True, "entry": mark_entry(
            body["collection_id"],
            body["entry_id"],
            body.get("mark") or "",
        )}
    if action == "export":
        return export_pack(body["collection_id"], body.get("entry_ids"))
    if action == "import":
        return import_pack(game, body.get("text") or "", body.get("name") or "")
    raise ValueError("Choose a Vault Shelf action.")
