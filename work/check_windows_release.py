"""Check the build and optionally launch in an isolated, disposable BL4 test folder."""
import json
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from PyInstaller.archive.readers import CArchiveReader
from config import APP_VERSION
from engines.bl4 import encrypt_yaml_bytes

exe=Path("dist/VaultSaveStudio.exe")
archive=CArchiveReader(str(exe))
modules=archive.open_embedded_archive("PYZ.pyz").toc
for name in archive.toc:
    rel=name.replace(chr(92),"/").lower()
    assert not (rel.endswith(".py") and (rel=="config.py" or rel.startswith(("host/","engines/","ui/","bridge/","work/","xsave_bridge/")))),rel
for path in [Path("host/xbox.py"),Path("host/cloud_service.py"),Path("engines/willow_codec.py"),Path("engines/willow_wire.py"),*Path("web/js").rglob("*.js"),Path("web/css/studio.css"),Path("config.py"),
             Path("engines/gear_factory.py"),Path("engines/bl4.py"),Path("engines/save_harvest.py"),
             Path("engines/bl2_hybrid.py"),
             Path("engines/bl1_recipes.py"),Path("engines/willow_campaign.py"),
             Path("bridge/parser_bridge.py"),Path("engines/edit_mode_coach.py"),Path("host/api.py")]:
    if path.suffix==".py":
        assert ".".join(path.with_suffix("").parts) in modules,path
        continue
    assert archive.extract(str(path))==path.read_bytes(),path
with ZipFile(f"VaultSaveStudio-{APP_VERSION}-portable.zip") as package:
    assert package.testzip() is None
    entries = json.loads(archive.extract(str(Path("web/credits.json"))))
    assert entries == json.loads(Path("web/credits.json").read_bytes())
    document = package.read("VaultSaveStudio/LICENSE.txt").decode("utf-8")
    assert all(body and body in document for _, body in entries)
    assert not any("/notices/" in name.lower() for name in package.namelist())
    assert not any("third_party/notices/" in name.replace(chr(92), "/").lower() for name in archive.toc)
    for retired in ("ttwlbase", "ttwlprofile", "ttwlsave"):
        assert f"ttwlsave.{retired}" not in modules
        assert str(Path("third_party/ttwlsave") / (retired + ".py")) not in archive.toc
    for file in (exe,Path("vss-core.exe")):
        assert package.read("VaultSaveStudio/"+file.name)==file.read_bytes()
print("Verified portable archive and embedded app files",APP_VERSION,flush=True)
if "--launch" in sys.argv:
    with TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        root=Path(folder)
        account="76561198000000123"
        saves=root/"TestSaves"/account/"Profiles/client"
        saves.mkdir(parents=True)
        original=encrypt_yaml_bytes(b"state:\n  char_name: ReleaseCheck\n",account)
        (saves/"1.sav").write_bytes(original)
        (root/"config.json").write_text(json.dumps(dict(last_game="bl4",game_folders=dict(bl4=str(root/"TestSaves")))))
        shutil.copyfile(exe,root/exe.name)
        subprocess.run([str(root/exe.name)],cwd=root,check=True)
        assert (saves/"1.sav").read_bytes()==original
        assert len(list((root/"Exports").glob("work-bl4-*/1.sav")))==1
        print("Packaged working copy verified")
