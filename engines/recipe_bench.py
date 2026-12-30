"""Recipe Bench — named undoable batch recipes (Recipe → Steps → Patch).

Built-in recipes compose existing apply_simple actions. Custom recipes persist
beside the app. Apply goes through the working-copy history as one labeled step.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

from config import ROOT

STORE = ROOT / "recipe_bench.json"
PACK_VERSION = 1

# Studio-owned recipes. Labels are original VSS wording (not CLI flag dumps).
_BUILTIN: list[dict[str, Any]] = [
    {
        "id": "builtin-ready-room",
        "name": "Ready Room",
        "games": ["bl2", "tps", "aodk", "bl3", "ttwl", "bl1"],
        "description": "Maximum money, premium currency and skill points.",
        "steps": [
            {"id": "money", "label": "Max money", "patch": {"max_money": True}},
            {"id": "premium", "label": "Max premium currency", "patch": {"max_eridium": True, "max_moonstone": True}},
            {"id": "skills", "label": "Max skill points", "patch": {"max_skill_points": True}},
        ],
    },
    {
        "id": "builtin-pack-mule",
        "name": "Pack Mule",
        "games": ["bl2", "tps", "aodk", "bl3", "ttwl", "bl1"],
        "description": "Maximum backpack space and storage upgrades.",
        "steps": [
            {"id": "backpack", "label": "Max backpack space and upgrades", "patch": {"max_backpack": True, "unlock_sdu": True}},
        ],
    },
    {
        "id": "builtin-level-sync",
        "name": "Match Gear to Level",
        "games": ["bl1", "bl2", "tps", "aodk", "bl3", "ttwl"],
        "description": "Match every backpack item level to the character level.",
        "steps": [
            {"id": "items", "label": "Match item levels to character", "patch": {"items_to_level": True}},
        ],
    },
    {
        "id": "builtin-bl3-mayhem-desk",
        "name": "Mayhem Ready",
        "games": ["bl3"],
        "description": "Unlocks Mayhem, True Vault Hunter Mode and equipment slots, and refills ammo.",
        "steps": [
            {"id": "mayhem", "label": "Unlock Mayhem", "patch": {"unlock_mayhem": True}},
            {"id": "tvhm", "label": "Unlock True Vault Hunter Mode", "patch": {"unlock_tvhm": True}},
            {"id": "slots", "label": "Unlock equipment slots", "patch": {"unlock_slots_bl3": True}},
            {"id": "ammo", "label": "Max ammo upgrades and refill", "patch": {"max_ammo_sdus_bl3": True, "refill_ammo_bl3": True}},
        ],
    },
    {
        "id": "builtin-bl2-uvhm-desk",
        "name": "Ultimate Ready",
        "games": ["bl2"],
        "description": "Unlocks Ultimate Vault Hunter Mode and weapon slots, and maxes ammo and bank upgrades.",
        "steps": [
            {"id": "uvhm", "label": "Unlock Ultimate Vault Hunter Mode", "patch": {"unlock_uvhm_bl2": True}},
            {"id": "slots", "label": "Unlock weapon slots", "patch": {"unlock_slots_bl2": True}},
            {"id": "ammo", "label": "Max ammo upgrades and refill", "patch": {"max_ammo_bl2": True}},
            {"id": "bank", "label": "Max bank upgrades", "patch": {"max_bank_bl2": True}},
        ],
    },
    {
        "id": "builtin-ttwl-chaos-desk",
        "name": "Chaos Ready",
        "games": ["ttwl"],
        "description": "Unlocks Chaos 100, equipment slots, your class feat and a second class.",
        "steps": [
            {"id": "chaos", "label": "Unlock Chaos 100", "patch": {"unlock_chaos_ttwl": True}},
            {"id": "slots", "label": "Unlock equipment slots", "patch": {"unlock_slots_ttwl": True}},
            {"id": "feat", "label": "Unlock class feat", "patch": {"unlock_feat_ttwl": True}},
            {"id": "multi", "label": "Unlock second class", "patch": {"unlock_multiclass_ttwl": True}},
            {"id": "ammo", "label": "Max ammo upgrades and refill", "patch": {"max_ammo_ttwl": True}},
        ],
    },
    {
        "id": "builtin-bl4-field-kit",
        "name": "Field Kit",
        "games": ["bl4"],
        "description": "Refills ammo and repkits, and maxes storage upgrades, specialization and endgame tiers.",
        "steps": [
            {"id": "ammo", "label": "Refill ammo and repkits", "patch": {"max_ammo_bl4": True}},
            {"id": "sdu", "label": "Max storage upgrades", "patch": {"max_sdu_bl4": True}},
            {"id": "spec", "label": "Max specialization", "patch": {"unlock_specialization_bl4": True}},
            {"id": "post", "label": "Unlock endgame tiers", "patch": {"unlock_postgame_bl4": True}},
        ],
    },
]


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _empty() -> dict:
    return {"version": PACK_VERSION, "custom": []}


def _read() -> dict:
    try:
        data = json.loads(STORE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return _empty()
    if not isinstance(data, dict) or not isinstance(data.get("custom"), list):
        raise ValueError("Your saved recipes could not be read.")
    return data


def _write(data: dict) -> None:
    with tempfile.TemporaryDirectory(dir=STORE.parent) as folder:
        temp = Path(folder) / STORE.name
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temp, STORE)


def _validate_recipe(raw: dict, *, require_id: bool = False) -> dict[str, Any]:
    name = str(raw.get("name") or "").strip()
    if not name or len(name) > 80 or not name.isprintable():
        raise ValueError("Enter a recipe name between 1 and 80 characters.")
    games = [str(g).casefold() for g in (raw.get("games") or []) if str(g).strip()]
    if not games:
        raise ValueError("Choose at least one game for this recipe.")
    steps_in = raw.get("steps") or []
    if not isinstance(steps_in, list) or not steps_in:
        raise ValueError("Add at least one step.")
    steps: list[dict[str, Any]] = []
    for i, step in enumerate(steps_in):
        if not isinstance(step, dict):
            raise ValueError("One of the recipe steps is not valid.")
        label = str(step.get("label") or f"Step {i + 1}").strip()[:80]
        patch = step.get("patch") or {}
        if not isinstance(patch, dict) or not patch:
            raise ValueError(f"The step “{label}” doesn't change anything.")
        steps.append({
            "id": str(step.get("id") or f"step-{i + 1}"),
            "label": label,
            "patch": dict(patch),
        })
    out = {
        "id": str(raw.get("id") or ""),
        "name": name,
        "games": games,
        "description": str(raw.get("description") or "").strip()[:240],
        "steps": steps,
        "builtin": bool(raw.get("builtin")),
    }
    if require_id and not out["id"]:
        raise ValueError("Choose a recipe.")
    return out


def list_recipes(game: str = "") -> dict[str, Any]:
    game_f = str(game or "").casefold()
    rows: list[dict[str, Any]] = []
    for raw in _BUILTIN:
        recipe = {**raw, "builtin": True}
        if game_f and game_f not in recipe["games"]:
            continue
        rows.append(recipe)
    data = _read()
    for raw in data["custom"]:
        recipe = {**raw, "builtin": False}
        if game_f and game_f not in [g.casefold() for g in recipe.get("games") or []]:
            continue
        rows.append(recipe)
    return {"ok": True, "recipes": rows}


def get_recipe(recipe_id: str) -> dict[str, Any]:
    rid = str(recipe_id or "")
    for raw in _BUILTIN:
        if raw["id"] == rid:
            return {**raw, "builtin": True}
    data = _read()
    for raw in data["custom"]:
        if raw.get("id") == rid:
            return {**raw, "builtin": False}
    raise ValueError("That recipe could not be found.")


def save_custom(raw: dict) -> dict[str, Any]:
    recipe = _validate_recipe(raw)
    data = _read()
    if recipe["id"]:
        found = False
        for i, existing in enumerate(data["custom"]):
            if existing.get("id") == recipe["id"]:
                if existing.get("builtin"):
                    raise ValueError("Built-in recipes can't be changed.")
                recipe["updatedAt"] = _now()
                recipe["createdAt"] = existing.get("createdAt") or _now()
                data["custom"][i] = recipe
                found = True
                break
        if not found:
            recipe["id"] = recipe["id"] or str(uuid.uuid4())
            recipe["createdAt"] = _now()
            data["custom"].append(recipe)
    else:
        recipe["id"] = str(uuid.uuid4())
        recipe["createdAt"] = _now()
        data["custom"].append(recipe)
    recipe["builtin"] = False
    _write(data)
    return {"ok": True, "recipe": recipe}


def delete_custom(recipe_id: str) -> dict[str, Any]:
    data = _read()
    before = len(data["custom"])
    data["custom"] = [r for r in data["custom"] if r.get("id") != recipe_id]
    if len(data["custom"]) == before:
        raise ValueError("That recipe could not be found.")
    _write(data)
    return {"ok": True, "deleted": recipe_id}


def merge_patches(steps: list[dict[str, Any]]) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    for step in steps:
        patch = step.get("patch") or {}
        for key, value in patch.items():
            if key in merged and merged[key] != value and not isinstance(value, bool):
                # Later step wins for scalars; bools OR together.
                merged[key] = value
            elif key in merged and isinstance(value, bool):
                merged[key] = bool(merged[key]) or bool(value)
            else:
                merged[key] = value
    return merged


def preview(recipe_id: str, *, game: str = "", summary: dict | None = None) -> dict[str, Any]:
    recipe = get_recipe(recipe_id)
    game_f = str(game or "").casefold()
    if game_f and game_f not in [g.casefold() for g in recipe.get("games") or []]:
        raise ValueError("That recipe is not available for this game.")
    summary = summary or {}
    steps = []
    for step in recipe["steps"]:
        steps.append({
            "id": step["id"],
            "label": step["label"],
            "patch": dict(step["patch"]),
            "detail": step["label"],
        })
    return {
        "ok": True,
        "recipe": recipe,
        "steps": steps,
        "mergedPatch": merge_patches(recipe["steps"]),
        "targetHint": summary.get("name") or summary.get("kind") or "the open save",
        "summary": f"{recipe['name']} · {len(steps)} step(s)",
    }


def patch_for_apply(recipe_id: str, *, game: str = "") -> dict[str, Any]:
    previewed = preview(recipe_id, game=game)
    return {
        "recipe": previewed["recipe"],
        "actions": previewed["mergedPatch"],
        "label": f"Recipe · {previewed['recipe']['name']}",
    }
