"""Search the Pre-Sequel item catalog: Elpis armory plus installed uniques."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from .library_page import page_results
from .starter_library import elpis_search


def _elpis_rows() -> list[dict]:
    rows = []
    offset = 0
    while True:
        page = elpis_search("", offset)
        rows.extend(page["items"])
        if page.get("next") is None:
            break
        offset = page["next"]
    return rows


@lru_cache(maxsize=1)
def _unique_items() -> list[dict]:
    path = Path(__file__).with_name("data") / "tps_uniques.json"
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    existing = {str(row.get("name") or "").casefold() for row in _elpis_rows()}
    rows = []
    for index, item in enumerate(data.get("items") or []):
        name = str(item.get("name") or "")
        if not name or name.casefold() in existing:
            continue
        serial = item.get("serial") or item.get("code") or ""
        item_type = item.get("itemType") or item.get("type") or ""
        rows.append({
            **item,
            "id": item.get("id") or f"tps-unique-{index}-{name}",
            "name": name,
            "itemType": item_type,
            "type": item_type,
            "serial": serial,
            "code": serial,
            "level": int(item.get("level") or 30),
            "tags": item.get("tags") or ["Installed unique"],
            "manufacturer": item.get("manufacturer") or "",
            "rarity": item.get("rarity") or "",
        })
        existing.add(name.casefold())
    return rows


@lru_cache(maxsize=1)
def _items() -> list[dict]:
    return [*_elpis_rows(), *_unique_items()]


def search(query="", offset=0, item_type="", rarity=""):
    words = str(query or "").casefold().split()
    catalog = _items()
    matches = []
    for item in catalog:
        text = " ".join(
            str(item.get(field) or "")
            for field in ("name", "itemType", "type", "manufacturer", "rarity", "serial", "code", "balance")
        ).casefold()
        tags = " ".join(str(tag) for tag in item.get("tags") or [])
        if all(word in f"{text} {tags}".casefold() for word in words):
            matches.append(item)
    return page_results(matches, offset, item_type, rarity, filter_source=catalog)
