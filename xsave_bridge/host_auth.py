"""Local-only helpers: loopback bind/client checks and OAuth link allowlist."""

from __future__ import annotations

from urllib.parse import urlsplit


def is_loopback_host(host: str) -> bool:
    h = (host or "").strip().lower().strip("[]")
    return h in {"127.0.0.1", "localhost", "::1", "0:0:0:0:0:0:0:1"}


def is_loopback_client(remote_addr: str | None) -> bool:
    if not remote_addr:
        return False
    addr = remote_addr.strip().lower().strip("[]")
    if addr.startswith("::ffff:"):
        addr = addr.split("::ffff:", 1)[1]
    return addr in {"127.0.0.1", "::1", "localhost"}


def sanitize_verification_uri(uri: str) -> str:
    """Only allow known Microsoft device-code verification hosts."""
    fallback = "https://www.microsoft.com/link"
    if not isinstance(uri, str) or not uri.strip():
        return fallback
    try:
        parsed = urlsplit(uri.strip())
    except ValueError:
        return fallback
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or parsed.username or parsed.password or parsed.port not in (None, 443):
        return fallback
    allowed = {
        "www.microsoft.com",
        "microsoft.com",
        "login.live.com",
        "login.microsoftonline.com",
        "account.live.com",
        "account.microsoft.com",
    }
    if host not in allowed:
        return fallback
    if host in {"www.microsoft.com", "microsoft.com"}:
        path = parsed.path.rstrip("/") or "/link"
        if path != "/link":
            return fallback
    return f"{parsed.scheme}://{host}{parsed.path or '/link'}" + (f"?{parsed.query}" if parsed.query else "")
