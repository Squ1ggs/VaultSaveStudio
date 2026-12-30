"""Lossless reconstructed/ tree from preserved raw atoms."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from xsave_bridge.util import atomic_write_bytes, atomic_write_json, sanitize_segment


@dataclass(frozen=True)
class ReconstructedFile:
    blob_file_name: str
    atom_name: str
    output_relative_path: str
    size_bytes: int
    sha256: str
    detected_format: str


def detect_magic(data: bytes) -> str:
    if not data:
        return "empty"
    if data.startswith(b"GVAS"):
        return "gvas"
    if data.startswith(b"VASC"):
        return "vasc"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if data.startswith(b"\x1f\x8b"):
        return "gzip"
    if data.startswith(b"PK\x03\x04"):
        return "zip"
    if data.startswith(b"SQLite format 3\x00"):
        return "sqlite3"
    try:
        text = data[:4096].decode("utf-8")
        stripped = text.lstrip()
        if stripped.startswith(("{", "[")):
            json.loads(data.decode("utf-8"))
            return "json"
        if all(ch.isprintable() or ch in "\r\n\t" for ch in text):
            return "utf8_text"
    except (UnicodeDecodeError, ValueError):
        pass
    return "binary"


def reconstruct_from_raw(title_dir: Path) -> list[ReconstructedFile]:
    title_root = title_dir.resolve()
    manifest = json.loads((title_root / "export_manifest.json").read_text(encoding="utf-8"))
    out_dir = title_root / "reconstructed"
    out_dir.mkdir(parents=True, exist_ok=True)

    files: list[ReconstructedFile] = []
    report_blobs: list[dict[str, Any]] = []

    for blob in manifest.get("blobs") or []:
        blob_name = str(blob.get("file_name") or "")
        blob_parts = _blob_parts(blob_name)
        atom_reports: list[dict[str, Any]] = []
        for atom in blob.get("atoms") or []:
            atom_name = str(atom.get("atom_name") or "atom")
            raw_rel = str(atom.get("raw_relative_path") or "")
            raw_path = (title_root / raw_rel).resolve()
            raw_path.relative_to(title_root)
            data = raw_path.read_bytes()
            fmt = detect_magic(data)
            out_path = out_dir.joinpath(*blob_parts, sanitize_segment(atom_name, fallback="atom"))
            atomic_write_bytes(out_path, data)
            rel = out_path.relative_to(title_root).as_posix()
            entry = ReconstructedFile(
                blob_file_name=blob_name,
                atom_name=atom_name,
                output_relative_path=rel,
                size_bytes=len(data),
                sha256=str(atom.get("sha256") or ""),
                detected_format=fmt,
            )
            files.append(entry)
            atom_reports.append(
                {
                    "atom_name": atom_name,
                    "output_relative_path": rel,
                    "size_bytes": len(data),
                    "sha256": entry.sha256,
                    "detected_format": fmt,
                }
            )
        report_blobs.append({"blob_file_name": blob_name, "atoms": atom_reports})

    atomic_write_json(
        title_root / "inspection_report.json",
        {
            "title_name": manifest.get("title_name"),
            "title_id": manifest.get("title_id"),
            "file_count": len(files),
            "blobs": report_blobs,
        },
    )
    return files


def _blob_parts(blob_file_name: str) -> list[str]:
    base = blob_file_name
    if base.lower().endswith(",savedgame"):
        base = base[: -len(",savedgame")]
    parts = [sanitize_segment(p, fallback="blob") for p in base.replace("\\", "/").split("/") if p and p not in {".", ".."}]
    return parts or ["blob"]
