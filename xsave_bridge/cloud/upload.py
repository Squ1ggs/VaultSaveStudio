"""Upload edited atoms back to Connected Storage via the Windows Xbox app broker."""

from __future__ import annotations

import json
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import httpx

from xsave_bridge.auth.session import BridgeSession
from xsave_bridge.broker.manager import ensure_broker
from xsave_bridge.broker.windows import WindowsBroker, broker_supported
from xsave_bridge.paths import backups_root
from xsave_bridge.util import atomic_write_json, sha256_bytes, sha256_file

from .storage import ConnectedStorage, atoms_from_manifest
from .transport import HttpTransport, TransportError


ProgressFn = Callable[[str, dict[str, Any]], None]


def upload_title_dir(
    session: BridgeSession,
    title_dir: Path,
    *,
    client: httpx.Client | None = None,
    broker: WindowsBroker | None = None,
    progress: ProgressFn | None = None,
    atom_replacements: dict[str, Path] | None = None,
) -> dict[str, Any]:
    """Upload changed reconstructed/raw atoms for a previously downloaded title directory.

    ``atom_replacements`` maps ``container_file_name/atom_name`` -> local file path.
    When omitted, any reconstructed file whose SHA differs from the export manifest is uploaded.
    """
    if not broker_supported() and broker is None:
        raise TransportError(
            "Upload requires Windows with the Xbox app signed in. "
            "Download and local WGS editing still work on this OS."
        )

    title_root = title_dir.resolve()
    manifest_path = title_root / "export_manifest.json"
    if not manifest_path.is_file():
        raise TransportError("Missing export_manifest.json — download the title first")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("xuid") and str(manifest["xuid"]) != str(session.xuid):
        raise TransportError("This download belongs to another Xbox account. Switch account or download again.")
    owns_client = client is None
    owns_broker = False
    active_broker = broker
    http = client or httpx.Client(timeout=120.0, follow_redirects=True)
    note = progress or (lambda _m, _d=None: None)
    scid = str(manifest["scid"])
    pfn = str(manifest["pfn"])
    title_id = str(manifest.get("title_id") or "")
    title_name = str(manifest.get("title_name") or title_id)

    try:
        if active_broker is None:
            active_broker = ensure_broker(
                scid,
                xuid=session.xuid,
                pfn=pfn,
                title_id=title_id,
            )
            owns_broker = False  # process-wide manager owns lifecycle
        transport = HttpTransport(http, broker=active_broker)
        storage = ConnectedStorage(transport, session, scid=scid, pfn=pfn, title_id=title_id)

        note("conflict_check", {})
        live = storage.list_containers()
        live_by_name = {b.file_name: b for b in live}
        for blob in manifest.get("blobs") or []:
            name = blob.get("file_name")
            if not name:
                continue
            remote = live_by_name.get(name)
            if remote is None:
                if blob.get("local_new"):
                    continue
                raise TransportError(f"Cloud no longer has container {name!r}; download again")
            if blob.get("local_new"):
                raise TransportError("A new save slot is already occupied on Xbox. Download again before uploading.")
            if blob.get("etag") and remote.etag and blob["etag"] != remote.etag:
                raise TransportError(
                    f"Cloud container {name!r} changed since download. "
                    "Download again before uploading. A local-only new save has to be added again after that download."
                )

        backup_dir = backups_root() / f"{title_id}_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
        shutil.copytree(title_root, backup_dir)
        note("backup", {"path": str(backup_dir)})

        changes = atom_replacements or _detect_changes(title_root, manifest)
        if not changes:
            return {
                "uploaded": False,
                "reason": "No atom changes detected",
                "backup": str(backup_dir),
                "title_id": title_id,
                "title_name": title_name,
            }

        # Group by container file name. Willow titles use names such as
        # ``BL2/UserProfile.dat,savedgame``, so split on the known container
        # prefix rather than the first slash.
        container_names = _manifest_container_names(manifest)
        by_container: dict[str, dict[str, Path]] = {}
        for key, path in changes.items():
            container, atom_name = _split_change_key(key, container_names)
            by_container.setdefault(container, {})[atom_name] = path

        uploaded: list[dict[str, Any]] = []
        uploaded_ok = False
        note("acquire_lock", {})
        storage.acquire_lock()
        try:
            # A slot may have been filled on another device since the original download.
            pending = {blob["file_name"].casefold() for blob in manifest["blobs"] if blob.get("local_new")}
            if pending:
                occupied = {b.file_name.casefold() for b in storage.list_containers()}
                if pending & occupied:
                    raise TransportError("A new save slot is already occupied on Xbox. Download again and choose a free slot.")
            for container_name, atoms in by_container.items():
                blob_meta = live_by_name.get(container_name)
                creating = blob_meta is None
                if creating:
                    local_blob = next(
                        (
                            item
                            for item in manifest.get("blobs") or []
                            if str(item.get("file_name") or "") == container_name
                        ),
                        None,
                    )
                    if not local_blob or not local_blob.get("local_new"):
                        raise TransportError(f"Missing live container {container_name}")
                    live_atoms = {}
                    etag = None
                    display_name = local_blob.get("display_name")
                else:
                    live_manifest = storage.get_manifest(container_name)
                    live_atoms = atoms_from_manifest(live_manifest)
                    etag = blob_meta.etag
                    display_name = blob_meta.display_name
                replacements: dict[str, str] = {}
                for atom_name, local_path in atoms.items():
                    if live_atoms and atom_name not in live_atoms and title_id != "834001943":
                        raise TransportError(f"Atom {atom_name!r} not in cloud manifest for {container_name}")
                    data = local_path.read_bytes()
                    # Xbox BL2 atom ids are uppercase GUIDs. Lowercase ids still
                    # download, but the game can fail cloud sync on that container.
                    new_atom = str(uuid.uuid4()).upper()
                    note("upload_atom", {"container": container_name, "atom": atom_name, "bytes": len(data)})
                    storage.upload_atom_bytes(new_atom, data, progress=lambda s: note(s, {"atom": atom_name}))
                    replacements[atom_name] = new_atom
                    # Verify read-back
                    got = storage.download_atom(f"{new_atom},binary")
                    if sha256_bytes(got) != sha256_bytes(data):
                        raise TransportError(f"Read-back mismatch for {atom_name}")
                merged = dict(live_atoms)
                merged.update(replacements)
                storage.update_saved_game(
                    container_name,
                    merged,
                    etag=etag,
                    display_name=display_name,
                )
                uploaded.append(
                    {
                        "container": container_name,
                        "atoms": replacements,
                    }
                )
            uploaded_ok = True
        finally:
            note("release_lock", {"uploaded": uploaded_ok})
            release_error = None
            try:
                storage.release_lock(uploaded=uploaded_ok)
            except TransportError as exc:
                release_error = str(exc)
                if not uploaded_ok:
                    release_error = None
            if uploaded_ok and release_error:
                note("release_lock_warning", {"detail": release_error})

        live_after = live
        try:
            live_after = storage.list_containers()
        except TransportError:
            live_after = live
        _refresh_manifest_after_upload(title_root, manifest, changes, uploaded, live_after)

        atom_count = sum(len(item.get("atoms") or {}) for item in uploaded)
        report = {
            "uploaded": True,
            "backup": str(backup_dir),
            "title_id": title_id,
            "title_name": title_name,
            "containers": uploaded,
            "container_count": len(uploaded),
            "atom_count": atom_count,
            "finished_at_utc": datetime.now(timezone.utc).isoformat(),
        }
        if uploaded_ok and release_error:
            report["lock_release_warning"] = release_error
        atomic_write_json(title_root / "last_upload.json", report)
        note("done", report)
        return report
    finally:
        if owns_broker and active_broker is not None:
            try:
                active_broker.close()
            except Exception:
                pass
        if owns_client:
            http.close()


def restore_backup(backup_path: Path, title_dir: Path) -> None:
    if not backup_path.is_dir():
        raise TransportError("Backup folder missing")
    if title_dir.exists():
        shutil.rmtree(title_dir)
    shutil.copytree(backup_path, title_dir)


def read_last_upload(title_root: Path) -> dict[str, Any] | None:
    """Return the last successful upload report for a download stamp, if present."""
    path = title_root.resolve() / "last_upload.json"
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None
    if not isinstance(payload, dict) or not payload.get("uploaded"):
        return None
    containers = payload.get("containers") if isinstance(payload.get("containers"), list) else []
    atom_count = payload.get("atom_count")
    if not isinstance(atom_count, int):
        atom_count = 0
        for item in containers:
            if isinstance(item, dict) and isinstance(item.get("atoms"), dict):
                atom_count += len(item["atoms"])
    return {
        "uploaded": True,
        "title_id": payload.get("title_id"),
        "title_name": payload.get("title_name"),
        "finished_at_utc": payload.get("finished_at_utc"),
        "container_count": payload.get("container_count")
        if isinstance(payload.get("container_count"), int)
        else len(containers),
        "atom_count": atom_count,
        "lock_release_warning": payload.get("lock_release_warning"),
        "containers": [
            str(item.get("container") or "")
            for item in containers
            if isinstance(item, dict) and item.get("container")
        ],
    }


def preview_upload_changes(title_root: Path) -> dict[str, Any]:
    """List atoms that would upload (SHA differs from export_manifest)."""
    root = title_root.resolve()
    manifest_path = root / "export_manifest.json"
    if not manifest_path.is_file():
        raise TransportError("export_manifest.json missing")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    changes = _detect_changes(root, manifest)
    container_names = _manifest_container_names(manifest)
    items: list[dict[str, Any]] = []
    for key, path in sorted(changes.items()):
        file_name, atom_name = _split_change_key(key, container_names)
        expected = ""
        for blob in manifest.get("blobs") or []:
            if str(blob.get("file_name") or "") != file_name:
                continue
            for atom in blob.get("atoms") or []:
                if str(atom.get("atom_name") or "") == atom_name:
                    expected = str(atom.get("sha256") or "")
                    break
        current = sha256_file(path)
        items.append(
            {
                "id": key,
                "file_name": file_name,
                "atom_name": atom_name,
                "path": str(path),
                "size": path.stat().st_size,
                "sha256": current,
                "expected_sha256": expected,
                "sha_short": current[:12],
                "expected_sha_short": expected[:12] if expected else "",
            }
        )
    save_ids = {item["file_name"] for item in items}
    return {
        "path": str(root),
        "title_name": manifest.get("title_name"),
        "changed_count": len(items),
        "saves_changed_count": len(save_ids),
        "changes": items,
        "ready": len(items) > 0,
    }


def _manifest_container_names(manifest: dict[str, Any]) -> list[str]:
    return [
        str(blob.get("file_name") or "")
        for blob in manifest.get("blobs") or []
        if blob.get("file_name")
    ]


def _split_change_key(key: str, container_names: list[str]) -> tuple[str, str]:
    """Split ``container_file_name/atom_name`` even when the container contains ``/``."""
    matches = [name for name in container_names if key.startswith(f"{name}/")]
    if matches:
        name = max(matches, key=len)
        return name, key[len(name) + 1 :]
    container, sep, atom_name = key.rpartition("/")
    if not sep:
        return key, ""
    return container, atom_name


def _refresh_manifest_after_upload(
    title_root: Path,
    manifest: dict[str, Any],
    changes: dict[str, Path],
    uploaded: list[dict[str, Any]],
    live: list[Any],
) -> None:
    """Mark uploaded atoms as current so the UI can tell the write finished."""
    live_by_name = {getattr(blob, "file_name", None): blob for blob in live}
    uploaded_atoms: dict[str, dict[str, str]] = {}
    for item in uploaded:
        container = str(item.get("container") or "")
        atoms = item.get("atoms") if isinstance(item.get("atoms"), dict) else {}
        uploaded_atoms[container] = {str(name): str(atom_id) for name, atom_id in atoms.items()}

    for blob in manifest.get("blobs") or []:
        file_name = str(blob.get("file_name") or "")
        remote = live_by_name.get(file_name)
        if remote is not None:
            if getattr(remote, "etag", None):
                blob["etag"] = remote.etag
            if getattr(remote, "client_file_time", None):
                blob["client_file_time"] = remote.client_file_time
            blob.pop("local_new", None)
        replacements = uploaded_atoms.get(file_name) or {}
        for atom in blob.get("atoms") or []:
            atom_name = str(atom.get("atom_name") or "")
            key = f"{file_name}/{atom_name}"
            local = changes.get(key)
            if local is None or not local.is_file():
                continue
            atom["sha256"] = sha256_file(local)
            atom["size_bytes"] = local.stat().st_size
            new_id = replacements.get(atom_name)
            if new_id:
                atom["atom_id"] = new_id if "," in new_id else f"{new_id},binary"
            raw_rel = str(atom.get("raw_relative_path") or "")
            if raw_rel:
                raw_path = title_root / raw_rel
                if raw_path.is_file() and raw_path.resolve() != local.resolve():
                    raw_path.write_bytes(local.read_bytes())
        if replacements and blob.get("local_new"):
            blob.pop("local_new", None)
    atomic_write_json(title_root / "export_manifest.json", manifest)


def _detect_changes(title_root: Path, manifest: dict[str, Any]) -> dict[str, Path]:
    changes: dict[str, Path] = {}
    for blob in manifest.get("blobs") or []:
        file_name = str(blob.get("file_name") or "")
        for atom in blob.get("atoms") or []:
            atom_name = str(atom.get("atom_name") or "")
            expected = str(atom.get("sha256") or "")
            # Prefer reconstructed tree path when present.
            candidates = [
                title_root / "reconstructed" / _container_rel(file_name) / atom_name,
                title_root / str(atom.get("raw_relative_path") or ""),
            ]
            local: Path | None = None
            for cand in candidates:
                if cand.is_file():
                    local = cand
                    break
            if local is None:
                continue
            if sha256_file(local) != expected:
                changes[f"{file_name}/{atom_name}"] = local
    return changes


def _container_rel(file_name: str) -> Path:
    from xsave_bridge.util import sanitize_segment

    base = file_name
    if base.lower().endswith(",savedgame"):
        base = base[: -len(",savedgame")]
    parts = [sanitize_segment(p, fallback="blob") for p in base.replace("\\", "/").split("/") if p and p not in {".", ".."}]
    return Path(*parts) if parts else Path("blob")
