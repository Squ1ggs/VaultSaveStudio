"""Studio Xbox libraries and embedded cloud transfers."""
import json
import os


import base64
import tempfile
from importlib import import_module
from pathlib import Path
from threading import Lock

from xsave_bridge.games.studio_handoff import export_studio_library, import_studio_library

DOWNLOADS = Path(os.getenv("XSAVE_BRIDGE_DATA") or Path(os.environ["LOCALAPPDATA"]) / "XSaveBridge") / "downloads"

lock = Lock()


TITLE_IDS = {
    "bl1": "366337421", "bl2": "1204533074", "tps": "1246613109",
    "aodk": "1807962365", "bl3": "756981192", "ttwl": "1750701033",
}


def cloud_game(manifest):
    raw = manifest.get("title_id") if isinstance(manifest, dict) else None
    title = str(raw or "").strip().lstrip("0")
    for game, expected in TITLE_IDS.items():
        if title == expected:
            return game
    raise ValueError("Choose an Xbox download for a supported Borderlands game.")


def cloud_review(root, game=None):
    if not root.is_relative_to(DOWNLOADS.resolve()):
        raise ValueError("Choose an Xbox download.")
    from host import cloud_service as cloud
    profile = cloud.session_status().get("profile") or {}
    manifest = json.loads((root / "export_manifest.json").read_text(encoding="utf-8"))
    owner = manifest.get("xuid") if isinstance(manifest, dict) else None
    if not owner or str(owner) != str(profile.get("xuid")):
        raise ValueError("Connect the Xbox account that owns this download.")
    verified = cloud_game(manifest)
    if game is not None and verified != game:
        raise ValueError("Select the matching game in Studio first.")
    result = cloud.preview_upload_changes(root)
    if not result.get("ready") or not result.get("changes"):
        raise ValueError("No changes ready. Install your edits and prepare upload first.")
    return {"account": profile.get("gamertag") or str(owner), "owner": str(owner),
            "files": {item["id"]: item["sha256"] for item in result["changes"]}}


def describe(root):
    manifest = json.loads((root / "export_manifest.json").read_text(encoding="utf-8"))
    game = cloud_game(manifest)
    local = root / "studio/studio_manifest.json"
    if local.is_file():
        meta = json.loads(local.read_text(encoding="utf-8"))
        if (not isinstance(meta, dict) or meta.get("game") != game or
                cloud_game(meta) != game or not isinstance(meta.get("stamp"), str) or
                Path(meta["stamp"]).resolve() != root.resolve()):
            raise ValueError("This local copy belongs to a different Xbox download.")
    return dict(root=str(root), game=game,
                account=str(manifest.get("gamertag") or manifest.get("xuid") or "Unknown account"),
                stamp=root.name, exported=(root / "studio/studio_manifest.json").is_file())


GUIDE = {game: "Select a character to edit its save." for game in ("bl1","bl2","tps","aodk","bl3","ttwl","bl4")}


def inspect_hybrid(game, path):
    result = {"guide": GUIDE[game]}
    if game not in ("bl2", "tps") or not path:
        return result
    if game == "bl2":
        from engines.bl2_hybrid import inspect
        key, stage, objectives, status = "fire", 999999999, [1, 1], 3
    else:
        from engines.tps_hybrid import inspect
        key, stage, objectives, status = "toro", 497, [1, 1, 1, 1, 1, 0, 0], 1
    source = Path(path)
    if source.suffix.lower() != ".sav":
        raise ValueError("Select a character save to inspect its missions.")
    tables = inspect(source)["tables"]
    mission = tables[3].get(key) if len(tables) >= 4 else None
    result.update(file=source.name, count=len(tables), expected=stage)
    if mission:
        # Project-2 c072bdaf: compare the mission only, never classify the whole save.
        result.update(stage=mission.get("stage"), ready=mission.get("status") == 3,
                      matches=mission.get("stage") == stage and mission.get("status") == status
                      and mission.get("objectives") == objectives)
    return result


def preview(root):
    from xsave_bridge.util import sha256_file
    from xsave_bridge.games.studio_handoff import _container_rel
    manifest = json.loads((root / "export_manifest.json").read_text(encoding="utf-8"))
    changed = []
    for blob in manifest["blobs"]:
        name = blob["file_name"]
        for atom in blob["atoms"]:
            file = root / "reconstructed" / _container_rel(name) / atom["atom_name"]
            if not file.is_file():
                file = root / atom["raw_relative_path"]
            if sha256_file(file) != atom["sha256"]:
                changed.append(name)
    return changed


def hybrid_copy(game, body, root=None):
    if game not in {"bl2", "tps"}:
        raise ValueError("Choose Borderlands 2 or The Pre-Sequel.")
    source = Path(body["path"]).resolve(strict=True)
    if source.suffix.lower() != ".sav":
        raise ValueError("Select a character save first.")
    builder = import_module(f"work.make_{game}_hybrid_save")
    folder = root / "studio" if root else Path(body["destination"]).resolve(strict=True)
    if not root and (folder / "studio_manifest.json").exists():
        raise ValueError("To use a new Xbox slot, choose an Xbox download in the hybrid panel.")
    taken = {p.name.lower() for p in folder.glob("*.sav")}
    if root:
        workspace = import_module(f"xsave_bridge.games.{game}.workspace")
        taken.update(c["slot"].lower() for c in workspace.list_hub(root)["characters"])
        if (folder / "studio_manifest.json").exists():
            meta = json.loads((folder / "studio_manifest.json").read_text(encoding="utf-8"))
            from xsave_bridge.util import sha256_file
            if Path(meta["stamp"]).resolve() != root or any(
                sha256_file(folder / row["studio_name"]) != row["sha256"] for row in meta["files"]
            ):
                raise ValueError("Prepare your edits for upload first.")
    slot = next((f"Save{i:04X}.sav" for i in range(1, 1000)
                 if f"save{i:04x}.sav" not in taken and f"save{i:04x}.sav" != source.name.lower()), None)
    if not slot:
        raise ValueError("No free character slot.")
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / slot
        try:
            builder.make_hybrid(source, copy, "HYBRID")
        except SystemExit as exc:
            raise ValueError(str(exc)) from exc
        if root:
            from xsave_bridge.games.bl2.wsg import unwrap_player, wrap_player
            copy.write_bytes(wrap_player(unwrap_player(copy.read_bytes())))
        result = inspect_hybrid(game, copy)
        if not result.get("ready") or result["stage"] != result["expected"]:
            raise ValueError("The boosted turn-in did not pass its check. No copy was saved.")
        data = copy.read_bytes()
    if root:
        workspace.add_save(root, slot=slot, sav_b64=base64.b64encode(data).decode())
        export_studio_library(root)
        result["changes"] = preview(root)
    else:
        with (folder / slot).open("xb") as output:
            output.write(data)
    result["path"] = str(folder / slot)
    return result


def add_local_character(root, game, source, meta):
    """Stage a new slot in an existing local download. No account or network calls."""
    from engines.save_detect import identify
    from engines.registry import get_engine
    from engines.willow_wire import decode_player, read_protobuf, write_protobuf
    from xsave_bridge.games.bl2.wsg import wrap_player, unwrap_player
    from xsave_bridge.util import sha256_file
    if game not in {"bl2", "tps", "bl3", "ttwl"}:
        raise ValueError("Adding a local character requires a BL2, TPS, BL3 or Wonderlands download.")
    library = root / "studio"
    for row in meta["files"]:
        path = library / row["studio_name"]
        if path.resolve().parent != library or sha256_file(path) != row["sha256"]:
            raise ValueError("Prepare existing local edits before adding another save.")
    source = Path(source).resolve(strict=True)
    if game in {"bl3", "ttwl"}:
        from xsave_bridge.games.oak_slots import stage
        return stage(root, game, source, library_meta=meta)
    if source.suffix.lower() != ".sav" or identify(source).get("game") != game:
        raise ValueError("Select a confirmed character save from the same game.")
    info = get_engine(game).inspect(source)
    if not info.ok or info.kind != "character":
        raise ValueError("Choose a readable character, not an account profile.")
    workspace = import_module(f"xsave_bridge.games.{game}.workspace")
    hub = workspace.list_hub(root)
    taken = {f.name.lower() for f in library.glob("*.sav")}
    taken.update(c["slot"].lower() for c in hub["characters"])
    manifest = json.loads((root / "export_manifest.json").read_text("utf8"))
    taken.update(b["file_name"].split(",")[0].split("/")[-1].lower() for b in manifest["blobs"])
    index = next((i for i in range(1,1000) if f"save{i:04x}.sav" not in taken),None)
    if index is None:
        raise ValueError("No free character slot.")
    slot = f"Save{index:04X}.sav"
    player = read_protobuf(decode_player(source.read_bytes()))
    player[20] = [[0,index]]
    data = wrap_player(write_protobuf(player))
    if read_protobuf(unwrap_player(data)) != player:
        raise ValueError("Could not verify the imported character.")
    workspace.add_save(root, slot=slot, sav_b64=base64.b64encode(data).decode())
    export_studio_library(root)
    if (library / slot).read_bytes() != data:
        raise ValueError("Reopen this download to verify the new slot before continuing.")
    return {"ok": True, "slot": slot}


def xbox(action, body):
    game = body["game"]
    if action == "inspect":
        return inspect_hybrid(game, body.get("path"))
    if game not in TITLE_IDS:
        raise ValueError("Xbox editing is unavailable for this title.")
    if action == "copy":
        return hybrid_copy(game, body)
    if action in {"session", "connect", "disconnect", "open-app", "connect-status", "download", "download-status", "job"}:
        from host import cloud_service as cloud
        if action == "session":
            return cloud.session_status()
        if action == "connect":
            return cloud.connect()
        if action == "disconnect":
            return cloud.disconnect()
        if action == "open-app":
            return {"opened": cloud.try_open_xbox_app()}
        if action == "connect-status":
            return cloud.job_status(body.get("job"), "connect")
        if action == "download":
            return cloud.download(TITLE_IDS[game])
        if action == "download-status":
            result = cloud.job_status(body.get("job"), "download")
            if result["status"] == "done":
                root = Path(result["result"]["path"]).resolve(strict=True)
                if not root.is_relative_to(DOWNLOADS.resolve()) or describe(root)["game"] != game:
                    raise ValueError("The download does not match the selected game.")
                result["root"] = str(root)
            return result
        result = cloud.job_status(body.get("job"), "upload")
        result["uploaded"] = result["result"].get("uploaded", False)
        return result

    if action == "list":
        rows = []
        for path in DOWNLOADS.glob("*/*/export_manifest.json"):
            try:
                row = describe(path.parent)
                if row["game"] == game:
                    rows.append(row)
            except (ValueError, RuntimeError, OSError):
                continue
        return {"rows": sorted(rows, key=lambda r: r["stamp"], reverse=True)}
    root = Path(body["root"]).resolve(strict=True)
    row = describe(root)
    if row["game"] != game:
        raise ValueError("Select the matching game in Studio first.")
    if action in {"review", "upload"}:
        review = cloud_review(root, game)
        if action == "review":
            return review
        if body.get("review") != review:
            raise ValueError("The account or files changed. Review the upload again.")
        from host import cloud_service as cloud
        return cloud.upload(root, review, lambda folder: cloud_review(folder, game))
    if action == "stage":
        return hybrid_copy(game, body, root)
    library = root / "studio"
    if action == "open" and not row["exported"]:
        return export_studio_library(root)
    meta = json.loads((library / "studio_manifest.json").read_text(encoding="utf-8"))
    if meta["game"] != game or Path(meta["stamp"]).resolve() != root:
        raise ValueError("This save belongs to another download.")
    if action == "open":
        return {"library_path": str(library)}
    if action == "add-character":
        if Path(body["folder"]).resolve() != library:
            raise ValueError("Reopen the intended download before adding a character.")
        return add_local_character(root, game, body["path"], meta)
    if action == "return":
        if Path(body["folder"]).resolve() != library:
            raise ValueError("Open this Xbox download again first.")
        result = import_studio_library(root)
        result["changes"] = preview(root)
        return result
    raise ValueError("That Xbox action isn't available.")


__vss_component__ = "VaultSaveStudio/slots/1/16cef8d3a069423497cf23d106fe4070"
