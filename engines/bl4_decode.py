"""Deserialize, re-encode, and decode Borderlands 4 item serials."""
from __future__ import annotations

import re

from .bl4_serial import (
    CUSTOM_B85_ALPHABET,
    deserialize_serial,
    encode_deserialized,
    enrich_serial_identity,
    looks_like_userial,
)

SERIAL_RE = re.compile(r"@U[" + re.escape(CUSTOM_B85_ALPHABET + "/") + r"]{8,}")
MAX_ITEMS = 400


def extract_serials(text: str) -> list[str]:
    found = []
    seen = set()
    for match in SERIAL_RE.findall(str(text or "")):
        if match not in seen:
            seen.add(match)
            found.append(match)
    return found


def _deserialized_blocks(text: str) -> list[str]:
    blocks = []
    for raw in str(text or "").splitlines():
        line = raw.strip()
        if line and "|" in line and not looks_like_userial(line) and not line.startswith("@"):
            blocks.append(line)
    if not blocks:
        joined = " ".join(str(text or "").split())
        if joined and "|" in joined and not looks_like_userial(joined):
            blocks.append(joined)
    return blocks


def _decode_one(code: str) -> dict:
    info = enrich_serial_identity(code)
    decoded = deserialize_serial(code)
    if not decoded.get("ok"):
        return {"ok": False, "code": code, "error": decoded.get("error") or "This item code could not be read."}
    return {
        "ok": True,
        "code": code,
        "deserialized": decoded.get("text") or info.get("deserialized") or "",
        "name": info.get("name"),
        "label": info.get("label") or info.get("name"),
        "level": info.get("level"),
        "item_type": info.get("item_type"),
        "type": info.get("item_type"),
        "manufacturer": info.get("manufacturer"),
        "rarity": info.get("rarity"),
        "legendary": info.get("legendary"),
        "red_text": info.get("red_text"),
        "element": info.get("element"),
        "parts": info.get("parts") or [],
        "stats": info.get("stats") or [],
        "complete": bool(decoded.get("complete")),
    }


def run(action: str, text: str) -> dict:
    action = str(action or "decode").casefold()
    if action not in {"decode", "deserialize", "encode", "bulk"}:
        raise ValueError("Choose what to do with the item codes.")
    source = str(text or "").strip()
    if not source:
        raise ValueError("Paste at least one item code.")

    items = []
    errors = []
    if action == "encode":
        blocks = _deserialized_blocks(source)
        serials = extract_serials(source)
        if not blocks and serials:
            for code in serials[:MAX_ITEMS]:
                items.append(_decode_one(code))
        elif not blocks:
            raise ValueError("Paste readable parts text that ends with |.")
        else:
            for block in blocks[:MAX_ITEMS]:
                try:
                    code = encode_deserialized(block)
                    items.append(_decode_one(code))
                except Exception as exc:
                    errors.append({"text": block, "error": str(exc)})
    else:
        serials = extract_serials(source)
        if not serials:
            for block in _deserialized_blocks(source)[:MAX_ITEMS]:
                try:
                    serials.append(encode_deserialized(block))
                except Exception as exc:
                    errors.append({"text": block, "error": str(exc)})
        if not serials and not errors:
            raise ValueError("No Borderlands 4 item codes were found.")
        for code in serials[:MAX_ITEMS]:
            row = _decode_one(code)
            if row.get("ok"):
                items.append(row)
            else:
                errors.append(row)
        if len(serials) > MAX_ITEMS:
            errors.append({"error": f"Only the first {MAX_ITEMS} item codes were read."})

    return {
        "ok": bool(items) and not errors,
        "action": action,
        "count": len(items),
        "items": items,
        "errors": errors,
    }
