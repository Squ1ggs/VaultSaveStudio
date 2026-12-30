from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any


def studio_python(studio: Path) -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, "--studio-task"]
    bundled = studio / "build" / "release-env" / "Scripts" / "python.exe"
    return [str(bundled), "-B"] if bundled.is_file() else ["py", "-3.14"]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def atomic_write_bytes(target: Path, data: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f".{target.name}.part")
    tmp.write_bytes(data)
    os.replace(tmp, target)


def atomic_write_json(target: Path, payload: Any) -> None:
    atomic_write_bytes(
        target,
        json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8"),
    )


def sanitize_segment(value: str, *, fallback: str = "item", max_len: int = 80) -> str:
    cleaned = re.sub(r"[^\w.\- ]+", "_", value.strip(), flags=re.UNICODE)
    cleaned = cleaned.strip(" ._") or fallback
    return cleaned[:max_len]


def safe_title_dirname(name: str, title_id: str) -> str:
    base = sanitize_segment(name or "title", fallback="title")
    tid = sanitize_segment(title_id or "unknown", fallback="unknown")
    return f"{base}__{tid}"
