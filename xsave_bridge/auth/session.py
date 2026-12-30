"""Persistent local auth session (tokens stay on this machine)."""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Union

import httpx

from xsave_bridge.paths import session_path

from .oauth import DeviceCodePrompt, MsaToken, poll_for_token, refresh_access_token, request_device_code
from .signing import XboxRequestSigner
from .xbox import XboxToken, authenticate_device, authenticate_user, authorize_xsts

_LOCK = threading.Lock()

AuthMode = Literal["device_code", "xbox_app"]


@dataclass
class AuthSession:
    """Microsoft device-code + XSTS session (download without Xbox app)."""

    msa: MsaToken
    device: XboxToken
    user: XboxToken
    xsts: XboxToken
    signer_pem: str
    auth_mode: AuthMode = "device_code"

    @property
    def signer(self) -> XboxRequestSigner:
        return XboxRequestSigner.from_pem(self.signer_pem)

    @property
    def xuid(self) -> str:
        xuid = self.xsts.xuid
        if not xuid:
            raise ValueError("XSTS token has no XUID")
        return xuid

    @property
    def gamertag(self) -> str | None:
        return self.xsts.gamertag

    @property
    def uses_broker(self) -> bool:
        return False

    def public_profile(self) -> dict[str, Any]:
        return {
            "xuid": self.xuid,
            "gamertag": self.gamertag,
            "auth_mode": self.auth_mode,
            "msa_expires_at": self.msa.expires_at.isoformat(),
            "xsts_expires_at": self.xsts.not_after.isoformat(),
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "auth_mode": "device_code",
            "msa": self.msa.to_dict(),
            "device": self.device.to_dict(),
            "user": self.user.to_dict(),
            "xsts": self.xsts.to_dict(),
            "signer_pem": self.signer_pem,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AuthSession":
        return cls(
            msa=MsaToken.from_dict(data["msa"]),
            device=XboxToken.from_dict(data["device"]),
            user=XboxToken.from_dict(data["user"]),
            xsts=XboxToken.from_dict(data["xsts"]),
            signer_pem=str(data["signer_pem"]),
            auth_mode="device_code",
        )


@dataclass
class XboxAppSession:
    """Native Windows Xbox app session — cloud calls go through the package broker."""

    xuid: str
    gamertag: str | None = None
    auth_mode: AuthMode = "xbox_app"

    @property
    def uses_broker(self) -> bool:
        return True

    @property
    def signer(self) -> XboxRequestSigner | None:
        return None

    @property
    def xsts(self) -> XboxToken | None:
        return None

    def public_profile(self) -> dict[str, Any]:
        return {
            "xuid": self.xuid,
            "gamertag": self.gamertag,
            "auth_mode": self.auth_mode,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "auth_mode": "xbox_app",
            "mode": "xbox_app",
            "xuid": self.xuid,
            "gamertag": self.gamertag,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "XboxAppSession":
        xuid = str(data.get("xuid") or "")
        if not xuid:
            raise ValueError("Xbox app session missing xuid")
        gamertag = data.get("gamertag")
        return cls(xuid=xuid, gamertag=str(gamertag) if gamertag else None)


BridgeSession = Union[AuthSession, XboxAppSession]


def save_session(session: BridgeSession, path: Path | None = None) -> Path:
    target = path or session_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(session.to_dict(), indent=2), encoding="utf-8")
    tmp.replace(target)
    return target


def load_session(path: Path | None = None) -> BridgeSession | None:
    target = path or session_path()
    if not target.is_file():
        return None
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        mode = str(data.get("auth_mode") or data.get("mode") or "").lower()
        if mode == "xbox_app":
            return XboxAppSession.from_dict(data)
        if "msa" in data and "xsts" in data:
            return AuthSession.from_dict(data)
        return None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def clear_session(path: Path | None = None) -> None:
    target = path or session_path()
    try:
        target.unlink(missing_ok=True)
    except OSError as exc:
        raise RuntimeError("Could not clear the saved Xbox session. Close other Bridge windows and retry.") from exc


def _exchange_msa(client: httpx.Client, msa: MsaToken, signer: XboxRequestSigner) -> AuthSession:
    device = authenticate_device(client, signer)
    user = authenticate_user(client, msa.access_token, signer=signer)
    xsts = authorize_xsts(client, user.token, device_token=device.token, signer=signer)
    return AuthSession(
        msa=msa,
        device=device,
        user=user,
        xsts=xsts,
        signer_pem=signer.to_pem(),
    )


def ensure_session(
    client: httpx.Client | None = None,
    *,
    path: Path | None = None,
) -> BridgeSession:
    """Load a cached session or refresh device-code session as needed."""
    owns_client = client is None
    http = client or httpx.Client(timeout=60.0, follow_redirects=True)
    try:
        with _LOCK:
            existing = load_session(path)
            if isinstance(existing, XboxAppSession):
                return existing
            if isinstance(existing, AuthSession) and not existing.xsts.is_expired() and not existing.msa.is_expired():
                return existing
            if isinstance(existing, AuthSession) and existing.msa.refresh_token:
                try:
                    if existing.msa.is_expired():
                        msa = refresh_access_token(http, existing.msa.refresh_token)
                    else:
                        msa = existing.msa
                    signer = XboxRequestSigner.from_pem(existing.signer_pem)
                    session = _exchange_msa(http, msa, signer)
                    save_session(session, path)
                    return session
                except Exception:
                    clear_session(path)
            raise RuntimeError("Not signed in. Connect with the Xbox app (Windows) or device code.")
    finally:
        if owns_client:
            http.close()


def start_device_login(client: httpx.Client | None = None) -> DeviceCodePrompt:
    owns_client = client is None
    http = client or httpx.Client(timeout=60.0, follow_redirects=True)
    try:
        return request_device_code(http)
    finally:
        if owns_client:
            http.close()


def finish_device_login(
    prompt: DeviceCodePrompt,
    client: httpx.Client | None = None,
    *,
    path: Path | None = None,
) -> AuthSession:
    owns_client = client is None
    http = client or httpx.Client(timeout=60.0, follow_redirects=True)
    try:
        msa = poll_for_token(http, prompt)
        signer = XboxRequestSigner()
        session = _exchange_msa(http, msa, signer)
        save_session(session, path)
        return session
    finally:
        if owns_client:
            http.close()


def finish_xbox_app_login(
    *,
    xuid: str,
    gamertag: str | None = None,
    path: Path | None = None,
) -> XboxAppSession:
    session = XboxAppSession(xuid=str(xuid), gamertag=gamertag)
    save_session(session, path)
    return session
