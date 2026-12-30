"""BL4 platform wrappers — PC (account key) vs PS5 (fixed key).

PC pack (Steam/Epic):
  AES-256-ECB( PKCS7( zlib(yaml) + adler32_le + size_le ) ) with per-account key.

PS5 pack (verified against real PS5 .sav round-trips):
  AES-256-ECB( PKCS7( zlib(yaml, level=6) + size_le ) ) with a single fixed key.
  No per-user derivation — every PS5 BL4 save uses the same key.

Switch: not implemented. See docs/bl4-switch-feasibility.md.
"""

from __future__ import annotations

import struct
import zlib
from typing import Any, Literal

Platform = Literal["pc", "ps5", "xbox", "unknown"]

# Fixed key used by the supported PS5 BL4 save-tool / Toolbox path.
PS5_KEY = bytes.fromhex(
    "16b24ad68ed34ff7782e159b53d5292179f8513cf1a7a2f2a496fa817e6e86c5"
)
PS5_ZLIB_LEVEL = 6

# Xbox Series fixed key (parallel to PS5). Loaded from key file when present —
# not the same as PS5_KEY (verified against cloud Data atoms).
XBOX_KEY: bytes | None = None
XBOX_ZLIB_LEVEL = 6


def load_xbox_key() -> bytes | None:
    """Load Xbox fixed AES key from XSaveBridge / Toolbox key drop paths."""
    global XBOX_KEY
    if XBOX_KEY is not None:
        return XBOX_KEY
    import os
    from pathlib import Path

    paths = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "XSaveBridge" / "keys" / "bl4_xbox.hex",
        Path(os.environ.get("LOCALAPPDATA", "")) / "SaveGarage" / "xbox" / "bl4_xbox.hex",
        Path(__file__).resolve().parents[1] / "work" / "xbox-bl4-bin" / "XBOX_KEY.hex",
        # XSave Bridge repo drop (sibling of VaultSaveStudio under Documents)
        Path(__file__).resolve().parents[2] / "X game bridge" / "work" / "xbox-bl4-bin" / "XBOX_KEY.hex",
    ]
    for path in paths:
        try:
            if not path.is_file():
                continue
            h = "".join(ch for ch in path.read_text(encoding="ascii") if ch in "0123456789abcdefABCDEF")
            if len(h) == 64:
                XBOX_KEY = bytes.fromhex(h)
                return XBOX_KEY
        except Exception:
            continue
    return None


def _aes_ecb_decrypt(raw: bytes, key: bytes) -> bytes:
    from Crypto.Cipher import AES

    if len(raw) % 16 != 0 or len(raw) < 16:
        raise ValueError("This save is incomplete or damaged.")
    return AES.new(key, AES.MODE_ECB).decrypt(raw)


def _aes_ecb_encrypt(plain: bytes, key: bytes) -> bytes:
    from Crypto.Cipher import AES
    from Crypto.Util.Padding import pad

    return AES.new(key, AES.MODE_ECB).encrypt(pad(plain, 16, style="pkcs7"))


def _pkcs7_unpad_lenient(buf: bytes) -> bytes:
    if not buf:
        return buf
    pad_len = buf[-1]
    if 1 <= pad_len <= 16 and len(buf) >= pad_len and all(b == pad_len for b in buf[-pad_len:]):
        return buf[:-pad_len]
    return buf


def _zlib_try(buf: bytes) -> bytes | None:
    for start in (0, 1, 2, 4, 8, 16):
        if start >= len(buf):
            break
        try:
            return zlib.decompress(buf[start:])
        except Exception:
            continue
    for start in range(0, min(64, len(buf))):
        try:
            return zlib.decompress(buf[start:])
        except Exception:
            continue
    return None


def decrypt_ps5(raw: bytes) -> bytes:
    """Decrypt a PS5 BL4 .sav to YAML bytes."""
    plain = _aes_ecb_decrypt(raw if len(raw) % 16 == 0 else raw[: len(raw) - (len(raw) % 16)], PS5_KEY)
    # zlib stops at stream end; trailing size + PKCS7 padding are ignored.
    out = _zlib_try(plain)
    if out is None:
        out = _zlib_try(_pkcs7_unpad_lenient(plain))
    if out is None:
        raise ValueError("This PlayStation 5 save could not be opened.")
    if not (out.lstrip().startswith(b"{") or out.lstrip().startswith(b"#") or b":" in out[:200]):
        # Soft check — YAML should look textual
        try:
            out.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("This PlayStation 5 save could not be opened.") from exc
    return out


def encrypt_ps5(yaml_data: bytes) -> bytes:
    """Encrypt YAML bytes to a PS5 BL4 .sav (level-6 zlib + size trailer)."""
    comp = zlib.compress(yaml_data, PS5_ZLIB_LEVEL)
    blob = comp + struct.pack("<I", len(yaml_data))
    return _aes_ecb_encrypt(blob, PS5_KEY)


def looks_like_ps5(raw: bytes) -> bool:
    try:
        yaml_bytes = decrypt_ps5(raw)
        text = yaml_bytes.decode("utf-8", errors="ignore")
        return ("state:" in text) or ("domains:" in text) or ("char_name:" in text) or ("profile" in text[:400].lower())
    except Exception:
        return False


def decrypt_xbox(raw: bytes) -> bytes:
    """Decrypt Xbox Series BL4 Data/.sav with the fixed Xbox key (when known)."""
    key = load_xbox_key()
    if key is None:
        raise ValueError(
            "Xbox saves aren't available for Borderlands 4 yet."
        )
    plain = _aes_ecb_decrypt(raw if len(raw) % 16 == 0 else raw[: len(raw) - (len(raw) % 16)], key)
    out = _zlib_try(plain)
    if out is None:
        out = _zlib_try(_pkcs7_unpad_lenient(plain))
    if out is None:
        raise ValueError("This Xbox save could not be opened.")
    return out


def encrypt_xbox(yaml_data: bytes) -> bytes:
    key = load_xbox_key()
    if key is None:
        raise ValueError("Xbox saves aren't available for Borderlands 4 yet.")
    comp = zlib.compress(yaml_data, XBOX_ZLIB_LEVEL)
    blob = comp + struct.pack("<I", len(yaml_data))
    return _aes_ecb_encrypt(blob, key)


def looks_like_xbox(raw: bytes) -> bool:
    try:
        yaml_bytes = decrypt_xbox(raw)
        text = yaml_bytes.decode("utf-8", errors="ignore")
        return ("state:" in text) or ("domains:" in text) or ("char_name:" in text) or ("profile" in text[:400].lower())
    except Exception:
        return False


def detect_platform(raw: bytes, user_id: str = "", *, pc_decrypt=None) -> dict[str, Any]:
    """Identify PC vs PS5 vs Xbox wrapper. `pc_decrypt` is engines.bl4.decrypt_sav when provided."""
    if looks_like_ps5(raw):
        return {
            "ok": True,
            "platform": "ps5",
            "needsUserId": False,
            "summary": "Borderlands 4 PS5 save.",
            "canOpen": True,
            "canConvert": True,
        }
    if load_xbox_key() and looks_like_xbox(raw):
        return {
            "ok": True,
            "platform": "xbox",
            "needsUserId": False,
            "summary": "Borderlands 4 Xbox save.",
            "canOpen": True,
            "canConvert": True,
        }
    if user_id and pc_decrypt is not None:
        try:
            yaml_bytes = pc_decrypt(raw, user_id)
            text = yaml_bytes.decode("utf-8", errors="ignore")
            if ":" in text[:400]:
                return {
                    "ok": True,
                    "platform": "pc",
                    "needsUserId": True,
                    "summary": "Borderlands 4 PC save.",
                    "canOpen": True,
                    "canConvert": True,
                }
        except Exception:
            pass
    # High-entropy .sav heuristic without claiming PS5/PC certainty.
    head = raw[:64] if raw else b""
    entropyish = len(set(head)) > 40
    return {
        "ok": True,
        "platform": "unknown",
        "needsUserId": True,
        "summary": (
            "This looks like a Borderlands 4 save. Enter the Steam or Epic account ID it belongs to. PlayStation 5 saves don't need one."
            if entropyish else
            "This is not a Borderlands 4 save."
        ),
        "canOpen": entropyish,
        "canConvert": False,
    }


def switch_feasibility() -> dict[str, Any]:
    return {
        "ok": True,
        "supported": False,
        "status": "blocked",
        "summary": "Nintendo Switch BL4 saves are not supported yet.",
        "findings": [
            "Borderlands 4 ships on PC / PS5 / Xbox Series; a Nintendo Switch SKU has not been confirmed in Studio’s local references.",
            "Switch userland saves normally live inside a title save directory that Nintendo seals (common names: nested save meta + encrypted body). Obtaining files usually requires a homebrew dump or cloud extract, not a plain Documents copy.",
            "Even if the inner payload is the same YAML as PC/PS5, Studio still needs: (1) how the outer container is laid out, (2) which key/IV seals the body, (3) whether write-back must re-sign a header Nintendo checks on load.",
        ],
        "neededInputs": [
            "One dumped Switch character .sav (or full title save folder) plus confirmation of how it was extracted (homebrew tool name / firmware path).",
            "Whether BL4 is actually installed on a Switch (or Switch 2) build she has — if not, Switch support stays deferred.",
            "Any notes from her Toolbox experiments (key source, working decrypt script, or failed attempts).",
            "A matching profile save if character and profile are separate files on that platform.",
        ],
        "nonGoals": [
            "Studio will not claim silent Switch resign without a verified write path.",
            "Do not confuse Switch feasibility with PS5 fixed-key support — those are separate wrappers.",
        ],
    }
