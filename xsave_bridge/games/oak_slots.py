"""Add a numeric Xbox slot to a local BL3 or Wonderlands download."""
from pathlib import Path
import json
import tempfile

from xsave_bridge.util import atomic_write_bytes, atomic_write_json, sha256_bytes
from xsave_bridge.wgs.export import export_wgs_from_raw

TITLES = {"756981192": "bl3", "1750701033": "ttwl"}


def _slot(root, manifest, requested):
    used = set()
    for blob in manifest["blobs"]:
        name = blob["file_name"].split(",")[0].replace("\\", "/").split("/")[-1]
        if name.isdecimal():
            used.add(int(name))
    for folder in ("raw_atoms", "reconstructed", "studio"):
        directory = root / folder
        if directory.resolve() != directory:
            raise ValueError("Open an unmodified Xbox download folder.")
        if directory.is_dir():
            used.update(int(p.stem) for p in directory.iterdir() if p.stem.isdecimal())
    for number in range(1, 100):
        if number not in used and (requested is None or str(number) == requested):
            return number
    raise ValueError("No free Xbox slot available. Your existing characters are unchanged.")


def _reference(root, manifest):
    """An existing save from this download, preferring a character over the profile."""
    from engines.gvas_oak import GvasFile, is_profile_sg_type

    profile = None
    for blob in manifest["blobs"]:
        if blob.get("local_new"):
            continue
        for atom in blob["atoms"]:
            try:
                save = GvasFile(root / atom["raw_relative_path"])
            except (OSError, ValueError):
                continue
            if not is_profile_sg_type(save.sg_type):
                return save
            profile = profile or save
    return profile


def _prepare(game, source, number, folder, preserve_id, reference=None):
    from engines.registry import get_engine
    from engines.save_detect import identify

    if source.suffix.lower() != ".sav" or identify(source).get("game") != game:
        raise ValueError("Choose a character save from the selected game.")
    engine = get_engine(game)
    original = engine.inspect(source)
    if not original.ok or original.kind != "character":
        raise ValueError("Select a readable character save instead of a profile.")
    if original.summary.get("platform", "pc") != "pc":
        raise ValueError("Choose a supported PC-format character for this Xbox download.")
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        dest = Path(temp) / f"{number}.sav"
        dest.write_bytes(source.read_bytes())
        if not preserve_id:
            result = engine.apply_simple(dest, {"set_save_game_id": number, "randomize_guid": True})
            if not result.ok:
                raise ValueError(result.error or "Could not assign a new character ID.")
        if reference is not None:
            from engines.gvas_oak import GvasFile

            save = GvasFile(dest)
            save.match_character(reference)
            save.write(dest, save.protobuf)
            if GvasFile(dest).protobuf != save.protobuf:
                raise ValueError("Could not convert this character for the Xbox download.")
        check = engine.inspect(dest)
        guid = check.summary.get("save_guid") if check.ok else None
        if (not guid or check.kind != "character" or check.summary.get("save_game_id") != number
                or (not preserve_id and guid == original.summary.get("save_guid"))):
            raise ValueError("Could not verify the new slot and character ID.")
        return dest.read_bytes()


def stage(root, game, source, *, library_meta=None, carry_slot=None):
    """Commit only new files. A refresh keeps the ID assigned on first import."""
    root = root.resolve()
    manifest_path = root / "export_manifest.json"
    before = manifest_path.read_bytes()
    manifest = json.loads(before)
    if TITLES.get(str(manifest.get("title_id"))) != game or not manifest.get("blobs"):
        raise ValueError("Open a matching Xbox download with an existing profile or character.")
    if not manifest.get("xuid"):
        raise ValueError("Download the Xbox saves again to confirm their owner.")
    index = _slot(root, manifest, carry_slot)
    slot = str(index)
    file_name = slot + ",savedgame"
    studio_name = slot + ".sav"
    data = _prepare(game, source, index, root, carry_slot is not None, _reference(root, manifest))
    raw = Path("raw_atoms", slot, "data")
    recon = Path("reconstructed", slot, "data")
    atom = dict(atom_name="data", atom_id="", raw_relative_path=raw.as_posix(),
                size_bytes=len(data), sha256="pending-local-save")
    manifest["blobs"].append(dict(file_name=file_name, display_name=slot, local_new=True,
                                  client_file_time=None, etag=None, reported_size=len(data), atoms=[atom]))
    paths = [root / raw, root / recon]
    if library_meta is not None:
        local = root / "studio" / "studio_manifest.json"
        old_meta = local.read_bytes()
        if json.loads(old_meta) != library_meta:
            raise ValueError("The local library changed. Reopen the download.")
        paths.append(local.parent / studio_name)
        entry = dict(studio_name=studio_name, file_name=file_name, container=slot,
                     atom_name="data", reconstructed=recon.as_posix(), raw_relative_path=raw.as_posix(),
                     sha256=sha256_bytes(data), size=len(data))
        updated = dict(library_meta, files=[*library_meta["files"], entry])
    created = []
    committed = False
    try:
        for path in paths:
            path.parent.mkdir(exist_ok=True, parents=True)
            if path.resolve() != path:
                raise ValueError("Unexpected Xbox slot location.")
            with path.open("xb") as stream:
                created.append(path)
                stream.write(data)
            if path.read_bytes() != data:
                raise ValueError("Could not verify the new character copy.")
        if manifest_path.read_bytes() != before:
            raise ValueError("The download changed. Reopen it before adding a character.")
        atomic_write_json(manifest_path, manifest)
        committed = True
        export_wgs_from_raw(root)
        if library_meta is not None:
            atomic_write_json(local, updated)
    except Exception:
        if committed:
            atomic_write_bytes(manifest_path, before)
        for path in reversed(created):
            path.unlink(missing_ok=True)
            if path.parent.name == slot and not any(path.parent.iterdir()):
                path.parent.rmdir()
        raise
    return {"ok": True, "slot": studio_name}
