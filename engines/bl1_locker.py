"""Local, save-independent Borderlands gear locker."""

import configparser
import json
import os
import tempfile
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from threading import RLock

from config import ROOT
from .bl1_gear import Gear, parse


LOCKER_PATH = ROOT / "bl1-locker.json"
_LOCK = RLock()


def read():
    try:
        return json.loads(LOCKER_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []


def entry(source):
    gear = parse(source["code"])
    rating = int(source.get("rating", 0))
    if not 0 <= rating <= 5:
        raise ValueError("Choose a rating from 0 to 5")
    return {"id": uuid.uuid4().hex, "code": gear.code(), "kind": gear.kind,
            "level": gear.level, "name": str(source.get("name") or gear.name)[:120],
            "notes": str(source.get("notes") or "")[:4000], "rating": rating}


def from_wtl(text):
    config = configparser.ConfigParser(interpolation=None, strict=False)
    config.read_string(text.lstrip("\ufeff"))
    imported, skipped = [], 0
    for name, values in config.items():
        if name == config.default_section:
            continue
        kind = values.get("type", "").casefold()
        count = {"weapon": 14, "item": 9}.get(kind)
        if not count:
            skipped += 1
            continue
        parts = [values.get(f"part{index + 1}", "None") for index in range(count)]
        if parts[0].lower() == "none":
            skipped += 1
            continue
        quantity = values.get("Ammo", values.get("Quantity", "0")) if count == 14 else values.get("Quantity", "1")
        code = "\n".join([*parts, quantity, values.get("Quality", "0"), "0", values.get("Level", "0")])
        try:
            imported.append(entry({"name": name, "code": code,
                                   "notes": values.get("description", "").strip('"'),
                                   "rating": values.get("rating", "0")}))
        except (ValueError, KeyError):
            skipped += 1
    return imported, skipped


def from_xml(text):
    root = ET.fromstring(text.lstrip("\ufeff"))
    if root.tag != "INI":
        raise ValueError("Choose a WillowTree Locker XML file.")
    imported, skipped = [], 0
    for row in root.findall("Section"):
        count = 14 if row.find("Part14") is not None else 9
        parts = tuple(row.findtext(f"Part{index + 1}") or "None" for index in range(count))
        if parts[0].casefold() == "none":
            skipped += 1
            continue
        try:
            quantity = int(row.findtext("RemAmmo_Quantity") or 0) & 0xFFFFFFFF
            gear = Gear(parts, quantity, 0, int(row.findtext("IsJunk") or 0), int(row.findtext("IsLocked") or 0))
            gear = gear.edited(level=int(row.findtext("Level") or 0), quality=int(row.findtext("Quality") or 0))
            imported.append(entry({"name": row.findtext("Name"), "notes": row.findtext("Description"),
                                   "rating": int(row.findtext("Rating") or 0), "code": gear.code()}))
        except (ValueError, KeyError):
            skipped += 1
    return imported, skipped


def to_wtl(ids):
    wanted = set(ids)
    return encode_wtl(row for row in read() if row["id"] in wanted)


def encode_xml(rows):
    """Write Locker sections without changing the local collection."""
    root = ET.Element("INI")
    for row in rows:
        gear = parse(row["code"])
        section = ET.SubElement(root,"Section")
        fields = gear.text().splitlines()
        count = len(gear.parts)
        quantity,quality,_,level,junk,locked = fields[count:]
        metadata = {"Name":row["name"],"Type":gear.kind.title(),"Description":row["notes"],
                    "Rating":row["rating"],"RemAmmo_Quantity":quantity,"Level":level,
                    "Quality":quality,"IsJunk":junk,"IsLocked":locked}
        for key,value in metadata.items():
            ET.SubElement(section,key).text = str(value)
        for number,value in enumerate(fields[:count],1):
            ET.SubElement(section,f"Part{number}").text = value
    ET.indent(root)
    return ET.tostring(root,encoding="unicode",xml_declaration=True)


def encode_wtl(rows):
    sections = []
    for row in rows:
        gear = parse(row["code"])
        fields = gear.text().splitlines()
        count = len(gear.parts)
        quantity, quality, _, level = fields[count:count + 4]
        name = " ".join(row["name"].replace("[", "(").replace("]", ")").splitlines())
        notes = row["notes"].replace("\r", "").replace("\n", "\n  ")
        section = [f"[{len(sections) + 1:03d} {name}]", f"Type={gear.kind.title()}", f"Rating={row['rating']}",
                   f"Description={notes}", f"{'Ammo' if gear.kind == 'weapon' else 'Quantity'}={quantity}",
                   f"Quality={quality}", f"Level={level}"]
        section.extend(f"Part{i + 1}={part}" for i, part in enumerate(fields[:count]))
        sections.append("\n".join(section))
    return "\n\n".join(sections) + "\n"


def update(payload):
    with _LOCK:
        entries = read()
        action = payload["action"]
        skipped = 0
        if action == "add":
            entries.extend(map(entry, payload["entries"]))
        elif action == "import_wtl":
            text = payload["text"]
            clean = text.lstrip("\ufeff \r\n\t")
            if clean.startswith("<"):
                imported, skipped = from_xml(clean)
            elif clean.startswith("[") or clean.startswith((";", "#")):
                imported, skipped = from_wtl(clean)
            else:
                imported = [entry({"code":clean})]
            if not imported:
                raise ValueError("No valid gear found in this Locker file.")
            entries.extend(imported)
        elif action == "update":
            old = next((row for row in entries if row["id"] == payload["id"]), None)
            if old is None:
                raise ValueError("That Locker item was removed.")
            old.update(entry({**old, **payload["fields"], "code": old["code"]}) | {"id": old["id"]})
        elif action == "remove":
            ids = set(payload["ids"])
            entries = [row for row in entries if row["id"] not in ids]
        else:
            raise ValueError("Choose a locker action")
        with tempfile.TemporaryDirectory(dir=LOCKER_PATH.parent) as folder:
            temp = Path(folder) / LOCKER_PATH.name
            temp.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(temp, LOCKER_PATH)
        return {"ok": True, "entries": entries, "skipped": skipped}
