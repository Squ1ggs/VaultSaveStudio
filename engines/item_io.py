"""Cross-game item import/export (txt / csv / VSS xml)."""
from __future__ import annotations

import csv
import io
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Iterable


@dataclass
class ImportedItem:
    code: str
    bag: str = "backpack"
    name: str = ""
    level: int | None = None


_SECTION = re.compile(r"^\s*;\s*(bank|backpack|lost.?loot|weapons|items|equipped|stash|gun.?rack)\s*$", re.I)
_BAG_ALIAS = {
    "bank": "bank",
    "backpack": "backpack",
    "lostloot": "lost_loot",
    "lost_loot": "lost_loot",
    "lost loot": "lost_loot",
    "weapons": "backpack",
    "items": "backpack",
    "equipped": "equipped",
    "stash": "stash",
    "gunrack": "gun_rack",
    "gun_rack": "gun_rack",
}
_GEAR_CODE = re.compile(r"^(?:(?:BL[123]|BLOZ|TPS|BPS|WL|TTWL)\(|@U)", re.I)
_CSV_HEADERS = {
    "code": ("code", "serial", "item code", "item - code"),
    "name": ("name", "label", "item", "item - name"),
    "level": ("level", "item level", "item - level"),
    "bag": ("bag", "inventory bag"),
}


def _export_code(item: dict) -> str:
    return str(item.get("code") or item.get("serial") or "").strip()


def _norm_bag(raw: str) -> str:
    key = raw.strip().lower().replace("-", "_")
    key = key.replace(" ", "")
    if key in _BAG_ALIAS:
        return _BAG_ALIAS[key]
    if "lost" in key:
        return "lost_loot"
    return _BAG_ALIAS.get(key, "backpack")


def parse_txt(text: str, default_bag: str = "backpack") -> list[ImportedItem]:
    bag = default_bag
    out: list[ImportedItem] = []
    for line in text.lstrip("\ufeff").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        m = _SECTION.match(s)
        if m:
            bag = _norm_bag(m.group(1))
            continue
        if s.startswith(";"):
            continue
        out.append(ImportedItem(code=s, bag=bag))
    return out


def parse_csv(text: str, default_bag: str = "backpack") -> list[ImportedItem]:
    out: list[ImportedItem] = []
    reader = csv.reader(io.StringIO(text.lstrip("\ufeff"), newline=""))
    columns = {}
    for row in reader:
        if not row or not any(cell.strip() for cell in row):
            continue
        headers = {cell.strip().casefold(): index for index, cell in enumerate(row)}
        mapped = {key: next(headers[name] for name in aliases if name in headers)
                  for key, aliases in _CSV_HEADERS.items() if any(name in headers for name in aliases)}
        if "code" in mapped:
            columns = mapped
            continue
        def cell(index):
            return row[index].strip() if index is not None and index < len(row) else ""

        if columns:
            name, code, level, bag = (cell(columns.get(key)) for key in ("name", "code", "level", "bag"))
        elif len(row) == 1 or _GEAR_CODE.match(cell(0)):
            name, code, level, bag = "", cell(0), cell(1), cell(2)
        else:
            name, code, level, bag = (cell(index) for index in range(4))
        if not code:
            continue
        out.append(ImportedItem(code, _norm_bag(bag) if bag else default_bag, name,
                                int(level) if level.isdigit() else None))
    return out


def parse_xml(text: str, default_bag: str = "backpack") -> list[ImportedItem]:
    root = ET.fromstring(text)
    out: list[ImportedItem] = []
    for el in root.findall(".//item"):
        code = (el.get("code") or el.get("serial") or (el.text or "")).strip()
        if not code:
            continue
        bag = _norm_bag(el.get("bag") or default_bag)
        name = el.get("name") or ""
        level = el.get("level")
        out.append(
            ImportedItem(
                code=code,
                bag=bag,
                name=name,
                level=int(level) if level and str(level).isdigit() else None,
            )
        )
    return out


def parse_auto(text: str, filename: str = "", default_bag: str = "backpack") -> list[ImportedItem]:
    name = filename.lower()
    stripped = text.lstrip("\ufeff \t\r\n")
    if name.endswith(".xml") or stripped.startswith("<"):
        return parse_xml(text, default_bag)
    if name.endswith(".csv"):
        return parse_csv(text, default_bag)
    return parse_txt(text, default_bag)


def export_txt(items: Iterable[dict], *, group_by_bag: bool = True) -> str:
    rows = list(items)
    if not group_by_bag:
        return "\n".join(code for it in rows if (code := _export_code(it)))
    by_bag: dict[str, list[str]] = {}
    for it in rows:
        code = _export_code(it)
        if not code:
            continue
        bag = str(it.get("bag") or "backpack")
        by_bag.setdefault(bag, []).append(code)
    parts: list[str] = []
    for bag, codes in by_bag.items():
        parts.append(f"; {bag}")
        parts.extend(codes)
        parts.append("")
    return "\n".join(parts).rstrip() + "\n"


def export_csv(items: Iterable[dict]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["name", "code", "level", "bag"])
    for it in items:
        code = _export_code(it)
        if not code:
            continue
        w.writerow(
            [
                it.get("label") or it.get("name") or "",
                code,
                it.get("level") if it.get("level") is not None else "",
                it.get("bag") or "backpack",
            ]
        )
    return buf.getvalue()


def export_xml(items: Iterable[dict]) -> str:
    root = ET.Element("items")
    root.set("schema", "vault-save-studio")
    for it in items:
        code = _export_code(it)
        if not code:
            continue
        el = ET.SubElement(root, "item")
        el.set("bag", str(it.get("bag") or "backpack"))
        el.set("code", code)
        if it.get("label") or it.get("name"):
            el.set("name", str(it.get("label") or it.get("name")))
        if it.get("level") is not None:
            el.set("level", str(it.get("level")))
    return ET.tostring(root, encoding="unicode")
