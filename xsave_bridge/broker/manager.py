"""Process-wide Xbox app broker lifecycle (discovery + per-title SCID)."""

from __future__ import annotations

import threading
from typing import Any

from .windows import BrokerError, WindowsBroker, broker_supported

# Zero GUID — discovery / sign-in mode (Title Hub + profile only).
DISCOVERY_SCID = "00000000-0000-0000-0000-000000000000"

_LOCK = threading.Lock()
_GENERATION = 0
_ACTIVE: WindowsBroker | None = None
_ACTIVE_SCID: str | None = None


def active_broker() -> WindowsBroker | None:
    with _LOCK:
        return _ACTIVE


def active_scid() -> str | None:
    with _LOCK:
        return _ACTIVE_SCID


def close_broker(*, expected: WindowsBroker | None = None) -> None:
    global _ACTIVE, _ACTIVE_SCID, _GENERATION
    with _LOCK:
        if expected is not None and _ACTIVE is not expected:
            return
        _GENERATION += 1
        old = _ACTIVE
        _ACTIVE = None
        _ACTIVE_SCID = None
    if old is not None:
        try:
            old.close()
        except Exception:
            pass


def ensure_broker(
    scid: str,
    *,
    xuid: str | None = None,
    pfn: str | None = None,
    title_id: str | None = None,
    metadata: dict[str, Any] | None = None,
    on_progress: Any | None = None,
) -> WindowsBroker:
    """Return a live broker bound to ``scid``, restarting when the SCID changes."""
    global _ACTIVE, _ACTIVE_SCID
    if not broker_supported():
        raise BrokerError("Windows Xbox app broker is only available on Windows")

    cleaned = (scid or DISCOVERY_SCID).strip().lower()
    with _LOCK:
        generation = _GENERATION
        if (
            _ACTIVE is not None
            and _ACTIVE_SCID == cleaned
            and (not xuid or str(_ACTIVE.xuid) == str(xuid))
            and not _ACTIVE.closed
            and getattr(_ACTIVE, "alive", True)
        ):
            return _ACTIVE
        old = _ACTIVE
        _ACTIVE = None
        _ACTIVE_SCID = None

    # Close previous broker outside the lock — quit + pipe I/O can take seconds.
    if old is not None:
        try:
            old.close()
        except Exception:
            pass

    meta: dict[str, Any] = {"scid": cleaned}
    if xuid:
        meta["xuid"] = str(xuid)
    if pfn:
        meta["pfn"] = str(pfn)
    if title_id:
        meta["title_id"] = str(title_id)
    if metadata:
        meta.update(metadata)

    broker = WindowsBroker.start(metadata=meta, on_progress=on_progress)
    with _LOCK:
        if generation != _GENERATION or (xuid and str(broker.xuid) != str(xuid)):
            broker.close()
            raise BrokerError("Xbox account changed. Connect again with the current Xbox app account.")
        # Another thread may have won a race; prefer the newest live broker.
        if (
            _ACTIVE is not None
            and _ACTIVE_SCID == cleaned
            and (not xuid or str(_ACTIVE.xuid) == str(xuid))
            and not _ACTIVE.closed
            and getattr(_ACTIVE, "alive", True)
        ):
            try:
                broker.close()
            except Exception:
                pass
            return _ACTIVE
        if _ACTIVE is not None:
            try:
                _ACTIVE.close()
            except Exception:
                pass
        _ACTIVE = broker
        _ACTIVE_SCID = cleaned
        return broker


def start_discovery_broker(
    *,
    xuid: str | None = None,
    on_progress: Any | None = None,
) -> WindowsBroker:
    """Launch discovery-mode broker and return it (stores XUID/gamertag on ready)."""
    return ensure_broker(DISCOVERY_SCID, xuid=xuid, on_progress=on_progress)
