"""Hybrid Builder — compose a character from donor layers (clean-room).

In the Borderlands editor scene, "hybrid" usually means either:
  1) frankenstein *gear* (illegal / cross-kind parts), or
  2) a *character* assembled from pieces of other saves (class/skills, gear,
     stats, campaign progress).

This module covers (2): pick layers from a donor character onto a Studio
working-copy target, preview a diff, then apply as one undoable Review step.
Account profile hybrids (profile.bin / profile.sav) are a separate, labelled
path — never silently mixed into a character .sav. Cross-game transplants are
out of scope.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from engines.registry import get_engine

WILLOW = frozenset({"bl1", "bl2", "aodk", "tps"})
OAK = frozenset({"bl3", "ttwl"})
SUPPORTED = WILLOW | OAK

LAYERS: tuple[tuple[str, str, str], ...] = (
    ("class_skills", "Class & skill ranks", "Vault Hunter class and skills from the other character."),
    ("stats", "Level & currencies", "Level, cash and Eridium or its equivalent from the other character."),
    ("backpack", "Backpack gear", "Adds the other character's backpack items to this backpack."),
    ("bank", "Bank gear", "Adds the other character's bank items, when both have a bank."),
    ("campaign", "Missions & travel", "Missions and fast travel stations from the other character."),
    ("ammo", "Ammo and resources", "Ammo and resources from the other character."),
)

PROFILE_LAYERS: tuple[tuple[str, str, str], ...] = (
    (
        "profile_keys",
        "Account keys / currencies",
        "Account rank and Diamond Keys from another profile. Golden Keys are not changed.",
    ),
    (
        "profile_bank",
        "Profile bank / lost loot",
        "Adds bank or lost loot items from another profile.",
    ),
)

SOFT_APPEND_WARN = 120

# Oak Character protobuf fields copied for Hybrid campaign / class layers.
_OAK_CLASS_FIELDS = ("player_class_data", "ability_data")
_OAK_CAMPAIGN_FIELDS = (
    "mission_playthroughs_data",
    "active_travel_stations_for_playthrough",
    "last_active_travel_station_for_playthrough",
    "last_overworld_travel_station_for_playthrough",
    "game_state_save_data_for_playthrough",
    "unlocked_echo_logs",
    "playthroughs_completed",
    "last_play_through_index",
)
_OAK_POOL_FIELDS = ("resource_pools",)


def available_layers(game: str) -> list[dict[str, str]]:
    game_id = str(game or "").casefold()
    rows = []
    for lid, label, detail in LAYERS:
        rows.append({"id": lid, "label": label, "detail": detail})
    return rows


def available_profile_layers(game: str) -> list[dict[str, str]]:
    game_id = str(game or "").casefold()
    rows = []
    for lid, label, detail in PROFILE_LAYERS:
        if lid == "profile_bank" and game_id not in OAK:
            continue
        if game_id not in SUPPORTED:
            continue
        rows.append({"id": lid, "label": label, "detail": detail})
    return rows


def _inspect(eng, path: Path, user_id: str = "", *, expect: str = "character"):
    result = eng.inspect(path, user_id=user_id)
    if not result.ok:
        raise ValueError(result.error or f"Could not open {path.name}")
    if expect and result.kind != expect:
        raise ValueError(
            f"Choose a {expect} save. That file is a different kind ({result.kind or 'unknown'})."
        )
    return result


def _bag_codes(insp, bag: str) -> list[dict[str, str]]:
    return [
        {"code": row["code"]}
        for row in (insp.items or [])
        if row.get("bag") == bag and row.get("code")
    ]


def _campaign_snapshot(game_id: str, path: Path) -> dict[str, Any]:
    if game_id == "bl1":
        from engines.bl1_campaign import Campaign

        return Campaign(path.read_bytes()).snapshot()
    eng = get_engine(game_id)
    if hasattr(eng, "read_campaign"):
        return eng.read_campaign(path)
    raise ValueError("Missions and travel can't be copied for this game.")


def _oak_class_path(path: Path, game_id: str) -> str:
    from engines.gvas_oak import GvasFile

    if game_id == "bl3":
        from engines.bl3 import OakSave_pb2
    else:
        from engines.ttwl import OakSave_pb2

    gvas = GvasFile(path)
    char = OakSave_pb2.Character()
    char.ParseFromString(gvas.protobuf)
    return str(getattr(char.player_class_data, "player_class_path", "") or "")


def _oak_class_short(path: Path, game_id: str) -> str:
    raw = _oak_class_path(path, game_id)
    if not raw:
        return ""
    return raw.rsplit(".", 1)[-1].replace("BP_", "").replace("CharacterClass_", "")


def _summary_bits(insp, game_id: str = "") -> dict[str, Any]:
    s = dict(insp.summary or {})
    klass = s.get("class") or s.get("character_class") or s.get("class_path")
    if not klass and game_id in OAK and insp.kind == "character":
        try:
            klass = _oak_class_short(Path(insp.path), game_id)
        except Exception:
            klass = ""
    return {
        "name": s.get("name") or Path(insp.path).stem,
        "level": s.get("level"),
        "class": klass,
        "money": s.get("money") if s.get("money") is not None else s.get("cash"),
        "premium": s.get("eridium") or s.get("moonstones") or s.get("premium"),
        "skill_points": s.get("skill_points"),
        "backpack": len([r for r in (insp.items or []) if r.get("bag") == "backpack"]),
        "bank": len([r for r in (insp.items or []) if r.get("bag") == "bank"]),
        "sibling_profile": s.get("sibling_profile") or "",
        "kind": insp.kind,
    }


def _copy_oak_fields(target: Path, donor: Path, game_id: str, fields: tuple[str, ...]) -> list[str]:
    from engines.gvas_oak import GvasFile

    if game_id == "bl3":
        from engines.bl3 import OakSave_pb2
    else:
        from engines.ttwl import OakSave_pb2

    t_gvas = GvasFile(target)
    d_gvas = GvasFile(donor)
    t_char = OakSave_pb2.Character()
    d_char = OakSave_pb2.Character()
    t_char.ParseFromString(t_gvas.protobuf)
    d_char.ParseFromString(d_gvas.protobuf)
    changed = []
    for name in fields:
        if not hasattr(t_char, name) or not hasattr(d_char, name):
            continue
        getattr(t_char, name).CopyFrom(getattr(d_char, name))
        changed.append(name)
    if not changed:
        return []
    t_gvas.write(target, t_char.SerializeToString())
    return changed


def preview(
    game: str,
    target: str | Path,
    donor: str | Path,
    *,
    layers: list[str] | None = None,
    user_id: str = "",
) -> dict[str, Any]:
    game_id = str(game or "").casefold()
    if game_id not in SUPPORTED:
        raise ValueError("Character Transfer isn't available for this game.")
    allowed = {row["id"] for row in available_layers(game_id)}
    chosen = [layer for layer in (layers or [row["id"] for row in available_layers(game_id)]) if layer in allowed]
    if not chosen:
        raise ValueError("Choose at least one thing to copy.")

    eng = get_engine(game_id)
    target_path = Path(target)
    donor_path = Path(donor)
    t_insp = _inspect(eng, target_path, user_id, expect="character")
    d_insp = _inspect(eng, donor_path, user_id, expect="character")
    target_bits = _summary_bits(t_insp, game_id)
    donor_bits = _summary_bits(d_insp, game_id)

    steps: list[dict[str, Any]] = []
    warnings: list[str] = []
    conflicts: list[str] = []

    t_camp = d_camp = None
    need_camp = any(layer in chosen for layer in ("class_skills", "campaign", "ammo")) and game_id in WILLOW
    if need_camp or (game_id in OAK and "class_skills" in chosen):
        try:
            if game_id in WILLOW or "campaign" in chosen or "ammo" in chosen:
                if game_id in WILLOW or game_id in OAK:
                    t_camp = _campaign_snapshot(game_id, target_path)
                    d_camp = _campaign_snapshot(game_id, donor_path)
        except Exception as exc:
            if game_id in WILLOW:
                conflicts.append(f"Missions, travel and ammo can't be copied: {exc}")

    if "class_skills" in chosen and not conflicts:
        if game_id in OAK:
            try:
                t_class = _oak_class_path(target_path, game_id)
                d_class = _oak_class_path(donor_path, game_id)
            except Exception as exc:
                conflicts.append(f"The class can't be copied: {exc}")
                t_class = d_class = ""
            if not conflicts:
                if t_class != d_class:
                    steps.append({
                        "id": "class",
                        "label": "Vault Hunter class",
                        "from": t_class.rsplit(".", 1)[-1] if t_class else "—",
                        "to": d_class.rsplit(".", 1)[-1] if d_class else "—",
                    })
                steps.append({
                    "id": "skills",
                    "label": "Skill tree",
                    "from": "target ability_data",
                    "to": "from the other character",
                })
                if t_class != d_class:
                    warnings.append(
                        "The skill tree comes from the other character. This character keeps its name and save slot."
                    )
        elif d_camp is not None:
            t_class = (t_camp or {}).get("class_path") or target_bits.get("class")
            d_class = (d_camp or {}).get("class_path") or donor_bits.get("class")
            t_skills = (t_camp or {}).get("skills") or []
            d_skills = (d_camp or {}).get("skills") or []
            if str(t_class) != str(d_class):
                steps.append({
                    "id": "class",
                    "label": "Vault Hunter class",
                    "from": str(t_class or "—"),
                    "to": str(d_class or "—"),
                })
            if t_skills != d_skills:
                steps.append({
                    "id": "skills",
                    "label": "Skill ranks",
                    "from": f"{len(t_skills)} skill(s)",
                    "to": f"{len(d_skills)} skill(s) from the other character",
                })
            if game_id == "bl1" and d_class and str(t_class) != str(d_class):
                warnings.append(
                    "This character keeps its name and slot. The class and skills come from the other character."
                )

    if "stats" in chosen:
        if donor_bits.get("level") is not None and donor_bits.get("level") != target_bits.get("level"):
            steps.append({
                "id": "level",
                "label": "Level",
                "from": target_bits.get("level"),
                "to": donor_bits.get("level"),
            })
        if donor_bits.get("money") is not None and donor_bits.get("money") != target_bits.get("money"):
            steps.append({
                "id": "money",
                "label": "Cash / money",
                "from": target_bits.get("money"),
                "to": donor_bits.get("money"),
            })
        if donor_bits.get("premium") is not None and donor_bits.get("premium") != target_bits.get("premium"):
            steps.append({
                "id": "premium",
                "label": "Premium currency",
                "from": target_bits.get("premium"),
                "to": donor_bits.get("premium"),
            })
        if (
            donor_bits.get("skill_points") is not None
            and donor_bits.get("skill_points") != target_bits.get("skill_points")
        ):
            steps.append({
                "id": "skill_points",
                "label": "Unspent skill points",
                "from": target_bits.get("skill_points"),
                "to": donor_bits.get("skill_points"),
            })

    if "backpack" in chosen:
        add_n = len(_bag_codes(d_insp, "backpack"))
        steps.append({
            "id": "backpack",
            "label": "Append backpack gear",
            "from": f"{target_bits['backpack']} item(s)",
            "to": f"+{add_n} from the other character",
        })
        if add_n >= SOFT_APPEND_WARN:
            warnings.append(
                f"The other backpack has {add_n} items. This may take a moment."
            )
        if add_n == 0:
            warnings.append("The other backpack has no items that can be copied.")

    if "bank" in chosen:
        add_n = len(_bag_codes(d_insp, "bank"))
        steps.append({
            "id": "bank",
            "label": "Append bank gear",
            "from": f"{target_bits['bank']} item(s)",
            "to": f"+{add_n} from the other character",
        })
        if add_n == 0:
            warnings.append("The other bank is empty, or one of the characters has no bank.")

    if "campaign" in chosen:
        if game_id in OAK:
            steps.append({
                "id": "campaign",
                "label": "Missions, travel and ECHO logs",
                "from": "this character's progress",
                "to": "the other character's progress",
            })
            warnings.append("Missions, travel and ECHO logs are copied together.")
        elif d_camp is not None and not any("Campaign" in c for c in conflicts):
            steps.append({
                "id": "campaign",
                "label": "Missions & travel",
                "from": "target campaign",
                "to": "from the other character",
            })

    if "ammo" in chosen:
        if game_id in OAK:
            steps.append({
                "id": "ammo",
                "label": "Resources",
                "from": "target resource_pools",
                "to": "donor resource_pools",
            })
        elif d_camp is not None and (d_camp.get("ammo") is not None):
            steps.append({
                "id": "ammo",
                "label": "Ammo",
                "from": "{len((t_camp or {}).get('ammo') or [])} type(s)",
                "to": f"{len(d_camp.get('ammo') or [])} type(s) from the other character",
            })

    if not steps and not conflicts:
        conflicts.append("These characters already match. There is nothing to copy.")

    return {
        "ok": True,
        "game": game_id,
        "layers": chosen,
        "target": {"path": str(target_path), **target_bits},
        "donor": {"path": str(donor_path), **donor_bits},
        "steps": steps,
        "warnings": warnings,
        "conflicts": conflicts,
        "canApply": not conflicts and bool(steps),
        "summary": (
            f"{donor_bits.get('name')} → {target_bits.get('name')} · {len(steps)} change(s)"
        ),
        "notes": [
            "The other character's save is never changed.",
            "You can Undo in Review. Your real save changes only when you Install.",
            "Account profile settings are copied separately below.",
            "You can only copy between characters from the same game.",
            "To change the parts of an item, use the item editor.",
        ],
    }


def apply(
    game: str,
    target: str | Path,
    donor: str | Path,
    *,
    layers: list[str] | None = None,
    user_id: str = "",
) -> dict[str, Any]:
    """Apply hybrid layers onto *target* (caller must pass a working copy)."""
    from engines.common import PatchResult

    plan = preview(game, target, donor, layers=layers, user_id=user_id)
    if not plan["canApply"]:
        return {
            "ok": False,
            "error": "; ".join(plan["conflicts"]) or "This can't be copied.",
            "hybrid": plan,
        }

    game_id = plan["game"]
    eng = get_engine(game_id)
    target_path = Path(target)
    donor_path = Path(donor)
    chosen = plan["layers"]
    changes: list[str] = []

    if game_id in OAK:
        if "class_skills" in chosen:
            copied = _copy_oak_fields(target_path, donor_path, game_id, _OAK_CLASS_FIELDS)
            if copied:
                changes.append("Copied class and skills from the other character")
        if "campaign" in chosen:
            copied = _copy_oak_fields(target_path, donor_path, game_id, _OAK_CAMPAIGN_FIELDS)
            if copied:
                changes.append("Copied missions, travel and ECHO logs from the other character")
        if "ammo" in chosen:
            copied = _copy_oak_fields(target_path, donor_path, game_id, _OAK_POOL_FIELDS)
            if copied:
                changes.append("Copied resources from the other character")
    elif any(layer in chosen for layer in ("class_skills", "campaign", "ammo")):
        t_camp = _campaign_snapshot(game_id, target_path)
        d_camp = _campaign_snapshot(game_id, donor_path)
        payload: dict[str, Any] = {}
        if game_id == "bl1":
            payload["revision"] = t_camp["revision"]
        if "class_skills" in chosen:
            if "class_path" in d_camp:
                payload["class_path"] = d_camp["class_path"]
            if "skills" in d_camp:
                payload["skills"] = d_camp["skills"]
            for key in ("skill_data", "saved_skills"):
                if key in d_camp:
                    payload[key] = d_camp[key]
        if "campaign" in chosen:
            for key in ("missions", "travel", "echoes"):
                if key in d_camp and d_camp[key] is not None:
                    payload[key] = d_camp[key]
        if "ammo" in chosen and d_camp.get("ammo") is not None:
            payload["ammo"] = d_camp["ammo"]
        if len(payload) > (1 if game_id == "bl1" else 0):
            result = eng.apply_campaign(target_path, payload, user_id=user_id)
            if not result.ok:
                return {"ok": False, "error": result.error or "Missions or class could not be copied.", "hybrid": plan}
            changes.extend(result.changes or ["Updated class and campaign"])

    if "stats" in chosen:
        actions: dict[str, Any] = {}
        donor_bits = plan["donor"]
        if donor_bits.get("level") is not None:
            actions["set_level"] = int(donor_bits["level"])
        if donor_bits.get("money") is not None:
            actions["set_money"] = int(donor_bits["money"])
        if donor_bits.get("premium") is not None and game_id != "bl1":
            actions["set_premium"] = int(donor_bits["premium"])
        if donor_bits.get("skill_points") is not None:
            actions["set_skill_points"] = int(donor_bits["skill_points"])
        if actions:
            result = eng.apply_simple(target_path, actions, user_id=user_id)
            if not result.ok:
                return {"ok": False, "error": result.error or "Level and money could not be copied.", "hybrid": plan}
            changes.extend(result.changes or ["Updated level and money from the other character"])

    d_insp = _inspect(eng, donor_path, user_id, expect="character")
    if "backpack" in chosen:
        codes = _bag_codes(d_insp, "backpack")
        if codes:
            result = eng.apply_items(
                target_path, {"bag": "backpack", "import_items": codes}, user_id=user_id
            )
            if not result.ok:
                return {"ok": False, "error": result.error or "The backpack items could not be copied.", "hybrid": plan}
            changes.append(f"Added {len(codes)} backpack item(s) from the other character")

    if "bank" in chosen:
        codes = _bag_codes(d_insp, "bank")
        if codes:
            result = eng.apply_items(
                target_path, {"bag": "bank", "import_items": codes}, user_id=user_id
            )
            if not result.ok:
                return {"ok": False, "error": result.error or "The bank items could not be copied.", "hybrid": plan}
            changes.append(f"Added {len(codes)} bank item(s) from the other character")

    if not changes:
        return {"ok": False, "error": "There is nothing to copy from the other character.", "hybrid": plan}

    out = PatchResult(True, changes).to_dict()
    out["hybrid"] = plan
    out["changes"] = list(changes)
    return out


def preview_profile(
    game: str,
    target: str | Path,
    donor: str | Path,
    *,
    layers: list[str] | None = None,
    user_id: str = "",
) -> dict[str, Any]:
    """Preview Hybrid layers between two account profile files (never a character .sav)."""
    game_id = str(game or "").casefold()
    allowed = {row["id"] for row in available_profile_layers(game_id)}
    if not allowed:
        raise ValueError("Profile settings can't be copied for this game.")
    chosen = [layer for layer in (layers or list(allowed)) if layer in allowed]
    if not chosen:
        raise ValueError("Choose at least one thing to copy.")

    eng = get_engine(game_id)
    target_path = Path(target)
    donor_path = Path(donor)
    t_insp = _inspect(eng, target_path, user_id, expect="profile")
    d_insp = _inspect(eng, donor_path, user_id, expect="profile")
    t_sum = dict(t_insp.summary or {})
    d_sum = dict(d_insp.summary or {})
    steps: list[dict[str, Any]] = []
    warnings = [
        "This only changes your account profile. Characters are not changed.",
        "Open your account profile before you apply this.",
    ]
    conflicts: list[str] = []

    if "profile_keys" in chosen:
        if game_id == "bl1":
            steps.append({
                "id": "profile_keys",
                "label": "Golden Keys",
                "from": "unchanged",
                "to": "unchanged",
            })
        else:
            for key, label in (
                ("guardian_rank", "Guardian Rank"),
                ("diamond_keys", "Diamond Keys"),
            ):
                if key in d_sum or key in t_sum:
                    steps.append({
                        "id": key,
                        "label": label,
                        "from": t_sum.get(key),
                        "to": d_sum.get(key),
                    })
            steps.append({
                "id": "profile_keys",
                "label": "Golden Keys",
                "from": "unchanged",
                "to": "unchanged",
            })

    if "profile_bank" in chosen and game_id in OAK:
        t_bank = len([r for r in (t_insp.items or []) if r.get("bag") == "bank" and r.get("code")])
        d_bank = len([r for r in (d_insp.items or []) if r.get("bag") == "bank" and r.get("code")])
        t_lost = len([r for r in (t_insp.items or []) if r.get("bag") == "lost_loot" and r.get("code")])
        d_lost = len([r for r in (d_insp.items or []) if r.get("bag") == "lost_loot" and r.get("code")])
        steps.append({
            "id": "profile_bank",
            "label": "Add profile bank items",
            "from": f"{t_bank} bank / {t_lost} lost loot",
            "to": f"+{d_bank} bank / +{d_lost} lost loot",
        })
        if d_bank + d_lost == 0:
            warnings.append("The other profile has no bank or lost loot items that can be copied.")

    if not steps and not conflicts:
        conflicts.append("These profiles already match. There is nothing to copy.")

    return {
        "ok": True,
        "game": game_id,
        "kind": "profile",
        "layers": chosen,
        "target": {"path": str(target_path), "name": target_path.name, **t_sum},
        "donor": {"path": str(donor_path), "name": donor_path.name, **d_sum},
        "steps": steps,
        "warnings": warnings,
        "conflicts": conflicts,
        "canApply": not conflicts and bool(steps),
        "summary": (
            f"{donor_path.name} → {target_path.name} · {len(steps)} change(s)"
        ),
        "notes": [
            "Characters and account profiles are copied separately.",
            "The other profile is never changed.",
        ],
    }


def apply_profile(
    game: str,
    target: str | Path,
    donor: str | Path,
    *,
    layers: list[str] | None = None,
    user_id: str = "",
) -> dict[str, Any]:
    from engines.common import PatchResult

    plan = preview_profile(game, target, donor, layers=layers, user_id=user_id)
    if not plan["canApply"]:
        return {
            "ok": False,
            "error": "; ".join(plan["conflicts"]) or "This profile can't be copied.",
            "hybrid": plan,
        }

    game_id = plan["game"]
    eng = get_engine(game_id)
    target_path = Path(target)
    donor_path = Path(donor)
    chosen = plan["layers"]
    changes: list[str] = []

    if "profile_keys" in chosen:
        if game_id != "bl3":
            changes.append("Golden Keys left unchanged")
        else:
            actions: dict[str, Any] = {}
            d_sum = plan["donor"]
            for key in ("guardian_rank", "diamond_keys"):
                if d_sum.get(key) is not None:
                    actions[key] = d_sum[key]
            if actions:
                result = eng.apply_profile(target_path, actions, user_id=user_id)
                if not result.ok:
                    return {"ok": False, "error": result.error or "The profile keys could not be copied.", "hybrid": plan}
                changes.extend(result.changes or ["Updated account ranks from the other profile"])
            changes.append("Golden Keys left unchanged")

    if "profile_bank" in chosen and game_id in OAK:
        d_insp = _inspect(eng, donor_path, user_id, expect="profile")
        for bag in ("bank", "lost_loot"):
            codes = _bag_codes(d_insp, bag)
            if not codes:
                continue
            result = eng.apply_items(target_path, {"bag": bag, "import_items": codes}, user_id=user_id)
            if not result.ok:
                return {"ok": False, "error": result.error or f"The profile {bag} could not be copied.", "hybrid": plan}
            changes.append(f"Added {len(codes)} {bag} item(s) from the other profile")

    if not changes:
        return {"ok": False, "error": "There is nothing to copy from the other profile.", "hybrid": plan}

    out = PatchResult(True, changes).to_dict()
    out["hybrid"] = plan
    out["changes"] = list(changes)
    return out
