"""Build a searchable local credits collection from vendored and installed licence files."""
import json
from pathlib import Path
from importlib.metadata import distribution

ROOT = Path(__file__).resolve().parents[1]


def read(p):
    try:
        return p.read_text("utf-8-sig").strip()
    except UnicodeDecodeError:
        return p.read_text("cp1252").strip()


def generate():
    files = {"Freeware licence": "LICENSE.txt", "Vault Save Studio": "THIRD_PARTY_NOTICES.md",
             "Scooter’s Toolbox · contributors": "web/toolbox/CONTRIBUTORS_Version2.md",
             "Scooter’s Toolbox · MIT and libraries": "web/toolbox/LICENSE_Version2.txt",
             "Embedded Xbox service": "XSaveBridge-LICENSE.txt",
             "Starter Library": "engines/data/starter_library/SOURCES.md"}
    entries = [(name,read(ROOT / path)) for name,path in files.items()]
    for p in sorted((ROOT/"third_party/notices").glob("*.txt")):
        if p.name in {"CPYTHON-3.13.13.txt","LIBFFI.txt","PYTHON-PACKAGES.txt","SCOOTERS-TOOLBOX.txt","TOOLBOX-CONTRIBUTORS.txt","STARTER-LIBRARY.txt"}: continue
        entries.append((p.stem, read(p)))
    start = len(entries)
    packages = ("bcrypt click rich markdown-it-py mdurl pygments anyio bottle certifi cffi clr_loader cryptography h11 httpcore httpx idna lzokay "
                "packaging pillow protobuf pycparser pycryptodome pyinstaller pythonnet pywebview "
                "pyyaml typing_extensions")
    for name in packages.split():
        d = distribution(name)
        texts = [read(Path(d.locate_file(f))) for f in d.files or []
                 if f.name.lower().startswith(("license","copying","notice")) and ".dist-info/" in str(f)]
        if not texts:
            raise RuntimeError("Missing licence for "+name)
        entries.append((name+" "+d.version, "\n\n".join(dict.fromkeys(texts))))
    (ROOT/"third_party/notices/PYTHON-PACKAGES.txt").write_text("\n\n".join(k+"\n"+v for k,v in entries[start:]),encoding="utf8")
    assert all(v for _,v in entries)
    if any("standard MIT license text continues" in v for _,v in entries):
        raise RuntimeError("Incomplete notice")
    (ROOT/"web/credits.json").write_bytes(json.dumps(entries,ensure_ascii=False).encode())
    return len(entries)


if __name__ == "__main__":
    print(generate(), "credit entries")
