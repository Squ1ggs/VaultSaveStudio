"""Shared paging and type/rarity filters for Studio item catalogs."""
from __future__ import annotations

RARITY_TOKENS = (
    ("pearlescent", "Pearlescent"),
    ("pearl", "Pearlescent"),
    ("seraph", "Seraph"),
    ("legendary", "Legendary"),
    ("very rare", "Very Rare"),
    ("veryrare", "Very Rare"),
    ("uncommon", "Uncommon"),
    ("epic", "Epic"),
    ("rare", "Rare"),
    ("common", "Common"),
)


def item_type(item: dict) -> str:
    return str(item.get("type") or item.get("itemType") or item.get("gear") or "").strip()


def item_rarity(item: dict) -> str:
    explicit = str(item.get("rarity") or "").strip()
    if explicit:
        return explicit
    text = " ".join(
        str(item.get(key) or "")
        for key in ("name", "variant", "balance", "gear", "type", "itemType")
    ).casefold()
    for token, label in RARITY_TOKENS:
        if token in text:
            return label
    return ""


def page_results(items, offset=0, item_type_filter="", rarity_filter="", page_size=60, filter_source=None):
    source = list(filter_source if filter_source is not None else items)
    types = sorted({item_type(item) for item in source if item_type(item)})
    rarities = sorted({item_rarity(item) for item in source if item_rarity(item)})
    if len(types) > 40:
        types = []
    filtered = list(items)
    type_need = str(item_type_filter or "").strip().casefold()
    rarity_need = str(rarity_filter or "").strip().casefold()
    if type_need:
        filtered = [item for item in filtered if type_need in item_type(item).casefold()]
    if rarity_need:
        filtered = [item for item in filtered if item_rarity(item).casefold() == rarity_need]
    start = max(0, int(offset or 0))
    end = start + page_size
    rows = []
    for item in filtered[start:end]:
        row = dict(item)
        if item_type(row) and not row.get("type"):
            row["type"] = item_type(row)
        rarity = item_rarity(row)
        if rarity and not row.get("rarity"):
            row["rarity"] = rarity
        rows.append(row)
    return {
        "items": rows,
        "total": len(filtered),
        "next": end if end < len(filtered) else None,
        "filters": {"types": types, "rarities": rarities},
    }
