"""Create a level-one BL2, TPS, or AODK character."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from engines.willow_classes import CLASS_PATHS
from engines.willow_wire import encode_player, write_protobuf, write_repeated_protobuf_value
from engines.registry import get_engine

_DONORS = {
    "bl2": Path.home() / "Documents" / "My Games" / "Borderlands 2" / "WillowGame" / "SaveData",
    "tps": Path.home() / "Documents" / "My Games" / "Borderlands The Pre-Sequel" / "WillowGame" / "SaveData",
    "aodk": Path.home() / "Documents" / "My Games" / "Tiny Tina's Assault on Dragon Keep" / "WillowGame" / "SaveData",
}


def _slot_name(slot: int) -> str:
    return f"Save{slot:04d}.sav"


def _donor(game: str, class_path: str) -> Path | None:
    root = _DONORS.get(game)
    if root is None or not root.is_dir():
        return None
    engine = get_engine(game)
    fallback = None
    for path in sorted(root.rglob("Save*.sav")):
        info = engine.inspect(path)
        if not info.ok or info.kind != "character":
            continue
        fallback = fallback or path
        if (info.summary or {}).get("class_path") == class_path:
            return path
    return fallback


def _minimal(game: str, class_path: str, name: str, slot: int) -> bytes:
    currency = [0, 0, 0, 0, 0] if game == "bl2" else [0, 0, 0, 0, 0] if game == "aodk" else [0, 0]
    player = {
        1: [[2, class_path.encode("utf-8")]],
        2: [[0, 1]],
        3: [[0, 0]],
        4: [[0, 0]],
        6: [[2, write_repeated_protobuf_value(currency, 0)]],
        19: [[2, write_protobuf({1: [[2, name.encode("utf-8")]]})]],
        20: [[0, slot]],
    }
    from engines.willow_wire import _format, _chunk_size

    _format.set((b"", "<", b"WSG"))
    _chunk_size.set(0)
    return encode_player(write_protobuf(player))


def fresh_character(game: str, class_path: str, name: str, slot: int) -> bytes:
    catalog = CLASS_PATHS.get("bl2" if game == "aodk" else game, {})
    if class_path not in catalog:
        raise ValueError("Choose a Vault Hunter from this game.")
    name = str(name or "").strip()
    if not 1 <= len(name) <= 32:
        raise ValueError("Use a character name of 1 to 32 characters.")
    if type(slot) is not int or not 1 <= slot <= 9999:
        raise ValueError("Choose a save slot from 1 to 9999.")
    donor = _donor(game, class_path)
    if donor is None:
        return _minimal(game, class_path, name, slot)
    from engines.willow_codec import WillowCodec
    from engines.willow_wire import read_protobuf
    from engines.willow_classes import change_class
    from engines.willow_campaign import records, store, text

    raw = donor.read_bytes()
    player = read_protobuf(WillowCodec.unwrap_player_data(raw))
    current = player.get(1, [[2, b""]])[0][1]
    if isinstance(current, bytes):
        current = current.decode("utf-8", errors="replace")
    if current != class_path:
        change_class(player, game, class_path)
    player[2] = [[0, 1]]
    player[3] = [[0, 0]]
    player[4] = [[0, 0]]
    currency = [0, 0, 0, 0, 0] if game in {"bl2", "aodk"} else [0, 0]
    player[6] = [[2, write_repeated_protobuf_value(currency, 0)]]
    appearance = read_protobuf(player.get(19, [[2, b""]])[0][1])
    appearance[1] = [[2, name.encode("utf-8")]]
    player[19] = [[2, write_protobuf(appearance)]]
    player[20] = [[0, slot]]
    for field in (41, 53, 54):
        player.pop(field, None)
    kept = []
    for row in records(player, 8):
        row[2] = [[0, 0]]
        kept.append(row)
    if kept:
        store(player, 8, kept)
    wrapped = WillowCodec.wrap_player_data(write_protobuf(player))
    if read_protobuf(WillowCodec.unwrap_player_data(wrapped)).get(20, [[0, 0]])[0][1] != slot:
        raise ValueError("The new character did not pass its check, so it was not kept.")
    return wrapped


def create_copy(body: dict[str, Any]) -> dict[str, Any]:
    game = str(body.get("game") or "")
    if game not in {"bl2", "tps", "aodk"}:
        return {"ok": False, "error": "Choose Borderlands 2, The Pre-Sequel or Dragon Keep."}
    destination = Path(str(body.get("destination") or "")).resolve()
    match = re.fullmatch(r"Save([0-9]{4})\.sav", destination.name, re.I)
    if not match or not int(match[1]) or destination.exists():
        return {"ok": False, "error": "Choose an unused file name from Save0001.sav to Save9999.sav."}
    slot = int(match[1])
    try:
        raw = fresh_character(game, str(body.get("class_path") or ""), str(body.get("name") or ""), slot)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("xb") as handle:
            handle.write(raw)
        info = get_engine(game).inspect(destination)
        if not info.ok:
            destination.unlink(missing_ok=True)
            return {"ok": False, "error": info.error or "The new character did not pass its check, so it was not kept."}
        summary = info.summary if isinstance(info.summary, dict) else {}
        return {
            "ok": True,
            "path": str(destination),
            "name": summary.get("name") or body.get("name"),
            "level": summary.get("level") or 1,
            "slot": slot,
        }
    except (OSError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}
