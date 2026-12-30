"""BL3 progression updates. Gear slot maps are Studio-owned; remaining catalogs stay vendored."""
from __future__ import annotations

import bl3save

from . import oak_maps


def compatible_slots(invdata, char):
    path = (invdata or "").casefold()
    if "/gear/weapons/" in path:
        return (oak_maps.WEAPON1, oak_maps.WEAPON2, oak_maps.WEAPON3, oak_maps.WEAPON4)
    for segment, slot in (("shields", oak_maps.SHIELD), ("grenademods", oak_maps.GRENADE),
                          ("artifacts", oak_maps.ARTIFACT)):
        if f"/gear/{segment}/" in path:
            return (slot,)
    if "/gear/classmods/" in path:
        player = oak_maps.CLASSOBJ_TO_CLASS.get(char.player_class_data.player_class_path)
        suffix = oak_maps.CLASS_SUFFIX.get(player)
        if suffix and suffix in path:
            return (oak_maps.COM,)
    return ()


def equipment_options(char, invdata):
    paths = {oak_maps.SLOT_TO_SLOTOBJ[slot].casefold(): oak_maps.SLOT_TO_ENG[slot]
             for slot in compatible_slots(invdata, char)}
    return [{"value": index, "label": paths[slot.slot_data_path.casefold()]}
            for index, slot in enumerate(char.equipped_inventory_list)
            if slot.enabled and slot.slot_data_path.casefold() in paths]


def equip(char, index, options, slot_index):
    choices = {choice["value"]: choice["label"] for choice in options}
    if slot_index not in choices:
        raise ValueError("This item cannot use that equipment slot")
    if char.equipped_inventory_list[slot_index].inventory_list_index == index:
        return choices[slot_index]
    for slot in char.equipped_inventory_list:
        if slot.inventory_list_index == index:
            unequip(slot)
    slot = char.equipped_inventory_list[slot_index]
    slot.inventory_list_index = index
    if hasattr(slot, "trinket_data_path"):
        slot.ClearField("trinket_data_path")
    return choices[slot_index]


def unequip(slot):
    slot.inventory_list_index = -1
    if hasattr(slot, "trinket_data_path"):
        slot.ClearField("trinket_data_path")


def set_sdu(rows, asset, level):
    row = next((row for row in rows if row.sdu_data_path.casefold() == asset.casefold()), None)
    if row is None:
        row = rows.add(sdu_data_path=asset)
    row.sdu_level = level


def unlock_challenge(char, asset):
    challenge = next((row for row in char.challenge_data if row.challenge_class_path.casefold() == asset.casefold()), None)
    if challenge is None:
        challenge = char.challenge_data.add(challenge_class_path=asset)
    challenge.currently_completed = True
    challenge.is_active = False
    challenge.completed_count = max(1, challenge.completed_count)


def sync_character_level(char, level):
    stat = next((row for row in char.game_stats_data if row.stat_path == bl3save.level_stat), None)
    if stat is None:
        stat = char.game_stats_data.add(stat_path=bl3save.level_stat)
    stat.stat_value = level
    if level > 1 and char.ability_data.tree_grade == 0:
        char.ability_data.tree_grade = 2
    for required, asset in bl3save.level_challenges:
        if level >= required:
            unlock_challenge(char, asset)


def apply_character(char, actions):
    changes = []
    if "vehicle_unlocks" in actions:
        request = actions["vehicle_unlocks"]
        vehicle = request["vehicle"]
        groups = set(request["groups"])
        if type(vehicle) is not int or vehicle not in bl3save.vehicle_to_eng or not groups or groups - {"chassis", "parts", "skins"}:
            raise ValueError("Choose a vehicle and at least one unlock category.")
        owned = {r.asset_path.casefold() for r in char.vehicles_unlocked_data}
        known_parts = {asset.casefold() for asset in char.vehicle_parts_unlocked}
        added = 0
        if "chassis" in groups:
            for asset in sorted(bl3save.vehicle_chassis[vehicle] - bl3save.chassis_excluders):
                if asset.casefold() not in owned:
                    char.vehicles_unlocked_data.add(asset_path=asset, just_unlocked=True)
                    added += 1
        for category, catalog in (("parts", bl3save.vehicle_parts), ("skins", bl3save.vehicle_skins)):
            if category in groups:
                for asset in sorted(catalog[vehicle]):
                    if asset.casefold() not in known_parts:
                        char.vehicle_parts_unlocked.append(asset)
                        known_parts.add(asset.casefold())
                        added += 1
        if not added:
            raise ValueError("All selected vehicle options are already unlocked.")
        changes.append(f"Unlocked {added} {bl3save.vehicle_to_eng[vehicle]} options")
    if actions.get("max_backpack") or actions.get("max_ammo_sdus_bl3"):
        sdus = set(bl3save.ammo_sdus) if actions.get("max_ammo_sdus_bl3") else set()
        if actions.get("max_backpack"):
            sdus.add(bl3save.SDU_BACKPACK)
        for sdu in sorted(sdus):
            set_sdu(char.sdu_list, bl3save.sdu_to_sduobj[sdu], bl3save.sdu_to_max[sdu])
        changes.append(f"Maxed {len(sdus)} storage upgrades")
    if actions.get("refill_ammo_bl3"):
        for pool in char.resource_pools:
            ammo = bl3save.ammoobj_to_ammo.get(pool.resource_path)
            if ammo is not None:
                pool.amount = bl3save.ammo_to_max[ammo]
        changes.append("Refilled ammo")
    if actions.get("unlock_slots_bl3"):
        existing = {slot.slot_data_path.casefold(): slot for slot in char.equipped_inventory_list}
        for path in bl3save.slot_to_slotobj.values():
            slot = existing.get(path.casefold())
            if slot is None:
                slot = char.equipped_inventory_list.add(slot_data_path=path, inventory_list_index=-1)
            slot.enabled = True
        unlock_challenge(char, bl3save.challenge_to_challengeobj[bl3save.CHAL_ARTIFACT])
        class_path = char.player_class_data.player_class_path
        for challenge, required_class in bl3save.challenge_char_lock.items():
            if bl3save.classobj_to_class.get(class_path) == required_class:
                unlock_challenge(char, bl3save.challenge_to_challengeobj[challenge])
        changes.append("Unlocked all equipment slots")
    return changes

def remap_after_removal(character, deleted):
    """Clear removed equipment and keep other slot references aligned with the backpack."""
    for slot in character.equipped_inventory_list:
        old = slot.inventory_list_index
        if old in deleted:
            unequip(slot)
        elif old >= 0:
            slot.inventory_list_index = old - sum(index < old for index in deleted)

