"""BL3 platform helpers — PC / PS4 / Nintendo Switch.

Container facts (clean-room; no third-party editor code):
  After a homebrew dump (Checkpoint / JKSV / similar) the inner BL3 file is the
  same Oak GVAS + XOR payload Studio already opens for PC. Character and profile
  use different XOR magics (see engines.gvas_oak). There is no separate Switch
  AES wrapper like BL4 PS5.

  Item serial *bit packing* differs: Switch InventorySerialNumberDatabase reports
  database version 63+, while Studio's bundled PC catalog tops out at 62. Gear
  written on Switch therefore fails part/index decode against the PC DB even when
  the GVAS wrapper decrypts cleanly. Empty-inventory dumps can look like PC.

  PS4 advanced-mode extracts are likewise GVAS once unwrapped; Studio treats them
  as payload peers of PC (no STFS/PARAM writer).

Write-back: re-inject the edited .sav with the same save manager used to dump.
Studio never claims silent Nintendo resign of sealed title folders.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Literal

ROOT = Path(__file__).resolve().parents[1]
TP = ROOT / "third_party"
if str(TP) not in sys.path:
    sys.path.insert(0, str(TP))

Platform = Literal["pc", "ps4", "switch", "unknown"]

# Bundled apocalyptech / Gibbed PC InventorySerialNumberDatabase max version.
PC_SERIAL_DB_MAX = 62
# Publicly reported Switch BL3 serial database version (confirmation save dump still needed).
SWITCH_SERIAL_DB_HINT = 63

CONVERT_MODES_ALL: tuple[tuple[str, str], ...] = (
    ("auto", "Detect automatically"),
    ("pc-to-ps4", "PC → PS4"),
    ("ps4-to-pc", "PS4 → PC"),
    ("pc-to-switch", "PC → Switch"),
    ("switch-to-pc", "Switch → PC"),
    ("ps4-to-switch", "PS4 → Switch"),
    ("switch-to-ps4", "Switch → PS4"),
    ("pc-to-pc", "PC → PC (checked copy)"),
    ("switch-to-switch", "Switch → Switch (checked copy)"),
    ("ps4-to-ps4", "PS4 → PS4 (checked copy)"),
)


def visible_convert_modes() -> tuple[tuple[str, str], ...]:
    from config import FEATURE_SWITCH_UI

    if FEATURE_SWITCH_UI:
        return CONVERT_MODES_ALL
    return tuple(pair for pair in CONVERT_MODES_ALL if "switch" not in pair[0])


# Engine accepts the full mode set; UI/caps use visible_convert_modes().
CONVERT_MODES = CONVERT_MODES_ALL


def _path_hint(path: Path) -> Platform | None:
    blob = f"{path}".casefold().replace("\\", "/")
    name = path.name.casefold()
    if any(tok in blob for tok in ("/switch/", "\\switch\\", "nintendo", "jksv", "checkpoint", "atmosphere")):
        return "switch"
    if "switch" in name or name.startswith("bl3_nsw"):
        return "switch"
    if any(tok in blob for tok in ("/ps4/", "\\ps4\\", "playstation4", "save wizard", "savewizard")):
        return "ps4"
    if "ps4" in name:
        return "ps4"
    return None


def serial_db_version(raw: bytes | bytearray | str) -> int | None:
    """Read the 7-bit InventorySerialNumberDatabase version from a BL3 item serial."""
    try:
        from bl3save.datalib import ArbitraryBits, BL3Serial

        if isinstance(raw, str):
            raw_b = raw.encode("latin1", errors="ignore")
        else:
            raw_b = bytes(raw)
        if len(raw_b) < 8 or raw_b[0] not in (3, 4):
            return None
        decrypted, _seed, _sv = BL3Serial._decrypt_serial(raw_b)
        bits = ArbitraryBits(decrypted)
        if bits.eat(8) != 128:
            return None
        return int(bits.eat(7))
    except Exception:
        return None


def probe_item_versions(raw_serials: list[bytes | bytearray | str]) -> dict[str, Any]:
    versions: list[int] = []
    for raw in raw_serials:
        ver = serial_db_version(raw)
        if ver is not None:
            versions.append(ver)
    max_ver = max(versions) if versions else None
    over = [v for v in versions if v > PC_SERIAL_DB_MAX]
    return {
        "sampled": len(versions),
        "maxVersion": max_ver,
        "overPcMax": len(over),
        "pcMax": PC_SERIAL_DB_MAX,
        "switchHint": SWITCH_SERIAL_DB_HINT,
    }


def classify_platform(
    *,
    path: Path | None = None,
    versions: dict[str, Any] | None = None,
    hint: Platform | None = None,
) -> dict[str, Any]:
    """Decide pc / ps4 / switch from serial DB probe + optional path hints."""
    versions = versions or {}
    max_ver = versions.get("maxVersion")
    over = int(versions.get("overPcMax") or 0)
    path_hint = hint if hint is not None else (_path_hint(path) if path else None)

    if over > 0 or (isinstance(max_ver, int) and max_ver > PC_SERIAL_DB_MAX):
        platform: Platform = "switch"
        confidence = "high"
        reason = (
            "Some items are newer than Studio knows about. This is common in Nintendo Switch saves."
        )
    elif path_hint == "switch":
        platform = "switch"
        confidence = "medium" if not versions.get("sampled") else "low"
        reason = (
            "This looks like a Nintendo Switch save, but it has no items to confirm it."
        )
    elif path_hint == "ps4":
        platform = "ps4"
        confidence = "medium"
        reason = "This looks like a PlayStation 4 save."
    elif versions.get("sampled"):
        platform = "pc"
        confidence = "medium"
        reason = "All of its items are recognised."
    else:
        platform = "pc"
        confidence = "low"
        reason = "It has no items to check."

    item_edit_safe = platform != "switch"
    return {
        "ok": True,
        "platform": platform,
        "confidence": confidence,
        "reason": reason,
        "needsUserId": False,
        "canOpen": True,
        "canConvert": True,
        "itemEditSafe": item_edit_safe,
        "serialProbe": versions,
        "summary": _summary(platform, item_edit_safe),
        "warnings": _warnings(platform, item_edit_safe),
    }


def _summary(platform: Platform, item_edit_safe: bool) -> str:
    if platform == "switch":
        base = "Borderlands 3 Nintendo Switch save."
        if not item_edit_safe:
            return base + " You can edit the character and campaign, but not item parts."
        return base
    if platform == "ps4":
        return "Borderlands 3 PlayStation 4 save."
    return "Borderlands 3 PC save."


def _warnings(platform: Platform, item_edit_safe: bool) -> list[str]:
    notes: list[str] = []
    if platform == "switch" and not item_edit_safe:
        notes.append(
            "Item parts can't be edited on Nintendo Switch saves yet."
        )
        notes.append(
            "Don't add PC item codes to a Nintendo Switch save. They will turn into different items."
        )
        notes.append(
            "Keep the same file name, and put the save back with the same save tool you used to copy it."
        )
    if platform == "ps4":
        notes.append("PlayStation 4 saves need to be put back with your console save tool.")
    return notes


def collect_raw_serials(path: Path, *, gvas=None) -> list[bytes]:
    """Pull backpack/bank/lost-loot/gun-rack serials from an Oak BL3 save for probing."""
    from .gvas_oak import GvasFile, is_profile_sg_type

    import OakProfile_pb2  # type: ignore
    import OakSave_pb2  # type: ignore

    raws: list[bytes] = []
    gvas = gvas or GvasFile(path)
    if is_profile_sg_type(gvas.sg_type):
        prof = OakProfile_pb2.Profile()
        prof.ParseFromString(gvas.protobuf)
        for attr in ("bank_inventory_list", "lost_loot_inventory_list"):
            for it in list(getattr(prof, attr, []) or []):
                if isinstance(it, (bytes, bytearray)):
                    raw = bytes(it)
                else:
                    raw = bytes(getattr(it, "item_serial_number", b"") or b"")
                if raw:
                    raws.append(raw)
        return raws

    char = OakSave_pb2.Character()
    char.ParseFromString(gvas.protobuf)
    for it in list(getattr(char, "inventory_items", []) or []):
        if isinstance(it, (bytes, bytearray)):
            raw = bytes(it)
        else:
            raw = bytes(getattr(it, "item_serial_number", b"") or b"")
        if raw:
            raws.append(raw)
    rack = getattr(char, "crew_quarters_gun_rack", None)
    if rack is not None:
        for ent in list(getattr(rack, "rack_save_data", []) or []):
            raw = bytes(
                getattr(ent, "encrypted_serial_number", b"")
                or getattr(ent, "item_serial_number", b"")
                or b""
            )
            if raw:
                raws.append(raw)
    return raws


def detect_platform(path: str | Path) -> dict[str, Any]:
    target = Path(path)
    if not target.is_file():
        raise ValueError("Choose a save file to check.")
    with target.open('rb') as stream:
        head = stream.read(4)
    if head != b"GVAS":
        return {
            "ok": True,
            "platform": "unknown",
            "confidence": "low",
            "reason": "This is not a Borderlands 3 save, or it is still locked.",
            "needsUserId": False,
            "canOpen": False,
            "canConvert": False,
            "itemEditSafe": False,
            "serialProbe": {},
            "summary": "This is not a Borderlands 3 save.",
            "warnings": [
                "Nintendo Switch saves need to be unlocked with a save tool first."
            ],
            "feasibility": switch_feasibility(),
        }
    from .gvas_oak import GvasFile, is_profile_sg_type
    hint = _path_hint(target)
    metadata = {}
    try:
        gvas = GvasFile(target)
        build = gvas.build_id[:128]
        if "PS4" in build.upper():
            hint = "ps4"
        metadata = dict(build=build, kind="profile" if is_profile_sg_type(gvas.sg_type) else "character",
                        payloadBytes=len(gvas.protobuf))
        if not gvas.protobuf and metadata["kind"] != "profile":
            raise ValueError("This save is empty.")
        versions = probe_item_versions(collect_raw_serials(target, gvas=gvas))
        report = classify_platform(path=target, versions=versions, hint=hint)
        report.update(metadata)
        if report["platform"] == "ps4" and "PS4" in build.upper():
            report.update(confidence="high",reason="This save was made on a PlayStation 4.")
        report["path"] = str(target)
        report["filename"] = target.name
        if report["platform"] == "switch" and not report["itemEditSafe"]:
            report["feasibility"] = switch_feasibility()
        return report
    except Exception as exc:
        report = classify_platform(path=target, versions={}, hint=hint)
        report.update(metadata)
        if hint is None:
            report["platform"] = "unknown"
        report["path"] = str(target)
        report["filename"] = target.name
        report["openError"] = str(exc)
        report.update(canOpen=False, canConvert=False, itemEditSafe=False, reason="This save could not be read.")
        if metadata:
            label = "PlayStation 4" if hint == "ps4" else "Borderlands 3"
            report["summary"] = f"This is a {label} {metadata['kind']}."
            report["reason"] = "Studio can't read this save, so it can't be converted."
        else:
            report["summary"] = "This Borderlands 3 save is incomplete or damaged."
        report["warnings"] = [report["reason"]]
        return report


def convert_mode_label(mode: str) -> str:
    for value, label in CONVERT_MODES:
        if value == mode:
            return label
    return mode or "auto"


def normalize_convert_mode(mode: str, *, source_platform: str = "pc") -> str:
    raw = (mode or "auto").casefold().strip()
    if raw in {"", "auto"}:
        src = (source_platform or "pc").casefold()
        if src == "switch":
            return "switch-to-pc"
        if src == "ps4":
            return "ps4-to-pc"
        return "pc-to-pc"
    allowed = {value for value, _ in CONVERT_MODES}
    if raw not in allowed:
        raise ValueError("That conversion isn't available.")
    return raw


def convert_payload(src: Path, dest: Path, *, mode: str = "auto", source_platform: str = "pc") -> dict[str, Any]:
    """Verified Oak payload copy between PC / PS4 / Switch labels."""
    resolved = normalize_convert_mode(mode, source_platform=source_platform)
    if dest.exists():
        raise ValueError("Choose a new file name. Existing saves are never replaced.")
    report = detect_platform(src)
    if not report.get("canOpen") or report.get("openError"):
        raise ValueError(f"{report['summary']} {report['reason']} Nothing was written.")
    data = src.read_bytes()
    with dest.open("xb") as handle:
        handle.write(data)
    if dest.read_bytes()!=data:
        raise ValueError("The new file did not pass its check, so it was not kept.")
    changes = [
        f"Made a checked copy ({convert_mode_label(resolved)})",
        "Try the new save in game before you replace anything.",
    ]
    if "switch" in resolved:
        changes.append(
            "Item parts may be different on Nintendo Switch. The character and campaign are copied as they are."
        )
    if "ps4" in resolved:
        changes.append("Use your console save tool to put this file back on the PlayStation 4.")
    return {"ok": True, "mode": resolved, "changes": changes}


def switch_feasibility() -> dict[str, Any]:
    return {
        "ok": True,
        "supported": "partial",
        "status": "partial-open",
        "summary": (
            "Switch BL3 dumps open as Oak GVAS for character/campaign/profile fields. "
            "Full item editing stays blocked without a Switch InventorySerialNumberDatabase."
        ),
        "findings": [
            "Obtain saves with a Switch save manager (Checkpoint, JKSV, or similar), then open the extracted file with a .sav extension.",
            "Outer Nintendo title folders are sealed; Studio only handles the extracted GVAS body.",
            "XOR magics match PC character/profile (engines.gvas_oak) for dumps that open — no separate Switch AES key like BL4 PS5.",
            f"Item serial database version on Switch is reported as {SWITCH_SERIAL_DB_HINT}; bundled PC catalog max is {PC_SERIAL_DB_MAX}.",
            "Profile vs character: same split as PC (profile.sav vs numbered character .sav) with distinct XOR magics.",
            "Safe write-back: edit the extracted .sav, reinject with the same save manager, keep filenames, and verify in-game before overwriting other slots.",
        ],
        "neededInputs": [
            "One dumped Switch character .sav that still has backpack gear (so serial DB version can be confirmed on a real file).",
            "Matching Switch profile.sav from the same title dump (for bank / keys / SDUs).",
            "How the dump was taken (tool name + folder path) and the reinject steps that already work for her.",
            "Switch InventorySerialNumberDatabase — either the decrypted .dat / JSON from the Switch game data, or Switch pak AES keys so Studio can extract it without copying another editor’s catalog.",
            "Optional: one empty-inventory Switch character to confirm GVAS round-trip without serial noise.",
            "Optional: notes if her dumps are not plain GVAS (extra Nintendo meta beside the save body).",
        ],
        "nonGoals": [
            "Studio will not ship another editor’s Switch serial database or UI wording.",
            "No silent resign of sealed Nintendo title save folders.",
            "BL4 Nintendo Switch remains a separate blocker — see docs/bl4-switch-feasibility.md.",
        ],
    }


def craft_switchish_serial(*, db_version: int = SWITCH_SERIAL_DB_HINT, serial_version: int = 4, seed: int = 0) -> bytes:
    """Test helper: minimal BL3 serial whose database version exceeds the PC catalog."""
    from bl3save.datalib import ArbitraryBits, BL3Serial

    bits = ArbitraryBits()
    bits.append_value(128, 8)
    bits.append_value(int(db_version), 7)
    for _ in range(48):
        bits.append_value(0, 8)
    return bytes(BL3Serial._encrypt_serial(bits.get_data(), serial_version, seed=seed))
