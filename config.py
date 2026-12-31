from __future__ import annotations

import json
import sys
from pathlib import Path

APP_NAME = "Vault Save Studio"
APP_VERSION = "1.30.3"

ROOT = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
CONFIG_PATH = ROOT / "config.json"
EXPORTS = ROOT / "Exports"
BACKUPS = ROOT / "Backups"

# Portable 1.11.0 ships with Switch UI hidden. Engine/docs remain for a later flag flip.
FEATURE_SWITCH_UI = False


def feature_flags() -> dict:
    return {
        "switchUi": bool(FEATURE_SWITCH_UI),
    }


def load_config() -> dict:
    if CONFIG_PATH.is_file():
        try:
            return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"game_folders": {}, "last_game": "bl3", "ui": "studio"}


def save_config(cfg: dict) -> None:
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2), encoding="utf-8")

