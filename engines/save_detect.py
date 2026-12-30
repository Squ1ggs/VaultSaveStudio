"""Identify which Borderlands game wrote a save.

Willow BL2, TPS, and Dragon Keep files share a wrapper, so a successful open
is not enough. Detection uses container type, class, maps, level, and folder.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

TITLES = {
    "bl1": "Borderlands",
    "bl2": "Borderlands 2",
    "aodk": "Assault on Dragon Keep",
    "tps": "The Pre-Sequel",
    "bl3": "Borderlands 3",
    "ttwl": "Wonderlands",
    "bl4": "Borderlands 4",
}

# Folder and title text. Dragon Keep is checked before Wonderlands because the
# Xbox title string contains both names.
_PATH_HINTS = (
    ("aodk", ("dragon keep", "assault on dragon", "pawpaw", "1807962365", "\\aodk\\")),
    ("ttwl", ("wonderlands", "1750701033", "\\ttwl\\")),
    ("tps", ("pre-sequel", "presequel", "pre sequel", "1246613109", "\\tps\\", "tps_local")),
    ("bl3", ("borderlands 3", "756981192")),
    ("bl4", ("borderlands 4",)),
    ("bl2", ("borderlands 2", "1204533074")),
    ("bl1", ("borderlands game of the year", "borderlands\\savedata", "borderlands/savedata", "366337421", "\\bl1\\")),
)

_INSTALL_ROOTS = {
    "bl2": (
        Path(r"B:\SteamLibrary\steamapps\common\Borderlands 2"),
        Path(r"C:\Program Files (x86)\Steam\steamapps\common\Borderlands 2"),
    ),
    "aodk": (
        Path(r"B:\SteamLibrary\steamapps\common\Pawpaw"),
        Path(r"C:\Program Files (x86)\Steam\steamapps\common\Pawpaw"),
    ),
    "tps": (
        Path(r"B:\SteamLibrary\steamapps\common\BorderlandsPreSequel"),
        Path(r"C:\Program Files (x86)\Steam\steamapps\common\BorderlandsPreSequel"),
    ),
}

_FALLBACK_MAPS = {
    "bl2": {"Sanctuary_P", "SouthernShelf_P", "Fyrestone_P", "Grass_P", "Fridge_P", "Caverns_P"},
    "aodk": set(),
    "tps": {"Moon_P", "Access_P", "Outlands_P", "Meriff_P", "JacksOffice_P"},
}


def _norm(path: Path | str) -> str:
    return str(path).replace("/", "\\").casefold()


def path_game(path: Path | str) -> str | None:
    blob = _norm(path)
    for game, needles in _PATH_HINTS:
        if any(needle in blob for needle in needles):
            return game
    return None


@lru_cache(maxsize=1)
def _map_sets() -> dict[str, set[str]]:
    found = {game: set(maps) for game, maps in _FALLBACK_MAPS.items()}
    for game, roots in _INSTALL_ROOTS.items():
        for root in roots:
            cooked = root / "WillowGame" / "CookedPCConsole"
            if not cooked.is_dir():
                continue
            search_roots = [cooked, root / "DLC", root / "WillowGame" / "DLC"]
            for folder in search_roots:
                if not folder.is_dir():
                    continue
                for package in folder.rglob("*_P.upk"):
                    found[game].add(package.stem)
            break
    return found


def _willow_player(path: Path) -> dict[int, Any] | None:
    try:
        from engines.willow_wire import decode_player, read_protobuf

        return read_protobuf(decode_player(path.read_bytes()))
    except Exception:
        return None


def _strings(obj: Any, out: set[str]) -> None:
    if isinstance(obj, dict):
        for value in obj.values():
            _strings(value, out)
    elif isinstance(obj, list):
        for value in obj:
            _strings(value, out)
    elif isinstance(obj, (bytes, bytearray)):
        try:
            text = bytes(obj).decode("utf-8")
        except Exception:
            return
        if text.isprintable() and len(text) > 3:
            out.add(text)


def _result(games: list[str], *, certain: bool, reason: str, path: Path) -> dict[str, Any]:
    games = [game for game in games if game in TITLES]
    return {
        "ok": True,
        "path": str(path),
        "game": games[0] if len(games) == 1 else None,
        "games": games,
        "certain": bool(certain and len(games) == 1),
        "label": TITLES[games[0]] if len(games) == 1 else " or ".join(TITLES[game] for game in games),
        "reason": reason,
    }


def identify(path: str | Path) -> dict[str, Any]:
    target = Path(path)
    if not target.exists():
        raise ValueError("Choose a save file to check.")
    hinted = path_game(target)
    name = target.name.casefold()

    from engines.playstation import describe

    package = describe(target)
    if package:
        games = [package["game"]] if package.get("game") else list(package.get("games") or [])
        if package["kind"] == "ps3-package":
            label = TITLES.get(games[0], "this game") if len(games) == 1 else "PlayStation 3"
            return _result(games, certain=len(games) == 1, reason=f"This is a PlayStation 3 {label} save.", path=target)
        if package["kind"] == "xbox360-stfs":
            label = TITLES.get(games[0], "this game") if len(games) == 1 else "Xbox 360"
            return _result(games, certain=len(games) == 1, reason=f"This is an Xbox 360 {label} save.", path=target)
        if str(package.get("kind") or "").startswith("vita"):
            return _result(["bl2"], certain=True, reason="This is a PlayStation Vita Borderlands 2 save.", path=target)
        label = TITLES.get(games[0], "PlayStation 4") if len(games) == 1 else "PlayStation 4"
        return _result(games, certain=len(games) == 1, reason=f"This is a locked {label} save.", path=target)
    if not target.is_file():
        raise ValueError("Choose a save file to check.")

    if name == "arbutususerprofile.dat":
        return _result(["tps"], certain=True, reason="This profile file belongs to The Pre-Sequel.", path=target)

    from engines.willow_profile import is_profile_path

    if is_profile_path(target):
        if hinted in {"bl1", "bl2", "aodk", "tps", "bl3", "ttwl", "bl4"}:
            return _result([hinted], certain=True, reason=f"The folder belongs to {TITLES[hinted]}.", path=target)
        from engines.registry import get_engine

        opened = [game for game in ("bl1", "bl2", "aodk", "tps", "bl3", "ttwl", "bl4") if get_engine(game).inspect(target).ok]
        willow = [game for game in opened if game in {"bl2", "aodk", "tps"}]
        if opened == ["bl1"] or opened == ["bl3"] or opened == ["ttwl"] or opened == ["bl4"] or opened == ["tps"]:
            return _result(opened, certain=True, reason=f"This profile opens as {TITLES[opened[0]]}.", path=target)
        if set(willow) == {"bl2", "aodk"} or set(opened) <= {"bl2", "aodk"}:
            return _result(["bl2", "aodk"], certain=False, reason="This profile can belong to Borderlands 2 or Dragon Keep.", path=target)
        if opened:
            return _result(opened, certain=len(opened) == 1, reason="Studio compared this profile with each game.", path=target)
        return _result([], certain=False, reason="Studio could not tell which game wrote this profile.", path=target)

    from engines.platform_playbooks import detect

    report = detect(target)
    kind = str(report.get("kind") or "")
    games = [str(game) for game in (report.get("games") or [])]

    if kind.startswith("bl1") or games == ["bl1"]:
        return _result(["bl1"], certain=True, reason="This is a Borderlands 1 save.", path=target)
    if kind in {"ps3-package", "ps3-save", "ps3-param"} or kind.startswith("ps4"):
        found = games or ([hinted] if hinted else [])
        if kind.startswith("ps4") or kind == "ps4-sealed":
            return _result(found, certain=len(found) == 1, reason="This is a PlayStation 4 save package.", path=target)
        return _result(found, certain=len(found) == 1, reason="This is a PlayStation 3 save.", path=target)
    if kind.startswith("bl4") and kind != "possible-bl4-encrypted":
        return _result(["bl4"], certain=True, reason="This is a Borderlands 4 save.", path=target)
    if kind == "possible-bl4-encrypted" or games == ["bl4"]:
        return _result(["bl4"], certain=False, reason="This file might be a Borderlands 4 save.", path=target)
    if games == ["bl3"] or kind in {"bl3-ps4", "bl3-switch", "bl3-ps4-unsupported"}:
        return _result(["bl3"], certain=True, reason="This is a Borderlands 3 save.", path=target)
    if games == ["ttwl"]:
        return _result(["ttwl"], certain=True, reason="This is a Wonderlands save.", path=target)
    if set(games) == {"bl3", "ttwl"} or kind == "gvas-oak":
        from engines.registry import get_engine

        opened = [game for game in ("bl3", "ttwl") if get_engine(game).inspect(target).ok]
        if len(opened) == 1:
            return _result(opened, certain=True, reason=f"This save opens as {TITLES[opened[0]]}.", path=target)
        if hinted in {"bl3", "ttwl"}:
            return _result([hinted], certain=True, reason=f"The folder belongs to {TITLES[hinted]}.", path=target)
        return _result(opened or ["bl3", "ttwl"], certain=False, reason="This save could be from Borderlands 3 or Wonderlands.", path=target)

    player = _willow_player(target)
    if player is None and "profile" not in name and name != "profile.bin":
        if hinted:
            return _result([hinted], certain=False, reason=f"The folder looks like {TITLES[hinted]}.", path=target)
        return _result([], certain=False, reason="Studio could not tell which game wrote this file.", path=target)

    if player is None:
        if hinted in {"bl2", "aodk", "tps"}:
            return _result([hinted], certain=True, reason=f"The folder belongs to {TITLES[hinted]}.", path=target)
        return _result(["bl2", "aodk"], certain=False, reason="This profile can belong to Borderlands 2 or Dragon Keep.", path=target)

    from engines.willow_classes import CLASS_PATHS

    klass = player.get(1, [[2, b""]])[0][1]
    if isinstance(klass, bytes):
        klass = klass.decode("utf-8", "replace")
    level = player.get(2, [[0, 1]])[0][1]
    try:
        level = int(level)
    except (TypeError, ValueError):
        level = 0
    texts: set[str] = set()
    _strings(player, texts)
    maps = {text for text in texts if text.endswith("_P")}
    map_sets = _map_sets()
    tps_only = map_sets["tps"] - map_sets["bl2"] - map_sets["aodk"]
    bl2_only = map_sets["bl2"] - map_sets["aodk"] - map_sets["tps"]
    aodk_only = map_sets["aodk"] - map_sets["bl2"] - map_sets["tps"]

    if klass in CLASS_PATHS["tps"] or maps & tps_only:
        return _result(["tps"], certain=True, reason="This character belongs to The Pre-Sequel.", path=target)

    raw = target.read_bytes()[:4]
    xbox_aodk = raw[:3] == b"PSG" and klass in CLASS_PATHS["bl2"] and level <= 35
    if maps & bl2_only or level > 35:
        return _result(["bl2"], certain=True, reason="This character belongs to Borderlands 2.", path=target)
    if maps & aodk_only or xbox_aodk:
        return _result(["aodk"], certain=True, reason="This character belongs to Assault on Dragon Keep.", path=target)
    if hinted in {"bl2", "aodk", "tps"}:
        return _result([hinted], certain=True, reason=f"The folder belongs to {TITLES[hinted]}.", path=target)
    if klass in CLASS_PATHS["bl2"] and level <= 35:
        return _result(
            ["bl2", "aodk"],
            certain=False,
            reason="This save could be from Borderlands 2 or Dragon Keep. Choose the game that wrote it.",
            path=target,
        )
    return _result(["bl2", "aodk", "tps"], certain=False, reason="Studio could not tell which game wrote this save.", path=target)


def identify_folder(folder: str | Path) -> dict[str, Any]:
    root = Path(folder)
    if not root.is_dir():
        raise ValueError("Choose a save folder to check.")
    hinted = path_game(root)
    from engines.playstation import describe

    package = describe(root)
    if package:
        games = [package["game"]] if package.get("game") else list(package.get("games") or [])
        if package["kind"] == "ps3-package":
            return _result(games, certain=len(games) == 1, reason="This folder is a PlayStation 3 save.", path=root)
        return _result(games, certain=len(games) == 1, reason="This folder is a locked PlayStation 4 save.", path=root)
    samples: list[Path] = []
    for pattern in ("*.sav", "*.bin", "profile.bin", "ArbutusUserProfile.dat", "*/*.sav", "*/*.bin", "*/profile.bin", "*/ArbutusUserProfile.dat"):
        samples.extend(sorted(root.glob(pattern))[:4])
        if len(samples) >= 8:
            break
    votes: dict[str, int] = {}
    uncertain = False
    for sample in samples[:6]:
        try:
            report = identify(sample)
        except Exception:
            continue
        if report.get("game"):
            votes[report["game"]] = votes.get(report["game"], 0) + 1
        elif report.get("games"):
            uncertain = True
    if votes:
        game = max(votes, key=votes.get)
        if hinted and hinted != game:
            return _result([game], certain=True, reason=f"The saves in this folder belong to {TITLES[game]}.", path=root)
        return _result([game], certain=True, reason=f"The saves in this folder belong to {TITLES[game]}.", path=root)
    if hinted:
        return _result([hinted], certain=not uncertain, reason=f"The folder belongs to {TITLES[hinted]}.", path=root)
    return _result([], certain=False, reason="Studio could not tell which game this folder belongs to.", path=root)
