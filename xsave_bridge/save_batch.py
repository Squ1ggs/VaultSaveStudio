"""Collect local .sav files for batch import."""

from __future__ import annotations

from pathlib import Path


def list_save_files(folder: Path) -> list[Path]:
    root = folder.expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError("Folder of saves was not found")
    files: list[Path] = []
    for path in sorted(root.iterdir(), key=lambda item: item.name.lower()):
        if path.is_file() and path.suffix.lower() == ".sav":
            files.append(path)
        elif path.is_dir():
            for child in sorted(path.iterdir(), key=lambda item: item.name.lower()):
                if child.is_file() and child.suffix.lower() == ".sav":
                    files.append(child)
    return files


def read_save_paths(paths: list[str]) -> list[tuple[str, bytes]]:
    pending: list[tuple[str, bytes]] = []
    for raw in paths:
        path = Path(str(raw or "")).expanduser()
        if not path.is_file():
            continue
        pending.append((path.name, path.read_bytes()))
    return pending
