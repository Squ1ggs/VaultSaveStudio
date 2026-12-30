"""Soft Edit / Restraint Modes — intentional brakes before bulk patches.

Modes are Studio product policy, not game anti-cheat. They gate apply_simple /
item ops the UI routes through Soft Edit, staging refusals as clear errors.
"""

from __future__ import annotations

from typing import Any

MODES = ("sandbox", "qol", "legit")

# Keys treated as high-impact / “godroll regret” style bulk changes.
_SANDBOX_ONLY = {
    "max_money",
    "max_eridium",
    "max_moonstone",
    "max_skill_points",
    "randomize_guid",
    "dedupe_items",
    "duplicate_bag",
    "unlock_mayhem",
    "vehicle_unlocks",
    "unlock_chaos_ttwl",
    "unlock_specialization_bl4",
    "unlock_postgame_bl4",
}

_LEGIT_BLOCKED = _SANDBOX_ONLY | {
    "items_to_level",
    "mass_level",
    "mass_mayhem",
    "mass_item_mayhem",
    "replace_code",
    "paste_codes",
}

_LABELS = {
    "sandbox": "All edits",
    "qol": "Everyday",
    "legit": "Vanilla",
}

_ACTION_NAMES = {
    "max_money": "maximum money", "max_eridium": "maximum Eridium", "max_moonstone": "maximum Moonstones",
    "max_skill_points": "maximum skill points", "randomize_guid": "a new save ID",
    "dedupe_items": "removing duplicates", "duplicate_bag": "duplicating the backpack",
    "unlock_mayhem": "unlocking Mayhem", "vehicle_unlocks": "unlocking vehicles",
    "unlock_chaos_ttwl": "unlocking Chaos levels", "unlock_specialization_bl4": "maximum specialization",
    "unlock_postgame_bl4": "unlocking endgame tiers", "items_to_level": "matching item levels",
    "mass_level": "mass level changes", "mass_mayhem": "mass Mayhem changes",
    "mass_item_mayhem": "mass Mayhem changes", "replace_code": "replacing item codes",
    "paste_codes": "adding item codes",
}


def _names(keys) -> str:
    return ", ".join(sorted({_ACTION_NAMES.get(key, key.replace("_", " ")) for key in keys}))


def list_modes() -> dict[str, Any]:
    return {
        "ok": True,
        "modes": [{"id": m, "label": _LABELS[m]} for m in MODES],
        "default": "sandbox",
    }


def normalize(mode: str | None) -> str:
    value = str(mode or "sandbox").casefold().strip()
    return value if value in MODES else "sandbox"


def gate_simple_actions(mode: str | None, actions: dict[str, Any]) -> dict[str, Any]:
    """Return ok + filtered actions, or ok False with a plain-language error."""
    mode_id = normalize(mode)
    if mode_id == "sandbox" or not actions:
        return {"ok": True, "mode": mode_id, "actions": dict(actions or {}), "blocked": []}

    blocked: list[str] = []
    allowed: dict[str, Any] = {}
    deny = _SANDBOX_ONLY if mode_id == "qol" else _LEGIT_BLOCKED
    for key, value in (actions or {}).items():
        # Nested bag ops still carry deny keys.
        if key in deny or (isinstance(value, bool) and value and key in deny):
            blocked.append(key)
            continue
        allowed[key] = value

    if blocked and not allowed:
        return {
            "ok": False,
            "mode": mode_id,
            "error": (
                f"Edit limits is set to {_LABELS[mode_id]}, which doesn't allow {_names(blocked)}. Choose All edits at the top to allow it."
            ),
            "blocked": blocked,
            "actions": {},
        }
    return {"ok": True, "mode": mode_id, "actions": allowed, "blocked": blocked, "warnings": [
        f"Skipped because of Edit limits: {_names(blocked)}" for _ in [0] if blocked
    ] and [f"Skipped because of Edit limits: {_names(blocked)}"] or []}


def gate_item_ops(mode: str | None, ops: dict[str, Any]) -> dict[str, Any]:
    mode_id = normalize(mode)
    if mode_id == "sandbox" or not ops:
        return {"ok": True, "mode": mode_id, "ops": dict(ops or {})}
    if mode_id == "legit":
        risky = [k for k in ("replace_code", "paste_codes", "mass_level", "mass_mayhem", "add_codes", "match_character_level", "import_items", "add") if k in ops]
        if risky:
            return {
                "ok": False,
                "mode": mode_id,
                "error": (
                    "Vanilla doesn't allow mass gear changes or adding item codes. Choose Everyday or All edits at the top."
                ),
                "blocked": risky,
            }
    return {"ok": True, "mode": mode_id, "ops": dict(ops or {})}
