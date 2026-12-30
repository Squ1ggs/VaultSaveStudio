"""BL2 and TPS vehicle paint slots, scoped to existing character records."""
import re
from functools import lru_cache
from .willow_wire import read_protobuf, write_protobuf
from .willow_preview import packages

FAMILIES = {"bl2":{"Runner":"Runner","BanditTechnical":"BanditTech","Hovercraft":"Hovercraft","Fanboat":"Fanboat","FanBoat":"Fanboat"},
            "tps":{"MoonBuggy":"MoonBuggy","StingRay":"StingRay"}}
UNLOCKS = {
    "bl2": {
        "Runner": ("GD_Globals.VehicleSpawnStation.VehicleFamily_Runner",
                   ["GD_DefaultCustoms_MainGame.Runner.Skin_Default", "GD_DefaultCustoms_MainGame.Runner.Skin_Default"]),
        "BanditTechnical": ("GD_Globals.VehicleSpawnStation.VehicleFamily_BanditTechnical",
                            ["GD_DefaultCustoms_MainGame.BanditTech.Skin_Default", "GD_DefaultCustoms_MainGame.BanditTech.Skin_Default"]),
        "Hovercraft": ("GD_OrchidPackageDef.Vehicles.VehicleFamily_Hovercraft",
                       ["GD_DefaultCustoms_Orchid.Hovercraft.Skin_Default", "GD_DefaultCustoms_Orchid.Hovercraft.Skin_Default"]),
        "Fanboat": ("GD_SagePackageDef.Vehicles.VehicleFamily_FanBoat",
                    ["GD_AllCustoms_Sage.Fanboat.Skin_CamoGrey", "None"]),
    },
    "tps": {
        "MoonBuggy": ("GD_Globals.VehicleSpawnStation.VehicleFamily_MoonBuggy",
                      ["GD_AllCustoms_MainGame.MoonBuggy.Skin_GreenLt", "GD_AllCustoms_MainGame.MoonBuggy.Skin_GreyBlk"]),
        "StingRay": ("GD_Globals.VehicleSpawnStation.VehicleFamily_StingRay",
                     ["GD_AllCustoms_MainGame.StingRay.Skin_S_GrnBlk", "GD_AllCustoms_MainGame.StingRay.Skin_YellowDk"]),
    },
}
SKIN = re.compile(r"\[(\w+)\.(Skin_\w+)\s+CustomizationDefinition\]",re.I)


@lru_cache(maxsize=2)
def installed(game):
    """Read identifiers only, without distributing localization files."""
    result = {family:set() for family in FAMILIES[game].values()}
    for startup in packages(game):
        if not startup.is_file():
            continue
        root = startup.parents[2]
        for folder in [root/"WillowGame",*(root/"DLC").glob("*/Compat"),*(root/"DLC").glob("*/Content")]:
            for locale in ("INT","DEU","FRA"):
                for file in (folder/"Localization"/locale).glob("GD_*Customs*."+locale):
                    try:
                        raw=file.read_bytes()
                    except OSError:
                        continue
                    text=raw.decode("utf16" if raw.startswith((b"\xff\xfe",b"\xfe\xff")) else "latin1",errors="replace")
                    for family,skin in SKIN.findall(text):
                        if family in result:
                            result[family].add(f"{file.stem}.{family}.{skin}")
        break
    return result


def describe(player,game):
    rows=[]
    for index,(wire,data) in enumerate(player.get(57,())):
        if wire!=2:
            continue
        try:
            row=read_protobuf(data)
            name=row[1][0][1].decode("ascii").split("VehicleFamily_")[-1]
            family=FAMILIES.get(game,{}).get(name)
            if not family:
                continue
            slots=[value.decode("ascii") for kind,value in row.get(2,()) if kind==2]
            if not slots or len(slots)!=len(row[2]) or any(
                    s and s != "None" and not re.fullmatch(r"\w+\."+family+r"\.Skin_\w+", s, re.I)
                    for s in slots):
                continue
        except (ValueError,KeyError,IndexError,AttributeError,TypeError):
            continue
        choices=installed(game)[family].union(filter(None,slots))
        rows.append(dict(index=index,name=name,slots=slots,choices=sorted(choices,key=str.casefold)))
    return rows


def change(player,game,changes):
    rows={r["index"]:r for r in describe(player,game)}
    seen=set()
    for edit in changes:
        index,slot=edit["index"],edit["slot"]
        if type(index)!=int or type(slot)!=int or index not in rows or (index,slot) in seen:
            raise ValueError("Choose one of your saved vehicle paint slots.")
        seen.add((index,slot))
        model=rows[index]
        if not 0<=slot<len(model["slots"]) or edit["before"]!=model["slots"][slot]:
            raise ValueError("The vehicle paint changed. Open this character again.")
        if edit["skin"] not in model["choices"]:
            raise ValueError("Choose a skin available for this vehicle.")
        record=read_protobuf(player[57][index][1])
        record[2][slot][1]=edit["skin"].encode("ascii")
        encoded=write_protobuf(record)
        if read_protobuf(encoded)!=record:
            raise ValueError("The vehicle skin did not pass its check. Nothing was changed.")
        player[57][index][1]=encoded


def unlock_choices(player, game):
    owned = {row["name"] for row in describe(player, game)}
    owned |= {name for name in list(owned) if name == "FanBoat"}
    rows = []
    for name, (family, _skins) in UNLOCKS.get(game, {}).items():
        present = name in owned or (name == "Fanboat" and "FanBoat" in owned)
        rows.append({"name": name, "family": family, "unlocked": present})
    return rows


def unlock(player, game, families):
    wanted = []
    catalog = UNLOCKS.get(game, {})
    for name in families or []:
        key = "Fanboat" if str(name) in {"Fanboat", "FanBoat"} else str(name)
        if key not in catalog:
            raise ValueError("Choose a vehicle from this game.")
        if key not in wanted:
            wanted.append(key)
    if not wanted:
        raise ValueError("Choose at least one vehicle to unlock.")
    owned = {row["name"] for row in describe(player, game)}
    added = []
    for name in wanted:
        if name in owned or (name == "Fanboat" and "FanBoat" in owned):
            continue
        family, skins = catalog[name]
        record = {1: [[2, family.encode("ascii")]], 2: [[2, skin.encode("ascii")] for skin in skins]}
        encoded = write_protobuf(record)
        if read_protobuf(encoded) != record:
            raise ValueError("The vehicle unlock did not pass its check. Nothing was changed.")
        player.setdefault(57, []).append([2, encoded])
        added.append(name)
    return added
