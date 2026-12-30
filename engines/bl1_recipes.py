"""BL1 edited candidates. Asset presence cannot prove a legal roll or activation."""
import re
from dataclasses import replace

from .bl1_gear import Gear, WEAPON_SLOTS, parse, part_catalog
from .bl1_gear_stats import data_for, preview

MG = "gd_weap_support_machinegun."
CR = "gd_weap_combat_rifle."
RP = "gd_weap_repeater_pistol."
AJ = "dlc3_gd_weap_UniqueParts.SupportMachineGun."
BASES = {
    "ajax": (
        "dlc3_gd_customweapons.Unique_Weapons.CustomWeap_SupportMG_AjaxSpear",
        "gd_manufacturers.Manufacturers.Atlas", MG+"A_Weapon.WeaponType_support_machinegun",
        CR+"Body.body5", CR+"Grip.grip5", MG+"mag.mag2", AJ+"barrel5_AjaxSpear",
        MG+"Sight.sight1", CR+"Stock.stock5", "None", CR+"acc.acc_none",
        AJ+"AjaxSpear_Material", "None", "dlc3_gd_weap_UniqueParts.Title.TitleU_SupportMG_AjaxsSpear"),
    "dove": (
        "gd_customweapons.Retail_Weapons.CustomWeap_Repeater_TheDove",
        "gd_manufacturers.Manufacturers.Dahl", RP+"A_Weapon.WeaponType_repeater_pistol",
        RP+"Body.body4", RP+"Grip.grip4_Dahl", RP+"mag.mag3", RP+"UniqueParts.TheDove_barrel4",
        RP+"Sight.sight_none", "None", RP+"Action.action5", RP+"acc.acc_none",
        RP+"UniqueParts.TheDove_Material", "None", RP+"Title.TitleU_Retail_TheDove"),
}
EFFECTS = {"ajax": MG+"acc.acc5_Atlas_Ogre_Explosive", "dove": RP+"acc.acc5_Hornet_Dahl_Corrosive"}


# Part combinations observed in Project-2 PC Enhanced saves, rebuilt from
# installed definition paths. No save bytes or online runtime dependency.
SHIELDS = {"Panacea": "Tediore", "Fortified": "Pangolin", "ShockNova": "Maliwan",
           "Hazmat": "Dahl", "Macho": "Torgue"}
GRENADES = {"Transfusion": "Anshin", "MIRV": "Torgue", "LongBow": "Hyperion",
            "Bettie": "Dahl", "Contact": "Maliwan", "Proximity": "Vladof",
            "Rain": "Atlas", "Rubberized": "Pangolin", "Sticky": "SandS"}


def preset_names():
    return {
        "Shields": {k: f"{v} · {k.replace('ShockNova','Shock Nova')}" for k,v in SHIELDS.items()},
        "Grenade mods": {k: f"{v} · " + ("" if k == "Transfusion" else "Shock ") + k for k,v in GRENADES.items()},
        "Weapons": {"base_dove": "The Dove", "base_ajax": "Ajax's Spear · Knoxx DLC"},
        "Weapon hybrids": {"dove": "The Dove + Hornet", "ajax": "Ajax's Spear + Ogre · Knoxx DLC"},
    }


def preset(body):
    key, edition = body["recipe"], body["edition"]
    level = int(body["level"])
    if not 1 <= level <= 69:
        raise ValueError("Choose a level from 1 to 69.")
    if key in SHIELDS:
        maker = SHIELDS[key]
        parts = ("gd_itemgrades.Gear.ItemGrade_Gear_Shield", "gd_shields.A_Item.Item_Shield",
                 "gd_shields.Body.body3b_power", "gd_shields.LeftSide.leftside4", "gd_shields.RightSide.rightside4",
                 f"gd_shields.ManufacturerMaterials.Material_{maker}_3",
                 "gd_manufacturers.Manufacturers." + ("tediore" if maker == "Tediore" else maker),
                 "gd_shields.Prefix.Prefix_Max4_Impenetrable", f"gd_shields.Title.Title_{maker}3_{key}Shield")
    elif key in GRENADES:
        maker = GRENADES[key]
        body_id = {"Rain":"body9_shock_rain", "Transfusion":"body5_notech"}.get(key,"body4_shock")
        parts = ("gd_itemgrades.Gear.ItemGrade_Gear_GrenadeMODs", "gd_tunercuffs.A_Item.Item_GrenadeModulator",
                 "gd_tunercuffs.Body."+body_id, "gd_tunercuffs.LeftSide.leftsidenone", "gd_tunercuffs.RightSide.rightsidenone",
                 f"gd_tunercuffs.ManufacturerMaterials.Material_{maker}_1",
                 "gd_manufacturers.Manufacturers." + ("SandSMunitions" if maker == "SandS" else maker),
                 "None" if key == "Transfusion" else "gd_tunercuffs.Prefix.Prefix_Shock", "gd_tunercuffs.Title.Title_"+key)
    elif key in ("base_ajax","base_dove"):
        if key == "base_ajax" and body.get("knoxx") is not True:
            raise ValueError("Confirm General Knoxx DLC is installed.")
        parts = BASES[key[5:]]
    else:
        raise ValueError("Choose an item preset.")
    assets = data_for(edition)["assets"]
    for path in parts:
        if path != "None" and path.lower() not in assets:
            raise ValueError(f"This {edition} item needs a part Studio can't find.")
    result = Gear(parts, int(len(parts)==9), 0).edited(level=level, quality=5)
    stats = preview(edition, result.kind, [*parts, level, 5, result.quantity])
    return dict(ok=True, rarity=estimate_rarity(parts), after=stats["stats"], before=[],
                text=result.text(), code=result.code(), level=level, preset=True)


def candidate(body):
    edition = body["edition"]
    assets = data_for(edition)["assets"]
    key = body.get("recipe")
    if key not in BASES:
        if body.get("code"):
            raise ValueError("Select a weapon pairing.")
        return preset(body)
    ajax = key == "ajax"
    if ajax and body.get("knoxx") is not True:
        raise ValueError("Confirm General Knoxx DLC is installed.")
    expected = BASES[key]
    if body.get("code"):
        base = parse(body["code"])
    else:
        level = int(body["level"])
        if not 1 <= level <= 69:
            raise ValueError("Choose level 1–69.")
        base = Gear(expected, 0, 0).edited(level=level, quality=5)
    if base.kind != "weapon":
        raise ValueError("Select a weapon.")
    target = EFFECTS[key]
    old = base.parts[10]
    if old.casefold() == target.casefold():
        raise ValueError("This accessory is already fitted.")
    # Only ordinary variants from the correct slot pool can vary on an existing base.
    family = MG if ajax else RP
    frame = CR if ajax else RP
    pools = {3: frame+"Body.body", 4: frame+"Grip.grip", 5: family+"mag.mag",
             7: family+"Sight.sight", 8 if ajax else 9: frame+("Stock.stock" if ajax else "Action.action")}
    catalog = part_catalog()
    for i, (slot, path, ref) in enumerate(zip(WEAPON_SLOTS, base.parts, expected)):
        value = path.casefold()
        if value != ref.casefold():
            allowed = {p.casefold() for p in catalog[slot]}
            if i == 10:
                valid = value == "none" or (value in allowed and value.startswith((family+"acc.", frame+"acc.")))
            elif i in (12, 13):
                valid = value == "none" or value in allowed
            elif i in pools:
                valid = value in allowed and re.fullmatch(re.escape(pools[i].lower())+r"(?:[1-5]a?|_none)", value)
            else:
                valid = False
            if not valid:
                raise ValueError(f"The {slot} doesn't fit this item. Try the ready-made version.")
        if value != "none" and value not in assets:
            raise ValueError(f"This {edition} item needs a {slot} Studio can't find.")
    if target not in catalog["Accessory"] or target.lower() not in assets:
        raise ValueError("The accessory for this item could not be found.")
    result = replace(base, parts=base.parts[:10]+(target,)+base.parts[11:], junk=0, locked=0)
    def stats(item):
        return preview(edition, "weapon", [*item.parts, item.level, item.quality, item.quantity])["stats"]
    return dict(ok=True, rarity=estimate_rarity(result.parts), before=stats(base), after=stats(result), removed=old, added=target,
                barrel=result.parts[6], material=result.parts[11], text=result.text(), code=result.code())

def estimate_rarity(parts):
    """Reference colours only. Never infer a tier from display text or quality."""
    if len(parts) != 14:
        return None
    paths = [p.casefold() for p in parts]
    for key, base in BASES.items():
        if paths[2] != base[2].lower() or paths[1] != base[1].lower():
            continue
        if paths[10] == EFFECTS[key].lower():
            return "Legendary"
        if all(paths[i] == base[i].lower() for i in (0, 6, 11)) and paths[10] in ("none", base[10].lower()):
            return "Epic" if key == "ajax" else "Uncommon"
    return None
