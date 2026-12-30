"""Vault Save Studio — pywebview host entrypoint."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
    meipass = Path(sys._MEIPASS)
    sys.path.insert(0, str(meipass))
    sys.path.insert(0, str(meipass / "third_party"))
    # frozen web assets live next to unpack or beside exe
    web_candidates = [meipass / "web", Path(sys.executable).resolve().parent / "web"]
else:
    web_candidates = [ROOT / "web"]

from config import APP_NAME, APP_VERSION, EXPORTS, BACKUPS
from host.api import start_server, WEB_ROOT


def _resolve_web_root() -> Path:
    for c in web_candidates:
        if (c / "index.html").is_file():
            return c
    return WEB_ROOT


def main() -> None:
    import host.api as api_mod

    web = _resolve_web_root()
    api_mod.WEB_ROOT = web
    EXPORTS.mkdir(parents=True, exist_ok=True)
    BACKUPS.mkdir(parents=True, exist_ok=True)

    httpd, base = start_server(0)
    url = f"{base}/"

    try:
        import webview
    except ImportError as e:
        raise SystemExit(
            "pywebview is required. Install with: pip install pywebview\n" + str(e)
        ) from e

    window = webview.create_window(
        f"{APP_NAME} {APP_VERSION}",
        url=url,
        width=1400,
        height=900,
        min_size=(1100, 700),
        background_color="#050910",
        text_select=True,
    )
    icon = next((path for path in (ROOT / "assets" / "vault-save-studio.ico", web / "favicon.ico") if path.is_file()), None)
    try:
        webview.start(debug=False, icon=str(icon) if icon else None)
    finally:
        httpd.shutdown()
        from xsave_bridge.broker.manager import close_broker
        close_broker()


if __name__ == "__main__":
    main()

