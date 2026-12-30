from __future__ import annotations

import os
from pathlib import Path


APP_NAME = "XSaveBridge"
DEFAULT_PORT = 7341


def data_root() -> Path:
    override = os.environ.get("XSAVE_BRIDGE_DATA")
    if override:
        root = Path(override).expanduser().resolve()
    elif os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        root = base / APP_NAME
    else:
        root = Path.home() / ".local" / "share" / "xsave-bridge"
    root.mkdir(parents=True, exist_ok=True)
    return root


def session_path() -> Path:
    return data_root() / "session.json"


def downloads_root() -> Path:
    path = data_root() / "downloads"
    path.mkdir(parents=True, exist_ok=True)
    return path


def backups_root() -> Path:
    path = data_root() / "backups"
    path.mkdir(parents=True, exist_ok=True)
    return path


def broker_sessions_root() -> Path:
    path = data_root() / "broker-sessions"
    path.mkdir(parents=True, exist_ok=True)
    return path


def package_root() -> Path:
    return Path(__file__).resolve().parent


def broker_scripts_dir() -> Path:
    return package_root() / "broker" / "scripts"


def web_dist_dir() -> Path:
    # Prefer built UI next to the package, then repo web/dist when developing.
    candidates = [
        package_root() / "static",
        package_root().parents[1] / "web" / "dist",
    ]
    for path in candidates:
        if (path / "index.html").is_file():
            return path
    return candidates[0]
