"""Title Hub discovery for games with Connected Storage identifiers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence

import httpx

from xsave_bridge.auth.xbox import XboxToken

from .transport import HttpTransport, TransportError

TITLEHUB_URL = (
    "https://titlehub.xboxlive.com/users/xuid({xuid})/titles/titlehistory/"
    "decoration/scid,image,detail"
)


class TitleHubError(RuntimeError):
    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class TitleEntry:
    title_id: str
    name: str
    service_config_id: str | None
    pfn: str | None
    devices: tuple[str, ...]
    title_type: str | None
    last_time_played: str | None
    raw: dict[str, Any]

    @property
    def has_cloud_ids(self) -> bool:
        return bool(self.service_config_id and self.pfn)

    def to_public(self) -> dict[str, Any]:
        return {
            "title_id": self.title_id,
            "name": self.name,
            "scid": self.service_config_id,
            "pfn": self.pfn,
            "devices": list(self.devices),
            "title_type": self.title_type,
            "last_time_played": self.last_time_played,
            "has_cloud_ids": self.has_cloud_ids,
        }

    @classmethod
    def from_api(cls, item: dict[str, Any]) -> "TitleEntry":
        devices = tuple(str(d) for d in (item.get("devices") or []) if d is not None)
        history = item.get("titleHistory")
        last_played = history.get("lastTimePlayed") if isinstance(history, dict) else None
        scid = item.get("serviceConfigId")
        pfn = item.get("pfn")
        return cls(
            title_id=str(item.get("titleId") or ""),
            name=str(item.get("name") or ""),
            service_config_id=str(scid) if scid else None,
            pfn=str(pfn) if pfn else None,
            devices=devices,
            title_type=str(item.get("type")) if item.get("type") else None,
            last_time_played=str(last_played) if last_played else None,
            raw=dict(item),
        )


def fetch_title_history(
    client: httpx.Client,
    *,
    xuid: str,
    xsts_token: XboxToken | None = None,
    broker: Any | None = None,
) -> list[TitleEntry]:
    """Fetch Title Hub history via device-code XSTS or the Xbox app broker."""
    url = TITLEHUB_URL.format(xuid=xuid)
    headers = {
        "x-xbl-contract-version": "2",
        "Accept": "application/json",
        "Accept-Language": "en-US",
    }

    if broker is not None:
        transport = HttpTransport(client, broker=broker)
        try:
            result = transport.request(
                "GET",
                url,
                headers=headers,
                expected=(200,),
                use_broker=True,
            )
        except TransportError as exc:
            raise TitleHubError(str(exc)) from exc
        payload = result.json()
    else:
        if xsts_token is None:
            raise TitleHubError("Title Hub requires Xbox app broker or an XSTS token")
        response = client.get(
            url,
            headers={
                **headers,
                "Authorization": xsts_token.authorization_header(),
            },
        )
        if response.status_code != 200:
            raise TitleHubError(
                f"Title Hub failed HTTP {response.status_code}",
                status_code=response.status_code,
            )
        payload = response.json()

    raw_titles = payload.get("titles") if isinstance(payload, dict) else None
    if not isinstance(raw_titles, list):
        raise TitleHubError("Title Hub payload missing titles list", status_code=200)
    return [TitleEntry.from_api(item) for item in raw_titles if isinstance(item, dict)]


def filter_titles(titles: Sequence[TitleEntry], query: str = "") -> list[TitleEntry]:
    terms = [t.strip().lower() for t in query.split() if t.strip()]
    cloud_ready = [t for t in titles if t.has_cloud_ids]
    if not terms:
        return cloud_ready
    matches: list[TitleEntry] = []
    for entry in cloud_ready:
        hay = " ".join(
            part.lower()
            for part in (entry.name, entry.pfn or "", entry.service_config_id or "", entry.title_id)
        )
        if all(term in hay for term in terms):
            matches.append(entry)
    return matches
