from __future__ import annotations

import shutil
import sys
import uuid
from pathlib import Path
from typing import Any

from .bl3 import apply_inventory, _level_indexes, _mass_level_list, _mass_mayhem_list, _items_from
from bisect import bisect_right
from . import oak_currency as cur
from .common import GameEngine, InspectResult, PatchResult, SaveCard
from .gvas_oak import GvasFile, is_profile_sg_type
from . import oak_items, oak_maps, ttwl_progression
from .bl3_progression import set_sdu

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "third_party" / "ttwl"))

from ttwlsave import OakProfile_pb2, OakSave_pb2, OakShared_pb2


def _decode_wl(code: str) -> bytes:
    code = str(code).strip()
    up = code.upper()
    if up.startswith("WL(") or up.startswith("TTWL(") or up.startswith("BL3("):
        return oak_items.code_to_serial(code)
    return code.encode("latin1", errors="ignore")


class TTWLEngine(GameEngine):
    id = "ttwl"
    title = "Tiny Tina's Wonderlands"
    default_rel_paths = (
        r"My Games\Tiny Tina's Wonderlands\Saved\SaveGames",
        r"My Games\Tiny Tinas Wonderlands\Saved\SaveGames",
    )
    item_bags = ("backpack", "bank", "lost_loot", "equipped")
    character_bags = ("backpack", "equipped")
    profile_bags = ("bank", "lost_loot")
    _code_prefix = "WL"
    max_character_level = 40
    currency_label = "Money"
    premium_currency_label = "Moon Orbs"
    mayhem_label = "Chaos"

    def editor_caps(self) -> dict[str, Any]:
        caps = super().editor_caps()
        caps.update(
            {
                "paste_codes": True,
                "mayhem": True,
                "favorite": True,
                "junk": True,
                "replace_code": True,
                "parts_view": True,
                "parts_edit": True,
                "clear_lost_loot": True,
                "character_mayhem": True,
                "simple_presets": [
                    "max_money",
                    "max_premium",
                    "max_skills",
                    "max_backpack",
                    "items_to_level",
                    "unlock_chaos_ttwl",
                    "unlock_slots_ttwl",
                    "unlock_feat_ttwl",
                    "unlock_multiclass_ttwl",
                    "max_ammo_ttwl",
                    "randomize_guid",
                ],
                "extra_column": "Tier",
                "code_label": "Item code",
                "notes": "Edit enchantments and gear tier here. Set Chaos difficulty in Character.",
            }
        )
        return caps
    _oak_game = "ttwl"

    def list_saves(self, root: Path) -> list[SaveCard]:
        cards: list[SaveCard] = []
        folders = [root, *(p for p in root.iterdir() if p.is_dir())] if root.is_dir() else []
        for folder in folders:
            for sav in sorted(folder.glob("*.sav")):
                if sav.name.lower() == "profile.sav":
                    cards.append(SaveCard(self.id, "profile", str(sav), "Profile", folder.name))
                    continue
                label = sav.stem
                subtitle = folder.name
                try:
                    gvas = GvasFile(sav)
                    char = OakSave_pb2.Character()
                    char.ParseFromString(gvas.protobuf)
                    label = getattr(char, "preferred_character_name", "") or sav.stem
                    subtitle = f"{sav.name} · {folder.name}"
                except Exception:
                    pass
                cards.append(SaveCard(self.id, "character", str(sav), label, subtitle))
        return cards

    def inspect(self, path: Path, *, user_id: str = "") -> InspectResult:
        try:
            gvas = GvasFile(path)
            if is_profile_sg_type(gvas.sg_type):
                prof = OakProfile_pb2.Profile()
                prof.ParseFromString(gvas.protobuf)
                bank = [
                    oak_items.enrich_item_row(it, prefix="WL", game="ttwl") for it in _items_from(prof, "bank_inventory_list")
                ]
                for it in bank:
                    it["bag"] = "bank"
                lost = [
                    oak_items.enrich_item_row(it, prefix="WL", game="ttwl")
                    for it in _items_from(prof, "lost_loot_inventory_list")
                ]
                for it in lost:
                    it["bag"] = "lost_loot"
                return InspectResult(
                    True,
                    self.id,
                    "profile",
                    str(path),
                    {
                        "kind": "profile",
                        "bank_items": len(bank),
                        "lost_loot": len(lost),
                        "build": gvas.build_id,
                        "bags": list(self.profile_bags),
                    },
                    bank + lost,
                )
            char = OakSave_pb2.Character()
            char.ParseFromString(gvas.protobuf)
            items = [
                oak_items.enrich_item_row(it, prefix="WL", game="ttwl") for it in _items_from(char, "inventory_items")
            ]
            for it in items:
                it["bag"] = "backpack"
                it["equip_options"] = ttwl_progression.equipment_options(char, it)
            from .bl3 import _equipped_rows

            items.extend(_equipped_rows(char, "ttwl", items))
            states = char.game_state_save_data_for_playthrough
            summary = {
                "kind": "character",
                "name": getattr(char, "preferred_character_name", "") or path.stem,
                "experience_points": int(getattr(char, "experience_points", 0) or 0),
                "level": max(1, min(40, bisect_right(oak_maps.TTWL_REQUIRED_XP, char.experience_points))),
                "skill_points": char.ability_data.ability_points,
                "money": cur.get_currency(char, oak_maps.TTWL_CURRENCY["money"]),
                "eridium": cur.get_currency(char, oak_maps.TTWL_CURRENCY["moon_orbs"]),
                "lost_souls": cur.get_currency(char, oak_maps.TTWL_CURRENCY["lost_souls"]),
                "hero_stats": {stat: getattr(char.hero_points_save_data, stat) for stat in oak_maps.TTWL_HERO_STATS},
                "mayhem_level": states[0].mayhem_level if states else 0,
                "chaos_unlocked": states[0].mayhem_unlocked_level if states else 0,
                "item_count": len(char.inventory_items),
                "save_guid": char.save_game_guid,
                "save_game_id": char.save_game_id,
                "character_class": __import__("engines.oak_classes", fromlist=["ttwl_class_name"]).ttwl_class_name(char),
                "class_path": __import__("engines.oak_classes", fromlist=["ttwl_class_folder"]).ttwl_class_folder(char),
                "class_choices": __import__("engines.oak_classes", fromlist=["class_choices"]).class_choices(
                    "ttwl",
                    __import__("engines.oak_classes", fromlist=["ttwl_class_folder"]).ttwl_class_folder(char),
                ),
                "build": gvas.build_id,
                "bags": list(self.character_bags),
                "sibling_profile": str(self.find_sibling_profile(path) or ""),
            }
            return InspectResult(True, self.id, "character", str(path), summary, items)
        except Exception as e:
            return InspectResult(False, self.id, "character", str(path), error=str(e))

    def apply_items(self, path: Path, ops: dict[str, Any], *, user_id: str = "") -> PatchResult:
        return apply_inventory(path, ops, "ttwl", OakSave_pb2.Character, OakProfile_pb2.Profile)

    def read_campaign(self, path):
        from . import oak_campaign

        return oak_campaign.read(path, self.id)

    def apply_campaign(self, path, changes, *, user_id=""):
        from . import oak_campaign

        return oak_campaign.apply(path, self.id, changes)

    def apply_visage(self, path, changes, *, user_id=""):
        from . import ttwl_visage

        return ttwl_visage.apply_visage(path, changes)

    def apply_simple(self, path: Path, actions: dict[str, Any], *, user_id: str = "") -> PatchResult:
        changes: list[str] = []
        try:
            gvas = GvasFile(path)
            if is_profile_sg_type(gvas.sg_type):
                prof = OakProfile_pb2.Profile()
                prof.ParseFromString(gvas.protobuf)
                if actions.get("max_profile_sdus_ttwl"):
                    for _key, _label, asset, limit in oak_maps.TTWL_PROFILE_SDUS:
                        set_sdu(prof.profile_sdu_list, asset, limit)
                    changes.append("Maxed bank and lost loot upgrades")
                if actions.get("clear_lost_loot") and hasattr(prof, "lost_loot_inventory_list"):
                    n = len(prof.lost_loot_inventory_list)
                    del prof.lost_loot_inventory_list[:]
                    changes.append(f"Cleared {n} lost-loot items")
                if actions.get("add_item_code"):
                    raw = _decode_wl(str(actions["add_item_code"]))
                    if actions.get("import_item_level") is not None:
                        patched = oak_items.set_level(raw, int(actions["import_item_level"]), game="ttwl")
                        if patched:
                            raw = patched
                    target = str(actions.get("add_item_bag") or "bank")
                    lst_name = "lost_loot_inventory_list" if target == "lost_loot" else "bank_inventory_list"
                    lst = getattr(prof, lst_name)
                    lst.add(item_serial_number=raw, pickup_order_index=len(lst), flags=1)
                    changes.append(f"Added item to {lst_name}")
                if "remove_item_index" in actions:
                    idx = int(actions["remove_item_index"])
                    bag = str(actions.get("remove_item_bag") or "bank")
                    lst_name = "lost_loot_inventory_list" if bag == "lost_loot" else "bank_inventory_list"
                    lst = getattr(prof, lst_name, None)
                    if lst is not None and 0 <= idx < len(lst):
                        del lst[idx]
                        changes.append(f"Removed an item from {lst_name}")
                if "set_item_levels" in actions:
                    info = actions["set_item_levels"]
                    bag = str(info.get("bag") or "bank")
                    lst_name = "lost_loot_inventory_list" if bag == "lost_loot" else "bank_inventory_list"
                    n = _level_indexes(getattr(prof, lst_name), list(info.get("indexes") or []), int(info["level"]))
                    changes.append(f"Set level on {n} selected item(s)")
                if "mass_item_level" in actions or actions.get("items_to_level"):
                    lvl = int(actions.get("mass_item_level") or 40)
                    bag = str(actions.get("mass_item_bag") or "bank")
                    lst_name = "lost_loot_inventory_list" if bag == "lost_loot" else "bank_inventory_list"
                    n = _mass_level_list(getattr(prof, lst_name), lvl)
                    changes.append(f"Set {n} levels → {lvl}")
                gvas.write(path, prof.SerializeToString())
                return PatchResult(True, changes or ["Profile saved"])

            char = OakSave_pb2.Character()
            char.ParseFromString(gvas.protobuf)
            if actions.get("randomize_guid"):
                char.save_game_guid = uuid.uuid4().hex.upper()
                changes.append("Gave this character a new ID")
            if "set_name" in actions:
                char.preferred_character_name = str(actions["set_name"])[:32]
                changes.append("Updated character name")
            if "set_class" in actions:
                from .oak_classes import change_ttwl_class
                changes.extend(change_ttwl_class(char, str(actions["set_class"])))
            if "set_save_guid" in actions:
                guid = str(actions["set_save_guid"]).strip().replace("-", "").upper()
                if len(guid) != 32 or any(ch not in "0123456789ABCDEF" for ch in guid):
                    return PatchResult(False, error="The save ID must be 32 characters, using 0-9 and A-F.")
                char.save_game_guid = guid
                changes.append("Updated save ID")
            if "set_save_game_id" in actions:
                slot = int(actions["set_save_game_id"])
                if not 0 <= slot <= 2_147_483_647:
                    return PatchResult(False, error="Save slot must be a whole number, zero or more.")
                char.save_game_id = slot
                changes.append(f"Save slot → {slot}")
            if "set_level" in actions:
                lvl = max(1, min(40, int(actions["set_level"])))
                ttwl_progression.set_level(char, lvl)
                changes.append(f"Set character level {lvl}")
            if "set_skill_points" in actions or actions.get("max_skill_points"):
                char.ability_data.ability_points = int(actions.get("set_skill_points", 999))
                changes.append("Updated skill points")
            for key, preset, currency_key, label, maximum in (
                ("set_money", "max_money", "money", "Money", 99_999_999),
                ("set_eridium", "max_eridium", "moon_orbs", "Moon Orbs", 16_000),
                ("set_lost_souls", "max_lost_souls_ttwl", "lost_souls", "Lost Souls", 2_147_483_647),
            ):
                if key in actions or actions.get(preset):
                    value = int(actions.get(key, maximum))
                    if not 0 <= value <= 2_147_483_647:
                        raise ValueError(f"{label} must be a whole number, zero or more.")
                    cur.set_currency(char, oak_maps.TTWL_CURRENCY[currency_key], value, OakShared_pb2)
                    changes.append(f"Updated {label}")
            unlock_chaos = actions.get("unlock_chaos_ttwl")
            if "set_mayhem" in actions or unlock_chaos:
                chaos = max(0, min(oak_maps.TTWL_MAX_CHAOS, int(actions["set_mayhem"]))) if "set_mayhem" in actions else None
                ttwl_progression.set_chaos(char, chaos, unlock_all=unlock_chaos)
                if chaos is not None:
                    changes.append(f"Set active Chaos level {chaos}")
                if unlock_chaos:
                    changes.append(f"Unlocked Chaos level {oak_maps.TTWL_MAX_CHAOS}")
            changes.extend(ttwl_progression.apply_presets(char, actions))
            if actions.get("add_item_code"):
                raw = _decode_wl(str(actions["add_item_code"]))
                if actions.get("import_item_level") is not None:
                    patched = oak_items.set_level(raw, int(actions["import_item_level"]), game="ttwl")
                    if patched:
                        raw = patched
                char.inventory_items.add(
                    item_serial_number=raw,
                    pickup_order_index=len(char.inventory_items),
                    flags=1,
                )
                changes.append("Added item to backpack")
            if "remove_item_index" in actions:
                idx = int(actions["remove_item_index"])
                from . import bl3_progression
                bag = actions.get("remove_item_bag") or "backpack"
                if bag == "equipped":
                    if not 0 <= idx < len(char.equipped_inventory_list):
                        raise ValueError("Select a current equipment slot.")
                    bl3_progression.unequip(char.equipped_inventory_list[idx])
                    changes.append("Unequipped an item")
                elif bag == "gun_rack":
                    raise ValueError("Choose Return to backpack on the room rack to clear a display.")
                elif 0 <= idx < len(char.inventory_items):
                    bl3_progression.remap_after_removal(char, {idx})
                    del char.inventory_items[idx]
                    changes.append("Removed an item")
            if "set_item_levels" in actions:
                info = actions["set_item_levels"]
                n = _level_indexes(char.inventory_items, list(info.get("indexes") or []), int(info["level"]))
                changes.append(f"Set level on {n} selected backpack item(s)")
            if "mass_item_level" in actions or actions.get("items_to_level") or actions.get("make_items_match_level"):
                level = int(actions.get("mass_item_level") or max(1, bisect_right(oak_maps.TTWL_REQUIRED_XP, char.experience_points)))
                for item in char.inventory_items:
                    raw = oak_items.set_level(item.item_serial_number, level, game="ttwl")
                    if raw is not None:
                        item.item_serial_number = raw
                changes.append(f"Set backpack item levels to {level}")
            gvas.write(path, char.SerializeToString())
            return PatchResult(True, changes or ["Saved"])
        except Exception as e:
            return PatchResult(False, error=str(e))

    def inspect_cosmetics(self, path: Path, *, user_id: str = "") -> dict[str, Any]:
        from . import oak_cosmetics

        try:
            gvas = GvasFile(path)
            if is_profile_sg_type(gvas.sg_type):
                prof = OakProfile_pb2.Profile()
                prof.ParseFromString(gvas.protobuf)
                out = oak_cosmetics.inspect_profile_cosmetics(prof, game=self.id)
            else:
                char = OakSave_pb2.Character()
                char.ParseFromString(gvas.protobuf)
                out = oak_cosmetics.inspect_character_cosmetics(char)
            out["game"] = self.id
            out["path"] = str(path)
            return out
        except Exception as e:
            return {"ok": False, "error": str(e), "game": self.id}

    def apply_cosmetics(self, path: Path, actions: dict[str, Any], *, user_id: str = "", appearance_profile=None) -> PatchResult:
        if "selected_head" in actions or "selected_skin" in actions:
            try:
                from . import oak_cosmetics
                gvas = GvasFile(path)
                if is_profile_sg_type(gvas.sg_type):
                    return PatchResult(False, error="Open a character save to change the selected head or skin.")
                char = OakSave_pb2.Character()
                char.ParseFromString(gvas.protobuf)
                unlocked = []
                sibling = appearance_profile or self.find_sibling_profile(path)
                if sibling and sibling.is_file():
                    profile = GvasFile(sibling)
                    if is_profile_sg_type(profile.sg_type):
                        unlocked = [r.customization_asset_path for r in OakProfile_pb2.Profile.FromString(profile.protobuf).unlocked_customizations]
                changes = oak_cosmetics.apply_selected_looks(char, actions, unlocked)
                if not changes:
                    return PatchResult(False, error="Choose a different head or skin.")
                gvas.write(path, char.SerializeToString())
                return PatchResult(True, changes)
            except Exception as exc:
                return PatchResult(False, error=str(exc))
        if not (actions.get("unlock_all") or actions.get("unlock_all_cosmetics") or "unlock_selected" in actions):
            return PatchResult(False, error="That cosmetic change isn't available.")
        try:
            from . import oak_cosmetics
            gvas = GvasFile(path)
            if not is_profile_sg_type(gvas.sg_type):
                return PatchResult(False, error="Open a Wonderlands profile to unlock cosmetics")
            prof = OakProfile_pb2.Profile.FromString(gvas.protobuf)
            changes=oak_cosmetics.grant(prof,self.id,actions["unlock_selected"]) if "unlock_selected" in actions else oak_cosmetics.grant(prof,self.id)
            gvas.write(path, prof.SerializeToString())
            return PatchResult(True,changes)
        except Exception as exc:
            return PatchResult(False, error=str(exc))

    def export_verified(self, src: Path, dest: Path, *, user_id: str = "") -> PatchResult:
        try:
            shutil.copy2(src, dest)
            if not self.inspect(dest).ok:
                return PatchResult(False, error="verify failed")
            return PatchResult(True, ["Exported"])
        except Exception as e:
            return PatchResult(False, error=str(e))
