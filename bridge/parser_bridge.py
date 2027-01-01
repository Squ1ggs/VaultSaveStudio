"""Bridge between UI and engines / optional Rust core."""
from __future__ import annotations

import json
import re
import subprocess
import shutil
import struct
import tempfile
import uuid
from threading import RLock
from pathlib import Path
from typing import Any

from engines.common import ensure_dir, sha256_file, backup_tree, atomic_replace_file
from engines.registry import get_engine, GAMES
from config import EXPORTS, BACKUPS, ROOT
from .working_history import WorkingHistory

CORE_CANDIDATES = [
    ROOT / "cores" / "target" / "release" / "vss-core.exe",
    ROOT / "cores" / "vss-core.exe",
    ROOT / "vss-core.exe",
]
_WRITE_LOCK = RLock()


def _edit(game_id: str, path: str, method: str, payload: dict, user_id: str) -> dict:
    target = Path(path).resolve(strict=True)
    engine = get_engine(game_id)
    marker = _read_work_marker(target, game_id)
    if game_id == "bl4":
        source = Path(marker["source"]) if marker else target
        user_id = engine._userid_from_path(source, user_id or (marker or {}).get("user_id", ""))
    with _WRITE_LOCK, tempfile.TemporaryDirectory(dir=target.parent) as folder:
        copy = Path(folder) / target.name
        shutil.copy2(target, copy)
        history = WorkingHistory(target, sha256_file(copy)) if marker else None
        extra={}
        if method=="apply_cosmetics" and game_id in {"bl3","ttwl"} and ("selected_head" in payload or "selected_skin" in payload):
            source=Path(marker["source"]) if marker else target
            extra["appearance_profile"]=engine.find_sibling_profile(source)
        result = getattr(engine, method)(copy, payload, user_id=user_id,**extra)
        response = result.to_dict()
        if result.ok:
            check = engine.inspect(copy, user_id=user_id)
            if not check.ok:
                return {"ok": False, "error": check.error or "The edited save could not be opened again."}
            if history:
                label = result.changes[0] if result.changes else "Edit save"
                try:
                    history.commit(copy, label)
                except (OSError, ValueError) as exc:
                    return {"ok": False, "error": str(exc)}
                response["working_copy"] = _work_status(target, marker)
            else:
                atomic_replace_file(copy, target)
        return response


def step_working_history(game_id: str, path: str, direction: str, user_id: str = "") -> dict[str, Any]:
    work = Path(path).resolve()
    marker = _read_work_marker(work, game_id)
    if not marker or direction not in {"undo", "redo"}:
        return {"ok": False, "error": "Open a save to edit before using undo or redo"}
    engine = get_engine(game_id)
    if game_id == "bl4":
        user_id = engine._userid_from_path(Path(marker["source"]), user_id or marker.get("user_id", ""))
    try:
        with _WRITE_LOCK, tempfile.TemporaryDirectory(dir=work.parent) as folder:
            history = WorkingHistory(work, sha256_file(work))
            cursor, snapshot, label = history.target(direction)
            candidate = Path(folder) / work.name
            shutil.copy2(snapshot, candidate)
            result = engine.inspect(candidate, user_id=user_id)
            if not result.ok:
                return {"ok": False, "error": result.error or "That undo step could not be opened."}
            history.restore(candidate, cursor)
            return {"ok": True, "label": label, "working_copy": _work_status(work, marker)}
    except (OSError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def find_core() -> Path | None:
    for p in CORE_CANDIDATES:
        if p.is_file():
            return p
    return None


def core_bl4_decrypt(sav: Path, user_id: str, out_yaml: Path) -> dict[str, Any]:
    core = find_core()
    if not core:
        return {"ok": False, "error": "Part of Studio is missing. Download it again."}
    r = subprocess.run(
        [str(core), "bl4", "decrypt", "--in", str(sav), "--id", user_id, "--out", str(out_yaml)],
        capture_output=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        text=True,
    )
    if r.returncode != 0:
        return {"ok": False, "error": r.stderr or r.stdout}
    return {"ok": True, "out": str(out_yaml)}


def list_games() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for g in GAMES:
        caps = g.editor_caps() if hasattr(g, "editor_caps") else {}
        out.append(
            {
                "id": g.id,
                "title": g.title,
                "caps": caps,
                "max_character_level": getattr(g, "max_character_level", 80),
                "writable_character_level": getattr(g, "writable_character_level", getattr(g, "max_character_level", 80)),
                "currency_label": getattr(g, "currency_label", "Money / cash"),
                "premium_currency_label": getattr(g, "premium_currency_label", "Eridium"),
                "mayhem_label": getattr(g, "mayhem_label", "Mayhem"),
                "item_bags": list(getattr(g, "item_bags", ()) or ()),
                "character_bags": list(getattr(g, "character_bags", ()) or ()),
                "profile_bags": list(getattr(g, "profile_bags", ()) or ()),
            }
        )
    return out


def discover(game_id: str) -> list[str]:
    eng = get_engine(game_id)
    return [str(p) for p in eng.discover_roots()]


def list_saves(game_id: str, folder: str) -> list[dict[str, Any]]:
    eng = get_engine(game_id)
    cards = [c.to_dict() for c in eng.list_saves(Path(folder))]
    try:
        from engines.playstation import list_cards

        seen = {card.get("path") for card in cards}
        for card in list_cards(game_id, folder):
            if card.get("path") not in seen:
                cards.append(card)
    except Exception:
        pass
    return cards


def inspect_save(game_id: str, path: str, user_id: str = "") -> dict[str, Any]:
    work = Path(path).resolve()
    engine = get_engine(game_id)
    marker = _read_work_marker(work, game_id)
    if marker and game_id == "bl4":
        user_id = engine._userid_from_path(Path(marker["source"]), user_id or marker.get("user_id", ""))
    result = engine.inspect(work, user_id=user_id).to_dict()
    if marker and result["ok"]:
        result["working_copy"] = _work_status(work, marker)
        if result["kind"] == "character":
            sibling = engine.find_sibling_profile(Path(marker["source"]))
            result["summary"]["sibling_profile"] = str(sibling) if sibling else ""
    return result


def _read_work_marker(work: Path, game_id: str):
    if work.parent.parent != EXPORTS.resolve():
        return None
    try:
        marker = json.loads((work.parent / "marker.json").read_text(encoding="utf-8"))
        if (marker["game"] == game_id and Path(marker["working"]).resolve() == work
                and Path(marker["source"]).is_absolute() and isinstance(marker["source_sha256"], str)):
            return marker
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def _work_status(work: Path, marker: dict):
    source = Path(marker["source"])
    original = marker["source_sha256"]
    try:
        source_hash = sha256_file(source)
    except OSError:
        source_hash = ""
    work_hash = sha256_file(work)
    return {"dirty": work_hash != original and work_hash != source_hash,
            "source_changed": source_hash != original and source_hash != work_hash,
            "history": WorkingHistory(work, work_hash).status()}


def find_working_copy(game_id: str, path: str) -> dict[str, Any]:
    source = Path(path).resolve()
    get_engine(game_id)
    if not EXPORTS.is_dir():
        return {}
    prefix = f"work-{game_id}-{source.stem}".casefold()
    candidates = []
    for folder in EXPORTS.iterdir():
        name = folder.name.casefold()
        if name != prefix and not name.startswith(prefix + "-"):
            continue
        work = (folder / source.name).resolve()
        marker = _read_work_marker(work, game_id)
        if not marker or Path(marker["source"]).resolve() != source:
            continue
        try:
            if work.is_file():
                candidates.append(((folder / "marker.json").stat().st_mtime_ns, work, marker))
        except OSError:
            continue
    if not candidates:
        return {}
    _, work, marker = max(candidates, key=lambda candidate: (candidate[0], str(candidate[1])))
    try:
        status = _work_status(work, marker)
    except OSError:
        return {}
    if status["source_changed"] and not status["dirty"] and not any(status["history"].values()):
        return {}
    return {"working": str(work), "user_id": marker.get("user_id", ""), **status}


def open_working_copy(game_id: str, path: str, user_id: str = "") -> dict[str, Any]:
    src = Path(path).resolve(strict=True)
    from engines.ps3_package import package_marker
    from engines.stfs_package import package_marker as stfs_marker

    package = package_marker(src) or stfs_marker(src)
    ensure_dir(EXPORTS)
    work = Path(tempfile.mkdtemp(prefix=f"work-{game_id}-{src.stem}-", dir=EXPORTS)).resolve()
    dest = work / src.name
    shutil.copy2(src, dest)
    marker = {
        "game": game_id,
        "source": str(src),
        "source_sha256": sha256_file(dest),
        "working": str(dest),
    }
    if package:
        marker["package"] = package
    if game_id == "bl4":
        if user_id:
            marker["user_id"] = user_id
        try:
            platform = get_engine("bl4")._platform_for(dest, user_id or "")
            marker["platform"] = platform
        except Exception:
            marker["platform"] = "pc"
    (work / "marker.json").write_text(json.dumps(marker, indent=2), encoding="utf-8")
    return {"ok": True, "working": str(dest), "marker": marker}


def backpack_duplicates(game_id, path):
    from engines.loadouts import GAMES as supported, serial_identity
    target = Path(path).resolve(strict=True)
    if game_id == "bl1" or game_id not in supported or not _read_work_marker(target, game_id):
        raise ValueError("Open a character to edit first.")
    revision = sha256_file(target)
    inspected = get_engine(game_id).inspect(target)
    if not inspected.ok or inspected.kind != "character":
        raise ValueError("Choose a readable character to review its backpack.")
    groups = {}
    for item in inspected.items:
        if item["bag"] != "backpack" or not item.get("code") or item.get("quantity", 1) != 1:
            continue
        try:
            identity = serial_identity(game_id, item["code"])
        except ValueError:
            continue
        groups.setdefault(identity, []).append(item)
    indexes, names = [], []
    for group in groups.values():
        if len(group) < 2:
            continue
        spare = [r for r in group if not (r.get("equipped") or r.get("equip_slot") or
                 r.get("favorite") or r.get("mark") == "Favorite")]
        if len(spare) == len(group):
            keep = next((r for r in spare if not r.get("junk") and r.get("mark") != "Junk"), spare[0])
            spare.remove(keep)
        if spare:
            indexes.extend(r["index"] for r in spare)
            label = group[0].get("name") or group[0].get("type_name") or "Gear"
            names.append(f"{label} · remove {len(spare)}, keep {len(group) - len(spare)}")
    if sha256_file(target) != revision:
        raise ValueError("The backpack changed. Check the duplicates again.")
    return {"ok": True, "revision": revision, "indexes": indexes, "names": names}


def apply_simple(game_id: str, path: str, actions: dict[str, Any], user_id: str = "") -> dict[str, Any]:
    if actions.get("dedupe_items") and game_id != "bl4":
        with _WRITE_LOCK:
            plan = backpack_duplicates(game_id, path)
            if not plan["indexes"] or actions.get("revision") != plan["revision"] or actions.get("bag") != "backpack":
                return {"ok":False, "error":"Check the current backpack before removing duplicates."}
            return _edit(game_id, path, "apply_items",
                         {"bag":"backpack", "remove_indexes":plan["indexes"]}, user_id)
    return _edit(game_id, path, "apply_simple", actions, user_id)


def equipment_loadouts(game, payload=None):
    from engines import loadouts

    if game not in loadouts.GAMES:
        return {"ok": False, "error": "Loadouts aren't available for this game."}
    try:
        if payload is None:
            return {"ok": True, "loadouts": loadouts.list_for_game(game)}
        action = payload["action"]
        identifier = payload.get("id", "")
        with _WRITE_LOCK:
            if action == "restore":
                work = Path(payload["path"]).resolve(strict=True)
                if not _read_work_marker(work, game):
                    raise ValueError("Open a character to edit before restoring a loadout")
                loadout = loadouts.get(game, identifier)
                return _edit(game, str(work), "apply_loadout",
                             {"loadout": loadout, "add_missing": payload.get("add_missing") is True}, "")
            if action == "diff":
                path = Path(payload["path"]).resolve(strict=True)
                loadout = loadouts.get(game, identifier)
                return loadouts.diff(get_engine(game), path, loadout)
            slots = None
            if action == "capture":
                path = Path(payload["path"]).resolve(strict=True)
                slots = loadouts.capture(get_engine(game).inspect(path), game)
            entries = loadouts.update(game, action, identifier=identifier, name=payload.get("name", ""), slots=slots)
            return {"ok": True, "loadouts": entries}
    except (OSError, ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def read_bl1_campaign(path: str) -> dict:
    from engines.bl1_campaign import Campaign

    try:
        return {"ok": True, **Campaign(Path(path).read_bytes()).snapshot()}
    except (OSError, ValueError, struct.error) as exc:
        return {"ok": False, "error": str(exc)}


def willow_campaign(game, path, changes=None):
    if game not in {"bl2", "tps", "aodk"}:
        return {"ok": False, "error": "Choose Borderlands 2, Assault on Dragon Keep, or The Pre-Sequel."}
    target = Path(path).resolve()
    if changes is None:
        return {"ok": True, **get_engine(game).read_campaign(target)}
    if not _read_work_marker(target, game):
        return {"ok": False, "error": "Open the save to edit before applying campaign changes."}
    return _edit(game, path, "apply_campaign", changes, "")


def bl4_skills(path, changes=None, user_id=""):
    from engines.bl4 import BL4Engine
    from engines import bl4_skills as skills

    target = Path(path).resolve()
    engine = BL4Engine()
    uid = engine._userid_from_path(target, user_id)
    try:
        raw = target.read_bytes()
        data = engine._load(target, uid)
        if changes is None:
            return {"ok": True, **skills.read_skills(data, raw)}
        if not _read_work_marker(target, "bl4"):
            return {"ok": False, "error": "Open the save to edit before applying skill changes."}
        if skills.read_skills(data, raw)["revision"] != changes.get("revision"):
            return {"ok": False, "error": "This save changed. Open Skills again to see the latest version."}
        with _WRITE_LOCK:
            notes = skills.apply_skills(data, changes.get("skills") or {})
            if notes:
                engine._save(target, data, uid)
                if not engine.inspect(target, user_id=uid).ok:
                    return {"ok": False, "error": "The edited Borderlands 4 save could not be opened again."}
        return {"ok": True, "changes": notes or ["No skill ranks changed"], **skills.read_skills(engine._load(target, uid), target.read_bytes())}
    except (OSError, ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def oak_campaign(game, path, changes=None):
    if game not in {"bl3", "ttwl"}:
        return {"ok": False, "error": "Choose Borderlands 3 or Wonderlands."}
    target = Path(path).resolve()
    if changes is None:
        return {"ok": True, **get_engine(game).read_campaign(target)}
    if not _read_work_marker(target, game):
        return {"ok": False, "error": "Open the save to edit before applying campaign changes."}
    return _edit(game, path, "apply_campaign", changes, "")


def dragon_keep_boost_destination(source):
    """Pick the next free Save slot beside the open Dragon Keep character."""
    from engines.willow_codec import WillowCodec
    from engines.willow_wire import read_protobuf
    from engines.willow_campaign import val

    source_path = Path(source).resolve(strict=True)
    marker = _read_work_marker(source_path, "aodk")
    original = Path(marker["source"]).resolve() if marker else source_path
    folder = original.parent
    if (folder / "studio_manifest.json").exists():
        folder = EXPORTS / "Dragon Keep"
        folder.mkdir(parents=True, exist_ok=True)

    used_slots = set()
    for path in folder.glob("*.sav"):
        match = re.fullmatch(r"Save([0-9]{4})\.sav", path.name, re.I)
        if match:
            used_slots.add(int(match.group(1)))

    player = read_protobuf(WillowCodec.unwrap_player_data(source_path.read_bytes()))
    used_slots.add(val(player, 20))
    name_match = re.fullmatch(r"Save([0-9]{4})\.sav", original.name, re.I)
    if name_match:
        used_slots.add(int(name_match.group(1)))

    for number in range(1, 10000):
        if number not in used_slots:
            return folder / f"Save{number:04d}.sav"
    raise ValueError("No free Dragon Keep save slot is left.")


def boosted_dragon_keep_copy(source, destination):
    """Publish only a verified, separate character in its original format."""
    from engines.willow_campaign import records, val, text, set_value, store
    from engines.willow_codec import WillowCodec
    from engines.willow_wire import read_protobuf, write_protobuf
    from engines.playthrough_guard import require_same
    from engines.bl2_hybrid import counters, set_counters

    src, target = Path(source).resolve(strict=True), Path(destination).resolve()
    if target.exists() or not re.fullmatch(r"Save(?!0000)[0-9]{4}\.sav", target.name, re.I):
        raise ValueError("Choose an unused save slot such as Save0002.sav.")
    from engines.save_detect import identify
    report = identify(src)
    if "aodk" not in report.get("games", []):
        raise ValueError("Choose a Dragon Keep character, not a profile or another game.")
    engine = get_engine("aodk")
    with _WRITE_LOCK, tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        copy = Path(tmp) / target.name
        if (target.parent / "studio_manifest.json").exists():
            raise ValueError("Save this copy outside a cloud download. New Dragon Keep cloud slots are not supported.")
        before = src.read_bytes()
        if val(read_protobuf(WillowCodec.unwrap_player_data(before)), 20) == int(target.stem[4:]):
            raise ValueError("Choose a different slot number from the source save.")
        copy.write_bytes(before)
        result = engine.apply_simple(copy, {"set_level": 99999, "set_name": "XP Boost"})
        if not result.ok:
            raise ValueError(result.error)
        player = read_protobuf(WillowCodec.unwrap_player_data(copy.read_bytes()))
        set_value(player, 20, int(target.stem[4:]))
        completed, _ = counters(player)
        set_counters(player, max(1, completed), 1)
        # Only target the second playthrough. Preserve Normal and all quest progress.
        regions = records(player, 29)
        present = {text(r, 1) for r in regions if val(r, 5) == 1}
        for row in list(regions):
            asset = text(row, 1)
            if val(row, 5) == 0 and asset and asset not in present and "aster" in asset.lower():
                clone = dict(row)
                set_value(clone, 5, 1)
                regions.append(clone)
                present.add(asset)
        staged = 0
        for row in regions:
            if val(row, 5) == 1 and text(row, 1) and 0 < val(row, 2) < 35:
                set_value(row, 2, 35)
                staged += 1
        if regions:
            store(player, 29, regions)
        tables = records(player, 18)
        missions = 0
        if len(tables) > 1:
            table = tables[1]
            for field in table.get(3, []):
                mission = read_protobuf(field[1])
                if 0 < val(mission, 11) < 35:
                    set_value(mission, 11, 35)
                    field[1] = write_protobuf(mission)
                    missions += 1
            player[18][1][1] = write_protobuf(table)
        output = WillowCodec.wrap_player_data(write_protobuf(player))
        require_same(before, output)
        copy.write_bytes(output)
        verified = engine.inspect(copy)
        check = read_protobuf(WillowCodec.unwrap_player_data(copy.read_bytes()))
        if ((before[:3] in (b"WSG", b"PSG") and output[:3] != before[:3]) or not verified.ok or verified.summary.get("level") != 99999 or check != player
                or counters(check)[1] != 1 or val(check, 20) != int(target.stem[4:])):
            raise ValueError("The new character failed verification. No slot was added.")
        with target.open("xb") as stream:
            stream.write(output)
    return {"ok": True, "path": str(target), "name": "XP Boost", "level": 99999,
            "slot": val(check, 20), "regions": staged, "missions": missions}


def duplicate_willow_character(game, source, destination):
    """Duplicate a supported PC character while retaining all other saved fields."""
    from engines.willow_codec import WillowCodec
    from engines.willow_wire import read_protobuf, write_protobuf

    if game not in {"bl2", "tps", "aodk"}:
        return {"ok": False, "error": "Choose Borderlands 2, The Pre-Sequel or Dragon Keep."}
    source = Path(source).resolve(strict=True)
    target = Path(destination).resolve()
    match = re.fullmatch(r"Save([0-9]{4})\.sav", target.name, re.I)
    if not match or not int(match[1]) or target.exists() or target == source:
        return {"ok": False, "error": "Choose an unused file name from Save0001.sav to Save9999.sav."}
    slot = int(match[1])
    engine = get_engine(game)
    with _WRITE_LOCK:
        info = engine.inspect(source)
        if not info.ok or info.kind != "character":
            return {"ok": False, "error": info.error or "Open a character save."}
        raw = source.read_bytes()
        if raw[:3] in (b"WSG", b"PSG"):
            return {"ok": False, "error": "Only PC characters can be duplicated here."}
        player = read_protobuf(WillowCodec.unwrap_player_data(raw))
        if player.get(20, [[0, 0]])[0][1] == slot:
            return {"ok": False, "error": "Choose a different save slot from the original character."}
        player[20] = [[0, slot]]
        output = WillowCodec.wrap_player_data(write_protobuf(player))
        if read_protobuf(WillowCodec.unwrap_player_data(output)) != player:
            return {"ok": False, "error": "The copy did not pass its check, so it was not kept."}
        with target.open("xb") as handle:
            handle.write(output)
    return {"ok": True, "path": str(target)}


def duplicate_oak_character(game, source, destination):
    from engines.oak_campaign import Campaign, character_class

    if game not in {"bl3", "ttwl"}:
        return {"ok": False, "error": "Choose Borderlands 3 or Wonderlands."}
    source = Path(source).resolve(strict=True)
    target = Path(destination).resolve()
    stem = target.stem.casefold()
    if target.suffix.casefold() != ".sav" or not 1 <= len(stem) <= 8 or any(ch not in "0123456789abcdef" for ch in stem):
        return {"ok": False, "error": "Use an unused file name such as A.sav."}
    slot = int(stem, 16)
    if not slot or source == target or target.exists():
        return {"ok": False, "error": "Choose a different, unused save slot."}
    with _WRITE_LOCK, tempfile.TemporaryDirectory(dir=target.parent) as folder:
        # The game treats filenames such as A.sav and 000A.sav as the same slot.
        for other in target.parent.glob("*.sav"):
            other_stem = other.stem.casefold()
            if other_stem and all(ch in "0123456789abcdef" for ch in other_stem) and int(other_stem, 16) == slot:
                return {"ok": False, "error": "This folder already contains that save slot."}
        char_cls = character_class(game)
        model = Campaign(source, game, char_cls)
        model.char.save_game_id = slot
        model.char.save_game_guid = uuid.uuid4().hex.upper()
        staged = Path(folder) / target.name
        expected = model.char.SerializeToString()
        model.gvas.write(staged, expected)
        check = get_engine(game).inspect(staged)
        if not check.ok or Campaign(staged, game, char_cls).gvas.protobuf != expected:
            return {"ok": False, "error": check.error or "The copy did not pass its check, so it was not kept."}
        created = False
        try:
            with target.open("xb") as output:
                created = True
                with staged.open("rb") as prepared:
                    shutil.copyfileobj(prepared, output)
        except OSError:
            if created:
                target.unlink(missing_ok=True)
            raise
    return {"ok": True, "path": str(target)}


def apply_bl1_campaign(path: str, changes: dict) -> dict:
    if not _read_work_marker(Path(path).resolve(), "bl1"):
        return {"ok": False, "error": "Open a Borderlands character to edit first."}
    return _edit("bl1", path, "apply_campaign", changes, "")


def stage_bl1_backup(source: str, backup: str) -> dict:
    from engines.bl1_campaign import Campaign
    from engines.willow_profile import summarize

    live = Path(source).resolve(strict=True)
    candidate = Path(backup).resolve(strict=True)
    with _WRITE_LOCK:
        is_profile = live.name.casefold() == "profile.bin"
        if live == candidate or is_profile != (candidate.name.casefold() == "profile.bin"):
            return {"ok": False, "error": "Choose a different backup file for the same kind of save."}
        with tempfile.TemporaryDirectory(dir=ensure_dir(EXPORTS)) as folder:
            staged = Path(folder) / live.name
            shutil.copy2(candidate, staged)
            engine = get_engine("bl1")
            check = engine.inspect(staged)
            if not check.ok:
                return {"ok": False, "error": check.error}
            if is_profile:
                summarize(live)
            else:
                current = Campaign(live.read_bytes())
                previous = Campaign(staged.read_bytes())
                if (current.info.endian, current.info.is_enhanced, current.save_slot) != (
                    previous.info.endian, previous.info.is_enhanced, previous.save_slot,
                ):
                    return {"ok": False, "error": "The backup belongs to a different edition or character slot."}
            result = open_working_copy("bl1", str(live))
            work = Path(result["working"])
            WorkingHistory(work, result["marker"]["source_sha256"]).commit(staged, "Loaded backup")
            result["working_copy"] = _work_status(work, result["marker"])
            return result


def toolbox_yaml(path: str, user_id: str = "") -> dict[str, Any]:
    from engines.bl4 import decrypt_sav

    work = Path(path).resolve()
    marker = _read_work_marker(work, "bl4")
    if not marker:
        return {"ok": False, "error": "Open a Borderlands 4 save to edit first."}
    engine = get_engine("bl4")
    account = engine._userid_from_path(Path(marker["source"]), user_id or marker.get("user_id", ""))
    platform = marker.get("platform") or engine._platform_for(work, account)
    with _WRITE_LOCK:
        revision = sha256_file(work)
        content = decrypt_sav(work.read_bytes(), account, platform=platform).decode("utf-8-sig")
    return {
        "ok": True,
        "revision": revision,
        "yaml": content,
        "name": work.name,
        "platform": platform,
        "needs_user_id": platform != "ps5",
    }


def apply_toolbox_yaml(path: str, revision: str, content: str, user_id: str = "") -> dict[str, Any]:
    work = Path(path).resolve()
    with _WRITE_LOCK:
        if not _read_work_marker(work, "bl4"):
            return {"ok": False, "error": "Open a Borderlands 4 save to edit first."}
        if sha256_file(work) != revision:
            return {"ok": False, "error": "This save changed. Load it into Toolbox again before applying edits."}
        result = _edit("bl4", str(work), "apply_toolbox_yaml", {"yaml": content}, user_id)
        if result["ok"]:
            result["revision"] = sha256_file(work)
        return result


def list_items(game_id: str, path: str, bag: str | None = None, user_id: str = "") -> list[dict[str, Any]]:
    eng = get_engine(game_id)
    if game_id == "bl4":
        marker = _read_work_marker(Path(path), game_id) or {}
        user_id = eng._userid_from_path(Path(marker.get("source") or path), user_id or marker.get("user_id", ""))
    return eng.list_items(Path(path), bag=bag, user_id=user_id)


def apply_items(game_id: str, path: str, ops: dict[str, Any], user_id: str = "") -> dict[str, Any]:
    if ops.get("all_bags") and "mass_level" in ops:
        return _edit(game_id, path, "level_bags", ops, user_id)
    if ops.get("sync_parts"):
        with _WRITE_LOCK:
            return _sync_parts(game_id, path, ops, user_id)
    if "part_edit" in ops:
        with _WRITE_LOCK:
            index, bag = int(ops["indexes"][0]), ops["bag"]
            row = _selected_item(game_id, path, bag, index, user_id)
            if (row.get("code") or row.get("serial")) != ops["original_code"]:
                return {"ok": False, "error": "The item changed. Open its editor again."}
            edit = ops["part_edit"]
            create = bool(ops.get("create_item"))
            if game_id == "bl1":
                payload = {"part_values": edit["values"], "create_item": create}
            else:
                code = _serial_editor(game_id, row["code"], edit)
                payload = {"add": code} if create else {"replace_code": code}
                if not create and bag == "gun_rack":
                    payload["expected_code"] = row["code"]
                if create and bag in ("equipped", "gun_rack"):
                    bag = "backpack"
            indexes = [index] if game_id == "bl1" or not create else []
            result = _edit(game_id, path, "apply_items", {"indexes": indexes, "bag": bag, **payload}, user_id)
            if result["ok"]:
                result["changes"] = [f"{'Created a new item from' if create else 'Edited parts on'} {row.get('name') or 'selected item'}"]
            return result
    return _edit(game_id, path, "apply_items", ops, user_id)


def _sync_parts(game_id: str, path: str, ops: dict[str, Any], user_id: str = "") -> dict[str, Any]:
    from engines.sync_parts import synced_code

    bag = ops.get("bag") or "backpack"
    source_index = int(ops.get("source"))
    targets = [int(index) for index in (ops.get("indexes") or []) if int(index) != source_index]
    if not targets:
        return {"ok": False, "error": "Select an item to copy from and at least one other item of the same kind."}
    source = _selected_item(game_id, path, bag, source_index, user_id)
    source_code = source.get("code") or source.get("serial")
    if not source_code:
        return {"ok": False, "error": "The item to copy from could not be read."}
    expected = ops.get("expected_codes")
    if expected is not None and expected.get(str(source_index)) != source_code:
        return {"ok": False, "error": "The source item changed. Choose your items again."}
    target = Path(path).resolve(strict=True)
    engine = get_engine(game_id)
    marker = _read_work_marker(target, game_id)
    if not marker:
        raise ValueError("Open a working copy before syncing parts.")
    if game_id == "bl4":
        user_id = engine._userid_from_path(Path(marker["source"]), user_id or marker.get("user_id", ""))
    with _WRITE_LOCK, tempfile.TemporaryDirectory(dir=target.parent) as folder:
        copy = Path(folder) / target.name
        shutil.copy2(target, copy)
        history = WorkingHistory(target, sha256_file(copy))
        changed = 0
        try:
            for index in targets:
                row = _selected_item(game_id, str(copy), bag, index, user_id)
                target_code = row.get("code") or row.get("serial")
                if expected is not None and expected.get(str(index)) != target_code:
                    raise ValueError("A selected item changed. Choose your items again.")
                code = synced_code(game_id, source_code, target_code)
                if game_id == "bl1":
                    from engines.bl1_gear import parse

                    gear = parse(code)
                    payload = {
                        "indexes": [index],
                        "bag": bag,
                        "part_values": [*gear.parts, gear.level, gear.quality, gear.quantity],
                    }
                else:
                    payload = {"indexes": [index], "bag": bag, "replace_code": code}
                    if bag == "gun_rack":
                        payload["expected_code"] = target_code
                result = engine.apply_items(copy, payload, user_id=user_id)
                if not result.ok:
                    return result.to_dict()
                changed += 1
        except (TypeError, ValueError, KeyError, IndexError) as exc:
            return {"ok": False, "error": str(exc)}
        check = engine.inspect(copy, user_id=user_id)
        if not check.ok:
            return {"ok": False, "error": check.error or "The edited save could not be opened again."}
        response = {"ok": True, "changes": [f"Synced parts onto {changed} item(s)"]}
        if history:
            try:
                history.commit(copy, response["changes"][0])
            except (OSError, ValueError) as exc:
                return {"ok": False, "error": str(exc)}
            response["working_copy"] = _work_status(target, marker)
        else:
            atomic_replace_file(copy, target)
        return response


def _selected_item(game_id, path, bag, index, user_id):
    for row in list_items(game_id, path, bag, user_id):
        if row["index"] == index:
            return row
    raise ValueError("The selected item could not be found")


def _serial_editor(game_id, code, edit=None):
    if game_id in {"bl2", "tps", "aodk"}:
        from engines import willow_items
        return willow_items.part_editor(code, game_id, edit["values"] if edit is not None else None)
    if game_id in {"bl3", "ttwl"}:
        from engines import oak_items
        return oak_items.part_editor(code, game_id, edit)
    if game_id == "bl4":
        from engines import bl4_serial
        return bl4_serial.part_editor(code, (edit or {}).get("values"), guided=(edit or {}).get("guided"),
                                      structured=edit if (edit or {}).get("groups") is not None else None)
    raise ValueError("Parts editing is unavailable for this format")


def item_draft(game, code, edit=None):
    """Decode or re-encode an unsaved gear draft without opening an inventory."""
    if game=="bl1":
        from engines.bl1_gear import parse, build_gear, ITEM_SLOTS, WEAPON_SLOTS
        from dataclasses import replace
        source = parse(code) if code else None
        if edit is None:
            if not source:
                raise ValueError("Paste a Borderlands item code or WillowTree item text.")
            slots = WEAPON_SLOTS if source.kind=="weapon" else ITEM_SLOTS
            fields = [dict(label=slot,value=value) for slot,value in zip(slots,source.parts)]
            model = get_engine("bl1").gear_fields(source,fields,[],"backpack")
            return dict(ok=True,code=source.code(),gear_kind=source.kind,**model)
        gear = build_gear(edit["values"],source.kind if source else edit.get("kind"))
        if source:
            gear=replace(gear,junk=source.junk,locked=source.locked)
        return dict(ok=True,code=gear.code())
    if game=="bl4" and isinstance(code,str) and 0<len(code)<=8192:
        result=_serial_editor(game,code,edit)
        if edit is None:
            return {"ok":True,"code":code,**result}
        from engines.bl4_serial import deserialize_serial
        if not deserialize_serial(result).get("complete"):
            raise ValueError("This item could not be decoded after editing.")
        return {"ok":True,"code":result}
    if game not in {"bl2","tps","aodk","bl3","ttwl"} or not isinstance(code,str) or not 0<len(code)<=8192:
        raise ValueError("Choose a supported gear code for this game.")
    if edit is None:
        return {"ok": True, "code":code, **_serial_editor(game,code)}
    if not isinstance(edit,dict):
        raise ValueError("Choose the parts to include in this item.")
    try:
        result = _serial_editor(game,code,edit)
        if game in {"bl2","tps","aodk"}:
            from engines import willow_items
            codec = willow_items.serial_codec(game)
            _, values, _ = codec.unwrap_item(willow_items.validated_code(result,game))
            if game=="aodk" and not all(1<=v<=35 for v in values[4:6]):
                raise ValueError("Choose a grade and game stage from 1 to 35 for Dragon Keep.")
        else:
            from engines import oak_items
            oak_items.validated_code(result,game)
    except (TypeError, KeyError, IndexError, StopIteration) as exc:
        raise ValueError("Some parts are missing. Choose a part from the list for each slot.") from exc
    return {"ok": True, "code":result}


def item_editor(game_id, path, bag, index, user_id):
    row = _selected_item(game_id, path, bag, index, user_id)
    code = row.get("code") or row.get("serial")
    if not code:
        raise ValueError("Select an occupied inventory slot")
    if game_id == "bl1":
        model = get_engine(game_id).item_editor(Path(path).read_bytes(), bag, index)
    else:
        model = _serial_editor(game_id, code)
    return {"ok": True, **model, "code": code, "name": row.get("name") or "Item"}


def bl1_gear_template(kind, bag):
    from engines.bl1_gear import Gear, ITEM_SLOTS, WEAPON_SLOTS

    if kind not in {"weapon", "item"}:
        raise ValueError("Choose a weapon or item type")
    slots = WEAPON_SLOTS if kind == "weapon" else ITEM_SLOTS
    gear = Gear(tuple("None" for _ in slots), int(kind == "item"), 1 << 16)
    fields = [{"label": label, "value": part} for label, part in zip(slots, gear.parts)]
    return {"ok": True, "name": f"Build a {kind}", **get_engine("bl1").gear_fields(gear, fields, [], bag)}


def item_bags(game_id: str, kind: str = "") -> list[str]:
    eng = get_engine(game_id)
    if kind:
        return eng.bags_for_kind(kind)
    return list(getattr(eng, "item_bags", ("backpack",)))


def sibling_profile(game_id: str, path: str) -> dict[str, Any]:
    eng = get_engine(game_id)
    sib = eng.find_sibling_profile(Path(path))
    return {"ok": bool(sib), "path": str(sib) if sib else ""}


def inspect_cosmetics(game_id: str, path: str, user_id: str = "") -> dict[str, Any]:
    return get_engine(game_id).inspect_cosmetics(Path(path), user_id=user_id)


def apply_cosmetics(game_id: str, path: str, actions: dict[str, Any], user_id: str = "") -> dict[str, Any]:
    return _edit(game_id, path, "apply_cosmetics", actions, user_id)


def read_profile(game_id: str, path: str, user_id: str) -> dict:
    from engines.profile_editor import profile_fields

    engine = get_engine(game_id)
    target = Path(path)
    if game_id == "bl4":
        marker = _read_work_marker(target, game_id) or {}
        user_id = engine._userid_from_path(Path(marker.get("source") or target), user_id or marker.get("user_id", ""))
    return {"ok": True, "fields": profile_fields(engine, target, user_id)}


def apply_profile(game_id: str, path: str, actions: dict, user_id: str) -> dict:
    return _edit(game_id, path, "apply_profile", actions, user_id)


def install_replace(game_id: str, working: str, source: str, user_id: str = "") -> dict[str, Any]:
    src_live = Path(source).resolve(strict=True)
    work = Path(working).resolve(strict=True)
    if work.parent.parent != EXPORTS.resolve():
        return {"ok": False, "error": "Open a save to edit before you Install."}
    with _WRITE_LOCK:
        marker_path = work.parent / "marker.json"
        marker = json.loads(marker_path.read_text(encoding="utf-8"))
        if (marker["game"] != game_id or Path(marker["working"]).resolve() != work
                or Path(marker["source"]).resolve() != src_live):
            return {"ok": False, "error": "These edits belong to a different save."}
        engine = get_engine(game_id)
        if game_id == "bl4":
            user_id = engine._userid_from_path(src_live, user_id)
        insp = engine.inspect(work, user_id=user_id)
        if not insp.ok:
            return {"ok": False, "error": insp.error or "Your edits did not pass their check. Nothing was installed."}
        source_hash = sha256_file(src_live)
        work_hash = sha256_file(work)
        if marker.get("package"):
            package = marker["package"]
            if package.get("kind") == "stfs":
                from engines.stfs_package import write_back
            else:
                from engines.ps3_package import write_back

            written = write_back(work, package)
            marker["source_sha256"] = work_hash
            marker_path.write_text(json.dumps(marker, indent=2), encoding="utf-8")
            label = "Xbox 360" if package.get("kind") == "stfs" else "PlayStation 3"
            notes = [
                f"Saved a new {label} file to {written['package']}",
                "The original file was not changed.",
            ]
            if package.get("kind") == "stfs" and not written.get("signed"):
                notes.append("Some consoles only accept this file after you sign it with your own Xbox 360 save tool.")
            return {
                "ok": True,
                "installed": written["package"],
                "package": written["package"],
                "changes": notes,
            }
        if source_hash == work_hash:
            return {"ok": False, "error": "Your save already has these edits."}
        if source_hash != marker["source_sha256"]:
            return {"ok": False, "error": "The original save has changed. Open it again before you Install."}
        backup = backup_tree(src_live, BACKUPS, f"{game_id}-{src_live.stem}")
        if sha256_file(backup / src_live.name) != source_hash or sha256_file(src_live) != source_hash:
            return {"ok": False, "error": "The original save changed while it was being backed up. Try again.", "backup": str(backup)}
        vault_entry = None
        try:
            from engines import backup_vault

            vault_entry = backup_vault.register(
                game=game_id,
                source=src_live,
                backup_dir=backup,
                label=f"{game_id.upper()} · {src_live.name}",
                reason="install",
            ).get("entry")
        except Exception:
            vault_entry = None
        atomic_replace_file(work, src_live)
        marker["source_sha256"] = work_hash
        marker_path.write_text(json.dumps(marker, indent=2), encoding="utf-8")
        try:
            from engines import vault_timeline

            vault_timeline.record(
                kind="install",
                game=game_id,
                summary=f"Installed your edits to {src_live.name}",
                source=str(src_live),
                working=str(work),
                details={"backup": str(backup), "vaultEntryId": (vault_entry or {}).get("id")},
            )
        except Exception:
            pass
        return {
            "ok": True,
            "backup": str(backup),
            "vaultEntry": vault_entry,
            "installed": str(src_live),
            "changes": [f"Installed to {src_live}", f"Your old save was backed up to {backup}"],
        }


def apply_tps_fusion(target: str, donor: str, layers=None) -> dict[str, Any]:
    work = Path(target).resolve()
    if not _read_work_marker(work, "tps"):
        return {"ok": False, "error": "Open a character to edit before using Fusion."}
    return _edit("tps", str(work), "apply_fusion", {"donor": donor, "layers": layers}, "")


def apply_xp_runs(
    game_id: str,
    target: str,
    preset: str,
    *,
    playthrough: int = 0,
    level: int | None = None,
    user_id: str = "",
) -> dict[str, Any]:
    from engines import xp_runs

    work = Path(target).resolve()
    if not _read_work_marker(work, game_id):
        return {"ok": False, "error": "Open a character to edit before using XP Runs."}
    marker = _read_work_marker(work, game_id)
    with _WRITE_LOCK, tempfile.TemporaryDirectory(dir=work.parent) as folder:
        copy = Path(folder) / work.name
        shutil.copy2(work, copy)
        history = WorkingHistory(work, sha256_file(copy)) if marker else None
        response = xp_runs.apply(
            game_id,
            copy,
            preset,
            playthrough=playthrough,
            level=level,
            user_id=user_id,
        )
        if response.get("ok"):
            check = get_engine(game_id).inspect(copy, user_id=user_id)
            if not check.ok:
                return {"ok": False, "error": check.error or "The edited save could not be opened again."}
            plan = response.get("xpRuns") or {}
            label = plan.get("summary") or f"XP Runs · {preset}"
            if history:
                try:
                    history.commit(copy, label)
                except (OSError, ValueError) as exc:
                    return {"ok": False, "error": str(exc)}
                response["working_copy"] = _work_status(work, marker)
            else:
                atomic_replace_file(copy, work)
            response["changes"] = [label, *(response.get("changes") or [])]
            try:
                from engines import vault_timeline

                vault_timeline.record(
                    kind="xp-runs",
                    game=game_id,
                    summary=label,
                    source=str(marker.get("source") or ""),
                    working=str(work),
                    details={"preset": preset, "steps": (plan.get("steps") or [])},
                )
            except Exception:
                pass
        return response


def apply_hybrid(
    game_id: str,
    target: str,
    donor: str,
    layers: list | None = None,
    user_id: str = "",
    *,
    kind: str = "character",
) -> dict[str, Any]:
    from engines import hybrid_builder

    work = Path(target).resolve()
    if not _read_work_marker(work, game_id):
        return {"ok": False, "error": "Open a save to edit before copying from another one."}
    marker = _read_work_marker(work, game_id)
    apply_fn = hybrid_builder.apply_profile if str(kind or "").casefold() == "profile" else hybrid_builder.apply
    label_kind = "Profile transfer" if str(kind or "").casefold() == "profile" else "Character transfer"
    with _WRITE_LOCK, tempfile.TemporaryDirectory(dir=work.parent) as folder:
        copy = Path(folder) / work.name
        shutil.copy2(work, copy)
        history = WorkingHistory(work, sha256_file(copy)) if marker else None
        response = apply_fn(game_id, copy, donor, layers=layers, user_id=user_id)
        if response.get("ok"):
            check = get_engine(game_id).inspect(copy, user_id=user_id)
            if not check.ok:
                return {"ok": False, "error": check.error or "The edited save could not be opened again."}
            plan = response.get("hybrid") or {}
            label = (
                f"{label_kind} · {(plan.get('donor') or {}).get('name') or Path(donor).stem} → "
                f"{(plan.get('target') or {}).get('name') or work.stem}"
            )
            if history:
                try:
                    history.commit(copy, label)
                except (OSError, ValueError) as exc:
                    return {"ok": False, "error": str(exc)}
                response["working_copy"] = _work_status(work, marker)
            else:
                atomic_replace_file(copy, work)
            response["changes"] = [label, *(response.get("changes") or [])]
            try:
                from engines import vault_timeline

                vault_timeline.record(
                    kind="hybrid-profile" if label_kind.startswith("Profile") else "hybrid",
                    game=game_id,
                    summary=label,
                    source=str(donor),
                    working=str(work),
                    details={"layers": plan.get("layers"), "steps": plan.get("steps")},
                )
            except Exception:
                pass
        return response


def apply_ttwl_visage(path: str, changes: dict) -> dict[str, Any]:
    work = Path(path).resolve()
    if not _read_work_marker(work, "ttwl"):
        return {"ok": False, "error": "Open a character to edit before using Visage."}
    return _edit("ttwl", str(work), "apply_visage", changes, "")


def stage_vault_restore(game_id: str, source: str, entry_id: str, user_id: str = "") -> dict[str, Any]:
    """Stage a Backup Vault generation onto a working copy as one undoable history step."""
    from engines import backup_vault

    live = Path(source).resolve(strict=True)
    candidate = backup_vault.resolve_backup_path(entry_id)
    with _WRITE_LOCK:
        if live == candidate:
            return {"ok": False, "error": "Choose a backup, not your real save."}
        engine = get_engine(game_id)
        if game_id == "bl4":
            user_id = engine._userid_from_path(live, user_id)
        with tempfile.TemporaryDirectory(dir=ensure_dir(EXPORTS)) as folder:
            staged = Path(folder) / live.name
            shutil.copy2(candidate, staged)
            check = engine.inspect(staged, user_id=user_id)
            if not check.ok:
                return {"ok": False, "error": check.error or "The backup did not pass its check."}
            # Prefer an existing working copy for this source; otherwise open one.
            result = None
            for marker_path in EXPORTS.glob("*/marker.json"):
                try:
                    marker = json.loads(marker_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    continue
                if marker.get("game") != game_id:
                    continue
                if Path(marker.get("source") or "").resolve() != live:
                    continue
                work = Path(marker.get("working") or "")
                if work.is_file():
                    result = {"ok": True, "working": str(work), "marker": marker}
                    break
            if result is None:
                result = open_working_copy(game_id, str(live), user_id=user_id)
                if not result.get("ok"):
                    return result
            work = Path(result["working"])
            marker = result.get("marker") or _read_work_marker(work, game_id)
            if not marker:
                return {"ok": False, "error": "Open a save to edit before restoring a backup."}
            label = f"Restored backup · {candidate.name}"
            WorkingHistory(work, sha256_file(work)).commit(staged, label)
            try:
                from engines import vault_timeline

                vault_timeline.record(
                    kind="backup-restore",
                    game=game_id,
                    summary=label,
                    source=str(live),
                    working=str(work),
                    details={"entryId": entry_id},
                )
            except Exception:
                pass
            out = {
                "ok": True,
                "working": str(work),
                "marker": marker,
                "entryId": entry_id,
                "changes": [label],
                "working_copy": _work_status(work, marker),
            }
            return out


def apply_party_sync(
    game_id: str,
    target: str,
    donor: str,
    policies: list | None = None,
    user_id: str = "",
) -> dict[str, Any]:
    from engines import party_sync

    work = Path(target).resolve()
    if not _read_work_marker(work, game_id):
        return {"ok": False, "error": "Open a character to edit before using Party Sync."}
    plan = party_sync.preview(game_id, donor, work, policies=policies, user_id=user_id)
    engine = get_engine(game_id)
    marker = _read_work_marker(work, game_id)
    if game_id == "bl4":
        source = Path(marker["source"]) if marker else work
        user_id = engine._userid_from_path(source, user_id or (marker or {}).get("user_id", ""))
    with _WRITE_LOCK, tempfile.TemporaryDirectory(dir=work.parent) as folder:
        copy = Path(folder) / work.name
        shutil.copy2(work, copy)
        history = WorkingHistory(work, sha256_file(copy)) if marker else None
        result = engine.apply_simple(copy, plan["actions"], user_id=user_id)
        response = result.to_dict()
        if result.ok:
            check = engine.inspect(copy, user_id=user_id)
            if not check.ok:
                return {"ok": False, "error": check.error or "The edited save could not be opened again."}
            label = f"Party Sync · {plan['donor'].get('name')} → {plan['target'].get('name')}"
            if history:
                try:
                    history.commit(copy, label)
                except (OSError, ValueError) as exc:
                    return {"ok": False, "error": str(exc)}
                response["working_copy"] = _work_status(work, marker)
            else:
                atomic_replace_file(copy, work)
            response["changes"] = [label, *(result.changes or [])]
            response["partySync"] = plan
            try:
                from engines import vault_timeline

                vault_timeline.record(
                    kind="party-sync",
                    game=game_id,
                    summary=label,
                    source=str(donor),
                    working=str(work),
                    details={"policies": plan.get("policies"), "steps": plan.get("steps")},
                )
            except Exception:
                pass
        return response


def apply_recipe(game_id: str, path: str, recipe_id: str, user_id: str = "") -> dict[str, Any]:
    from engines import recipe_bench

    work = Path(path).resolve()
    if not _read_work_marker(work, game_id):
        return {"ok": False, "error": "Open a save to edit before applying a recipe."}
    plan = recipe_bench.patch_for_apply(recipe_id, game=game_id)
    # One history commit via apply_simple with a recipe-leading change label.
    target = work
    engine = get_engine(game_id)
    marker = _read_work_marker(target, game_id)
    if game_id == "bl4":
        source = Path(marker["source"]) if marker else target
        user_id = engine._userid_from_path(source, user_id or (marker or {}).get("user_id", ""))
    with _WRITE_LOCK, tempfile.TemporaryDirectory(dir=target.parent) as folder:
        copy = Path(folder) / target.name
        shutil.copy2(target, copy)
        history = WorkingHistory(target, sha256_file(copy)) if marker else None
        result = engine.apply_simple(copy, plan["actions"], user_id=user_id)
        response = result.to_dict()
        if result.ok:
            check = engine.inspect(copy, user_id=user_id)
            if not check.ok:
                return {"ok": False, "error": check.error or "The edited save could not be opened again."}
            if history:
                label = plan["label"]
                try:
                    history.commit(copy, label)
                except (OSError, ValueError) as exc:
                    return {"ok": False, "error": str(exc)}
                response["working_copy"] = _work_status(target, marker)
                response["changes"] = [label, *(result.changes or [])]
            else:
                atomic_replace_file(copy, target)
            response["recipe"] = plan["recipe"]
            try:
                from engines import vault_timeline

                vault_timeline.record(
                    kind="recipe",
                    game=game_id,
                    summary=plan["label"],
                    working=str(target),
                    details={"recipeId": recipe_id},
                )
            except Exception:
                pass
        return response


def convert_save(game_id: str, src: str, dest: str, from_id: str, to_id: str, mode: str = "") -> dict[str, Any]:
    source = Path(src)
    destination = Path(dest)
    result = get_engine(game_id).convert(source, destination, from_id=from_id, to_id=to_id, mode=mode).to_dict()
    if result.get("ok"):
        try:
            result["source_sha256"] = sha256_file(source)
        except OSError:
            result["source_sha256"] = ""
        try:
            result["dest_sha256"] = sha256_file(destination)
        except OSError:
            result["dest_sha256"] = ""
    return result


def export_save(game_id: str, working: str, destination: str, user_id: str) -> dict:
    work = Path(working).resolve(strict=True)
    target = Path(destination).resolve()
    if work.parent.parent != EXPORTS.resolve():
        return {"ok": False, "error": "Open a save to edit before exporting"}
    with _WRITE_LOCK:
        marker = json.loads((work.parent / "marker.json").read_text(encoding="utf-8"))
        if target in {work, Path(marker["source"]).resolve()}:
            return {"ok": False, "error": "Choose a new file name. To replace the original save, use Install."}
        if target.exists():
            return {"ok": False, "error": "Choose a file name that isn't already used"}
        if marker["game"] != game_id or Path(marker["working"]).resolve() != work:
            return {"ok": False, "error": "These edits belong to a different save."}
        if game_id in {"bl1", "bl2", "tps"} and work.name.lower() == "profile.bin" and target.name.lower() != "profile.bin":
            return {"ok": False, "error": "Export this account profile as profile.bin in a different folder"}
        engine = get_engine(game_id)
        if game_id == "bl4":
            user_id = engine._userid_from_path(Path(marker["source"]), user_id)
        result = engine.inspect(work, user_id=user_id)
        if not result.ok:
            return {"ok": False, "error": result.error}
        atomic_replace_file(work, target)
        return {"ok": True, "path": str(target)}


def advanced_fields(body):
    from engines.advanced_fields import fields
    try:
        game=body["game"]
        target=Path(body["path"]).resolve(strict=True)
        marker=_read_work_marker(target,game)
        if not marker:raise ValueError("Open a Studio working copy before editing fields.")
        if "hexOffset" in body:
            with _WRITE_LOCK, target.open("rb") as stream:
                size=stream.seek(0,2)
                offset=min(max(0,int(body["hexOffset"])),max(0,size-1))//16*16
                stream.seek(offset)
                return dict(ok=True,offset=offset,size=size,hex=stream.read(512).hex())
        engine=get_engine(game)
        uid=body.get("user_id","")
        if game=="bl4":uid=engine._userid_from_path(Path(marker["source"]),uid or marker.get("user_id",""))
        with _WRITE_LOCK:
            rev=sha256_file(target)
            changes=body.get("changes")
            info=engine.inspect(target,user_id=uid)
            if not info.ok or info.summary.get("kind")=="profile":raise ValueError("Use a supported character working copy.")
            if body.get("collections"):
                from engines.advanced_lists import project
                op=body.get("operation")
                if op is None:return dict(ok=True,revision=rev,collections=project(engine,game,target,uid))
                if body.get("revision")!=rev:raise ValueError("The character changed. Reopen Collections before applying edits.")
                with tempfile.TemporaryDirectory(dir=target.parent) as folder:
                    copy=Path(folder)/target.name
                    shutil.copy2(target,copy)
                    history=WorkingHistory(target,rev)
                    key,expected=project(engine,game,copy,uid,op)
                    if not engine.inspect(copy,user_id=uid).ok:raise ValueError("The changed character did not reopen.")
                    actual=project(engine,game,copy,uid)
                    if actual[key]["rows"]!=expected:raise ValueError("Collection verification failed. No changes saved.")
                    if sha256_file(target)!=rev:raise ValueError("Working copy changed during validation.")
                    label=("Add to " if op["action"]=="add" else "Remove from ")+key
                    history.commit(copy,label)
                    return dict(ok=True,changes=[label],working_copy=_work_status(target,marker))
            if changes is None:return dict(ok=True,revision=rev,rows=fields(engine,game,target,uid))
            if not isinstance(changes,dict) or not 1<=len(changes)<=200:raise ValueError("Apply 1 to 200 changes at a time.")
            if body.get("revision")!=rev:raise ValueError("The save changed. Reopen Advanced before applying edits.")
            with tempfile.TemporaryDirectory(dir=target.parent) as folder:
                copy=Path(folder)/target.name
                shutil.copy2(target,copy)
                history=WorkingHistory(target,rev)
                fields(engine,game,copy,uid,changes)
                check=engine.inspect(copy,user_id=uid)
                if not check.ok:raise ValueError("The edited character could not be reopened. Changes discarded.")
                after={r["path"]:r for r in fields(engine,game,copy,uid)}
                for name,value in changes.items():
                    row=after.get(name)
                    if row and row["kind"]=="float":
                        import math
                        if math.isclose(float(row["value"]),float(value),rel_tol=1e-6):continue
                    if not row or row["value"]!=value:raise ValueError("Value did not round-trip exactly for "+name+". Check type and formatting.")
                if sha256_file(target)!=rev:raise ValueError("Working copy changed during validation.")
                label=f"Advanced edit · {len(changes)} fields"
                history.commit(copy,label)
                return dict(ok=True,changes=[label],working_copy=_work_status(target,marker))
    except Exception as exc:
        return dict(ok=False,error=str(exc) or "Could not read the selected fields.")
