"""BL4 Provenance Guard — obtainable heuristics using Scooter's-backed serial data."""

from __future__ import annotations

from typing import Any

from . import bl4_serial

SUPPORTED = {"bl4"}
MAX_PART_TOKENS = 48


def inspect_code(code: str, game: str = "bl4") -> dict[str, Any]:
    game = str(game or "").casefold()
    if game not in SUPPORTED:
        raise ValueError("This check only works for Borderlands 4 items.")
    serial = str(code or "").strip()
    issues: list[dict[str, str]] = []
    meta = {"name": "", "level": None, "partCount": 0, "tokens": []}
    if not bl4_serial.looks_like_userial(serial):
        return {
            "ok": True,
            "game": "bl4",
            "code": serial,
            "verdict": "unreadable",
            "summary": "Studio could not read this item code.",
            "issues": [{"slot": "serial", "message": "This is not a Borderlands 4 item code. They start with @U.", "severity": "unreadable"}],
            "meta": meta,
            "canRepair": False,
        }
    try:
        decoded = bl4_serial.deserialize_serial(serial)
    except Exception as exc:
        return {
            "ok": True,
            "game": "bl4",
            "code": serial,
            "verdict": "unreadable",
            "summary": "This item code could not be read.",
            "issues": [{"slot": "serial", "message": str(exc), "severity": "unreadable"}],
            "meta": meta,
            "canRepair": False,
        }

    tokens = list(decoded.get("tokens") or [])
    meta["level"] = decoded.get("level")
    meta["partCount"] = len(tokens)
    meta["tokens"] = tokens[:24]
    meta["name"] = str(decoded.get("strings") or [""])[0:1] and (
        (decoded.get("strings") or ["Item"])[0] if decoded.get("strings") else "Item"
    )
    identity = {}
    try:
        identity = bl4_serial.enrich_serial_identity(serial) or {}
        if identity.get("name"):
            meta["name"] = identity["name"]
    except Exception:
        pass

    if len(tokens) > MAX_PART_TOKENS:
        issues.append({
            "slot": "parts",
            "message": f"Has {len(tokens)} parts. Normal items have {MAX_PART_TOKENS} or fewer.",
            "severity": "modded",
        })
    # Duplicate heavy stacks are a common mod signature.
    counts: dict[str, int] = {}
    for token in tokens:
        key = str(token)
        counts[key] = counts.get(key, 0) + 1
    for key, count in counts.items():
        if count >= 6:
            issues.append({
                "slot": "parts",
                "message": f"The same part appears {count} times.",
                "severity": "modded",
            })
            break
    if meta["level"] is not None and not (1 <= int(meta["level"]) <= 70):
        issues.append({
            "slot": "level",
            "message": f"Level {meta['level']} is outside the normal range of 1 to 70.",
            "severity": "modded",
        })
    if not identity.get("name") and not issues:
        issues.append({
            "slot": "identity",
            "message": "Studio doesn't recognise this item by name.",
            "severity": "npc-ok",
        })

    verdict = "obtainable"
    ranks = {"unreadable": 3, "modded": 2, "npc-ok": 1, "obtainable": 0}
    for issue in issues:
        if ranks.get(issue["severity"], 0) > ranks[verdict]:
            verdict = issue["severity"]
    return {
        "ok": True,
        "game": "bl4",
        "code": serial,
        "verdict": verdict,
        "summary": {
            "obtainable": "Looks like a normal item.",
            "npc-ok": "Works, but Studio doesn't recognise this item by name.",
            "modded": "Has something normal items don't have.",
            "unreadable": "Studio could not read this item code.",
        }[verdict],
        "issues": issues,
        "meta": meta,
        "canRepair": verdict in {"modded", "npc-ok"},
    }


def propose_repair(code: str, game: str = "bl4") -> dict[str, Any]:
    report = inspect_code(code, game)
    if report["verdict"] == "unreadable":
        raise ValueError("This item code can't be read, so it can't be fixed.")
    if report["verdict"] == "obtainable":
        return {**report, "repairedCode": report["code"], "changes": [], "appliedStrategy": "none"}
    # Soft repair: clamp level into 1–70 and leave parts intact (safe, undoable).
    changes: list[str] = []
    serial = report["code"]
    level = report["meta"].get("level")
    repaired = serial
    if level is not None and not (1 <= int(level) <= 70):
        patched = bl4_serial.update_serial_level_flexible(serial, max(1, min(70, int(level))))
        if patched:
            repaired = patched
            changes.append("Changed the item level to fit between 1 and 70.")
    if not changes:
        changes.append("Studio can't fix this item automatically. You can edit it in Scooter’s Toolbox.")
    after = inspect_code(repaired, game)
    return {
        **report,
        "repairedCode": repaired,
        "changes": changes,
        "appliedStrategy": "level-clamp" if repaired != serial else "advise-toolbox",
        "after": {"verdict": after["verdict"], "issues": after["issues"], "meta": after["meta"]},
    }
