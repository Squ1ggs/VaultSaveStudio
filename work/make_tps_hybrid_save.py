"""Turn a TPS character save into a hybrid save with Torgue-o! Torgue-o! ready."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "third_party") not in sys.path:
    sys.path.insert(0, str(ROOT / "third_party"))

from engines.registry import get_engine
from engines.tps_hybrid import inspect
from engines.willow_campaign import Campaign


def make_hybrid(source: Path, destination: Path, name: str = "HYBRID", *, rename: bool = True) -> None:
    raw = source.read_bytes()
    data = inspect(source)
    engine = get_engine("tps")
    destination.write_bytes(raw)
    extra = data["tables"][3] if len(data["tables"]) >= 4 else {}
    toro = extra.get("toro") or {}
    if 1 <= len(data["tables"]) <= 3:
        app = engine._app([str(destination), "-q"])
        model = Campaign(destination.read_bytes(), "tps", app)
        destination.write_bytes(model.apply({"revision": model.revision, "tps_hybrid": {"boost": True}}))
    elif data.get("restore") or data.get("rearm"):
        app = engine._app([str(destination), "-q"])
        model = Campaign(destination.read_bytes(), "tps", app)
        destination.write_bytes(
            model.apply(
                {
                    "revision": model.revision,
                    "tps_hybrid": {"boost": True, "restore": bool(data.get("restore")), "rearm": bool(data.get("rearm"))},
                }
            )
        )
    elif len(data["tables"]) >= 4 and toro.get("status") == 3:
        pass
    else:
        raise SystemExit(
            "Need a character with one to three mission tables, or an existing hybrid with Torgue-o! Torgue-o!."
        )
    if rename:
        renamed = engine.apply_simple(destination, {"set_name": name})
        if not renamed.ok:
            raise SystemExit(renamed.error or "Could not name the hybrid character")
    after = inspect(destination)
    ready = (after["tables"][3].get("toro") if len(after["tables"]) >= 4 else None) or {}
    if ready.get("status") != 3:
        raise SystemExit("Hybrid write did not leave Torgue-o! Torgue-o! ready")
    if destination.read_bytes()[:3] != b"WSG" and raw[:3] == b"WSG":
        raise SystemExit("Hybrid write changed the Xbox save format")


def main() -> None:
    args = [arg for arg in sys.argv[1:] if arg != "--keep-name"]
    if len(args) < 2:
        raise SystemExit("Usage: make_tps_hybrid_save.py SOURCE DEST [NAME] [--keep-name]")
    make_hybrid(Path(args[0]), Path(args[1]), args[2] if len(args) > 2 else "HYBRID", rename="--keep-name" not in sys.argv)


if __name__ == "__main__":
    main()
