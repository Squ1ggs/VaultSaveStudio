"""Loopback JSON API wrapping parser_bridge + config/dialogs."""
from __future__ import annotations

import json
import mimetypes
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse

from config import APP_NAME, APP_VERSION, EXPORTS, BACKUPS, feature_flags, load_config, save_config
from bridge import parser_bridge as bridge

WEB_ROOT = Path(__file__).resolve().parents[1] / "web"


def _json_body(handler: BaseHTTPRequestHandler) -> dict[str, Any]:
    length = int(handler.headers.get("Content-Length") or 0)
    if length <= 0:
        return {}
    raw = handler.rfile.read(length)
    if not raw:
        return {}
    try:
        return json.loads(raw.decode("utf-8"))
    except Exception:
        return {}


def _native_dialog(kind: str, title: str, patterns=None, defaultext="") -> str | None:
    """Use the existing WebView window's Windows-native picker when Tk is absent."""
    import webview
    if not webview.windows:
        raise RuntimeError("File windows only work in the Vault Save Studio app.")
    dialog = getattr(webview.FileDialog, kind)
    filters = tuple(f"{label} ({';'.join(str(pattern).split())})" for label, pattern in (patterns or [("All files", "*.*")]))
    kwargs = {} if kind == "FOLDER" else {"file_types": filters}
    if kind == "SAVE" and defaultext:
        kwargs["save_filename"] = "export" + defaultext
    paths = webview.windows[0].create_file_dialog(dialog, **kwargs)
    return str(paths[0]) if paths else None


def _pick_folder() -> str | None:
    try:
        import tkinter as tk
        from tkinter import filedialog
    except ImportError:
        return _native_dialog('FOLDER', 'Select saves folder')

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        path = filedialog.askdirectory(title="Select saves folder")
        return path or None
    finally:
        root.destroy()


def _pick_open(title: str, patterns: list[tuple[str, str]] | None = None) -> str | None:
    try:
        import tkinter as tk
        from tkinter import filedialog
    except ImportError:
        return _native_dialog('OPEN', title, patterns)

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        path = filedialog.askopenfilename(title=title, filetypes=patterns or [("All", "*.*")])
        return path or None
    finally:
        root.destroy()


def _pick_save(title: str, defaultext: str = ".txt", patterns=None) -> str | None:
    try:
        import tkinter as tk
        from tkinter import filedialog
    except ImportError:
        return _native_dialog('SAVE', title, patterns, defaultext)

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        options = {"filetypes": [(str(label), str(pattern)) for label, pattern in patterns]} if patterns else {}
        path = filedialog.asksaveasfilename(title=title, defaultextension=defaultext, **options)
        return path or None
    finally:
        root.destroy()


def dispatch(method: str, path: str, body: dict[str, Any], query: dict[str, list[str]]) -> tuple[int, Any]:
    def q(name: str, default: str = "") -> str:
        vals = query.get(name) or []
        return vals[0] if vals else default

    try:
        if method == "POST" and path.startswith("/api/xbox/"):
            from host.xbox import lock, xbox
            with lock:
                return 200, xbox(path.rsplit("/", 1)[1], body)
        if path == "/api/meta" and method == "GET":
            return 200, {"app": APP_NAME, "version": APP_VERSION, "features": feature_flags()}

        if path == "/api/config" and method == "GET":
            return 200, load_config()

        if path == "/api/config" and method == "POST":
            cfg = load_config()
            cfg.update(body or {})
            save_config(cfg)
            return 200, cfg

        if path == "/api/games" and method == "GET":
            return 200, {"games": bridge.list_games()}

        if path == "/api/discover" and method == "GET":
            return 200, {"roots": bridge.discover(q("game"))}

        def xbox_library(folder):
            if folder.name.lower() != "studio":
                return False
            try:
                from host.xbox import describe
                row = describe(folder.parent)
                return row["exported"] and row["game"] == q("game")
            except (OSError, ValueError, TypeError, KeyError, RuntimeError):
                return False

        if path == "/api/saves" and method == "GET":
            folder = Path(q("folder"))
            is_cloud = xbox_library(folder)
            if not is_cloud and folder.name.lower() == "studio" and (
                    (folder / "studio_manifest.json").is_file() or (folder.parent / "export_manifest.json").is_file()):
                return 200, {"saves": [], "xbox_library": False}
            return 200, {"saves": bridge.list_saves(q("game"), q("folder")), "xbox_library": is_cloud}

        if path == "/api/inspect" and method == "GET":
            return 200, bridge.inspect_save(q("game"), q("path"), q("user_id"))

        if path == "/api/profile" and method == "GET":
            return 200, bridge.read_profile(q("game"), q("path"), q("user_id"))

        if path == "/api/profile" and method == "POST":
            return 200, bridge.apply_profile(body["game"], body["path"], body["actions"], body.get("user_id", ""))

        if path == "/api/open" and method == "POST":
            return 200, bridge.open_working_copy(body.get("game", ""), body.get("path", ""), body.get("user_id", ""))

        if path == "/api/working_copy" and method == "GET":
            result = bridge.find_working_copy(q("game"), q("path"))
            return 200, dict(result, xbox_copy=xbox_library(Path(q("path")).parent))

        if path == "/api/working_history" and method == "POST":
            return 200, bridge.step_working_history(
                body.get("game", ""), body.get("path", ""), body.get("direction", ""), body.get("user_id", ""),
            )

        if path == "/api/bl1/campaign_catalog" and method == "GET":
            from engines.bl1_campaign import campaign_catalog

            return 200, campaign_catalog()

        if path == "/api/bl2/hybrid" and method == "GET":
            from engines.bl2_hybrid import inspect
            return 200, inspect(q("path"))

        if path == "/api/tps/hybrid" and method == "GET":
            from engines.tps_hybrid import inspect
            return 200, inspect(q("path"))

        if path == "/api/bl2/hybrid_assets" and method == "GET":
            from engines.bl2_hybrid import assets
            return 200, {key: sorted(paths) for key, paths in assets().items()}

        if path == "/api/willow/campaign":
            if method == "GET":
                return 200, bridge.willow_campaign(q("game"), q("path"))
            if method == "POST":
                return 200, bridge.willow_campaign(body["game"], body["path"], body["changes"])

        if path == "/api/bl4/skills":
            if method == "GET":
                return 200, bridge.bl4_skills(q("path"), user_id=q("user_id"))
            if method == "POST":
                return 200, bridge.bl4_skills(body["path"], body.get("changes"), body.get("user_id", ""))

        if path == "/api/oak/campaign":
            if method == "GET":
                return 200, bridge.oak_campaign(q("game"), q("path"))
            if method == "POST":
                return 200, bridge.oak_campaign(body["game"], body["path"], body["changes"])

        if path == "/api/oak/duplicate" and method == "POST":
            return 200, bridge.duplicate_oak_character(body["game"], body["source"], body["destination"])
        if path == "/api/bl4/card-input" and method == "POST":
            from engines.weapon_card import preview
            try:
                code=bridge.item_draft("bl4",body["code"],body.get("edit"))["code"] if body.get("edit") else body["code"]
                return 200,preview(code)
            except (TypeError,KeyError,IndexError,ValueError,OverflowError) as exc:
                return 200,dict(ok=False,error=str(exc))
        if path == "/api/advanced/fields" and method == "POST":
            return 200,bridge.advanced_fields(body)
        if path == "/api/aodk/boost" and method == "POST":
            try:
                destination = body.get("destination") or str(bridge.dragon_keep_boost_destination(body["source"]))
                return 200, bridge.boosted_dragon_keep_copy(body["source"], destination)
            except (ValueError, OSError, KeyError, RuntimeError) as exc:
                return 200, {"ok": False, "error": str(exc)}
        if path == "/api/willow/duplicate" and method == "POST":
            return 200, bridge.duplicate_willow_character(body["game"], body["source"], body["destination"])
        if path == "/api/oak/create" and method == "POST":
            from engines.oak_character import create_copy
            return 200, create_copy(body or {})
        if path == "/api/willow/create" and method == "POST":
            from engines.willow_character import create_copy
            return 200, create_copy(body or {})
        if path == "/api/oak/classes" and method == "GET":
            from engines.oak_classes import class_choices
            return 200, {"ok": True, "classes": class_choices(q("game"), q("current"))}

        if path == "/api/loadouts":
            if method == "GET":
                return 200, bridge.equipment_loadouts(q("game"))
            if method == "POST":
                return 200, bridge.equipment_loadouts(body["game"], body)

        if path == "/api/shelf":
            from engines import vault_shelf

            if method == "GET":
                game = q("game")
                search_query = q("query") or q("search")
                if search_query:
                    return 200, vault_shelf.search(game, search_query, q("collection_id"))
                return 200, {"ok": True, "collections": vault_shelf.list_collections(game or None)}
            if method == "POST":
                return 200, vault_shelf.update(body)

        if path == "/api/starter_library":
            from engines import starter_library

            if method == "GET":
                game = q("game")
                if game:
                    include = q("includeCommunity")
                    if include is None:
                        include = q("include_community")
                    include_community = True if include is None else str(include).casefold() not in {"0", "false", "no"}
                    include_mine = q("includeMysaves")
                    if include_mine is None:
                        include_mine = q("include_mysaves")
                    include_mysaves = True if include_mine is None else str(include_mine).casefold() not in {"0", "false", "no"}
                    return 200, starter_library.list_entries(
                        game,
                        query=q("query") or "",
                        item_type=q("itemType") or q("type") or "",
                        rarity=q("rarity") or "",
                        source_kind=q("sourceKind") or q("source_kind") or "",
                        pack_id=q("packId") or q("pack_id") or "",
                        include_community=include_community,
                        include_mysaves=include_mysaves,
                        limit=q("limit") or 500,
                        offset=q("offset") or 0,
                    )
                return 200, starter_library.catalog()
            if method == "POST":
                return 200, starter_library.update(body)

        if path == "/api/save_harvest":
            from engines import save_harvest

            if method == "GET":
                return 200, save_harvest.scan_inventory()
            if method == "POST":
                return 200, save_harvest.update(body)

        if path == "/api/provenance":
            from engines import provenance_guard

            if method == "POST":
                action = str(body.get("action") or "inspect").casefold()
                game = body.get("game") or ""
                if action == "inspect":
                    return 200, provenance_guard.inspect_code(body.get("code") or body.get("serial") or "", game)
                if action == "repair":
                    return 200, provenance_guard.propose_repair(body.get("code") or body.get("serial") or "", game)
                if action == "bag":
                    return 200, provenance_guard.inspect_bag(body.get("items") or [], game)
                raise ValueError("Choose a Provenance Guard action.")

        if path == "/api/save_detect":
            from engines import save_detect

            target = (body or {}).get("path") or q("path")
            folder = (body or {}).get("folder") or q("folder")
            if folder:
                return 200, save_detect.identify_folder(folder)
            return 200, save_detect.identify(target)

        if path == "/api/playstation/prepare" and method == "POST":
            from engines.playstation import prepare

            try:
                return 200, prepare((body or {}).get("path") or "")
            except Exception as exc:
                return 200, {"ok": False, "error": str(exc)}

        if path == "/api/playbooks":
            from engines import platform_playbooks

            if method == "GET":
                return 200, platform_playbooks.detect(q("path"))
            if method == "POST":
                return 200, platform_playbooks.detect(body.get("path") or "")

        if path == "/api/drop_bridge" and method == "POST":
            from engines import drop_bridge

            return 200, drop_bridge.import_to_shelf(
                body.get("game") or "",
                body.get("text") or "",
                filename=body.get("filename") or "",
                source_label=body.get("source_label") or body.get("source") or "local-dump",
                collection_name=body.get("collection_name") or "",
            )

        if path == "/api/companion":
            from engines import code_companion

            if method == "GET":
                return 200, code_companion.scope()
            if method == "POST":
                action = str(body.get("action") or "normalize").casefold()
                if action == "normalize":
                    return 200, code_companion.normalize_code(body.get("code") or "", body.get("game") or "")
                if action == "pin":
                    return 200, code_companion.pin_codes(
                        body.get("game") or "",
                        body.get("codes") or ([body.get("code")] if body.get("code") else []),
                        collection_name=body.get("collection_name") or "",
                        provenance=body.get("provenance") or "paste",
                    )
                if action == "scope":
                    return 200, code_companion.scope()
                raise ValueError("Choose a Code Companion action.")

        if path == "/api/bl4/parity" and method == "GET":
            from engines import bl4_scooter_parity

            return 200, bl4_scooter_parity.report()

        if path == "/api/bl4/platform":
            from engines.registry import get_engine

            eng = get_engine("bl4")
            if method == "GET":
                return 200, eng.detect_platform(Path(q("path")), user_id=q("user_id") or "")
            if method == "POST":
                return 200, eng.detect_platform(Path(body.get("path") or ""), user_id=body.get("user_id") or "")

        if path == "/api/bl4/switch" and method == "GET":
            from config import FEATURE_SWITCH_UI
            from engines import bl4_platforms

            if not FEATURE_SWITCH_UI:
                return 200, {
                    "ok": True,
                    "supported": False,
                    "status": "hidden",
                    "summary": "Nintendo Switch saves aren't supported yet.",
                    "neededInputs": [],
                    "findings": [],
                }
            return 200, bl4_platforms.switch_feasibility()

        if path == "/api/bl3/platform":
            from config import FEATURE_SWITCH_UI
            from engines import bl3_platforms

            report = bl3_platforms.detect_platform(
                q("path") if method == "GET" else (body.get("path") or "")
            )
            if not FEATURE_SWITCH_UI and report.get("platform") == "switch":
                report = {**report, "platform": "pc", "summary": "Borderlands 3 save.", "uiHidden": "switch"}
            return 200, report

        if path == "/api/bl3/switch" and method == "GET":
            from config import FEATURE_SWITCH_UI
            from engines import bl3_platforms

            if not FEATURE_SWITCH_UI:
                return 200, {
                    "ok": True,
                    "supported": False,
                    "status": "hidden",
                    "summary": "Nintendo Switch saves aren't supported yet.",
                    "neededInputs": [],
                    "findings": [],
                }
            return 200, bl3_platforms.switch_feasibility()

        if path == "/api/perf_budgets" and method == "GET":
            from engines import perf_budgets

            return 200, perf_budgets.report()

        if path == "/api/bl1/garage" and method == "GET":
            from engines import bl1_garage

            return 200, bl1_garage.probe_garage(q("path"))

        if path == "/api/aodk/validate" and method == "GET":
            from engines.registry import get_engine

            eng = get_engine("aodk")
            return 200, eng.validate_deeper(Path(q("path")))

        if path == "/api/bl1/gear_template" and method == "GET":
            return 200, bridge.bl1_gear_template(q("kind"), q("bag"))

        if path == "/api/willow/compare_parts" and method == "POST":
            from engines.willow_preview import compare_parts
            return 200, compare_parts(body["game"], body["code"], body["values"], body["slot"], body["candidates"])

        if path == "/api/bl2/reward_preview" and method == "POST":
            from engines.willow_preview import pending_preview
            return 200, {"ok": True, **pending_preview(body["kind"], body["parts"], body["grade"])}

        if path == "/api/willow/gear_preview" and method == "POST":
            from engines.willow_preview import preview
            return 200, {"ok": True, **preview(body["game"], body["code"], body["values"], body.get("previous"))}

        if path == "/api/bl1/hunter_mod" and method == "POST":
            from engines.bl1_hunter_mod import export_mod
            return 200, export_mod(body)

        if path == "/api/bl1/recipe" and method == "GET":
            from engines.bl1_recipes import preset_names
            return 200, preset_names()

        if path == "/api/bl1/recipe" and method == "POST":
            from engines.bl1_recipes import candidate
            return 200, candidate(body)

        if path == "/api/bl1/gear_preview" and method == "POST":
            from engines.bl1_gear_stats import preview
            return 200, {"ok": True, **preview(body["edition"], body["kind"], body["values"])}

        if path == "/api/bl1/recovery_preview" and method == "POST":
            from engines.bl1_recovery import review
            return 200, review(body)[1]

        if path == "/api/bl1/character_copy" and method == "POST":
            from engines.bl1_character import create_copy
            return 200, create_copy(body)

        if path == "/api/bl1/locker":
            from engines import bl1_locker

            if method == "GET":
                from engines.bl1_gear import parse
                return 200, {"ok": True, "entries": [
                    {**entry, "gear_text": parse(entry["code"]).text()} for entry in bl1_locker.read()
                ]}
            if method == "POST":
                return 200, bl1_locker.update(body)

        if path == "/api/bl1/locker_export" and method == "POST":
            from engines.bl1_locker import to_wtl

            return 200, {"ok": True, "text": to_wtl(body["ids"])}

        if path == "/api/bl1/campaign":
            if method == "GET":
                return 200, bridge.read_bl1_campaign(q("path"))
            if method == "POST":
                return 200, bridge.apply_bl1_campaign(body["path"], body["changes"])

        if path == "/api/bl1/campaign_preview" and method == "POST":
            from engines.bl1_campaign import Campaign, transfer_preview
            current = Campaign(Path(body["path"]).read_bytes())
            if body.get("source"):
                donor = Campaign(Path(body["source"]).read_bytes())
                imported = {"format":"vault-save-studio-bl1-campaign", **donor.snapshot()}
            else:
                imported = body["record"]
            return 200, transfer_preview(current, imported, body.get("sections"), body.get("revision"),body.get("merge") is True)

        if path == "/api/bl1/restore_backup" and method == "POST":
            return 200, bridge.stage_bl1_backup(body["source"], body["backup"])

        if path == "/api/bl1/save_details" and method == "GET":
            import hashlib
            from engines.bl1_wsg import parse_wsg

            raw = Path(q("path")).read_bytes()
            info = parse_wsg(raw)
            offset = max(0, min(int(q("offset", "0")), (len(raw) - 1) // 1024 * 1024))
            return 200, {"offset": offset, "size": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
                         "endian": "Little-endian" if info.endian == "<" else "Big-endian",
                         "version": info.version, "revision": info.revision,
                         "hex": raw[offset:offset + 1024].hex()}

        if path == "/api/bl4/toolbox" and method == "POST":
            args = {"path": body.get("path", ""), "user_id": body.get("user_id", "")}
            if "yaml" in body:
                return 200, bridge.apply_toolbox_yaml(
                    **args, revision=body.get("revision", ""), content=body["yaml"],
                )
            return 200, bridge.toolbox_yaml(**args)

        if path == "/api/backpack_duplicates" and method == "POST":
            return 200, bridge.backpack_duplicates(body["game"], body["path"])

        if path == "/api/apply_simple" and method == "POST":
            return 200, bridge.apply_simple(
                body.get("game", ""),
                body.get("path", ""),
                body.get("actions") or {},
                body.get("user_id") or "",
            )

        if path == "/api/items" and method == "GET":
            bag = q("bag") or None
            return 200, {
                "items": bridge.list_items(q("game"), q("path"), bag=bag, user_id=q("user_id")),
                "bags": bridge.item_bags(q("game")),
            }

        if path == "/api/item_bags" and method == "GET":
            return 200, {"bags": bridge.item_bags(q("game"), q("kind"))}

        if path == "/api/gear_frame" and method == "POST":
            from engines.gear_factory import frame
            return 200, frame(body["game"], body["kind"], body.get("selection"))

        if path == "/api/item_bonuses" and method == "GET":
            from engines.oak_items import bonus_choices
            return 200, {"ok":True,"options":bonus_choices(q("game"))}

        if path == "/api/item_draft" and method == "POST":
            return 200, bridge.item_draft(body.get("game"), body.get("code"), body.get("edit"))

        if path == "/api/item_editor" and method == "GET":
            return 200, bridge.item_editor(q("game"), q("path"), q("bag"), int(q("index")), q("user_id"))

        if path == "/api/bl4_library" and method == "GET":
            from engines.bl4_library import search

            return 200, search(q("query"), q("offset", "0"), q("type"), q("rarity"))

        if path == "/api/bl4/decode" and method == "POST":
            from engines.bl4_decode import run

            return 200, run(body.get("action") or "decode", body.get("text") or "")

        if path == "/api/tps_library" and method == "GET":
            from engines.tps_library import search

            return 200, search(q("query"), q("offset") or 0, q("type"), q("rarity"))

        if path == "/api/bl2_library" and method == "GET":
            from engines.bl2_library import search

            return 200, search(q("query"), q("offset") or 0, q("type"), q("rarity"))

        if path == "/api/aodk_library" and method == "GET":
            from engines.aodk_library import search

            return 200, search(q("query"), q("offset") or 0, q("type"), q("rarity"))

        if path == "/api/bl3_library" and method == "GET":
            from engines.bl3_library import search

            return 200, search(q("query"), q("offset", "0"), q("type"), q("rarity"))

        if path == "/api/ttwl_library" and method == "GET":
            from engines.ttwl_library import search

            return 200, search(q("query"), q("offset", "0"), q("type"), q("rarity"))

        if path == "/api/save_search":
            from engines import save_search

            if method == "GET":
                extra = [part for part in (q("folder"),) if part]
                return 200, save_search.search(q("query"), game=q("game"), extra_folders=extra)
            if method == "POST":
                folders = body.get("extraFolders") or body.get("folders") or []
                return 200, save_search.search(
                    body.get("query") or "",
                    game=body.get("game") or "",
                    extra_folders=list(folders),
                )

        if path == "/api/sibling_profile" and method == "GET":
            return 200, bridge.sibling_profile(q("game"), q("path"))

        if path == "/api/cosmetics" and method == "GET":
            return 200, bridge.inspect_cosmetics(q("game"), q("path"), q("user_id"))

        if path == "/api/cosmetics" and method == "POST":
            return 200, bridge.apply_cosmetics(
                body.get("game", ""),
                body.get("path", ""),
                body.get("actions") or {},
                body.get("user_id") or "",
            )

        if path == "/api/apply_items" and method == "POST":
            return 200, bridge.apply_items(
                body.get("game", ""),
                body.get("path", ""),
                body.get("ops") or {},
                body.get("user_id") or "",
            )

        if path == "/api/install" and method == "POST":
            return 200, bridge.install_replace(
                body.get("game", ""), body.get("working", ""), body.get("source", ""), body.get("user_id", "")
            )

        if path == "/api/soft_edit":
            from engines import soft_edit

            if method == "GET":
                return 200, soft_edit.list_modes()
            if method == "POST":
                action = str(body.get("action") or "modes").casefold()
                if action in {"modes", "list"}:
                    return 200, soft_edit.list_modes()
                if action == "gate_simple":
                    return 200, soft_edit.gate_simple_actions(body.get("mode"), body.get("actions") or {})
                if action == "gate_items":
                    return 200, soft_edit.gate_item_ops(body.get("mode"), body.get("ops") or {})
                raise ValueError("Choose a Soft Edit action.")

        if path == "/api/backup_vault":
            from engines import backup_vault

            if method == "GET":
                return 200, backup_vault.list_entries(
                    game=q("game") or "",
                    source=q("source") or "",
                    limit=int(q("limit") or 50),
                )
            if method == "POST":
                action = str(body.get("action") or "list").casefold()
                if action == "list":
                    return 200, backup_vault.list_entries(
                        game=body.get("game") or "",
                        source=body.get("source") or "",
                        limit=int(body.get("limit") or 50),
                    )
                if action == "compare":
                    return 200, backup_vault.compare(body.get("entryId") or body.get("entry_id") or "", body.get("current") or "")
                if action == "restore":
                    return 200, bridge.stage_vault_restore(
                        body.get("game") or "",
                        body.get("source") or "",
                        body.get("entryId") or body.get("entry_id") or "",
                        body.get("user_id") or "",
                    )
                raise ValueError("Choose a Backup Vault action.")

        if path == "/api/sync_sentinel":
            from engines import sync_sentinel

            if method == "GET":
                return 200, sync_sentinel.inspect(game=q("game") or "", source=q("source") or "", working=q("working") or "")
            if method == "POST":
                return 200, sync_sentinel.inspect(
                    game=body.get("game") or "",
                    source=body.get("source") or "",
                    working=body.get("working") or "",
                )

        if path == "/api/edit_coach":
            from engines import edit_mode_coach

            if method == "GET":
                return 200, edit_mode_coach.assess(
                    game=q("game") or "",
                    kind=q("kind") or "character",
                    source=q("source") or "",
                    working=q("working") or "",
                    selected_label=q("label") or "",
                )
            if method == "POST":
                return 200, edit_mode_coach.assess(
                    game=body.get("game") or "",
                    kind=body.get("kind") or "character",
                    source=body.get("source") or "",
                    working=body.get("working") or "",
                    summary=body.get("summary") or {},
                    selected_label=body.get("label") or body.get("selected_label") or "",
                )

        if path == "/api/recipes":
            from engines import recipe_bench

            if method == "GET":
                return 200, recipe_bench.list_recipes(q("game") or "")
            if method == "POST":
                action = str(body.get("action") or "list").casefold()
                if action == "list":
                    return 200, recipe_bench.list_recipes(body.get("game") or "")
                if action == "preview":
                    return 200, recipe_bench.preview(
                        body.get("recipeId") or body.get("recipe_id") or "",
                        game=body.get("game") or "",
                        summary=body.get("summary") or {},
                    )
                if action == "apply":
                    return 200, bridge.apply_recipe(
                        body.get("game") or "",
                        body.get("path") or "",
                        body.get("recipeId") or body.get("recipe_id") or "",
                        body.get("user_id") or "",
                    )
                if action == "save":
                    return 200, recipe_bench.save_custom(body.get("recipe") or body)
                if action == "delete":
                    return 200, recipe_bench.delete_custom(body.get("recipeId") or body.get("recipe_id") or "")
                raise ValueError("Choose a Recipe Bench action.")

        if path == "/api/party_sync":
            from engines import party_sync

            if method == "GET":
                return 200, {"ok": True, "policies": party_sync.available_policies(q("game") or "")}
            if method == "POST":
                action = str(body.get("action") or "preview").casefold()
                if action == "policies":
                    return 200, {"ok": True, "policies": party_sync.available_policies(body.get("game") or "")}
                if action == "preview":
                    return 200, party_sync.preview(
                        body.get("game") or "",
                        body.get("donor") or "",
                        body.get("target") or "",
                        policies=body.get("policies"),
                        user_id=body.get("user_id") or "",
                    )
                if action == "apply":
                    return 200, bridge.apply_party_sync(
                        body.get("game") or "",
                        body.get("target") or "",
                        body.get("donor") or "",
                        body.get("policies"),
                        body.get("user_id") or "",
                    )
                raise ValueError("Choose a Party Sync action.")

        if path == "/api/xp_runs":
            from engines import xp_runs

            if method == "GET":
                return 200, {"ok": True, "presets": xp_runs.available_presets(q("game") or "")}
            if method == "POST":
                action = str(body.get("action") or "preview").casefold()
                if action == "presets":
                    return 200, {"ok": True, "presets": xp_runs.available_presets(body.get("game") or "")}
                if action == "preview":
                    return 200, xp_runs.preview(
                        body.get("game") or "",
                        body.get("path") or body.get("target") or "",
                        body.get("preset") or "",
                        playthrough=int(body.get("playthrough") or 0),
                        level=body.get("level"),
                        user_id=body.get("user_id") or "",
                    )
                if action == "apply":
                    return 200, bridge.apply_xp_runs(
                        body.get("game") or "",
                        body.get("path") or body.get("target") or "",
                        body.get("preset") or "",
                        playthrough=int(body.get("playthrough") or 0),
                        level=body.get("level"),
                        user_id=body.get("user_id") or "",
                    )
                raise ValueError("Choose an XP Runs action.")

        if path == "/api/hybrid":
            from engines import hybrid_builder

            if method == "GET":
                game = q("game") or ""
                return 200, {
                    "ok": True,
                    "layers": hybrid_builder.available_layers(game),
                    "profileLayers": hybrid_builder.available_profile_layers(game),
                    "switchUi": False,
                }
            if method == "POST":
                action = str(body.get("action") or "preview").casefold()
                kind = str(body.get("kind") or "character").casefold()
                if action == "layers":
                    game = body.get("game") or ""
                    return 200, {
                        "ok": True,
                        "layers": hybrid_builder.available_layers(game),
                        "profileLayers": hybrid_builder.available_profile_layers(game),
                    }
                if action == "preview":
                    if kind == "profile":
                        return 200, hybrid_builder.preview_profile(
                            body.get("game") or "",
                            body.get("target") or "",
                            body.get("donor") or "",
                            layers=body.get("layers"),
                            user_id=body.get("user_id") or "",
                        )
                    return 200, hybrid_builder.preview(
                        body.get("game") or "",
                        body.get("target") or "",
                        body.get("donor") or "",
                        layers=body.get("layers"),
                        user_id=body.get("user_id") or "",
                    )
                if action == "apply":
                    return 200, bridge.apply_hybrid(
                        body.get("game") or "",
                        body.get("target") or "",
                        body.get("donor") or "",
                        body.get("layers"),
                        body.get("user_id") or "",
                        kind=kind,
                    )
                raise ValueError("Choose a Hybrid Builder action.")

        if path == "/api/roster":
            from engines import roster_cockpit

            if method == "POST":
                action = str(body.get("action") or "compare").casefold()
                if action == "compare":
                    return 200, roster_cockpit.compare_saves(
                        body.get("game") or "",
                        body.get("left") or "",
                        body.get("right") or "",
                        user_id=body.get("user_id") or "",
                    )
                raise ValueError("Choose what to compare.")

        if path == "/api/timeline":
            from engines import vault_timeline

            if method == "GET":
                return 200, vault_timeline.list_entries(
                    game=q("game") or "",
                    limit=int(q("limit") or 80),
                    bookmark=q("bookmark") or "",
                )
            if method == "POST":
                action = str(body.get("action") or "list").casefold()
                if action == "list":
                    return 200, vault_timeline.list_entries(
                        game=body.get("game") or "",
                        limit=int(body.get("limit") or 80),
                        bookmark=body.get("bookmark") or "",
                    )
                if action == "bookmark":
                    return 200, vault_timeline.set_bookmark(
                        body.get("entryId") or body.get("entry_id") or "",
                        body.get("bookmark") or "",
                    )
                if action == "record":
                    return 200, vault_timeline.record(
                        kind=body.get("kind") or "note",
                        game=body.get("game") or "",
                        summary=body.get("summary") or "",
                        source=body.get("source") or "",
                        working=body.get("working") or "",
                        bookmark=body.get("bookmark") or "",
                        details=body.get("details") or {},
                    )
                raise ValueError("Choose a Vault Timeline action.")

        if path == "/api/export_save" and method == "POST":
            return 200, bridge.export_save(body["game"], body["working"], body["destination"], body.get("user_id", ""))

        if path == "/api/tps/fusion" and method == "POST":
            from engines import tps_fusion
            from engines.registry import get_engine

            action = str(body.get("action") or "preview").casefold()
            layers = body.get("layers") or None
            target = body["target"]
            donor = body["donor"]
            eng = get_engine("tps")
            if action == "preview":
                return 200, tps_fusion.preview(eng, Path(target), Path(donor), layers)
            if action == "apply":
                return 200, bridge.apply_tps_fusion(target, donor, layers)
            raise ValueError("Choose a Fusion action.")

        if path == "/api/ttwl/visage":
            from engines import ttwl_visage

            if method == "GET":
                return 200, ttwl_visage.inspect_visage(Path(q("path")))
            if method == "POST":
                return 200, bridge.apply_ttwl_visage(body["path"], body.get("changes") or {})

        if path == "/api/convert" and method == "POST":
            return 200, bridge.convert_save(
                body.get("game", ""),
                body.get("src", ""),
                body.get("dest", ""),
                body.get("from_id", ""),
                body.get("to_id", ""),
                body.get("mode", ""),
            )

        if path == "/api/dialog/folder" and method == "POST":
            return 200, {"path": _pick_folder()}

        if path == "/api/dialog/open" and method == "POST":
            patterns = body.get("patterns") or [("Save", "*.sav"), ("All", "*.*")]
            pairs = [(str(a), str(b)) for a, b in patterns]
            return 200, {"path": _pick_open(body.get("title") or "Open", pairs)}

        if path == "/api/dialog/save" and method == "POST":
            return 200, {"path": _pick_save(body.get("title") or "Save", body.get("ext") or ".txt", body.get("patterns"))}

        if path == "/api/io/read" and method == "POST":
            p = Path(body.get("path") or "")
            if not p.is_file():
                return 400, {"ok": False, "error": "file not found"}
            return 200, {"ok": True, "text": p.read_text(encoding="utf-8", errors="replace")}

        if path == "/api/io/write" and method == "POST":
            p = Path(body.get("path") or "")
            p.write_text(str(body.get("text") or ""), encoding="utf-8", newline="")
            return 200, {"ok": True, "path": str(p)}

        if path == "/api/parse_import" and method == "POST":
            from engines import item_io

            text = body.get("text") or ""
            bag = body.get("bag") or "backpack"
            filename = body.get("filename") or ""
            if body.get("game")=="bl1":
                import re
                from engines import bl1_locker
                clean=text.lstrip("\ufeff \r\n\t")
                locker_xml=re.match(r"(?:<\?xml[^>]*>\s*)?<INI(?:\s|>)",clean)
                if filename.lower().endswith(".wtl") or locker_xml or clean.startswith("["):
                    rows, skipped=(bl1_locker.from_xml(clean) if locker_xml else bl1_locker.from_wtl(clean))
                    if not rows or skipped:
                        raise ValueError("Some items in that Locker file could not be read. Check it in the Locker first.")
                    return 200, {"items":[{"code":row["code"],"bag":bag} for row in rows]}
            if filename.lower().endswith(".json"):
                doc = json.loads(text.lstrip("\ufeff"))
                if not isinstance(doc, dict) or doc.get("format") != "studio-gear-1" or doc.get("game") != body.get("game"):
                    raise ValueError("Choose a gear file from this game.")
                rows = doc.get("items")
                if not isinstance(rows, list) or not rows or any(not isinstance(row, dict) or
                        not isinstance(row.get("code"), str) or not row["code"].strip() for row in rows):
                    raise ValueError("That gear file is incomplete. Nothing was imported.")
                return 200, {"items": [{"code": row["code"], "bag": row.get("bag") or bag} for row in rows]}
            if body.get("game") == "bl1" and not filename.lower().endswith((".csv", ".xml")) and text.count("\n") >= 12:
                from engines import bl1_gear

                if not text.lstrip().startswith(("BL1(", "bl1(", ";", "<")):
                    import re
                    # A blank part is legal. Only split after a record's numeric trailer.
                    blocks = []
                    lines = []
                    for line in text.lstrip("\ufeff").strip().splitlines():
                        if not line.strip() and (not lines or (len(lines) in (13, 15, 18, 20)
                                and all(re.fullmatch(r"[+-]?\d+", n) for n in lines[-4:]))):
                            if lines:
                                blocks.append("\n".join(lines))
                                lines = []
                        else:
                            lines.append(line.strip())
                    if lines:
                        blocks.append("\n".join(lines))
                    return 200, {"items": [{"code": bl1_gear.parse(block).code(), "bag": bag} for block in blocks]}
            items = item_io.parse_auto(text, filename=filename, default_bag=bag)
            return 200, {
                "items": [{"code": i.code, "bag": i.bag, "level": i.level, "name": i.name} for i in items],
            }

        if path == "/api/export_text" and method == "POST":
            from engines import item_io

            items = body.get("items") or []
            fmt = (body.get("format") or "txt").lower()
            if fmt in ("wtl","locker_xml") and body.get("game")=="bl1":
                from engines.bl1_locker import encode_wtl, encode_xml, entry
                encode = encode_wtl if fmt=="wtl" else encode_xml
                text = encode(entry(item) for item in items)
            elif fmt == "json":
                text = json.dumps({"format": "studio-gear-1", "game": body["game"], "items": items}, indent=2)
            elif fmt == "csv":
                text = item_io.export_csv(items)
            elif fmt == "xml":
                text = item_io.export_xml(items)
            else:
                text = item_io.export_txt(items)
            return 200, {"ok": True, "text": text}

        if path == "/api/ensure_dirs" and method == "POST":
            EXPORTS.mkdir(parents=True, exist_ok=True)
            BACKUPS.mkdir(parents=True, exist_ok=True)
            return 200, {"exports": str(EXPORTS), "backups": str(BACKUPS)}

        return 404, {"ok": False, "error": f"unknown route {method} {path}"}
    except Exception as e:
        return 500, {"ok": False, "error": str(e)}


class Handler(BaseHTTPRequestHandler):
    server_version = "VSSHost/1.2"

    def log_message(self, fmt: str, *args) -> None:
        return

    def _send(self, code: int, payload: Any, content_type: str = "application/json; charset=utf-8", *,
              toolbox_page: bool = False):
        if isinstance(payload, (dict, list)):
            data = json.dumps(payload).encode("utf-8")
        elif isinstance(payload, bytes):
            data = payload
        else:
            data = str(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        if toolbox_page:
            self.send_header("Content-Security-Policy",
                             "default-src 'self' data: blob:; "
                             "script-src 'self' 'unsafe-inline' 'wasm-unsafe-eval' blob:; "
                             "style-src 'self' 'unsafe-inline'; connect-src 'self' blob: data:; "
                             "object-src 'none'; base-uri 'self'; form-action 'none'")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            # A workspace was closed while the browser was loading assets.
            self.close_connection = True

    def do_OPTIONS(self):
        self._send(204, b"", "text/plain")

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/"):
            code, payload = dispatch("GET", parsed.path, {}, parse_qs(parsed.query))
            self._send(code, payload)
            return
        self._static(parsed.path)

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/"):
            origin = self.headers.get("Origin")
            local_origin = f"http://127.0.0.1:{self.server.server_address[1]}"
            if (origin and origin != local_origin) or self.headers.get_content_type() != "application/json":
                self._send(403, {"ok": False, "error": "Expected a JSON request from Vault Save Studio"})
                return
            body = _json_body(self)
            code, payload = dispatch("POST", parsed.path, body, parse_qs(parsed.query))
            self._send(code, payload)
            return
        self._send(404, {"ok": False, "error": "not found"})

    def _static(self, url_path: str):
        rel = url_path.lstrip("/") or "index.html"
        if ".." in rel:
            self._send(400, {"ok": False, "error": "bad path"})
            return
        target = (WEB_ROOT / rel).resolve()
        if not target.is_relative_to(WEB_ROOT.resolve()):
            self._send(400, {"ok": False, "error": "bad path"})
            return
        if target.is_dir():
            target = target / "index.html"
        if not target.is_file():
            self._send(404, {"ok": False, "error": "missing"})
            return
        # Windows file associations may override web MIME types.
        ctype = {".css": "text/css", ".js": "text/javascript", ".html": "text/html",
                 ".wasm": "application/wasm", ".ico": "image/x-icon"}.get(target.suffix.lower())
        if not ctype:
            ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        self._send(200, target.read_bytes(), ctype,
                   toolbox_page=target.suffix == ".html" and target.is_relative_to(WEB_ROOT / "toolbox"))


def start_server(port: int = 0) -> tuple[ThreadingHTTPServer, str]:
    WEB_ROOT.mkdir(parents=True, exist_ok=True)
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    host, bound = httpd.server_address[:2]
    base = f"http://{host}:{bound}"
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd, base

