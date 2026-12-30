"""Borderlands 4 progression fields from Scooter's Toolbox V2 save presets."""
from __future__ import annotations

import math

LEVEL_CAP = 70
SDU_COSTS = (5, 10, 20, 30, 50, 80, 120, 235)
SDU_RANKS = {
    "Backpack": 8, "Bank": 8, "Lost_Loot": 8,
    "Ammo_Pistol": 7, "Ammo_SMG": 7, "Ammo_AR": 7, "Ammo_SG": 7, "Ammo_SR": 7,
}
SDU_LABELS = {
    "Backpack": "Backpack", "Bank": "Bank", "Lost_Loot": "Lost loot",
    "Ammo_Pistol": "Pistol ammo", "Ammo_SMG": "SMG ammo", "Ammo_AR": "Assault rifle ammo",
    "Ammo_SG": "Shotgun ammo", "Ammo_SR": "Sniper ammo",
}
AMMO_MAX = {"assaultrifle": 1260, "pistol": 900, "shotgun": 220, "smg": 1620, "sniper": 190, "repkit": 10}


def xp_for_level(level: int) -> int:
    # The Toolbox curve is anchored to 3,430,227 cumulative XP at level 50.
    base = sum((i + 7.33) ** 2.8 for i in range(1, 50))
    return math.floor(sum((i + 7.33) ** 2.8 for i in range(1, level)) * 3_430_227 / base + 0.5)


def experience_entry(data: dict, kind: str, create=False):
    state = data.get("state", {})
    experience = state.get("experience")
    if kind == "Character":
        if isinstance(experience, dict) and experience.get("type") in (None, kind):
            return experience
        if isinstance(experience, list) and len(experience) == 1:
            entry = experience[0]
            if isinstance(entry, dict) and entry.get("type") is None:
                return entry
    if isinstance(experience, list):
        entry = next((row for row in experience if isinstance(row, dict) and row.get("type") == kind), None)
        if entry is not None:
            return entry
    if create:
        state = data.setdefault("state", {})
        rows = experience if isinstance(experience, list) else ([experience] if isinstance(experience, dict) else [])
        state["experience"] = rows
        entry = {"type": kind}
        rows.append(entry)
        return entry
    return None


def _point_pools(root):
    return root.setdefault("point_pools", {})


def update_progression(data, actions, *, profile=False):
    changes = []
    if "set_level" in actions:
        level = int(actions["set_level"])
        if not 1 <= level <= LEVEL_CAP:
            raise ValueError(f"Character level must be between 1 and {LEVEL_CAP}")
        entry = experience_entry(data, "Character", create=True)
        entry.update(level=level, points=xp_for_level(level))
        _point_pools(data.setdefault("progression", {}))["characterprogresspoints"] = level - 1
        changes.append(f"Set character level {level}, XP and skill point budget")
    if "set_skill_points" in actions:
        points = int(actions["set_skill_points"])
        from .bl4_inv import character_level

        level = character_level(data) or 1
        allotted = max(0, int(level) - 1)
        if not 0 <= points <= allotted:
            raise ValueError(f"Skill points can't be more than {allotted} at level {level}.")
        _point_pools(data.setdefault("progression", {}))["characterprogresspoints"] = points
        changes.append(f"Set skill points to {points}")
    if actions.get("max_ammo_bl4"):
        data.setdefault("state", {}).setdefault("ammo", {}).update(AMMO_MAX)
        changes.append("Refilled ammo and repkits")
    if actions.get("unlock_specialization_bl4"):
        experience_entry(data, "Specialization", create=True).update(level=701, points=7_431_910_510)
        _point_pools(data.setdefault("progression", {}))["specializationtokenpool"] = 700
        changes.append("Maxed specialization and its points")
    if actions.get("unlock_postgame_bl4"):
        data.setdefault("globals", {}).update(highest_unlocked_vault_hunter_level=7,
                                               vault_hunter_level=7, highest_unlocked_mayhem_level=20)
        changes.append("Unlocked Vault Hunter and Mayhem tiers")
    if actions.get("max_sdu_bl4"):
        root = (data["domains"]["local"].setdefault("progression_shared", {})
                if profile
                else data.setdefault("progression", {}))
        set_sdu_ranks(root, SDU_RANKS)
        changes.append("Maxed ammo and storage upgrades")
    return changes


def _sdu_graph(root, create=False):
    graphs = root.setdefault("graphs", []) if create else root.get("graphs", [])
    graph = next((graph for graph in graphs if graph.get("name") == "sdu_upgrades"), None)
    if graph is None and create:
        graph = {"name": "sdu_upgrades", "group_def_name": "Oak2_GlobalProgressGraph_Group", "nodes": []}
        graphs.append(graph)
    return graph


def sdu_ranks(root):
    graph = _sdu_graph(root) or {}
    nodes = {node.get("name") for node in graph.get("nodes", [])}
    return {prefix: max((rank for rank in range(1, maximum + 1) if f"{prefix}_{rank:02d}" in nodes), default=0)
            for prefix, maximum in SDU_RANKS.items()}


def set_sdu_ranks(root, ranks):
    graph = _sdu_graph(root, create=True)
    updates = {f"{prefix}_{rank:02d}": SDU_COSTS[rank - 1] if rank <= int(limit) else None
               for prefix, limit in ranks.items() for rank in range(1, SDU_RANKS[prefix] + 1)}
    nodes = []
    for node in graph.get("nodes", []):
        name = node.get("name")
        if name not in updates or updates.pop(name) is not None:
            nodes.append(node)
    nodes.extend({"name": name, "points_spent": cost} for name, cost in updates.items() if cost is not None)
    graph["nodes"] = nodes
    pool = _point_pools(root)
    pool["echotokenprogresspoints"] = max(pool.get("echotokenprogresspoints", 0),
                                         sum(int(node.get("points_spent", 0)) for node in nodes))
