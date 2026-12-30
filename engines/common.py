from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
import tempfile
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_dir(p: Path) -> Path:
    p.mkdir(parents=True, exist_ok=True)
    return p


@dataclass
class SaveCard:
    game: str
    kind: str  # character | profile
    path: str
    label: str
    subtitle: str = ""
    platform_hint: str = "pc"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class InspectResult:
    ok: bool
    game: str
    kind: str
    path: str
    summary: dict[str, Any] = field(default_factory=dict)
    items: list[dict[str, Any]] = field(default_factory=list)
    unsupported: list[str] = field(default_factory=list)
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PatchResult:
    ok: bool
    changes: list[str] = field(default_factory=list)
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class GameEngine:
    id: str = ""
    title: str = ""
    default_rel_paths: tuple[str, ...] = ()
    # bags this game can show in the Items UI
    item_bags: tuple[str, ...] = ("backpack",)
    character_bags: tuple[str, ...] = ("backpack",)
    profile_bags: tuple[str, ...] = ()
    profile_filename_hints: tuple[str, ...] = ("profile.sav", "profile.bin", "Profile.sav")
    # Character level slider max for Simple tab
    max_character_level: int = 80
    # Currency / challenge labels for Character tab
    currency_label: str = "Money / cash"
    premium_currency_label: str = "Eridium"
    mayhem_label: str = "Mayhem"

    def editor_caps(self) -> dict[str, Any]:
        """UI feature flags so the Studio only shows ops that matter for this game."""
        return {
            "paste_codes": True,
            "remove": True,
            "duplicate": True,
            "move_bag": True,
            "copy_bag": True,
            "set_level": True,
            "mass_level": True,
            "match_level": True,
            "mayhem": False,
            "favorite": False,
            "junk": False,
            "import_export": True,
            "replace_code": True,
            "parts_view": True,
            "parts_edit": False,
            "cosmetics": True,
            "clear_lost_loot": False,
            "needs_user_id": False,
            "convert": False,
            "character_mayhem": False,
            "character_premium": True,
            "simple_presets": [
                "max_money",
                "max_premium",
                "max_skills",
                "max_backpack",
                "items_to_level",
            ],
            "level_column": "Lv",
            "extra_column": None,  # "Mh" | "Chaos" | None
            "code_label": "Code",
            "notes": "",
        }

    def discover_roots(self) -> list[Path]:
        docs = Path(os.path.expandvars(r"%USERPROFILE%\Documents"))
        found: list[Path] = []
        for rel in self.default_rel_paths:
            p = docs / rel
            if p.is_dir():
                found.append(p)
        return found

    def bags_for_kind(self, kind: str) -> list[str]:
        kind = (kind or "character").lower()
        if kind == "profile":
            bags = self.profile_bags or tuple(b for b in self.item_bags if b in ("bank", "lost_loot"))
        else:
            bags = self.character_bags or self.item_bags
        return list(bags)

    def find_sibling_profile(self, path: Path) -> Path | None:
        parent = path.parent
        for name in self.profile_filename_hints:
            cand = parent / name
            if cand.is_file() and cand.resolve() != path.resolve():
                return cand
        for p in parent.glob("Profile*.sav"):
            if p.resolve() != path.resolve():
                return p
        for p in parent.glob("profile*"):
            if p.is_file() and p.resolve() != path.resolve():
                return p
        # Xbox reconstructed atoms live at <container>/data, so the profile sits one folder up.
        if path.name.lower() == "data":
            folder = parent.parent
            for name in self.profile_filename_hints:
                nested = folder / name / "data"
                if nested.is_file() and nested.resolve() != path.resolve():
                    return nested
                cand = folder / name
                if cand.is_file() and cand.resolve() != path.resolve():
                    return cand
        return None

    def list_saves(self, root: Path) -> list[SaveCard]:
        raise NotImplementedError

    def inspect(self, path: Path, *, user_id: str = "") -> InspectResult:
        raise NotImplementedError

    def inspect_cosmetics(self, path: Path, *, user_id: str = "") -> dict[str, Any]:
        """Return cosmetics/unlock summary for Cosmetics workspace."""
        return {"ok": True, "game": self.id, "categories": [], "applied": {}, "unsupported": ["cosmetics"]}

    def apply_cosmetics(self, path: Path, actions: dict[str, Any], *, user_id: str = "") -> PatchResult:
        return PatchResult(False, error="Cosmetics can't be edited for this game.")

    def apply_profile(self, path: Path, actions: dict[str, Any], *, user_id: str = "") -> PatchResult:
        from .profile_editor import profile_fields

        changes = profile_fields(self, path, user_id, actions)
        return PatchResult(bool(changes), changes, "" if changes else "No profile changes")

    def apply_loadout(self, path: Path, payload: dict, *, user_id: str = "") -> PatchResult:
        from .loadouts import restore

        return restore(self, path, payload)

    def list_items(self, path: Path, *, bag: str | None = None, user_id: str = "") -> list[dict[str, Any]]:
        """Return item rows: index, bag, serial, optional level/mayhem/flags/label."""
        insp = self.inspect(path, user_id=user_id)
        if not insp.ok:
            return []
        items = list(insp.items or [])
        if bag:
            items = [it for it in items if str(it.get("bag") or "backpack") == bag]
        return items

    def level_bags(self, path, ops, *, user_id=""):
        """Called on the bridge's temporary file, committed as one undo step."""
        info = self.inspect(path, user_id=user_id)
        if not info.ok:
            return PatchResult(False, error=info.error)
        bags = self.profile_bags if info.kind == "profile" else self.character_bags
        level = ops["mass_level"]
        limit = {"bl1":69,"bl3":127,"ttwl":127,"aodk":35}.get(self.id,100)
        if type(level) is not int or not 1 <= level <= limit:
            return PatchResult(False, error=f"Choose a level from 1 to {limit}.")
        changes = []
        for bag in bags:
            if bag in ("gun_rack","wall") or (bag=="equipped" and self.id!="bl4"):
                continue
            if not self.list_items(path,bag=bag,user_id=user_id):
                continue
            result = self.apply_items(path,{"bag":bag,"mass_level":level},user_id=user_id)
            if not result.ok:
                return result
            changes.extend(result.changes)
        return PatchResult(True,changes) if changes else PatchResult(False,error="No gear found in this save.")

    def apply_items(self, path: Path, ops: dict[str, Any], *, user_id: str = "") -> PatchResult:
        """
        Structured inventory ops. Default bridges to apply_simple for common keys.
        ops may include: add, remove_indexes, set_level, set_mayhem, mass_level,
        match_character_level, import_items (list[{code,bag,level}]), bag.
        """
        actions: dict[str, Any] = {}
        if ops.get("add"):
            actions["add_item_code"] = ops["add"]
            if ops.get("bag"):
                actions["add_item_bag"] = ops["bag"]
        # UI / Shelf / Starter Library send batches as add_codes / paste_codes.
        batch_codes = ops.get("add_codes") or ops.get("paste_codes")
        if batch_codes and not ops.get("import_items"):
            codes = [str(c).strip() for c in batch_codes if str(c or "").strip()]
            if codes:
                return self.apply_items(
                    path,
                    {
                        "import_items": [{"code": code, "bag": ops.get("bag")} for code in codes],
                        "bag": ops.get("bag"),
                    },
                    user_id=user_id,
                )
        if "remove_indexes" in ops:
            # engines that support multi-remove should override; fallback one-by-one reverse
            idxs = sorted(int(x) for x in ops["remove_indexes"])
            bag = ops.get("bag") or ops.get("remove_item_bag")
            changes: list[str] = []
            for idx in reversed(idxs):
                a = {"remove_item_index": idx}
                if bag:
                    a["remove_item_bag"] = bag
                res = self.apply_simple(path, a, user_id=user_id)
                if not res.ok:
                    return res
                changes.extend(res.changes)
            if idxs:
                return PatchResult(True, changes or [f"Removed {len(idxs)} item(s)"])
        if ops.get("import_items"):
            changes = []
            for it in ops["import_items"]:
                code = str(it.get("code") or it.get("serial") or "").strip()
                if not code:
                    continue
                a: dict[str, Any] = {"add_item_code": code}
                if it.get("bag"):
                    a["add_item_bag"] = it["bag"]
                elif ops.get("bag"):
                    a["add_item_bag"] = ops["bag"]
                if it.get("level") is not None:
                    a["import_item_level"] = int(it["level"])
                res = self.apply_simple(path, a, user_id=user_id)
                if not res.ok:
                    return res
                changes.extend(res.changes)
            return PatchResult(True, changes or ["Imported items"])
        if "mass_level" in ops:
            actions["mass_item_level"] = int(ops["mass_level"])
            if ops.get("bag"):
                actions["mass_item_bag"] = ops["bag"]
        if ops.get("match_character_level"):
            actions["items_to_level"] = True
            actions["make_items_match_level"] = True
        if "set_mayhem" in ops or "mass_mayhem" in ops:
            if ops.get("indexes") is not None and "mass_mayhem" not in ops:
                actions["set_item_mayhems"] = {
                    "indexes": ops["indexes"],
                    "mayhem": int(ops.get("set_mayhem", 0)),
                    "bag": ops.get("bag"),
                }
            else:
                actions["mass_item_mayhem"] = int(ops.get("mass_mayhem", ops.get("set_mayhem", 0)))
        if "set_level" in ops and "indexes" in ops:
            actions["set_item_levels"] = {"indexes": ops["indexes"], "level": int(ops["set_level"]), "bag": ops.get("bag")}
        if ops.get("replace_code") and ops.get("indexes") is not None:
            actions["replace_item_codes"] = {
                "indexes": ops["indexes"],
                "code": ops["replace_code"],
                "bag": ops.get("bag"),
            }
        # Move / copy selected rows between bags (add to dest, optionally remove from source)
        if ops.get("move_to_bag") or ops.get("copy_to_bag"):
            dest = str(ops.get("move_to_bag") or ops.get("copy_to_bag") or "").strip()
            src_bag = str(ops.get("bag") or "backpack")
            idxs = [int(x) for x in (ops.get("indexes") or [])]
            if not dest:
                return PatchResult(False, error="Choose where to put the items.")
            if dest == src_bag or dest in {"gun_rack", "equipped"}:
                return PatchResult(False, error="Choose a different bag to put the items in.")
            if not idxs:
                return PatchResult(False, error="Select items to move/copy")
            rows = self.list_items(path, bag=src_bag, user_id=user_id)
            by_idx = {int(r.get("index", -1)): r for r in rows}
            payload = []
            for i in idxs:
                row = by_idx.get(int(i))
                if not row:
                    return PatchResult(False, error="Your item selection is out of date. Select the items again.")
                code = str(row.get("code") or row.get("serial") or "").strip()
                if not code:
                    return PatchResult(False, error="One of the selected items can't be moved.")
                payload.append({"code": code, "bag": dest})
            imp = self.apply_items(path, {"import_items": payload, "bag": dest}, user_id=user_id)
            if not imp.ok:
                return imp
            changes = list(imp.changes or [])
            if ops.get("move_to_bag"):
                rem = self.apply_items(
                    path,
                    {"remove_indexes": idxs, "bag": src_bag},
                    user_id=user_id,
                )
                if not rem.ok:
                    return rem
                changes.extend(rem.changes or [])
                changes.append(f"Moved {len(payload)} item(s) {src_bag} → {dest}")
            else:
                changes.append(f"Copied {len(payload)} item(s) → {dest}")
            return PatchResult(True, changes)
        if not actions and not ops:
            return PatchResult(True, ["No item changes were made."])
        if not actions:
            return PatchResult(False, error="That item change isn't available for this game.")
        return self.apply_simple(path, actions, user_id=user_id)

    def export_verified(self, src: Path, dest: Path, *, user_id: str = "") -> PatchResult:
        """Copy/write save to dest after round-trip verify when possible."""
        raise NotImplementedError

    def convert(self, src: Path, dest: Path, *, from_id: str, to_id: str, mode: str) -> PatchResult:
        return PatchResult(ok=False, error="Saves can't be converted for this game.")


def backup_tree(src: Path, backup_root: Path, label: str) -> Path:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    dest = Path(tempfile.mkdtemp(prefix=f"{label}-{stamp}-", dir=ensure_dir(backup_root)))
    if src.is_file():
        shutil.copy2(src, dest / src.name)
    else:
        shutil.copytree(src, dest / src.name, dirs_exist_ok=True)
    return dest


def atomic_replace_file(src: Path, dest: Path) -> None:
    ensure_dir(dest.parent)
    with tempfile.TemporaryDirectory(dir=dest.parent) as folder:
        tmp = Path(folder) / dest.name
        shutil.copy2(src, tmp)
        os.replace(tmp, dest)


def dump_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
