"""Turn a BL2 character save into a hybrid save with the Sanctuary Fire turn-in ready."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "third_party") not in sys.path:
    sys.path.insert(0, str(ROOT / "third_party"))

from engines.bl2_hybrid import inspect
from engines.registry import get_engine
from engines.willow_campaign import Campaign


def donor_status(source: Path) -> dict:
    data = inspect(source)
    fire = ((data["tables"][3].get("fire") if len(data["tables"]) >= 4 else None) or {})
    ready = len(data["tables"]) >= 4 and fire.get("status") == 3
    boost = 1 <= len(data["tables"]) <= 3 and data["completed"] <= 2
    ok = bool(boost or data.get("restore") or data.get("rearm") or ready)
    reason = ""
    if not ok:
        if not 1 <= len(data["tables"]) <= 3:
            reason = (
                f"{len(data['tables'])} mission tables, Fire status {fire.get('status')!s}. "
                "Need one to three mission tables, or an existing hybrid whose Fire turn-in can be readied."
            )
        else:
            reason = "This three-table character already has extra-mode counters that need inspection."
    return {
        "ok": ok,
        "reason": reason,
        "tables": len(data["tables"]),
        "completed": data["completed"],
        "restore": bool(data.get("restore")),
        "rearm": bool(data.get("rearm")),
        "fire_status": fire.get("status"),
    }


def make_hybrid(source: Path, destination: Path, name: str = "HYBRID", *, rename: bool = True) -> None:
    raw = source.read_bytes()
    data = inspect(source)
    engine = get_engine("bl2")
    destination.write_bytes(raw)
    fire = ((data["tables"][3].get("fire") if len(data["tables"]) >= 4 else None) or {})
    if 1 <= len(data["tables"]) <= 3 and data["completed"] <= 2:
        app = engine._app([str(destination), "-q"])
        model = Campaign(destination.read_bytes(), "bl2", app)
        destination.write_bytes(model.apply({"revision": model.revision, "bl2_hybrid": {"boost": True}}))
    elif data.get("restore") or data.get("rearm"):
        app = engine._app([str(destination), "-q"])
        model = Campaign(destination.read_bytes(), "bl2", app)
        destination.write_bytes(
            model.apply(
                {
                    "revision": model.revision,
                    "bl2_hybrid": {
                        "boost": True,
                        "restore": bool(data.get("restore")),
                        "rearm": bool(data.get("rearm")),
                    },
                }
            )
        )
    elif len(data["tables"]) >= 4 and fire.get("status") == 3:
        pass
    else:
        status = donor_status(source)
        raise SystemExit(status["reason"] or "Need a character with one to three mission tables, or an existing hybrid with the Fire turn-in.")
    if rename:
        renamed = engine.apply_simple(destination, {"set_name": name})
        if not renamed.ok:
            raise SystemExit(renamed.error or "Could not name the hybrid character")
    after = inspect(destination)
    ready = (after["tables"][3].get("fire") if len(after["tables"]) >= 4 else None) or {}
    if ready.get("status") != 3:
        raise SystemExit("Hybrid write did not leave the Fire turn-in ready")
    if destination.read_bytes()[:3] != b"WSG" and raw[:3] == b"WSG":
        raise SystemExit("Hybrid write changed the Xbox save format")


def main() -> None:
    if len(sys.argv) >= 3 and sys.argv[1] == "--check":
        print(json.dumps(donor_status(Path(sys.argv[2]))))
        return
    args = [arg for arg in sys.argv[1:] if arg != "--keep-name"]
    if len(args) < 2:
        raise SystemExit("Usage: make_bl2_hybrid_save.py SOURCE DEST [NAME] [--keep-name]")
    make_hybrid(Path(args[0]), Path(args[1]), args[2] if len(args) > 2 else "HYBRID", rename="--keep-name" not in sys.argv)


if __name__ == "__main__":
    main()
