"""Wonderlands equipment and progression based on the vendored game assets."""
from bisect import bisect_right

from ttwlsave import (Ammo, HeroStats, InvSlot, SDU, ammo_sdus, level_challenges, level_stat,
                      max_chaos_level, required_xp_list, skill_point_exceptions)

from .bl3_progression import set_sdu, unlock_challenge

SLOT_NAMES = {slot.value.casefold(): slot.label for slot in InvSlot}
WEAPON_SLOTS = (InvSlot.WEAPON1, InvSlot.WEAPON2, InvSlot.WEAPON3, InvSlot.WEAPON4)
GEAR_SLOTS = {
    "weapons": WEAPON_SLOTS,
    "melee": (InvSlot.MELEE,),
    "shields": (InvSlot.WARD,),
    "spellmods": (InvSlot.SPELL1, InvSlot.SPELL2),
    "pauldrons": (InvSlot.ARMOR,),
    "rings": (InvSlot.RING1, InvSlot.RING2),
    "amulets": (InvSlot.AMULET,),
}


def equipment_options(char, item):
    path = item.get("inventory_data_path", "").casefold().partition("/gear/")[2]
    part_category = item.get("part_category") or ""
    if not part_category or part_category == "BPInvPart_HydraWeapon_C":
        return []
    eligible = {slot.value.casefold() for slot in GEAR_SLOTS.get(path.split("/", 1)[0], ())}
    return [{"value": index, "label": SLOT_NAMES[slot.slot_data_path.casefold()]}
            for index, slot in enumerate(char.equipped_inventory_list)
            if slot.enabled and slot.slot_data_path.casefold() in eligible]


def unlock_equipment(char):
    existing = {slot.slot_data_path.casefold(): slot for slot in char.equipped_inventory_list}
    for asset in InvSlot:
        # Spellshot's second slot is enabled by its class skill.
        if asset is InvSlot.SPELL2:
            continue
        slot = existing.get(asset.value.casefold())
        if slot is None:
            char.equipped_inventory_list.add(slot_data_path=asset.value, inventory_list_index=-1, enabled=True)
        else:
            slot.enabled = True


def set_level(char, level):
    previous = max(1, bisect_right(required_xp_list, char.experience_points))
    char.ability_data.ability_points += sum(skill_point_exceptions.get(i, 1)
                                           for i in range(previous + 1, level + 1))
    char.experience_points = required_xp_list[level - 1]
    stat = next((row for row in char.game_stats_data if row.stat_path == level_stat), None)
    if stat is None:
        stat = char.game_stats_data.add(stat_path=level_stat)
    stat.stat_value = level
    for minimum, asset in level_challenges:
        if level >= minimum:
            unlock_challenge(char, asset)


def set_chaos(char, active=None, *, unlock_all=False):
    states = char.game_state_save_data_for_playthrough
    state = states[0] if states else states.add()
    if active is not None:
        state.mayhem_level = active
    state.mayhem_unlocked_level = max(state.mayhem_unlocked_level, state.mayhem_level,
                                      max_chaos_level if unlock_all else 0)
    if state.mayhem_unlocked_level > 0:
        char.playthroughs_completed = max(1, char.playthroughs_completed)


def max_ammo(char):
    for sdu in ammo_sdus:
        set_sdu(char.sdu_list, sdu.value, sdu.num)
    amounts = {ammo.value.casefold(): ammo.num for ammo in Ammo}
    for pool in char.resource_pools:
        if pool.resource_path.casefold() in amounts:
            pool.amount = amounts[pool.resource_path.casefold()]


def apply_presets(char, actions):
    changes = []
    if actions.get("unlock_slots_ttwl"):
        unlock_equipment(char)
        changes.append("Unlocked equipment slots")
    if actions.get("max_ammo_ttwl"):
        max_ammo(char)
        changes.append("Maxed ammo upgrades and refilled ammo")
    if actions.get("max_backpack"):
        set_sdu(char.sdu_list, SDU.BACKPACK.value, SDU.BACKPACK.num)
        changes.append("Maxed backpack upgrade")
    dual = char.ability_data.dual_class_save_data
    if actions.get("unlock_feat_ttwl"):
        dual.unlocked_class_features = True
        changes.append("Unlocked class feat and companion")
    if actions.get("unlock_multiclass_ttwl"):
        if not dual.unlocked_initial_secondary_class:
            char.ability_data.ability_points += 2
        dual.unlocked_initial_secondary_class = True
        dual.unlocked_secondary_class_swapping = True
        changes.append("Unlocked second class and respec")
    if "hero_stats" in actions:
        stats = {stat.value: stat.label for stat in HeroStats}
        for key, number in actions["hero_stats"].items():
            if key not in stats or type(number) is not int or not 0 <= number <= 2_147_483_647:
                raise ValueError("Choose a Hero Stat and a whole number, zero or more.")
            setattr(char.hero_points_save_data, key, number)
            changes.append(f"{stats[key]}: {number}")
    return changes
