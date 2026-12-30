"""Install readiness checks — is it safe to write the live save?

Detects running game processes by image name only (tasklist / CreateToolhelp-style
listing). Never attaches, injects, or talks to a live game process.
"""

from __future__ import annotations

import subprocess
import sys
import re
from pathlib import Path
from typing import Any

# Image names Studio recognizes. Keep lists short and title-owned.
_PROCESS_MAP: dict[str, tuple[str, ...]] = {
    "bl1": ("borderlands.exe", "borderlandsgoty.exe", "borderlands_goty.exe"),
    "bl2": ("borderlands2.exe",),
    "aodk": ("tinytina.exe", "borderlands2.exe"),
    "tps": ("borderlandspresequel.exe", "tps.exe"),
    "bl3": ("borderlands3.exe", "oakgame.exe"),
    "ttwl": ("wonderlands.exe", "tinytinaswonderlands.exe"),
    "bl4": ("borderlands4.exe",),
}

_GAME_TITLES: dict[str, str] = {
    "bl1": "Borderlands",
    "bl2": "Borderlands 2",
    "aodk": "Assault on Dragon Keep",
    "tps": "The Pre-Sequel",
    "bl3": "Borderlands 3",
    "ttwl": "Wonderlands",
    "bl4": "Borderlands 4",
}


def _list_process_names() -> set[str]:
    names: set[str] = set()
    if sys.platform.startswith("win"):
        try:
            # /fo csv /nh — no header; image name is first column.
            completed = subprocess.run(
                ["tasklist", "/fo", "csv", "/nh"],
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                errors="replace",
                capture_output=True,
                text=True,
                timeout=8,
                check=False,
            )
            for line in (completed.stdout or "").splitlines():
                line = line.strip()
                if not line.startswith('"'):
                    continue
                # "Image Name","PID","Session Name","Session#","Mem Usage"
                end = line.find('",', 1)
                if end <= 1:
                    continue
                names.add(line[1:end].casefold())
        except (OSError, subprocess.SubprocessError, subprocess.TimeoutExpired):
            pass
        return names
    # Best-effort POSIX listing (dev machines); still name-only.
    try:
        completed = subprocess.run(
            ["ps", "-A", "-o", "comm="],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
        for line in (completed.stdout or "").splitlines():
            base = Path(line.strip()).name.casefold()
            if base:
                names.add(base)
    except (OSError, subprocess.SubprocessError, subprocess.TimeoutExpired):
        pass
    return names


def running_titles(game: str = "") -> dict[str, Any]:
    living = _list_process_names()
    hits: list[dict[str, str]] = []
    watch = {game.casefold(): _PROCESS_MAP[game.casefold()]} if game and game.casefold() in _PROCESS_MAP else _PROCESS_MAP
    for game_id, images in watch.items():
        for image in images:
            if image.casefold() in living:
                hits.append({"game": game_id, "image": image})
    return {"ok": True, "running": hits, "scanned": len(living)}


def assess(
    *,
    game: str,
    kind: str = "character",
    source: str = "",
    working: str = "",
    summary: dict | None = None,
    selected_label: str = "",
) -> dict[str, Any]:
    """Return banner state + Install gate. Never attaches to a live process."""
    game_id = str(game or "").casefold()
    kind_f = str(kind or "character").casefold()
    summary = summary or {}
    issues: list[dict[str, Any]] = []
    blockers: list[str] = []
    warnings: list[str] = []
    title = _GAME_TITLES.get(game_id, "the game")

    proc = running_titles(game_id)
    for hit in proc.get("running") or []:
        hit_title = _GAME_TITLES.get(str(hit.get("game") or ""), title)
        msg = f"Close {hit_title}. It may overwrite your edit."
        issues.append({"code": "game-running", "severity": "block", "message": msg})
        blockers.append(msg)

    src_name = Path(source).name.casefold() if source else ""
    if kind_f == "profile" and source and "profile" not in src_name and not src_name.endswith("profile.bin"):
        msg = "This looks like a character, but you opened it as a profile. Pick the matching profile save."
        issues.append({"code": "kind-mismatch", "severity": "warn", "message": msg})
        warnings.append(msg)
    if kind_f == "character" and source and ("profile" in src_name):
        msg = "This looks like a profile, but you opened it as a character. Pick the character save instead."
        issues.append({"code": "kind-mismatch", "severity": "warn", "message": msg})
        warnings.append(msg)

    # Wrong-character soft check: selected library label vs inspect name.
    inspect_name = str(summary.get("name") or "").strip()
    label = str(selected_label or "").strip()
    # BL1 roster labels are generated from class and level, not character
    # names. BL3 roster labels append the level to the actual name.
    if game_id == "bl1" and re.fullmatch(r".+\s+Lv\d+", label, re.IGNORECASE):
        label = ""
    elif game_id == "bl3":
        label = re.sub(r"\s+[^\w\s]\s+Lv\s+\d+$", "", label, flags=re.IGNORECASE).strip()
    if kind_f == "character" and inspect_name and label and label.casefold() not in {
        inspect_name.casefold(),
        Path(source).stem.casefold() if source else "",
    }:
        # Only warn when label looks like a different VH name, not a raw filename.
        if " " in label or label.isalpha():
            msg = f"The library shows “{label}” but the open save is “{inspect_name}”. Check that this is the right one before you Install."
            issues.append({"code": "wrong-character", "severity": "warn", "message": msg})
            warnings.append(msg)

    if not working:
        msg = "Viewing only. Click Open to edit before you change this save or Install." if source else "Open a save first: pick a save on the left, then click Open to edit."
        issues.append({"code": "no-working", "severity": "block", "message": msg})
        blockers.append(msg)

    safe = not blockers
    if safe and not warnings:
        tone = "safe"
        banner = "The game is closed and your save is ready."
    elif safe:
        tone = "caution"
        banner = "Read the notes below before you Install."
    else:
        tone = "blocked"
        banner = "Fix these first, then try Install again."

    return {
        "ok": True,
        "game": game_id,
        "kind": kind_f,
        "safe": safe,
        "canInstall": safe,
        "tone": tone,
        "banner": banner,
        "issues": issues,
        "blockers": blockers,
        "warnings": warnings,
        "process": proc,
        "attachesToLiveProcess": False,
    }
