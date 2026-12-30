# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all
from work.build_credits import generate
from config import APP_VERSION
from PyInstaller.utils.win32.versioninfo import VSVersionInfo, FixedFileInfo, StringFileInfo, StringTable, StringStruct, VarFileInfo, VarStruct
version_tuple = tuple(map(int, APP_VERSION.split("."))) + (0,)
windows_version = VSVersionInfo(
    ffi=FixedFileInfo(filevers=version_tuple, prodvers=version_tuple, mask=0x3f, flags=0, OS=0x40004, fileType=1, subtype=0, date=(0,0)),
    kids=[StringFileInfo([StringTable("040904B0", [
        StringStruct("ProductName", "Vault Save Studio"),
        StringStruct("FileDescription", "Vault Save Studio"),
        StringStruct("OriginalFilename", "VaultSaveStudio.exe"),
        StringStruct("FileVersion", APP_VERSION),
        StringStruct("ProductVersion", APP_VERSION)])]),
        VarFileInfo([VarStruct("Translation", [1033,1200])])])
generate()

datas = [('third_party', 'third_party'), ('engines', 'engines'), ('bridge', 'bridge'), ('host', 'host'), ('web', 'web'), ('ui', 'ui'), ('assets', 'assets'), ('config.py', '.'), ('xsave_bridge/broker/scripts', 'xsave_bridge/broker/scripts')]
datas += [(name, '.') for name in ('LICENSE.txt','XSaveBridge-LICENSE.txt', 'THIRD_PARTY_NOTICES.md')]
binaries = []
hiddenimports = ['Crypto', 'Crypto.Cipher', 'Crypto.Util.Padding', 'yaml', 'webview', 'google.protobuf', 'google.protobuf.descriptor', 'google.protobuf.internal', 'google.protobuf.message', 'OakSave_pb2', 'OakShared_pb2', 'OakProfile_pb2', 'engines.bl1', 'engines.bl1_wsg', 'engines.bl2', 'engines.willow_profile', 'engines.willow_items', 'lzokay', 'engines.bl3', 'engines.bl4', 'engines.bl4_inv', 'engines.bl4_serial', 'engines.oak_items', 'engines.item_io', 'engines.ttwl', 'bl3save', 'bl3save.datalib', 'ttwlsave', 'ttwlsave.datalib', 'engines.bl4_cosmetics', 'engines.oak_cosmetics', 'engines.profile_editor', 'host.app', 'host.api', 'ui.items_panel']
hiddenimports += ['host.xbox','host.cloud_service','httpx','cryptography','anyio._backends._asyncio','work.make_bl2_hybrid_save','work.make_tps_hybrid_save','xsave_bridge.games.bl2.workspace','xsave_bridge.games.tps.workspace','tkinter.filedialog']
tmp_ret = collect_all('certifi')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('google')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('webview')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]


# Never collect local caches, saves or working data through a directory glob.
from pathlib import Path
def release_data(dest, source):
    if dest.endswith("pywebview-android.jar"):
        return False
    if dest.replace(chr(92), "/") in {"base_library.zip", "certifi/cacert.pem"}:
        return True
    path = dest.replace(chr(92), "/").lower()
    if path.startswith(("web/toolbox/assets/mods/", "web/toolbox/assets/data/readme")) or path in {"web/toolbox/snapshot.txt","third_party/notices/cpython-3.13.13.txt","third_party/notices/libffi.txt"}: return False
    # Imported modules are already bundled in the Python archive.
    if path.endswith(".py") and (path=="config.py" or path.startswith(("host/", "engines/", "ui/", "bridge/", "work/", "xsave_bridge/"))):
        return False
    if path.startswith("engines/data/cosmetics_handoff/"):
        return False
    if path.startswith("third_party/ttwl/") or path.startswith("third_party/ttwlsave/cli_") or path.endswith("/gen_inventory_db.py"):
        return False
    if path.endswith("/bl2_hybrid.json") or path.startswith("third_party/protos/"):
        return False
    if path.startswith("third_party/borderlands/") or path.endswith(("bl3_lootlemon_items.csv", "bl3-custom.csv", "zakism-bl3-copying.txt","borderlands2-cli.txt")):
        raise RuntimeError("Retired RC4 dependency in build: " + path)
    p = Path(source)
    return ("__pycache__" not in p.parts and p.suffix.lower() not in
            {".pyc", ".sav", ".bak", ".log", ".zip", ".env", ".pem", ".key"}
            and p.name.lower() not in {"studio-session.json", "session.json", "config.json", "vault_timeline.json"})
a = Analysis(
    ['editor_app.py'],
    pathex=["third_party"],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest","_pytest","numpy", "borderlands", "PyInstaller", "setuptools", "_distutils_hack", "altgraph",
              "pefile", "ordlookup", "win32ctypes", "zstandard"],
    noarchive=False,
    optimize=0,
)
a.datas = [entry for entry in a.datas if release_data(entry[0], entry[1])]
# Windows 10/11 provide UCRT; the official x64 Microsoft VC runtime is a
# separately installed prerequisite. Do not redistribute the native CRT DLLs.
def os_runtime(name):
    name = name.lower()
    return name.startswith(("api-ms-win-", "vcruntime", "msvcp")) or name == "ucrtbase.dll"
a.binaries = [entry for entry in a.binaries if not os_runtime(entry[0])]
required = {"web/js/sqbt/worker.js","web/js/sqbt/catalog.bin","web/js/sqbt/calculator.js","engines/data/sqbt_index.json.gz","engines/data/bl4_weapon_fit.json.gz","engines/data/oak_part_names.json","engines/data/ttwl_loc_names.json","engines/data/oak_gvas_headers.json","engines/data/tps_uniques.json","web/js/ui/bl4-decode-tools.js","web/js/ui/advanced.js","engines/data/studio_bl3_parts.json", "base_library.zip", "certifi/cacert.pem", "web/credits.json", "web/toolbox/LICENSE_Version2.txt"}
missing = required - {row[0].replace(chr(92), "/") for row in a.datas}
if missing:
    raise RuntimeError(f"Missing runtime resources: {missing}")
missing_modules = {"host.api","host.cloud_service","host.xbox","engines.willow_codec","engines.willow_wire","bridge.parser_bridge","config"} - {entry[0] for entry in a.pure}
if missing_modules:
    raise RuntimeError(f"Missing compiled modules: {missing_modules}")
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='VaultSaveStudio',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    version=windows_version,
    icon='assets/vault-save-studio.ico',
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

