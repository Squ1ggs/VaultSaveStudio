"""Export Xbox Borderlands stamps into a Vault Save Studio library and import edits."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from xsave_bridge.util import atomic_write_bytes, atomic_write_json, sanitize_segment, sha256_bytes
from xsave_bridge.wgs.export import export_wgs_from_raw

SAVE_BL1 = re.compile(r"^Save([0-9A-Fa-f]+)\.sav$", re.IGNORECASE)
SAVE_WILLOW = re.compile(r"^(?:BL2/|BLX/|TPS/|AODK/)?(Save[0-9A-Fa-f]+\.sav)$", re.IGNORECASE)
SAVE_OAK = re.compile(r"^(\d+)$")


class StudioHandoffError(RuntimeError):
    pass


def _load_manifest(title_dir: Path) -> dict[str, Any]:
    path = title_dir / "export_manifest.json"
    if not path.is_file():
        raise StudioHandoffError("export_manifest.json missing — download this title first")
    return json.loads(path.read_text(encoding="utf-8"))


def _container_name(file_name: str) -> str:
    return file_name[: -len(",savedgame")] if file_name.lower().endswith(",savedgame") else file_name


def _container_rel(file_name: str) -> Path:
    base = _container_name(file_name)
    parts = [sanitize_segment(p, fallback="blob") for p in base.replace("\\", "/").split("/") if p and p not in {".", ".."}]
    return Path(*parts) if parts else Path("blob")


def _atom_name(blob: dict[str, Any]) -> str:
    for atom in blob.get("atoms") or []:
        name = str(atom.get("atom_name") or "")
        if name.lower() in {"data", "profile"}:
            return name
    atoms = blob.get("atoms") or []
    if atoms:
        return str(atoms[0].get("atom_name") or "data")
    return "data"


def _blob_paths(title_dir: Path, blob: dict[str, Any]) -> tuple[Path, Path]:
    file_name = str(blob.get("file_name") or "")
    atom = _atom_name(blob)
    recon = title_dir / "reconstructed" / _container_rel(file_name) / atom
    raw_rel = ""
    for row in blob.get("atoms") or []:
        if str(row.get("atom_name") or "") == atom:
            raw_rel = str(row.get("raw_relative_path") or "")
            break
    raw = title_dir / raw_rel if raw_rel else title_dir / "raw_atoms" / _container_rel(file_name) / atom
    if not recon.is_file() and atom.lower() == "data":
        alt = title_dir / "reconstructed" / _container_rel(file_name) / "Data"
        if alt.is_file():
            recon = alt
    return recon, raw


def _read_blob(title_dir: Path, blob: dict[str, Any]) -> bytes:
    recon, raw = _blob_paths(title_dir, blob)
    path = recon if recon.is_file() else raw
    if not path.is_file():
        raise StudioHandoffError(f"Missing save data for {blob.get('file_name')}")
    return path.read_bytes()


def _write_blob(title_dir: Path, blob: dict[str, Any], data: bytes) -> None:
    recon, raw = _blob_paths(title_dir, blob)
    atomic_write_bytes(recon, data)
    atomic_write_bytes(raw, data)


def detect_game(manifest: dict[str, Any], title_dir: Path | None = None) -> str:
    title_id = str(manifest.get("title_id") or "").lstrip("0")
    name = str(manifest.get("title_name") or (title_dir.name if title_dir else "")).lower()
    mapping = {
        "366337421": "bl1",
        "1204533074": "bl2",
        "1246613109": "tps",
        "1807962365": "aodk",
        "756981192": "bl3",
        "1750701033": "ttwl",
        "1928228122": "bl4",
    }
    if title_id in mapping:
        return mapping[title_id]
    if "pre-sequel" in name:
        return "tps"
    if "dragon keep" in name or "aodk" in name:
        return "aodk"
    if "wonderlands" in name:
        return "ttwl"
    if "borderlands 4" in name:
        return "bl4"
    if "borderlands 3" in name:
        return "bl3"
    if "borderlands 2" in name:
        return "bl2"
    if "borderlands" in name:
        return "bl1"
    raise StudioHandoffError("This download is not a Borderlands title")


def studio_filename(game: str, container: str) -> str | None:
    name = container.replace("\\", "/")
    leaf = name.rsplit("/", 1)[-1]
    if game == "bl1":
        if leaf.lower() == "profiledata":
            return "profile.bin"
        if SAVE_BL1.fullmatch(leaf):
            return leaf
        return None
    if game in {"bl2", "tps", "aodk"}:
        if leaf.lower() in {"userprofile.dat", "profiledata", "profile.bin", "arbutususerprofile.dat"}:
            return "profile.bin"
        match = SAVE_WILLOW.fullmatch(name) or SAVE_WILLOW.fullmatch(leaf)
        if match:
            return match.group(1)
        return None
    if game in {"bl3", "ttwl"}:
        if leaf.lower() == "profile":
            return "profile.sav"
        if SAVE_OAK.fullmatch(leaf):
            return f"{leaf}.sav"
        return None
    if game == "bl4":
        if leaf.lower() == "profile":
            return "profile.sav"
        if SAVE_OAK.fullmatch(leaf):
            return f"{leaf}.sav"
        return None
    return None


def export_studio_library(title_dir: Path) -> dict[str, Any]:
    root = title_dir.resolve()
    manifest = _load_manifest(root)
    game = detect_game(manifest, root)
    library = root / "studio"
    library.mkdir(parents=True, exist_ok=True)
    previous_path = library / "studio_manifest.json"
    previous = json.loads(previous_path.read_text(encoding="utf-8")) if previous_path.is_file() else {}
    previous_files = {str(row.get("studio_name") or "").lower(): row for row in previous.get("files") or []}
    files: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    pending: list[tuple[Path, bytes]] = []
    names: set[str] = set()
    for blob in manifest.get("blobs") or []:
        file_name = str(blob.get("file_name") or "")
        container = _container_name(file_name)
        studio_name = studio_filename(game, container)
        if not studio_name:
            skipped.append({"file_name": file_name, "reason": "not a Studio save"})
            continue
        try:
            data = _read_blob(root, blob)
        except StudioHandoffError as exc:
            skipped.append({"file_name": file_name, "reason": str(exc)})
            continue
        dest = library / studio_name
        key = studio_name.lower()
        if key in names:
            raise StudioHandoffError(f"Multiple containers map to {studio_name}; export stopped to protect your saves")
        names.add(key)
        if dest.is_file():
            existing = dest.read_bytes()
            old = previous_files.get(key)
            if existing != data and (not old or sha256_bytes(existing) != old.get("sha256")):
                raise StudioHandoffError(f"{studio_name} has edits in the Studio folder. Import them before exporting again")
        pending.append((dest, data))
        recon, raw = _blob_paths(root, blob)
        files.append(
            {
                "studio_name": studio_name,
                "file_name": file_name,
                "container": container,
                "atom_name": _atom_name(blob),
                "reconstructed": str(recon.relative_to(root)).replace("\\", "/"),
                "raw_relative_path": str(raw.relative_to(root)).replace("\\", "/") if raw else "",
                "sha256": sha256_bytes(data),
                "size": len(data),
            }
        )
    if not files:
        raise StudioHandoffError("No Borderlands save atoms were available to export")
    for key, old in previous_files.items():
        if key not in names:
            old_name = str(old.get("studio_name") or "")
            if Path(old_name).name != old_name:
                raise StudioHandoffError("Invalid file name in the existing Studio manifest")
            old_file = library / old_name
            if old_file.is_file() and sha256_bytes(old_file.read_bytes()) != old.get("sha256"):
                raise StudioHandoffError(f"{old_name} has edits but its Bridge save is missing. Preserve or import it before exporting again")
    for dest, data in pending:
        atomic_write_bytes(dest, data)
    studio_manifest = {
        "game": game,
        "title_id": manifest.get("title_id"),
        "title_name": manifest.get("title_name"),
        "stamp": str(root),
        "library": str(library),
        "files": files,
        "skipped": skipped,
        "note": "Open this studio folder in Vault Save Studio. After Install, import the edited library back into this stamp. Upload stays a separate step.",
    }
    atomic_write_json(library / "studio_manifest.json", studio_manifest)
    return {
        "ok": True,
        "game": game,
        "library_path": str(library),
        "file_count": len(files),
        "files": [row["studio_name"] for row in files],
        "skipped": skipped,
    }


def import_studio_library(title_dir: Path, edited_dir: Path | None = None) -> dict[str, Any]:
    root = title_dir.resolve()
    manifest = _load_manifest(root)
    library = (edited_dir or (root / "studio")).resolve()
    studio_manifest_path = library / "studio_manifest.json"
    if not studio_manifest_path.is_file() and (library / "studio" / "studio_manifest.json").is_file():
        library = library / "studio"
        studio_manifest_path = library / "studio_manifest.json"
    if not studio_manifest_path.is_file():
        raise StudioHandoffError("studio_manifest.json missing — export for Studio first")
    studio_manifest = json.loads(studio_manifest_path.read_text(encoding="utf-8"))
    game = detect_game(manifest, root)
    if studio_manifest.get("game") != game or str(studio_manifest.get("title_id")) != str(manifest.get("title_id")):
        raise StudioHandoffError("This Studio library belongs to a different game or title")
    if not studio_manifest.get("files"):
        raise StudioHandoffError("The Studio manifest contains no save files")
    blobs = {str(blob.get("file_name") or ""): blob for blob in manifest.get("blobs") or []}
    written: list[dict[str, Any]] = []
    pending: list[tuple[dict[str, Any], dict[str, Any], bytes]] = []
    seen: set[str] = set()
    unchanged = 0
    for row in studio_manifest.get("files") or []:
        studio_name = str(row.get("studio_name") or "")
        file_name = str(row.get("file_name") or "")
        if studio_name != studio_filename(game, _container_name(file_name)):
            raise StudioHandoffError(f"Invalid Studio mapping for {file_name}")
        if studio_name.lower() in seen:
            raise StudioHandoffError(f"Duplicate Studio mapping for {studio_name}")
        seen.add(studio_name.lower())
        src = library / studio_name
        if not src.is_file():
            raise StudioHandoffError(f"Studio file is missing: {studio_name}")
        blob = blobs.get(file_name)
        if blob is None:
            raise StudioHandoffError(f"Stamp is missing container {file_name}")
        edited = src.read_bytes()
        current = _read_blob(root, blob)
        if edited == current:
            unchanged += 1
            continue
        baseline = row.get("sha256")
        if not baseline or sha256_bytes(current) != baseline:
            raise StudioHandoffError(f"{studio_name} changed in Bridge since export. Resolve the conflict before importing")
        pending.append((row, blob, edited))
    for row, blob, edited in pending:
        studio_name = str(row["studio_name"])
        file_name = str(row["file_name"])
        _write_blob(root, blob, edited)
        written.append(
            {
                "studio_name": studio_name,
                "file_name": file_name,
                "sha256": sha256_bytes(edited),
                "size": len(edited),
            }
        )
    if written:
        export_wgs_from_raw(root)
    # The current Bridge version becomes the new common ancestor after a successful import.
    for row in studio_manifest.get("files") or []:
        blob = blobs[str(row.get("file_name") or "")]
        data = _read_blob(root, blob)
        row["sha256"] = sha256_bytes(data)
        row["size"] = len(data)
    atomic_write_json(studio_manifest_path, studio_manifest)
    return {
        "ok": True,
        "game": studio_manifest.get("game") or detect_game(manifest, root),
        "library_path": str(library),
        "written": written,
        "unchanged": unchanged,
        "changed_count": len(written),
    }


__vss_component__ = "VaultSaveStudio/library/1/0f27e898c1204792ab98df5e41e30903"
