"""Studio-owned Oak lookup tables for inspect, slots, and profile SDUs."""
from __future__ import annotations

import math

BEASTMASTER, GUNNER, OPERATIVE, SIREN = range(4)
CLASS_TO_ENG = {
    BEASTMASTER: "Beastmaster",
    GUNNER: "Gunner",
    OPERATIVE: "Operative",
    SIREN: "Siren",
}
CLASSOBJ_TO_CLASS = {
    "/Game/PlayerCharacters/Beastmaster/PlayerClassId_Beastmaster.PlayerClassId_Beastmaster": BEASTMASTER,
    "/Game/PlayerCharacters/Gunner/PlayerClassId_Gunner.PlayerClassId_Gunner": GUNNER,
    "/Game/PlayerCharacters/Operative/PlayerClassId_Operative.PlayerClassId_Operative": OPERATIVE,
    "/Game/PlayerCharacters/SirenBrawler/PlayerClassId_Siren.PlayerClassId_Siren": SIREN,
}

WEAPON1, WEAPON2, WEAPON3, WEAPON4, SHIELD, GRENADE, COM, ARTIFACT = range(8)
SLOT_TO_ENG = {
    WEAPON1: "Weapon 1",
    WEAPON2: "Weapon 2",
    WEAPON3: "Weapon 3",
    WEAPON4: "Weapon 4",
    SHIELD: "Shield",
    GRENADE: "Grenade",
    COM: "COM",
    ARTIFACT: "Artifact",
}
SLOTOBJ_TO_SLOT = {
    "/Game/Gear/Weapons/_Shared/_Design/InventorySlots/BPInvSlot_Weapon1.BPInvSlot_Weapon1": WEAPON1,
    "/Game/Gear/Weapons/_Shared/_Design/InventorySlots/BPInvSlot_Weapon2.BPInvSlot_Weapon2": WEAPON2,
    "/Game/Gear/Weapons/_Shared/_Design/InventorySlots/BPInvSlot_Weapon3.BPInvSlot_Weapon3": WEAPON3,
    "/Game/Gear/Weapons/_Shared/_Design/InventorySlots/BPInvSlot_Weapon4.BPInvSlot_Weapon4": WEAPON4,
    "/Game/Gear/Shields/_Design/A_Data/BPInvSlot_Shield.BPInvSlot_Shield": SHIELD,
    "/Game/Gear/GrenadeMods/_Design/A_Data/BPInvSlot_GrenadeMod.BPInvSlot_GrenadeMod": GRENADE,
    "/Game/Gear/ClassMods/_Design/_Data/BPInvSlot_ClassMod.BPInvSlot_ClassMod": COM,
    "/Game/Gear/Artifacts/_Design/_Data/BPInvSlot_Artifact.BPInvSlot_Artifact": ARTIFACT,
}
SLOT_TO_SLOTOBJ = {value: key for key, value in SLOTOBJ_TO_SLOT.items()}

PSDU_LOSTLOOT, PSDU_BANK = range(2)
PSDU_TO_ENG = {
    PSDU_LOSTLOOT: "Lost Loot",
    PSDU_BANK: "Bank",
}
PSDUOBJ_TO_PSDU = {
    "/Game/Pickups/SDU/SDU_LostLoot.SDU_LostLoot": PSDU_LOSTLOOT,
    "/Game/Pickups/SDU/SDU_Bank.SDU_Bank": PSDU_BANK,
}
PSDU_TO_PSDUOBJ = {value: key for key, value in PSDUOBJ_TO_PSDU.items()}
PSDU_TO_MAX = {
    PSDU_LOSTLOOT: 10,
    PSDU_BANK: 28,
}

SCIENCE_LEVELS = (5, 10, 15, 20, 25, 30, 35, 40, 50, 0)
MAYHEM_CHALLENGE = "/Game/GameData/Challenges/Account/Challenge_VaultReward_Mayhem.Challenge_VaultReward_Mayhem_C"
KEY_HASHES = {
    "goldenkey": 4031389239,
    "diamondkey": 2268671775,
    "vaultcard1key": 3707609395,
    "vaultcard2key": 182401352,
    "vaultcard3key": 3896398502,
}
MAYHEM_LVL_TO_PART = {
    level: f"/Game/PatchDLC/Mayhem2/Gear/Weapon/_Shared/_Design/MayhemParts/Part_WeaponMayhemLevel_{level:02d}.Part_WeaponMayhemLevel_{level:02d}"
    for level in range(1, 11)
}
MAYHEM_PART_LOWER_TO_LVL = {path.lower(): level for level, path in MAYHEM_LVL_TO_PART.items()}
CLASS_SUFFIX = {
    BEASTMASTER: "beastmaster",
    GUNNER: "gunner",
    OPERATIVE: "operative",
    SIREN: "siren",
}
TTWL_REQUIRED_XP = [
    0, 388, 1344, 3087, 5824, 9746, 15042, 21892, 30470, 40947, 53492, 68266, 85433,
    105149, 127570, 152850, 181140, 212590, 247348, 285561, 327372, 372925, 422362,
    475823, 533448, 595376, 661743, 732685, 808338, 888835, 974310, 1064895, 1160721,
    1261920, 1368621, 1480953, 1599044, 1723023, 1853015, 1989148, 2131546, 2280336,
    2435641, 2597586, 2766293, 2941884, 3124484, 3314212, 3511190, 3715538, 3927377,
    4146826, 4374005, 4609032, 4852025, 5103102, 5362381, 5629978, 5906010, 6190593,
]
TTWL_MAX_CHAOS = 100
TTWL_CURRENCY = {
    "money": 618814354,
    "moon_orbs": 3679636065,
    "lost_souls": 3866544553,
}
TTWL_SKELETON_KEY = 4031389239
TTWL_PROFILE_SDUS = (
    ("lostloot", "Lost Loot", "/Game/Pickups/SDU/SDU_LostLoot.SDU_LostLoot", 8),
    ("bank", "Bank", "/Game/Pickups/SDU/SDU_Bank.SDU_Bank", 23),
)
TTWL_HERO_STATS = ("strength", "dexterity", "intelligence", "wisdom", "constitution", "luck")
TTWL_MYTH_RANKS = (
    ("intelligence", "Intelligence", 0, 10),
    ("spell_crit_damage", "Spell Crit Damage", 1, 20),
    ("spell_crit_chance", "Spell Crit Chance", 2, 20),
    ("fire_damage", "Fire Damage", 3, 20),
    ("cryo_damage", "Cryo Damage", 4, 20),
    ("status_chance", "Status Effect Chance", 5, 10),
    ("spell_damage", "Spell Damage", 6, 0),
    ("strength", "Strength", 7, 10),
    ("constitution", "Constitution", 8, 10),
    ("dark_magic_damage", "Dark Magic Damage", 9, 20),
    ("melee_crit_chance", "Melee Crit Chance", 10, 20),
    ("melee_speed", "Melee Swing Speed", 11, 20),
    ("melee_crit_damage", "Melee Crit Damage", 12, 20),
    ("melee_damage", "Melee Damage", 13, 0),
    ("dexterity", "Dexterity", 14, 10),
    ("gun_handling", "Gun Handling", 15, 10),
    ("move_speed", "Move Speed", 16, 25),
    ("reload_speed", "Reload Speed", 17, 20),
    ("mag_size", "Mag Size", 18, 15),
    ("fire_rate", "Fire Rate", 19, 20),
    ("gun_damage", "Gun Damage", 20, 0),
    ("wisdom", "Wisdom", 21, 10),
    ("companion_damage", "Companion Damage", 22, 20),
    ("attunement", "Attunement", 23, 10),
    ("shock_damage", "Lightning Damage", 24, 20),
    ("luck", "Loot Luck", 25, 20),
    ("poison_damage", "Poison Damage", 26, 20),
    ("ability_damage", "Ability Damage", 27, 0),
)
_MYTH_XP_EXPONENT = 2.3
_MYTH_XP_MULT = 60
_MYTH_XP_BASE = 40
_MYTH_XP_OFFSET = math.ceil(_MYTH_XP_MULT * math.pow(_MYTH_XP_BASE + 1, _MYTH_XP_EXPONENT))


def myth_xp_for_rank(rank: int) -> int:
    if rank == 0:
        return 0
    if rank == 1:
        return 1
    return math.ceil(_MYTH_XP_MULT * math.pow(_MYTH_XP_BASE + rank, _MYTH_XP_EXPONENT)) - _MYTH_XP_OFFSET


def myth_rank_for_xp(query_xp: int) -> int:
    if query_xp == 0:
        return 0
    return int(math.pow((query_xp + _MYTH_XP_OFFSET) / _MYTH_XP_MULT, 1 / _MYTH_XP_EXPONENT)) - _MYTH_XP_BASE


def class_name(class_path: str) -> str:
    class_id = CLASSOBJ_TO_CLASS.get(class_path)
    return CLASS_TO_ENG.get(class_id, "")


def slot_names() -> dict[str, str]:
    return {path.casefold(): SLOT_TO_ENG[key] for key, path in SLOT_TO_SLOTOBJ.items()}
