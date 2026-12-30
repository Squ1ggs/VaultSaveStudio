"""Fresh PC Classic and Enhanced WSGs and conservative header recovery for raw PC saves."""
import re
import struct
import uuid
from datetime import datetime
from pathlib import Path

from .bl1_bank import BANK_ID, SECONDARY_PACK_ID, Bank, Backpack, dlc_sections
from .bl1_campaign import Campaign, CLASSES
from .bl1_gear import Gear
from .bl1_wsg import ENHANCED_REVISION, WsgError

CLASSIC_REVISION = 0x23
HEADER = b"WSG" + struct.pack("<I", 2) + b"PLYR"
INTRO = "Z0_Missions.Missions.M_IntroStateSaver"
# Classic ends at 274. Enhanced adds three more counters. Each record stores a 16-bit ID and type byte.
COUNTERS = (
    *range(85, 92), 93, 94, *range(143, 157), *range(95, 106), 204,
    *range(106, 111), 178, *range(111, 123), 139, 140, *range(157, 161), 166,
    *range(123, 139), 141, 142, *range(161, 166), *range(167, 178), 183,
    179, 180, 181, *range(184, 200), 203, 200, 201, 202, *range(205, 278),
)
STARTER = Gear((
    "gd_itemgrades.StarterGear.ItemGrade_StarterGear",
    "gd_manufacturers.Manufacturers.Vladof",
    "gd_weap_support_machinegun.A_Weapon.WeaponType_support_machinegun",
    "gd_weap_combat_rifle.Body.body1", "gd_weap_combat_rifle.Grip.grip2",
    "gd_weap_support_machinegun.mag.mag2", "gd_weap_combat_rifle.Barrel.barrel1_starter",
    "gd_weap_support_machinegun.Sight.sight_none", "gd_weap_combat_rifle.Stock.stock2",
    "None", "None", "gd_weap_shared_materialparts.ManufacturerMaterials.Material_Vladof_0_starter",
    "gd_weap_names_shared.Prefix_Starter.Prefix__BrickPistol_Rusty",
    "gd_weap_support_machinegun.Title.Title__MachineGun",
), 0, 0)


def words(*values):
    return struct.pack("<" + "I" * len(values), *values)


def text(value):
    raw = value.encode("cp1252") + b"\0"
    return words(len(raw)) + raw


def fresh_character(hunter, name, slot, starter=True, edition="enhanced"):
    if edition not in ("classic","enhanced"):
        raise ValueError("Choose Classic or GOTY Enhanced.")
    enhanced = edition == "enhanced"
    revision = ENHANCED_REVISION if enhanced else CLASSIC_REVISION
    if hunter not in CLASSES or type(slot) is not int or not 1 <= slot <= 9999:
        raise ValueError("Choose a Vault Hunter and a slot from 1 to 9999.")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 32 or not name.isprintable():
        raise ValueError("Enter a character name of 1 to 32 characters.")
    try:
        display = text(name.strip())
    except UnicodeEncodeError as exc:
        raise ValueError("That name has a character the game can't show.") from exc
    data = bytearray(HEADER + words(revision) + text(hunter))
    data += words(1, 0, 0, 0, 0, 0, 0) + bytes(16)
    data += words(int(starter))
    if starter:
        data += text("d_resources.AmmoResources.Ammo_Combat_Rifle")
        data += text("d_resourcepools.AmmoPools.Ammo_Combat_Rifle_Pool") + struct.pack("<fI", 108, 0)
    data += words(0, 12, 2, int(starter))
    if starter:
        weapon = bytearray(STARTER.pack("<", enhanced))
        struct.pack_into("<I", weapon, len(weapon) - (12 if enhanced else 4), 1)
        data += weapon
    keys = COUNTERS if enhanced else COUNTERS[:-3]
    counters = struct.pack("<H", len(keys)) + b"".join(
        struct.pack("<HBi", 0x600 + key, 5 if 261 <= key <= 274 else 1, 0) for key in keys)
    data += words(8 + len(counters), 3, len(counters)) + counters
    data += words(0) + text("None") + bytes(20) + words(slot, revision, 1)
    data += words(3)
    for playthrough in range(3):
        data += words(playthrough) + text(INTRO) + words(1) + text(INTRO) + words(2, 0, 0, 0)
    data += words(0) + text(datetime.now().strftime("%Y%m%d%H%M%S")) + display
    data += bytes.fromhex("6b8573ff 5a6699ff 7f7f7fff") + (words(0xffffffff) + bytes(85) if enhanced else words(0))
    data += words(0, 0, 1, 0, 0)
    sections = [(BANK_ID, bytes([2 if enhanced else 1]) + words(12, 0)), (0x02151984, bytes(16)),
                (0x32235947, b"\x01"), (SECONDARY_PACK_ID, bytes([3 if enhanced else 1]) + words(0, 0)),
                (0xFF052012, uuid.uuid4().bytes_le)]
    block = b"".join(words(key, len(payload)) + payload for key, payload in sections)
    data += words(len(block)) + block + bytes(80 if enhanced else 0)
    return bytes(data)


def verify(raw, *, allow_console=False):
    model = Campaign(raw)
    if (not allow_console and model.info.endian != "<") or model.info.version != 2 or model.echoes is None:
        raise WsgError("This needs a complete PC character.")
    if model.info.class_path.casefold() not in {x.casefold() for x in CLASSES}:
        raise WsgError("Studio doesn't recognise this Vault Hunter.")
    if not 1 <= model.save_slot <= 9999 or not 1 <= model.info.level <= 255:
        raise WsgError("The level or slot number in this save is damaged.")
    sections = dlc_sections(raw)
    if model.info.is_enhanced and (not sections or len(raw) < max(s.end for s in sections.values()) + 80):
        raise WsgError("The end of this Enhanced save is missing.")
    Bank(raw)
    Backpack(raw)
    return model


def recover_header(raw):
    if len(raw) < 15 or raw[:11] == HEADER:
        raise WsgError("No damage was found that Studio can repair. Try a backup if the save won't open.")
    if raw[3:7] != HEADER[3:7] or (raw[:3] != b"WSG" and raw[7:11] != b"PLYR"):
        raise WsgError("Studio can't tell what kind of save this is. Choose a backup instead.")
    repaired = HEADER + raw[11:]
    verify(repaired)
    return repaired


def hybrid_copy(body, slot):
    """Clone a raw PC character, retaining every native record and existing rank."""
    from .bl1_hunter_mod import PASSIVES
    model = verify(Path(body["source"]).read_bytes())
    if model.revision() != body.get("revision"):
        raise ValueError("The save changed. Open Hybrid Save again before creating a copy.")
    if slot == model.save_slot:
        raise ValueError("Choose a different save slot from the original character.")
    hunter = next(name for path, name in CLASSES.items() if path.lower() == model.info.class_path.lower())
    allowed = {skill for owner, ids in PASSIVES.items() if owner != hunter for skill in ids}
    picks = body.get("passives")
    if not isinstance(picks, dict) or not picks or not set(picks) <= allowed:
        raise ValueError("Choose at least one passive from a different hunter.")
    skills = list(model.skills)
    existing = {row["id"].casefold() for row in skills}
    for skill, rank in picks.items():
        if type(rank) is not int or not 1 <= rank <= 5:
            raise ValueError("Passive ranks must be whole numbers from 1 to 5.")
        if skill.casefold() in existing:
            raise ValueError("That passive is already present in this save.")
        skills.append(dict(id=skill, level=rank, xp=0, active=1))
    data = model.apply(dict(revision=model.revision(), save_slot=slot, skills=skills))
    identity = dlc_sections(data).get(0xFF052012)
    if identity and identity.end - identity.start == 16:
        data = identity.replace(data, uuid.uuid4().bytes_le, "<")
    return data


def create_copy(body):
    dest = Path(body["destination"])
    match = re.fullmatch(r"Save([0-9]{4})\.sav", dest.name, re.I)
    if not match or not int(match[1]):
        raise ValueError("Use a filename from Save0001.sav through Save9999.sav.")
    slot = int(match[1])
    if dest.exists():
        raise ValueError("That save already exists. Choose an unused slot or a different folder.")
    if body.get("action") == "recover":
        from .bl1_recovery import review
        data, report = review(body)
        model = verify(data,allow_console=True)
        if model.save_slot != slot:
            data = model.apply({"revision":model.revision(), "save_slot":slot})
    elif body.get("action") == "hybrid":
        data = hybrid_copy(body, slot)
    elif body.get("action") == "duplicate":
        model = verify(Path(body["source"]).read_bytes())
        if slot == model.save_slot:
            raise ValueError("Choose a different save slot from the original character.")
        data = model.apply({"revision": model.revision(), "save_slot": slot})
        identity = dlc_sections(data).get(0xFF052012)
        if identity and identity.end - identity.start == 16:
            data = identity.replace(data, uuid.uuid4().bytes_le, "<")
    elif body.get("action") == "create":
        data = fresh_character(body["hunter"], body["name"], slot, body.get("starter", True) is True,
                               body.get("edition","enhanced"))
    else:
        raise ValueError("Choose whether to create, duplicate or repair a character.")
    model = verify(data,allow_console=True)
    if model.save_slot != slot:
        raise ValueError("The save slot did not pass its check. The new file was not kept.")
    with dest.open("xb") as handle:
        handle.write(data)
    if dest.read_bytes() != data:
        raise OSError("The new file did not pass its check, so it was not kept.")
    return {"ok":True, "path":str(dest), "console":model.info.endian==">", "name":model.appearance[0], "slot":slot,
            "level":model.info.level, "kind":"character"}

