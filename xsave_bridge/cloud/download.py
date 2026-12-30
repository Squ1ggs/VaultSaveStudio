"""Download a title's Connected Storage into raw / reconstructed / wgs trees."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import httpx

from xsave_bridge.auth.session import BridgeSession, XboxAppSession
from xsave_bridge.broker.manager import close_broker, ensure_broker
from xsave_bridge.broker.windows import BrokerError, broker_supported
from xsave_bridge.games.bl1.profile import build_minimal_profile
from xsave_bridge.games.registry import BL1_TITLE_ID
from xsave_bridge.paths import downloads_root
from xsave_bridge.util import atomic_write_bytes, atomic_write_json, safe_title_dirname, sha256_bytes
from xsave_bridge.wgs.export import export_wgs_from_raw
from xsave_bridge.wgs.reconstruct import reconstruct_from_raw

from .storage import ConnectedStorage, atoms_from_manifest
from .transport import HttpTransport, TransportError


ProgressFn = Callable[[str, dict[str, Any]], None]


def download_title(
    session: BridgeSession,
    *,
    title_id: str,
    title_name: str,
    scid: str,
    pfn: str,
    client: httpx.Client | None = None,
    out_root: Path | None = None,
    progress: ProgressFn | None = None,
    broker: Any | None = None,  # WindowsBroker | MockBroker
) -> Path:
    owns = client is None
    http = client or httpx.Client(timeout=120.0, follow_redirects=True)
    note = progress or (lambda _m, _d=None: None)
    owns_broker = False
    active_broker = broker

    try:
        if isinstance(session, XboxAppSession) or getattr(session, "uses_broker", False):
            if active_broker is None:
                if not broker_supported():
                    raise TransportError(
                        "Xbox app session needs Windows with the Xbox app signed in."
                    )
                active_broker = _broker_for_title(
                    scid=scid,
                    xuid=session.xuid,
                    pfn=pfn,
                    title_id=title_id,
                )
                owns_broker = False  # process-wide manager owns it
            transport = HttpTransport(http, broker=active_broker)
        else:
            transport = HttpTransport(http)

        storage = ConnectedStorage(transport, session, scid=scid, pfn=pfn, title_id=title_id)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        title_dir = (out_root or downloads_root()) / safe_title_dirname(title_name, title_id) / stamp
        raw_dir = title_dir / "raw_atoms"
        manifests_dir = title_dir / "manifests"
        raw_dir.mkdir(parents=True, exist_ok=True)
        manifests_dir.mkdir(parents=True, exist_ok=True)

        note("list_containers", {})
        try:
            containers = storage.list_containers()
        except (TransportError, BrokerError) as exc:
            # Stale discovery pipe after Connect — restart title broker once.
            if active_broker is not None and "pipe" in str(exc).lower():
                note("broker_restart", {"error": str(exc)})
                close_broker()
                active_broker = _broker_for_title(
                    scid=scid,
                    xuid=session.xuid,
                    pfn=pfn,
                    title_id=title_id,
                )
                transport = HttpTransport(http, broker=active_broker)
                storage = ConnectedStorage(
                    transport, session, scid=scid, pfn=pfn, title_id=title_id
                )
                containers = storage.list_containers()
            else:
                raise
        blob_records: list[dict[str, Any]] = []

        for index, blob in enumerate(containers):
            note("container", {"index": index, "file_name": blob.file_name, "total": len(containers)})
            manifest = storage.get_manifest(blob.file_name)
            atoms = atoms_from_manifest(manifest)
            atomic_write_json(manifests_dir / f"{_safe_name(blob.file_name)}.json", manifest)

            atom_entries: list[dict[str, Any]] = []
            for atom_name, atom_id in atoms.items():
                data = storage.download_atom(atom_id)
                digest = sha256_bytes(data)
                rel = Path("raw_atoms") / _safe_name(blob.file_name) / _safe_name(atom_name)
                atomic_write_bytes(title_dir / rel, data)
                atom_entries.append(
                    {
                        "atom_name": atom_name,
                        "atom_id": atom_id,
                        "raw_relative_path": rel.as_posix(),
                        "size_bytes": len(data),
                        "sha256": digest,
                    }
                )
                note("atom", {"file_name": blob.file_name, "atom_name": atom_name, "bytes": len(data)})

            blob_records.append(
                {
                    "file_name": blob.file_name,
                    "display_name": blob.display_name,
                    "reported_size": blob.size,
                    "client_file_time": blob.client_file_time,
                    "etag": blob.etag,
                    "atoms": atom_entries,
                }
            )

        if not blob_records and str(title_id) == BL1_TITLE_ID:
            profile = build_minimal_profile(golden_keys=0, golden_keys_spent=0, max_level=69)
            rel = Path("raw_atoms") / "ProfileData" / "data"
            atomic_write_bytes(title_dir / rel, profile)
            blob_records.append(
                {
                    "file_name": "ProfileData,savedgame",
                    "display_name": "ProfileData",
                    "reported_size": len(profile),
                    "client_file_time": None,
                    "etag": None,
                    "local_new": True,
                    "atoms": [
                        {
                            "atom_name": "data",
                            "atom_id": "",
                            "raw_relative_path": rel.as_posix(),
                            "size_bytes": len(profile),
                            "sha256": "pending-local-save",
                        }
                    ],
                }
            )
            note("local_library", {"reason": "no cloud save"})

        manifest_doc = {
            "exported_at_utc": datetime.now(timezone.utc).isoformat(),
            "xuid": session.xuid,
            "gamertag": session.gamertag,
            "auth_mode": getattr(session, "auth_mode", "device_code"),
            "title_id": title_id,
            "title_name": title_name,
            "scid": scid,
            "pfn": pfn,
            "blobs": blob_records,
            "fingerprint": _batch_fingerprint(blob_records),
        }
        atomic_write_json(title_dir / "export_manifest.json", manifest_doc)
        atomic_write_json(title_dir / "blobs.json", {"blobs": [b.raw for b in containers]})

        note("reconstruct", {})
        reconstruct_from_raw(title_dir)
        note("wgs", {})
        export_wgs_from_raw(title_dir)
        carried = carry_forward_local_saves(title_dir)
        if carried:
            note("local_saves", {"slots": carried})
        note("done", {"path": str(title_dir)})
        return title_dir
    finally:
        if owns_broker and active_broker is not None:
            try:
                active_broker.close()
            except Exception:
                pass
        if owns:
            http.close()


def carry_forward_local_saves(title_dir: Path) -> list[str]:
    """Keep local-only new slots when a fresh download replaces an older stamp."""
    import base64
    import json

    root = title_dir.resolve()
    previous = None
    for candidate in sorted(root.parent.iterdir(), key=lambda path: path.name):
        if candidate == root or not candidate.is_dir():
            continue
        if (candidate / "export_manifest.json").is_file():
            previous = candidate
    if previous is None:
        return []
    try:
        old = json.loads((previous / "export_manifest.json").read_text(encoding="utf-8"))
        current = json.loads((root / "export_manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    present = {str(blob.get("file_name") or "") for blob in current.get("blobs") or []}
    title_id = str(current.get("title_id") or "")
    if (not current.get("xuid") or str(old.get("xuid")) != str(current["xuid"])
            or str(old.get("title_id")) != title_id or old.get("scid") != current.get("scid")):
        return []
    carried: list[str] = []
    for blob in old.get("blobs") or []:
        if not blob.get("local_new"):
            continue
        file_name = str(blob.get("file_name") or "")
        if not file_name or file_name in present:
            continue
        container = file_name[: -len(",savedgame")] if file_name.lower().endswith(",savedgame") else file_name
        slot = container.split("/")[-1]
        if title_id in {"756981192", "1750701033"}:
            from xsave_bridge.games.oak_slots import TITLES, stage
            if not slot.isdecimal() or container != slot:
                continue
            try:
                import tempfile
                with tempfile.TemporaryDirectory(dir=root) as temp:
                    saved = Path(temp) / (slot + ".sav")
                    saved.write_bytes((previous / "reconstructed" / slot / "data").read_bytes())
                    stage(root, TITLES[title_id], saved, carry_slot=slot)
            except (OSError, ValueError, RuntimeError):
                continue
            carried.append(slot)
            present.add(file_name)
            continue
        source = previous / "reconstructed"
        data_path = None
        for part in container.replace("\\", "/").split("/"):
            source = source / part
        source = source / "data"
        if not source.is_file():
            continue
        encoded = base64.b64encode(source.read_bytes()).decode("ascii")
        try:
            if title_id == "366337421":
                from xsave_bridge.games.bl1.workspace import add_save
            elif title_id == "1204533074":
                from xsave_bridge.games.bl2.workspace import add_save
            elif title_id == "1246613109":
                from xsave_bridge.games.tps.workspace import add_save
            elif title_id == "1807962365":
                from xsave_bridge.games.aodk.workspace import add_save
            else:
                continue
            add_save(root, sav_b64=encoded, slot=slot)
        except Exception:
            continue
        carried.append(slot)
        present.add(file_name)
    return carried


def _broker_for_title(
    *,
    scid: str,
    xuid: str | None,
    pfn: str | None,
    title_id: str | None,
) -> Any:
    return ensure_broker(
        scid,
        xuid=xuid,
        pfn=pfn,
        title_id=title_id,
    )


def _safe_name(value: str) -> str:
    from xsave_bridge.util import sanitize_segment

    base = value
    if base.lower().endswith(",savedgame"):
        base = base[: -len(",savedgame")]
    return sanitize_segment(base.replace("/", "_").replace("\\", "_"), fallback="blob")


def _batch_fingerprint(blobs: list[dict[str, Any]]) -> str:
    from xsave_bridge.util import sha256_bytes

    parts: list[str] = []
    for blob in blobs:
        for atom in blob.get("atoms") or []:
            parts.append(f"{blob.get('file_name')}|{atom.get('atom_name')}|{atom.get('sha256')}")
    parts.sort()
    return sha256_bytes("\n".join(parts).encode("utf-8"))
