"""Search the Assault on Dragon Keep gear catalog."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from .bl2_library import _csv_items, _unique_items
from .library_page import page_results


@lru_cache(maxsize=1)
def _restored():
    path = Path(__file__).with_name("data") / "aodk_restored.json"
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for item in data.get("items") or []:
        rows.append({
            **item,
            "level": int(item.get("level") or 35),
            "type": item.get("type") or item.get("gear") or "",
        })
    return rows


@lru_cache(maxsize=1)
def _aodk_balances() -> set[str]:
    path = Path(__file__).with_name("data") / "aodk_asset_names.json"
    if not path.is_file():
        return set()
    data = json.loads(path.read_text(encoding="utf-8"))
    return {str(asset).rsplit(".", 1)[-1].casefold() for asset in (data.get("BalanceDefs") or {}).values()}


@lru_cache(maxsize=1)
def _shared_uniques():
    restored = {str(item.get("name") or "").casefold() for item in _restored()}
    balances = _aodk_balances()
    rows = []
    for item in _unique_items():
        name = str(item.get("name") or "")
        balance = str(item.get("balance") or "").rsplit(".", 1)[-1].casefold()
        if name.casefold() in restored:
            continue
        if balance and balances and balance not in balances:
            continue
        rows.append(item)
    return rows


@lru_cache(maxsize=1)
def _items():
    return [*_restored(), *_csv_items(), *_shared_uniques()]


def search(query="", offset=0, item_type="", rarity=""):
    words = str(query or "").casefold().split()
    catalog = _items()
    matches = [item for item in catalog if all(word in f"{item['name']} {item['gear']}".casefold() for word in words)]
    return page_results(matches, offset, item_type, rarity, filter_source=catalog)
