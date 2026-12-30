from __future__ import annotations

import shutil
import sys
from pathlib import Path
from typing import Any

from .bl3_xp import REQUIRED_XP
from .common import GameEngine, InspectResult, PatchResult, SaveCard
from .gvas_oak import GvasFile, is_profile_sg_type
from . import bl3_platforms, bl3_rack
from . import oak_currency as cur
from . import oak_items
from . import oak_maps
from . import bl3_progression

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "third_party"))

import OakSave_pb2  # type: ignore
import OakShared_pb2  # type: ignore
import OakProfile_pb2  # type: ignore


def _serial_str(raw) -> str:
    if isinstance(raw, (bytes, bytearray)):
        return raw.decode("latin1", errors="replace")
    return str(raw or "")


def _level_from_xp(xp: int) -> int:
    lvl = 0
    for req in REQUIRED_XP:
        if xp >= req:
            lvl += 1
        else:
            break
    return max(1, lvl)


def _item_raw(it) -> bytes:
    if isinstance(it, (bytes, bytearray)):
        return bytes(it)
    return bytes(getattr(it, "item_serial_number", b"") or b"")


def _set_item_raw(lst, index: int, raw: bytes) -> None:
    cur = lst[index]
    if isinstance(cur, (bytes, bytearray)):
        lst[index] = raw
    else:
        cur.item_serial_number = raw


def _mass_level_list(lst, level: int) -> int:
    n = 0
    for i, it in enumerate(lst):
        raw = _item_raw(it)
        patched = oak_items.set_level(raw, level)
        if patched and patched != raw:
            _set_item_raw(lst, i, patched)
            n += 1
    return n


def _mass_mayhem_list(lst, mayhem: int) -> int:
    n = 0
    for i, it in enumerate(lst):
        raw = _item_raw(it)
        patched = oak_items.set_mayhem(raw, mayhem)
        if patched and patched != raw:
            _set_item_raw(lst, i, patched)
            n += 1
    return n


def _level_indexes(lst, indexes: list[int], level: int) -> int:
    n = 0
    for idx in indexes:
        i = int(idx)
        if not (0 <= i < len(lst)):
            continue
        raw = _item_raw(lst[i])
        patched = oak_items.set_level(raw, level)
        if patched and patched != raw:
            _set_item_raw(lst, i, patched)
            n += 1
    return n


def _mayhem_indexes(lst, indexes: list[int], mayhem: int) -> int:
    n = 0
    for idx in indexes:
        i = int(idx)
        if not (0 <= i < len(lst)):
            continue
        raw = _item_raw(lst[i])
        patched = oak_items.set_mayhem(raw, mayhem)
        if patched and patched != raw:
            _set_item_raw(lst, i, patched)
            n += 1
    return n


def _replace_indexes(lst, indexes: list[int], code: str) -> int:
    raw = _decode_item_bytes(code)
    if not raw:
        return 0
    n = 0
    for idx in indexes:
        i = int(idx)
        if not (0 <= i < len(lst)):
            continue
        _set_item_raw(lst, i, raw)
        n += 1
    return n


def _items_from(msg, attr: str, limit: int | None = None) -> list[dict[str, Any]]:
    items = []
    for i, it in enumerate(list(getattr(msg, attr, []) or [])[:limit]):
        if isinstance(it, (bytes, bytearray)):
            raw = bytes(it)
            flags = 0
        else:
            raw = bytes(getattr(it, "item_serial_number", b"") or b"")
            flags = int(getattr(it, "flags", 0) or 0)
        # Keep raw bytes for enrich; also a latin1 view for display fallbacks
        items.append(
            {
                "index": i,
                "serial": raw,
                "flags": flags,
                "bag": attr,
            }
        )
    return items


def _append_serial(lst, raw: bytes, *, flags: int = 1) -> None:
    """Append to either repeated-bytes bank lists or InventoryItem message lists."""
    if len(lst) == 0:
        # Prefer bytes for modern profiles (bank/lost loot); message for character backpack
        try:
            lst.append(raw)
            return
        except Exception:
            pass
    sample = lst[0] if len(lst) else None
    if isinstance(sample, (bytes, bytearray)) or sample is None:
        try:
            lst.append(raw)
            return
        except TypeError:
            pass
    pickup = max((item.pickup_order_index for item in lst), default=-1) + 1
    lst.add(item_serial_number=raw, pickup_order_index=pickup, flags=flags)


def _decode_item_bytes(code: str) -> bytes:
    code = str(code).strip()
    if code.upper().startswith("BL3(") or code.upper().startswith("WL("):
        return oak_items.code_to_serial(code)
    # Prefer treating as BL3() if it looks like base64 of binary serial
    try:
        if all(c.isalnum() or c in "+/=" for c in code) and len(code) > 8:
            return oak_items.code_to_serial("BL3(" + code + ")")
    except Exception:
        pass
    return code.encode("latin1", errors="ignore")


def _equipped_rows(char, game="bl3", backpack=None):
    """Describe slots and attach slot badges to their backing inventory records."""
    if game == "ttwl":
        from .ttwl_progression import SLOT_NAMES as names
    else:
        names = oak_maps.slot_names()
    if backpack is None:
        backpack = [oak_items.enrich_item_row(item, prefix="WL" if game == "ttwl" else "BL3", game=game)
                    for item in _items_from(char, "inventory_items")]
    rows = []
    for i, eq in enumerate(char.equipped_inventory_list):
        idx = int(eq.inventory_list_index)
        slot = names.get(eq.slot_data_path.casefold(), f"Slot {i + 1}")
        item = backpack[idx] if 0 <= idx < len(backpack) else None
        row = {key: value for key, value in (item or {}).items() if key != "equip_options"}
        if item is not None:
            item.update(slot=slot, equip_slot=i, equipped=True)
        state = "locked" if not eq.enabled else "empty"
        row.update(index=i, bag="equipped", backpack_index=idx, equipped_slot=slot,
                   slot=slot, slot_key=eq.slot_data_path, enabled=bool(eq.enabled),
                   name=row.get("name") or row.get("label") or f"{slot} ({state})",
                   code=row.get("code", ""), serial=row.get("serial", ""), level=row.get("level"))
        row["label"] = row["name"]
        rows.append(row)
    return rows


def apply_inventory(path, ops, game, character_cls, profile_cls):
    try:
        gvas = GvasFile(path)
        profile = is_profile_sg_type(gvas.sg_type)
        msg = (profile_cls if profile else character_cls).FromString(gvas.protobuf)
        bags = ({"bank": msg.bank_inventory_list, "lost_loot": msg.lost_loot_inventory_list}
                if profile else {"backpack": msg.inventory_items})
        bag = ops.get("bag") or next(iter(bags))
        if bag == "gun_rack" or "rack_action" in ops:
            if game != "bl3" or profile:
                raise ValueError("The room rack requires a Borderlands 3 character.")
            message = bl3_rack.edit(msg, ops, _append_serial)
            gvas.write(path, msg.SerializeToString())
            saved = character_cls.FromString(GvasFile(path).protobuf)
            if saved != msg:
                raise ValueError("The room rack did not pass its check. Nothing was changed.")
            return PatchResult(True, [message])
        equipped = bag == "equipped" and not profile
        if not equipped and bag not in bags:
            raise ValueError("Choose a bag that can be edited.")
        if equipped and any(key in ops for key in ("add", "import_items", "move_to_bag", "copy_to_bag", "remove_indexes")):
            raise ValueError("Use the backpack for adding, moving or removing equipped items.")
        lst = bags["backpack" if equipped else bag]
        indexes = list(dict.fromkeys(int(i) for i in ops.get("remove_indexes", ops.get("indexes", []))))
        slots = msg.equipped_inventory_list if equipped else ()
        size = len(slots) if equipped else len(lst)
        if any(i < 0 or i >= size for i in indexes):
            raise ValueError("Your item selection is out of date. Select the items again.")
        if "equip_assignments" in ops:
            if profile or bag != "backpack":
                raise ValueError("Open a character backpack to restore a loadout")
            before = msg.SerializeToString()
            progression = bl3_progression
            if game == "ttwl":
                from . import ttwl_progression as progression
            for assignment in ops["equip_assignments"]:
                index = assignment["index"]
                if type(index) is not int or not 0 <= index < len(lst):
                    raise ValueError("Your items changed. Try the loadout again.")
                row = oak_items.enrich_item_row({"serial": _item_raw(lst[index])}, game=game)
                options = (progression.equipment_options(msg, row) if game == "ttwl"
                           else progression.equipment_options(msg, row.get("inventory_data_path")))
                bl3_progression.equip(msg, index, options, assignment["slot"])
            updated = msg.SerializeToString()
            if updated != before:
                gvas.write(path, updated)
            return PatchResult(True)
        if "equip_slot" in ops or ops.get("unequip"):
            if profile or game not in {"bl3", "ttwl"} or len(indexes) != 1:
                raise ValueError("Select one item on a character")
            index = indexes[0]
            if "expected_index" in ops:
                slot_id = index if equipped else int(ops["equip_slot"])
                if not 0 <= slot_id < len(msg.equipped_inventory_list) or (
                    msg.equipped_inventory_list[slot_id].inventory_list_index != ops["expected_index"]
                ):
                    raise ValueError("Equipment changed. Refresh the slot and try again.")
            if "expected_code" in ops:
                source = slots[index].inventory_list_index if equipped else index
                if not 0 <= source < len(lst) or _item_raw(lst[source]) != oak_items.validated_code(ops["expected_code"], game):
                    raise ValueError("This item changed. Refresh your equipment and try again.")
            if ops.get("unequip") and equipped:
                if not slots[index].enabled or not 0 <= slots[index].inventory_list_index < len(lst):
                    raise ValueError("Choose an occupied, unlocked slot.")
                bl3_progression.unequip(slots[index])
                message = "Unequipped item"
            elif "equip_slot" in ops and bag == "backpack":
                progression = bl3_progression
                if game == "ttwl":
                    from . import ttwl_progression as progression
                row = oak_items.enrich_item_row({"serial": _item_raw(lst[index])}, game=game)
                options = (progression.equipment_options(msg, row) if game == "ttwl"
                           else progression.equipment_options(msg, row.get("inventory_data_path")))
                name = bl3_progression.equip(msg, index, options, int(ops["equip_slot"]))
                message = f"Equipped item in {name}"
            else:
                raise ValueError("Select a backpack item to equip or an equipped item to unequip")
            gvas.write(path, msg.SerializeToString())
            return PatchResult(True, [message])
        if "mass_level" in ops or "mass_mayhem" in ops or ops.get("match_character_level"):
            indexes = list(range(size))
        if equipped:
            indexes = list(dict.fromkeys(slots[i].inventory_list_index for i in indexes if slots[i].enabled))
            indexes = [i for i in indexes if 0 <= i < len(lst)]
        records = [lst[i] for i in indexes]
        added = removed = updated = skipped = 0

        def change_level(raw, level):
            if not 1 <= int(level) <= 127:
                raise ValueError("Item level must be between 1 and 127")
            return oak_items.set_level(raw, int(level), game=game)

        imports = ops.get("import_items") or ([{"code": ops["add"]}] if ops.get("add") else [])
        for item in imports:
            raw = oak_items.validated_code(item.get("code") or item.get("serial"), game)
            if item.get("level") is not None:
                raw = change_level(raw, item["level"])
                if raw is None:
                    raise ValueError("Could not set the level of the imported item.")
            _append_serial(bags[item.get("bag") or bag], raw)
            added += 1
        target = ops.get("move_to_bag") or ops.get("copy_to_bag")
        if target or ops.get("duplicate"):
            if target and target not in bags:
                raise ValueError("Choose a bag that can be edited.")
            if target == bag:
                raise ValueError("Choose a different destination")
            for record in records:
                _append_serial(bags[target] if target else lst, _item_raw(record), flags=getattr(record, "flags", 1))
                added += 1
        if "remove_indexes" in ops or ops.get("move_to_bag"):
            if equipped:
                raise ValueError("Remove equipped gear from the Backpack view")
            deleted = set(indexes)
            if not profile:
                bl3_progression.remap_after_removal(msg, deleted)
            for index in sorted(deleted, reverse=True):
                del lst[index]
            removed = len(deleted)
        elif records:
            level = ops.get("set_level", ops.get("mass_level"))
            if ops.get("match_character_level"):
                if profile:
                    raise ValueError("Open a character to match its level")
                from bisect import bisect_right
                xp = REQUIRED_XP
                if game == "ttwl":
                    from .oak_maps import TTWL_REQUIRED_XP
                xp = TTWL_REQUIRED_XP
                level = max(1, bisect_right(xp, msg.experience_points))
            extra = ops.get("set_mayhem", ops.get("mass_mayhem"))
            replacement = oak_items.validated_code(ops["replace_code"], game) if "replace_code" in ops else None
            if replacement is not None and not profile:
                from .ttwl_progression import equipment_options as wonderlands_options

                occupied = {slot.inventory_list_index: index for index, slot in enumerate(msg.equipped_inventory_list)}
                new_item = oak_items.enrich_item_row({"serial": replacement}, game=game)
                choices = (wonderlands_options(msg, new_item) if game == "ttwl" else
                           bl3_progression.equipment_options(msg, new_item.get("inventory_data_path")))
                compatible = {option["value"] for option in choices}
                for index, record in zip(indexes, records):
                    if index in occupied and occupied[index] not in compatible:
                        previous = oak_items.enrich_item_row({"serial": _item_raw(record)}, game=game)
                        if new_item.get("inventory_data_path") != previous.get("inventory_data_path"):
                            raise ValueError("Unequip the item before replacing it with another gear type")
            for i, record in zip(indexes, records):
                raw = _item_raw(record)
                new = replacement
                if level is not None:
                    new = change_level(raw, level)
                if extra is not None:
                    extra = int(extra)
                    if game == "ttwl":
                        if not 0 <= extra <= 4:
                            raise ValueError("Wonderlands gear tier must be between 0 and 4")
                        ser = oak_items._parse(new or raw, game)
                        if ser.can_have_chaos_level():
                            ser.chaos_level = extra
                            new = ser.get_serial_number(orig_seed=True)
                    else:
                        if not 0 <= extra <= 10:
                            raise ValueError("Mayhem level must be between 0 and 10")
                        new = oak_items.set_mayhem(new or raw, extra, game)
                if "bonus_edit" in ops:
                    edited = oak_items.change_bonus(new or raw,ops["bonus_edit"],game)
                    if edited is None:
                        skipped += 1
                    elif edited != raw:
                        new = edited
                if "set_rerolls" in ops:
                    edited = oak_items.set_rerolls(new or raw, ops["set_rerolls"], game)
                    if edited is None:
                        skipped += 1
                    elif edited != raw:
                        new = edited
                flags_changed = False
                if hasattr(record, "flags"):
                    flags = record.flags
                    if ops.get("favorite") and ops.get("junk"):
                        raise ValueError("Choose either Favorite or Junk.")
                    if ops.get("favorite"):
                        flags &= ~4
                    if ops.get("junk"):
                        flags &= ~2
                    for name, bit in (("favorite", 2), ("junk", 4)):
                        if name in ops:
                            flags = (flags | bit) if ops[name] else (flags & ~bit)
                    flags_changed = flags != record.flags
                    record.flags = flags
                if new is not None:
                    _set_item_raw(lst, i, new)
                if new is not None or flags_changed:
                    updated += 1
        if not (added or removed or updated):
            if "bonus_edit" in ops:
                return PatchResult(False,error=f"Nothing to change. {skipped} item(s) can't use this bonus. The others already have it.")
            if "set_rerolls" in ops:
                return PatchResult(False, error=f"Nothing to change. {skipped} item(s) can't be rerolled. {len(records)-skipped} already have this count.")
            return PatchResult(False, error="No matching inventory changes")
        gvas.write(path, msg.SerializeToString())
        if "bonus_edit" in ops:
            return PatchResult(True,[f"Changed bonuses on {updated} item(s). {skipped} can't use this bonus."])
        if "set_rerolls" in ops:
            return PatchResult(True, [f"Set rerolls to {ops['set_rerolls']} on {updated} item(s). {skipped} can't be rerolled."])
        return PatchResult(True, [f"{bag.replace('_', ' ').title()}: {added} added, {removed} removed, {updated} updated"])
    except Exception as exc:
        return PatchResult(False, error=str(exc))


def _gun_rack_rows(char) -> list[dict[str, Any]]:
    rows = []
    rack = getattr(char, "crew_quarters_gun_rack", None)
    if rack is None:
        return rows
    for i, ent in enumerate(list(getattr(rack, "rack_save_data", []) or [])[:80]):
        raw = bytes(getattr(ent, "encrypted_serial_number", b"") or getattr(ent, "item_serial_number", b"") or b"")
        if not raw:
            continue
        enriched = oak_items.enrich_item_row({"index": i, "serial": raw}, prefix="BL3")
        bl3_rack.describe(enriched, ent)
        rows.append(enriched)
    return rows


class BL3Engine(GameEngine):
    id = "bl3"
    title = "Borderlands 3"
    default_rel_paths = (r"My Games\Borderlands 3\Saved\SaveGames",)
    item_bags = ("backpack", "bank", "lost_loot", "equipped", "gun_rack")
    character_bags = ("backpack", "equipped", "gun_rack")
    profile_bags = ("bank", "lost_loot")
    _code_prefix = "BL3"
    _oak_game = "bl3"
    max_character_level = 72
    currency_label = "Money"
    premium_currency_label = "Eridium"
    mayhem_label = "Mayhem"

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
                "convert": True,
                "convert_modes": [list(pair) for pair in bl3_platforms.visible_convert_modes()],
                "platforms": (
                    ["pc", "ps4", "switch"]
                    if __import__("config", fromlist=["FEATURE_SWITCH_UI"]).FEATURE_SWITCH_UI
                    else ["pc", "ps4"]
                ),
                "character_mayhem": True,
                "simple_presets": [
                    "max_money",
                    "max_premium",
                    "max_skills",
                    "max_backpack",
                    "max_ammo_sdus_bl3",
                    "refill_ammo_bl3",
                    "unlock_slots_bl3",
                    "unlock_mayhem",
                    "unlock_tvhm_bl3",
                    "items_to_level",
                ],
                "extra_column": "Mh",
                "code_label": "Item code",
                "notes": "Select items to change their level or Mayhem, mark them, or replace their code.",
            }
        )
        return caps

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
                    name = getattr(char, "preferred_character_name", "") or sav.stem
                    lvl = _level_from_xp(int(char.experience_points or 0))
                    label = f"{name}  ·  Lv {lvl}"
                    subtitle = f"{sav.name} · {folder.name}"
                except Exception:
                    pass
                cards.append(SaveCard(self.id, "character", str(sav), label, subtitle))
        return cards

    def detect_platform(self, path: Path, *, user_id: str = "") -> dict[str, Any]:
        return bl3_platforms.detect_platform(path)

    def inspect(self, path: Path, *, user_id: str = "") -> InspectResult:
        try:
            platform_report = bl3_platforms.detect_platform(path)
            if platform_report.get("openError"):
                return InspectResult(False, self.id, platform_report.get("kind","character"), str(path),
                                     error=f"{platform_report['summary']} {platform_report['reason']}")
            platform = str(platform_report.get("platform") or "pc")
            from config import FEATURE_SWITCH_UI

            if platform == "switch" and not FEATURE_SWITCH_UI:
                # Portable build: hide Switch-facing labels; keep item-safety from serial probe.
                unsafe = not bool(platform_report.get("itemEditSafe", False))
                platform = "pc"
                platform_report = {
                    **platform_report,
                    "platform": "pc",
                    "summary": "Borderlands 3 save",
                    "reason": (
                        "Borderlands 3 save. Some items are newer than Studio knows about, so their parts may not all be shown."
                        if unsafe else
                        "Borderlands 3 save"
                    ),
                    "warnings": (
                        [
                            "Some items are newer than Studio knows about. You may not be able to edit all their parts."
                        ]
                        if unsafe
                        else []
                    ),
                }
            gvas = GvasFile(path)
            if is_profile_sg_type(gvas.sg_type):
                prof = OakProfile_pb2.Profile()
                prof.ParseFromString(gvas.protobuf)
                bank = [
                    oak_items.enrich_item_row(it, prefix=self._code_prefix, game=self._oak_game)
                    for it in _items_from(prof, "bank_inventory_list")
                ]
                for it in bank:
                    it["bag"] = "bank"
                lost = [
                    oak_items.enrich_item_row(it, prefix=self._code_prefix, game=self._oak_game)
                    for it in _items_from(prof, "lost_loot_inventory_list")
                ]
                for it in lost:
                    it["bag"] = "lost_loot"
                gr = getattr(prof, "guardian_rank", None)
                gr_val = 0
                try:
                    if gr is None:
                        gr_val = 0
                    elif isinstance(gr, (int, float)):
                        gr_val = int(gr)
                    else:
                        gr_val = int(getattr(gr, "guardian_rank", 0) or getattr(gr, "rank", 0) or 0)
                except Exception:
                    gr_val = 0
                summary = {
                    "kind": "profile",
                    "bank_items": len(bank),
                    "lost_loot": len(lost),
                    "guardian_rank": gr_val,
                    "build": gvas.build_id,
                    "bags": list(self.profile_bags),
                    "sibling_hint": "profile",
                    "platform": platform,
                    "itemEditSafe": bool(platform_report.get("itemEditSafe", platform != "switch")),
                    "platformReason": platform_report.get("reason") or "",
                    "platformWarnings": list(platform_report.get("warnings") or []),
                }
                unsupported = list(platform_report.get("warnings") or []) if platform == "switch" else []
                return InspectResult(
                    True, self.id, "profile", str(path), summary, bank + lost, unsupported=unsupported
                )
            char = OakSave_pb2.Character()
            char.ParseFromString(gvas.protobuf)
            xp = int(char.experience_points or 0)
            level = _level_from_xp(xp)
            items = [
                oak_items.enrich_item_row(it, prefix=self._code_prefix, game=self._oak_game)
                for it in _items_from(char, "inventory_items")
            ]
            for it in items:
                it["bag"] = "backpack"
                it["equip_options"] = bl3_progression.equipment_options(char, it.get("inventory_data_path"))
                it["rack_target"] = bl3_rack.target(it)
            items.extend(_equipped_rows(char, backpack=items))
            items.extend(_gun_rack_rows(char))
            active = char.last_play_through_index
            states = char.game_state_save_data_for_playthrough
            summary = {
                "kind": "character",
                "name": getattr(char, "preferred_character_name", "") or path.stem,
                "level": level,
                "experience_points": xp,
                "money": cur.get_currency(char, cur.MONEY_HASH),
                "eridium": cur.get_currency(char, cur.ERIDIUM_HASH),
                "skill_points": char.ability_data.ability_points,
                "item_count": len(char.inventory_items),
                "character_class": oak_maps.class_name(char.player_class_data.player_class_path),
                "class_path": char.player_class_data.player_class_path,
                "class_choices": __import__("engines.oak_classes", fromlist=["class_choices"]).class_choices("bl3", char.player_class_data.player_class_path),
                "save_guid": char.save_game_guid,
                "save_game_id": char.save_game_id,
                "mayhem_level": states[active].mayhem_level if 0 <= active < len(states) else char.mayhem_level,
                "playthroughs_completed": int(getattr(char, "playthroughs_completed", 0) or 0),
                "time_played_seconds": int(getattr(char, "time_played_seconds", 0) or 0),
                "build": gvas.build_id,
                "bags": list(self.character_bags),
                "sibling_profile": str(self.find_sibling_profile(path) or ""),
                "platform": platform,
                "itemEditSafe": bool(platform_report.get("itemEditSafe", platform != "switch")),
                "platformReason": platform_report.get("reason") or "",
                "platformWarnings": list(platform_report.get("warnings") or []),
            }
            unsupported = list(platform_report.get("warnings") or []) if platform == "switch" else []
            return InspectResult(
                True, self.id, "character", str(path), summary, items, unsupported=unsupported
            )
        except Exception as e:
            return InspectResult(False, self.id, "character", str(path), error=str(e))

    def apply_items(self, path: Path, ops: dict[str, Any], *, user_id: str = "") -> PatchResult:
        return apply_inventory(path, ops, "bl3", OakSave_pb2.Character, OakProfile_pb2.Profile)

    def read_campaign(self, path):
        from . import oak_campaign

        return oak_campaign.read(path, self.id)

    def apply_campaign(self, path, changes, *, user_id=""):
        from . import oak_campaign

        return oak_campaign.apply(path, self.id, changes)

    def apply_simple(self, path: Path, actions: dict[str, Any], *, user_id: str = "") -> PatchResult:
        changes: list[str] = []
        try:
            gvas = GvasFile(path)
            if is_profile_sg_type(gvas.sg_type):
                prof = OakProfile_pb2.Profile()
                prof.ParseFromString(gvas.protobuf)
                if actions.get("max_profile_sdus_bl3") or actions.get("max_science_bl3"):
                    if actions.get("max_profile_sdus_bl3"):
                        for sdu, asset in oak_maps.PSDU_TO_PSDUOBJ.items():
                            bl3_progression.set_sdu(prof.profile_sdu_list, asset, oak_maps.PSDU_TO_MAX[sdu])
                        changes.append("Maxed bank and lost loot upgrades")
                    if actions.get("max_science_bl3"):
                        prof.CitizenScienceLevelProgression[:] = list(oak_maps.SCIENCE_LEVELS)
                        prof.bCitizenScienceHasSeenIntroVideo = True
                        prof.bCitizenScienceTutorialDone = True
                        changes.append("Maxed Borderlands Science progression")
                if actions.get("clear_lost_loot"):
                    n = len(prof.lost_loot_inventory_list)
                    del prof.lost_loot_inventory_list[:]
                    changes.append(f"Cleared {n} lost-loot items")
                if actions.get("add_item_code"):
                    code = str(actions["add_item_code"]).strip()
                    if code:
                        raw = _decode_item_bytes(code)
                        if actions.get("import_item_level") is not None:
                            patched = oak_items.set_level(raw, int(actions["import_item_level"]))
                            if patched:
                                raw = patched
                        target = str(actions.get("add_item_bag") or "bank")
                        lst_name = "lost_loot_inventory_list" if target == "lost_loot" else "bank_inventory_list"
                        lst = getattr(prof, lst_name)
                        _append_serial(lst, raw, flags=1)
                        changes.append(f"Added item to {lst_name}")
                if "remove_item_index" in actions:
                    idx = int(actions["remove_item_index"])
                    bag = str(actions.get("remove_item_bag") or "bank")
                    lst_name = {
                        "bank": "bank_inventory_list",
                        "bank_inventory_list": "bank_inventory_list",
                        "lost_loot": "lost_loot_inventory_list",
                        "lost_loot_inventory_list": "lost_loot_inventory_list",
                    }.get(bag, "bank_inventory_list")
                    lst = getattr(prof, lst_name, None)
                    if lst is not None and 0 <= idx < len(lst):
                        del lst[idx]
                        changes.append(f"Removed an item from {lst_name}")
                if "set_item_levels" in actions:
                    info = actions["set_item_levels"]
                    bag = str(info.get("bag") or "bank")
                    lst_name = "lost_loot_inventory_list" if bag == "lost_loot" else "bank_inventory_list"
                    n = _level_indexes(getattr(prof, lst_name), list(info.get("indexes") or []), int(info["level"]))
                    changes.append(f"Set level on {n} selected {lst_name} item(s)")
                if "set_item_mayhems" in actions:
                    info = actions["set_item_mayhems"]
                    bag = str(info.get("bag") or "bank")
                    lst_name = "lost_loot_inventory_list" if bag == "lost_loot" else "bank_inventory_list"
                    n = _mayhem_indexes(getattr(prof, lst_name), list(info.get("indexes") or []), int(info["mayhem"]))
                    changes.append(f"Set mayhem on {n} selected {lst_name} item(s)")
                if "replace_item_codes" in actions:
                    info = actions["replace_item_codes"]
                    bag = str(info.get("bag") or "bank")
                    lst_name = "lost_loot_inventory_list" if bag == "lost_loot" else "bank_inventory_list"
                    n = _replace_indexes(getattr(prof, lst_name), list(info.get("indexes") or []), str(info.get("code") or ""))
                    changes.append(f"Replaced {n} selected {lst_name} item(s)")
                if "mass_item_level" in actions or actions.get("items_to_level"):
                    lvl = int(actions.get("mass_item_level") or 50)
                    bag = str(actions.get("mass_item_bag") or "bank")
                    lst_name = "lost_loot_inventory_list" if bag == "lost_loot" else "bank_inventory_list"
                    n = _mass_level_list(getattr(prof, lst_name), lvl)
                    changes.append(f"Set {n} {lst_name} item level(s) → {lvl}")
                if "mass_item_mayhem" in actions:
                    n = _mass_mayhem_list(prof.bank_inventory_list, int(actions["mass_item_mayhem"]))
                    changes.append(f"Set mayhem on {n} bank item(s)")
                if actions.get("unlock_all_cosmetics"):
                    from . import oak_cosmetics

                    changes.extend(oak_cosmetics.unlock_all_profile(prof))
                gvas.write(path, prof.SerializeToString())
                if not self.inspect(path).ok:
                    return PatchResult(False, error="The edited profile could not be opened again.")
                return PatchResult(True, changes or ["Profile saved"])

            char = OakSave_pb2.Character()
            char.ParseFromString(gvas.protobuf)
            if actions.get("randomize_guid"):
                import uuid
                char.save_game_guid = uuid.uuid4().hex.upper()
                changes.append("Gave this character a new ID")
            if "set_name" in actions and actions["set_name"] is not None:
                char.preferred_character_name = str(actions["set_name"])[:32]
                changes.append(f"Name → {char.preferred_character_name}")
            if "set_class" in actions:
                from .oak_classes import change_bl3_class
                changes.extend(change_bl3_class(char, str(actions["set_class"])))
            if "set_save_guid" in actions:
                guid = str(actions["set_save_guid"]).strip().replace("-", "").upper()
                if len(guid) != 32 or any(ch not in "0123456789ABCDEF" for ch in guid):
                    raise ValueError("The save ID must be 32 characters, using 0-9 and A-F.")
                char.save_game_guid = guid
                changes.append("Updated save ID")
            if "set_save_game_id" in actions:
                slot = int(actions["set_save_game_id"])
                if not 0 <= slot <= 2_147_483_647:
                    raise ValueError("Save slot must be a whole number, zero or more.")
                char.save_game_id = slot
                changes.append(f"Save slot → {slot}")
            if "set_level" in actions:
                lvl = max(1, min(len(REQUIRED_XP), int(actions["set_level"])))
                char.experience_points = REQUIRED_XP[lvl - 1]
                bl3_progression.sync_character_level(char, lvl)
                changes.append(f"Level → {lvl}")
            if "set_money" in actions:
                cur.set_currency(char, cur.MONEY_HASH, int(actions["set_money"]), OakShared_pb2)
                changes.append(f"Money → {int(actions['set_money'])}")
            elif actions.get("max_money"):
                cur.set_currency(char, cur.MONEY_HASH, 99_999_999, OakShared_pb2)
                changes.append("Money maximized")
            if "set_eridium" in actions:
                cur.set_currency(char, cur.ERIDIUM_HASH, int(actions["set_eridium"]), OakShared_pb2)
                changes.append(f"Eridium → {int(actions['set_eridium'])}")
            elif actions.get("max_eridium"):
                cur.set_currency(char, cur.ERIDIUM_HASH, 99_999, OakShared_pb2)
                changes.append("Eridium maximized")
            if "set_skill_points" in actions or actions.get("max_skill_points"):
                char.ability_data.ability_points = int(actions.get("set_skill_points", 999))
                changes.append("Updated skill points")
            changes.extend(bl3_progression.apply_character(char, actions))
            if "set_mayhem" in actions or actions.get("unlock_mayhem"):
                value = int(actions.get("set_mayhem", 10))
                if not 0 <= value <= 11:
                    raise ValueError("Character Mayhem must be between 0 and 11.")
                char.mayhem_level = value
                states = char.game_state_save_data_for_playthrough
                active = max(0, char.last_play_through_index)
                if active >= max(2, len(states)):
                    raise ValueError("Check the active playthrough before editing Mayhem.")
                while len(states) <= active:
                    states.add()
                states[active].mayhem_level = value
                if value:
                    bl3_progression.unlock_challenge(char, oak_maps.MAYHEM_CHALLENGE)
                changes.append(f"Mayhem → {value}")
            if actions.get("unlock_tvhm") and hasattr(char, "playthroughs_completed"):
                char.playthroughs_completed = max(int(char.playthroughs_completed or 0), 1)
                changes.append("At least one playthrough completed")
            if actions.get("add_item_code"):
                code = str(actions["add_item_code"]).strip()
                if code:
                    raw = _decode_item_bytes(code)
                    if actions.get("import_item_level") is not None:
                        patched = oak_items.set_level(raw, int(actions["import_item_level"]))
                        if patched:
                            raw = patched
                    # flags=1 = in backpack, not equipped (avoids invisible/equipped bugs)
                    char.inventory_items.add(
                        item_serial_number=raw,
                        pickup_order_index=len(char.inventory_items),
                        flags=1,
                    )
                    changes.append("Added item code to backpack")
            if "remove_item_index" in actions:
                idx = int(actions["remove_item_index"])
                bag = str(actions.get("remove_item_bag") or "backpack")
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
                    changes.append("Removed a backpack item")
            if "set_item_levels" in actions:
                info = actions["set_item_levels"]
                n = _level_indexes(char.inventory_items, list(info.get("indexes") or []), int(info["level"]))
                changes.append(f"Set level on {n} selected backpack item(s)")
            if "set_item_mayhems" in actions:
                info = actions["set_item_mayhems"]
                n = _mayhem_indexes(char.inventory_items, list(info.get("indexes") or []), int(info["mayhem"]))
                changes.append(f"Set mayhem on {n} selected backpack item(s)")
            if "replace_item_codes" in actions:
                info = actions["replace_item_codes"]
                n = _replace_indexes(char.inventory_items, list(info.get("indexes") or []), str(info.get("code") or ""))
                changes.append(f"Replaced {n} selected backpack item(s)")
            if "mass_item_level" in actions or actions.get("items_to_level") or actions.get("make_items_match_level"):
                if actions.get("items_to_level") or actions.get("make_items_match_level"):
                    lvl = _level_from_xp(int(char.experience_points or 0))
                else:
                    lvl = int(actions["mass_item_level"])
                n = _mass_level_list(char.inventory_items, lvl)
                changes.append(f"Set {n} backpack item level(s) → {lvl}")
            if "mass_item_mayhem" in actions:
                n = _mass_mayhem_list(char.inventory_items, int(actions["mass_item_mayhem"]))
                changes.append(f"Set mayhem on {n} backpack item(s)")
            gvas.write(path, char.SerializeToString())
            if not self.inspect(path).ok:
                return PatchResult(False, error="The edited save could not be opened again.")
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
        if "unlock_selected" in actions:
            from . import oak_cosmetics
            try:
                gvas=GvasFile(path)
                if not is_profile_sg_type(gvas.sg_type):
                    return PatchResult(False,error="Open a Borderlands 3 profile to unlock cosmetics.")
                prof=OakProfile_pb2.Profile.FromString(gvas.protobuf)
                changes=oak_cosmetics.grant(prof,self.id,actions["unlock_selected"])
                gvas.write(path,prof.SerializeToString())
                return PatchResult(True,changes)
            except Exception as exc:
                return PatchResult(False,error=str(exc))
        if actions.get("unlock_all") or actions.get("unlock_all_cosmetics"):
            return self.apply_simple(path, {"unlock_all_cosmetics": True}, user_id=user_id)
        if "selected_head" in actions or "selected_skin" in actions:
            from . import oak_cosmetics
            try:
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
        return PatchResult(False, error="That cosmetic change isn't available.")

    def export_verified(self, src: Path, dest: Path, *, user_id: str = "") -> PatchResult:
        try:
            shutil.copy2(src, dest)
            if not self.inspect(dest).ok:
                return PatchResult(False, error="verify failed")
            return PatchResult(True, ["Exported"])
        except Exception as e:
            return PatchResult(False, error=str(e))

    def convert(self, src: Path, dest: Path, *, from_id: str, to_id: str, mode: str) -> PatchResult:
        try:
            source_platform = "pc"
            try:
                source_platform = str(self.detect_platform(src).get("platform") or "pc")
            except Exception:
                source_platform = "pc"
            result = bl3_platforms.convert_payload(
                src, dest, mode=mode or "auto", source_platform=source_platform
            )
            if not self.inspect(dest).ok:
                return PatchResult(False, error="converted file failed inspect")
            return PatchResult(True, list(result.get("changes") or ["Converted"]))
        except Exception as e:
            return PatchResult(False, error=str(e))
