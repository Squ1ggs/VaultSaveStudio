"""BL3 / TTWL cosmetics unlock helpers using vendored asset catalogs."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
TP = ROOT / "third_party"
if str(TP) not in sys.path:
    sys.path.insert(0, str(TP))


def profile_index(game):
    """Use the installed Oak data as the single source for both display and edits."""
    records = {}
    def add(asset, category, default=False, name=None, target="unlocked_customizations", value=None):
        character = None
        if game == "bl3" and category in ("character_skin","character_head","emote","echo_theme"):
            for token, hero in (("beastmaster","FL4K"),("gunner","Moze"),("operative","Zane"),("siren","Amara")):
                if token in asset.lower():
                    character = hero
                    break
        records[asset] = dict(id=asset, category=category, default=default, display_name=name,
                              character=character, field=target, value=asset if value is None else value)
    if game=="ttwl":
        import ttwlsave as data
        for defaults, groups in ((False,data.profile_customizations_by_cat),(True,data.profile_customizations_defaults_by_cat)):
            for group, assets in groups.items():
                for path in sorted(assets):
                    add(path,group.name.lower(),defaults)
    elif game=="bl3":
        import bl3save as data
        for key,category in (("skins","character_skin"),("heads","character_head"),("emotes","emote"),("echothemes","echo_theme")):
            for suffix in ("","_defaults"):
                for path in sorted(getattr(data,"profile_"+key+suffix)):
                    add(path,category,bool(suffix))
        for path,name in data.profile_roomdeco_obj_to_eng.items():
            add(path,"room_decoration",name=name,target="unlocked_crew_quarters_decorations")
        for key,category in (("weaponskins","weapon_skin"),("weapontrinkets","weapon_trinket")):
            hashes = getattr(data,"profile_"+key+"_eng_to_hash")
            for path,name in getattr(data,"profile_"+key+"_obj_to_eng").items():
                add(path,category,name=name,target="unlocked_inventory_customization_parts",value=hashes[name])
        for path in sorted(data.skin_to_vehicle):
            add(path,"vehicle_skin",default=None,target=None)
    return records


FIELDS = {"unlocked_customizations":"customization_asset_path",
          "unlocked_inventory_customization_parts":"customization_part_hash",
          "unlocked_crew_quarters_decorations":"decoration_item_asset_path"}


def owned(prof):
    return {field:{getattr(r,key) for r in getattr(prof,field,())} for field,key in FIELDS.items()}


_ALL=object()


def grant(prof, game, selection=_ALL):
    catalog=profile_index(game)
    existing=owned(prof)
    if selection is not _ALL:
        if not isinstance(selection,list) or not selection or any(not isinstance(k,str) or k not in catalog or
                not catalog[k]["field"] or catalog[k]["default"] for k in selection):
            raise ValueError("Choose cosmetics from the list.")
        rows=[catalog[k] for k in selection]
    else:
        rows=catalog.values()
    added=0
    for row in rows:
        field,value=row["field"],row["value"]
        if not field or (game=="ttwl" and row["default"]) or value in existing[field]:
            continue
        getattr(prof,field).add(**{FIELDS[field]:value,"is_new":False})
        existing[field].add(value)
        added+=1
    return [f"Unlocked {added} cosmetics" if added else "No new cosmetics to unlock"]


def inspect_profile_cosmetics(prof, game: str = "") -> dict[str, Any]:
    unlocked = list(getattr(prof, "unlocked_customizations", []) or [])
    parts = list(getattr(prof, "unlocked_inventory_customization_parts", []) or [])
    deco = list(getattr(prof, "unlocked_crew_quarters_decorations", []) or [])
    rooms = list(getattr(prof, "unlocked_crew_quarters_rooms", []) or [])
    existing=owned(prof)
    catalog=[]
    for row in profile_index(game).values():
        field=row["field"]
        status="Character only" if not field else "Default" if row["default"] else "Unlocked" if row["value"] in existing[field] else "Locked"
        catalog.append({**row,"status":status})
    catalog_categories = {}
    for row in catalog:
        category = str(row.get("category") or row.get("scope") or "uncategorized")
        catalog_categories[category] = catalog_categories.get(category, 0) + 1
    return {
        "ok": True,
        "categories": [
            {"id": "customizations", "label": "Heads / Skins / ECHO / Emotes", "count": len(unlocked)},
            {"id": "inventory_parts", "label": "Weapon skins / Trinkets", "count": len(parts)},
            {"id": "room_decorations", "label": "Room decorations", "count": len(deco)},
            {"id": "rooms", "label": "Crew quarters rooms", "count": len(rooms)},
        ],
        "catalog": {
            "entries": catalog,
            "categories": [
                {"id": category, "label": category.replace("_", " ").title(), "count": count}
                for category, count in sorted(catalog_categories.items())
            ],
        },
        "catalog_note": "You can browse this list, but these can't be unlocked here yet.",
        "applied": {},
        "total_entries": len(unlocked) + len(parts) + len(deco) + len(rooms),
    }


def inspect_character_cosmetics(char) -> dict[str, Any]:
    selected = list(getattr(char, "selected_customizations", []) or [])
    emotes = list(getattr(char, "equipped_emote_customizations", []) or [])
    colors = []
    for c in getattr(char, "selected_color_customizations", []) or []:
        colors.append(
            {
                "color": list(getattr(c, "color", []) or [])[:4],
                "path": getattr(c, "color_path", "") or getattr(c, "color_data_path", ""),
            }
        )
    room = getattr(char, "crew_quarters_room", None)
    room_info = {}
    if room is not None:
        room_info = {
            "room_data_path": getattr(room, "room_data_path", ""),
            "decorations": len(getattr(room, "decorations", []) or []),
        }
    head = next((path for path in selected if "head" in str(path).casefold()), "")
    skin = next((path for path in selected if "skin" in str(path).casefold()), "")
    return {
        "ok": True,
        "categories": [
            {"id": "selected", "label": "Selected customizations", "count": len(selected), "entries": selected[:80]},
            {"id": "emotes", "label": "Equipped emotes", "count": len(emotes)},
        ],
        "applied": {
            "selected_customizations": selected, "emotes": emotes, "colors": colors, "room": room_info,
            "head": head, "skin": skin,
        },
        "total_entries": len(selected),
    }


def apply_selected_looks(char, actions: dict[str, Any], unlocked: list[str] | None = None) -> list[str]:
    selected = list(getattr(char, "selected_customizations", []) or [])
    allowed = {str(path) for path in (unlocked or [])} | {str(path) for path in selected}
    changes = []
    for key, token in (("selected_head", "head"), ("selected_skin", "skin")):
        choice = str(actions.get(key) or "").strip()
        if not choice:
            continue
        if allowed and choice not in allowed:
            raise ValueError("Choose a head or skin that is already unlocked on this account.")
        replaced = False
        for index, path in enumerate(selected):
            if token in str(path).casefold():
                selected[index] = choice
                replaced = True
                break
        if not replaced:
            selected.append(choice)
        changes.append(("Head" if token == "head" else "Skin") + " → " + choice.rsplit(".", 1)[-1])
    if changes:
        char.selected_customizations[:] = selected
    return changes


def unlock_all_profile(prof):
    return grant(prof,"bl3")
