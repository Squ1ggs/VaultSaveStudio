"""Provenance Guard — Studio's own obtainable / modded verdicts for Oak gear.

Rules are derived from:
  1. apocalyptech serial DB asset membership (already vendored for BL3/TTWL)
  2. structural sanity limits (part counts, mayhem coherence)
  3. Studio BL3 observed gear balances as an obtainable hint

Repair proposes a cleaned serial. Applying it is the caller's job via the
normal apply_items path so undo/redo and the review drawer stay in charge.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from . import oak_items

SUPPORTED = {"bl3", "ttwl", "bl4"}

# Soft structural ceilings. Real drop gear rarely exceeds these; stacked
# duplicate barrels / terror anoints are a common mod signature.
MAX_CORE_PARTS = 18
MAX_GENERIC_PARTS = 4


@lru_cache(maxsize=1)
def _bl3_catalog_balances() -> dict[str, dict[str, Any]]:
    """Only observed builds qualify. A frame or private import is not drop evidence."""
    from .bl3_library import _studio
    out = {}
    for row in _studio():
        if not row["frame"]:
            out.setdefault(row["balance"],{k:row[k] for k in ("name","code","level")})
    return out


def _short(path: str | None) -> str:
    if not path:
        return ""
    return str(path).rsplit(".", 1)[-1]


def _slot_issue(slot: str, message: str, *, severity: str = "modded") -> dict[str, str]:
    return {"slot": slot, "message": message, "severity": severity}


def _inspect_serial(code: str, game: str) -> tuple[Any | None, list[dict], dict]:
    issues: list[dict] = []
    meta = {
        "name": "",
        "balance": "",
        "balanceShort": "",
        "manufacturer": "",
        "level": None,
        "mayhem": None,
        "chaos": None,
        "partsParsed": False,
        "partCount": 0,
        "genericCount": 0,
        "catalogMatch": None,
    }
    try:
        raw = oak_items.validated_code(code, game)
        ser = oak_items._parse(raw, game)
    except Exception as exc:
        issues.append(_slot_issue("serial", "This item code could not be read.", severity="unreadable"))
        return None, issues, meta

    if not getattr(ser, "can_parse", False):
        issues.append(_slot_issue("serial", "This item code could not be read.", severity="unreadable"))
        return None, issues, meta

    balance = getattr(ser, "_balance", None) or ""
    meta["balance"] = balance
    meta["balanceShort"] = getattr(ser, "_balance_short", None) or _short(balance)
    meta["name"] = str(getattr(ser, "_eng_name", None) or meta["balanceShort"] or "Item")
    meta["manufacturer"] = _short(getattr(ser, "_manufacturer", None))
    meta["level"] = ser.level
    meta["partsParsed"] = bool(getattr(ser, "parts_parsed", False))
    if game == "ttwl":
        try:
            meta["chaos"] = ser.chaos_level
        except Exception:
            meta["chaos"] = getattr(ser, "_chaos_level", None)
    else:
        try:
            meta["mayhem"] = ser.mayhem_level
        except Exception:
            meta["mayhem"] = None

    if not getattr(ser, "can_parse_parts", False) or not getattr(ser, "_part_invkey", None):
        issues.append(_slot_issue("balance", "Studio doesn't know which parts this item normally has.", severity="npc-ok"))

    core = list(getattr(ser, "_parts", None) or [])
    generic = list(getattr(ser, "_generic_parts", None) or [])
    meta["partCount"] = len(core)
    meta["genericCount"] = len(generic)

    db = ser.serial_db
    invkey = getattr(ser, "_part_invkey", None)
    unknown_core = 0
    for path, index in core:
        resolved = db.get_part(invkey, index) if invkey else None
        if resolved is None and path is None:
            unknown_core += 1
            issues.append(_slot_issue("part", "Has a part Studio doesn't recognise.", severity="modded"))
    unknown_generic = 0
    mayhem_parts = []
    for path, index in generic:
        resolved = db.get_part("InventoryGenericPartData", index)
        label = _short(path or resolved)
        if resolved is None and path is None:
            unknown_generic += 1
            issues.append(_slot_issue("generic", "Has a bonus effect Studio doesn't recognise.", severity="modded"))
        if label.lower().startswith("part_weaponmayhemlevel_"):
            mayhem_parts.append(label)

    if len(core) > MAX_CORE_PARTS:
        issues.append(_slot_issue(
            "parts",
            f"Has {len(core)} parts. Normal items have {MAX_CORE_PARTS} or fewer.",
            severity="modded",
        ))
    if len(generic) > MAX_GENERIC_PARTS:
        issues.append(_slot_issue(
            "generic",
            f"Has {len(generic)} bonus effects. Normal items have {MAX_GENERIC_PARTS} or fewer.",
            severity="modded",
        ))
    if len(mayhem_parts) > 1:
        issues.append(_slot_issue("mayhem", "Has more than one Mayhem level.", severity="modded"))

    # Duplicate unique barrels / materials are a common cheat signature.
    unique_names = [_short(path) for path, _ in core if path]
    dupes = {name for name in unique_names if unique_names.count(name) >= 4 and ("Barrel" in name or "Body" in name or "Grip" in name)}
    if dupes:
        sample = next(iter(dupes))
        issues.append(_slot_issue("parts", f"The same part is used too many times ({sample}).", severity="modded"))

    if game == "bl3" and balance:
        catalog = _bl3_catalog_balances()
        match = catalog.get(balance)
        if match:
            meta["catalogMatch"] = match
        elif not any(issue["severity"] == "modded" for issue in issues):
            issues.append(_slot_issue(
                "balance",
                "Studio doesn't recognise this item by name.",
                severity="npc-ok",
            ))

    if not getattr(ser, "parts_parsed", False) and not any(issue["severity"] == "modded" for issue in issues):
        issues.append(_slot_issue(
            "serial",
            "Some parts could not be checked fully.",
            severity="npc-ok",
        ))

    return ser, issues, meta


def _verdict_from_issues(issues: list[dict]) -> str:
    ranks = {"unreadable": 3, "modded": 2, "npc-ok": 1, "obtainable": 0}
    worst = "obtainable"
    for issue in issues:
        if ranks.get(issue["severity"], 0) > ranks[worst]:
            worst = issue["severity"]
    return worst


def inspect_code(code: str, game: str) -> dict[str, Any]:
    game = str(game or "").casefold()
    if game == "bl4":
        from . import bl4_provenance

        return bl4_provenance.inspect_code(code, game)
    if game not in {"bl3", "ttwl"}:
        raise ValueError("Items can be checked for Borderlands 3, Wonderlands and Borderlands 4.")
    ser, issues, meta = _inspect_serial(code, game)
    verdict = _verdict_from_issues(issues) if issues else "obtainable"
    if ser is None:
        verdict = "unreadable"
    return {
        "ok": True,
        "game": game,
        "code": str(code).strip(),
        "verdict": verdict,
        "summary": {
            "obtainable": "Looks like a normal item.",
            "npc-ok": "Works, but Studio doesn't recognise this item by name.",
            "modded": "Has something normal items don't have.",
            "unreadable": "Studio could not read this item code.",
        }[verdict],
        "issues": issues,
        "meta": meta,
        "canRepair": verdict in {"modded", "npc-ok"} and ser is not None,
    }


def _dedupe_keep_order(pairs: list[tuple]) -> list[tuple]:
    seen = set()
    out = []
    for path, index in pairs:
        key = (path, index)
        # Allow limited repeats (elemental accessories) but hard-cap identical stacks.
        count = sum(1 for other in out if other == key)
        if count >= 2:
            continue
        out.append((path, index))
        seen.add(key)
    return out


def propose_repair(code: str, game: str) -> dict[str, Any]:
    game = str(game or "").casefold()
    if game == "bl4":
        from . import bl4_provenance

        return bl4_provenance.propose_repair(code, game)
    report = inspect_code(code, game)
    if report["verdict"] == "unreadable":
        raise ValueError("This item code can't be read, so it can't be fixed.")
    if report["verdict"] == "obtainable":
        return {**report, "repairedCode": report["code"], "changes": [], "appliedStrategy": "none"}

    ser, _, meta = _inspect_serial(code, game)
    assert ser is not None
    changes: list[str] = []
    strategy = "sanitize"

    # Prefer catalog twin when the balance is known in our drop library.
    if game == "bl3" and meta.get("catalogMatch"):
        twin = meta["catalogMatch"]
        repaired = twin["code"]
        # Match the player's item level when possible.
        if meta.get("level") and twin.get("level") != meta["level"]:
            leveled = oak_items.set_level(oak_items.validated_code(repaired, "bl3"), int(meta["level"]), "bl3")
            if leveled:
                repaired = oak_items.serial_to_code(leveled, "BL3")
                changes.append(f"Replace with the normal '{twin['name']}' at level {meta['level']}")
            else:
                changes.append(f"Replace with the normal '{twin['name']}'")
        else:
            changes.append(f"Replace with the normal '{twin['name']}'")
        strategy = "catalog-twin"
        after = inspect_code(repaired, game)
        return {
            **report,
            "repairedCode": repaired,
            "changes": changes,
            "appliedStrategy": strategy,
            "after": {"verdict": after["verdict"], "issues": after["issues"], "meta": after["meta"]},
        }

    # Sanitize in place: trim stacks, unknown indices, excess anointments.
    if not getattr(ser, "can_parse_parts", False):
        raise ValueError("Studio doesn't have a normal version of this item to fix it with.")

    core = _dedupe_keep_order(list(getattr(ser, "_parts", None) or []))
    if len(core) > MAX_CORE_PARTS:
        core = core[:MAX_CORE_PARTS]
        changes.append(f"Keep only {MAX_CORE_PARTS} parts")
    elif len(core) < len(ser._parts or []):
        changes.append("Remove repeated parts")

    generics = []
    mayhem_kept = False
    for path, index in list(getattr(ser, "_generic_parts", None) or []):
        label = _short(path).lower()
        resolved = ser.serial_db.get_part("InventoryGenericPartData", index)
        if resolved is None and path is None:
            changes.append("Remove a bonus effect Studio doesn't recognise")
            continue
        if label.startswith("part_weaponmayhemlevel_"):
            if mayhem_kept:
                changes.append("Remove the extra Mayhem level")
                continue
            mayhem_kept = True
        generics.append((path, index))
    if len(generics) > MAX_GENERIC_PARTS:
        # Prefer keeping mayhem + earliest anointments.
        mayhem = [row for row in generics if _short(row[0]).lower().startswith("part_weaponmayhemlevel_")]
        others = [row for row in generics if row not in mayhem]
        generics = mayhem[:1] + others[: max(0, MAX_GENERIC_PARTS - len(mayhem[:1]))]
        changes.append(f"Keep only {MAX_GENERIC_PARTS} bonus effects")

    ser._parts = core
    ser._generic_parts = generics
    ser.changed_parts = True
    seed = ser.orig_seed
    ser._deparse_serial()
    ser.orig_seed = seed
    raw = ser.get_serial_number(orig_seed=True)
    repaired = oak_items.serial_to_code(raw, "WL" if game == "ttwl" else "BL3")
    if not changes:
        changes.append("Clean up the item code")
    after = inspect_code(repaired, game)
    return {
        **report,
        "repairedCode": repaired,
        "changes": changes,
        "appliedStrategy": strategy,
        "after": {"verdict": after["verdict"], "issues": after["issues"], "meta": after["meta"]},
    }


def inspect_bag(items: list[dict], game: str) -> dict[str, Any]:
    game = str(game or "").casefold()
    if game not in SUPPORTED:
        raise ValueError("Items can be checked for Borderlands 3, Wonderlands and Borderlands 4.")
    rows = []
    tallies = {"obtainable": 0, "npc-ok": 0, "modded": 0, "unreadable": 0, "skipped": 0}
    for item in items:
        code = item.get("code") or item.get("serial")
        if not code:
            tallies["skipped"] += 1
            continue
        try:
            report = inspect_code(code, game)
        except ValueError:
            tallies["skipped"] += 1
            continue
        tallies[report["verdict"]] = tallies.get(report["verdict"], 0) + 1
        rows.append({
            "index": item.get("index"),
            "bag": item.get("bag"),
            "name": report["meta"].get("name") or item.get("name") or "",
            "code": report["code"],
            "verdict": report["verdict"],
            "issueCount": len(report["issues"]),
            "summary": report["summary"],
            "canRepair": report["canRepair"],
        })
    return {"ok": True, "game": game, "tallies": tallies, "items": rows, "total": len(rows)}
