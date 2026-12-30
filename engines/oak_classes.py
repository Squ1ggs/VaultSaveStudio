"""Verified Oak class and room paths from local BL3 and Wonderlands saves."""
from __future__ import annotations

from typing import Any

BL3_CLASSES = {
    "/Game/PlayerCharacters/Beastmaster/PlayerClassId_Beastmaster.PlayerClassId_Beastmaster": {
        "name": "FL4K",
        "room": "/Game/InteractiveObjects/PlayerQuarters/LevelData/PlayerQuarterActorData_BeastMaster.PlayerQuarterActorData_BeastMaster",
        "folder": "Beastmaster",
    },
    "/Game/PlayerCharacters/Gunner/PlayerClassId_Gunner.PlayerClassId_Gunner": {
        "name": "Moze",
        "room": "/Game/InteractiveObjects/PlayerQuarters/LevelData/PlayerQuarterActorData_Gunner.PlayerQuarterActorData_Gunner",
        "folder": "Gunner",
    },
    "/Game/PlayerCharacters/Operative/PlayerClassId_Operative.PlayerClassId_Operative": {
        "name": "Zane",
        "room": "/Game/InteractiveObjects/PlayerQuarters/LevelData/PlayerQuarterActorData_Operative.PlayerQuarterActorData_Operative",
        "folder": "Operative",
    },
    "/Game/PlayerCharacters/SirenBrawler/PlayerClassId_Siren.PlayerClassId_Siren": {
        "name": "Amara",
        "room": "/Game/InteractiveObjects/PlayerQuarters/LevelData/PlayerQuarterActorData_Siren.PlayerQuarterActorData_Siren",
        "folder": "SirenBrawler",
    },
}

# Wonderlands keeps one player class id. The Fatemaker class lives in the primary branch path.
TTWL_CLASSES = {
    "GunMage": "Spellshot",
    "KnightOfTheClaw": "Clawbringer",
    "Barbarian": "Brr-Zerker",
    "Ranger": "Spore Warden",
    "Shaman": "Blightcaller",
    "Rogue": "Stabbomancer",
    "Necromancer": "Graveborn",
}
TTWL_BRANCHES = {
    "GunMage": "/Game/PlayerCharacters/GunMage/_Shared/_Design/SkillTree/AbilityTree_Branch_GunMage.AbilityTree_Branch_GunMage",
    "KnightOfTheClaw": "/Game/PlayerCharacters/KnightOfTheClaw/_Shared/_Design/SkillTree/AbilityTree_Branch_DragonCleric.AbilityTree_Branch_DragonCleric",
    "Necromancer": "/Game/PlayerCharacters/Necromancer/_Shared/_Design/SkillTree/AbilityTree_Branch_Necromancer.AbilityTree_Branch_Necromancer",
    "Ranger": "/Game/PlayerCharacters/Ranger/_Shared/_Design/SkillTree/AbilityTree_Branch_Ranger.AbilityTree_Branch_Ranger",
    "Rogue": "/Game/PlayerCharacters/Rogue/_Shared/_Design/SkillTree/AbilityTree_Branch_Rogue.AbilityTree_Branch_Rogue",
    "Barbarian": "/Game/PlayerCharacters/Barbarian/_Shared/_Design/SkillTree/AbilityTree_Branch_Barbarian.AbilityTree_Branch_Barbarian",
    "Shaman": "/Game/PatchDLC/Indigo4/PlayerCharacters/Shaman/_Shared/_Design/SkillTree/AbilityTree_Branch_Shaman.AbilityTree_Branch_Shaman",
}


def class_choices(game: str, current: str = "") -> list[dict[str, str]]:
    if game == "bl3":
        rows = [{"path": path, "name": info["name"]} for path, info in BL3_CLASSES.items()]
        if current and current not in BL3_CLASSES:
            rows.append({"path": current, "name": current.rsplit("/", 1)[-1]})
        return rows
    folder = current_ttwl_folder(current) or (current if current in TTWL_CLASSES else "")
    rows = [{"path": key, "name": name} for key, name in TTWL_CLASSES.items()]
    if folder and folder not in {row["path"] for row in rows}:
        rows.append({"path": folder, "name": TTWL_CLASSES.get(folder, folder)})
    return rows


def current_ttwl_folder(asset: str) -> str:
    text = str(asset or "")
    marker = "/PlayerCharacters/"
    if marker not in text:
        return ""
    return text.split(marker, 1)[1].split("/", 1)[0]


def ttwl_class_folder(char: Any) -> str:
    dual = getattr(char.ability_data, "dual_class_save_data", None)
    folder = current_ttwl_folder(getattr(dual, "primary_branch_path", "") if dual is not None else "")
    if folder:
        return folder
    for row in char.ability_data.ability_slot_list:
        folder = current_ttwl_folder(row.ability_class_path)
        if folder:
            return folder
    for row in char.ability_data.tree_item_list:
        folder = current_ttwl_folder(row.item_asset_path)
        if folder:
            return folder
    return ""


def ttwl_class_name(char: Any) -> str:
    folder = ttwl_class_folder(char)
    return TTWL_CLASSES.get(folder, folder)


def change_bl3_class(char: Any, new_path: str) -> list[str]:
    if new_path not in BL3_CLASSES:
        raise ValueError("Choose a Borderlands 3 Vault Hunter.")
    current = char.player_class_data.player_class_path
    if new_path == current:
        return []
    old = BL3_CLASSES.get(current, {})
    new = BL3_CLASSES[new_path]
    refund = 0
    kept = []
    old_folder = old.get("folder", "")
    for row in char.ability_data.tree_item_list:
        if old_folder and f"/PlayerCharacters/{old_folder}/" in row.item_asset_path:
            refund += int(row.points or 0)
            row.points = 0
        kept.append(row)
    char.player_class_data.player_class_path = new_path
    if hasattr(char, "crew_quarters_room") and new.get("room"):
        char.crew_quarters_room.room_data_path = new["room"]
    if refund:
        char.ability_data.ability_points = int(char.ability_data.ability_points or 0) + refund
    notes = [f"Class → {new['name']}", "Cleared previous class skill ranks"]
    if refund:
        notes.append(f"Refunded {refund} skill point(s)")
    notes.append("Set the new action skill in game if the old action skill stays equipped.")
    return notes


def _ttwl_action_skill(char: Any, folder: str) -> str:
    marker = f"/PlayerCharacters/{folder}/"
    for row in char.ability_data.ability_slot_list:
        if marker in (row.ability_class_path or "") and "ActionSkill" in (row.ability_class_path or ""):
            return row.ability_class_path
    for row in char.ability_data.tree_item_list:
        path = row.item_asset_path or ""
        if marker in path and "ActionSkill" in path:
            return path.split(":", 1)[0]
    return ""


def change_ttwl_class(char: Any, folder: str) -> list[str]:
    if folder not in TTWL_CLASSES:
        raise ValueError("Choose a Wonderlands class.")
    current = ttwl_class_folder(char)
    if folder == current:
        return []
    if not current:
        raise ValueError("The class can't be changed on this save.")
    refund = 0
    for row in char.ability_data.tree_item_list:
        if current_ttwl_folder(row.item_asset_path) == current:
            refund += int(row.points or 0)
            row.points = 0
    dual = char.ability_data.dual_class_save_data
    old_branch = dual.primary_branch_path
    dual.primary_branch_path = TTWL_BRANCHES[folder]
    if current_ttwl_folder(dual.slotted_secondary_branch_path) == folder:
        dual.slotted_secondary_branch_path = old_branch
    action = _ttwl_action_skill(char, folder)
    if action:
        for row in char.ability_data.ability_slot_list:
            row.ability_class_path = action
            break
    if refund:
        char.ability_data.ability_points = int(char.ability_data.ability_points or 0) + refund
    notes = [f"Class → {TTWL_CLASSES[folder]}", "Changed the primary class"]
    if refund:
        notes.append(f"Refunded {refund} skill point(s)")
    if not action:
        notes.append("Set the new action skill in game.")
    notes.append("Load this character in game to check the new class before you play on.")
    return notes
