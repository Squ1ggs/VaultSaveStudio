"""Search the offline Borderlands 2 gear catalog."""
import csv
import json
from functools import lru_cache
from pathlib import Path

from .library_page import page_results


@lru_cache(maxsize=1)
def _csv_items():
    with (Path(__file__).with_name("data") / "bl2_gear_library.csv").open(encoding="utf-8", newline="") as handle:
        return [{**row, "level": int(row["level"]), "type": row.get("gear") or ""} for row in csv.DictReader(handle)]


@lru_cache(maxsize=1)
def _unique_items():
    path = Path(__file__).with_name("data") / "bl2_uniques.json"
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for item in data.get("items") or []:
        name = item.get("name") or item.get("gear") or ""
        rows.append({
            **item,
            "name": name,
            "gear": item.get("gear") or name,
            "level": int(item.get("level") or 72),
            "type": item.get("type") or item.get("gear") or name,
        })
    return rows


@lru_cache(maxsize=1)
def _items():
    return [*_csv_items(), *_unique_items()]


def search(query="", offset=0, item_type="", rarity=""):
    words = query.casefold().split()
    catalog = _items()
    matches = [item for item in catalog if all(word in f"{item['name']} {item['gear']}".casefold() for word in words)]
    return page_results(matches, offset, item_type, rarity, filter_source=catalog)
