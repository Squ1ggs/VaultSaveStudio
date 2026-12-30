"""Vault Save Studio entrypoint — web Studio shell (Tk fallback: editor_app_tk.py)."""
from __future__ import annotations

from host.app import main

if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["--self-check"]:
        import webview
        from host import api
        from work import make_bl2_hybrid_save, make_tps_hybrid_save
        from xsave_bridge.games.bl2 import workspace as bl2
        from xsave_bridge.games.tps import workspace as tps
        for game in ("bl1", "bl2", "tps", "aodk", "bl3", "ttwl", "bl4"):
            code, result = api.dispatch("POST", "/api/xbox/inspect", {"game": game}, {})
            if code != 200 or not result.get("guide"):
                raise SystemExit(2)
        from host import cloud_service
        from xsave_bridge.paths import broker_scripts_dir
        if not (broker_scripts_dir() / "storage_broker.ps1").is_file():
            raise SystemExit(4)
        if not (api.WEB_ROOT / "js/core/xbox.js").is_file():
            raise SystemExit(3)
    else:
        main()

