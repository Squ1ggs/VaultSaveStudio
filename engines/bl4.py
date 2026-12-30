from __future__ import annotations

import shutil
import struct
import zlib
from pathlib import Path
from typing import Any

import yaml

from . import bl4_cosmetics
from . import bl4_inv as inv
from . import bl4_platforms
from . import bl4_progression
from .bl4_serial import update_serial_level_flexible
from .common import GameEngine, InspectResult, PatchResult, SaveCard

_BASE_KEY = bytes(
    (
        0x35, 0xEC, 0x33, 0x77, 0xF3, 0x5D, 0xB0, 0xEA,
        0xBE, 0x6B, 0x83, 0x11, 0x54, 0x03, 0xEB, 0xFB,
        0x27, 0x25, 0x64, 0x2E, 0xD5, 0x49, 0x06, 0x29,
        0x05, 0x78, 0xBD, 0x60, 0xBA, 0x4A, 0xA7, 0x87,
    )
)


def derive_key(user_id: str) -> bytes:
    digits = "".join(ch for ch in user_id if ch.isdigit())
    if not digits:
        hexid = "".join(ch for ch in user_id.lower() if ch in "0123456789abcdef")
        if len(hexid) < 8:
            raise ValueError("Enter a Steam or Epic account ID.")
        sid = int(hexid[:16], 16) & 0xFFFFFFFFFFFFFFFF
    else:
        sid = int(digits, 10) & 0xFFFFFFFFFFFFFFFF
    sid_le = sid.to_bytes(8, "little", signed=False)
    k = bytearray(_BASE_KEY)
    for i in range(8):
        k[i] ^= sid_le[i]
    return bytes(k)


def _zlib_try(buf: bytes) -> bytes | None:
    for start in range(0, min(64, len(buf))):
        if buf[start : start + 1] != b"\x78" and start != 0:
            # Fast path: only scan when looking for CMF; always try offset 0
            if start > 0 and buf[start] != 0x78:
                continue
        try:
            return zlib.decompress(buf[start:])
        except Exception:
            continue
    # brute a few common offsets even without 0x78 check
    for start in (0, 1, 2, 4, 8, 16):
        if start >= len(buf):
            break
        try:
            return zlib.decompress(buf[start:])
        except Exception:
            pass
    return None


def _account_key_candidates(user_id: str) -> list[bytes]:
    """SteamID64 / 32-bit account / Epic hex variants (Scooter-compatible)."""
    keys: list[bytes] = []
    seen: set[bytes] = set()

    def push(k: bytes) -> None:
        if k not in seen:
            seen.add(k)
            keys.append(k)

    raw = str(user_id or "").strip()
    digits = "".join(ch for ch in raw if ch.isdigit())
    hexid = "".join(ch for ch in raw.lower() if ch in "0123456789abcdef")
    steam_base = 76561197960265728
    if digits:
        try:
            primary = int(digits, 10)
            for sid in (primary, primary - steam_base if primary >= steam_base else None, primary & 0xFFFFFFFF):
                if sid is None or sid < 0:
                    continue
                push(derive_key(str(sid)))
        except Exception:
            pass
        # Long decimal Epic ids → hex form
        if len(digits) >= 21:
            try:
                as_hex = format(int(digits, 10), "x").zfill(32)
                if len(as_hex) == 32:
                    push(derive_key(as_hex))
            except Exception:
                pass
    if len(hexid) >= 32 and any(c in hexid for c in "abcdef"):
        h = hexid[:32]
        push(derive_key(h))
        try:
            push(derive_key(str(int(h, 16))))
        except Exception:
            pass
    if not keys and raw:
        push(derive_key(raw))
    return keys


def _decrypt_with_key(raw: bytes, key: bytes) -> bytes | None:
    from Crypto.Cipher import AES
    from Crypto.Util.Padding import unpad

    pt = AES.new(key, AES.MODE_ECB).decrypt(raw)
    bodies = [pt]
    try:
        bodies.insert(0, unpad(pt, 16, style="pkcs7"))
    except ValueError:
        pass
    for body in bodies:
        if len(body) > 8:
            out = _zlib_try(body[:-8])
            if out is not None:
                return out
        out = _zlib_try(body)
        if out is not None:
            return out
    return None


def _decrypt_with_account(data: bytes, user_id: str) -> tuple[bytes, bytes]:
    # Some cloud/copies are not 16-aligned — trim to AES block
    raw = data
    if len(raw) % 16 != 0:
        trim = len(raw) - (len(raw) % 16)
        if trim < 16:
            raise ValueError("This save is incomplete or damaged.")
        raw = raw[:trim]
    # Also try dropping trailing footer-ish bytes to next block (cloud pads)
    slices = [raw]
    if len(raw) > 16:
        slices.append(raw[:-16])
    for key in _account_key_candidates(user_id):
        for blob in slices:
            if len(blob) % 16 != 0 or len(blob) < 16:
                continue
            out = _decrypt_with_key(blob, key)
            if out is not None:
                return out, key
    raise ValueError("This save could not be opened. Check the Steam or Epic account ID.")


def decrypt_sav(data: bytes, user_id: str = "", *, platform: str | None = None) -> bytes:
    """Decrypt BL4 .sav bytes. Auto-detects PS5/Xbox fixed keys when platform is unset."""
    preferred = (platform or "").casefold()
    uid_token = (user_id or "").strip().casefold()
    if uid_token == "ps5":
        preferred = preferred or "ps5"
    elif uid_token == "xbox":
        preferred = preferred or "xbox"
    if preferred == "ps5" or (not preferred and not user_id and bl4_platforms.looks_like_ps5(data)):
        return bl4_platforms.decrypt_ps5(data)
    if preferred == "ps5":
        return bl4_platforms.decrypt_ps5(data)
    if preferred == "xbox":
        return bl4_platforms.decrypt_xbox(data)
    if not preferred and bl4_platforms.looks_like_ps5(data):
        return bl4_platforms.decrypt_ps5(data)
    if not preferred and bl4_platforms.load_xbox_key() and bl4_platforms.looks_like_xbox(data):
        return bl4_platforms.decrypt_xbox(data)
    if not user_id:
        # Last chance: console fixed keys before failing.
        if bl4_platforms.looks_like_ps5(data):
            return bl4_platforms.decrypt_ps5(data)
        if bl4_platforms.load_xbox_key() and bl4_platforms.looks_like_xbox(data):
            return bl4_platforms.decrypt_xbox(data)
        raise ValueError(
            "Enter the Steam or Epic account ID this save belongs to. PlayStation 5 saves don't need one."
        )
    return _decrypt_with_account(data, user_id)[0]


def encrypt_yaml_bytes(
    yaml_data: bytes,
    user_id: str = "",
    *,
    key: bytes | None = None,
    platform: str = "pc",
) -> bytes:
    plat = str(platform or "pc").casefold()
    if plat == "ps5":
        return bl4_platforms.encrypt_ps5(yaml_data)
    if plat == "xbox":
        return bl4_platforms.encrypt_xbox(yaml_data)
    from Crypto.Cipher import AES
    from Crypto.Util.Padding import pad

    comp = zlib.compress(yaml_data, level=9)
    adler32 = zlib.adler32(yaml_data) & 0xFFFFFFFF
    packed = comp + struct.pack("<I", adler32) + struct.pack("<I", len(yaml_data))
    pt = pad(packed, 16, style="pkcs7")
    key = key or derive_key(user_id)
    return AES.new(key, AES.MODE_ECB).encrypt(pt)


def detect_save_platform(data: bytes, user_id: str = "") -> dict[str, Any]:
    return bl4_platforms.detect_platform(data, user_id, pc_decrypt=lambda raw, uid: _decrypt_with_account(raw, uid)[0])


class _TaggedMap(dict):
    def __init__(self, data, tag):
        super().__init__(data)
        self.tag = tag


class _TaggedList(list):
    def __init__(self, data, tag):
        super().__init__(data)
        self.tag = tag


class _TaggedString(str):
    def __new__(cls, value, tag):
        result = super().__new__(cls, value)
        result.tag = tag
        return result


class _SaveDumper(yaml.SafeDumper):
    pass


_SaveDumper.add_representer(_TaggedMap, lambda d, v: d.represent_mapping(v.tag, v))
_SaveDumper.add_representer(_TaggedList, lambda d, v: d.represent_sequence(v.tag, v))
_SaveDumper.add_representer(_TaggedString, lambda d, v: d.represent_scalar(v.tag, str(v)))


class BL4Engine(GameEngine):
    id = "bl4"
    title = "Borderlands 4"
    default_rel_paths = (r"My Games\Borderlands 4\Saved\SaveGames",)
    item_bags = ("backpack", "bank", "lost_loot", "equipped")
    character_bags = ("backpack", "equipped", "lost_loot")
    profile_bags = ("bank",)
    profile_filename_hints = ("Profile.sav", "profile.sav")
    max_character_level = bl4_progression.LEVEL_CAP
    currency_label = "Cash"
    premium_currency_label = "Eridium"
    mayhem_label = "—"

    def editor_caps(self) -> dict[str, Any]:
        caps = super().editor_caps()
        caps.update(
            {
                "paste_codes": True,
                "mayhem": False,
                "favorite": True,
                "junk": True,
                "replace_code": True,
                "parts_view": True,
                "parts_edit": True,
                "character_skills": True,
                "clear_lost_loot": True,
                "needs_user_id": True,
                "convert": True,
                "character_mayhem": False,
                "simple_presets": [
                    "max_money",
                    "max_premium",
                    "items_to_level",
                    "dedupe_backpack",
                    "duplicate_backpack",
                    "max_ammo_bl4",
                    "max_sdu_bl4",
                    "unlock_specialization_bl4",
                    "unlock_postgame_bl4",
                ],
                "extra_column": None,
                "code_label": "Item code",
                "notes": "PC saves need a Steam or Epic account ID. PlayStation 5 saves don't.",
            }
        )
        return caps

    def list_saves(self, root: Path) -> list[SaveCard]:
        cards: list[SaveCard] = []
        # Steam layout: <root>/<steamid>/Profiles/client/*.sav  (and loose *.sav)
        direct_client = root.name.lower() == "client" and root.parent.name.lower() == "profiles"
        account_dirs = [p for p in root.iterdir() if p.is_dir()] if root.is_dir() and not direct_client else []
        if direct_client or any(root.glob("*.sav")):
            account_dirs = [root] + account_dirs
        seen: set[str] = set()
        for folder in account_dirs:
            steamish = folder.name.isdigit()
            profiles = folder / "Profiles"
            search_roots: list[Path] = []
            if profiles.is_dir():
                # Prefer Profiles/client (live Steam layout) before loose root .sav copies
                preferred = profiles / "client"
                if preferred.is_dir():
                    search_roots.append(preferred)
                else:
                    search_roots.extend(sorted(p for p in profiles.iterdir() if p.is_dir()))
            else:
                search_roots.append(folder)
            if not profiles.is_dir():
                pass
            elif not (profiles / "client").is_dir() and any(folder.glob("*.sav")) and folder not in search_roots:
                # Keep loose root saves last (often non-AES copies)
                search_roots.append(folder)
            for base in search_roots:
                for sav in sorted(base.glob("*.sav")):
                    key = str(sav.resolve())
                    if key in seen:
                        continue
                    seen.add(key)
                    low = sav.name.lower()
                    if base.name.lower() == "client" and base.parent.name.lower() == "profiles":
                        if low != "profile.sav" and not sav.stem.isdecimal():
                            continue
                    if "onlinecharacterprefs" in low:
                        continue
                    kind = "profile" if low.startswith("profile") else "character"
                    label = sav.stem
                    subtitle = f"{folder.name} · {base.name}"
                    cards.append(
                        SaveCard(
                            self.id,
                            kind,
                            str(sav),
                            label,
                            subtitle,
                            platform_hint="steam" if steamish else "epic",
                        )
                    )
        return cards

    def _userid_from_path(self, path: Path, user_id: str) -> str:
        if user_id:
            return user_id
        # Walk up for SteamID64 folder
        for p in [path.parent, *path.parents]:
            if p.name.isdigit() and len(p.name) >= 10:
                return p.name
        return path.parent.name

    def detect_platform(self, path: Path, *, user_id: str = "") -> dict[str, Any]:
        raw = path.read_bytes()
        uid = self._userid_from_path(path, user_id)
        return detect_save_platform(raw, uid)

    def _platform_for(self, path: Path, user_id: str = "") -> str:
        report = self.detect_platform(path, user_id=user_id)
        platform = str(report.get("platform") or "unknown")
        return platform if platform in {"pc", "ps5", "xbox"} else "pc"

    @staticmethod
    def _yaml_load(yaml_bytes: bytes) -> dict:
        class _Loader(getattr(yaml, "CSafeLoader", yaml.SafeLoader)):
            pass

        def _unknown(loader, tag_suffix, node):
            if isinstance(node, yaml.MappingNode):
                return _TaggedMap(loader.construct_mapping(node), node.tag)
            if isinstance(node, yaml.SequenceNode):
                return _TaggedList(loader.construct_sequence(node), node.tag)
            return _TaggedString(loader.construct_scalar(node), node.tag)

        _Loader.add_multi_constructor("!", _unknown)
        data = yaml.load(yaml_bytes, Loader=_Loader) or {}
        if not isinstance(data, dict):
            raise ValueError("This Borderlands 4 save could not be read.")
        return data

    def _load(self, path: Path, uid: str, *, platform: str | None = None) -> dict:
        plat = platform or self._platform_for(path, uid)
        yaml_bytes = decrypt_sav(path.read_bytes(), uid, platform=plat)
        return self._yaml_load(yaml_bytes)

    def _save(self, path: Path, data: dict, uid: str, *, platform: str | None = None) -> None:
        plat = platform or self._platform_for(path, uid)
        out_yaml = yaml.dump(data, Dumper=_SaveDumper, sort_keys=False).encode("utf-8")
        if plat == "ps5":
            path.write_bytes(encrypt_yaml_bytes(out_yaml, platform="ps5"))
            return
        if plat == "xbox":
            path.write_bytes(encrypt_yaml_bytes(out_yaml, platform="xbox"))
            return
        _, key = _decrypt_with_account(path.read_bytes(), uid)
        path.write_bytes(encrypt_yaml_bytes(out_yaml, uid, key=key, platform="pc"))

    def inspect(self, path: Path, *, user_id: str = "") -> InspectResult:
        uid = self._userid_from_path(path, user_id)
        try:
            platform = self._platform_for(path, uid)
            data = self._load(path, uid, platform=platform)
            kind = "profile" if path.name.lower().startswith("profile") else inv.detect_kind(data)
            if kind == "unknown":
                kind = "profile" if path.name.lower().startswith("profile") else "character"
            summary: dict[str, Any] = {
                "kind": kind,
                "user_id": uid if platform != "ps5" else "",
                "platform": platform,
                "yaml_kind": inv.detect_kind(data),
            }
            state = data.get("state") if isinstance(data.get("state"), dict) else {}
            if state:
                summary["name"] = state.get("char_name") or ""
                summary["level"] = inv.character_level(data)
                summary["skill_points"] = data.get("progression", {}).get("point_pools", {}).get("characterprogresspoints", 0)
                currencies = state.get("currencies") or {}
                if isinstance(currencies, dict):
                    summary["cash"] = currencies.get("cash") or currencies.get("money")
                    summary["eridium"] = currencies.get("eridium")
            bags = self.bags_for_kind(kind)
            items: list[dict[str, Any]] = []
            for bag in bags:
                items.extend(inv.list_bag_items(data, bag))
            summary["item_count"] = len(items)
            for bag in self.item_bags:
                summary[bag] = sum(item["bag"] == bag for item in items)
            summary["bags"] = bags
            if kind == "character":
                summary["sibling_profile"] = str(self.find_sibling_profile(path) or "")
            return InspectResult(True, self.id, kind, str(path), summary, items)
        except Exception as e:
            if not bl4_platforms.load_xbox_key():
                report = self.detect_platform(path, user_id=uid)
                if str(report.get("platform") or "") not in {"pc", "ps5", "xbox"}:
                    return InspectResult(
                        False,
                        self.id,
                        "character",
                        str(path),
                        error=str(report.get("summary") or e),
                    )
            return InspectResult(False, self.id, "character", str(path), error=str(e))

    def list_items(self, path: Path, *, bag: str | None = None, user_id: str = "") -> list[dict[str, Any]]:
        uid = self._userid_from_path(path, user_id)
        try:
            data = self._load(path, uid)
            if bag:
                return inv.list_bag_items(data, bag)
            items: list[dict[str, Any]] = []
            for b in self.item_bags:
                items.extend(inv.list_bag_items(data, b))
            return items
        except Exception:
            return []

    def apply_toolbox_yaml(self, path: Path, actions: dict[str, Any], *, user_id: str = "") -> PatchResult:
        platform = self._platform_for(path, user_id)
        if platform == "ps5":
            original = bl4_platforms.decrypt_ps5(path.read_bytes())
            key = None
        else:
            original, key = _decrypt_with_account(path.read_bytes(), user_id)
        edited = actions["yaml"].encode("utf-8")
        if edited.decode() == original.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n"):
            return PatchResult(True)
        try:
            kind = inv.detect_kind(self._yaml_load(original))
            if kind == "unknown" or inv.detect_kind(self._yaml_load(edited)) != kind:
                return PatchResult(False, error="What's open in Toolbox is a different kind of save. Load this save into Toolbox and try again.")
        except (ValueError, yaml.YAMLError):
            return PatchResult(False, error="The Toolbox edits could not be read.")
        path.write_bytes(encrypt_yaml_bytes(edited, user_id, key=key, platform=platform))
        if platform == "ps5":
            return PatchResult(True, ["Applied Scooter’s Toolbox edits"])
        return PatchResult(True, ["Applied Scooter’s Toolbox edits"])

    def apply_simple(self, path: Path, actions: dict[str, Any], *, user_id: str = "") -> PatchResult:
        uid = self._userid_from_path(path, user_id)
        changes: list[str] = []
        try:
            data = self._load(path, uid)
            kind = inv.detect_kind(data)
            progression_actions = actions if kind != "profile" else {"max_sdu_bl4": actions.get("max_sdu_bl4")}
            changes.extend(bl4_progression.update_progression(data, progression_actions, profile=kind == "profile"))
            state = data.setdefault("state", {}) if kind != "profile" else data.get("state") or {}
            if kind != "profile" and isinstance(state, dict):
                currencies = state.setdefault("currencies", {})
                if "set_name" in actions:
                    state["char_name"] = str(actions["set_name"])[:32]
                    changes.append("Updated character name")
                if "set_money" in actions:
                    currencies["cash"] = int(actions["set_money"])
                    changes.append(f"Cash → {currencies['cash']}")
                elif actions.get("max_money"):
                    currencies["cash"] = 99999999
                    changes.append("cash maximized")
                if "set_eridium" in actions:
                    currencies["eridium"] = int(actions["set_eridium"])
                    changes.append(f"Eridium → {currencies['eridium']}")
                elif actions.get("max_eridium"):
                    currencies["eridium"] = 99999
                    changes.append("eridium maximized")

            bag = str(actions.get("add_item_bag") or actions.get("bag") or ("bank" if kind == "profile" else "backpack"))
            if actions.get("add_item_code"):
                writable = {"bank"} if kind == "profile" else {"backpack", "lost_loot"} if kind == "character" else set()
                if bag not in writable:
                    raise ValueError("Choose a bag that can be edited.")
                code = str(actions["add_item_code"]).strip()
                if code:
                    if actions.get("import_item_level") is not None:
                        code = update_serial_level_flexible(code, int(actions["import_item_level"]))
                    n = inv.add_serial(data, bag, code)
                    changes.append(f"Added {n} item(s) to {bag}")

            if "remove_item_index" in actions:
                idx = int(actions["remove_item_index"])
                rbag = str(actions.get("remove_item_bag") or bag)
                n = inv.remove_indexes(data, rbag, [idx])
                changes.append(f"Removed {n} item(s) from {rbag}")

            if "set_item_levels" in actions:
                info = actions["set_item_levels"]
                b = str(info.get("bag") or bag)
                n = inv.set_levels_at_indexes(data, b, list(info.get("indexes") or []), int(info["level"]))
                changes.append(f"Set level on {n} selected {b} item(s)")

            if "mass_item_level" in actions:
                lvl = int(actions["mass_item_level"])
                bag_name = actions.get("mass_item_bag")
                if bag_name:
                    indexes = [row["index"] for row in inv.list_bag_items(data, bag_name)]
                    n = inv.set_levels_at_indexes(data, bag_name, indexes, lvl)
                else:
                    n = inv.walk_set_levels(data, lvl)
                changes.append(f"Set {n} item level(s) → {lvl}")

            if actions.get("items_to_level") or actions.get("make_items_match_level"):
                lvl = inv.character_level(data) or actions.get("set_level")
                if not lvl:
                    raise ValueError("Open a character with a known level first.")
                target_bag = actions.get("mass_item_bag")
                if target_bag:
                    indexes = [row["index"] for row in inv.list_bag_items(data, target_bag)]
                    n = inv.set_levels_at_indexes(data, target_bag, indexes, int(lvl))
                else:
                    n = inv.walk_set_levels(data, int(lvl))
                changes.append(f"Matched {n} item(s) to character level {lvl}")

            if actions.get("dedupe_items"):
                b = str(actions.get("bag") or bag)
                n = inv.dedupe_bag(data, b)
                changes.append(f"Removed {n} duplicate(s) from {b}")

            if actions.get("duplicate_bag"):
                b = str(actions.get("bag") or bag)
                lvl = actions.get("duplicate_level")
                n = inv.duplicate_bag(data, b, level=int(lvl) if lvl is not None else None)
                changes.append(f"Duplicated {n} item(s) in {b}")

            if actions.get("merge_items_from") and isinstance(actions["merge_items_from"], dict):
                b = str(actions.get("bag") or bag)
                n = inv.merge_bag_from(data, actions["merge_items_from"], b, level=actions.get("merge_level"))
                changes.append(f"Added {n} item(s) to {b}")

            if actions.get("clear_lost_loot"):
                n = inv.clear_lost_loot(data)
                changes.append(f"Cleared {n} lost-loot item(s)")

            if "unlock_selected_cosmetics" in actions:
                if kind != "profile":
                    return PatchResult(False, error="Open your Borderlands 4 account profile to edit shared unlocks")
                n = bl4_cosmetics.unlock_selected(data, actions["unlock_selected_cosmetics"])
                changes.append(f"Added {n} selected cosmetic unlocks")

            if actions.get("unlock_regional_progress_bl4"):
                if kind != "profile":
                    return PatchResult(False, error="Open your Borderlands 4 account profile to edit regional progress")
                n = bl4_cosmetics.unlock_from_toolbox(data, regional=True)
                changes.append(f"Added {n} regional progress entries")

            if actions.get("unlock_all_cosmetics") or actions.get("unlock_shortcuts_bl4"):
                if kind != "profile":
                    return PatchResult(False, error="Open your Borderlands 4 account profile to edit shared unlocks")
                shortcuts = bool(actions.get("unlock_shortcuts_bl4"))
                n = bl4_cosmetics.unlock_from_toolbox(data, shortcuts=shortcuts)
                changes.append(f"Added {n} {'shortcut' if shortcuts else 'cosmetic'} unlocks")

            if "set_item_flags" in actions:
                info = actions["set_item_flags"]
                n = inv.set_flags_at_indexes(
                    data,
                    str(info.get("bag") or bag),
                    list(info.get("indexes") or []),
                    favorite=info.get("favorite"),
                    junk=info.get("junk"),
                )
                changes.append(f"Updated marks on {n} item(s)")

            self._save(path, data, uid)
            if not self.inspect(path, user_id=uid).ok:
                return PatchResult(False, error="The edited save could not be opened again. Check the Steam or Epic account ID.")
            return PatchResult(True, changes or ["Saved"])
        except Exception as e:
            return PatchResult(False, error=str(e))

    def apply_items(self, path: Path, ops: dict[str, Any], *, user_id: str = "") -> PatchResult:
        from .bl4_serial import deserialize_serial

        # The shared gear tools also send batches under these aliases. Convert
        # them before validation so one bad code rejects the entire batch.
        batch = ops.get("add_codes") or ops.get("paste_codes")
        if batch and not ops.get("import_items"):
            if not isinstance(batch, (list, tuple)):
                return PatchResult(False, error="Paste at least one item code.")
            ops = {**ops, "import_items": [{"code": code, "bag": ops.get("bag")} for code in batch]}

        for code in ([ops[key] for key in ("add", "replace_code") if ops.get(key)]
                     + [item.get("code") or item.get("serial") for item in ops.get("import_items", [])]):
            decoded = deserialize_serial(str(code or ""))
            if not decoded.get("complete") or len(decoded["header"]) < 4:
                return PatchResult(False, error="Enter a valid Borderlands 4 item code. It starts with @U.")
        # Map structured ops onto apply_simple / inventory helpers
        actions: dict[str, Any] = {}
        if ops.get("add"):
            actions["add_item_code"] = ops["add"]
        if ops.get("bag"):
            actions["bag"] = ops["bag"]
            actions["add_item_bag"] = ops["bag"]
        if "remove_indexes" in ops:
            uid = self._userid_from_path(path, user_id)
            try:
                data = self._load(path, uid)
                bag = str(ops.get("bag") or "backpack")
                indexes = list(dict.fromkeys(int(x) for x in ops["remove_indexes"]))
                available = {row["index"] for row in inv.list_bag_items(data, bag)}
                if not indexes or any(idx not in available for idx in indexes):
                    raise ValueError("Your item selection is out of date. Select the items again.")
                n = inv.remove_indexes(data, bag, indexes)
                self._save(path, data, uid)
                return PatchResult(True, [f"Removed {n} item(s) from {bag}"])
            except Exception as e:
                return PatchResult(False, error=str(e))
        if ops.get("import_items"):
            try:
                uid = self._userid_from_path(path, user_id)
                data = self._load(path, uid)
                writable = {"bank"} if inv.detect_kind(data) == "profile" else {"backpack", "lost_loot"}
                default = "bank" if "bank" in writable else "backpack"
                count = 0
                for item in ops["import_items"]:
                    bag = item.get("bag") or ops.get("bag") or default
                    if bag not in writable:
                        raise ValueError("Choose a bag that can be edited.")
                    code = item.get("code") or item.get("serial")
                    if item.get("level") is not None:
                        code = update_serial_level_flexible(code, int(item["level"]))
                    count += inv.add_serial(data, bag, code)
                if not count:
                    raise ValueError("No gear was added")
                self._save(path, data, uid)
                return PatchResult(True, [f"Added {count} item(s)"])
            except Exception as exc:
                return PatchResult(False, error=str(exc))
        if "mass_level" in ops:
            actions["mass_item_level"] = int(ops["mass_level"])
            if ops.get("bag"):
                actions["mass_item_bag"] = ops["bag"]
        if "set_level" in ops and "indexes" in ops:
            actions["set_item_levels"] = {
                "indexes": ops["indexes"],
                "level": int(ops["set_level"]),
                "bag": ops.get("bag"),
            }
        if ops.get("match_character_level"):
            actions["items_to_level"] = True
            actions["mass_item_bag"] = ops.get("bag")
        if ops.get("dedupe"):
            actions["dedupe_items"] = True
        if ops.get("duplicate_bag"):
            actions["duplicate_bag"] = True
            if ops.get("duplicate_level") is not None:
                actions["duplicate_level"] = ops["duplicate_level"]
        if ops.get("favorite") is not None or ops.get("junk") is not None:
            actions["set_item_flags"] = {
                "indexes": ops.get("indexes") or [],
                "bag": ops.get("bag"),
                "favorite": ops.get("favorite"),
                "junk": ops.get("junk"),
            }
        if ops.get("duplicate") and ops.get("indexes"):
            # duplicate selected serials into same bag
            uid = self._userid_from_path(path, user_id)
            try:
                data = self._load(path, uid)
                bag = str(ops.get("bag") or "backpack")
                rows = {row["index"]: row for row in inv.list_bag_items(data, bag)}
                indexes = list(dict.fromkeys(int(idx) for idx in ops["indexes"]))
                if any(idx not in rows for idx in indexes):
                    raise ValueError("Your item selection is out of date. Select the items again.")
                added = 0
                for idx in indexes:
                    added += inv.add_serial(data, bag, rows[idx]["serial"], state_flags=rows[idx].get("flags"))
                self._save(path, data, uid)
                return PatchResult(True, [f"Duplicated {added} item(s)"])
            except Exception as e:
                return PatchResult(False, error=str(e))
        if ops.get("move_to_bag") or ops.get("copy_to_bag"):
            return GameEngine.apply_items(self, path, ops, user_id=user_id)
        if ops.get("replace_code") and ops.get("indexes") is not None:
            uid = self._userid_from_path(path, user_id)
            try:
                data = self._load(path, uid)
                bag = str(ops.get("bag") or "backpack")
                n = inv.replace_with_equipped_mirrors(data, bag, list(ops["indexes"]), str(ops["replace_code"]))
                if not n:
                    return PatchResult(False, error="Those items could not be found.")
                self._save(path, data, uid)
                return PatchResult(True, [f"Replaced {n} item(s) in {bag}"])
            except Exception as e:
                return PatchResult(False, error=str(e))
        if not actions:
            return PatchResult(False, error="No item changes were made.")
        return self.apply_simple(path, actions, user_id=user_id)

    def inspect_cosmetics(self, path: Path, *, user_id: str = "") -> dict[str, Any]:
        uid = self._userid_from_path(path, user_id)
        try:
            data = self._load(path, uid)
            out = bl4_cosmetics.inspect_cosmetics(data)
            out["game"] = self.id
            out["path"] = str(path)
            return out
        except Exception as e:
            return {"ok": False, "error": str(e), "game": self.id}

    def apply_cosmetics(self, path: Path, actions: dict[str, Any], *, user_id: str = "") -> PatchResult:
        if actions.get("unlock_all") or actions.get("unlock_all_cosmetics"):
            return self.apply_simple(path, {"unlock_all_cosmetics": True}, user_id=user_id)
        if "unlock_selected" in actions:
            return self.apply_simple(path, {"unlock_selected_cosmetics": actions["unlock_selected"]}, user_id=user_id)
        return PatchResult(False, error="That cosmetic change isn't available.")

    def export_verified(self, src: Path, dest: Path, *, user_id: str = "") -> PatchResult:
        uid = self._userid_from_path(src, user_id)
        try:
            shutil.copy2(src, dest)
            if not self.inspect(dest, user_id=uid).ok:
                return PatchResult(False, error="verify failed")
            return PatchResult(True, ["Exported"])
        except Exception as e:
            return PatchResult(False, error=str(e))

    def convert(self, src: Path, dest: Path, *, from_id: str, to_id: str, mode: str) -> PatchResult:
        try:
            raw = src.read_bytes()
            mode_l = str(mode or "").casefold().replace("_", "-")
            src_platform = self._platform_for(src, from_id)
            if mode_l in {"", "auto"}:
                if src_platform == "ps5" and to_id:
                    mode_l = "ps5-to-pc"
                elif src_platform == "pc" and (to_id in {"ps5", "PS5"} or str(to_id).casefold() == "ps5"):
                    mode_l = "pc-to-ps5"
                elif src_platform == "ps5" and (not to_id or str(to_id).casefold() == "ps5"):
                    mode_l = "ps5-to-ps5"
                else:
                    mode_l = "pc-to-pc"

            if mode_l == "ps5-to-pc":
                yaml_bytes = bl4_platforms.decrypt_ps5(raw)
                if not to_id:
                    return PatchResult(False, error="Enter the Steam or Epic account ID the PC save is for.")
                dest.write_bytes(encrypt_yaml_bytes(yaml_bytes, to_id, platform="pc"))
                if not self.inspect(dest, user_id=to_id).ok:
                    return PatchResult(False, error="converted file failed inspect")
                return PatchResult(True, [f"Converted {src.name} PS5 → PC ({to_id})"])

            if mode_l == "pc-to-ps5":
                yaml_bytes = decrypt_sav(raw, from_id, platform="pc")
                dest.write_bytes(encrypt_yaml_bytes(yaml_bytes, platform="ps5"))
                if not self.inspect(dest, user_id="").ok:
                    return PatchResult(False, error="converted file failed inspect")
                return PatchResult(True, [f"Converted {src.name} PC → PS5"])

            if mode_l == "ps5-to-ps5":
                yaml_bytes = bl4_platforms.decrypt_ps5(raw)
                dest.write_bytes(encrypt_yaml_bytes(yaml_bytes, platform="ps5"))
                return PatchResult(True, [f"Made a new PS5 copy of {src.name}"])

            # Default: PC account re-encrypt
            yaml_bytes = decrypt_sav(raw, from_id, platform="pc")
            dest.write_bytes(encrypt_yaml_bytes(yaml_bytes, to_id, platform="pc"))
            if not self.inspect(dest, user_id=to_id).ok:
                return PatchResult(False, error="converted file failed inspect")
            return PatchResult(True, [f"Moved {src.name} from account {from_id} to {to_id}"])
        except Exception as e:
            return PatchResult(False, error=str(e))
