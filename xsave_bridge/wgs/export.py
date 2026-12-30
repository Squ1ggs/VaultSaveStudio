"""Offline Windows Gaming Services (WGS) exporter from preserved raw atoms."""

from __future__ import annotations

import json
import re
import struct
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from xsave_bridge.util import atomic_write_bytes

WGS_INDEX_VERSION = 14
WGS_CONTAINER_VERSION = 4
WGS_CONTAINER_NUMBER = 1
WGS_INDEX_FLAGS = 3
WGS_CONTAINER_SYNC_FLAGS = 1
WGS_DEFAULT_QUOTA_BYTES = 0x40000000
WGS_ATOM_NAME_CHARS = 64
_FILETIME_EPOCH = datetime(1601, 1, 1, tzinfo=timezone.utc)
_WGS_UUID_NAMESPACE = uuid.UUID("7f3b5f8e-3c46-4b3a-9d60-6a98a0ef9b2d")
_ISO_RE = re.compile(
    r"^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2}):(\d{2})"
    r"(?:\.(\d+))?"
    r"(?:Z|([+-])(\d{2}):?(\d{2}))?$"
)


@dataclass(frozen=True)
class WgsExportReport:
    user_wgs_dir: Path
    containers_index_path: Path
    container_count: int
    atom_count: int


def export_wgs_from_raw(title_dir: Path) -> WgsExportReport:
    title_root = title_dir.resolve()
    manifest = json.loads((title_root / "export_manifest.json").read_text(encoding="utf-8"))
    xuid = str(manifest.get("xuid") or "")
    scid = str(manifest.get("scid") or "")
    pfn = str(manifest.get("pfn") or "")
    now_ft = _iso_to_filetime(
        str(manifest.get("exported_at_utc") or ""),
        fallback=int((datetime.now(timezone.utc) - _FILETIME_EPOCH).total_seconds() * 10_000_000),
    )

    user_wgs_dir = title_root / "wgs" / f"{_xuid_hex16(xuid)}_{_scid_hex32(scid)}"
    user_wgs_dir.mkdir(parents=True, exist_ok=True)

    entries: list[bytes] = []
    total_atoms = 0
    latest_ft = 0

    for blob in manifest.get("blobs") or []:
        raw_name = str(blob.get("file_name") or "")
        container_name = raw_name[: -len(",savedgame")] if raw_name.lower().endswith(",savedgame") else raw_name
        display_name = str(blob.get("display_name") or container_name)
        etag = str(blob.get("etag") or "")
        container_uuid = uuid.uuid5(_WGS_UUID_NAMESPACE, f"container:{scid}:{container_name}")
        container_dir = user_wgs_dir / container_uuid.hex.upper()
        container_dir.mkdir(parents=True, exist_ok=True)

        atoms = blob.get("atoms") or []
        chunks = [struct.pack("<II", WGS_CONTAINER_VERSION, len(atoms))]
        container_size = 0
        for atom in atoms:
            atom_name = str(atom.get("atom_name") or "atom")
            atom_id = str(atom.get("atom_id") or "")
            raw_rel = str(atom.get("raw_relative_path") or "")
            raw_path = (title_root / raw_rel).resolve()
            raw_path.relative_to(title_root)
            data = raw_path.read_bytes()
            container_size += len(data)
            total_atoms += 1
            atom_uuid = _atom_uuid(atom_id, scid=scid, container_name=container_name, atom_name=atom_name)
            atomic_write_bytes(container_dir / atom_uuid.hex.upper(), data)
            chunks.append(_pack_fixed_utf16(atom_name))
            chunks.append(atom_uuid.bytes_le)
            chunks.append(atom_uuid.bytes_le)

        atomic_write_bytes(container_dir / f"container.{WGS_CONTAINER_NUMBER}", b"".join(chunks))
        modified_ft = _iso_to_filetime(
            str(blob.get("client_file_time") or ""),
            fallback=now_ft,
        )
        latest_ft = max(latest_ft, modified_ft)
        entry_size = container_size or int(blob.get("reported_size") or 0)
        entries.append(
            b"".join(
                [
                    _pack_utf16_str(container_name),
                    _pack_utf16_str(display_name),
                    _pack_utf16_str(etag),
                    struct.pack("<BI", WGS_CONTAINER_NUMBER, WGS_CONTAINER_SYNC_FLAGS),
                    container_uuid.bytes_le,
                    struct.pack("<QQQ", modified_ft, 0, entry_size),
                ]
            )
        )

    store_pkg = f"{pfn}!Game" if pfn else ""
    store_id = str(uuid.uuid5(_WGS_UUID_NAMESPACE, f"store:{xuid}:{scid}"))
    index = b"".join(
        [
            struct.pack("<II", WGS_INDEX_VERSION, len(entries)),
            _pack_utf16_str(""),
            _pack_utf16_str(store_pkg),
            struct.pack("<QI", latest_ft or now_ft, WGS_INDEX_FLAGS),
            _pack_utf16_str(store_id),
            struct.pack("<Q", WGS_DEFAULT_QUOTA_BYTES),
        ]
    ) + b"".join(entries)

    index_path = user_wgs_dir / "containers.index"
    atomic_write_bytes(index_path, index)
    return WgsExportReport(
        user_wgs_dir=user_wgs_dir,
        containers_index_path=index_path,
        container_count=len(entries),
        atom_count=total_atoms,
    )


def _pack_utf16_str(value: str) -> bytes:
    encoded = value.encode("utf-16le")
    return struct.pack("<I", len(encoded) // 2) + encoded


def _pack_fixed_utf16(value: str, num_chars: int = WGS_ATOM_NAME_CHARS) -> bytes:
    target = num_chars * 2
    encoded = value.encode("utf-16le")
    trimmed = value
    while len(encoded) > target:
        trimmed = trimmed[:-1]
        encoded = trimmed.encode("utf-16le")
    return encoded.ljust(target, b"\x00")


def _xuid_hex16(xuid: str) -> str:
    raw = (xuid or "").strip()
    try:
        return f"{int(raw, 10):016X}"
    except ValueError:
        try:
            return f"{int(raw, 16):016X}"
        except ValueError:
            return "0" * 16


def _scid_hex32(scid: str) -> str:
    cleaned = re.sub(r"[^0-9A-Fa-f]", "", scid or "").upper()
    return (cleaned or "0").zfill(32)[:32]


def _iso_to_filetime(raw: str, *, fallback: int = 0) -> int:
    match = _ISO_RE.match((raw or "").strip())
    if not match:
        return fallback
    year, month, day, hour, minute, second = (int(match.group(i)) for i in range(1, 7))
    frac = match.group(7) or ""
    sign, tz_h, tz_m = match.group(8), match.group(9), match.group(10)
    if sign is not None:
        minutes = int(tz_h) * 60 + int(tz_m)
        if sign == "-":
            minutes = -minutes
        tz = timezone(timedelta(minutes=minutes))
    else:
        tz = timezone.utc
    try:
        dt = datetime(year, month, day, hour, minute, second, tzinfo=tz).astimezone(timezone.utc)
    except ValueError:
        return fallback
    delta = dt - _FILETIME_EPOCH
    whole = delta.days * 86400 + delta.seconds
    if whole < 0:
        return fallback
    ticks = int((frac + "0000000")[:7])
    return whole * 10_000_000 + ticks


def _atom_uuid(atom_id: str, *, scid: str, container_name: str, atom_name: str) -> uuid.UUID:
    raw = atom_id.split(",", maxsplit=1)[0].strip()
    try:
        return uuid.UUID(raw)
    except ValueError:
        return uuid.uuid5(_WGS_UUID_NAMESPACE, f"atom:{scid}:{container_name}:{atom_name}:{atom_id}")
