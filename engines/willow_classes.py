"""Verified BL2 / TPS / AODK class paths from real character saves."""
from __future__ import annotations

from typing import Any

# Paths confirmed on local BL2, AODK, and TPS character saves.
CLASS_PATHS = {
    "bl2": {
        "GD_Soldier.Character.CharClass_Soldier": "Axton",
        "GD_Assassin.Character.CharClass_Assassin": "Zer0",
        "GD_Siren.Character.CharClass_Siren": "Maya",
        "GD_Mercenary.Character.CharClass_Mercenary": "Salvador",
        "GD_Tulip_Mechromancer.Character.CharClass_Mechromancer": "Gaige",
        "GD_Lilac_PlayerClass.Character.CharClass_LilacPlayerClass": "Krieg",
    },
    "tps": {
        "GD_Gladiator.Character.CharClass_Gladiator": "Athena",
        "GD_Enforcer.Character.CharClass_Enforcer": "Wilhelm",
        "GD_Lawbringer.Character.CharClass_Lawbringer": "Nisha",
        "GD_Prototype.Character.CharClass_Prototype": "Claptrap",
        "Quince_Doppel.Character.charclass_doppelganger": "Jack",
        "Crocus_Baroness.Character.CharClass_Baroness": "Aurelia",
    },
}
CLASS_PATHS["aodk"] = CLASS_PATHS["bl2"]


def class_choices(game: str, current: str = "") -> list[dict[str, str]]:
    catalog = CLASS_PATHS.get("bl2" if game == "aodk" else game, {})
    rows = [{"path": path, "name": name} for path, name in catalog.items()]
    if current and current not in catalog:
        rows.append({"path": current, "name": current.rsplit("_", 1)[-1]})
    return rows


def change_class(player: dict[int, Any], game: str, new_path: str) -> list[str]:
    from .willow_campaign import native_skill_rows, player_skill_tree, records, store, text, val

    catalog = CLASS_PATHS.get("bl2" if game == "aodk" else game, {})
    current = player.get(1, [[2, b""]])[0][1]
    if isinstance(current, bytes):
        current = current.decode("utf-8", errors="replace")
    if new_path == current:
        return []
    if new_path not in catalog and new_path != current:
        raise ValueError("Choose a Vault Hunter from this game.")
    tree_game = "tps" if game == "tps" else "bl2"
    old_assets = {row["asset"].casefold() for row in native_skill_rows(player_skill_tree(player, tree_game))}
    player[1] = [[2, new_path.encode("utf-8")]]
    kept = []
    refund = 0
    for row in records(player, 8):
        asset = text(row, 1)
        if asset.casefold() in old_assets:
            refund += int(val(row, 2) or 0)
            continue
        kept.append(row)
    store(player, 8, kept)
    if refund:
        player[4] = [[0, int(val(player, 4) or 0) + refund]]
    name = catalog.get(new_path, new_path.rsplit("_", 1)[-1])
    notes = [f"Class → {name}", "Cleared previous class skills and refunded those points"]
    if refund:
        notes.append(f"Refunded {refund} skill point(s)")
    return notes
