"""Cloud / launcher sync coaching before Install.

Path heuristics + per-title checklist only. Never talks to Steam/Epic APIs
and never disables cloud sync itself.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

# Per-title coaching Studio maintains. Wording is original to VSS.
_GAME_RULES: dict[str, dict[str, Any]] = {
    "bl1": {
        "title": "Borderlands / GOTY Enhanced",
        "cloudHint": (
            "Steam Cloud can replace your edited save. Turn off cloud sync for this game, or play right after you Install so the cloud catches up."
        ),
        "steps": [
            "Close Borderlands completely before Install.",
            "If Steam Cloud is on, turn it off for this game. If Steam asks, keep the local save.",
            "Edit the save Studio found on this PC, not one you downloaded.",
        ],
    },
    "bl2": {
        "title": "Borderlands 2",
        "cloudHint": (
            "Steam Cloud can replace your edited save. Turn off cloud sync for Borderlands 2, or play right after you Install."
        ),
        "steps": [
            "Close Borderlands 2 before Install. It may overwrite your edit.",
            "Turn off Steam Cloud for Borderlands 2. If Steam asks, keep the local save.",
            "After Install, load the character once, then quit the game normally so the cloud updates.",
        ],
    },
    "aodk": {
        "title": "Assault on Dragon Keep",
        "cloudHint": (
            "Steam Cloud can replace your edited save. Turn off cloud sync for this game, or play right after you Install."
        ),
        "steps": [
            "Close the game before Install.",
            "Check that the save you have open is the one you play.",
            "If Steam Cloud asks when you start the game, keep the local save.",
        ],
    },
    "tps": {
        "title": "Borderlands: The Pre-Sequel",
        "cloudHint": (
            "Steam Cloud can replace your edited save. Turn off cloud sync for The Pre-Sequel, or play right after you Install."
        ),
        "steps": [
            "Close The Pre-Sequel before Install.",
            "Turn off Steam Cloud for The Pre-Sequel. If Steam asks, keep the local save.",
            "Load the character once after Install so the cloud updates.",
        ],
    },
    "bl3": {
        "title": "Borderlands 3",
        "cloudHint": (
            "Steam or Epic cloud can replace your edited save. Turn off cloud sync for Borderlands 3, or play right after you Install."
        ),
        "steps": [
            "Close Borderlands 3 completely before Install.",
            "Turn off cloud saves for Borderlands 3. If you are asked, keep the local save.",
            "After Install, start the game once, then quit so the cloud updates.",
            "Your profile and characters are separate files. Install only replaces the one you opened.",
        ],
    },
    "ttwl": {
        "title": "Tiny Tina's Wonderlands",
        "cloudHint": (
            "Steam or Epic cloud can replace your edited save. Turn off cloud sync for Wonderlands, or play right after you Install."
        ),
        "steps": [
            "Quit Wonderlands completely before Install.",
            "Turn off cloud saves for Wonderlands. If you are asked, keep the local save.",
            "Load your Fatemaker once after Install so the cloud updates.",
        ],
    },
    "bl4": {
        "title": "Borderlands 4",
        "cloudHint": (
            "Steam or Epic cloud can replace your edited save. Turn off cloud sync for Borderlands 4, or play right after you Install."
        ),
        "steps": [
            "Quit Borderlands 4 before Install.",
            "Check that the Steam or Epic account matches the save you are replacing.",
            "Turn off cloud saves for Borderlands 4. If you are asked, keep the local save.",
            "To use a PlayStation 5 save again, put it back on the console with your save tool.",
        ],
    },
}

_RISK_SUMMARY = {
    "high": "Cloud sync may replace your edited save.",
    "medium": "Cloud sync could undo this Install.",
    "low": "This is a normal save on this PC.",
    "xbox": "This is a cloud save. Install locally, then upload from Xbox Cloud Saves.",
}


def _classify_path(path: Path) -> dict[str, Any]:
    blob = str(path).replace("\\", "/").casefold()
    tags: list[str] = []
    provider = "local"
    if "/steamapps/common/" in blob or "/steam/userdata/" in blob or "steamapps" in blob:
        tags.append("steam-tree")
        provider = "steam"
    if "epic games" in blob or "/epic/" in blob or "legendary" in blob:
        tags.append("epic-tree")
        provider = "epic" if provider == "local" else provider
    if "onedrive" in blob or "google drive" in blob or "dropbox" in blob or "icloud" in blob:
        tags.append("consumer-cloud-folder")
        provider = "synced-folder" if provider == "local" else provider
    if "my games" in blob or "documents" in blob:
        tags.append("documents-save")
    if "xsavebridge" in blob and "/downloads/" in blob:
        tags.append("xbox-copy")
        provider = "xbox"
    if "remotecache.vdf" in blob:
        tags.append("steam-remotecache")
    # Sibling remotecache near Steam userdata saves
    for parent in [path.parent, *path.parents]:
        if (parent / "remotecache.vdf").is_file():
            tags.append("steam-remotecache-nearby")
            provider = "steam"
            break
        if parent.name.casefold() in {"users", "windows", "program files", "program files (x86)"}:
            break
    return {"provider": provider, "tags": sorted(set(tags))}


def inspect(*, game: str, source: str = "", working: str = "") -> dict[str, Any]:
    game_id = str(game or "").casefold()
    rules = _GAME_RULES.get(game_id) or {
        "title": game_id.upper() or "Save",
        "cloudHint": (
            "Cloud sync can replace your edited save. Turn off cloud sync for this game, or play right after you Install."
        ),
        "steps": [
            "Close the game before Install.",
            "Use the save Studio found on this PC when you can.",
            "If you are asked which save to keep, choose the local one.",
        ],
    }
    src = Path(source) if source else None
    path_report = _classify_path(src) if src else {"provider": "unknown", "tags": []}
    risk = "low"
    if path_report["provider"] == "xbox":
        risk = "xbox"
    elif path_report["provider"] in {"steam", "epic", "synced-folder"}:
        risk = "high"
    elif "documents-save" in path_report["tags"]:
        risk = "medium"

    checklist = [
        {"id": "quit-game", "label": "The game is fully closed", "required": True},
        {"id": "cloud-aware", "label": "Cloud sync is off, or you're ready to keep the local save", "required": risk not in {"low", "xbox"}},
        {"id": "correct-file", "label": "This is the save you want to replace", "required": True},
    ]
    notes = [rules["cloudHint"], *rules["steps"]]
    if path_report["provider"] == "xbox":
        notes = [
            "Install locally writes this cloud save on this PC.",
            "Close the game before Install.",
            "Your Xbox cloud save changes only when you choose Xbox Cloud Saves → Prepare upload → Review upload → Upload to Xbox.",
        ]
    elif path_report["provider"] == "steam":
        notes.insert(0, "This save is in a Steam folder, so Steam Cloud is more likely to replace it.")
    elif path_report["provider"] == "epic":
        notes.insert(0, "This save is in an Epic folder, so Epic cloud is more likely to replace it.")
    elif path_report["provider"] == "synced-folder":
        notes.insert(0, "This save is in a synced folder such as OneDrive or Dropbox. Pause syncing before you Install if you can.")

    return {
        "ok": True,
        "game": game_id,
        "title": rules["title"],
        "risk": risk,
        "canInstall": True,  # coaching only — install readiness owns hard gates
        "provider": path_report["provider"],
        "tags": path_report["tags"],
        "source": str(src) if src else "",
        "working": working or "",
        "checklist": checklist,
        "notes": notes,
        "summary": _RISK_SUMMARY.get(risk, _RISK_SUMMARY["medium"]),
    }
