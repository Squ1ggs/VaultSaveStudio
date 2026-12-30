"""Roster Cockpit helpers — multi-save cards and side-by-side field diffs."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from engines.registry import get_engine

_COMPARE_KEYS = (
    ("name", "Name"),
    ("kind", "Kind"),
    ("level", "Level"),
    ("money", "Money"),
    ("eridium", "Premium currency"),
    ("skill_points", "Skill points"),
    ("mayhem_level", "Mayhem"),
    ("chaos_level", "Chaos"),
    ("overpower_level", "Overpower"),
    ("item_count", "Item count"),
    ("bank_items", "Bank items"),
    ("playthroughs_completed", "Playthroughs completed"),
    ("guardian_rank", "Guardian Rank"),
    ("platform", "Platform"),
)


def _flatten(insp) -> dict[str, Any]:
    s = dict(insp.summary or {})
    s.setdefault("kind", insp.kind)
    s.setdefault("name", s.get("name") or Path(insp.path).stem)
    s.setdefault("item_count", s.get("item_count") or len(insp.items or []))
    if "overpower" in s and "overpower_level" not in s:
        s["overpower_level"] = s["overpower"]
    if "op_level" in s and "overpower_level" not in s:
        s["overpower_level"] = s["op_level"]
    if "chaos" in s and "chaos_level" not in s:
        s["chaos_level"] = s["chaos"]
    if "cash" in s and "money" not in s:
        s["money"] = s["cash"]
    return s


def compare_saves(
    game: str,
    left: str | Path,
    right: str | Path,
    *,
    user_id: str = "",
) -> dict[str, Any]:
    game_id = str(game or "").casefold()
    eng = get_engine(game_id)
    left_path = Path(left)
    right_path = Path(right)
    left_insp = eng.inspect(left_path, user_id=user_id)
    right_insp = eng.inspect(right_path, user_id=user_id)
    if not left_insp.ok:
        raise ValueError(left_insp.error or "The first save could not be opened.")
    if not right_insp.ok:
        raise ValueError(right_insp.error or "The second save could not be opened.")

    left_s = _flatten(left_insp)
    right_s = _flatten(right_insp)
    rows = []
    for key, label in _COMPARE_KEYS:
        lv = left_s.get(key)
        rv = right_s.get(key)
        if lv is None and rv is None:
            continue
        rows.append({
            "key": key,
            "label": label,
            "left": lv,
            "right": rv,
            "same": lv == rv,
        })
    changed = sum(1 for row in rows if not row["same"])
    return {
        "ok": True,
        "game": game_id,
        "left": {"path": str(left_path), "name": left_s.get("name"), "kind": left_insp.kind},
        "right": {"path": str(right_path), "name": right_s.get("name"), "kind": right_insp.kind},
        "rows": rows,
        "changed": changed,
        "summary": (
            f"{left_s.get('name')} and {right_s.get('name')} · {changed} difference(s)"
        ),
    }
