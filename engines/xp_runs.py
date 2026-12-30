"""XP Runs — mission-state and level desks for XP farming (clean-room).

What the save format actually stores:
  - Mission *state* (not started / active / ready to turn in / finished) and
    objective progress counters.
  - Character level / XP and playthrough unlock flags.
  - Mission *reward XP values are not in the save* — they live in game data.
    Studio can stage turn-ins; it cannot invent higher rewards than the game pays.

Status enums (Studio labels):
  BL1: 0 not started, 1 in progress, 2 ready to turn in, 4 finished
  Willow (BL2/TPS/AODK): 0–5 … 3 ready to turn in, 4 complete
  Oak (BL3/TTWL): no ReadyToTurnIn — only NotStarted/Active/Complete/Failed.
    Oak XP Runs emphasize level desk + fresh playthrough; Active+objectives is
    best-effort for turn-in style play.
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

from engines.registry import get_engine

WILLOW = frozenset({"bl2", "tps", "aodk"})
OAK = frozenset({"bl3", "ttwl"})
SUPPORTED = frozenset({"bl1"}) | WILLOW | OAK

# Per-family "ready to turn in" / complete / active
BL1_READY, BL1_DONE, BL1_ACTIVE = 2, 4, 1
WILLOW_READY, WILLOW_DONE, WILLOW_ACTIVE = 3, 4, 1
OAK_ACTIVE, OAK_DONE = 1, 2

PRESETS: tuple[tuple[str, str, str, tuple[str, ...]], ...] = (
    (
        "ready_turnin",
        "Finish active missions",
        "Makes missions you've started ready to turn in, so you can collect their XP.",
        ("bl1", "bl2", "tps", "aodk"),
    ),
    (
        "replay_for_xp",
        "Turn in finished missions again",
        "Makes finished missions ready to turn in again for the same XP.",
        ("bl1", "bl2", "tps", "aodk"),
    ),
    (
        "fresh_playthrough",
        "Start Normal again",
        "Clears mission progress in Normal so you can play it again. You keep the character.",
        ("bl1", "bl2", "tps", "aodk", "bl3", "ttwl"),
    ),
    (
        "level_desk",
        "Set level",
        "Sets your character to a high level straight away.",
        ("bl1", "bl2", "tps", "aodk", "bl3", "ttwl"),
    ),
)


def available_presets(game: str) -> list[dict[str, str]]:
    game_id = str(game or "").casefold()
    rows = []
    for pid, label, detail, games in PRESETS:
        if game_id in games:
            rows.append({"id": pid, "label": label, "detail": detail})
    return rows


def _limits(game_id: str) -> list[str]:
    notes = [
        "The game decides how much XP each mission gives.",
        "You can Undo in Review. Your real save changes only when you Install.",
    ]
    if game_id in OAK:
        notes.append(
            "In Borderlands 3 and Wonderlands, missions can't be made ready to turn in. Use Set level or Start Normal again."
        )
    if game_id == "bl1":
        notes.append(
            "In Borderlands, some missions may still need you to finish an objective."
        )
    return notes


def _ready_code(game_id: str) -> int:
    if game_id == "bl1":
        return BL1_READY
    if game_id in WILLOW:
        return WILLOW_READY
    return OAK_ACTIVE


def _done_code(game_id: str) -> int:
    if game_id == "bl1":
        return BL1_DONE
    if game_id in WILLOW:
        return WILLOW_DONE
    return OAK_DONE


def _level_cap(game_id: str) -> int:
    return int(getattr(get_engine(game_id), "max_character_level", 80) or 80)


def _read_campaign(game_id: str, path: Path) -> dict[str, Any]:
    if game_id == "bl1":
        from engines.bl1_campaign import Campaign

        return Campaign(path.read_bytes()).snapshot()
    return get_engine(game_id).read_campaign(path)


def _bl1_objective_goals() -> dict[str, list]:
    from engines.bl1_campaign import campaign_catalog

    return dict(campaign_catalog().get("objective_goals") or {})


def preview(
    game: str,
    path: str | Path,
    preset: str,
    *,
    playthrough: int = 0,
    level: int | None = None,
    user_id: str = "",
) -> dict[str, Any]:
    game_id = str(game or "").casefold()
    if game_id not in SUPPORTED:
        raise ValueError("XP Runs isn't available for this game.")
    preset_id = str(preset or "").casefold()
    allowed = {row["id"] for row in available_presets(game_id)}
    if preset_id not in allowed:
        raise ValueError("Choose a setup for this game.")

    eng = get_engine(game_id)
    target = Path(path)
    insp = eng.inspect(target, user_id=user_id)
    if not insp.ok:
        raise ValueError(insp.error or "Could not open the save.")
    if insp.kind != "character":
        raise ValueError("XP Runs needs a character save.")

    summary = dict(insp.summary or {})
    name = summary.get("name") or target.stem
    current_level = summary.get("level")
    steps: list[dict[str, Any]] = []
    warnings: list[str] = []
    conflicts: list[str] = []
    plan: dict[str, Any] = {"preset": preset_id, "playthrough": int(playthrough)}

    if preset_id == "level_desk":
        cap = _level_cap(game_id)
        want = int(level if level is not None else cap)
        want = max(1, min(cap, want))
        steps.append({
            "id": "level",
            "label": "Character level",
            "from": current_level,
            "to": want,
        })
        plan["set_level"] = want
        if current_level == want:
            conflicts.append("Character is already at that level.")
    else:
        try:
            camp = _read_campaign(game_id, target)
        except Exception as exc:
            raise ValueError(f"Missions could not be read: {exc}") from exc
        plan["revision"] = camp.get("revision")

        if preset_id in {"ready_turnin", "replay_for_xp"}:
            if game_id in OAK:
                conflicts.append("Missions can't be made ready to turn in for this game.")
            else:
                ready = _ready_code(game_id)
                done = _done_code(game_id)
                goals = _bl1_objective_goals() if game_id == "bl1" else {}
                count = 0
                samples: list[str] = []
                if game_id == "bl1":
                    tables = camp.get("missions") or []
                    pt = max(0, min(int(playthrough), max(0, len(tables) - 1)))
                    for row in (tables[pt].get("records") if tables else []) or []:
                        st = int(row.get("status") or 0)
                        if preset_id == "ready_turnin" and st != BL1_ACTIVE:
                            continue
                        if preset_id == "replay_for_xp" and st != BL1_DONE:
                            continue
                        count += 1
                        if len(samples) < 8:
                            samples.append(str(row.get("id") or "").rsplit(".", 1)[-1])
                    plan["bl1"] = {
                        "playthrough": pt,
                        "mode": preset_id,
                        "ready": ready,
                        "goals": bool(goals),
                    }
                else:
                    tables = camp.get("missions") or []
                    pt = max(0, min(int(playthrough), max(0, len(tables) - 1)))
                    records = (tables[pt].get("records") if tables else []) or []
                    for row in records:
                        st = int(row.get("status") or 0)
                        if preset_id == "ready_turnin" and st not in {WILLOW_ACTIVE, 2}:
                            continue
                        if preset_id == "replay_for_xp" and st != WILLOW_DONE:
                            continue
                        if st == ready:
                            continue
                        count += 1
                        if len(samples) < 8:
                            samples.append(str(row.get("asset") or "").rsplit(".", 1)[-1])
                    plan["willow"] = {"playthrough": pt, "mode": preset_id, "ready": ready}

                label = "Missions made ready" if preset_id == "ready_turnin" else "Finished missions made ready"
                steps.append({
                    "id": "missions",
                    "label": label,
                    "from": "current statuses",
                    "to": f"{count} mission(s) → ready to turn in",
                })
                if samples:
                    steps.append({
                        "id": "samples",
                        "label": "Includes",
                        "from": "—",
                        "to": ", ".join(samples),
                    })
                if count == 0:
                    conflicts.append("No missions match in the selected playthrough.")
                warnings.append("You get whatever XP the game normally gives for each mission.")

        elif preset_id == "fresh_playthrough":
            if game_id == "bl1":
                tables = camp.get("missions") or []
                pt = 0
                before = len((tables[pt].get("records") if tables else []) or [])
                steps.append({
                    "id": "missions",
                    "label": "Normal playthrough missions",
                    "from": f"{before} mission(s)",
                    "to": "back to the start (side missions are cleared)",
                })
                steps.append({
                    "id": "pt2",
                    "label": "Playthrough 2 unlocked",
                    "from": summary.get("finished_pt1"),
                    "to": 0,
                })
                plan["bl1_fresh"] = True
            elif game_id in WILLOW:
                tables = camp.get("missions") or []
                before = len((tables[0].get("records") if tables else []) or [])
                steps.append({
                    "id": "missions",
                    "label": "Normal mission list",
                    "from": f"{before} mission(s)",
                    "to": "cleared, so you pick them up again in game",
                })
                plan["willow_fresh"] = True
                warnings.append("This clears your Normal missions. You start the story again in game.")
            else:
                # Oak: reset last playthrough index + clear mission list for PT0 via updates remove-all style
                missions = camp.get("missions") or []
                before = len((missions[0].get("records") if missions else []) or [])
                steps.append({
                    "id": "missions",
                    "label": "Normal missions",
                    "from": f"{before} mission(s)",
                    "to": "cleared, so you pick them up again in game",
                })
                plan["oak_fresh"] = True
                plan["revision"] = camp.get("revision")
                warnings.append("This clears your Normal missions. Story characters will offer them again.")

    return {
        "ok": True,
        "game": game_id,
        "preset": preset_id,
        "character": {"name": name, "level": current_level, "path": str(target)},
        "steps": steps,
        "warnings": warnings,
        "conflicts": conflicts,
        "canApply": not conflicts and bool(steps),
        "plan": plan,
        "limits": _limits(game_id),
        "summary": (
            f"{next(p[1] for p in PRESETS if p[0] == preset_id)} · {name} · {len(steps)} step(s)"
        ),
    }


def apply(
    game: str,
    path: str | Path,
    preset: str,
    *,
    playthrough: int = 0,
    level: int | None = None,
    user_id: str = "",
) -> dict[str, Any]:
    from engines.common import PatchResult

    plan_wrap = preview(
        game, path, preset, playthrough=playthrough, level=level, user_id=user_id
    )
    if not plan_wrap["canApply"]:
        return {
            "ok": False,
            "error": "; ".join(plan_wrap["conflicts"]) or "This run can't be applied.",
            "xpRuns": plan_wrap,
        }

    game_id = plan_wrap["game"]
    eng = get_engine(game_id)
    target = Path(path)
    preset_id = plan_wrap["preset"]
    plan = plan_wrap["plan"]
    changes: list[str] = []

    if preset_id == "level_desk":
        result = eng.apply_simple(target, {"set_level": int(plan["set_level"])}, user_id=user_id)
        if not result.ok:
            return {"ok": False, "error": result.error or "The level could not be set.", "xpRuns": plan_wrap}
        changes.extend(result.changes or [f"Level → {plan['set_level']}"])
    elif game_id == "bl1":
        from engines.bl1_campaign import Campaign

        camp = Campaign(target.read_bytes())
        draft = camp.snapshot()
        if preset_id in {"ready_turnin", "replay_for_xp"}:
            goals = _bl1_objective_goals()
            pt = int(plan["bl1"]["playthrough"])
            while len(draft["missions"]) <= pt:
                draft["missions"].append({
                    "playthrough": len(draft["missions"]),
                    "marker": len(draft["missions"]),
                    "tracked": "None",
                    "records": [],
                })
            touched = 0
            for row in draft["missions"][pt]["records"]:
                st = int(row.get("status") or 0)
                if preset_id == "ready_turnin" and st != BL1_ACTIVE:
                    continue
                if preset_id == "replay_for_xp" and st != BL1_DONE:
                    continue
                row["status"] = BL1_READY
                if row.get("id") in goals:
                    row["objectives"] = copy.deepcopy(goals[row["id"]])
                elif preset_id == "replay_for_xp":
                    row["objectives"] = row.get("objectives") or [["None", 1]]
                touched += 1
            result = eng.apply_campaign(
                target, {"revision": draft["revision"], "missions": draft["missions"]}, user_id=user_id
            )
            if not result.ok:
                return {"ok": False, "error": result.error or "The missions could not be changed.", "xpRuns": plan_wrap}
            changes.append(f"Made {touched} mission(s) ready to turn in")
        elif preset_id == "fresh_playthrough":
            draft = camp.snapshot()
            if draft["missions"]:
                # Keep only intro-ish markers; clear side content from Normal table.
                kept = []
                for row in draft["missions"][0].get("records") or []:
                    mid = str(row.get("id") or "")
                    if "IntroStateSaver" in mid or mid.endswith("M_IntroStateSaver"):
                        kept.append({**row, "status": 0, "objectives": []})
                draft["missions"][0]["records"] = kept
                draft["missions"][0]["tracked"] = "None"
            result = eng.apply_campaign(
                target, {"revision": draft["revision"], "missions": draft["missions"]}, user_id=user_id
            )
            if not result.ok:
                return {"ok": False, "error": result.error or "The missions could not be cleared.", "xpRuns": plan_wrap}
            simple = eng.apply_simple(target, {"set_playthrough_bl1": 0}, user_id=user_id)
            if simple.ok:
                changes.extend(simple.changes or [])
            changes.append("Normal missions are back to the start")
    elif game_id in WILLOW:
        camp = eng.read_campaign(target)
        if preset_id in {"ready_turnin", "replay_for_xp"}:
            pt = int(plan["willow"]["playthrough"])
            tables = camp.get("missions") or []
            records = (tables[pt].get("records") if tables else []) or []
            updates = []
            for row in records:
                st = int(row.get("status") or 0)
                if preset_id == "ready_turnin" and st not in {WILLOW_ACTIVE, 2}:
                    continue
                if preset_id == "replay_for_xp" and st != WILLOW_DONE:
                    continue
                if st == WILLOW_READY:
                    continue
                updates.append({
                    "asset": row["asset"],
                    "status": WILLOW_READY,
                    "objectives": list(row.get("objectives") or []),
                    "reward": True,
                    "stage": int(row.get("stage") or 0),
                })
            payload = {
                "revision": camp["revision"],
                "missions": {str(pt): {"updates": updates}},
            }
            result = eng.apply_campaign(target, payload, user_id=user_id)
            if not result.ok:
                return {"ok": False, "error": result.error or "The missions could not be changed.", "xpRuns": plan_wrap}
            changes.append(f"Made {len(updates)} mission(s) ready to turn in")
        elif preset_id == "fresh_playthrough":
            tables = camp.get("missions") or []
            records = (tables[0].get("records") if tables else []) or []
            payload = {
                "revision": camp["revision"],
                "missions": {"0": {"remove": [row["asset"] for row in records], "tracked": ""}},
            }
            result = eng.apply_campaign(target, payload, user_id=user_id)
            if not result.ok:
                return {"ok": False, "error": result.error or "The missions could not be cleared.", "xpRuns": plan_wrap}
            changes.append("Cleared Normal missions")
    elif game_id in OAK and preset_id == "fresh_playthrough":
        camp = eng.read_campaign(target)
        missions = camp.get("missions") or []
        records = (missions[0].get("records") if missions else []) or []
        payload = {
            "revision": camp["revision"],
            "missions": {"0": {"remove": [row["asset"] for row in records]}},
        }
        result = eng.apply_campaign(target, payload, user_id=user_id)
        if not result.ok:
            return {"ok": False, "error": result.error or "The missions could not be cleared.", "xpRuns": plan_wrap}
        changes.append("Cleared Normal missions")

    if not changes:
        return {"ok": False, "error": "Nothing to apply.", "xpRuns": plan_wrap}

    out = PatchResult(True, changes).to_dict()
    out["xpRuns"] = plan_wrap
    out["changes"] = list(changes)
    return out
