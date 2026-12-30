"""Studio Wonderlands gear index built from the vendored serial database."""
from __future__ import annotations

import json
import re
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from . import oak_items as oak


_FAMILY_RULES = (
    ("/assaultrifles/jakobs/", "BPInvPart_JAK_AR_C"),
    ("/assaultrifles/atlas/", "BPInvPart_ATL_AR_C"),
    ("/assaultrifles/childrenofthevault/", "BPInvPart_AR_COV_C"),
    ("/assaultrifles/dahl/", "BPInvPart_AR_DAL_C"),
    ("/assaultrifles/torgue/", "BPInvPart_AR_TOR_C"),
    ("/assaultrifles/vladof/", "BPInvPart_VLA_AR_C"),
    ("/pistols/jakobs/", "BPInvPart_Jakobs_Pistol_C"),
    ("/pistols/dahl/", "BPInvPart_PS_DAL_C"),
    ("/pistols/maliwan/", "BPInvPart_PS_MAL_C"),
    ("/pistols/tediore/", "BPInvPart_Tediore_Pistol_C"),
    ("/pistols/torgue/", "BPInvPart_PS_TOR_C"),
    ("/pistols/vladof/", "BPInvPart_PS_VLA_C"),
    ("/pistols/childrenofthevault/", "BPInvPart_PS_COV_C"),
    ("/pistols/atlas/", "BPInvPart_PS_ATL_C"),
    ("/shotguns/hyperion/", "BPInvPart_Hyperion_Shotgun_C"),
    ("/shotguns/jakobs/", "BPInvPart_SG_JAK_C"),
    ("/shotguns/maliwan/", "BPInvPart_SG_MAL_C"),
    ("/shotguns/tediore/", "BPInvPart_SG_TED_C"),
    ("/shotguns/torgue/", "BPInvPart_SG_Torgue_C"),
    ("/smgs/dahl/", "BPInvPart_Dahl_SMG_C"),
    ("/smgs/hyperion/", "BPInvPart_SM_Hyperion_C"),
    ("/smgs/maliwan/", "BPInvPart_Maliwan_SMG_C"),
    ("/smgs/tediore/", "BPInvPart_SM_TED_C"),
    ("/sniperrifles/dahl/", "BPInvPart_SR_DAL_C"),
    ("/sniperrifles/hyperion/", "BPInvPart_SR_HYP_C"),
    ("/sniperrifles/jakobs/", "BPInvPart_SR_JAK_C"),
    ("/sniperrifles/maliwan/", "BPInvPart_MAL_SR_C"),
    ("/sniperrifles/vladof/", "BPInvPart_VLA_SR_C"),
    ("/heavyweapons/atl/", "BPInvPart_ATL_HW_C"),
    ("/heavyweapons/atlas/", "BPInvPart_ATL_HW_C"),
    ("/heavyweapons/torgue/", "BPInvPart_HW_TOR_C"),
    ("/heavyweapons/vladof/", "BPInvPart_HW_VLA_C"),
    ("/heavyweapons/childrenofthevault/", "BPInvPart_HW_COV_C"),
    ("/shields/", "BPInvPart_Shield_C"),
    ("/spellmods/", "BPInvPart_SpellMod_C"),
    ("/pauldrons/", "BPInvPart_Pauldron_C"),
    ("/amulets/", "BPInvPart_Amulet_C"),
    ("/rings/", "BPInvPart_Ring_C"),
    ("/melee/daggers/", "BPInvPart_Melee_Dagger_C"),
    ("/melee/axes/", "BPInvPart_Melee_Axe_C"),
    ("/melee/blunts/", "BPInvPart_Melee_Blunt_C"),
    ("/melee/swords_2h/", "BPInvPart_Melee_Sword_2H_C"),
    ("/melee/", "BPInvPart_Melee_Sword_C"),
)
_LEAF_RULES = (
    ("m_dagger", "BPInvPart_Melee_Dagger_C"),
    ("sg_hyp", "BPInvPart_Hyperion_Shotgun_C"),
    ("sg_jak", "BPInvPart_SG_JAK_C"),
    ("sg_mal", "BPInvPart_SG_MAL_C"),
    ("sg_ted", "BPInvPart_SG_TED_C"),
    ("sg_torgue", "BPInvPart_SG_Torgue_C"),
    ("sg_tor", "BPInvPart_SG_Torgue_C"),
    ("ps_jak", "BPInvPart_Jakobs_Pistol_C"),
    ("ps_tediore", "BPInvPart_Tediore_Pistol_C"),
    ("ps_ted", "BPInvPart_Tediore_Pistol_C"),
    ("dal_ps", "BPInvPart_PS_DAL_C"),
    ("ps_dal", "BPInvPart_PS_DAL_C"),
    ("ps_mal", "BPInvPart_PS_MAL_C"),
    ("ps_tor", "BPInvPart_PS_TOR_C"),
    ("ps_vla", "BPInvPart_PS_VLA_C"),
    ("ps_atl", "BPInvPart_PS_ATL_C"),
    ("ps_cov", "BPInvPart_PS_COV_C"),
    ("dal_ar", "BPInvPart_AR_DAL_C"),
    ("ar_dal", "BPInvPart_AR_DAL_C"),
    ("ar_tor", "BPInvPart_AR_TOR_C"),
    ("ar_cov", "BPInvPart_AR_COV_C"),
    ("ar_jak", "BPInvPart_JAK_AR_C"),
    ("jak_ar", "BPInvPart_JAK_AR_C"),
    ("atl_ar", "BPInvPart_ATL_AR_C"),
    ("ar_vla", "BPInvPart_VLA_AR_C"),
    ("vla_ar", "BPInvPart_VLA_AR_C"),
    ("sm_dal", "BPInvPart_Dahl_SMG_C"),
    ("dal_smg", "BPInvPart_Dahl_SMG_C"),
    ("sm_hyp", "BPInvPart_SM_Hyperion_C"),
    ("sm_ted", "BPInvPart_SM_TED_C"),
    ("sm_mal", "BPInvPart_Maliwan_SMG_C"),
    ("sr_dal", "BPInvPart_SR_DAL_C"),
    ("sr_hyp", "BPInvPart_SR_HYP_C"),
    ("sr_jak", "BPInvPart_SR_JAK_C"),
    ("sr_mal", "BPInvPart_MAL_SR_C"),
    ("mal_sr", "BPInvPart_MAL_SR_C"),
    ("sr_vla", "BPInvPart_VLA_SR_C"),
    ("vla_sr", "BPInvPart_VLA_SR_C"),
    ("hw_cov", "BPInvPart_HW_COV_C"),
    ("hw_tor", "BPInvPart_HW_TOR_C"),
    ("hw_vla", "BPInvPart_HW_VLA_C"),
    ("hw_atl", "BPInvPart_ATL_HW_C"),
    ("atl_hw", "BPInvPart_ATL_HW_C"),
    ("shield", "BPInvPart_Shield_C"),
)
_FRAME_NAMES = {
    "rowanscall": "Rowan's Call",
    "lucianscall": "Lucian's Call",
    "rubyswrath": "Ruby's Wrath",
    "melscompanion": "Mel's Companion",
    "malaksbane": "Malak's Bane",
    "theboringgun": "The Boring Gun",
    "thelob": "The Lob",
    "thebutcher": "The Butcher",
    "thewave": "The Wave",
    "hunterhunted": "Hunter's Hunted",
    "bigboomblaster": "Big Boom Blaster",
    "whiskeytangofoxtrot": "Whiskey Tango Foxtrot",
    "frontloader": "Front Loader",
    "roughrider": "Rough Rider",
    "slidekick": "Slide Kick",
    "stopgap": "Stop Gap",
    "novaburner": "Nova Burner",
    "blackhole": "Black Hole",
    "recharcher": "Re-Charger",
    "recharger": "Re-Charger",
    "thunderballfist": "Thunderball Fists",
    "thunderballfists": "Thunderball Fists",
    "conferencecall": "Conference Call",
    "babymaker": "Baby Maker",
    "lead sprinkler": "Lead Sprinkler",
    "leadsprinkler": "Lead Sprinkler",
    "sleepinggiant": "Sleeping Giant",
    "notaaflamethrower": "Not A Flamethrower",
    "stabbymcstabsalot": "Stabby McStabsalot",
    "warpedparadigm": "Warped Paradigm",
    "screamofpain": "Scream of Pain",
    "tedmagiccryo": "Ted Magic Cryo",
    "tedmagicdark": "Ted Magic Dark",
    "tedmagicfire": "Ted Magic Fire",
    "tedmagicshock": "Ted Magic Shock",
    "curseofmalice": "Curse of Malice",
    "icefloe": "Ice Floe",
    "spellmagicmissile": "Magic Missile",
    "bladesinger": "Bladesinger",
    "minehail": "Mine Hail",
    "vamp": "Vamp",
}
_SKIP_FRAME = (
    "/_ai/", "/ai/", "donotuse", "balance_m_axe_test", "balance_m_blunt_test",
    "balance_m_sword2h_test", "fishingpole", "intromission", "introgun",
    "healthpickup", "pickup", "pills_downer", "pills_upper", "plot5",
    "ai_useonly", "_forai", "npc_weapons", "hydra", "_test", "testdefsonly",
    "testbengonly", "/automation/", "powercharge", "healthcharge",
    "fortifycharge", "shieldbooster", "simpletest",
)
_DRAFT_SLOTS = {
    "barrel", "material", "body", "stock", "grip", "sight", "aug", "ability",
    "unique", "element", "handle", "blade", "hilt", "head", "spell",
}


def infer_family(balance: str) -> str:
    low = str(balance or "").casefold()
    if "dagger" in low:
        return "BPInvPart_Melee_Dagger_C"
    for needle, family in _FAMILY_RULES:
        if needle in low:
            return family
    leaf = low.rsplit(".", 1)[-1]
    for needle, family in _LEAF_RULES:
        if needle in leaf:
            return family
    return ""


def _family_for(library, balance: str, db: dict) -> str:
    if "dagger" in str(balance or "").casefold() and "BPInvPart_Melee_Dagger_C" in db:
        return "BPInvPart_Melee_Dagger_C"
    family = library.invkey_db.get(balance) or infer_family(balance)
    return family if family in db else ""


def ensure_invkeys(library=None) -> None:
    """Fill missing Wonderlands balance-to-family keys from the asset path."""
    library = library or oak._dw("ttwl")
    if getattr(library, "_studio_invkeys_ready", False):
        return
    library.serial_db.get_part("InventoryBalanceData", 1)
    library.invkey_db._initialize()
    db = library.serial_db.db
    for balance in db["InventoryBalanceData"]["assets"]:
        family = infer_family(balance)
        if "dagger" in str(balance).casefold() and "BPInvPart_Melee_Dagger_C" in db:
            family = "BPInvPart_Melee_Dagger_C"
        if not family or family not in db:
            continue
        current = library.invkey_db.get(balance)
        if current and not ("dagger" in str(balance).casefold() and current != family):
            continue
        library.invkey_db.mapping[str(balance).lower()] = family
    library._studio_invkeys_ready = True


def _pretty_token(text: str) -> str:
    key = re.sub(r"[^a-z0-9]", "", str(text).casefold())
    if key in _FRAME_NAMES:
        return _FRAME_NAMES[key]
    spaced = re.sub(r"([a-z])([A-Z])", r"\1 \2", str(text).replace("_", " ").replace("-", " "))
    spaced = re.sub(r"\s+", " ", spaced).strip()
    return spaced[:1].upper() + spaced[1:] if spaced else str(text)


def frame_name(balance: str) -> str:
    parts = [part for part in str(balance).split("/") if part]
    skip = {"balance", "oakweapons", "legendary", "unique", "uniques", "design", "shared"}
    chosen = ""
    for index, part in enumerate(parts):
        if part.casefold().strip("_") not in {"unique", "uniques"}:
            continue
        for candidate in parts[index + 1:]:
            low = candidate.casefold().strip("_")
            if (
                low in skip
                or low.endswith(".balance")
                or candidate.casefold() == "balance"
                or candidate.casefold().startswith("balance")
            ):
                continue
            chosen = candidate
            break
        if chosen:
            break
    if not chosen:
        for index, part in enumerate(parts):
            if part.casefold() == "balance" and index:
                chosen = parts[index - 1]
                break
    if chosen and "." in chosen:
        chosen = chosen.rsplit(".", 1)[-1]
    if not chosen or chosen.casefold().strip("_") in skip:
        chosen = balance.rsplit(".", 1)[-1]
    chosen = re.sub(r"^(Balance|InvBalD?|InvBal)_", "", chosen, flags=re.I)
    return _pretty_token(chosen)


def catalog_name(balance: str, stored: str | None) -> str:
    """Prefer a path title when the stored English name is unfinished or the wrong unique."""
    low = str(balance or "").casefold()
    text = str(stored or "").strip()
    if "bladesinger" in low:
        return "Bladesinger"
    if "minehail" in low:
        return "Mine Hail"
    if "/vamp/" in low or "legendary_vamp" in low:
        return "Vamp"
    if text and "unfinished" not in text.casefold():
        return text
    return frame_name(balance)


def skip_frame(balance: str) -> bool:
    low = str(balance or "").casefold()
    return any(token in low for token in _SKIP_FRAME)


def _draft(balance: str, family: str, assets: list[str]) -> list[int]:
    """Suggest catalog parts by an exact unique asset folder or name token."""
    identity = balance.rsplit(".", 1)[-1].casefold()
    folder = re.search(r"/_uniques?/([^/]+)/", balance, re.I)
    key = folder[1].casefold() if folder else identity.split("_")[-1]
    if len(key) < 4 or key in {"common", "uncommon", "rare", "veryrare", "legendary", "unique", "elemental"}:
        return []
    candidates: dict[str, list[int]] = {}
    hits = []
    for index, path in enumerate(assets, 1):
        title = path.rsplit(".", 1)[-1].casefold()
        if key not in title.split("_") and "/" + key + "/" not in path.casefold() and key not in path.casefold():
            continue
        hits.append(index)
        slot = next((token for token in title.split("_") if token in _DRAFT_SLOTS), None)
        if slot:
            candidates.setdefault(slot, []).append(index)
    chosen = [ids[0] for ids in candidates.values() if len(ids) == 1]
    return chosen or hits[:1]


def _pick_inventory(family: str, assets: list[str]) -> int:
    token = family.removeprefix("BPInvPart_").removesuffix("_C")
    for index, path in enumerate(assets, 1):
        if token and token in path:
            return index
        head = token.split("_")[0]
        if head and len(head) >= 3 and head in path:
            return index
    return 1


def _pick_manufacturer(family: str, assets: list[str]) -> int:
    checks = (
        ("Ring", "Ring"),
        ("Amulet", "Amulet"),
        ("Dagger", "Dagger"),
        ("Sword", "Sword"),
        ("Axe", "Axe"),
        ("MAL", "Maliwan"),
        ("DAL", "Dahl"),
        ("COV", "CoV"),
        ("JAK", "Jakobs"),
        ("VLA", "Vladof"),
        ("TED", "Tediore"),
        ("TOR", "Torgue"),
        ("HYP", "Hyperion"),
        ("ANS", "Anshin"),
    )
    for needle, maker in checks:
        if needle.casefold() in family.casefold():
            for index, path in enumerate(assets, 1):
                if maker.casefold() in path.casefold():
                    return index
    return 1


def _encode(balance: int, inventory: int, maker: int, family: str, core: list[int], generic: list[int] | None = None, level: int = 40) -> str:
    from ttwlsave.datalib import ArbitraryBits, WLSerial

    ensure_invkeys()
    db = oak._dw("ttwl").serial_db
    db.get_part("InventoryBalanceData", 1)
    version = db.max_version
    extra = list(generic or [])
    bits = ArbitraryBits()
    bits.append_value(128, 8)
    bits.append_value(version, 7)

    def put(category: str, index: int) -> None:
        width = db.get_num_bits(category, version)
        if not 0 < index < 1 << width or index > len(db.db[category]["assets"]):
            raise ValueError("The Wonderlands item list is damaged. Download Studio again.")
        bits.append_value(index, width)

    put("InventoryBalanceData", balance)
    put("InventoryData", inventory)
    put("ManufacturerData", maker)
    bits.append_value(level, 7)
    bits.append_value(len(core), 6)
    for index in core:
        put(family, index)
    bits.append_value(len(extra), 4)
    for index in extra:
        put("InventoryGenericPartData", index)
    bits.append_value(0, 8)
    bits.append_value(0, 4)
    bits.append_value(0, 8)
    bits.append_value(0, 7)
    raw = WLSerial._encrypt_serial(bits.get_data(), 5, 0)
    check = oak._parse(raw, "ttwl")
    if check.level != level or not check.can_parse_parts:
        raise ValueError("The Wonderlands item list is damaged. Download Studio again.")
    if not check.parts_parsed:
        raise ValueError("The Wonderlands item list is damaged. Download Studio again.")
    if [index for _, index in check._parts] != list(core):
        raise ValueError("The Wonderlands item list is damaged. Download Studio again.")
    if [index for _, index in check._generic_parts] != extra:
        raise ValueError("The Wonderlands item list is damaged. Download Studio again.")
    return oak.serial_to_code(raw, "WL")


def _layouts() -> tuple[int, dict[int, list]]:
    path = Path(__file__).with_name("data").joinpath("studio_ttwl_parts.json")
    if not path.is_file():
        return 0, {}
    data = json.loads(path.read_text("ascii"))
    library = oak._dw("ttwl")
    version = library.serial_db.max_version
    if version != data.get("version"):
        raise ValueError("The Wonderlands item list is out of date. Download the latest Studio.")
    grouped: dict[int, list] = defaultdict(list)
    for row in data.get("layouts") or []:
        grouped[int(row[0])].append(row)
    return version, grouped


@lru_cache(maxsize=1)
def _items() -> list[dict]:
    library = oak._dw("ttwl")
    ensure_invkeys(library)
    library.serial_db.get_part("InventoryBalanceData", 1)
    db = library.serial_db.db
    inventories = db["InventoryData"]["assets"]
    makers = db["ManufacturerData"]["assets"]
    _version, layouts = _layouts()
    results = []
    for index, balance in enumerate(db["InventoryBalanceData"]["assets"], 1):
        stored = library.name_db.get(balance)
        named = bool(stored) and "unfinished" not in str(stored).casefold()
        family = _family_for(library, balance, db)
        unnamed_unique = (not named) and ("/_unique/" in balance.casefold() or "/_uniques/" in balance.casefold())
        unnamed_frame = (not named) and not unnamed_unique
        if not family:
            continue
        if not named and skip_frame(balance):
            continue
        if not named and not unnamed_unique and not unnamed_frame:
            continue
        name = catalog_name(balance, stored)
        inventory = _pick_inventory(family, inventories)
        maker = _pick_manufacturer(family, makers)
        builds = layouts.get(index)
        draft = not builds
        if draft:
            picks = _draft(balance, family, db[family]["assets"])
            builds = [[index, inventory, maker, picks, []]]
        for number, row in enumerate(builds, 1):
            core = list(row[3] or [])
            extra = list(row[4] or []) if len(row) > 4 else []
            try:
                code = _encode(row[0], row[1], row[2], family, core, extra)
            except (ValueError, TypeError, AssertionError, IndexError, KeyError):
                continue
            maker_name = makers[row[2] - 1].rsplit(".", 1)[-1]
            category = family.removeprefix("BPInvPart_").removesuffix("_C").replace("_", " ")
            if not draft:
                variant = "Build " + str(number)
                frame = False
            elif unnamed_frame:
                variant = "Draft · review suggested parts" if core else "Frame · choose parts"
                frame = True
            elif named:
                variant = "Named catalog"
                frame = False
            else:
                variant = "Studio build · review parts"
                frame = False
            results.append({
                "name": name,
                "code": code,
                "level": 40,
                "manufacturer": maker_name,
                "type": category,
                "variant": variant,
                "frame": frame,
                "balance": balance,
            })
    return sorted(results, key=lambda row: (row["frame"], row["name"].casefold()))


def _words(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.casefold())


def search(query: str = "", offset: int = 0, item_type: str = "", rarity: str = "") -> dict:
    from .library_page import page_results
    terms = [_words(word) for word in str(query or "").split() if _words(word)]

    def matches(item: dict) -> bool:
        key = _words(" ".join(str(item.get(field) or "") for field in ("name", "manufacturer", "type", "variant", "balance")))
        return all(word in key for word in terms)

    catalog = _items()
    hits = [item for item in catalog if matches(item)]
    return page_results(hits, offset, item_type, rarity, filter_source=catalog)
