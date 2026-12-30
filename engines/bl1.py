from __future__ import annotations

import shutil
import struct
from pathlib import Path
from typing import Any

from .bl1_wsg import (
    WsgError,
    apply_actions,
    character_appearance,
    class_short,
    gear_parts,
    list_inventory,
    parse_wsg,
)
from .bl1_bank import Backpack, Bank, ITEM_SLOTS, WEAPON_SLOTS
from . import bl1_gear, bl1_equipment
from .common import GameEngine, InspectResult, PatchResult, SaveCard


class BL1Engine(GameEngine):
    id = "bl1"
    title = "Borderlands 1"
    item_bags = ("backpack", "bank")
    character_bags = ("backpack", "bank")
    profile_bags = ()
    profile_filename_hints = ("profile.bin", "ProfileData")
    max_character_level = 69
    currency_label = "Money"
    premium_currency_label = "—"
    default_rel_paths = (
        r"My Games\Borderlands Game of the Year\Binaries\SaveData",
        r"My Games\Borderlands GOTY Enhanced\WillowGame\SaveData",
        r"My Games\Borderlands GOTY\Binaries\SaveData",
        r"My Games\Borderlands\SaveData",
        r"My Games\Borderlands GOTY Enhanced\SaveData",
        r"My Games\Borderlands Game of the Year\SaveData",
    )

    def editor_caps(self) -> dict[str, Any]:
        caps = super().editor_caps()
        caps.update(
            {
                "paste_codes": True,
                "move_bag": True,
                "copy_bag": True,
                "mayhem": False,
                "favorite": True,
                "junk": True,
                "replace_code": False,
                "parts_view": True,
                "parts_edit": True,
                "cosmetics": True,
                "character_mayhem": False,
                "character_premium": False,
                "simple_presets": ["max_money", "max_skills", "max_backpack", "items_to_level",
                                   "unlock_pt2_bl1", "unlock_slots_bl1"],
                "extra_column": None,
                "code_label": "Gear code",
                "notes": "Paste WillowTree gear text or Studio gear codes. Edit parts and move gear between the backpack and bank.",
            }
        )
        return caps

    def list_saves(self, root: Path) -> list[SaveCard]:
        cards: list[SaveCard] = []
        folders = [root, *(p for p in root.iterdir() if p.is_dir())] if root.is_dir() else []
        extra: list[Path] = []
        for folder in list(folders):
            for child in folder.rglob("*.sav"):
                if child.parent not in folders and child.parent not in extra:
                    extra.append(child.parent)
        for folder in folders + extra:
            for pattern in ("profile.bin", "ProfileData"):
                for profile in sorted(folder.glob(pattern)):
                    cards.append(SaveCard(self.id, "profile", str(profile), "GOTY Enhanced profile", folder.name))
            seen: set[Path] = set()
            for sav in sorted(folder.glob("*.sav")):
                if sav in seen:
                    continue
                seen.add(sav)
                label = sav.stem
                subtitle = folder.name
                try:
                    info = parse_wsg(sav.read_bytes())
                    label = f"{class_short(info.class_path)} Lv{info.level}"
                    subtitle = f"{sav.name} · {'Enhanced' if info.is_enhanced else 'Classic'}"
                except Exception:
                    pass
                cards.append(SaveCard(self.id, "character", str(sav), label, subtitle))
        uniq: dict[str, SaveCard] = {}
        for c in cards:
            uniq[c.path] = c
        return list(uniq.values())

    def inspect(self, path: Path, *, user_id: str = "") -> InspectResult:
        from .willow_profile import is_profile_path, summarize

        if is_profile_path(path):

            try:
                from .willow_profile import bl1_golden_key_ids, load_entries

                key_ids = bl1_golden_key_ids(load_entries(path))
                profile = summarize(path, key_ids=key_ids)
                keys = profile["golden_keys"]
                used = profile["golden_keys_used"]
                return InspectResult(True, self.id, "profile", str(path), {
                    "kind": "profile", "bags": [], "golden_keys_available": max(0, keys - used),
                    "golden_keys_total": keys, "golden_keys_used": used,
                    "golden_key_ids": list(key_ids),
                })
            except Exception as exc:
                return InspectResult(False, self.id, "profile", str(path), error=str(exc))
        try:
            raw = path.read_bytes()
            info = parse_wsg(raw)
            items = list_inventory(raw)
            bags = ["backpack"]
            bank_capacity = None
            unsupported = []
            try:
                items = Backpack(raw).items
                bank = Bank(raw)
                if bank.section:
                    items = items + bank.rows()
                    bags.append("bank")
                    bank_capacity = bank.capacity
            except (ValueError, IndexError):
                unsupported.append("bank or DLC backpack")
            summary = {
                "kind": "character",
                "class": class_short(info.class_path),
                "class_path": info.class_path,
                "level": info.level,
                "experience": info.experience,
                "skill_points": info.skill_points,
                "cash": info.cash,
                "finished_pt1": info.finished_pt1,
                "backpack": info.backpack_size,
                "equip_slots": info.equip_slots,
                "item_count": len(items),
                "revision": info.revision,
                "enhanced": info.is_enhanced,
                "endian": "LE" if info.endian == "<" else "BE",
                "size": path.stat().st_size,
                "raw_fields": [
                    {"field": "level", "label": "Level", "value": info.level, "writable": True},
                    {"field": "experience", "label": "XP", "value": info.experience, "writable": True},
                    {"field": "skill_points", "label": "Skill points", "value": info.skill_points, "writable": True},
                    {"field": "cash", "label": "Cash", "value": info.cash, "writable": True},
                    {"field": "finished_pt1", "label": "Finished playthrough 1", "value": info.finished_pt1, "writable": True},
                    {"field": "backpack", "label": "Backpack size", "value": info.backpack_size, "writable": info.backpack_size is not None},
                    {"field": "equip_slots", "label": "Equip slots", "value": info.equip_slots, "writable": False},
                ],
            }
            summary["bags"] = bags
            for row in items:
                if row["bag"] == "backpack":
                    bl1_equipment.describe(row, info)
            edition = "enhanced" if info.is_enhanced else "classic"
            from .bl1_gear_stats import preview
            for row in items:
                paths = row.get("part_paths")
                if not paths:
                    continue
                try:
                    kind = row.get("kind") or ("weapon" if len(paths) == 14 else "item")
                    values = [*paths, int(row.get("level") or 0), int(row.get("quality") or 0), int(row.get("quantity") or 1)]
                    stats = [stat for stat in preview(edition, kind, values)["stats"] if stat.get("value") is not None]
                    if stats:
                        row["stats"] = stats
                        row["stats_estimated"] = True
                except (TypeError, ValueError, KeyError):
                    continue
            from .bl1_progression import progression_fields

            summary["bl1_progression"] = progression_fields(raw, info)
            if bank_capacity is not None:
                summary["bank_capacity"] = bank_capacity
                summary["bank_items"] = len(bank.items)
            summary["sibling_profile"] = str(self.find_sibling_profile(path) or "")
            appearance = character_appearance(raw)
            if appearance:
                summary["name"] = appearance[0]
            summary["name_editable"] = appearance is not None
            return InspectResult(
                True,
                self.id,
                "character",
                str(path),
                summary,
                items,
                unsupported=unsupported,
            )
        except Exception as e:
            return InspectResult(False, self.id, "character", str(path), error=str(e))

    def inspect_cosmetics(self, path: Path, *, user_id: str = "") -> dict[str, Any]:
        try:
            raw = path.read_bytes()
            info = parse_wsg(raw)
            appearance = character_appearance(raw)
            return {
                "ok": True,
                "game": self.id,
                "path": str(path),
                "categories": [],
                "applied": {"class": class_short(info.class_path), "level": info.level,
                            **({"name": appearance[0], "colors": appearance[1]} if appearance else {})},
            }
        except Exception as e:
            return {"ok": False, "error": str(e), "game": self.id}

    def apply_cosmetics(self, path: Path, actions: dict[str, Any], *, user_id: str = "") -> PatchResult:
        raw = path.read_bytes()
        appearance = character_appearance(raw)
        colors = actions.get("colors", [])
        if not appearance or len(colors) != 3:
            return PatchResult(False, error="Colours can't be edited on this character.")
        updated = bytearray(raw)
        try:
            for index, color in enumerate(colors):
                rgb = bytes.fromhex(color.removeprefix("#"))
                if len(rgb) != 3:
                    raise ValueError("Enter a six-digit colour code, such as FF8800.")
                offset = appearance[3] + index * 4
                updated[offset:offset + 3] = rgb
        except (ValueError, TypeError) as exc:
            return PatchResult(False, error=str(exc))
        path.write_bytes(updated)
        return PatchResult(True, ["Updated character colors"])

    def item_editor(self, raw, bag, index):
        if bag == "bank":
            bank = Bank(raw)
            item = bank.items[index]
            gear = item.gear(bank.endian)
            fields = [{"label": label, "value": part}
                      for label, part in zip(WEAPON_SLOTS if item.weapon else ITEM_SLOTS, item.parts)]
            templates = [other.parts for other in bank.items if other.weapon == item.weapon]
            enhanced = parse_wsg(raw).is_enhanced
        else:
            backpack = Backpack(raw)
            row = backpack.items[index]
            gear = backpack.gear(row)
            fields = gear_parts(raw, index, row=row)["fields"]
            templates = [other["part_paths"] for other in backpack.items if other["kind"] == gear.kind]
            enhanced = backpack.info.is_enhanced
        return {**self.gear_fields(gear, fields, templates, bag), "gear_kind": gear.kind,
                "edition": "enhanced" if enhanced else "classic"}

    @staticmethod
    def gear_fields(gear, fields, templates, bag):
        family = gear.parts[2 if gear.kind == "weapon" else 1].split(".")[0].lower()
        for slot, field in enumerate(fields):
            field["options"] = bl1_gear.part_choices(field["label"], (parts[slot] for parts in templates), family)
        fields.extend([
            {"label": "Gear level", "type": "number", "value": gear.level, "min": 0,
             "max": 0xFFFFFFFF if gear.extended else 65535},
            {"label": "Quality", "type": "number", "value": gear.quality, "min": -32768, "max": 32767},
            {"label": "Loaded ammo" if gear.kind == "weapon" else "Quantity", "type": "number",
             "value": gear.quantity, "min": 0, "max": 255 if bag == "bank" and gear.kind == "item" else 0xFFFFFFFF},
        ])
        help_text = "Search each slot for a part. Use None for an empty slot."
        if gear.extended:
            help_text += " Scorpio gear has a fixed quality."
        return {"fields": fields, "help": help_text}

    def convert(self, src, dest, *, from_id="", to_id="", mode=""):
        from .bl1_console import convert
        from .bl1_convert import convert_classic_to_enhanced
        from .bl1_recovery import read_source
        try:
            if dest.exists():
                raise WsgError("Choose a new file name. Existing files are never replaced.")
            raw = read_source(src)
            if mode in {"classic-to-enhanced", "classic_to_enhanced"}:
                result = convert_classic_to_enhanced(raw)
                note = "Converted to GOTY Enhanced."
            else:
                result = convert(raw, mode)
                note = "Converted and checked. To use it on a console, put it back with your console save tool."
            with dest.open("xb") as handle:
                handle.write(result)
            if dest.read_bytes()!=result:
                raise WsgError("The converted file did not pass its check, so it was not kept.")
            return PatchResult(True, [note])
        except (OSError,ValueError,IndexError,struct.error,OverflowError) as exc:
            return PatchResult(False,error=str(exc))

    def apply_items(self, path: Path, ops: dict[str, Any], *, user_id: str = "") -> PatchResult:
        try:
            result, message = self._edit_inventory(path.read_bytes(), ops)
            path.write_bytes(result)
            return PatchResult(True, [message])
        except Exception as e:
            return PatchResult(False, error=str(e))

    def _edit_inventory(self, raw, ops):
        import struct

        bag = ops.get("bag") or "backpack"
        if bag not in self.character_bags:
            raise WsgError("Choose the backpack or bank")
        destination = ops.get("move_to_bag") or ops.get("copy_to_bag")
        if destination and (destination == bag or destination not in self.character_bags):
            raise WsgError("Choose the other storage bag")
        backpack = Backpack(raw)
        imports = ops.get("import_items") or ([{"code": ops["add"]}] if ops.get("add") else [])
        if "build_bl1" in ops:
            recipe = ops["build_bl1"]
            imports = [{"code": bl1_gear.build_gear(recipe["values"], recipe["kind"]).code()}]
        if imports:
            additions, bank_additions = [], []
            for item in imports:
                gear = bl1_gear.parse(item.get("code") or item.get("serial") or "")
                if item.get("level") is not None and int(item["level"]) != gear.level:
                    gear = gear.edited(level=int(item["level"]))
                target = item.get("bag") or bag
                if target == "backpack":
                    additions.append((gear.kind, gear.pack(backpack.endian, backpack.info.is_enhanced),
                                      bool(gear.level or gear.parts[0].casefold().startswith("dlc"))))
                elif target == "bank":
                    bank_additions.append(backpack.bank_item(gear).encode(backpack.endian))
                else:
                    raise WsgError("Choose the backpack or bank")
            result = backpack.save(additions=additions) if additions else raw
            if bank_additions:
                bank = Bank(result)
                result = bank.save([record.encode(bank.endian) for record in bank.items] + bank_additions)
            return result, f"Imported {len(imports)} gear item(s)"
        bank = Bank(raw) if bag == "bank" or destination == "bank" else None
        if bank is not None and bank.section is None:
            raise WsgError("This character doesn't have a bank yet.")
        items = bank.items if bag == "bank" else backpack.items
        if "equip_assignments" in ops:
            if bag != "backpack":
                raise WsgError("Equip items from the backpack.")
            return bl1_equipment.assign(backpack, ops["equip_assignments"]), "Restored equipment"
        selected = {int(i) for i in ops.get("remove_indexes", ops.get("indexes", []))}
        level = ops.get("set_level", ops.get("mass_level"))
        if ops.get("match_character_level"):
            level = backpack.info.level
        if "mass_level" in ops or ops.get("match_character_level"):
            selected = set(range(len(items)))
        if ops.get("bank_capacity") is not None and bag == "bank":
            return bank.save([item.encode(bank.endian) for item in items], ops["bank_capacity"]), "Updated bank capacity"
        if not selected or min(selected) < 0 or max(selected) >= len(items):
            raise WsgError("Your item selection is out of date. Select the items again.")
        chosen = [items[i] for i in sorted(selected)]
        if "equip_slot" in ops or ops.get("unequip") or "favorite" in ops or "junk" in ops:
            if bag != "backpack":
                raise WsgError("Equip and mark gear from the backpack")
            updated = bytearray(raw)
            if "equip_slot" in ops or ops.get("unequip"):
                if len(chosen) != 1 or ("equip_slot" in ops and not ops["equip_slot"]):
                    raise WsgError("Choose one item and a valid slot.")
                updated = bytearray(bl1_equipment.assign(backpack, [
                    {"index":chosen[0]["index"],"slot":ops.get("equip_slot",0)}]))
            if "favorite" in ops or "junk" in ops:
                if not backpack.info.is_enhanced:
                    raise WsgError("Gear locks and junk marks are available in GOTY Enhanced")
                for row in chosen:
                    for key, offset in (("junk", 4), ("favorite", 8)):
                        if key in ops:
                            struct.pack_into(backpack.endian + "I", updated, row["equip_offset"] + offset,
                                             int(bool(ops[key])))
            return bytes(updated), f"Updated {len(chosen)} backpack item(s)"
        remove = "remove_indexes" in ops or bool(ops.get("move_to_bag"))
        duplicate = bool(ops.get("duplicate") or ops.get("create_item"))
        parts = ops.get("part_values")
        if parts is not None and len(chosen) != 1:
            raise WsgError("Select one item to edit its parts")
        metadata = {}
        if parts is not None:
            count = len(chosen[0].parts) if bag == "bank" else len(chosen[0]["part_paths"])
            if len(parts) == count + 3:
                parts, values = parts[:count], parts[count:]
                metadata = dict(zip(("level", "quality", "quantity"), (int(value) for value in values)))
        if level is not None and not metadata:
            metadata["level"] = max(1, min(69, int(level)))

        if destination == "bank":
            records = [item.encode(bank.endian) for item in bank.items]
            records.extend(backpack.to_bank(item).encode(bank.endian) for item in chosen)
            result = bank.save(records)
            if remove:
                result = Backpack(result).save(removed=selected)
        elif destination == "backpack":
            result = backpack.save(additions=[backpack.from_bank(item) for item in chosen])
            if remove:
                updated = Bank(result)
                result = updated.save([item.encode(updated.endian) for i, item in enumerate(updated.items) if i not in selected])
        elif bag == "bank":
            if not (parts is not None or level is not None or duplicate or remove):
                raise WsgError("Choose a bank edit")
            originals = [item.encode(bank.endian) for item in items]
            updated = [item.encode(bank.endian, parts=parts, duplicate=duplicate, **metadata) for item in chosen]
            if duplicate:
                records = originals + updated
            elif remove:
                records = [record for i, record in enumerate(originals) if i not in selected]
            else:
                records = originals
                for index, value in zip(sorted(selected), updated):
                    records[index] = value
            result = bank.save(records)
        elif parts is not None and not duplicate:
            row = chosen[0]
            if row["kind"] == "item" and row.get("equip_slot") and parts[1].casefold() != row["part_paths"][1].casefold():
                if not bl1_equipment.choices(parts,backpack.info) or bl1_equipment.choices(parts,backpack.info) != bl1_equipment.choices(row["part_paths"],backpack.info):
                    raise WsgError("Unequip this item before changing its equipment type or class.")
            result = backpack.edit(row, parts, **metadata)
        elif remove:
            result = backpack.save(removed=selected)
        elif duplicate:
            additions = []
            for row in chosen:
                source = Backpack(backpack.edit(row, parts, **metadata)) if parts is not None else backpack
                updated = source.items[row["index"]]
                block = bytearray(source._block(updated))
                relative_equip = updated["equip_offset"] - updated["block_start"]
                block[relative_equip:relative_equip + 4] = bytes(4)
                prefer_secondary = row in backpack.secondary or bool(updated.get("level"))
                additions.append((row["kind"], bytes(block), prefer_secondary))
            result = backpack.save(additions=additions)
        elif level is not None:
            updated = bytearray(raw)
            upgraded = max(1, min(69, int(level)))
            for row in chosen:
                packed = backpack.gear(row).edited(level=upgraded).packed
                struct.pack_into(backpack.endian + "I", updated, row["equip_offset"] - 4, packed)
            result = bytes(updated)
            if backpack.secondary_enabled:
                move = selected.intersection(row["index"] for row in backpack.primary)
                if move:
                    modified = Backpack(result)
                    additions = [(row["kind"], modified._block(row), True)
                                 for row in modified.primary if row["index"] in move]
                    result = modified.save(removed=move, additions=additions)
        else:
            raise WsgError("Choose a backpack edit")
        if destination:
            return result, f"{'Moved' if remove else 'Copied'} {len(chosen)} item(s) to {destination}"
        return result, f"Updated {len(chosen)} {bag} item(s)"

    def apply_simple(self, path: Path, actions: dict[str, Any], *, user_id: str = "") -> PatchResult:
        if not actions:
            return PatchResult(True, ["No changes"])
        try:
            raw = path.read_bytes()
            changes: list[str] = []
            if "set_item_levels" in actions:
                info = actions["set_item_levels"]
                raw, message = self._edit_inventory(raw, {"bag": info.get("bag"), "set_level": info["level"],
                                                          "indexes": info.get("indexes", [])})
                changes.append(message)
            if "mass_item_level" in actions or actions.get("items_to_level") or actions.get("make_items_match_level"):
                if actions.get("items_to_level") or actions.get("make_items_match_level"):
                    lvl = parse_wsg(raw).level
                else:
                    lvl = int(actions["mass_item_level"])
                bag = actions.get("mass_item_bag")
                bags = [bag] if bag else self.character_bags
                for bag in bags:
                    available = Backpack(raw).items if bag == "backpack" else Bank(raw).items
                    if available:
                        raw, message = self._edit_inventory(raw, {"bag": bag, "mass_level": lvl})
                        changes.append(message)
            remaining = {
                k: v
                for k, v in actions.items()
                if k
                not in (
                    "mass_item_level",
                    "items_to_level",
                    "make_items_match_level",
                    "mass_item_bag",
                    "set_item_levels",
                )
            }
            if remaining:
                out, ch = apply_actions(raw, remaining)
                changes.extend(ch)
                raw = out
            if "bl1_progression" in actions:
                from .bl1_progression import apply_progression

                raw, message = apply_progression(raw, actions["bl1_progression"], explicit_points="set_skill_points" in actions)
                changes.append(message)
            if "set_name" in actions:
                appearance = character_appearance(raw)
                if not appearance:
                    return PatchResult(False, error="The name can't be edited on this character.")
                _, _, start, end = appearance
                name = str(actions["set_name"])[:32]
                value = name.encode("cp1252") + b"\0"
                raw = raw[:start] + struct.pack(parse_wsg(raw).endian + "i", len(value)) + value + raw[end:]
                changes.append("Updated character name")
            path.write_bytes(raw)
            return PatchResult(True, changes or ["Saved"])
        except WsgError as e:
            return PatchResult(False, error=str(e))
        except Exception as e:
            return PatchResult(False, error=str(e))

    def apply_campaign(self, path: Path, changes: dict, *, user_id: str = "") -> PatchResult:
        from .bl1_campaign import Campaign

        try:
            original = path.read_bytes()
            edited = Campaign(original).apply(changes)
            if edited == original:
                return PatchResult(True)
            path.write_bytes(edited)
            return PatchResult(True, ["Updated Borderlands campaign"])
        except (ValueError, KeyError, TypeError, struct.error) as exc:
            return PatchResult(False, error=str(exc))

    def export_verified(self, src: Path, dest: Path, *, user_id: str = "") -> PatchResult:
        try:
            source = self.inspect(src, user_id=user_id)
            if not source.ok:
                return PatchResult(False, error=source.error)
            shutil.copy2(src, dest)
            return PatchResult(True, ["Saved and checked a copy of your Borderlands save"])
        except Exception as e:
            return PatchResult(False, error=str(e))
