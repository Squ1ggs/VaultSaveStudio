"""Produce the in-app licence picker and the portable licence document."""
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
    entries = [
        ("Vault Save Studio", read(ROOT / "LICENSE.txt")),
        ("Squ1ggs · XSave Bridge", read(ROOT / "XSaveBridge-LICENSE.txt")),
        ("Squ1ggs · Scooter’s Toolbox", read(ROOT / "web/toolbox/LICENSE_Version2.txt")),
        ("Scooter’s Toolbox · contributors", read(ROOT / "web/toolbox/CONTRIBUTORS_Version2.md")),
    ]
    notice = read(ROOT / "third_party/NOTICES.txt")
    intro, *sections = notice.split("\n\n=== ")
    entries.append(("External components", intro))
    for section in sections:
        title, text = section.split(" ===\n", 1)
        entries.append((title, text.strip()))
    if not sections or len({title for title, _ in entries}) != len(entries):
        raise ValueError("Check the component headings in third_party/NOTICES.txt")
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
    assert all(v for _,v in entries)
    if any("standard MIT license text continues" in v for _,v in entries):
        raise RuntimeError("Incomplete notice")
    (ROOT/"web/credits.json").write_bytes(json.dumps(entries,ensure_ascii=False).encode())
    return len(entries)


if __name__ == "__main__":
    print(generate(), "credit entries")
