"""BL4 cosmetics / unlockables helpers (character + profile YAML)."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any


def _unlockables_root(data: dict, *, create=True) -> dict:
    if isinstance(data.get("unlockables"), dict):
        return data["unlockables"]
    try:
        u = data["domains"]["local"]["unlockables"]
        if isinstance(u, dict):
            return u
    except Exception:
        pass
    if create:
        if isinstance(data.get("domains", {}).get("local"), dict):
            return data["domains"]["local"].setdefault("unlockables", {})
        return data.setdefault("unlockables", {})
    return {}


def list_categories(data: dict) -> list[dict[str, Any]]:
    root = _unlockables_root(data, create=False)
    cats = []
    for key, val in root.items():
        if not isinstance(val, dict):
            continue
        entries = val.get("entries")
        if not isinstance(entries, list):
            entries = []
        cats.append(
            {
                "id": key,
                "label": key.replace("unlockable_", "").replace("_", " ").title(),
                "count": len(entries),
                "entries": [
                    e if isinstance(e, str) else (e.get("id") or e.get("name") or str(e))
                    for e in entries[:200]
                ],
            }
        )
    cats.sort(key=lambda c: c["label"])
    return cats


def applied_customization(data: dict) -> dict[str, Any]:
    state = data.get("state") if isinstance(data.get("state"), dict) else {}
    out: dict[str, Any] = {}
    pc = state.get("player_customization")
    if pc is not None:
        out["player_customization"] = pc
    if state.get("hover_drive"):
        out["hover_drive"] = state.get("hover_drive")
    if state.get("personal_vehicle"):
        out["personal_vehicle"] = state.get("personal_vehicle")
    rewards = state.get("unique_rewards")
    if isinstance(rewards, list):
        out["unique_rewards"] = rewards[:100]
    return out


def inspect_cosmetics(data: dict) -> dict[str, Any]:
    cats = list_categories(data)
    catalog = _catalog_rows(data)
    catalog_categories = {}
    for row in catalog:
        category = str(row.get("group") or row.get("scope") or "uncategorized")
        catalog_categories[category] = catalog_categories.get(category, 0) + 1
    return {
        "ok": True,
        "categories": cats,
        "catalog": {
            "entries": catalog,
            "categories": [
                {"id": category, "label": category.replace("_", " ").title(), "count": count}
                for category, count in sorted(catalog_categories.items())
            ],
        },
        "catalog_note": "You can browse this list, but these can't be unlocked here yet.",
        "applied": applied_customization(data),
        "total_unlock_buckets": len(cats),
        "total_entries": sum(c["count"] for c in cats),
    }


@lru_cache(maxsize=1)
def _toolbox_unlocks():
    path = Path(__file__).with_name("data") / "bl4_unlocks.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _cosmetic_bucket(bucket):
    return bucket.casefold().startswith("unlockable_")


def _entry_ids(entries):
    return {str(entry if isinstance(entry, str) else entry.get("id") or entry.get("name") or "").casefold()
            for entry in entries if isinstance(entry, (str, dict))}


@lru_cache(maxsize=1)
def _display_names():
    path = Path(__file__).resolve().parent.parent / "web" / "toolbox" / "assets" / "data" / "skin_list_data.js"
    try:
        source = path.read_text(encoding="utf-8")
        rows = json.JSONDecoder().raw_decode(source.split("window.SKIN_LIST_DATA = ", 1)[1])[0]["skins"]
        return {row["unlockable"].casefold(): row["display_name"] for row in rows
                if isinstance(row.get("unlockable"), str) and row.get("display_name")}
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return {}


def _catalog_rows(data):
    from .bl4_inv import detect_kind
    profile = detect_kind(data) == "profile"
    root = _unlockables_root(data, create=False)
    rows = []
    names = _display_names()
    for bucket, entries in _toolbox_unlocks().items():
        if not _cosmetic_bucket(bucket):
            continue
        node = root.get(bucket)
        unlocked = _entry_ids(node.get("entries", [])) if isinstance(node, dict) and isinstance(node.get("entries"), list) else set()
        for entry in entries:
            if "." not in entry:  # bucket marker, not an individual cosmetic
                continue
            group, choice = entry.split(".", 1)
            status = ("Unlocked" if entry.casefold() in unlocked else "Locked") if profile else "Character only"
            rows.append({"id": entry, "group": group, "entry": choice,
                         "display_name": names.get(entry.casefold(), ""), "status": status})
            if bucket == "unlockable_hoverdrives":
                rows.append({"id": "unlockable_hoverdrives_character." + choice,
                             "group": "unlockable_hoverdrives_character", "entry": choice,
                             "status": "Character only"})
    # Both reference paths are present in the earlier browser catalog but neither
    # occurs in the known profile unlock table. Never invent a writable entry.
    for group in ("unlockable_hoverdrives", "unlockable_hoverdrives_character"):
        rows.append({"id": group + ".Borg_03", "group": group, "entry": "Borg_03",
                     "status": "Character only"})
    return rows


def unlock_selected(data, requested):
    from .bl4_inv import detect_kind
    if detect_kind(data) != "profile":
        raise ValueError("Open your Borderlands 4 account profile to edit shared unlocks.")
    if not isinstance(requested, list) or not all(isinstance(entry, str) for entry in requested):
        raise ValueError("Choose cosmetics from the list.")
    allowed = {entry: bucket for bucket, catalog in _toolbox_unlocks().items()
               if _cosmetic_bucket(bucket) for entry in catalog if "." in entry}
    if any(entry not in allowed for entry in requested):
        raise ValueError("One of those cosmetics can't be unlocked. Nothing was changed.")
    pending = {}
    for entry in dict.fromkeys(requested):
        pending.setdefault(allowed[entry], []).append(entry)
    root = _unlockables_root(data)
    # Validate every affected bucket before adding anything.
    for bucket in pending:
        if bucket in root and (not isinstance(root[bucket], dict) or
                               not isinstance(root[bucket].get("entries", []), list)):
            raise ValueError("The unlocks in this profile could not be read.")
    added = 0
    for bucket, entries in pending.items():
        current = root.setdefault(bucket, {}).setdefault("entries", [])
        seen = _entry_ids(current)
        # Include the bucket marker when it is part of the original unlock table.
        marker = next((entry for entry in _toolbox_unlocks()[bucket] if "." not in entry), None)
        if marker and marker.casefold() not in seen:
            current.append(marker)
        for entry in entries:
            if entry.casefold() not in seen:
                current.append(entry)
                seen.add(entry.casefold())
                added += 1
    return added


def unlock_from_toolbox(data: dict, *, shortcuts=False, regional=False) -> int:
    root = _unlockables_root(data)
    added = 0
    for bucket, catalog in _toolbox_unlocks().items():
        if regional:
            if not bucket.casefold().startswith("sharedprogress_"):
                continue
        elif shortcuts:
            if bucket != "shared_progress":
                continue
        elif not _cosmetic_bucket(bucket):
            continue
        current = root.setdefault(bucket, {}).setdefault("entries", [])
        seen = _entry_ids(current)
        pending = [entry for entry in catalog if entry.casefold() not in seen]
        current.extend(pending)
        added += len(pending)
    return added


def add_unlock_entries(data: dict, bucket: str, entries: list[str]) -> int:
    root = _unlockables_root(data)
    bucket = bucket if bucket.startswith("unlockable_") else f"unlockable_{bucket}"
    node = root.setdefault(bucket, {})
    if not isinstance(node, dict):
        root[bucket] = {"entries": []}
        node = root[bucket]
    lst = node.setdefault("entries", [])
    if not isinstance(lst, list):
        node["entries"] = []
        lst = node["entries"]
    existing = set()
    for e in lst:
        if isinstance(e, str):
            existing.add(e)
        elif isinstance(e, dict):
            existing.add(str(e.get("id") or e.get("name") or ""))
    added = 0
    for ent in entries:
        if ent in existing:
            continue
        lst.append(ent)
        existing.add(ent)
        added += 1
    return added
