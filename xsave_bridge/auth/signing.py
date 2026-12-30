"""ECDSA P-256 Proof-of-Possession signer for Xbox Live auth endpoints."""

from __future__ import annotations

import base64
import struct
import time
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

WINDOWS_EPOCH_OFFSET_SECONDS = 11644473600
WINDOWS_TICKS_PER_SECOND = 10_000_000
POLICY_VERSION = 1


def _b64url_nopad(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def windows_filetime(unix_seconds: int | float | None = None) -> int:
    ts = int(time.time() if unix_seconds is None else unix_seconds)
    return (ts + WINDOWS_EPOCH_OFFSET_SECONDS) * WINDOWS_TICKS_PER_SECOND


class XboxRequestSigner:
    def __init__(self, private_key: ec.EllipticCurvePrivateKey | None = None) -> None:
        self._private_key = private_key or ec.generate_private_key(ec.SECP256R1())

    @classmethod
    def from_pem(cls, pem_text: str) -> "XboxRequestSigner":
        key = serialization.load_pem_private_key(pem_text.encode("utf-8"), password=None)
        if not isinstance(key, ec.EllipticCurvePrivateKey):
            raise TypeError("Expected an ECDSA P-256 private key")
        return cls(key)

    def to_pem(self) -> str:
        return self._private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ).decode("utf-8")

    @property
    def proof_key(self) -> dict[str, str]:
        numbers = self._private_key.public_key().public_numbers()
        return {
            "crv": "P-256",
            "alg": "ES256",
            "use": "sig",
            "kty": "EC",
            "x": _b64url_nopad(numbers.x.to_bytes(32, "big")),
            "y": _b64url_nopad(numbers.y.to_bytes(32, "big")),
        }

    def build_signing_payload(
        self,
        *,
        method: str,
        url: str,
        body: bytes,
        authorization: str = "",
        timestamp: int,
    ) -> bytes:
        parsed = urlsplit(url)
        path_and_query = parsed.path or "/"
        if parsed.query:
            path_and_query = f"{path_and_query}?{parsed.query}"
        return b"".join(
            [
                struct.pack(">I", POLICY_VERSION),
                b"\x00",
                struct.pack(">Q", timestamp),
                b"\x00",
                method.upper().encode("ascii"),
                b"\x00",
                path_and_query.encode("utf-8"),
                b"\x00",
                authorization.encode("utf-8"),
                b"\x00",
                body,
                b"\x00",
            ]
        )

    def sign_request(
        self,
        *,
        method: str,
        url: str,
        body: bytes | str,
        authorization: str = "",
        unix_seconds: int | float | None = None,
    ) -> str:
        body_bytes = body.encode("utf-8") if isinstance(body, str) else body
        ts = windows_filetime(unix_seconds)
        payload = self.build_signing_payload(
            method=method,
            url=url,
            body=body_bytes,
            authorization=authorization,
            timestamp=ts,
        )
        der_sig = self._private_key.sign(payload, ec.ECDSA(hashes.SHA256()))
        r, s = decode_dss_signature(der_sig)
        raw_sig = r.to_bytes(32, "big") + s.to_bytes(32, "big")
        header_bytes = struct.pack(">IQ", POLICY_VERSION, ts) + raw_sig
        return base64.b64encode(header_bytes).decode("ascii")
