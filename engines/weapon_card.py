"""Prepare SQBT card inputs from a Studio draft without sharing the save with the worker."""
from functools import lru_cache
import gzip
import json
from pathlib import Path
from . import bl4_serial as serial


@lru_cache(maxsize=1)
def _catalog():
    with gzip.open(Path(__file__).parent / "data/sqbt_index.json.gz") as f:
        return json.load(f)


def preview(code):
    if not isinstance(code, str) or not code.startswith("@U") or len(code) > 8192 or not code.isascii() or not code.isprintable():
        raise ValueError("Choose a valid BL4 serial.")
    draft = serial.deserialize_serial(code)
    if not draft.get("ok") or not draft.get("header") or not draft.get("level"):
        raise ValueError("Check the BL4 serial and item level.")
    family = str(draft["header"][0])
    database = _catalog()
    if family not in database:
        raise ValueError("No stat data for this item family. You can still edit its code.")
    names, missing, issues, selected = [], [], [], []
    index = serial._weapon_fit().get(family, {}).get("parts", {})
    element = ""
    for group, part in serial._iter_part_refs(draft["text"]):
        root = str(group if group is not None else family)
        key = database.get(root, (None, {}))[1].get(str(part))
        if not key:
            missing.append(f"{root}:{part}")
            continue
        names.append(key)
        suffix = key.split(".")[-1].removeprefix("part_")
        if suffix in ("shock", "radiation", "cryo", "fire", "corrosive", "incendiary") and not element:
            element = "Fire" if suffix == "incendiary" else suffix.title()
        descriptor = index.get("{%d}" % part) if root == family else None
        if descriptor:
            selected.append(descriptor)
    def warn(text):
        issues.append(dict(severity="Check", text=text))
    if missing:
        warn("Unknown parts excluded from the estimate — " + ", ".join(missing[:8]))
    tags = {t for entry in selected for t in entry.get("add", [])}
    for entry in selected:
        label = entry["k"].removeprefix("part_").replace("_", " ").title()
        if entry.get("dep") and tags.isdisjoint(entry["dep"]):
            warn(label + " needs a matching part. Try Auto-fit or keep the custom layout.")
        if any(set(other.get("add", [])).intersection(entry.get("excl", [])) for other in selected if other is not entry):
            warn(label + " may conflict with another part.")
    meta = serial._family_names().get(family, {})
    return dict(ok=True, set=database[family][0], item_type=meta.get("item_type",""),
                manufacturer=meta.get("manufacturer",""), name=meta.get("name",""),
                level=draft["level"], part_names=names, element=element, issues=issues)
