"""Assault on Dragon Keep — BL2-family Willow engine with AODK caps."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .bl2 import BL2Engine
from .common import PatchResult


class AODKEngine(BL2Engine):
    id = "aodk"
    title = "Assault on Dragon Keep"
    default_rel_paths = (
        r"My Games\Tiny Tina's Assault on Dragon Keep\WillowGame\SaveData",
        r"My Games\Tiny Tinas Assault on Dragon Keep\WillowGame\SaveData",
    )
    # Serial codec / protobuf family matches BL2 Willow PC saves (PSG-era family).
    game_name = "BL2"
    item_name_game = "AODK"
    item_prefix = "BL2"
    max_character_level = 35
    writable_character_level = 99999
    premium_currency_label = "Eridium"

    def editor_caps(self):
        caps = super().editor_caps()
        caps["code_label"] = "Item code"
        caps["notes"] = (
            "The normal level cap is 35. You can go up to 99999, but gear above the character's level can't be used."
        )
        caps["writable_character_level"] = self.writable_character_level
        # Keep BL2-compatible presets that still make sense under level 35.
        caps["simple_presets"] = [
            "max_money", "max_premium", "max_skills", "max_backpack", "unlock_tvhm", "items_to_level",
        ]
        return caps

    def apply_simple(self, path: Path, actions: dict[str, Any], *, user_id: str = ""):
        if "set_level" in actions:
            level = int(actions["set_level"])
            if not 1 <= level <= self.writable_character_level:
                from .common import PatchResult

                return PatchResult(False, error=f"Assault on Dragon Keep level must be between 1 and {self.writable_character_level}.")
        return super().apply_simple(path, actions, user_id=user_id)

    def validate_deeper(self, path: Path) -> dict[str, Any]:
        """Structural AODK checks without requiring a named contributor's live save fixtures."""
        issues: list[str] = []
        warnings: list[str] = []
        info = self.inspect(path)
        if not info.ok:
            return {"ok": False, "error": info.error or "Could not open this Assault on Dragon Keep save.", "issues": [], "warnings": []}
        summary = info.summary if isinstance(info.summary, dict) else {}
        level = summary.get("level")
        if level is not None and int(level) > self.max_character_level:
            warnings.append(
                f"Level {level} is above the normal cap of {self.max_character_level}. Gear above the character's level can't be used."
            )
        if info.kind != "character" and info.kind != "profile":
            warnings.append("This is not a character save.")
        for item in info.items or []:
            item_level = item.get("level")
            if item_level is not None and int(item_level) > self.max_character_level + 5:
                warnings.append(
                    f"'{item.get('name') or item.get('code')}' is level {item_level}, which is higher than normal for this game."
                )
                break
        return {
            "ok": True,
            "kind": info.kind,
            "level": level,
            "maxLevel": self.max_character_level,
            "itemCount": len(info.items or []),
            "issues": issues,
            "warnings": warnings,
            "needsLiveSave": False if info.ok else True,
            "notes": "Load the character in game to confirm everything looks right.",
        }

    def read_campaign(self, path):
        from .willow_campaign import Campaign

        # Travel / mission layout matches BL2 Willow; keep codec game_name BL2.
        snapshot = Campaign(path.read_bytes(), "bl2", self._app([str(path), "-q"])).snapshot()
        stations = {
            "Docks": "Unassuming Docks",
            "Village": "Flamerock Refuge",
            "DarkForest": "The Dark Forest",
            "DeadForest": "Immortal Woods",
            "CastleExterior": "Hatred's Shadow",
            "CastleKeep": "Dragon Keep",
            "Mines": "Mines of Avarice",
            "Dungeon": "Lair of Infinite Agony",
            "DungeonRaid": "The Winged Storm",
            "TempleSlaughter": "Murderlin's Temple",
        }
        catalog = dict(snapshot.get("catalog") or {})
        catalog["stations"] = stations
        snapshot["catalog"] = catalog
        return snapshot

    def apply_campaign(self, path, changes, *, user_id=""):
        from .willow_campaign import Campaign

        try:
            before = path.read_bytes()
            model = Campaign(before, "bl2", self._app([str(path), "-q"]))
            updated = model.apply(changes)
            hybrid = "bl2_hybrid" in changes or "tps_hybrid" in changes
            self._commit_character(
                path,
                updated,
                before=before,
                hybrid=hybrid,
                mission_edits=changes.get("missions"),
                run_copy=changes.get("copy_playthrough"),
            )
            return PatchResult(True, [f"Updated {self.title} campaign"])
        except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
            return PatchResult(False, error=str(exc))
