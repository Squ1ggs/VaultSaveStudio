"""Read-only BL2/TPS equipment preview."""
import base64
import math
import hashlib
import json
import os
import struct
from functools import lru_cache
from pathlib import Path

from . import willow_items as wi


def unpack_package(raw):
    if struct.unpack_from("<I", raw, 4)[0] == 131072:
        return unpack(raw)
    codec, count, first = struct.unpack_from("<III", raw, 109)
    if codec != 2:
        return raw
    data = bytearray(raw[:first])
    for j in range(count):
        start, size, pos, length = struct.unpack_from("<4I", raw, 117 + j * 16)
        block = unpack(raw[pos:pos + length])
        if len(data) != start or len(block) != size:
            raise ValueError("The game file could not be read.")
        data.extend(block)
    return data


def unpack(data):
    import lzokay
    size, _, total = struct.unpack_from("<III", data, 4)
    if size != 131072:
        raise ValueError("The game file could not be read.")
    count = (total + size - 1) // size
    pos = 16 + 8 * count
    result = bytearray()
    for length, raw in struct.iter_unpack("<II", data[16:pos]):
        result.extend(lzokay.decompress(data[pos:pos + length], raw))
        pos += length
    return result



@lru_cache(maxsize=2)
def database(game):
    if game not in ("bl2", "tps"):
        raise ValueError("Choose Borderlands 2 or The Pre-Sequel")
    return json.loads(Path(__file__).with_name("data").joinpath(game + "_preview.json").read_text("utf8"))


def packages(game):
    import re
    folder = "Borderlands 2" if game == "bl2" else "BorderlandsPreSequel"
    configured = os.getenv("VSS_" + game.upper() + "_DIR")
    if configured:
        yield Path(configured) / "WillowGame/CookedPCConsole/Startup.upk"
    steam = Path(os.getenv("ProgramFiles(x86)", "C:/Program Files (x86)")) / "Steam"
    roots = [steam]
    if os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
                roots.insert(0, Path(winreg.QueryValueEx(key, "SteamPath")[0]))
        except OSError:
            pass
    for root in list(roots):
        try:
            text = (root / "steamapps/libraryfolders.vdf").read_text("utf8")
            roots.extend(Path(p) for p in re.findall(r'"path"\s+"([^"]+)"', text) if Path(p).drive.endswith(":"))
        except OSError:
            pass
    if os.name == "nt":
        import ctypes
        roots.extend(Path(f"{letter}:/SteamLibrary") for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
                     if ctypes.windll.kernel32.GetDriveTypeW(f"{letter}:/") == 3)
    for root in dict.fromkeys(roots):
        yield root / "steamapps/common" / folder / "WillowGame/CookedPCConsole/Startup.upk"


@lru_cache(maxsize=5)
def local_data(game, source=""):
    db = database(game)
    expected = db["sources"][source] if source else db["digest"]
    for startup in packages(game):
        path = startup.parents[2] / source if source else startup
        try:
            if not path.is_file() or path.stat().st_size > 64_000_000:
                continue
            raw = path.read_bytes()
            if hashlib.sha256(raw).hexdigest() == expected:
                return unpack_package(raw)
        except (OSError, ImportError):
            continue
    return None


@lru_cache(maxsize=12)
def texture(game, model):
    """Load only a verified local texture for the requested mesh family."""
    name = model.removeprefix("startup.")
    family = name.split(".")[0]
    try:
        maps = json.loads(Path(__file__).with_name("data").joinpath(game+"_textures.json").read_text("utf8")).get(family,{})
        if "classmods" in family:
            prefix = name.split(".")[-1].removeprefix("skel_").replace("zero","assassin").replace("lawbringer_holster","lawmaker_classmod")
            maps = {k:v for k,v in maps.items() if k.startswith(prefix+"_")}
        for suffix in ("_dif","_diff","_comp","_mask"):
            for key, (cache,pos,length,w,h,digest) in maps.items():
                if not key.endswith(suffix) or key.startswith(("captureball","pattern_")):
                    continue
                for startup in packages(game):
                    try:
                        with startup.with_name(cache+".tfc").open("rb") as f:
                            f.seek(pos)
                            blob = f.read(length)
                    except OSError:
                        continue
                    if hashlib.sha256(blob).hexdigest() == digest:
                        raw = unpack(blob)
                        if len(raw) == w*h//2:
                            return dict(width=w,height=h,diffuse=suffix.startswith("_dif"),
                                        blocks=base64.b64encode(raw).decode("ascii"))
    except (OSError, ValueError, ImportError, struct.error):
        pass
    return None


def geometry(game, mesh, fragments):
    data = local_data(game, mesh.get("source", ""))
    if data is None:
        return []
    groups = []
    for slot, name in fragments:
        points, faces, lookup, uv = [], [], {}, []
        for start, count in mesh["parts"][name]:
            for vertex in struct.unpack_from(f"<{count}H", data, start):
                if vertex not in lookup:
                    lookup[vertex] = len(lookup)
                    point = struct.unpack_from("<fff", data, mesh["position"] + vertex * mesh["stride"])
                    points.extend(round(x, 3) for x in point)
                    coords = struct.unpack_from("<ee", data, mesh["position"] + vertex * mesh["stride"] + 12)
                    uv.extend(round(v,5) if math.isfinite(v) else 0 for v in coords)
                faces.append(lookup[vertex])
        groups.append(dict(slot=slot, points=points, faces=faces, uv=uv))
    return groups


def resolve(game, values, weapon):
    groups = ("WeaponTypes" if weapon else "ItemTypes", "BalanceDefs", "Manufacturers")
    result = {}
    for i in (1, 2, 3, *range(6, len(values))):
        group = groups[i - 1] if i < 4 else "WeaponParts" if weapon else "ItemParts"
        width, bits = wi._ASSET_WIDTHS[group]
        value = values[i]
        if value is None or value == (1 << width) - 1:
            continue
        result[i] = wi._lookup_asset(group, values[0], value >> bits, value % (1 << bits), game) or ""
    return result


def calculate(db, rows, level, weapon):
    from collections import Counter, defaultdict
    grades = Counter()
    active = set()
    effects = defaultdict(Counter)
    for row in rows.values():
        for name, grade, enabled in row.get("grades", []):
            if enabled:
                active.add(name)
            grades[name] += grade
    for row in rows.values():
        for attr, mode, base, slot, step in row.get("mods", []):
            if base is None or step is None or (slot and slot not in active):
                continue
            effects[attr][mode] += base + step * grades[slot]

    def adjusted(attr, base):
        mod = effects[attr]
        scale = mod["Scale"]
        factor = 1 + scale if scale >= 0 else 1 / (1 - scale)
        return (base + mod["PreAdd"]) * factor + mod["PostAdd"]

    kind = rows.get(1, {})
    stats = {}
    if weapon and kind:
        if "damage" in kind:
            damage = kind["damage"] * db["base"] * db["scale"] ** level
            stats["Damage per projectile"] = round(adjusted("WeaponDamage", damage), 1)
        stats["Projectiles"] = round(adjusted("WeaponProjectilesPerShot", kind.get("ProjectilesPerShot", 1)))
        interval = adjusted("WeaponFireInterval", kind.get("FireRate", 0))
        if interval > 0:
            stats["Shots / sec"] = round(1 / interval, 2)
        if "ClipSize" in kind:
            stats["Magazine"] = round(adjusted("WeaponClipSize", kind["ClipSize"]))
        if "Spread" in kind:
            stats["Spread"] = round(adjusted("WeaponSpread", kind["Spread"]), 2)
        if "WeaponReloadSpeed" in effects:
            stats["Reload factor"] = round(adjusted("WeaponReloadSpeed", 1), 2)
    else:
        for attr, label in (("BlastRadius", "Blast radius"), ("FuseTime", "Fuse time (s)")):
            if attr in effects:
                stats[label] = round(adjusted(attr, 0), 2)
        initial = kind.get("initial", {})
        power = db["scale"] ** level
        if "GrenadeDamage" in initial:
            stats["Grenade damage"] = round(adjusted("GrenadeDamage", db["grenade"] * power * initial["GrenadeDamage"]))
        capacity = db["shield"] * power
        for attr, label, base in (("ShieldMaxValue", "Capacity", capacity),
                                  ("ShieldOnIdleRegenerationDelay", "Delay (s)", db["delay"]),
                                  ("ShieldOnIdleRegenerationRate", "Recharge / sec", capacity * db["regen"])):
            if attr in initial:
                stats[label] = round(adjusted(attr, base * initial[attr]), 2)
        for slot, grade in grades.items():
            if slot in active and (grade or not stats) and not slot.endswith("Icon"):
                stats[slot + " grade"] = grade
    return stats


@lru_cache(maxsize=32)
def class_model(game, family):
    """Only use a shared shell when every known model for this class agrees."""
    matches = {row["model"].removeprefix("startup.") for path, row in database(game)["assets"].items()
               if path.split(".")[-1].startswith(family) and row.get("model")}
    return matches.pop() if len(matches) == 1 else None


def preview(game, code, values, previous=""):
    if game not in ("bl2", "tps"):
        raise ValueError("Choose Borderlands 2 or The Pre-Sequel.")
    raw = wi.validated_code(code if values is None else wi.part_editor(code, game, values), game)
    weapon, fields, _ = wi.serial_codec(game).unwrap_item(raw)
    return assembled(game, resolve(game, fields, weapon), weapon, fields[4], previous)


def pending_preview(kind, parts, grade):
    """Resolve BL2 pending payloads by role, without packing a possibly illegal serial."""
    from .bl2_hybrid import slot_names
    if kind not in (2, 3) or not isinstance(parts, dict) or type(grade) is not int or not 0 <= grade <= 90:
        raise ValueError("Check the reward, level and parts.")
    labels = ("Set", "Type", "Balance", "Manufacturer", "Grade", "Stage") + wi._PART_SLOTS[kind == 2]
    paths = {}
    for name in slot_names(kind).values():
        path = parts.get(name, "")
        if not isinstance(path, str) or len(path) > 512:
            raise ValueError("One of the parts is not valid.")
        if path:
            paths[labels.index(name)] = path
    return assembled("bl2", paths, kind == 2, grade, "")


def assembled(game, paths, weapon, level, previous):
    db = database(game)
    rows = {i: db["assets"][path.lower()] for i, path in paths.items() if path.lower() in db["assets"]}
    labels = ("Set", "Type", "Balance", "Maker", "Grade", "Stage") + wi._PART_SLOTS[weapon]
    model = rows.get(1, {}).get("model")
    shared = False
    if not model and not weapon:
        name = paths.get(1, "").lower()
        for family in ("mechromancer", "psycho"):
            if f".a_item_{family}.classmod_" in name:
                model = class_model(game, f"classmod_{family}_")
                shared = bool(model)
    mesh = db["meshes"].get(model) or db["meshes"].get(f"startup.{model}", {})
    fragments = [("Type", "base")] if "base" in mesh.get("parts", {}) else []
    missing = []
    for i, path in paths.items():
        fragment = rows.get(i, {}).get("fragment")
        if fragment and fragment in mesh.get("parts", {}):
            if all(existing != fragment for _, existing in fragments):
                fragments.append((labels[i], fragment))
        elif i == 1 or 6 <= i <= 13:
            unresolved = (fragment and fragment != "none" and not path.lower().endswith("_none")
                          and "base" not in mesh.get("parts", {}))
            if i not in rows or unresolved:
                missing.append(labels[i])
    signature = json.dumps([game, model, fragments])
    result = dict(stats=calculate(db, rows, level, weapon), level=level,
                  missing=missing, signature=signature, weapon=bool(weapon), shared_model=shared,
                  parts={labels[i]: path.split(".")[-1] or "Unknown" for i, path in paths.items()})
    if signature != previous:
        result["geometry"] = geometry(game, mesh, fragments) if fragments else []
        if result["geometry"]:
            result["texture"] = texture(game,model)
        else:
            result["reason"] = ("The game's files were not found on this PC" if fragments
                                else "No 3D model for this item")
    return result

def compare_parts(game, code, values, slot, candidates):
    """Evaluate one guided slot with the rest of the draft held fixed. No model I/O."""
    if game not in ("bl2","tps") or type(slot) is not int or not 6 <= slot <= 13:
        raise ValueError("Choose a valid game and part slot.")
    if not isinstance(candidates,list) or not 1 <= len(candidates) <= 512 or any(type(c) is not int for c in candidates):
        raise ValueError("Choose up to 512 parts from the list.")
    raw = wi.validated_code(wi.part_editor(code, game, values), game)
    weapon, fields, _ = wi.serial_codec(game).unwrap_item(raw)
    db = database(game)
    paths = resolve(game, fields, weapon)
    assets = db["assets"]
    rows = {i: assets[path.lower()] for i,path in paths.items() if path.lower() in assets}
    current = calculate(db, rows, fields[4], weapon)
    group = "WeaponParts" if weapon else "ItemParts"
    width, bits = wi._ASSET_WIDTHS[group]
    options = []
    for value in dict.fromkeys(candidates):
        if not 0 <= value < (1 << width)-1:
            raise ValueError("Choose a listed part.")
        path = wi._lookup_asset(group, fields[0], value >> bits, value % (1 << bits), game)
        if not path:
            raise ValueError("That part isn't available for this kind of item.")
        part = assets.get(path.lower())
        stats = None
        if part is not None:
            alternate = dict(rows)
            alternate[slot] = part
            stats = calculate(db, alternate, fields[4], weapon)
        options.append({"value":value, "stats":stats})
    return {"ok":True, "current":current, "options":options, "known":slot not in paths or slot in rows}

