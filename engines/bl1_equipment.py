"""Map Studio equipment choices to WSG weapon slots and per-item equip flags."""
import struct

from .bl1_wsg import WsgError

DIRECTIONS = ("Up", "Down", "Left", "Right")
SHIELD, GRENADE, CLASS_MOD = 5, 6, 7
LABELS = {SHIELD: "Shield", GRENADE: "Grenade mod", CLASS_MOD: "Class mod"}


def category(path):
    asset = path.casefold()
    if asset in {"gd_shields.a_item.item_shield", "gd_shields.a_item_stock.item_shield_stock"}:
        return SHIELD, None
    if asset in {"gd_tunercuffs.a_item.item_grenademodulator", "gd_tunercuffs.a_item.item_grenademodulator_stock"}:
        return GRENADE, None
    package, _, name = asset.partition(".a_item.")
    if package in {"gd_commanddecks", "dlc3_gd_commanddecks"} and name.startswith(("item_commanddeck_", "item_loyaltydeck_")):
        owner = name.rsplit("_",1)[-1]
        if owner in {"brick","lilith","mordecai","roland"}:
            return CLASS_MOD, owner
    return None, None


def choices(parts, info):
    if len(parts) == 14:
        return {i: name for i, name in enumerate(DIRECTIONS, 1) if i <= info.equip_slots}
    slot, owner = category(parts[1])
    if not slot or (owner and owner != info.class_path.casefold().rsplit("_",1)[-1]):
        return {}
    return {slot: LABELS[slot]}


def describe(row, info):
    parts = row["part_paths"]
    options = choices(parts, info)
    row["equip_options"] = [{"value":k, "label":v} for k,v in options.items()]
    if row["kind"] == "item":
        slot, owner = category(parts[1])
        if owner and not options:
            row["equip_warning"] = "Class mod for "+owner.title()+". Choose a matching Vault Hunter to equip it."
        if slot and row.get("equip_slot"):
            row.update(equip_slot=slot, equipped_slot=LABELS[slot])


def assign(backpack, assignments):
    if not isinstance(assignments,list) or not assignments:
        raise WsgError("Select equipment to assign.")
    picked = {}
    occupied = set()
    for assignment in assignments:
        index, slot = assignment["index"], assignment["slot"]
        if type(index) is not int or not 0 <= index < len(backpack.items) or index in picked:
            raise WsgError("Choose different backpack items.")
        if type(slot) is not int or slot < 0:
            raise WsgError("That equipment slot is not valid.")
        row = backpack.items[index]
        if slot:
            if slot in occupied or slot not in choices(row["part_paths"],backpack.info):
                raise WsgError("Choose an unlocked, compatible slot for this Vault Hunter.")
            occupied.add(slot)
        picked[index] = slot

    raw = bytearray(backpack.raw)
    for row in backpack.items:
        weapon = row["kind"] == "weapon"
        old = row.get("equip_slot", 0)
        if old and not weapon:
            old = category(row["part_paths"][1])[0]
        if row["index"] in picked or old in occupied:
            slot = picked.get(row["index"], 0)
            # Items each use a boolean. The synthetic slot numbers never go into the save.
            struct.pack_into(backpack.endian+"I",raw,row["equip_offset"],slot if weapon else int(bool(slot)))
    return bytes(raw)

