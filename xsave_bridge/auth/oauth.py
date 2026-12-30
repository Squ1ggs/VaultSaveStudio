"""Microsoft Account OAuth 2.0 device-code flow (password never enters this process)."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

import httpx

from xsave_bridge.host_auth import sanitize_verification_uri

MSA_CONNECT_URL = "https://login.live.com/oauth20_connect.srf"
MSA_TOKEN_URL = "https://login.live.com/oauth20_token.srf"
DEFAULT_CLIENT_ID = "0000000048183522"
XBOX_LIVE_SCOPE = "service::user.auth.xboxlive.com::MBI_SSL"
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/133.0.0.0 Safari/537.36"
)


def redact_token(token: str | None) -> str:
    if not token:
        return "<empty>"
    return f"<redacted len={len(token)}>"


class OAuthError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        error_code: str | None = None,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.status_code = status_code


@dataclass(frozen=True)
class DeviceCodePrompt:
    user_code: str
    device_code: str
    verification_uri: str
    expires_in: int
    interval: int


@dataclass(frozen=True)
class MsaToken:
    access_token: str
    refresh_token: str | None
    expires_at: datetime
    scope: str
    user_id: str | None = None

    def is_expired(self, leeway_seconds: int = 120) -> bool:
        return datetime.now(timezone.utc) >= (self.expires_at - timedelta(seconds=leeway_seconds))

    def to_dict(self) -> dict[str, str | None]:
        return {
            "access_token": self.access_token,
            "refresh_token": self.refresh_token,
            "expires_at": self.expires_at.isoformat(),
            "scope": self.scope,
            "user_id": self.user_id,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MsaToken":
        expires_raw = data.get("expires_at")
        if not expires_raw:
            raise ValueError("Missing expires_at")
        expires_at = datetime.fromisoformat(str(expires_raw))
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        access = data.get("access_token")
        if not access:
            raise ValueError("Missing access_token")
        return cls(
            access_token=str(access),
            refresh_token=str(data["refresh_token"]) if data.get("refresh_token") else None,
            expires_at=expires_at,
            scope=str(data.get("scope") or XBOX_LIVE_SCOPE),
            user_id=str(data["user_id"]) if data.get("user_id") else None,
        )


def resolve_client_id(client_id: str | None = None) -> str:
    return client_id or os.environ.get("XBOX_CLIENT_ID") or DEFAULT_CLIENT_ID


def _safe_json(response: httpx.Response) -> dict[str, Any]:
    try:
        data = response.json()
        return data if isinstance(data, dict) else {}
    except ValueError:
        return {}


def request_device_code(
    client: httpx.Client,
    *,
    client_id: str | None = None,
    scope: str = XBOX_LIVE_SCOPE,
) -> DeviceCodePrompt:
    cid = resolve_client_id(client_id)
    response = client.post(
        MSA_CONNECT_URL,
        data={"client_id": cid, "scope": scope, "response_type": "device_code"},
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": DEFAULT_USER_AGENT,
        },
    )
    payload = _safe_json(response)
    if response.status_code != 200:
        err = payload.get("error") or f"HTTP {response.status_code}"
        desc = payload.get("error_description") or response.reason_phrase
        raise OAuthError(
            f"Device-code start failed ({err}): {desc}",
            error_code=payload.get("error"),
            status_code=response.status_code,
        )
    return DeviceCodePrompt(
        user_code=str(payload["user_code"]),
        device_code=str(payload["device_code"]),
        verification_uri=sanitize_verification_uri(
            str(payload.get("verification_uri") or "https://www.microsoft.com/link")
        ),
        expires_in=int(payload.get("expires_in", 900)),
        interval=max(1, int(payload.get("interval", 5))),
    )


def _parse_msa_token(payload: dict[str, Any]) -> MsaToken:
    expires_in = int(payload.get("expires_in", 3600))
    return MsaToken(
        access_token=str(payload["access_token"]),
        refresh_token=str(payload["refresh_token"]) if payload.get("refresh_token") else None,
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=expires_in),
        scope=str(payload.get("scope") or XBOX_LIVE_SCOPE),
        user_id=str(payload["user_id"]) if payload.get("user_id") else None,
    )


def poll_for_token(
    client: httpx.Client,
    prompt: DeviceCodePrompt,
    *,
    client_id: str | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
    monotonic_fn: Callable[[], float] = time.monotonic,
) -> MsaToken:
    cid = resolve_client_id(client_id)
    interval = prompt.interval
    deadline = monotonic_fn() + prompt.expires_in
    while True:
        if monotonic_fn() >= deadline:
            raise OAuthError("Device code expired before sign-in finished.", error_code="expired_token")
        sleep_fn(interval)
        response = client.post(
            MSA_TOKEN_URL,
            data={
                "client_id": cid,
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                "device_code": prompt.device_code,
            },
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "User-Agent": DEFAULT_USER_AGENT,
            },
        )
        payload = _safe_json(response)
        if response.status_code == 200:
            return _parse_msa_token(payload)
        error_code = payload.get("error")
        if error_code == "authorization_pending":
            continue
        if error_code == "slow_down":
            interval += 5
            continue
        if error_code in {"expired_token", "access_denied", "bad_verification_code", "declined"}:
            desc = payload.get("error_description") or error_code
            raise OAuthError(
                f"Microsoft sign-in failed ({error_code}): {desc}",
                error_code=str(error_code),
                status_code=response.status_code,
            )
        desc = payload.get("error_description") or response.reason_phrase
        raise OAuthError(
            f"Unexpected OAuth response ({response.status_code}, {error_code}): {desc}",
            error_code=str(error_code) if error_code else None,
            status_code=response.status_code,
        )


def refresh_access_token(
    client: httpx.Client,
    refresh_token: str,
    *,
    client_id: str | None = None,
    scope: str = XBOX_LIVE_SCOPE,
) -> MsaToken:
    cid = resolve_client_id(client_id)
    response = client.post(
        MSA_TOKEN_URL,
        data={
            "client_id": cid,
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "scope": scope,
        },
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": DEFAULT_USER_AGENT,
        },
    )
    payload = _safe_json(response)
    if response.status_code != 200:
        error_code = payload.get("error")
        desc = payload.get("error_description") or response.reason_phrase
        raise OAuthError(
            f"Token refresh failed ({error_code or response.status_code}): {desc}",
            error_code=str(error_code) if error_code else None,
            status_code=response.status_code,
        )
    token = _parse_msa_token(payload)
    if not token.refresh_token:
        return MsaToken(
            access_token=token.access_token,
            refresh_token=refresh_token,
            expires_at=token.expires_at,
            scope=token.scope,
            user_id=token.user_id,
        )
    return token
