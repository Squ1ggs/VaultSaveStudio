"""Borderlands 3 crew quarters. A display stores a separate serial per slot."""
from . import oak_items

SLOTS = {
    "Assault": ("Weapons/AssaultRifles", "Assault rifle"),
    "Heavy": ("Weapons/HeavyWeapons", "Heavy weapon"),
    "SMG": ("Weapons/SMGs", "SMG"),
    "Sniper": ("Weapons/SniperRifles", "Sniper rifle"),
    "Pistol": ("Weapons/Pistols", "Pistol"),
    "Shotgun": ("Weapons/Shotguns", "Shotgun"),
    "Grenade": ("GrenadeMods", "Grenade mod"),
    "Shield": ("Shields", "Shield"),
    "Artifact": ("Artifacts", "Artifact"),
}


def asset(key):
    name = "GunRack_Slot_" + key
    return "/Game/InteractiveObjects/WeaponRack/DataAssets/" + name + "." + name


def target(row):
    path = (row.get("inventory_data_path") or "").casefold()
    for key, (folder, _) in SLOTS.items():
        if path.startswith(("/Game/Gear/"+folder+"/").casefold()):
            return key
    return None


def describe(row, entry):
    key = next((k for k in SLOTS if asset(k).casefold()==entry.slot_asset_path.casefold()), None)
    row.update(bag="gun_rack", rack_slot=key, slot=SLOTS[key][1] if key else "That slot is not available.",
               rack_editable=bool(key and target(row)==key and not entry.HasField("development_save_data")))


def edit(char, ops, append):
    entries = char.crew_quarters_gun_rack.rack_save_data
    backpack = char.inventory_items
    indexes = ops.get("indexes", [])
    if len(indexes)!=1 or type(indexes[0]) is not int or indexes[0]<0:
        raise ValueError("Select one item for the room rack.")
    index = indexes[0]
    action = ops.get("rack_action")
    if action=="display":
        if ops.get("bag")!="backpack" or index>=len(backpack):
            raise ValueError("Select a current backpack item.")
        raw = oak_items.validated_code(ops.get("expected_code"), "bl3")
        if raw != backpack[index].item_serial_number:
            raise ValueError("The backpack changed. Select the item again.")
        key = target(oak_items.enrich_item_row({"serial":raw}))
        if not key:
            raise ValueError("No matching room display for this item.")
        matching = [e for e in entries if e.slot_asset_path.casefold()==asset(key).casefold()]
        if len(matching)>1:
            raise ValueError("This room has duplicate display slots. Review the save before replacing gear.")
        entry = matching[0] if matching else None
        previous = entry.encrypted_serial_number if entry is not None else b""
        expected = oak_items.serial_to_code(previous) if previous else ""
        if expected != ops.get("previous_code") or (entry is not None and entry.HasField("development_save_data")):
            raise ValueError("The display changed, or has an item Studio can't move. Refresh the rack.")
        if previous==raw:
            raise ValueError("This item is already on display.")
        if previous:
            oak_items.validated_code(expected,"bl3")
            append(backpack,previous)
        if entry is None:
            entry = entries.add(slot_asset_path=asset(key))
        entry.encrypted_serial_number=raw
        return "Displayed a copy in "+SLOTS[key][1]+(" and returned the previous item to the backpack" if previous else "")

    if ops.get("bag")!="gun_rack" or index>=len(entries):
        raise ValueError("Select an occupied rack slot.")
    entry=entries[index]
    raw=entry.encrypted_serial_number
    if not raw or raw!=oak_items.validated_code(ops.get("expected_code"),"bl3"):
        raise ValueError("The displayed item changed. Refresh the rack.")
    row=oak_items.enrich_item_row({"serial":raw})
    describe(row,entry)
    if action=="copy":
        append(backpack,raw)
        return "Copied displayed gear to backpack"
    if not row["rack_editable"]:
        raise ValueError("Studio doesn't recognise how this display is set up. Copy the item to the backpack instead.")
    if action=="take":
        append(backpack,raw)
        del entries[index]
        return "Returned displayed gear to backpack"
    if "replace_code" in ops:
        new=oak_items.validated_code(ops["replace_code"],"bl3")
    elif "set_level" in ops and type(ops["set_level"]) is int and 1<=ops["set_level"]<=127:
        new=oak_items.set_level(raw,ops["set_level"])
    else:
        raise ValueError("Use the room rack controls to change a display.")
    if not new or target(oak_items.enrich_item_row({"serial":new}))!=row["rack_slot"]:
        raise ValueError("The edited gear must still match its display slot.")
    if new==raw:
        raise ValueError("The displayed item is unchanged.")
    entry.encrypted_serial_number=new
    return "Updated the "+row["slot"]+" display"

