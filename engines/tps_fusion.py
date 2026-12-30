"""TPS Fusion — preview and merge layers from a donor Pre-Sequel save."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .common import PatchResult


LAYERS = ("class_skills", "backpack", "bank")


def _inspect(engine, path: Path):
    result = engine.inspect(path)
    if not result.ok:
        raise ValueError(result.error or f"Could not open {path.name}")
    if result.kind != "character":
        raise ValueError("Fusion needs two characters.")
    return result


def preview(engine, target: Path, donor: Path, layers: list[str] | None = None) -> dict[str, Any]:
    chosen = [layer for layer in (layers or list(LAYERS)) if layer in LAYERS]
    if not chosen:
        raise ValueError("Choose at least one thing to copy.")
    target_info = _inspect(engine, target)
    donor_info = _inspect(engine, donor)
    target_items = [row for row in target_info.items if row.get("bag") == "backpack"]
    donor_backpack = [row for row in donor_info.items if row.get("bag") == "backpack" and row.get("code")]
    donor_bank = [row for row in donor_info.items if row.get("bag") == "bank" and row.get("code")]

    skill_delta = []
    class_delta = None
    if "class_skills" in chosen:
        # Willow campaign skill snapshot if available; otherwise summary class hint.
        try:
            target_camp = engine.read_campaign(target)
            donor_camp = engine.read_campaign(donor)
            target_class = (
                target_camp.get("class")
                or target_camp.get("player_class")
                or (target_info.summary or {}).get("class")
                or (target_info.summary or {}).get("character_class")
                or ""
            )
            donor_class = (
                donor_camp.get("class")
                or donor_camp.get("player_class")
                or (donor_info.summary or {}).get("class")
                or (donor_info.summary or {}).get("character_class")
                or ""
            )
            if str(target_class) != str(donor_class) and (target_class or donor_class):
                class_delta = {"from": str(target_class or "—"), "to": str(donor_class or "—")}
                skill_delta.append({
                    "asset": "class",
                    "name": "Vault Hunter class",
                    "from": class_delta["from"],
                    "to": class_delta["to"],
                    "kind": "class",
                })
            target_skills = {row.get("asset") or row.get("id"): row for row in target_camp.get("skills") or []}
            donor_skills = list(donor_camp.get("skills") or [])
            donor_keys = set()
            for row in donor_skills:
                key = row.get("asset") or row.get("id")
                donor_keys.add(key)
                before = target_skills.get(key, {})
                before_rank = int(before.get("rank") or 0)
                after_rank = int(row.get("rank") or 0)
                if before_rank != after_rank:
                    skill_delta.append({
                        "asset": key,
                        "name": row.get("name") or key,
                        "from": before_rank,
                        "to": after_rank,
                        "kind": "rank",
                        "tree": row.get("tree") or row.get("branch") or before.get("tree") or "",
                    })
            # Skills present only on the target that the donor layer would drop to 0.
            for key, row in target_skills.items():
                if key in donor_keys:
                    continue
                before_rank = int(row.get("rank") or 0)
                if before_rank:
                    skill_delta.append({
                        "asset": key,
                        "name": row.get("name") or key,
                        "from": before_rank,
                        "to": 0,
                        "kind": "removed",
                        "tree": row.get("tree") or row.get("branch") or "",
                    })
        except Exception:
            skill_delta = [{"asset": "", "name": "Skill tree and class", "from": "?", "to": "donor", "kind": "summary"}]

    conflicts = []
    if "backpack" in chosen and len(target_items) + len(donor_backpack) > 500:
        conflicts.append("The backpack would hold too many items after adding this gear.")

    return {
        "ok": True,
        "layers": chosen,
        "target": {
            "name": target_info.summary.get("name") if isinstance(target_info.summary, dict) else "",
            "level": target_info.summary.get("level") if isinstance(target_info.summary, dict) else None,
            "backpack": len(target_items),
            "bank": len([row for row in target_info.items if row.get("bag") == "bank"]),
        },
        "donor": {
            "name": donor_info.summary.get("name") if isinstance(donor_info.summary, dict) else "",
            "level": donor_info.summary.get("level") if isinstance(donor_info.summary, dict) else None,
            "backpack": len(donor_backpack),
            "bank": len(donor_bank),
        },
        "skillDelta": skill_delta[:120],
        "classDelta": class_delta,
        "itemCounts": {
            "backpackAdd": len(donor_backpack) if "backpack" in chosen else 0,
            "bankAdd": len(donor_bank) if "bank" in chosen else 0,
        },
        "conflicts": conflicts,
        "canApply": not conflicts,
    }


def apply(engine, target: Path, donor: Path, layers: list[str] | None = None) -> PatchResult:
    plan = preview(engine, target, donor, layers)
    if not plan["canApply"]:
        return PatchResult(False, error="; ".join(plan["conflicts"]) or "These characters can't be merged.")
    chosen = plan["layers"]
    changes: list[str] = []

    if "class_skills" in chosen:
        donor_camp = engine.read_campaign(donor)
        skills = donor_camp.get("skills")
        if skills is not None:
            result = engine.apply_campaign(target, {"skills": skills})
            if not result.ok:
                return result
            changes.append(f"Copied class and skills ({len(plan['skillDelta'])} change(s))")
        else:
            changes.append("The other character has no skills to copy")

    donor_info = _inspect(engine, donor)
    if "backpack" in chosen:
        codes = [{"code": row["code"]} for row in donor_info.items if row.get("bag") == "backpack" and row.get("code")]
        if codes:
            result = engine.apply_items(target, {"bag": "backpack", "import_items": codes})
            if not result.ok:
                return result
            changes.append(f"Added {len(codes)} backpack item(s) from the other character")
    if "bank" in chosen:
        codes = [{"code": row["code"]} for row in donor_info.items if row.get("bag") == "bank" and row.get("code")]
        if codes:
            result = engine.apply_items(target, {"bag": "bank", "import_items": codes})
            if not result.ok:
                return result
            changes.append(f"Added {len(codes)} bank item(s) from the other character")

    if not changes:
        return PatchResult(False, error="There is nothing to copy from the other character.")
    return PatchResult(True, changes)
