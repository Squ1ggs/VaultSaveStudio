"""Outbound URL allowlist and HTTP helpers for Connected Storage / blob uploads."""

from __future__ import annotations

import base64
import json
import re
from dataclasses import dataclass
from typing import Any, Mapping
from urllib.parse import urlsplit

import httpx

STORAGE_HOST = "titlestorage.xboxlive.com"
TITLEHUB_HOST = "titlehub.xboxlive.com"
PROFILE_HOST = "profile.xboxlive.com"
BLOB_SUFFIX = ".blob.core.windows.net"


class TransportError(RuntimeError):
    pass


def _refused(url: object) -> TransportError:
    host = ""
    path = ""
    if isinstance(url, str):
        parsed = urlsplit(url)
        host = parsed.hostname or ""
        path = parsed.path or ""
    detail = f"{host}{path}" if host or path else "invalid URL"
    return TransportError(f"Refused unexpected Xbox cloud address ({detail})")


def classify_url(url: str) -> str:
    """Return 'broker' or 'blob', or raise if the URL is not allowed."""
    if not isinstance(url, str) or any(c in url for c in "\\# \t\r\n"):
        raise _refused(url)
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    path = parsed.path or ""
    encoded_slash_ok = host == STORAGE_HOST and path.startswith("/connectedstorage/")
    if (
        parsed.scheme != "https"
        or "@" in parsed.netloc
        or parsed.port not in (None, 443)
        or not parsed.hostname
        or re.search(r"(?i)\.\.|//|%2e|%5c|%00", path)
        or (re.search(r"(?i)%2f", path) and not encoded_slash_ok)
    ):
        raise _refused(url)
    if host == STORAGE_HOST and path.startswith("/connectedstorage/"):
        return "broker"
    if host == TITLEHUB_HOST and "/titles/" in path:
        return "broker"
    if host == PROFILE_HOST and path.startswith("/users/"):
        return "broker"
    if host.endswith(BLOB_SUFFIX):
        account = host[: -len(BLOB_SUFFIX)]
        if re.fullmatch(r"[a-z0-9]{3,24}", account):
            return "blob"
    raise _refused(url)


@dataclass
class HttpResult:
    status_code: int
    headers: dict[str, str]
    content: bytes

    def json(self) -> Any:
        return json.loads(self.content)


class HttpTransport:
    """Direct httpx for device-code GETs; Xbox app broker for native sessions / mutations."""

    def __init__(self, client: httpx.Client, broker: Any | None = None) -> None:
        self.client = client
        self.broker = broker

    def request(
        self,
        method: str,
        url: str,
        *,
        headers: Mapping[str, str] | None = None,
        data: bytes | None = None,
        expected: tuple[int, ...] = (200,),
        use_broker: bool | None = None,
    ) -> HttpResult:
        route = classify_url(url)
        hdrs = {str(k): str(v) for k, v in (headers or {}).items()}
        method_u = method.upper()
        # Broker hosts: mutate always via broker; GETs only when forced (xbox_app session).
        force_broker = use_broker if use_broker is not None else (route == "broker" and method_u != "GET")
        broker_detail = ""

        if force_broker:
            if self.broker is None:
                raise TransportError(
                    "This action needs the Windows Xbox app. "
                    "Connect with Xbox app on Windows, then retry."
                )
            clean = {
                k: v
                for k, v in hdrs.items()
                if k.lower() not in {"authorization", "signature", "host", "content-length", "cookie"}
            }
            reply = self.broker.exchange(
                {
                    "command": "http",
                    "method": method_u,
                    "url": url,
                    "headers": clean,
                    "body_base64": base64.b64encode(data or b"").decode("ascii"),
                }
            )
            broker_detail = str(reply.get("diagnostic") or reply.get("native_error") or "")
            result = HttpResult(
                status_code=int(reply["status"]),
                headers={str(k).lower(): str(v) for k, v in (reply.get("headers") or {}).items()},
                content=base64.b64decode(reply.get("body_base64") or ""),
            )
        else:
            response = self.client.request(method_u, url, headers=hdrs, content=data)
            result = HttpResult(
                status_code=response.status_code,
                headers={k.lower(): v for k, v in response.headers.items()},
                content=response.content,
            )

        if result.status_code not in expected:
            preview = result.content[:300].decode("utf-8", errors="replace")
            extra = f" [{broker_detail}]" if broker_detail else ""
            raise TransportError(f"{method_u} {url} failed HTTP {result.status_code}: {preview}{extra}")
        return result
