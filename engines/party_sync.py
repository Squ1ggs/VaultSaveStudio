"""Party Sync — match level / mayhem-chaos-OP / gear tier between characters.

Preview-only until apply; writes go through apply_simple on the target working
copy as one undoable Review step. Never dumps a full godroll inventory.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from engines.registry import get_engine

POLICIES = (
    ("level", "Match character level"),
    ("power", "Match Mayhem / Chaos / Overpower when present"),
    ("gear_level", "Match backpack item levels to the target character level"),
)


def _summary_fields(insp) -> dict[str, Any]:
    s = insp.summary or {}
    return {
        "name": s.get("name") or Path(insp.path).stem,
        "kind": insp.kind,
        "level": s.get("level"),
        "mayhem_level": s.get("mayhem_level"),
        "chaos_level": s.get("chaos_level") or s.get("chaos"),
        "overpower": s.get("overpower") or s.get("op_level"),
        "money": s.get("money") or s.get("cash"),
        "skill_points": s.get("skill_points"),
        "item_count": s.get("item_count") or len(insp.items or []),
    }


def preview(
    game: str,
    donor: str | Path,
    target: str | Path,
    *,
    policies: list[str] | None = None,
    user_id: str = "",
) -> dict[str, Any]:
    game_id = str(game or "").casefold()
    eng = get_engine(game_id)
    donor_path = Path(donor)
    target_path = Path(target)
    d_insp = eng.inspect(donor_path, user_id=user_id)
    t_insp = eng.inspect(target_path, user_id=user_id)
    if not d_insp.ok:
        raise ValueError(d_insp.error or "The other save could not be opened.")
    if not t_insp.ok:
        raise ValueError(t_insp.error or "This save could not be opened.")
    if d_insp.kind != "character" or t_insp.kind != "character":
        raise ValueError("Party Sync needs two characters.")

    selected = {p for p in (policies or ["level", "power", "gear_level"]) if p in {x[0] for x in POLICIES}}
    if not selected:
        selected = {"level"}

    donor_s = _summary_fields(d_insp)
    target_s = _summary_fields(t_insp)
    steps: list[dict[str, Any]] = []
    actions: dict[str, Any] = {}

    if "level" in selected and donor_s.get("level") is not None:
        lvl = int(donor_s["level"])
        steps.append({
            "id": "level",
            "label": f"Set level to {lvl}",
            "from": target_s.get("level"),
            "to": lvl,
        })
        actions["set_level"] = lvl

    if "power" in selected:
        if game_id == "bl3" and donor_s.get("mayhem_level") is not None:
            mh = int(donor_s["mayhem_level"] or 0)
            steps.append({
                "id": "mayhem",
                "label": f"Set Mayhem to {mh}",
                "from": target_s.get("mayhem_level"),
                "to": mh,
            })
            actions["set_mayhem"] = mh
        elif game_id == "ttwl":
            ch = donor_s.get("chaos_level")
            if ch is None:
                ch = donor_s.get("mayhem_level")
            if ch is not None:
                ch = int(ch or 0)
                steps.append({
                    "id": "chaos",
                    "label": f"Set Chaos to {ch}",
                    "from": target_s.get("chaos_level") or target_s.get("mayhem_level"),
                    "to": ch,
                })
                # Wonderlands apply_simple maps set_mayhem onto Chaos.
                actions["set_mayhem"] = ch
        elif game_id == "bl2" and donor_s.get("overpower") is not None:
            op = int(donor_s["overpower"] or 0)
            steps.append({
                "id": "overpower",
                "label": f"Set Overpower to {op}",
                "from": target_s.get("overpower"),
                "to": op,
            })
            actions["set_overpower"] = op

    if "gear_level" in selected:
        steps.append({
            "id": "gear_level",
            "label": "Match backpack item levels to the character level",
            "from": "current gear levels",
            "to": "character level",
        })
        actions["items_to_level"] = True

    if not actions:
        raise ValueError("Nothing to change. These characters already match.")

    return {
        "ok": True,
        "game": game_id,
        "donor": {"path": str(donor_path), **donor_s},
        "target": {"path": str(target_path), **target_s},
        "policies": sorted(selected),
        "steps": steps,
        "actions": actions,
        "summary": (
            f"{donor_s.get('name')} → {target_s.get('name')} · {len(steps)} change(s)"
        ),
    }


def available_policies(game: str) -> list[dict[str, str]]:
    game_id = str(game or "").casefold()
    rows = [{"id": "level", "label": "Match character level"}]
    if game_id == "bl3":
        rows.append({"id": "power", "label": "Match Mayhem level"})
    elif game_id == "ttwl":
        rows.append({"id": "power", "label": "Match Chaos level"})
    elif game_id in {"bl2", "tps", "aodk"}:
        rows.append({"id": "power", "label": "Match Overpower level"})
    rows.append({"id": "gear_level", "label": "Match backpack item levels to character"})
    return rows
