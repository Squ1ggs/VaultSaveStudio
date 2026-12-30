"""Harvest item codes from real saves into Starter Library 'My saves' packs.

Scans discovered game folders, Backup Vault / Exports copies, and any extra folders
Curated local packs. Validates codes, drops modded/broken, de-dupes against existing packs,
levels BL4 to 70, and writes refreshable packs beside the app.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import time
from collections import Counter
from pathlib import Path
from typing import Any, Iterable

from config import BACKUPS, EXPORTS, ROOT

from . import starter_library
from .registry import GAMES, get_engine

USER_PACK_DIR = ROOT / "StarterLibraryUser"
PACK_ID_PREFIX = "my-saves"
SOURCE_KIND = "mysaves"
SOURCE_LABEL = "My saves"
SOURCE_TAG = "From your saves"

SAVE_GLOBS = (
    "*.sav",
    "*.Sav",
    "*.SAV",
    "*.sav.bak",
    "*.sav.old",
    "*.bak",
    "profile.bin",
    "Profile.bin",
    "profile.sav",
    "Profile.sav",
)

# Hard Provenance Guard signatures — keep these out of My saves.
_HARD_MODDED_MARKERS = (
    "Normal items have",
    "The same part is used too many times",
    "Has more than one Mayhem level",
)


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _entry_id(*parts: str) -> str:
    digest = hashlib.sha1("|".join(parts).encode("utf-8", errors="ignore")).hexdigest()
    return digest[:16]


def _ensure_user_dir() -> Path:
    USER_PACK_DIR.mkdir(parents=True, exist_ok=True)
    return USER_PACK_DIR


def user_pack_path(game: str) -> Path:
    return _ensure_user_dir() / f"{PACK_ID_PREFIX}-{str(game).casefold()}.json"


def _existing_serials(game: str, *, exclude_mysaves: bool = True) -> set[str]:
    seen: set[str] = set()
    for pack in starter_library.packs_for_game(game):
        if exclude_mysaves and pack.get("sourceKind") == SOURCE_KIND:
            continue
        for entry in pack.get("entries") or []:
            serial = str(entry.get("serial") or "").strip().casefold()
            if serial:
                seen.add(serial)
    return seen


def _guess_game_from_path(path: Path) -> str | None:
    text = str(path).casefold().replace("/", "\\")
    rules = (
        ("assault on dragon keep", "aodk"),
        ("dragon keep", "aodk"),
        ("\\aodk\\", "aodk"),
        ("wonderlands", "ttwl"),
        ("borderlands 4", "bl4"),
        ("borderlands the pre-sequel", "tps"),
        ("pre-sequel", "tps"),
        ("borderlands 3", "bl3"),
        ("borderlands 2", "bl2"),
        ("game of the year", "bl1"),
        ("goty", "bl1"),
        ("\\bl4\\", "bl4"),
        ("\\bl3\\", "bl3"),
        ("\\bl2\\", "bl2"),
        ("\\tps\\", "tps"),
        ("\\ttwl\\", "ttwl"),
    )
    for needle, game in rules:
        if needle in text:
            return game
    return None


def _save_sort_key(path: Path) -> tuple:
    text = str(path).casefold()
    # Prefer live Profiles/client (or non-backup) paths before "New folder" copies.
    backupish = 1 if "new folder" in text or "\\backup" in text or "/backup" in text else 0
    return (backupish, text)


def _is_plausible_save_name(name: str) -> bool:
    low = name.casefold()
    if "onlinecharacterprefs" in low:
        return False
    if low in {"profile.bin", "profile.sav"}:
        return True
    if low.endswith((".sav", ".sav.bak", ".sav.old")):
        return True
    # Bare .bak only when it looks like a save backup, not browser prefs.
    if low.endswith(".bak") and (".sav" in low or low.startswith("save") or low.startswith("profile")):
        return True
    return False


def _iter_save_files(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    found: list[Path] = []
    seen: set[str] = set()
    for pattern in SAVE_GLOBS:
        for path in folder.rglob(pattern):
            if not path.is_file():
                continue
            if not _is_plausible_save_name(path.name):
                continue
            try:
                key = str(path.resolve()).casefold()
            except OSError:
                continue
            if key in seen:
                continue
            seen.add(key)
            found.append(path)
    found.sort(key=_save_sort_key)
    return found


def _game_path_needles(game: str) -> tuple[str, ...]:
    game = str(game).casefold()
    return {
        "tps": ("borderlands the pre-sequel", "pre-sequel", "preseque", "\\tps\\", "/tps/"),
        "bl3": ("borderlands 3", "borderlands3", "\\bl3\\", "/bl3/"),
        "bl2": ("borderlands 2", "\\bl2\\", "/bl2/"),
        "bl4": ("borderlands 4", "borderlands4", "\\bl4\\", "/bl4/"),
        "bl1": ("game of the year", "borderlands goty", "\\bl1\\"),
        "aodk": ("assault on dragon keep", "dragon keep", "\\aodk\\"),
        "ttwl": ("wonderlands", "\\ttwl\\"),
    }.get(game, (game,))


def _path_matches_game(path: Path, game: str) -> bool:
    text = str(path).casefold().replace("/", "\\")
    # Prevent cross-game hits (Wonderlands also uses OakGame/).
    if game == "bl3" and ("wonderlands" in text or "\\ttwl\\" in text):
        return False
    if game == "tps" and ("borderlands 2" in text or "borderlands 3" in text or "wonderlands" in text):
        return False
    return any(needle in text for needle in _game_path_needles(game))


def _wide_search_roots(game: str) -> list[Path]:
    """Extra roots beyond engine.discover_roots for TPS/BL3 harvest sweeps."""
    home = Path.home()
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    prog86 = Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"))
    roots: list[Path] = [
        home / "Downloads",
        home / "Desktop",
        home / "OneDrive" / "Desktop",
        home / "OneDrive" / "Documents",
        home / "OneDrive" / "Downloads",
        Path(BACKUPS) if BACKUPS else Path(),
        Path(EXPORTS) if EXPORTS else Path(),
        local / "Packages",
        prog86 / "Steam" / "userdata",
    ]
    # Mirror Documents trees on other drives (common secondary copies may use B:\projects\Documents).
    for letter in ("B", "D", "E", "F"):
        for rel in (
            r"projects\Documents\My Games",
            r"Documents\My Games",
            r"My Games",
            r"SteamLibrary\steamapps\common",
            r"Games",
        ):
            roots.append(Path(f"{letter}:/") / rel)

    if game == "tps":
        roots.extend([
            prog86 / "Steam" / "steamapps" / "common" / "Borderlands Pre-Sequel",
            prog86 / "Steam" / "steamapps" / "common" / "BorderlandsThePreSequel",
        ])
    if game == "bl3":
        roots.extend([
            prog86 / "Steam" / "steamapps" / "common" / "Borderlands 3",
            prog86 / "Steam" / "steamapps" / "common" / "Borderlands3",
        ])

    # Shallow Gibbed / editor folders under Documents (name match only).
    docs = home / "Documents"
    if docs.is_dir():
        try:
            for child in docs.iterdir():
                low = child.name.casefold()
                if child.is_dir() and any(x in low for x in ("gibbed", "borderland", "bl3", "tps", "saveeditor", "save editor")):
                    roots.append(child)
        except OSError:
            pass

    out: list[Path] = []
    seen: set[str] = set()
    for root in roots:
        try:
            if not root or not root.exists():
                continue
        except OSError:
            continue
        try:
            key = str(root.resolve()).casefold()
        except OSError:
            key = str(root).casefold()
        if key in seen:
            continue
        seen.add(key)
        out.append(root)
    return out


def _iter_zip_save_members(archive: Path, game: str) -> list[tuple[str, bytes]]:
    """Read matching save members from a zip without extracting to user folders."""
    import zipfile

    out: list[tuple[str, bytes]] = []
    try:
        with zipfile.ZipFile(archive, "r") as zf:
            for name in zf.namelist():
                base = Path(name).name
                if not _is_plausible_save_name(base):
                    continue
                # Prefer members whose archive path matches the game; also allow
                # archives themselves named for the game.
                member_path = Path(str(archive)) / name
                if not (_path_matches_game(member_path, game) or _path_matches_game(archive, game)):
                    # BL3 editor test packs / unrelated zips — skip.
                    continue
                # Skip obvious editor fixture trees.
                low = name.casefold()
                if "test_files" in low or "testdata" in low or "/tests/" in low:
                    continue
                try:
                    data = zf.read(name)
                except Exception:
                    continue
                if len(data) < 64:
                    continue
                out.append((f"{archive.name}::{name}", data))
    except Exception:
        return []
    return out


def _materialize_bytes(label: str, data: bytes, temp_dir: Path) -> Path:
    safe = re.sub(r"[^\w.\-]+", "_", label)[-80:] or "save.bin"
    path = temp_dir / safe
    # Preserve a recognizable suffix for engines that key off extension.
    if not path.suffix:
        path = path.with_suffix(".sav")
    path.write_bytes(data)
    return path


def _file_fingerprint(path: Path) -> str:
    """Cheap content identity for skipping duplicate backup copies."""
    try:
        st = path.stat()
        # Full hash for small files; size+mtime+prefix hash for large BL4 blobs.
        if st.st_size <= 256_000:
            return hashlib.sha1(path.read_bytes()).hexdigest()
        h = hashlib.sha1()
        h.update(str(st.st_size).encode())
        with path.open("rb") as fh:
            h.update(fh.read(65_536))
            if st.st_size > 65_536:
                fh.seek(max(0, st.st_size - 65_536))
                h.update(fh.read(65_536))
        return h.hexdigest()
    except OSError:
        return str(path.resolve()).casefold()


def _discover_roots_for(game: str) -> list[Path]:
    eng = get_engine(game)
    roots = list(eng.discover_roots())
    # Also include configured game folders from config.json if present.
    try:
        from config import load_config

        cfg = load_config() or {}
        extra = (cfg.get("game_folders") or {}).get(game)
        if extra:
            path = Path(str(extra))
            if path.is_dir() and path not in roots:
                roots.append(path)
    except Exception:
        pass
    return roots


def scan_inventory(*, extra_folders: list[str] | None = None) -> dict[str, Any]:
    """Find save files per game on this machine (auto-detect + optional folders)."""
    extra = [Path(p) for p in (extra_folders or []) if str(p or "").strip()]
    games_out: list[dict[str, Any]] = []
    limits: list[str] = []

    for eng in GAMES:
        game = eng.id
        roots = _discover_roots_for(game)
        files: list[dict[str, Any]] = []
        seen: set[str] = set()

        def add_file(path: Path, origin: str) -> None:
            try:
                key = str(path.resolve()).casefold()
            except OSError:
                return
            if key in seen:
                return
            seen.add(key)
            files.append({
                "path": str(path),
                "name": path.name,
                "origin": origin,
                "size": path.stat().st_size if path.is_file() else 0,
            })

        for root in roots:
            # BL4 accounts often contain entire copies of Profiles beside client.
            if game != "bl4":
                for path in _iter_save_files(root):
                    add_file(path, "auto-detect")
            try:
                for card in eng.list_saves(root):
                    add_file(Path(card.path), "auto-detect")
            except Exception:
                pass

        # Widened sweep for TPS/BL3 (other drives, Steam userdata, Desktop/Downloads mirrors).
        zip_hits: list[dict[str, Any]] = []
        if game in {"tps", "bl3"}:
            for root in _wide_search_roots(game):
                # Only keep files whose path clearly belongs to this game.
                for path in _iter_save_files(root):
                    if _path_matches_game(path, game) or _guess_game_from_path(path) == game:
                        add_file(path, f"{root.name}")
                # Zip archives (Downloads/Desktop/OneDrive only — in-memory read later).
                try:
                    root_l = str(root).casefold()
                    if any(x in root_l for x in ("downloads", "desktop", "onedrive")):
                        for archive in root.rglob("*.zip"):
                            if not archive.is_file():
                                continue
                            try:
                                if len(archive.relative_to(root).parts) > 3:
                                    continue
                            except ValueError:
                                continue
                            name_l = archive.name.casefold()
                            if not (
                                _path_matches_game(archive, game)
                                or (game == "bl3" and ("bl3" in name_l or "borderlands" in name_l) and "save" in name_l)
                                or (game == "tps" and ("tps" in name_l or "pre-sequel" in name_l or "preseque" in name_l) and "save" in name_l)
                            ):
                                continue
                            members = _iter_zip_save_members(archive, game)
                            for label, _data in members:
                                member = label.split("::", 1)[-1]
                                zip_hits.append({
                                    "path": f"zip://{archive}::{member}",
                                    "name": Path(member).name,
                                    "origin": f"Zip file · {archive.name}",
                                    "size": 0,
                                    "archive": str(archive),
                                    "member": member,
                                })
                except OSError:
                    pass

        # Backup Vault + Exports working copies tagged by path guess or filename.
        for base, origin in ((BACKUPS, "Backup Vault"), (EXPORTS, "Studio Exports")):
            if game == "bl4":
                continue
            if not base or not Path(base).is_dir():
                continue
            for path in _iter_save_files(Path(base)):
                guessed = _guess_game_from_path(path)
                if guessed == game or (guessed is None and game in str(path).casefold()):
                    add_file(path, origin)

        for folder in extra:
            if not folder.is_dir():
                continue
            guessed = _guess_game_from_path(folder)
            for path in _iter_save_files(folder):
                path_guess = _guess_game_from_path(path) or guessed
                if path_guess and path_guess != game:
                    continue
                if path_guess is None:
                    # Untagged extra folder: try opening with this engine later; still list here.
                    add_file(path, f"Your folder · {folder.name}")
                else:
                    add_file(path, f"Your folder · {folder.name}")

        # Dedupe zip hits by member path string
        for hit in zip_hits:
            key = hit["path"].casefold()
            if key in seen:
                continue
            seen.add(key)
            files.append(hit)

        note = ""
        if game == "aodk" and not files:
            note = "No Assault on Dragon Keep saves were found on this PC."
            limits.append("Assault on Dragon Keep: no saves found on this PC.")
        if game == "ttwl" and not files:
            note = "The Wonderlands save folder is empty. Your saves may only be in the cloud."
            limits.append("Wonderlands: the save folder is empty.")
        if game == "bl1":
            limits.append("Borderlands: items come from character backpacks and banks.")
        if game == "bl2":
            limits.append("Borderlands 2: items come from character backpacks and banks, and the Claptrap stash.")
        if game == "tps":
            limits.append("The Pre-Sequel: items come from character backpacks and banks, and the Claptrap stash.")
        if game == "bl3":
            limits.append("Borderlands 3: items come from characters, the shared bank and lost loot.")
        if game == "bl4":
            profiles = sum(f["name"].lower() == "profile.sav" for f in files if f["origin"] == "auto-detect")
            numbered = sum(f["name"][:-4].isdecimal() for f in files if f["origin"] == "auto-detect")
            other = len(files) - numbered - profiles
            note = f"{numbered} numbered · {profiles} profile(s)"
            if other:
                note += f" · {other} other"
            note += ". Pick a folder to include backups."
            limits.append("Borderlands 4: PC saves are read only when their folder shows the Steam or Epic account ID.")

        games_out.append({
            "gameId": game,
            "title": starter_library.GAME_TITLES.get(game, eng.title),
            "roots": [str(r) for r in roots],
            "saveCount": len(files),
            "saves": files,
            "note": note,
        })

    return {
        "ok": True,
        "scannedAt": _now(),
        "games": games_out,
        "limits": limits,
        "extraFolders": [str(p) for p in extra],
    }


def _item_code(row: dict[str, Any]) -> str:
    for key in ("code", "serial", "gear_text"):
        text = str(row.get(key) or "").strip()
        if text:
            return text
    return ""


def _validate_and_normalize(game: str, code: str) -> tuple[str, dict[str, Any]] | None:
    """Return (canonical_code, meta) or None if dropped."""
    game = str(game).casefold()
    code = str(code or "").strip()
    if not code:
        return None

    if game == "bl1":
        from . import bl1_gear

        try:
            gear = bl1_gear.parse(code)
            canon = gear.code()
            bl1_gear.parse(canon)
        except Exception:
            return None
        return canon, {
            "name": "",
            "itemType": getattr(gear, "kind", "") or "",
            "level": getattr(gear, "level", None),
            "rarity": "",
            "manufacturer": "",
        }

    if game in {"bl2", "aodk", "tps"}:
        from . import willow_items

        try:
            raw = willow_items.validated_code(code, game)
            prefix = "BLOZ" if game == "tps" else "BL2"
            canon = f"{prefix}({base64.b64encode(raw).decode('ascii')})"
            willow_items.validated_code(canon, game)
            meta = willow_items.enrich_code(canon, game=game) or {}
        except Exception:
            return None
        return canon, {
            "name": str(meta.get("name") or meta.get("label") or ""),
            "itemType": str(meta.get("item_type") or ""),
            "level": meta.get("level"),
            "rarity": str(meta.get("rarity") or ""),
            "manufacturer": str(meta.get("manufacturer") or ""),
        }

    if game in {"bl3", "ttwl"}:
        from . import oak_items, provenance_guard

        try:
            raw = oak_items.validated_code(code, game)
            prefix = "WL" if game == "ttwl" else "BL3"
            canon = oak_items.serial_to_code(raw, prefix)
            oak_items.validated_code(canon, game)
            report = provenance_guard.inspect_code(canon, game)
        except Exception:
            return None
        verdict = str(report.get("verdict") or "")
        if verdict == "unreadable":
            return None
        if verdict == "modded":
            issues = report.get("issues") or []
            msgs = [str(i.get("message") or "") for i in issues]
            hard = any(any(marker in msg for marker in _HARD_MODDED_MARKERS) for msg in msgs)
            if hard:
                return None
            # Soft modded (unknown index / DLC-ish) still round-trips — keep as npc-ok-ish.
            verdict = "npc-ok-soft"
        meta = report.get("meta") or {}
        enriched = {}
        try:
            enriched = oak_items.enrich_item_row({"code": canon, "serial": raw}, prefix=prefix, game=game) or {}
        except Exception:
            pass
        return canon, {
            "name": str(enriched.get("name") or meta.get("name") or ""),
            "itemType": str(enriched.get("item_type") or enriched.get("type") or ""),
            "level": enriched.get("level") if enriched.get("level") is not None else meta.get("level"),
            "rarity": str(enriched.get("rarity") or ""),
            "manufacturer": str(enriched.get("manufacturer") or ""),
            "verdict": verdict,
        }

    if game == "bl4":
        from . import bl4_provenance, bl4_serial

        if not bl4_serial.looks_like_userial(code):
            return None
        try:
            report = bl4_provenance.inspect_code(code, "bl4")
        except Exception:
            return None
        if report.get("verdict") in {"modded", "unreadable"}:
            return None
        original = code
        try:
            leveled = bl4_serial.update_serial_level_flexible(code, 70)
            after = bl4_provenance.inspect_code(leveled, "bl4")
        except Exception:
            return None
        if after.get("verdict") in {"modded", "unreadable"}:
            return None
        try:
            decoded = bl4_serial.deserialize_serial(leveled)
            if not decoded.get("complete") and decoded.get("level") is None:
                return None
        except Exception:
            return None
        identity = {}
        try:
            identity = bl4_serial.enrich_serial_identity(leveled) or {}
        except Exception:
            pass
        meta = after.get("meta") or {}
        return leveled, {
            "name": str(identity.get("name") or meta.get("name") or ""),
            "itemType": str(identity.get("itemType") or identity.get("type") or ""),
            "level": 70,
            "rarity": str(identity.get("rarity") or ""),
            "manufacturer": str(identity.get("manufacturer") or ""),
            "originalSerial": original if original != leveled else "",
            "verdict": after.get("verdict"),
        }

    return None


def _extract_from_save(game: str, path: Path) -> tuple[list[dict[str, Any]], str | None]:
    eng = get_engine(game)
    try:
        insp = eng.inspect(path)
    except Exception as exc:
        return [], str(exc)
    if not insp.ok:
        # Try the other engines only when game was forced from a mixed folder — caller handles.
        return [], insp.error or "Could not read this save."
    items = list(insp.items or [])
    # Also pull every bag via list_items when inspect omitted some.
    try:
        more = eng.list_items(path)
        if len(more) > len(items):
            items = more
    except Exception:
        pass
    save_label = path.stem
    summary = insp.summary or {}
    if summary.get("name"):
        save_label = f"{summary.get('name')} ({path.name})"
    else:
        save_label = path.name
    rows = []
    for item in items:
        code = _item_code(item)
        if not code:
            continue
        rows.append({
            "code": code,
            "bag": str(item.get("bag") or ""),
            "name": str(item.get("name") or item.get("label") or ""),
            "level": item.get("level"),
            "itemType": str(item.get("item_type") or item.get("itemType") or item.get("kind") or ""),
            "rarity": str(item.get("rarity") or ""),
            "manufacturer": str(item.get("manufacturer") or ""),
            "saveName": save_label,
            "savePath": str(path),
        })
    return rows, None


def preview(
    *,
    games: list[str] | None = None,
    extra_folders: list[str] | None = None,
    paths: list[str] | None = None,
    max_saves_per_game: int | None = None,
) -> dict[str, Any]:
    """Scan + validate without writing packs. Returns kept/dropped counts per game."""
    scan = scan_inventory(extra_folders=extra_folders)
    want = {str(g).casefold() for g in (games or starter_library.ALL_GAMES)}
    explicit = [Path(p) for p in (paths or []) if str(p or "").strip()]

    per_game: list[dict[str, Any]] = []
    grand = Counter()

    for row in scan["games"]:
        game = row["gameId"]
        if game not in want:
            continue
        saves = list(row.get("saves") or [])
        if explicit:
            for path in explicit:
                if path.is_file():
                    guessed = _guess_game_from_path(path) or game
                    if guessed == game:
                        saves.append({"path": str(path), "name": path.name, "origin": "picked file"})
        # De-dupe save paths
        uniq = []
        seen_paths: set[str] = set()
        for sav in saves:
            key = str(Path(sav["path"]).resolve()).casefold() if Path(sav["path"]).exists() else sav["path"].casefold()
            if key in seen_paths:
                continue
            seen_paths.add(key)
            uniq.append(sav)
        saves = uniq
        saves.sort(key=lambda row: (0 if not str(row.get("path", "")).startswith("zip://") else 1, str(row.get("path", "")).casefold()))
        if max_saves_per_game is not None:
            saves = saves[: max(0, int(max_saves_per_game))]

        stats: Counter = Counter()
        kept_preview: list[dict[str, Any]] = []
        existing = _existing_serials(game, exclude_mysaves=True)
        # Seed with current My saves so refresh merges instead of wiping prior harvest.
        prior_mysaves: list[dict[str, Any]] = []
        for pack in starter_library.packs_for_game(game):
            if pack.get("sourceKind") == SOURCE_KIND:
                prior_mysaves.extend(list(pack.get("entries") or []))
        seen_codes: set[str] = set()
        for prior in prior_mysaves:
            serial = str(prior.get("serial") or "").strip().casefold()
            if serial:
                seen_codes.add(serial)
                kept_preview.append(dict(prior))
                stats["kept_prior"] += 1
        seen_file_fp: set[str] = set()
        unreadable_saves = 0
        import tempfile

        with tempfile.TemporaryDirectory(prefix="vss-harvest-") as tmp:
            temp_dir = Path(tmp)
            for sav in saves:
                raw_path = str(sav.get("path") or "")
                stats["saves"] += 1
                path: Path | None = None
                label = sav.get("name") or "save"
                if raw_path.startswith("zip://") or sav.get("archive"):
                    archive = Path(str(sav.get("archive") or ""))
                    member = str(sav.get("member") or "")
                    if not archive.is_file() or not member:
                        stats["saves_unreadable"] += 1
                        unreadable_saves += 1
                        continue
                    members = _iter_zip_save_members(archive, game)
                    data = None
                    for mem_label, blob in members:
                        if mem_label.endswith(member) or member in mem_label:
                            data = blob
                            label = f"{archive.name}::{member}"
                            break
                    if data is None:
                        stats["saves_unreadable"] += 1
                        unreadable_saves += 1
                        continue
                    fp = hashlib.sha1(data).hexdigest()
                    if fp in seen_file_fp:
                        stats["saves_duplicate_file"] += 1
                        continue
                    seen_file_fp.add(fp)
                    path = _materialize_bytes(label, data, temp_dir)
                else:
                    path = Path(raw_path)
                    if not path.is_file():
                        stats["saves_unreadable"] += 1
                        unreadable_saves += 1
                        continue
                    fp = _file_fingerprint(path)
                    if fp in seen_file_fp:
                        stats["saves_duplicate_file"] += 1
                        continue
                    seen_file_fp.add(fp)

                rows, err = _extract_from_save(game, path)
                if err and not rows:
                    if sav.get("origin", "").startswith("picked") and _guess_game_from_path(path) is None:
                        tried = False
                        for other in starter_library.ALL_GAMES:
                            if other == game:
                                continue
                            rows2, _err2 = _extract_from_save(other, path)
                            if rows2:
                                tried = True
                                break
                        if tried:
                            stats["saves_other_game"] += 1
                            continue
                    unreadable_saves += 1
                    stats["saves_unreadable"] += 1
                    continue
                for item in rows:
                    stats["input"] += 1
                    normalized = _validate_and_normalize(game, item["code"])
                    if not normalized:
                        stats["dropped_invalid_or_modded"] += 1
                        continue
                    canon, meta = normalized
                    key = canon.casefold()
                    if key in seen_codes:
                        stats["dropped_duplicate"] += 1
                        continue
                    if key in existing:
                        stats["dropped_already_in_library"] += 1
                        continue
                    seen_codes.add(key)
                    name = meta.get("name") or item.get("name") or "Item from save"
                    save_name = item.get("saveName") or label
                    entry = {
                        "id": _entry_id(game, SOURCE_KIND, key),
                        "serial": canon,
                        "originalSerial": meta.get("originalSerial") or "",
                        "name": str(name)[:120],
                        "itemType": str(meta.get("itemType") or item.get("itemType") or "")[:64],
                        "rarity": str(meta.get("rarity") or item.get("rarity") or "")[:32],
                        "manufacturer": str(meta.get("manufacturer") or item.get("manufacturer") or "")[:64],
                        "level": meta.get("level") if meta.get("level") is not None else item.get("level"),
                        "group": str(item.get("bag") or "")[:64],
                        "tags": [SOURCE_TAG, "Saved packs", "My saves", str(save_name)[:40]],
                        "source": SOURCE_TAG,
                        "provenance": f"From your saves · {save_name}",
                        "notes": f"From your saves · {save_name}",
                        "saveName": save_name,
                    }
                    if meta.get("verdict"):
                        entry["verdict"] = meta.get("verdict")
                    kept_preview.append(entry)
                    stats["kept"] += 1
                    stats["kept_new"] += 1

        total_kept = len(kept_preview)
        stats["kept"] = total_kept
        summary = {
            "gameId": game,
            "title": row["title"],
            "saveCount": len(saves),
            "savesUnreadable": unreadable_saves,
            "roots": row.get("roots") or [],
            "note": row.get("note") or "",
            "stats": dict(stats),
            "kept": total_kept,
            "keptNew": stats.get("kept_new", 0),
            "keptPrior": stats.get("kept_prior", 0),
            "dropped": stats.get("dropped_invalid_or_modded", 0)
            + stats.get("dropped_duplicate", 0)
            + stats.get("dropped_already_in_library", 0),
            "sample": [e for e in kept_preview if e.get("provenance", "").startswith("harvest")][:12],
            "_entries": kept_preview,
        }
        per_game.append(summary)
        for key, value in stats.items():
            grand[key] += value

    return {
        "ok": True,
        "previewAt": _now(),
        "games": [{k: v for k, v in g.items() if k != "_entries"} for g in per_game],
        "totals": dict(grand),
        "limits": scan.get("limits") or [],
        "_full": per_game,
    }


def apply_preview(preview_result: dict[str, Any] | None = None, **kwargs) -> dict[str, Any]:
    """Write/replace My saves packs from a fresh preview (or kwargs passed to preview)."""
    data = preview_result
    if data is None or "_full" not in (data or {}):
        data = preview(**kwargs)
    full = data.get("_full") or []
    written = []
    for block in full:
        game = block["gameId"]
        entries = block.get("_entries") or []
        pack = {
            "format": starter_library.PACK_FORMAT,
            "version": starter_library.PACK_VERSION,
            "packId": f"{PACK_ID_PREFIX}-{game}",
            "gameId": game,
            "sourceKind": SOURCE_KIND,
            "label": SOURCE_LABEL,
            "source": SOURCE_TAG,
            "license": "From your saves",
            "sourceUrl": "",
            "attribution": "Items found in the saves on this PC. You can refresh this at any time.",
            "builtAt": _now(),
            "notes": (
                f"Found in {block.get('saveCount', 0)} save(s). Kept {block.get('kept', 0)} item(s). Modded, unreadable and duplicate items were left out."
            ),
            "stats": block.get("stats") or {},
            "entries": entries,
        }
        path = user_pack_path(game)
        path.write_text(json.dumps(pack, ensure_ascii=False, indent=2), encoding="utf-8")
        written.append({
            "gameId": game,
            "path": str(path),
            "kept": len(entries),
            "stats": pack["stats"],
        })
    # Clear empty games' old packs so refresh removes stale data.
    want = {w["gameId"] for w in written}
    for game in starter_library.ALL_GAMES:
        if game in want:
            continue
        path = user_pack_path(game)
        if path.is_file() and not any(b["gameId"] == game and b["kept"] for b in written):
            # Only delete if this apply covered that game with zero kept.
            pass
    for block in full:
        if block.get("kept", 0) == 0:
            path = user_pack_path(block["gameId"])
            if path.is_file():
                try:
                    path.unlink()
                except OSError:
                    pass
            written = [w for w in written if w["gameId"] != block["gameId"] or w["kept"]]

    return {
        "ok": True,
        "appliedAt": _now(),
        "packs": written,
        "games": [{k: v for k, v in g.items() if k != "_entries"} for g in full],
        "totals": data.get("totals") or {},
        "limits": data.get("limits") or [],
        "catalog": starter_library.catalog(),
    }


def update(body: dict) -> dict[str, Any]:
    action = str(body.get("action") or "scan").casefold()
    extras = body.get("extraFolders") or body.get("folders") or []
    if isinstance(extras, str):
        extras = [extras]
    paths = body.get("paths") or body.get("files") or []
    if isinstance(paths, str):
        paths = [paths]
    games = body.get("games") or body.get("gameIds")
    if isinstance(games, str):
        games = [games]
    if action in ("scan", "discover", "inventory"):
        return scan_inventory(extra_folders=list(extras))
    if action in ("preview", "dry_run", "dry-run"):
        return preview(games=games, extra_folders=list(extras), paths=list(paths))
    if action in ("apply", "harvest", "run", "refresh"):
        return apply_preview(None, games=games, extra_folders=list(extras), paths=list(paths))
    raise ValueError("Choose a Harvest action: scan, preview, or apply.")
