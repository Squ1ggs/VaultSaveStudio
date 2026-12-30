"""Shipped Starter Library — curated + community + My saves packs.

Drop validated pack JSON files into engines/data/starter_library/packs/.
Refreshable harvest packs live in StarterLibraryUser/ beside the app.
Each pack names its gameId, packId, label, sourceKind (studio|curated|community|mysaves).
Nothing uploads.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from config import ROOT

PACK_DIR = Path(__file__).resolve().parent / "data" / "starter_library"
PACKS_DIR = PACK_DIR / "packs"
USER_PACK_DIR = ROOT / "StarterLibraryUser"
PACK_FORMAT = "vault-save-studio-starter-library"
PACK_VERSION = 1
ALL_GAMES = ("bl1", "bl2", "aodk", "tps", "bl3", "ttwl", "bl4")
GAME_TITLES = {
    "bl1": "Borderlands / GOTY",
    "bl2": "Borderlands 2",
    "aodk": "Assault on Dragon Keep",
    "tps": "The Pre-Sequel",
    "bl3": "Borderlands 3",
    "ttwl": "Wonderlands",
    "bl4": "Borderlands 4",
}
SOURCE_KIND_ORDER = {"studio": -1, "curated": 0, "mysaves": 1, "community": 2}


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _normalize_pack(data: dict[str, Any], *, fallback_name: str = "") -> dict[str, Any] | None:
    if data.get("format") != PACK_FORMAT:
        return None
    game = str(data.get("gameId") or "").casefold()
    if game not in ALL_GAMES:
        return None
    entries = data.get("entries")
    if not isinstance(entries, list):
        return None
    pack_id = str(data.get("packId") or fallback_name or f"{game}-default").strip()
    raw_kind = str(data.get("sourceKind") or "").casefold()
    if not raw_kind:
        low = pack_id.casefold()
        if "curated" in low:
            raw_kind = "curated"
        elif "my-saves" in low or "mysaves" in low:
            raw_kind = "mysaves"
        else:
            raw_kind = "community"
    if raw_kind in {"my-saves", "my_saves", "harvest", "saves"}:
        raw_kind = "mysaves"
    if raw_kind not in SOURCE_KIND_ORDER:
        raw_kind = "community"
    label = str(data.get("label") or data.get("source") or pack_id).strip()
    if raw_kind == "community" and not label.lower().startswith("community"):
        label = f"Community: {label}"
    if raw_kind == "mysaves" and label.casefold() not in {"my saves", "from your saves"}:
        label = "My saves"
    return {
        **data,
        "packId": pack_id,
        "gameId": game,
        "sourceKind": raw_kind,
        "label": label,
        "source": str(data.get("source") or label),
        "license": str(data.get("license") or ""),
        "sourceUrl": str(data.get("sourceUrl") or data.get("url") or ""),
        "attribution": str(data.get("attribution") or ""),
        "entries": entries,
    }


def iter_packs() -> list[dict[str, Any]]:
    packs: list[dict[str, Any]] = []
    seen: set[str] = set()
    search_dirs = []
    if USER_PACK_DIR.is_dir():
        search_dirs.append(USER_PACK_DIR)
    if PACKS_DIR.is_dir():
        search_dirs.append(PACKS_DIR)
    search_dirs.append(PACK_DIR)
    for folder in search_dirs:
        for path in sorted(folder.glob("*.json")):
            if folder == PACK_DIR and path.parent == PACKS_DIR:
                continue
            raw = _read_json(path)
            if not raw:
                continue
            pack = _normalize_pack(raw, fallback_name=path.stem)
            if not pack:
                continue
            key = f"{pack['gameId']}::{pack['packId']}"
            if key in seen:
                continue
            seen.add(key)
            pack["_path"] = str(path)
            packs.append(pack)
    packs.sort(
        key=lambda row: (
            row["gameId"],
            SOURCE_KIND_ORDER.get(row["sourceKind"], 9),
            row["label"].casefold(),
        )
    )
    return packs


def packs_for_game(game: str) -> list[dict[str, Any]]:
    game = str(game or "").casefold()
    return [pack for pack in iter_packs() if pack["gameId"] == game]


def catalog() -> dict[str, Any]:
    packs = iter_packs()
    by_game: dict[str, list[dict[str, Any]]] = {g: [] for g in ALL_GAMES}
    for pack in packs:
        by_game[pack["gameId"]].append({
            "packId": pack["packId"],
            "label": pack["label"],
            "sourceKind": pack["sourceKind"],
            "source": pack.get("source") or "",
            "license": pack.get("license") or "",
            "sourceUrl": pack.get("sourceUrl") or "",
            "attribution": pack.get("attribution") or "",
            "count": len(pack.get("entries") or []),
            "builtAt": pack.get("builtAt") or "",
            "notes": pack.get("notes") or "",
        })
    games = []
    for game in ALL_GAMES:
        rows = by_game[game]
        total = sum(row["count"] for row in rows)
        games.append({
            "gameId": game,
            "title": GAME_TITLES.get(game, game.upper()),
            "ready": total > 0,
            "count": total,
            "packs": rows,
            "notes": (
                "" if total
                else "There are no saved packs for this game yet."
            ),
        })
    return {
        "ok": True,
        "format": PACK_FORMAT,
        "version": PACK_VERSION,
        "games": games,
        "sourcesDoc": "engines/data/starter_library/SOURCES.md",
    }


def list_entries(
    game: str,
    *,
    query: str = "",
    item_type: str = "",
    rarity: str = "",
    source_kind: str = "",
    pack_id: str = "",
    include_community: bool = True,
    include_mysaves: bool = True,
    limit: int = 500,
    offset: int = 0,
) -> dict[str, Any]:
    game = str(game or "").casefold()
    if game not in ALL_GAMES:
        raise ValueError("Saved packs aren't available for that game.")
    packs = packs_for_game(game)
    kind_f = str(source_kind or "").casefold()
    if kind_f in {"my-saves", "my_saves", "harvest", "saves"}:
        kind_f = "mysaves"
    pack_f = str(pack_id or "").strip()
    if not include_community:
        packs = [pack for pack in packs if pack["sourceKind"] != "community"]
    if not include_mysaves:
        packs = [pack for pack in packs if pack["sourceKind"] != "mysaves"]
    if kind_f in SOURCE_KIND_ORDER:
        packs = [pack for pack in packs if pack["sourceKind"] == kind_f]
    if pack_f:
        packs = [pack for pack in packs if pack["packId"] == pack_f]

    if not packs:
        return {
            "ok": True,
            "game": game,
            "ready": False,
            "title": GAME_TITLES.get(game, game.upper()),
            "message": "There are no items here yet." if not packs_for_game(game) else "No packs match this filter.",
            "total": 0,
            "entries": [],
            "filters": {"types": [], "rarities": [], "packs": []},
            "packs": [],
        }

    entries: list[dict[str, Any]] = []
    for pack in packs:
        for entry in pack.get("entries") or []:
            row = dict(entry)
            row["packId"] = pack["packId"]
            row["packLabel"] = pack["label"]
            row["sourceKind"] = pack["sourceKind"]
            row["source"] = row.get("source") or pack.get("source") or pack["label"]
            row["license"] = pack.get("license") or ""
            row["sourceUrl"] = pack.get("sourceUrl") or ""
            entries.append(row)

    types = sorted({str(e.get("itemType") or "").strip() for e in entries if e.get("itemType")})
    rarities = sorted({str(e.get("rarity") or "").strip() for e in entries if e.get("rarity")})
    words = [w for w in re.split(r"\s+", str(query or "").strip().casefold()) if w]
    type_f = str(item_type or "").strip().casefold()
    rarity_f = str(rarity or "").strip().casefold()
    hits = []
    for entry in entries:
        if type_f and str(entry.get("itemType") or "").casefold() != type_f:
            continue
        if rarity_f and str(entry.get("rarity") or "").casefold() != rarity_f:
            continue
        hay = " ".join([
            str(entry.get("name") or ""),
            str(entry.get("itemType") or ""),
            str(entry.get("rarity") or ""),
            str(entry.get("manufacturer") or ""),
            " ".join(entry.get("tags") or []),
            str(entry.get("serial") or "")[:48],
            str(entry.get("group") or ""),
            str(entry.get("packLabel") or ""),
            str(entry.get("source") or ""),
        ]).casefold()
        if words and not all(word in hay for word in words):
            continue
        hits.append(entry)

    try:
        limit = max(1, min(1000, int(limit or 500)))
    except (TypeError, ValueError):
        limit = 500
    try:
        offset = max(0, int(offset or 0))
    except (TypeError, ValueError):
        offset = 0

    return {
        "ok": True,
        "game": game,
        "ready": True,
        "title": GAME_TITLES.get(game, game.upper()),
        "total": len(hits),
        "offset": offset,
        "entries": hits[offset: offset + limit],
        "filters": {
            "types": types,
            "rarities": rarities,
            "packs": [
                {
                    "packId": pack["packId"],
                    "label": pack["label"],
                    "sourceKind": pack["sourceKind"],
                    "count": len(pack.get("entries") or []),
                    "license": pack.get("license") or "",
                    "sourceUrl": pack.get("sourceUrl") or "",
                }
                for pack in packs_for_game(game)
            ],
        },
        "packs": [
            {
                "packId": pack["packId"],
                "label": pack["label"],
                "sourceKind": pack["sourceKind"],
                "license": pack.get("license") or "",
                "sourceUrl": pack.get("sourceUrl") or "",
                "attribution": pack.get("attribution") or "",
                "count": len(pack.get("entries") or []),
            }
            for pack in packs
        ],
    }


def update(body: dict) -> dict[str, Any]:
    action = str(body.get("action") or "catalog").casefold()
    if action in ("", "catalog", "status"):
        return catalog()
    if action in ("list", "search", "entries"):
        include = body.get("includeCommunity")
        if include is None:
            include = body.get("include_community", True)
        include_mine = body.get("includeMysaves")
        if include_mine is None:
            include_mine = body.get("include_mysaves", True)
        return list_entries(
            body.get("game") or body.get("gameId") or "",
            query=body.get("query") or "",
            item_type=body.get("itemType") or body.get("type") or "",
            rarity=body.get("rarity") or "",
            source_kind=body.get("sourceKind") or body.get("source_kind") or "",
            pack_id=body.get("packId") or body.get("pack_id") or "",
            include_community=bool(include),
            include_mysaves=bool(include_mine),
            limit=body.get("limit") or 500,
            offset=body.get("offset") or 0,
        )
    raise ValueError("Choose a Starter Library action.")


def elpis_search(query="", offset=0, item_type="", rarity=""):
    """Expose the same curated entries to the inventory picker."""
    # Read only the shipped pack, even if a user pack has the same ID.
    pack = _normalize_pack(_read_json(PACKS_DIR / "studio-tps.json") or {})
    if not pack:
        raise ValueError("The Pre-Sequel item list could not be read.")
    from .library_page import page_results
    words = query.casefold().split()
    matches = []
    for entry in pack["entries"]:
        category = " · ".join([entry["itemType"], *entry["tags"]])
        text = " ".join([entry["name"], category, entry["manufacturer"], entry["rarity"],
                         entry["serial"]]).casefold()
        if all(word in text for word in words):
            matches.append({**entry, "type": category})
    catalog = [{**entry, "type": " · ".join([entry["itemType"], *entry["tags"]])} for entry in pack["entries"]]
    return page_results(matches, offset, item_type, rarity, filter_source=catalog)
