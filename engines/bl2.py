from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path
from typing import Any

from .common import GameEngine, InspectResult, PatchResult, SaveCard

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "third_party"))

WEAPON_SLOTS = ("Up", "Down", "Left", "Right")
ITEM_MARKS = ("Junk", "Normal", "Favorite")
BL2_CURRENCIES = {"seraph": (2, "Seraph Crystals"), "torgue": (4, "Torgue Tokens")}
# Willow's virtual item serial for save expansion records.
VIRTUAL_ITEM = bytes.fromhex("0700000000392aff") + bytes(32)


def _field(data, key, default=0):
    return data.get(key, [[0, default]])[0][1]


class BL2Engine(GameEngine):
    id = "bl2"
    title = "Borderlands 2"
    default_rel_paths = (r"My Games\Borderlands 2\WillowGame\SaveData",)
    game_name = "BL2"
    item_name_game = "BL2"
    item_bags = ("backpack", "bank")
    character_bags = ("backpack", "bank")
    profile_bags = ("stash",)
    profile_filename_hints = ("profile.bin", "UserProfile.dat", "ProfileData", "ArbutusUserProfile.dat")
    item_prefix = "BL2"
    max_character_level = 80
    writable_character_level = 99999
    premium_currency_label = "Eridium"

    def editor_caps(self):
        caps = {**super().editor_caps(), "parts_edit": True, "code_label": self.item_prefix + " code",
                "simple_presets": ["max_money", "max_premium", "max_skills", "max_backpack", "unlock_tvhm",
                                   "items_to_level"]}
        caps.update(favorite=True, junk=True, writable_character_level=self.writable_character_level)
        if self.id == "bl2":
            caps["simple_presets"].extend(["unlock_uvhm_bl2", "unlock_slots_bl2", "max_ammo_bl2",
                                          "refill_ammo_bl2", "max_bank_bl2"])
        if self.id == "tps":
            from .tps_progression import PRESETS

            caps["simple_presets"].extend(PRESETS)
        return caps

    def list_saves(self, root: Path) -> list[SaveCard]:
        cards: list[SaveCard] = []
        folders = [root, *(p for p in root.iterdir() if p.is_dir())] if root.is_dir() else []
        for folder in folders:
            for sav in sorted(folder.glob("*.sav")):
                label, subtitle = sav.stem, folder.name
                try:
                    from engines.willow_wire import decode_player, read_protobuf

                    player = read_protobuf(decode_player(sav.read_bytes()))
                    appearance = read_protobuf(player.get(19, [[2, b""]])[0][1])
                    name = appearance.get(1, [[2, b""]])[0][1]
                    if isinstance(name, bytes):
                        name = name.decode("utf-8", "replace").strip()
                    level = player.get(2, [[0, 0]])[0][1]
                    if name:
                        label = str(name)
                    subtitle = f"Level {level} · {sav.name}"
                except Exception:
                    pass
                cards.append(SaveCard(self.id, "character", str(sav), label, subtitle))
            for pattern in ("profile.bin", "UserProfile.dat", "ProfileData", "ArbutusUserProfile.dat"):
                for prof in sorted(folder.glob(pattern)):
                    cards.append(SaveCard(self.id, "profile", str(prof), "Account profile", prof.name))
        return cards

    def _load_inventory(self, path):
        from engines.willow_codec import WillowCodec as BaseApp
        from engines.willow_wire import read_protobuf
        from .willow_items import serial_codec

        app = serial_codec(self.game_name)
        player = read_protobuf(BaseApp.unwrap_player_data(path.read_bytes()))
        slots = {"backpack": [], "bank": []}
        for field, bag in ((53, "backpack"), (54, "backpack"), (41, "bank")):
            for index, record in enumerate(player.get(field, [])):
                entry = read_protobuf(record[1])
                _, values, _ = app.unwrap_item(entry[1][0][1])
                if values[0] == 255 and all(value == 0 for value in values[1:]):
                    continue
                slots[bag].append((field, index, entry))
        return player, slots

    def _app(self, args):
        from .willow_codec import WillowCodec
        return WillowCodec(self.id)

    def _commit_character(self, path: Path, raw: bytes, *, before: bytes, hybrid: bool = False, mission_edits=None, run_copy=None) -> None:
        from .playthrough_guard import require_kept, require_same

        if hybrid:
            require_kept(before, raw)
        elif run_copy:
            from .playthrough_guard import require_run_copy
            require_run_copy(before, raw, run_copy)
        elif mission_edits:
            from .playthrough_guard import require_mission_edits
            require_mission_edits(before, raw, mission_edits)
        else:
            require_same(before, raw)
        path.write_bytes(raw)

    def inspect(self, path: Path, *, user_id: str = "") -> InspectResult:
        from .willow_profile import is_profile_path

        if is_profile_path(path):
            try:
                from . import willow_profile as wp

                summary = wp.summarize(path)
                summary["size"] = path.stat().st_size
                summary["parser"] = "willow_profile"
                items = wp.list_stash_items(path, self.item_name_game)
                summary["item_count"] = len(items)
                return InspectResult(True, self.id, "profile", str(path), summary, items)
            except Exception as e:
                return InspectResult(
                    False,
                    self.id,
                    "profile",
                    str(path),
                    {"kind": "profile", "size": path.stat().st_size},
                    error=str(e),
                )
        try:
            from engines.willow_wire import read_protobuf, read_repeated_protobuf_value
            from .willow_items import enrich_code, format_code

            player, slots = self._load_inventory(path)
            appearance = read_protobuf(player.get(19, [[2, b""]])[0][1])
            name = appearance.get(1, [[2, b""]])[0][1]
            currency = read_repeated_protobuf_value(player.get(6, [[2, b""]])[0][1], 0)
            rows = [
                {**enrich_code(format_code(entry[1][0][1], self.game_name), game=self.item_name_game),
                 "index": index, "bag": bag}
                for bag, entries in slots.items()
                for index, (_, _, entry) in enumerate(entries)
            ]
            summary = {}
            if self.id in {"bl2", "tps", "aodk"}:
                from . import tps_progression

                sizes = read_protobuf(_field(player, 13, b""))
                character_class = _field(player, 1, b"").decode("utf-8", errors="replace")
                weapon_slots = max(0, min(len(WEAPON_SLOTS), _field(sizes, 2, 2)))
                options = [{"value": slot, "label": direction}
                           for slot, direction in enumerate(WEAPON_SLOTS[:weapon_slots], 1)]
                for row, (field, _, entry) in zip(rows, slots["backpack"]):
                    if field == 53:
                        row["quantity"] = _field(entry, 2, 1)
                    mark = _field(entry, 3 if field == 54 else 4, 1)
                    row["mark"] = ITEM_MARKS[mark] if 0 <= mark < len(ITEM_MARKS) else str(mark)
                    if field == 54:
                        slot = _field(entry, 2)
                        row["equip_options"] = options
                        row["equip_slot"] = slot
                        row["equipped_slot"] = WEAPON_SLOTS[slot - 1] if 1 <= slot <= len(WEAPON_SLOTS) else ""
                    else:
                        choice = tps_progression.gear_slot(row.get("type_name"), character_class, game=self.id)
                        if choice:
                            value, label = choice
                            row["equip_options"] = [{"value": value, "label": label}]
                            if _field(entry, 3):
                                row.update(equip_slot=value, equipped_slot=label)
                        elif _field(entry, 3):
                            row.update(equip_slot=1, equipped_slot="Gear")
                tree = tps_progression.player_skill_tree(player,"tps" if self.id=="tps" else "bl2")
                from .willow_classes import class_choices
                summary.update(
                    character_class=(tree or {}).get("name") or character_class.rsplit("_",1)[-1],
                    class_path=character_class,
                    class_choices=class_choices(self.id, character_class),
                    backpack=_field(sizes, 1, 12), bank_capacity=_field(player, 56, 6),
                    bank_items=len(slots["bank"]), weapon_slots=weapon_slots,
                )
                if self.id == "bl2":
                    summary.update(overpower_level=self._op_level(player),sdus=tps_progression.bl2_upgrades(player),
                                   seraph=currency[2] if len(currency) > 2 else 0,
                                   torgue=currency[4] if len(currency) > 4 else 0)
                elif self.id == "aodk":
                    summary.update(seraph=currency[2] if len(currency) > 2 else 0)
                    if 36 in player:
                        summary.update(sdus=tps_progression.bl2_upgrades(player))
                if self.id == "tps":
                    summary.update(tps_progression.summary(player))
                if self.id in {"bl2", "tps"}:
                    from .willow_vehicles import unlock_choices
                    summary["vehicle_unlocks"] = unlock_choices(player, self.id)
            return InspectResult(True, self.id, "character", str(path), {
                **summary,
                "name": name.decode("utf-8", errors="replace"),
                "level": player.get(2, [[0, 1]])[0][1],
                "skill_points": player.get(4, [[0, 0]])[0][1],
                "money": currency[0] if currency else 0,
                "eridium": currency[1] if len(currency) > 1 else 0,
                "item_count": len(rows),
                "bags": list(self.character_bags),
                "sibling_profile": str(self.find_sibling_profile(path) or ""),
            }, rows)
        except Exception as exc:
            return InspectResult(False, self.id, "character", str(path), error=str(exc))

    def _op_record(self, player):
        from engines.willow_wire import read_protobuf
        from .willow_items import serial_codec

        codec = serial_codec(self.game_name)
        for record in player.get(53, []):
            entry = read_protobuf(record[1])
            encoded = -_field(entry, 2)
            if encoded & 255 != 4:
                continue
            _, values, _ = codec.unwrap_item(_field(entry, 1))
            if values[0] == 255 and all(value == 0 for value in values[1:]):
                return record, entry
        return None, None

    def _op_level(self, player):
        _, entry = self._op_record(player)
        return (-_field(entry, 2) >> 8) & 0x7FFFFF if entry else 0

    def read_campaign(self, path):
        from .willow_campaign import Campaign

        return Campaign(path.read_bytes(), self.id, self._app([str(path), "-q"])).snapshot()

    def apply_campaign(self, path, changes, *, user_id=""):
        from .willow_campaign import Campaign

        try:
            before = path.read_bytes()
            model = Campaign(before, self.id, self._app([str(path), "-q"]))
            updated = model.apply(changes)
            hybrid = "bl2_hybrid" in changes or "tps_hybrid" in changes
            self._commit_character(path, updated, before=before, hybrid=hybrid, mission_edits=changes.get("missions"),
                                   run_copy=changes.get("copy_playthrough"))
            label = "Created Borderlands 2 hybrid save" if "bl2_hybrid" in changes else "Created Pre-Sequel hybrid save" if "tps_hybrid" in changes else f"Updated {self.title} campaign"
            return PatchResult(True, [label])
        except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
            return PatchResult(False, error=str(exc))

    def apply_simple(self, path: Path, actions: dict[str, Any], *, user_id: str = "") -> PatchResult:
        from .willow_profile import is_profile_path

        if is_profile_path(path):
            try:
                from . import willow_profile as wp

                changes = wp.apply_profile_actions(path, actions)
                return PatchResult(bool(changes), changes or [], error="" if changes else "No profile changes were made.")
            except Exception as e:
                return PatchResult(False, error=str(e))
        try:
            before = path.read_bytes()
            result, changes = self._app([]).edit_character(before,actions)
            if changes:
                self._commit_character(path,result,before=before)
            if actions.get("add_item_code"):
                bag = actions.get("add_item_bag") or "backpack"
                result = self.apply_items(path, {"add": actions["add_item_code"], "bag": bag})
                if not result.ok:
                    return result
                changes.extend(result.changes)
            if "mass_item_level" in actions:
                result = self.apply_items(path, {"mass_level": actions["mass_item_level"],
                                                "bag": actions.get("mass_item_bag") or "backpack"})
                if not result.ok:
                    return result
                changes.extend(result.changes)
            elif actions.get("items_to_level") or actions.get("make_items_match_level"):
                for bag in self.character_bags:
                    if self.list_items(path, bag=bag):
                        result = self.apply_items(path, {"match_character_level": True, "bag": bag})
                        if not result.ok:
                            return result
                        changes.extend(result.changes)
            edit_points = "set_skill_points" in actions or actions.get("max_skill_points")
            edit_currencies = (
                (self.id == "bl2" and any(f"set_{key}" in actions for key in BL2_CURRENCIES))
                or (self.id == "aodk" and "set_seraph" in actions)
            )
            unlock_uvhm = self.id == "bl2" and actions.get("unlock_uvhm_bl2")
            edit_op = self.id == "bl2" and "set_overpower" in actions
            edit_bl2_sdus = self.id in {"bl2", "aodk"} and (
                "bl2_sdu_ranks" in actions or "aodk_sdu_ranks" in actions
            )
            edit_class = "set_class" in actions
            edit_vehicles = "vehicle_unlocks" in actions
            edit_tps = False
            if self.id == "tps":
                from . import tps_progression

                edit_tps = tps_progression.has_actions(actions)
            if edit_points or edit_currencies or edit_op or edit_tps or edit_bl2_sdus or unlock_uvhm or edit_class or edit_vehicles:
                from engines.willow_codec import WillowCodec as BaseApp
                from engines.willow_wire import (read_protobuf, read_repeated_protobuf_value,
                                                  write_protobuf, write_repeated_protobuf_value)

                player = read_protobuf(BaseApp.unwrap_player_data(path.read_bytes()))
                if edit_points:
                    points = int(actions.get("set_skill_points", 999))
                    if not 0 <= points <= 2_147_483_647:
                        raise ValueError("Skill points must be a whole number, zero or more.")
                    player[4] = [[0, points]]
                    changes.append(f"Skill points: {points}")
                if edit_currencies:
                    currency = read_repeated_protobuf_value(_field(player, 6, b""), 0)
                    currency.extend([0] * max(0, 5 - len(currency)))
                    currencies = BL2_CURRENCIES if self.id == "bl2" else {"seraph": (2, "Seraph Crystals")}
                    for key, (position, label) in currencies.items():
                        if f"set_{key}" in actions:
                            value = int(actions[f"set_{key}"])
                            if not 0 <= value <= 2_147_483_647:
                                raise ValueError(f"{label} must be a whole number, zero or more.")
                            currency[position] = value
                            changes.append(f"{label}: {value}")
                    player[6] = [[2, write_repeated_protobuf_value(currency, 0)]]
                if unlock_uvhm:
                    from .bl2_hybrid import counters, set_counters
                    completed, active = counters(player)
                    if completed < 2:
                        set_counters(player, 2, active)
                    changes.append("Unlocked Ultimate Vault Hunter Mode")
                if edit_op:
                    op_level = int(actions["set_overpower"])
                    if not 0 <= op_level <= 10:
                        raise ValueError("Overpower level must be between 0 and 10")
                    record, entry = self._op_record(player)
                    if record is None:
                        # The virtual inventory item identifies Overpower with quantity tag 4.
                        entry = {1: [[2, VIRTUAL_ITEM]], 3: [[0, 0]], 4: [[0, 0]]}
                        record = [2, b""]
                        player.setdefault(53, []).append(record)
                    entry[2] = [[0, (1 << 64) - (4 | (op_level << 8))]]
                    record[1] = write_protobuf(entry)
                    if op_level and self.id == "bl2":
                        from .bl2_hybrid import counters, set_counters
                        completed, active = counters(player)
                        if completed < 2:
                            set_counters(player, 2, active)
                    elif op_level and _field(player, 7) < 2:
                        player[7] = [[0, 2]]
                    changes.append(f"Overpower level: {op_level}")
                app = self._app([str(path), "-q"])
                if edit_class:
                    from .willow_classes import change_class
                    changes.extend(change_class(player, self.id, str(actions["set_class"])))
                if edit_vehicles:
                    from .willow_vehicles import unlock
                    added = unlock(player, self.id, actions.get("vehicle_unlocks") or [])
                    changes.extend(f"Unlocked {name}" for name in added)
                if edit_bl2_sdus:
                    from . import tps_progression
                    ranks = dict(actions)
                    if "aodk_sdu_ranks" in actions and "bl2_sdu_ranks" not in actions:
                        ranks["bl2_sdu_ranks"] = actions["aodk_sdu_ranks"]
                    changes.extend(tps_progression._set_sdus(player, ranks, "bl2"))
                if edit_tps:
                    changes.extend(tps_progression.apply(player, actions, app, set_points=edit_points))
                self._commit_character(path, app.wrap_player_data(write_protobuf(player)), before=path.read_bytes())
            return PatchResult(bool(changes), changes, error="" if changes else "No character changes")
        except SystemExit as e:
            if e.code not in (0, None):
                return PatchResult(False, error="The save could not be edited.")
            return PatchResult(True, changes or ["saved"])
        except Exception as e:
            return PatchResult(False, error=str(e))

    def apply_items(self, path: Path, ops: dict[str, Any], *, user_id: str = "") -> PatchResult:
        from .willow_profile import is_profile_path

        if is_profile_path(path):
            from .willow_profile import edit_stash

            return edit_stash(path, ops, self.game_name)
        from copy import deepcopy
        from secrets import randbits
        from engines.willow_wire import read_protobuf, write_protobuf
        from engines.willow_wire import replace_raw_item_key
        from . import willow_items as wi
        from . import tps_progression

        try:
            player, slots = self._load_inventory(path)
            bag = ops.get("bag") or "backpack"
            selected = slots[bag]
            indexes = list(dict.fromkeys(int(i) for i in ops.get("remove_indexes", ops.get("indexes", []))))
            if "mass_level" in ops or ops.get("match_character_level"):
                indexes = list(range(len(selected)))
            if any(i < 0 or i >= len(selected) for i in indexes):
                raise ValueError("Your item selection is out of date. Select the items again.")
            rows = [selected[i] for i in indexes]
            added = removed = changed = 0
            def gear_slot(entry):
                code = wi.format_code(entry[1][0][1], self.game_name)
                item = wi.enrich_code(code, game=self.item_name_game)
                return tps_progression.gear_slot(item.get("type_name"), _field(player, 1, b"").decode("utf-8", errors="replace"),
                                                 game=self.id)

            def equip(row, slot, *, explicit):
                field, item_index, item = row
                if field == 54:
                    slot_count = _field(read_protobuf(_field(player, 13, b"")), 2, 2)
                    if explicit and not 1 <= slot <= min(len(WEAPON_SLOTS), slot_count):
                        raise ValueError("Choose an unlocked weapon slot")
                    label = WEAPON_SLOTS[slot - 1] if slot else ""
                    match = lambda entry: _field(entry, 2) == slot
                    equip_field, value = 2, slot
                else:
                    choice = gear_slot(item)
                    if slot and (choice is None or slot != choice[0]):
                        raise ValueError("Select compatible gear for this equipment slot")
                    label = choice[1] if choice else ""
                    match = lambda entry: _field(entry, 3) and gear_slot(entry) == choice
                    equip_field, value = 3, int(bool(slot))
                if slot:
                    for other_field, index, entry in selected:
                        if other_field == field and index != item_index and match(entry):
                            entry[equip_field] = [[0, 0]]
                            player[field][index][1] = write_protobuf(entry)
                if _field(item, equip_field) != value:
                    item[equip_field] = [[0, value]]
                    player[field][item_index][1] = write_protobuf(item)
                return label

            if "equip_assignments" in ops:
                if bag != "backpack":
                    raise ValueError("Open a character backpack to restore a loadout")
                before = write_protobuf(player)
                for assignment in ops["equip_assignments"]:
                    index = assignment["index"]
                    if type(index) is not int or not 0 <= index < len(selected):
                        raise ValueError("Your items changed. Try the loadout again.")
                    equip(selected[index], assignment["slot"], explicit=True)
                updated = write_protobuf(player)
                if updated != before:
                    raw_before = path.read_bytes()
                    self._commit_character(path, self._app([str(path), "-q"]).wrap_player_data(updated), before=raw_before)
                return PatchResult(True)

            if any(key in ops for key in ("equip_slot", "unequip", "favorite", "junk")):
                if bag != "backpack":
                    raise ValueError("Items can only be equipped and marked in the backpack.")
                messages = []
                if "equip_slot" in ops or ops.get("unequip"):
                    if len(rows) != 1:
                        raise ValueError("Select one item to change its equipment slot")
                    slot = int(ops.get("equip_slot", 0))
                    label = equip(rows[0], slot, explicit="equip_slot" in ops)
                    messages.append(f"Equipped item in {label}" if slot else "Unequipped item")
                if "favorite" in ops or "junk" in ops:
                    if not rows:
                        raise ValueError("Select at least one item to mark")
                    mark = 0 if ops.get("junk") else 2 if ops.get("favorite") else 1
                    for field, index, entry in rows:
                        entry[3 if field == 54 else 4] = [[0, mark]]
                        player[field][index][1] = write_protobuf(entry)
                    messages.append(f"{len(rows)} item(s) marked {ITEM_MARKS[mark].lower()}")
                raw_before = path.read_bytes()
                self._commit_character(path, self._app([str(path), "-q"]).wrap_player_data(write_protobuf(player)), before=raw_before)
                return PatchResult(bool(messages), messages)

            def append(raw, target, source=None):
                if target not in slots:
                    raise ValueError("Choose Backpack or Bank")
                field = 41 if target == "bank" else 54 if raw[0] & 128 else 53
                entry = deepcopy(source) if source else {1: [[2, raw]]}
                entry[1][0][1] = replace_raw_item_key(raw, randbits(32) - (1 << 31))
                if field == 54:
                    entry[2] = [[0, 0]]
                    entry.setdefault(3, [[0, 1]])
                elif field == 53:
                    entry.setdefault(2, [[0, 1]])
                    entry[3] = [[0, 0]]
                    entry.setdefault(4, [[0, 1]])
                player.setdefault(field, []).append([2, write_protobuf(entry)])

            imports = ops.get("import_items") or ([{"code": ops["add"]}] if ops.get("add") else [])
            for item in imports:
                code = item.get("code") or item.get("serial")
                if item.get("level") is not None:
                    code = wi.set_code_level(code, item["level"], game=self.game_name)
                append(wi.validated_code(code, self.game_name), item.get("bag") or bag)
                added += 1
            target = ops.get("move_to_bag") or ops.get("copy_to_bag")
            if target or ops.get("duplicate"):
                if target == bag:
                    raise ValueError("Choose a different destination")
                for _, _, entry in rows:
                    append(entry[1][0][1], target or bag, entry if not target else None)
                    added += 1
            if "remove_indexes" in ops or ops.get("move_to_bag"):
                for field, index, _ in sorted(rows, key=lambda row: (row[0], row[1]), reverse=True):
                    del player[field][index]
                    removed += 1
            if "replace_code" in ops or any(key in ops for key in ("set_level", "mass_level", "match_character_level")):
                for field, index, entry in rows:
                    raw = entry[1][0][1]
                    if "replace_code" in ops:
                        replacement = wi.validated_code(ops["replace_code"], self.game_name)
                        if field != 41 and (raw[0] ^ replacement[0]) & 128:
                            raise ValueError("Backpack replacements must keep the weapon or item type")
                        if field == 53 and _field(entry, 3):
                            next_slot = gear_slot({1: [[2, replacement]]})
                            if next_slot != gear_slot(entry):
                                raise ValueError("Unequip the item before replacing it with another gear type")
                        replacement = replace_raw_item_key(replacement, int.from_bytes(raw[1:5], "big", signed=True))
                    else:
                        level = ops.get("set_level", ops.get("mass_level", player[2][0][1]))
                        replacement = wi.validated_code(
                            wi.set_code_level(wi.format_code(raw, self.game_name), level, game=self.game_name),
                            self.game_name,
                        )
                    entry[1][0][1] = replacement
                    player[field][index][1] = write_protobuf(entry)
                    changed += 1
            if not (added or removed or changed):
                return PatchResult(False, error="No matching inventory changes")
            raw_before = path.read_bytes()
            self._commit_character(path, self._app([str(path), "-q"]).wrap_player_data(write_protobuf(player)), before=raw_before)
            return PatchResult(True, [f"{bag.title()} inventory: {added} added, {removed} removed, {changed} updated"])
        except Exception as exc:
            return PatchResult(False, error=str(exc))

    def inspect_cosmetics(self, path: Path, *, user_id: str = "") -> dict[str, Any]:
        from .willow_profile import is_profile_path

        if is_profile_path(path):
            try:
                from . import willow_profile as wp

                from .willow_cosmetics import inspect_catalog

                s = wp.summarize(path)
                catalog = inspect_catalog(path, self.id)
                return {
                    "ok": True,
                    "game": self.id,
                    "path": str(path),
                    "categories": [
                        {
                            "id": "customizations",
                            "label": "Heads / skins",
                            "count": len(catalog.get("entries") or []),
                        },
                        {"id": "stash", "label": "Claptrap stash slots", "count": int(s.get("stash_slots_used") or 0)},
                    ],
                    "catalog": {
                        "entries": catalog.get("entries") or [],
                        "can_unlock": catalog.get("can_unlock",False),
                        "categories": catalog.get("categories") or [],
                    },
                    "applied": {
                        "golden_keys": s.get("golden_keys_available"),
                        "badass_rank": s.get("badass_rank"),
                        "badass_tokens": s.get("badass_tokens"),
                    },
                    "total_entries": len(catalog.get("entries") or []),
                    "note": (
                        "Choose the heads and skins to unlock, or use Unlock all to unlock everything."
                    ),
                    "catalog_note": (
                        f"{catalog.get('unlocked') or 0} unlocked · {catalog.get('locked') or 0} locked · "
                        f"{catalog.get('defaults') or 0} defaults."
                        + (
                            " Some Pre-Sequel DLC cosmetics unlock together with others. Use Unlock all for those."
                            if self.id == "tps" else
                            " Some Dragon Keep DLC cosmetics unlock together with others. Use Unlock all for those."
                            if self.id == "aodk" else ""
                        )
                    ),
                }
            except Exception as e:
                return {"ok": False, "error": str(e)}
        from engines.willow_codec import WillowCodec as BaseApp
        from engines.willow_wire import read_protobuf

        player = read_protobuf(BaseApp.unwrap_player_data(path.read_bytes()))
        appearance = read_protobuf(_field(player, 19, b""))
        colors = []
        for slot in (2, 3, 4):
            color = read_protobuf(_field(appearance, slot, b""))
            colors.append(bytes(min(255, max(0, _field(color, channel, 255))) for channel in (2, 3, 4)).hex())
        from .willow_vehicles import describe, unlock_choices
        wearing = [v.decode("utf-8", errors="replace") for _, v in player.get(35, [])]
        return {"ok": True, "game": self.id, "categories": [],
                "vehicles": describe(player,self.id),
                "vehicle_unlocks": unlock_choices(player, self.id) if self.id in {"bl2", "tps"} else [],
                "applied": {"colors": colors, "head": next((part for part in wearing if ".head_" in part.casefold()), ""),
                            "skin": next((part for part in wearing if ".skin_" in part.casefold()), "")}}

    def apply_cosmetics(self, path: Path, actions: dict[str, Any], *, user_id: str = "") -> PatchResult:
        from .willow_profile import is_profile_path

        if not is_profile_path(path):
            from engines.willow_codec import WillowCodec as BaseApp
            from engines.willow_wire import read_protobuf, write_protobuf
            from .willow_campaign import set_value, string

            try:
                player = read_protobuf(BaseApp.unwrap_player_data(path.read_bytes()))
                if "vehicle_skins" in actions:
                    from .willow_vehicles import change
                    change(player,self.id,actions["vehicle_skins"])
                if "colors" in actions:
                    if len(actions["colors"]) != 3:
                        raise ValueError("Choose three appearance colors.")
                    appearance = read_protobuf(_field(player, 19, b""))
                    for slot, value in enumerate(actions["colors"], 2):
                        color = read_protobuf(_field(appearance, slot, b""))
                        rgb = bytes.fromhex(value.removeprefix("#"))
                        if len(rgb) != 3:
                            raise ValueError("Choose a colour.")
                        color.setdefault(1, [[0, 255]])
                        for channel, component in enumerate(rgb, 2):
                            set_value(color, channel, component)
                        set_value(appearance, slot, write_protobuf(color), 2)
                    set_value(player, 19, write_protobuf(appearance), 2)
                for name in ("head", "skin"):
                    if not actions.get(name):
                        continue
                    asset = string(actions[name])
                    marker = f".{name}_".encode("ascii")
                    if marker not in asset.lower():
                        raise ValueError(f"Enter a {name} ID.")
                    wearing = player.setdefault(35, [])
                    matching = [row for row in wearing if marker in row[1].lower()]
                    if len(matching) > 1:
                        raise ValueError(f"This save has more than one {name} equipped.")
                    if matching:
                        matching[0][1] = asset
                    else:
                        wearing.append([2, asset])
                raw_before = path.read_bytes()
                self._commit_character(path, self._app([str(path), "-q"]).wrap_player_data(write_protobuf(player)), before=raw_before)
                return PatchResult(True, ["Updated character appearance"])
            except (OSError, ValueError, TypeError, RuntimeError) as exc:
                return PatchResult(False, error=str(exc))
        try:
            from . import willow_profile as wp

            from .willow_cosmetics import unlock_selected

            act = dict(actions)
            if actions.get("unlock_all"):
                act["unlock_all_customizations"] = True
            if "golden_keys" in actions:
                raise ValueError("Golden Keys can't be edited.")
            if "badass_rank" in actions:
                act["badass_rank"] = actions["badass_rank"]
            if "badass_tokens" in actions:
                act["badass_tokens"] = actions["badass_tokens"]
            changes = []
            if "unlock_selected" in actions:
                changes.extend(unlock_selected(path, self.id, actions["unlock_selected"]))
            if actions.get("unlock_all") or any(key in act for key in ("badass_rank", "badass_tokens")):
                changes.extend(wp.apply_profile_actions(path, act) or [])
            return PatchResult(bool(changes), changes or [], error="" if changes else "No cosmetics changes")
        except Exception as e:
            return PatchResult(False, error=str(e))

    def export_verified(self, src: Path, dest: Path, *, user_id: str = "") -> PatchResult:
        try:
            shutil.copy2(src, dest)
            return PatchResult(True, ["Copied"])
        except Exception as e:
            return PatchResult(False, error=str(e))


class TPSEngine(BL2Engine):
    id = "tps"
    title = "Borderlands: The Pre-Sequel"
    default_rel_paths = (r"My Games\Borderlands The Pre-Sequel\WillowGame\SaveData",)
    game_name = "TPS"
    item_name_game = "TPS"
    item_prefix = "BLOZ"
    max_character_level = 70
    writable_character_level = 99999
    premium_currency_label = "Moonstones"

    def apply_fusion(self, path: Path, payload: dict, *, user_id: str = "") -> PatchResult:
        from . import tps_fusion

        return tps_fusion.apply(self, path, Path(payload["donor"]), payload.get("layers"))
