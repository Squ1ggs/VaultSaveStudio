"""Create a level-one BL3 or Wonderlands character."""
from __future__ import annotations

import json
import struct
import uuid
from pathlib import Path
from typing import Any

from engines.gvas_oak import CHAR_PREFIX_MAGIC, CHAR_XOR_MAGIC, GvasFile, encrypt_payload
from engines.oak_classes import BL3_CLASSES, TTWL_BRANCHES, TTWL_CLASSES, change_bl3_class, change_ttwl_class, ttwl_class_folder
from engines.registry import get_engine

_HEADERS = Path(__file__).resolve().parent / "data" / "oak_gvas_headers.json"
_DONORS = {
    "bl3": Path.home() / "Documents" / "My Games" / "Borderlands 3" / "Saved" / "SaveGames",
    "ttwl": Path.home() / "Documents" / "My Games" / "Tiny Tina's Wonderlands" / "Saved" / "SaveGames",
}


def _write_str(text: str) -> bytes:
    raw = text.encode("utf-8") + b"\x00"
    return struct.pack("<I", len(raw)) + raw


def _header_spec(game: str) -> dict[str, Any]:
    data = json.loads(_HEADERS.read_text(encoding="utf-8"))
    if game not in data:
        raise ValueError("Choose Borderlands 3 or Wonderlands.")
    return data[game]


def _gvas_header(game: str) -> bytes:
    spec = _header_spec(game)
    major, minor, patch, build = spec["engine"]
    chunks = [
        b"GVAS",
        struct.pack("<I", int(spec["sg_version"])),
        struct.pack("<I", int(spec["pkg_version"])),
        struct.pack("<HHH", int(major), int(minor), int(patch)),
        struct.pack("<I", int(build)),
        _write_str(str(spec["build_id"])),
        struct.pack("<I", int(spec["fmt_version"])),
        struct.pack("<I", len(spec["formats"])),
    ]
    for guid, value in spec["formats"]:
        chunks.append(bytes.fromhex(guid))
        chunks.append(struct.pack("<I", int(value)))
    chunks.append(_write_str(str(spec["sg_type"])))
    return b"".join(chunks)


def _wrap(game: str, payload: bytes) -> bytes:
    encrypted = encrypt_payload(bytearray(payload), prefix_magic=CHAR_PREFIX_MAGIC, xor_magic=CHAR_XOR_MAGIC)
    return _gvas_header(game) + struct.pack("<I", len(encrypted)) + bytes(encrypted)


def _donor(game: str, class_path: str) -> Path | None:
    root = _DONORS.get(game)
    if root is None or not root.is_dir():
        return None
    engine = get_engine(game)
    fallback = None
    for path in sorted(root.rglob("*.sav")):
        if path.name.casefold() == "profile.sav":
            continue
        info = engine.inspect(path)
        if not info.ok or info.kind != "character":
            continue
        fallback = fallback or path
        summary = info.summary if isinstance(info.summary, dict) else {}
        if game == "bl3" and summary.get("class_path") == class_path:
            return path
        if game == "ttwl":
            try:
                gvas = GvasFile(path)
                from engines.ttwl import OakSave_pb2
                char = OakSave_pb2.Character()
                char.ParseFromString(gvas.protobuf)
                if ttwl_class_folder(char) == class_path:
                    return path
            except Exception:
                continue
    return fallback


def _reset_oak(char: Any, name: str, slot: int) -> None:
    char.preferred_character_name = name
    char.save_game_guid = uuid.uuid4().hex.upper()
    char.save_game_id = slot
    char.experience_points = 0
    if hasattr(char, "inventory_items"):
        del char.inventory_items[:]
    if hasattr(char, "equipped_inventory_list"):
        del char.equipped_inventory_list[:]
    char.ability_data.ability_points = 0
    for row in char.ability_data.tree_item_list:
        row.points = 0
    if hasattr(char, "hero_points_save_data"):
        for stat in ("strength", "dexterity", "intelligence", "wisdom", "constitution", "luck"):
            if hasattr(char.hero_points_save_data, stat):
                setattr(char.hero_points_save_data, stat, 10)


def fresh_character(game: str, class_path: str, name: str, slot: int) -> bytes:
    name = str(name or "").strip()
    if not 1 <= len(name) <= 32:
        raise ValueError("Use a character name of 1 to 32 characters.")
    if type(slot) is not int or not 1 <= slot <= 0xFFFFFFFF:
        raise ValueError("Choose a valid save slot.")
    if game == "bl3":
        if class_path not in BL3_CLASSES:
            raise ValueError("Choose a Borderlands 3 Vault Hunter.")
        from engines.bl3 import OakSave_pb2
        class_id = class_path
    elif game == "ttwl":
        if class_path not in TTWL_CLASSES:
            raise ValueError("Choose a Wonderlands class.")
        from engines.ttwl import OakSave_pb2
        class_id = "/Game/PlayerCharacters/PlayerClassId_Player.PlayerClassId_Player"
    else:
        raise ValueError("Choose Borderlands 3 or Wonderlands.")
    donor = _donor(game, class_path)
    if donor is not None:
        gvas = GvasFile(donor)
        char = OakSave_pb2.Character()
        char.ParseFromString(gvas.protobuf)
        _reset_oak(char, name, slot)
        if game == "bl3":
            from engines.bl3 import OakShared_pb2
            from engines import oak_currency as cur
            change_bl3_class(char, class_path)
            cur.set_currency(char, cur.MONEY_HASH, 0, OakShared_pb2)
            cur.set_currency(char, cur.ERIDIUM_HASH, 0, OakShared_pb2)
        else:
            from engines.ttwl import OakShared_pb2
            from engines import oak_currency as cur
            from engines import oak_maps
            if ttwl_class_folder(char):
                change_ttwl_class(char, class_path)
            else:
                char.ability_data.dual_class_save_data.primary_branch_path = TTWL_BRANCHES[class_path]
            char.player_class_data.player_class_path = class_id
            cur.set_currency(char, oak_maps.TTWL_CURRENCY["money"], 0, OakShared_pb2)
            cur.set_currency(char, oak_maps.TTWL_CURRENCY["moon_orbs"], 0, OakShared_pb2)
            cur.set_currency(char, oak_maps.TTWL_CURRENCY["lost_souls"], 0, OakShared_pb2)
        return _wrap(game, char.SerializeToString())
    char = OakSave_pb2.Character()
    char.preferred_character_name = name
    char.save_game_guid = uuid.uuid4().hex.upper()
    char.save_game_id = slot
    char.experience_points = 0
    char.player_class_data.player_class_path = class_id
    if game == "bl3" and hasattr(char, "crew_quarters_room"):
        char.crew_quarters_room.room_data_path = BL3_CLASSES[class_path]["room"]
    return _wrap(game, char.SerializeToString())


def create_copy(body: dict[str, Any]) -> dict[str, Any]:
    game = str(body.get("game") or "")
    destination = Path(str(body.get("destination") or "")).resolve()
    stem = destination.stem.casefold()
    if destination.suffix.casefold() != ".sav" or not 1 <= len(stem) <= 8 or any(ch not in "0123456789abcdef" for ch in stem):
        return {"ok": False, "error": "Use an unused file name such as A.sav."}
    slot = int(stem, 16)
    if not slot or destination.exists():
        return {"ok": False, "error": "Choose a different, unused save slot."}
    for other in destination.parent.glob("*.sav") if destination.parent.is_dir() else []:
        other_stem = other.stem.casefold()
        if other_stem and all(ch in "0123456789abcdef" for ch in other_stem) and int(other_stem, 16) == slot:
            return {"ok": False, "error": "This folder already contains that save slot."}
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
