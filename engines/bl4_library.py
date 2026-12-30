"""Search the offline Scooter's Toolbox gear library."""
from __future__ import annotations

import gzip
import json
from functools import lru_cache
from pathlib import Path

from .library_page import page_results

RARITY_LABELS = {
    "common": "Common",
    "uncommon": "Uncommon",
    "rare": "Rare",
    "epic": "Epic",
    "legendary": "Legendary",
    "pearlescent": "Pearlescent",
    "pearl": "Pearlescent",
}


@lru_cache(maxsize=1)
def _gear():
    path = Path(__file__).with_name("data") / "bl4_gear_library.json.gz"
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        return tuple(json.load(handle))


def _rarity_label(value: str) -> str:
    text = str(value or "").strip()
    return RARITY_LABELS.get(text.casefold(), text[:1].upper() + text[1:] if text else "")


@lru_cache(maxsize=1)
def _catalog():
    from .bl4_serial import enrich_serial_identity

    rows = []
    for name, code, level in _gear():
        info = enrich_serial_identity(code)
        item_type = str(info.get("item_type") or "").strip()
        rows.append({
            "name": _display_name(name, info),
            "code": code,
            "level": level,
            "type": item_type,
            "item_type": item_type,
            "rarity": _rarity_label(info.get("rarity") or ""),
            "manufacturer": info.get("manufacturer") or "",
        })
    return tuple(rows)


def _display_name(name, info):
    text = str(name or "").strip()
    if text and not text.startswith("@U") and "|" not in text:
        return text
    pretty = str(info.get("legendary") or "").strip()
    if not pretty:
        pretty = str(info.get("name") or "").strip()
        if pretty.startswith("Lv "):
            bits = pretty.split(" ", 2)
            pretty = bits[2] if len(bits) == 3 else pretty
    pretty = pretty.replace(" gadgets ", " ").strip()
    if pretty.casefold().startswith("gadgets "):
        pretty = pretty[8:].strip()
    return pretty or text


def _page_row(item: dict) -> dict:
    from .bl4_serial import enrich_serial_identity

    info = enrich_serial_identity(item["code"])
    row = dict(item)
    row["parts"] = info.get("parts") or []
    row["stats"] = info.get("stats") or []
    if info.get("red_text"):
        row["red_text"] = info["red_text"]
    if info.get("element"):
        row["element"] = info["element"]
    if info.get("legendary"):
        row["legendary"] = info["legendary"]
    if not row.get("manufacturer") and info.get("manufacturer"):
        row["manufacturer"] = info["manufacturer"]
    return row


def search(query="", offset=0, item_type="", rarity=""):
    words = query.casefold().split()
    catalog = list(_catalog())
    serial_query = query.strip().startswith("@U")
    matches = [
        item for item in catalog
        if all(word in ((item["name"] + " " + item.get("code", "")) if serial_query else item["name"]).casefold() for word in words)
    ]
    page = page_results(matches, offset, item_type, rarity, filter_source=catalog)
    page["items"] = [_page_row(item) for item in page["items"]]
    return page
