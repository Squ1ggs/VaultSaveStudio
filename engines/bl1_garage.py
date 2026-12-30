"""BL1 Garage probe — scan WSG bytes for vehicle-related asset paths.

Full garage edit needs a mapped section from a real BL1 save. Until then Studio
surfaces discovered vehicle-like strings and flags that a live sample is required
to lock the write path.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

_VEHICLE_RE = re.compile(
    rb"(?i)(?:gd_vehicle|vehicledefinition|vehicleinfo|out_runner|runner_vehicle)[a-z0-9_./]*"
)
_FALSE_POSITIVES = ("echo", "mission", "speech", "moxxi", "scooter", "racer", "monster")
_PRINTABLE = re.compile(rb"[\x20-\x7e]{6,120}")


def probe_garage(path: str | Path) -> dict[str, Any]:
    raw = Path(path).read_bytes()
    hits: list[dict[str, Any]] = []
    seen: set[str] = set()
    for match in _VEHICLE_RE.finditer(raw):
        # Expand to nearest printable window.
        start = max(0, match.start() - 8)
        end = min(len(raw), match.end() + 24)
        window = raw[start:end]
        printable = _PRINTABLE.findall(window)
        label = ""
        for chunk in printable:
            text = chunk.decode("ascii", errors="ignore")
            if any(token in text.lower() for token in ("vehicle", "runner", "monster", "technical", "outrunner", "racer")):
                label = text
                break
        if not label:
            label = match.group(0).decode("ascii", errors="ignore")
        key = label.casefold()
        if key in seen or any(token in key for token in _FALSE_POSITIVES):
            continue
        seen.add(key)
        hits.append({
            "id": label,
            "name": label.rsplit(".", 1)[-1],
            "offset": match.start(),
            "editable": False,
        })
        if len(hits) >= 40:
            break
    return {
        "ok": True,
        "vehicles": hits,
        "count": len(hits),
        "writable": False,
        "needsSample": len(hits) == 0,
        "notes": (
            "Found vehicle definition strings. Garage writes stay closed until those strings sit in a mapped inventory section."
            if hits else
            "Checked Borderlands 1 characters store Scooter and Moxxi ECHO text, not a garage inventory. Studio does not invent garage writes from those strings."
        ),
    }
