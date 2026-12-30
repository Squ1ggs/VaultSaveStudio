"""Platform Playbooks — detect save containers and guide supported convert paths.

PS3 packages can be opened and written to a new copy. Xbox 360 CON packages
open, rewrite hashes, and resign when a matching kv.bin is present. Encrypted
Vita and sealed PS4 packages stay closed until a verified decrypt exists.
"""

from __future__ import annotations

import struct
from pathlib import Path
from typing import Any


def _magic(path: Path, n: int = 16) -> bytes:
    with path.open("rb") as handle:
        return handle.read(n)


def _sfo_labels(data: bytes):
    """Read only public title and slot strings. Ignore account and binary fields."""
    if len(data) < 20 or data[:4] != b"\x00PSF":
        return {}
    keys, values, count = struct.unpack_from("<III", data, 8)
    if not (20 + count*16 <= keys <= values <= len(data)) or count > 512:
        return {}
    labels = {}
    for i in range(count):
        name, fmt, length, capacity, offset = struct.unpack_from("<HHIII", data, 20+i*16)
        end = data.find(b"\0", keys+name, min(values,keys+name+65))
        if end < 0 or fmt != 0x0204 or not 0 < length <= min(capacity,1024):
            continue
        key = data[keys+name:end]
        if key not in (b"TITLE",b"TITLE_ID",b"SAVEDATA_DIRECTORY",b"SUB_TITLE"):
            continue
        start = values+offset
        if start+length > len(data) or data[start+length-1] != 0:
            continue
        value = data[start:start+length-1].decode("utf-8",errors="replace").strip()
        if value and value.isprintable():
            labels[key.decode()] = value[:128]
    return labels


def detect(path: str | Path) -> dict[str, Any]:
    target = Path(path)
    if target.is_dir() or (target.is_file() and target.suffix.lower() == ".zip"):
        package = _package_report(target)
        if package:
            return package
        if not target.is_file():
            raise ValueError("Choose a save file to check.")
    if not target.is_file():
        raise ValueError("Choose a save file to check.")
    package = _package_report(target)
    if package:
        return package
    head = _magic(target)
    size = target.stat().st_size
    kind = "unknown"
    endian = None
    notes: list[str] = []
    steps: list[dict[str, str]] = []
    can_open = False
    can_convert = False
    games: list[str] = []

    if head.startswith(b"GVAS"):
        kind = "gvas-oak"
        can_open = True
        can_convert = True
        games = ["bl3", "ttwl"]
        notes.append("This is a Borderlands 3 or Wonderlands save.")
        steps = [
            {"title": "Open in Studio", "detail": "Pick Borderlands 3 or Wonderlands on the left, then open this file with Browse save."},
            {"title": "Make your changes", "detail": "Edits are checked, and you can undo them."},
            {"title": "Convert (optional)", "detail": "Use Convert a save to move it between PC and PlayStation."},
            {"title": "Install", "detail": "Install saves your edits and makes a backup of the old save."},
        ]
        # Refine BL3 PS4 / Switch dumps (Switch UI gated by FEATURE_SWITCH_UI).
        try:
            from config import FEATURE_SWITCH_UI
            from engines import bl3_platforms

            bl3_report = bl3_platforms.detect_platform(target)
            platform = bl3_report.get("platform")
            if bl3_report.get("openError"):
                from .registry import get_engine
                can_open = platform!="ps4" and get_engine("ttwl").inspect(target).ok
                can_convert = False
                games = ["ttwl"] if can_open else ["bl3","ttwl"]
                notes = ["This is a Wonderlands save."] if can_open else [
                    "This looks like a Borderlands 3 or Wonderlands save, but it could not be read."]
                steps = [{"title":"Open in Wonderlands" if can_open else "Choose another file",
                          "detail":"Open it with Browse save." if can_open else "Choose an unlocked character or profile save."}]
                if platform == "ps4" and not can_open:
                    kind = "bl3-ps4-unsupported"
                    games = ["bl3"]
                    notes = [bl3_report["summary"], bl3_report["reason"]]
                    steps = [{"title":"Keep the original", "detail":"This save can't be edited or converted. Keep the original file safe."}]
            elif platform == "switch" and FEATURE_SWITCH_UI:
                kind = "bl3-switch"
                games = ["bl3"]
                notes = [
                    "This is a Borderlands 3 Nintendo Switch save.",
                    bl3_report.get("reason") or "",
                    *list(bl3_report.get("warnings") or []),
                ]
                notes = [n for n in notes if n]
                steps = [
                    {"title": "Use an unlocked save", "detail": "The save must be copied from the console with a save tool first."},
                    {"title": "Open it in Borderlands 3", "detail": "Open the character or profile with Browse save."},
                    {
                        "title": "Items",
                        "detail": (
                            "Item parts can't be edited on Nintendo Switch saves yet."
                        ),
                    },
                    {"title": "Convert (optional)", "detail": "Convert a save can move the character and campaign between PC, PS4 and Switch."},
                    {"title": "Write-back", "detail": "Put the save back with the same save tool you used to copy it."},
                ]
            elif platform == "switch" and not FEATURE_SWITCH_UI:
                # Keep opening as generic Oak GVAS; do not surface Switch playbooks in this portable.
                notes.append("You can open this save as it is.")
            elif platform == "ps4":
                kind = "bl3-ps4"
                games = ["bl3"]
                notes = [
                    "This is a Borderlands 3 PlayStation 4 save.",
                    *(bl3_report.get("warnings") or []),
                ]
                steps = [
                    {"title": "Open it in Borderlands 3", "detail": "Open the unlocked save with Browse save."},
                    {"title": "Convert (optional)", "detail": "Convert a save makes a checked copy for PC."},
                    {"title": "Put it back on your console", "detail": "Use your console save tool to put the edited save back."},
                ]
        except Exception:
            can_open = can_convert = False
            notes = ["This save could not be read."]
            steps = [{"title":"Choose another file","detail":"Choose a character or profile save."}]
    elif head[:3]==b"WSG" and head[7:11]==b"PLYR":
        from .bl1_recovery import read_source
        from .bl1_character import verify
        from .bl1_console import convert

        games=["bl1"]
        kind="bl1-wsg"
        try:
            raw=read_source(target)
            model=verify(raw,allow_console=True)
            can_open=True
            endian="big" if model.info.endian==">" else "little"
            edition="Enhanced" if model.info.is_enhanced else "Classic"
            notes.append(f"This is a {edition} character.")
            steps.append({"title":"Open it in Borderlands", "detail":"Open it with Browse save. It stays in the same format when you edit it."})
            if not model.info.is_enhanced:
                convert(raw,"big-to-pc" if endian=="big" else "pc-to-big")
                can_convert=True
                steps.append({"title":"Convert a copy", "detail":"Open Tools in Borderlands to convert it between PC and console, or from Classic to GOTY Enhanced."})
        except (OSError,ValueError,struct.error,IndexError,OverflowError) as exc:
            notes.append(str(exc))
            if not can_open:
                steps.append({"title":"Check for damage","detail":"Use Repair damaged save on the Vault Hunter tab. A backup of the same character helps."})
    elif head[:3] in {b"WSG", b"PSG"} or head[0:4] in {b"WSG\x00", b"PSG\x00"}:
        kind = "willow-wsg" if head[:3] == b"WSG" or head.startswith(b"WSG") else "willow-psg"
        can_open = True
        games = ["bl1", "bl2", "aodk", "tps"]
        notes.append("This is a Borderlands save, but Studio can't tell which game yet.")
        steps = [
            {"title": "Choose the matching game", "detail": "Pick the game this save came from on the left."},
            {"title": "Open it", "detail": "Studio checks the save before you edit it."},
            {"title": "Console saves", "detail": "Some console saves can be viewed but not saved back yet."},
        ]
    elif head[:4] in {b"CON ", b"LIVE", b"PIRS"}:
        from engines.stfs_package import describe as stfs_describe
        info = stfs_describe(target) or {}
        kind="xbox360-stfs"
        games = list(info.get("games") or [])
        can_open = True
        notes.append("This is an Xbox 360 save.")
        if info.get("titleId"):
            notes.append(f"Game ID · {info['titleId']}")
        if info.get("file"):
            notes.append(f"Save file · {info['file']}")
        steps = [
            {"title": "Open it", "detail": "The original file is not changed."},
            {"title": "Edit in the matching game", "detail": "Choose the matching game on the left, then edit as usual."},
            {"title": "Install", "detail": "Install makes a new Xbox 360 save file. Some consoles only accept it after you sign it with your own Xbox 360 save tool."},
        ]
    elif head.startswith(b"\0PSF") or target.name.upper() == "PARAM.SFO":
        labels = _sfo_labels(_magic(target, 1024*1024))
        kind = "ps4-sfo" if labels.get("TITLE_ID","").startswith("CUSA") else "playstation-sfo"
        notes.append("This is an information file that belongs to a PlayStation save. Keep it with the save.")
        for key,label in (("TITLE","Game"),("TITLE_ID","Game ID"),("SAVEDATA_DIRECTORY","Save folder"),("SUB_TITLE","Slot")):
            if key in labels:
                notes.append(f"{label} · {labels[key]}")
        if not labels:
            notes.append("It has no readable game or slot name.")
        steps.append({"title":"Choose the character or profile", "detail":"Choose the save file itself. This information file has nothing to edit."})
    elif target.name.upper() != "PARAM.PFD" and head.startswith(b"\x00\x00\x00") and size > 0x1000:
        # Heuristic: many STFS packages start with structured headers; do not claim certainty.
        kind = "possible-stfs"
        notes.append("This looks a little like an Xbox 360 save, but it could not be read.")
        steps = [
            {"title": "Choose an Xbox 360 save", "detail": "Copy the save from the console again and choose that file."},
            {"title": "Already unlocked?", "detail": "If you already took the save out with another tool, open it under the matching game."},
        ]
    elif b"PARAM" in head or target.name.upper() in {"PARAM.PFD", "PARAM.SFO"}:
        kind = "ps3-param"
        notes.append("This is part of a PlayStation 3 save.")
        steps = [
            {"title": "Choose the whole save", "detail": "Choose the PlayStation 3 save folder or zip, not one file from inside it."},
            {"title": "Open it in the matching game", "detail": "Choose the matching game on the left, then edit as usual."},
            {"title": "Install", "detail": "Install makes a new copy of the PlayStation 3 save."},
        ]
    else:
        willow_opened = False
        try:
            from hashlib import sha1
            from engines.willow_wire import decode_player

            raw = target.read_bytes()
            if len(raw) >= 25 and sha1(raw[20:]).digest() == raw[:20]:
                decode_player(raw)
                willow_opened = True
        except Exception:
            willow_opened = False
        if willow_opened:
            kind = "willow-wrapped"
            can_open = True
            games = ["bl2", "tps", "aodk"]
            notes.append("This is a Borderlands 2, Pre-Sequel or Dragon Keep save.")
            steps = [
                {"title": "Choose the matching game", "detail": "Open this file as Borderlands 2, The Pre-Sequel or Dragon Keep."},
                {"title": "Open it", "detail": "Studio checks the save before you edit it, and keeps it in the same format."},
            ]
        # Encrypted BL4 often looks like high-entropy binary without GVAS.
        sample = head + _magic(target, 64)[16:]
        entropyish = len(set(sample)) > 40
        if willow_opened:
            pass
        elif _console_payload(target):
            kind = "ps3-save"
            games = _console_games(target)
            notes.append("This file is part of a PlayStation save.")
            steps = [
                {"title": "Open the whole save", "detail": "Choose the PlayStation 3 save zip or folder instead."},
                {"title": "Keep the original", "detail": "Your edits go into a new copy. The original stays the same."},
            ]
        elif entropyish and target.suffix.lower() in {".sav", ".bin"}:
            # Prefer definite PS5 detection (fixed key) before PC heuristics.
            try:
                from engines import bl4_platforms

                if bl4_platforms.looks_like_ps5(target.read_bytes()):
                    kind = "bl4-ps5"
                    can_open = True
                    can_convert = True
                    games = ["bl4"]
                    notes.append("This is a Borderlands 4 PlayStation 5 save. You don't need an account ID.")
                    steps = [
                        {"title": "Open it in Borderlands 4", "detail": "Open the character or profile with Browse save."},
                        {"title": "Make your changes", "detail": "Use the Borderlands 4 tabs or Scooter’s Toolbox. It stays a PS5 save."},
                        {"title": "Convert (optional)", "detail": "Convert a save can move it between PS5 and PC."},
                    ]
                elif entropyish and target.suffix.lower() == ".sav":
                    kind = "possible-bl4-encrypted"
                    can_open = True
                    can_convert = True
                    games = ["bl4"]
                    notes.append("This looks like a Borderlands 4 PC save. It needs a Steam or Epic account ID.")
                    steps = [
                        {"title": "Enter the account ID", "detail": "In Borderlands 4, enter the Steam or Epic account ID the save belongs to, then open it."},
                        {"title": "Make your changes", "detail": "Use the Borderlands 4 tabs or Scooter’s Toolbox."},
                        {"title": "Convert (optional)", "detail": "Convert a save can move it to another PC account or to PS5."},
                    ]
                else:
                    kind = "unknown"
                    notes.append("Studio doesn't recognise this file as a Borderlands save.")
                    steps = [
                        {"title": "Check the file", "detail": "Make sure it is a save from one of the games on the left."},
                        {"title": "Try opening it anyway", "detail": "If you know which game it's from, pick that game and use Browse save."},
                    ]
            except Exception:
                kind = "possible-bl4-encrypted"
                can_open = True
                can_convert = True
                games = ["bl4"]
                notes.append("This looks like a Borderlands 4 PC save. It needs a Steam or Epic account ID.")
                steps = [
                    {"title": "Enter the account ID", "detail": "In Borderlands 4, enter the Steam or Epic account ID the save belongs to, then open it."},
                    {"title": "Make your changes", "detail": "Use the Borderlands 4 tabs or Scooter’s Toolbox."},
                    {"title": "Convert (optional)", "detail": "Convert a save can move it to another PC account or to PS5."},
                ]
        else:
            kind = "unknown"
            notes.append("Studio doesn't recognise this file as a Borderlands save.")
            steps = [
                {"title": "Check the file", "detail": "Make sure it is a save from one of the games on the left."},
                {"title": "Try opening it anyway", "detail": "If you know which game it's from, pick that game and use Browse save."},
            ]

    return {
        "ok": True,
        "path": str(target),
        "filename": target.name,
        "size": size,
        "kind": kind,
        "endian": endian,
        "canOpen": can_open,
        "canConvert": can_convert,
        "games": games,
        "notes": notes,
        "steps": steps,
        "limits": [
            "PlayStation 3 saves are written to a new copy. The original stays the same.",
            "Xbox 360 saves are written to a new copy. You may need your own Xbox 360 save tool to sign it.",
            "Locked PlayStation 4 and Vita saves must be unlocked with a console save tool first.",
        ],
    }


def _console_games(target: Path) -> list[str]:
    from engines.ps3_package import describe, title_game, title_id_from

    info = describe(target) or describe(target.parent)
    if info and info.get("game"):
        return [info["game"]]
    game = title_game(title_id_from(str(target)))
    return [game] if game else []


def _console_payload(target: Path) -> bool:
    from engines.ps3_package import looks_like_save_name, package_root
    from engines.ps4_package import pfs_image, sealed_key

    if package_root(target) or package_root(target.parent):
        return True
    if target.stat().st_size == 96 and sealed_key(target.read_bytes()):
        return True
    if target.stat().st_size >= 0x400 and pfs_image(target.read_bytes()[:0x400]):
        return True
    blob = str(target).replace("/", "\\").casefold()
    if looks_like_save_name(target.name) and ("\\ps3\\" in blob or "\\ps4\\" in blob):
        return True
    return "\\ps3\\" in blob or "\\ps4\\" in blob


def _package_report(target: Path) -> dict[str, Any] | None:
    from engines.playstation import describe

    info = describe(target)
    if not info:
        return None
    size = target.stat().st_size if target.is_file() else 0
    if info["kind"] == "ps3-package":
        game = info.get("game") or ""
        labels = info.get("labels") or {}
        notes = ["This is a PlayStation 3 save."]
        if info.get("titleId"):
            notes.append(f"Game ID · {info['titleId']}")
        if labels.get("TITLE"):
            notes.append(f"Game · {labels['TITLE']}")
        if labels.get("SUB_TITLE"):
            notes.append(f"Slot · {labels['SUB_TITLE']}")
        return {
            "ok": True,
            "path": str(target),
            "filename": target.name,
            "size": size,
            "kind": "ps3-package",
            "endian": None,
            "canOpen": bool(game),
            "canConvert": False,
            "games": [game] if game else [],
            "notes": notes,
            "steps": [
                {"title": "Open it", "detail": "The original PlayStation 3 save is not changed."},
                {"title": "Edit in the matching game", "detail": "Choose the matching game on the left, then edit as usual."},
                {"title": "Install", "detail": "Install makes a new copy of the PlayStation 3 save."},
            ],
            "limits": [
                "The original PlayStation 3 save is never overwritten.",
                "Xbox 360 saves are written to a new copy. You may need your own Xbox 360 save tool to sign it.",
                "Locked PlayStation 4 and Vita saves must be unlocked with a console save tool first.",
            ],
        }
    games = list(info.get("games") or [])
    notes = [
        "This PlayStation 4 save is locked.",
        f"Game ID · {info.get('titleId') or 'unknown'}",
        "Studio can't open it until it is unlocked.",
    ]
    return {
        "ok": True,
        "path": str(target),
        "filename": target.name,
        "size": size,
        "kind": "ps4-sealed",
        "endian": None,
        "canOpen": False,
        "canConvert": False,
        "games": games,
        "notes": notes,
        "steps": [
            {"title": "Keep this file", "detail": "Studio can only open PlayStation 4 saves that are already unlocked."},
            {"title": "Use an unlocked copy", "detail": "Unlock the save with a console save tool, then choose that file instead."},
        ],
        "limits": [
            "PlayStation 3 saves are written to a new copy. The original stays the same.",
            "Xbox 360 saves are written to a new copy. You may need your own Xbox 360 save tool to sign it.",
            "Locked PlayStation 4 and Vita saves must be unlocked with a console save tool first.",
        ],
    }
