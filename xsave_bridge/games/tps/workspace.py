"""List, edit, clone, and add Borderlands: The Pre-Sequel cloud saves."""

from __future__ import annotations

import base64
import json
import re
import subprocess
from xsave_bridge.util import studio_python
import tempfile
from pathlib import Path
from typing import Any

from xsave_bridge.games.bl2.wsg import Bl2WsgError, apply_character_patch, character_summary, unwrap_player
from xsave_bridge.games.tps.profile import TpsProfileError, apply_profile_patch, summarize_profile
from xsave_bridge.save_batch import list_save_files, read_save_paths
from xsave_bridge.util import atomic_write_bytes, atomic_write_json, sanitize_segment, sha256_bytes
from xsave_bridge.wgs.export import export_wgs_from_raw

SAVE_NAME = re.compile(r"^(?:BLX/)?Save([0-9A-Fa-f]+)\.sav$", re.IGNORECASE)
MAX_SLOT = 0x3E7
PENDING_SHA = "pending-local-save"
CLASS_NAMES = {
    "CharClass_Prototype": "Claptrap",
    "CharClass_Gladiator": "Athena",
    "CharClass_Lawbringer": "Nisha",
    "CharClass_Enforcer": "Wilhelm",
    "charclass_doppelganger": "Jack",
    "CharClass_Baroness": "Aurelia",
}


class TpsError(RuntimeError):
    pass


def _load_manifest(title_dir: Path) -> dict[str, Any]:
    path = title_dir / "export_manifest.json"
    if not path.is_file():
        raise TpsError("export_manifest.json missing — download this title first")
    return json.loads(path.read_text(encoding="utf-8"))


def _container_name(file_name: str) -> str:
    return file_name[: -len(",savedgame")] if file_name.lower().endswith(",savedgame") else file_name


def _container_rel(file_name: str) -> Path:
    base = _container_name(file_name)
    parts = [sanitize_segment(p, fallback="blob") for p in base.replace("\\", "/").split("/") if p and p not in {".", ".."}]
    return Path(*parts) if parts else Path("blob")


def _blob_paths(title_dir: Path, blob: dict[str, Any]) -> tuple[Path, Path]:
    file_name = str(blob.get("file_name") or "")
    recon = title_dir / "reconstructed" / _container_rel(file_name) / "data"
    raw_rel = ""
    for atom in blob.get("atoms") or []:
        if str(atom.get("atom_name") or "") == "data":
            raw_rel = str(atom.get("raw_relative_path") or "")
            break
    raw = title_dir / raw_rel if raw_rel else title_dir / "raw_atoms" / _container_rel(file_name) / "data"
    return recon, raw


def _read_blob(title_dir: Path, blob: dict[str, Any]) -> bytes:
    recon, raw = _blob_paths(title_dir, blob)
    path = recon if recon.is_file() else raw
    if not path.is_file():
        raise TpsError(f"Missing save data for {blob.get('file_name')}")
    return path.read_bytes()


def _write_blob(title_dir: Path, blob: dict[str, Any], data: bytes) -> None:
    recon, raw = _blob_paths(title_dir, blob)
    atomic_write_bytes(recon, data)
    atomic_write_bytes(raw, data)
    export_wgs_from_raw(title_dir)


def _slot_index(name: str) -> int | None:
    match = SAVE_NAME.fullmatch(name.replace("\\", "/"))
    if not match:
        return None
    return int(match.group(1), 16)


def _slot_name(index: int) -> str:
    return f"Save{index:04X}.sav"


def _is_backup(name: str) -> bool:
    return name.lower().endswith(".bak") or name.lower().endswith(".sav.bak")


def _find_blob(manifest: dict[str, Any], slot: str) -> dict[str, Any]:
    wanted = slot.strip().replace("\\", "/")
    if wanted.lower().endswith(",savedgame"):
        wanted = wanted[: -len(",savedgame")]
    for blob in manifest.get("blobs") or []:
        file_name = str(blob.get("file_name") or "")
        container = _container_name(file_name)
        short = container.split("/")[-1]
        if container.lower() == wanted.lower() or short.lower() == wanted.lower() or file_name.lower() == slot.lower():
            return blob
    raise TpsError(f"Save slot {slot!r} was not found")


def _tps_summary(data: bytes) -> dict[str, Any]:
    summary = character_summary(data)
    tail = str(summary.get("class_path") or "").rsplit(".", 1)[-1]
    class_name = CLASS_NAMES.get(tail, summary.get("class_name") or tail or "Unknown")
    summary["class_name"] = class_name
    summary["moonstone"] = summary.get("eridium")
    summary["label"] = f"{class_name} Lv{summary.get('level')}"
    return summary


def list_hub(title_dir: Path) -> dict[str, Any]:
    root = title_dir.resolve()
    manifest = _load_manifest(root)
    characters: list[dict[str, Any]] = []
    profile: dict[str, Any] | None = None
    used: set[int] = set()
    for blob in manifest.get("blobs") or []:
        file_name = str(blob.get("file_name") or "")
        container = _container_name(file_name)
        short = container.split("/")[-1]
        if _is_backup(short) or _is_backup(container):
            continue
        try:
            data = _read_blob(root, blob)
        except TpsError:
            continue
        if "profile" in short.lower():
            try:
                profile = {"slot": short, "file_name": file_name, **summarize_profile(data)}
            except (TpsProfileError, ValueError) as exc:
                profile = {"slot": short, "file_name": file_name, "error": str(exc)}
            continue
        index = _slot_index(container) or _slot_index(short)
        if index is None:
            continue
        used.add(index)
        row: dict[str, Any] = {
            "slot": short,
            "file_name": file_name,
            "size": len(data),
            "local_new": bool(blob.get("local_new")),
        }
        try:
            row.update(_tps_summary(data))
        except (Bl2WsgError, ValueError) as exc:
            row["error"] = str(exc)
            row["label"] = short
        characters.append(row)
    characters.sort(key=lambda row: (_slot_index(str(row["slot"])) is None, _slot_index(str(row["slot"])) or 0, str(row["slot"])))
    next_slot = None
    for index in range(1, MAX_SLOT + 1):
        if index not in used:
            next_slot = _slot_name(index)
            break
    return {
        "editor": "tps",
        "title_name": manifest.get("title_name"),
        "characters": characters,
        "profile": profile,
        "next_slot": next_slot,
        "note": "Edit Badass Rank on the profile, change level/cash/Moonstone, clone a character, or add a hybrid save. Full TPS editing stays in Vault Save Studio.",
    }


def read_character(title_dir: Path, slot: str) -> dict[str, Any]:
    root = title_dir.resolve()
    manifest = _load_manifest(root)
    blob = _find_blob(manifest, slot)
    data = _read_blob(root, blob)
    try:
        summary = _tps_summary(data)
    except Bl2WsgError as exc:
        raise TpsError(str(exc)) from exc
    summary.update({"slot": slot.split("/")[-1], "file_name": blob.get("file_name")})
    return summary


def apply_hybrid(title_dir: Path, slot: str) -> dict[str, Any]:
    """Apply the modded extra playthrough to the open character. The save stays local."""
    from xsave_bridge.games.bl2.playthroughs import playthrough_count

    root = title_dir.resolve()
    manifest = _load_manifest(root)
    blob = _find_blob(manifest, slot)
    data = _read_blob(root, blob)
    before = playthrough_count(data)
    built = prepare_hybrid_bytes(data, keep_name=True)
    after = playthrough_count(built)
    if after < before:
        raise TpsError("Hybrid apply would drop a saved playthrough.")
    if built != data:
        _write_blob(root, blob, built)
    result = read_character(root, slot)
    result["changed"] = (
        ["Modded playthrough already present"]
        if built == data
        else [f"Modded playthrough applied ({before} → {after} playthroughs)"]
    )
    result["playthroughs_before"] = before
    return result


def apply_character(title_dir: Path, slot: str, changes: dict[str, Any]) -> dict[str, Any]:
    root = title_dir.resolve()
    manifest = _load_manifest(root)
    blob = _find_blob(manifest, slot)
    data = _read_blob(root, blob)
    patch = dict(changes)
    if "moonstone" in patch and "eridium" not in patch:
        patch["eridium"] = patch["moonstone"]
    try:
        patched, notes = apply_character_patch(data, patch)
        from xsave_bridge.games.bl2.playthroughs import require_same_tables

        require_same_tables(data, patched)
    except Bl2WsgError as exc:
        raise TpsError(str(exc)) from exc
    notes = [note.replace("Eridium", "Moonstone") for note in notes]
    _write_blob(root, blob, patched)
    result = read_character(root, slot)
    result["changed"] = notes
    return result


def apply_profile(title_dir: Path, changes: dict[str, Any]) -> dict[str, Any]:
    root = title_dir.resolve()
    manifest = _load_manifest(root)
    blob = _find_blob(manifest, "ArbutusUserProfile.dat")
    data = _read_blob(root, blob)
    try:
        patched, notes = apply_profile_patch(data, changes)
    except TpsProfileError as exc:
        raise TpsError(str(exc)) from exc
    _write_blob(root, blob, patched)
    summary = summarize_profile(patched)
    summary["changed"] = notes
    summary["slot"] = "ArbutusUserProfile.dat"
    return summary


def _decode_import(payload: dict[str, Any]) -> bytes:
    if not payload.get("sav_b64"):
        raise TpsError("Provide sav_b64 or clone from an existing slot")
    try:
        data = base64.b64decode(str(payload["sav_b64"]), validate=False)
    except (ValueError, TypeError) as exc:
        raise TpsError("Imported save was not valid base64") from exc
    try:
        unwrap_player(data)
    except Bl2WsgError as exc:
        raise TpsError(f"Imported save could not be read: {exc}") from exc
    return data


def _studio_root() -> Path:
    here = Path(__file__).resolve()
    candidates = [
        here.parents[4].parent / "VaultSaveStudio",
        Path.home() / "Documents" / "VaultSaveStudio",
    ]
    for root in candidates:
        if (root / "work" / "make_tps_hybrid_save.py").is_file():
            return root
    raise TpsError("Vault Save Studio is needed to build a hybrid character")


def prepare_hybrid_bytes(data: bytes, name: str = "HYBRID", *, keep_name: bool = False) -> bytes:
    studio = _studio_root()
    script = studio / "work" / "make_tps_hybrid_save.py"
    with tempfile.TemporaryDirectory(prefix="tps-hybrid-") as folder:
        source = Path(folder) / "source.sav"
        dest = Path(folder) / "hybrid.sav"
        source.write_bytes(data)
        command = [*studio_python(studio), str(script), str(source), str(dest), name]
        if keep_name:
            command.append("--keep-name")
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=120, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise TpsError(f"Hybrid builder could not start: {exc}") from exc
        if result.returncode != 0 or not dest.is_file():
            detail = (result.stderr or result.stdout or "hybrid builder failed").strip().splitlines()
            raise TpsError(detail[-1] if detail else "Hybrid builder failed")
        built = dest.read_bytes()
    unwrap_player(built)
    return built


def add_save(
    title_dir: Path,
    *,
    source_slot: str | None = None,
    sav_b64: str | None = None,
    slot: str | None = None,
    hybrid: bool = False,
    name: str = "HYBRID",
) -> dict[str, Any]:
    root = title_dir.resolve()
    manifest = _load_manifest(root)
    hub = list_hub(root)
    target = (slot or hub.get("next_slot") or "").strip()
    if not target:
        raise TpsError("No free TPS save slot left")
    if not target.lower().endswith(".sav"):
        target = f"{target}.sav" if target.lower().startswith("save") else _slot_name(int(target, 16))
    target = target.split("/")[-1]
    if _slot_index(target) is None:
        raise TpsError("Slot name must look like Save0014.sav")
    if any(str(row["slot"]).lower() == target.lower() for row in hub["characters"]):
        raise TpsError(f"{target} already exists")

    if sav_b64:
        data = _decode_import({"sav_b64": sav_b64})
    elif source_slot:
        blob = _find_blob(manifest, source_slot)
        data = _read_blob(root, blob)
        unwrap_player(data)
    else:
        raise TpsError("Clone an existing character or import a .sav file")

    if hybrid:
        data = prepare_hybrid_bytes(data, name=name or "HYBRID")

    file_name = f"BLX/{target},savedgame"
    rel_dir = _container_rel(file_name)
    raw_folder = sanitize_segment(f"BLX/{target}".replace("/", "_"), fallback="blob")
    raw_rel = Path("raw_atoms") / raw_folder / "data"
    atomic_write_bytes(root / raw_rel, data)
    atomic_write_bytes(root / "reconstructed" / rel_dir / "data", data)
    digest = sha256_bytes(data)
    manifest.setdefault("blobs", []).append(
        {
            "file_name": file_name,
            "display_name": None,
            "reported_size": len(data),
            "client_file_time": None,
            "etag": None,
            "local_new": True,
            "atoms": [
                {
                    "atom_name": "data",
                    "atom_id": "",
                    "raw_relative_path": raw_rel.as_posix(),
                    "size_bytes": len(data),
                    "sha256": PENDING_SHA,
                }
            ],
        }
    )
    atomic_write_json(root / "export_manifest.json", manifest)
    export_wgs_from_raw(root)
    summary = _tps_summary(data)
    summary.update({"slot": target, "file_name": file_name, "local_new": True, "sha256": digest})
    return summary


def _preferred_slot(name: str) -> str | None:
    base = Path(str(name or "")).name
    if _slot_index(base) is None:
        return None
    return base if base.lower().endswith(".sav") else f"{base}.sav"


def _pending_saves(
    *,
    folder: str | None = None,
    saves: list[dict[str, Any]] | None = None,
    files: list[str] | None = None,
) -> list[tuple[str, bytes]]:
    pending: list[tuple[str, bytes]] = []
    if folder:
        try:
            paths = list_save_files(Path(folder))
        except FileNotFoundError as exc:
            raise TpsError("Folder of saves was not found") from exc
        for path in paths:
            pending.append((path.name, path.read_bytes()))
    pending.extend(read_save_paths(files or []))
    for row in saves or []:
        if not isinstance(row, dict):
            continue
        name = str(row.get("name") or "save.sav")
        payload = str(row.get("sav_b64") or "")
        if not payload:
            continue
        try:
            data = base64.b64decode(payload, validate=False)
        except (ValueError, TypeError) as exc:
            raise TpsError(f"{name} was not valid base64") from exc
        pending.append((name, data))
    if not pending:
        raise TpsError("No .sav files were selected")
    return pending


def add_saves(
    title_dir: Path,
    *,
    folder: str | None = None,
    saves: list[dict[str, Any]] | None = None,
    files: list[str] | None = None,
) -> dict[str, Any]:
    root = title_dir.resolve()
    imported: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    for name, data in _pending_saves(folder=folder, saves=saves, files=files):
        preferred = _preferred_slot(name)
        encoded = base64.b64encode(data).decode("ascii")
        try:
            result = add_save(root, sav_b64=encoded, slot=preferred)
        except TpsError as exc:
            if preferred and "already exists" in str(exc):
                try:
                    result = add_save(root, sav_b64=encoded)
                except TpsError as retry_exc:
                    skipped.append({"file": name, "reason": str(retry_exc)})
                    continue
            else:
                skipped.append({"file": name, "reason": str(exc)})
                continue
        imported.append(
            {
                "file": name,
                "slot": result.get("slot"),
                "label": result.get("label"),
                "level": result.get("level"),
            }
        )
    if not imported:
        detail = "; ".join(f"{row['file']}: {row['reason']}" for row in skipped[:4])
        raise TpsError("No selected saves could be imported" + (f". {detail}" if detail else ""))
    hub = list_hub(root)
    return {
        "imported": imported,
        "skipped": skipped,
        "imported_count": len(imported),
        "skipped_count": len(skipped),
        "next_slot": hub.get("next_slot"),
        "characters": hub.get("characters"),
    }
