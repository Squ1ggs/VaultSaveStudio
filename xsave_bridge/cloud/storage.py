"""Connected Storage list / download / upload helpers."""

from __future__ import annotations

import base64
import json
import re
import struct
import uuid
from dataclasses import dataclass
from typing import Any, Callable
from urllib.parse import quote, urlencode, urlsplit, urlunsplit

from xsave_bridge.auth.session import AuthSession, BridgeSession, XboxAppSession
from xsave_bridge.auth.signing import XboxRequestSigner
from xsave_bridge.auth.xbox import XboxToken

from .transport import HttpTransport, TransportError, classify_url

BASE = "https://titlestorage.xboxlive.com"
CONTRACT = "107"


@dataclass(frozen=True)
class BlobMeta:
    file_name: str
    display_name: str | None
    size: int | None
    client_file_time: str | None
    etag: str | None
    raw: dict[str, Any]

    @classmethod
    def from_api(cls, item: dict[str, Any]) -> "BlobMeta":
        size_raw = item.get("size")
        size = int(size_raw) if isinstance(size_raw, (int, float)) else None
        return cls(
            file_name=str(item.get("fileName") or ""),
            display_name=str(item["displayName"]) if item.get("displayName") is not None else None,
            size=size,
            client_file_time=str(item["clientFileTime"]) if item.get("clientFileTime") is not None else None,
            etag=str(item["etag"]) if item.get("etag") is not None else None,
            raw=dict(item),
        )


def _headers(
    *,
    url: str,
    xsts: XboxToken | None,
    pfn: str | None,
    signer: XboxRequestSigner | None,
    method: str,
    body: bytes,
    extra: dict[str, str] | None = None,
    broker_mode: bool = False,
) -> dict[str, str]:
    headers = {
        "x-xbl-contract-version": CONTRACT,
        "Accept": "application/json, */*",
        "Accept-Language": "en-US",
        "Accept-Encoding": "identity",
        "MS-CV": base64.b64encode(uuid.uuid4().bytes).decode().rstrip("=") + ".0",
    }
    if pfn:
        headers["x-xbl-pfn"] = pfn
    if body:
        headers["Content-Type"] = "application/json"
    if not broker_mode:
        if xsts is None:
            raise TransportError("Device-code session required for direct Connected Storage calls")
        auth = xsts.authorization_header()
        headers["Authorization"] = auth
        if signer is not None:
            headers["Signature"] = signer.sign_request(
                method=method,
                url=url,
                body=body,
                authorization=auth,
            )
    if extra:
        headers.update(extra)
    return headers


class ConnectedStorage:
    def __init__(
        self,
        transport: HttpTransport,
        session: BridgeSession,
        *,
        scid: str,
        pfn: str,
        title_id: str | None = None,
    ) -> None:
        cleaned = re.sub(r"[^0-9A-Fa-f]", "", scid or "")
        if len(cleaned) < 8:
            raise TransportError("Invalid SCID")
        self.transport = transport
        self.session = session
        self.scid = scid
        self.pfn = pfn
        self.title_id = title_id
        self.root = f"{BASE}/connectedstorage/users/xuid({session.xuid})/scids/{scid}"
        self.broker_mode = bool(getattr(session, "uses_broker", False)) or isinstance(
            session, XboxAppSession
        )
        self.lock_ext: str | None = None

    def _call(
        self,
        method: str,
        suffix: str = "",
        *,
        body: dict[str, Any] | None = None,
        expected: tuple[int, ...] = (200,),
        extra: dict[str, str] | None = None,
        use_broker: bool | None = None,
    ):
        url = self.root + suffix
        payload = json.dumps(body, separators=(",", ":")).encode() if body is not None else None
        via_broker = self.broker_mode if use_broker is None else use_broker
        if self.broker_mode:
            via_broker = True
        headers_extra = dict(extra or {})
        if self.lock_ext:
            headers_extra.setdefault("x-xbl-lock-ext", self.lock_ext)
            headers_extra.setdefault("x-xbl-lock-ver", "1")
        xsts = self.session.xsts if isinstance(self.session, AuthSession) else None
        signer = self.session.signer if isinstance(self.session, AuthSession) else None
        headers = _headers(
            url=url,
            xsts=xsts,
            pfn=self.pfn,
            signer=signer,
            method=method,
            body=payload or b"",
            extra=headers_extra,
            broker_mode=via_broker,
        )
        return self.transport.request(
            method,
            url,
            headers=headers,
            data=payload,
            expected=expected,
            use_broker=via_broker,
        )

    def list_containers(self) -> list[BlobMeta]:
        containers: list[BlobMeta] = []
        seen_tokens: set[str] = set()
        token: str | None = None
        for _ in range(500):
            query = {"maxItems": "100"}
            if token:
                query["continuationToken"] = token
            try:
                result = self._call("GET", "?" + urlencode(query))
            except TransportError as exc:
                message = str(exc)
                if (
                    not containers
                    and "HTTP 404" in message
                    and ("2005" in message or "requested data was not found" in message.lower())
                ):
                    return []
                raise
            payload = result.json()
            batch = payload.get("blobs") if isinstance(payload, dict) else None
            if not isinstance(batch, list):
                raise TransportError("Container list missing blobs")
            for item in batch:
                if isinstance(item, dict):
                    containers.append(BlobMeta.from_api(item))
            paging = payload.get("pagingInfo") if isinstance(payload, dict) else None
            token = paging.get("continuationToken") if isinstance(paging, dict) else None
            if not token:
                return containers
            if token in seen_tokens:
                raise TransportError("Repeated continuation token")
            seen_tokens.add(str(token))
        raise TransportError("Too many container pages")

    def get_manifest(self, file_name: str) -> dict[str, Any]:
        result = self._call("GET", "/" + quote(file_name, safe=",._-"))
        payload = result.json()
        if not isinstance(payload, dict):
            raise TransportError("Manifest is not JSON object")
        return payload

    def download_atom(self, atom_id: str) -> bytes:
        identifier = atom_id if "," in atom_id else f"{atom_id},binary"
        result = self._call("GET", "/" + quote(identifier, safe=",._-"))
        return result.content

    def acquire_lock(self) -> dict[str, Any]:
        """Take the Connected Storage write lock for this SCID."""
        self.lock_ext = base64.b64encode(uuid.uuid4().bytes).decode()
        try:
            result = self._call(
                "PUT",
                "/lock?" + urlencode({"friendlyName": "XSave Bridge"}),
                expected=(200, 201),
                extra={"x-xbl-lock-ver": "1"},
                use_broker=True,
            )
        except TransportError as exc:
            self.lock_ext = None
            message = str(exc)
            if "2019" in message or "locked by another" in message.lower():
                raise TransportError(
                    "Xbox cloud is locked by another device. Close the game on Xbox/PC, "
                    "remove Quick Resume, then upload again."
                ) from exc
            raise
        payload = result.json() if result.content else {}
        return payload if isinstance(payload, dict) else {}

    def release_lock(self, *, uploaded: bool = False) -> None:
        if not self.lock_ext:
            return
        try:
            self._call(
                "DELETE",
                "/lock?" + urlencode({"newSavesUploaded": str(bool(uploaded)).lower()}),
                expected=(200, 204),
                use_broker=True,
            )
        finally:
            self.lock_ext = None

    def get_blob_uri(self, atom: str, size: int) -> str:
        result = self._call(
            "POST",
            f"/atoms/{atom}",
            body={"size": size},
            expected=(200, 201),
            use_broker=True,
        )
        payload = result.json()
        uri = payload.get("blobUri") or payload.get("BlobUri")
        if not uri or classify_url(str(uri)) != "blob":
            raise TransportError("GetBlobUri returned an untrusted upload URL")
        return str(uri)

    def upload_atom_bytes(
        self,
        atom: str,
        data: bytes,
        progress: Callable[[str], None] | None = None,
        *,
        block_size: int = 4 * 1024 * 1024,
    ) -> None:
        note = progress or (lambda _s: None)
        uri = self.get_blob_uri(atom, len(data))
        note("GetBlobUri")
        parsed = urlsplit(uri)
        base_query = parsed.query
        block_ids: list[str] = []
        for index, offset in enumerate(range(0, max(len(data), 1), block_size)):
            chunk = data[offset : offset + block_size]
            if not data and index > 0:
                break
            block_id = base64.b64encode(struct.pack("<I", index)).decode()
            block_ids.append(block_id)
            query = base_query + ("&" if base_query else "") + urlencode({"comp": "block", "blockid": block_id})
            block_url = urlunsplit((parsed.scheme, parsed.netloc, parsed.path, query, ""))
            self.transport.request(
                "PUT",
                block_url,
                headers={
                    "Content-Type": "application/octet-stream",
                    "x-ms-blob-type": "BlockBlob",
                },
                data=chunk if data else b"",
                expected=(200, 201),
                use_broker=False,
            )
            note(f"UploadBlocks:{index}")
            if not data:
                break
        self._call(
            "POST",
            f"/atoms/{atom}?commit=true",
            body={"blockIds": block_ids, "size": len(data)},
            expected=(200, 201, 204),
            use_broker=True,
        )
        note("CommitAtom")

    def update_saved_game(
        self,
        container_file_name: str,
        atoms: dict[str, str],
        *,
        etag: str | None,
        display_name: str | None = None,
    ):
        name = container_file_name
        if name.lower().endswith(",savedgame"):
            name = name[: -len(",savedgame")]
        query_fields = {"clientFileTime": _utc_now_iso()}
        # Willow/BL2 containers ship with no displayName. Inventing one from the
        # path makes the game fail cloud sync. Keep a real title-supplied name.
        kept_name = (display_name or "").strip()
        if kept_name and kept_name != name:
            query_fields["displayName"] = kept_name
        query = urlencode(query_fields)
        wire = {
            "atoms": [{"name": n, "atom": a.split(",")[0].upper()} for n, a in atoms.items()],
        }
        extra = {"If-Match": etag} if etag else None
        return self._call(
            "PUT",
            "/savedgames/" + quote(name, safe="") + "?" + query,
            body=wire,
            expected=(200, 201, 204),
            extra=extra,
            use_broker=True,
        )


def atoms_from_manifest(manifest: dict[str, Any]) -> dict[str, str]:
    raw = manifest.get("atoms") or manifest.get("Atoms")
    if isinstance(raw, dict):
        return {str(k): str(v) for k, v in raw.items()}
    if isinstance(raw, list):
        out: dict[str, str] = {}
        for item in raw:
            if not isinstance(item, dict):
                continue
            name = item.get("name") or item.get("Name")
            atom = item.get("atom") or item.get("Atom")
            if name and atom:
                out[str(name)] = str(atom)
        return out
    raise TransportError("Unknown manifest atoms shape")


def _utc_now_iso() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.0000000Z")
