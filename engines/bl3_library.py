"""Studio BL3 gear index. The standard catalog never reads an external code list."""
from collections import defaultdict,Counter
from functools import lru_cache
from pathlib import Path
import csv
import json
import re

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
    ("/shield/", "BPInvPart_Shield_C"),
    ("/grenademods/", "BPInvPart_GrenadeMod_C"),
    ("/artifacts/", "BPInvPart_Artifact_C"),
    ("/classmods/", "BPInvPart_ClassMod_C"),
)
_LEAF_RULES = (
    ("sg_hyp", "BPInvPart_Hyperion_Shotgun_C"),
    ("sg_jak", "BPInvPart_SG_JAK_C"),
    ("sg_mal", "BPInvPart_SG_MAL_C"),
    ("sg_ted", "BPInvPart_SG_TED_C"),
    ("sg_tor", "BPInvPart_SG_Torgue_C"),
    ("ps_jak", "BPInvPart_Jakobs_Pistol_C"),
    ("ps_tediore", "BPInvPart_Tediore_Pistol_C"),
    ("ps_ted", "BPInvPart_Tediore_Pistol_C"),
    ("ps_dal", "BPInvPart_PS_DAL_C"),
    ("ps_mal", "BPInvPart_PS_MAL_C"),
    ("ps_tor", "BPInvPart_PS_TOR_C"),
    ("ps_vla", "BPInvPart_PS_VLA_C"),
    ("ps_atl", "BPInvPart_PS_ATL_C"),
    ("ps_cov", "BPInvPart_PS_COV_C"),
    ("ar_dal", "BPInvPart_AR_DAL_C"),
    ("ar_tor", "BPInvPart_AR_TOR_C"),
    ("ar_cov", "BPInvPart_AR_COV_C"),
    ("ar_jak", "BPInvPart_JAK_AR_C"),
    ("jak_ar", "BPInvPart_JAK_AR_C"),
    ("ar_vla", "BPInvPart_VLA_AR_C"),
    ("vla_ar", "BPInvPart_VLA_AR_C"),
    ("atl_ar", "BPInvPart_ATL_AR_C"),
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
    ("hw_atl", "BPInvPart_HW_ATL_C"),
    ("atl_hw", "BPInvPart_ATL_HW_C"),
    ("gm_", "BPInvPart_GrenadeMod_C"),
    ("shield", "BPInvPart_Shield_C"),
)
_SKIP_UNIQUE = (
    "/_ai/", "donotuse", "pickup", "echolog", "health", "lootogram",
    "echo theme", "echotheme", "pills_downer", "pills_upper", "ai_useonly",
)


def infer_family(balance: str) -> str:
    low = str(balance or "").casefold()
    for needle, family in _FAMILY_RULES:
        if needle in low:
            return family
    leaf = low.rsplit(".", 1)[-1]
    for needle, family in _LEAF_RULES:
        if needle in leaf:
            return family
    if "ninevolt" in low:
        return "BPInvPart_Dahl_SMG_C"
    if "launcher" in leaf:
        return "BPInvPart_HW_VLA_C"
    return ""


def ensure_invkeys(library) -> None:
    """Fill missing BL3 balance-to-family keys from the asset path or leaf."""
    if getattr(library, "_studio_invkeys_ready", False):
        return
    library.serial_db.get_part("InventoryBalanceData", 1)
    library.invkey_db._initialize()
    db = library.serial_db.db
    for balance in db["InventoryBalanceData"]["assets"]:
        if library.invkey_db.get(balance):
            continue
        family = infer_family(balance)
        if family and family in db:
            library.invkey_db.mapping[str(balance).lower()] = family
    library._studio_invkeys_ready = True


def skip_unique(balance: str) -> bool:
    low = str(balance or "").casefold()
    return any(token in low for token in _SKIP_UNIQUE)


def unique_name(balance: str, taken: set[str]) -> str:
    parts = [part for part in str(balance).split("/") if part]
    chosen = ""
    for index, part in enumerate(parts):
        if part.casefold().strip("_") not in {"unique", "uniques"}:
            continue
        for candidate in parts[index + 1:]:
            low = candidate.casefold()
            if low in {"balance", "design", "shared", "_design", "_shared"} or candidate.casefold().startswith("balance"):
                continue
            chosen = candidate
            break
        if chosen:
            break
    if not chosen:
        chosen = balance.rsplit(".", 1)[-1]
        chosen = re.sub(r"^(Balance|InvBalD?|InvBal)_", "", chosen, flags=re.I)
    pretty = re.sub(r"([a-z])([A-Z])", r"\1 \2", chosen.replace("_", " ").replace("-", " "))
    pretty = re.sub(r"\s+", " ", pretty).strip()
    pretty = pretty[:1].upper() + pretty[1:] if pretty else chosen
    leaf = re.sub(r"^(Balance|InvBalD?|InvBal)_", "", balance.rsplit(".", 1)[-1], flags=re.I)
    leaf = re.sub(r"([a-z])([A-Z])", r"\1 \2", leaf.replace("_", " ")).strip()
    if pretty.casefold() in taken:
        hint = next((part for part in parts if part.casefold().startswith("ixora") or part.casefold() in {"hibiscus", "geranium", "dandelion", "daffodil", "enemies"}), "")
        pretty = f"{pretty} · {hint or leaf}"
    if pretty.casefold() in taken:
        base = pretty
        number = 2
        while pretty.casefold() in taken:
            pretty = f"{base} · {number}"
            number += 1
    return pretty


def _pick_inventory(family: str, assets: list[str]) -> int:
    token = family.removeprefix("BPInvPart_").removesuffix("_C")
    for index, path in enumerate(assets, 1):
        if token and token.casefold() in path.casefold():
            return index
        head = token.split("_")[0]
        if head and len(head) >= 3 and head.casefold() in path.casefold():
            return index
    return 1


def _pick_manufacturer(family: str, assets: list[str], balance: str = "") -> int:
    checks = (
        ("MAL", "Maliwan"), ("DAL", "Dahl"), ("COV", "CoV"), ("JAK", "Jakobs"),
        ("VLA", "Vladof"), ("TED", "Tediore"), ("TOR", "Torgue"), ("HYP", "Hyperion"),
        ("ATL", "Atlas"), ("Jakobs", "Jakobs"), ("Tediore", "Tediore"),
        ("Hyperion", "Hyperion"), ("Maliwan", "Maliwan"), ("Dahl", "Dahl"),
        ("Vladof", "Vladof"), ("Torgue", "Torgue"), ("Atlas", "Atlas"),
    )
    blob = f"{family} {balance}"
    for needle, maker in checks:
        if needle.casefold() in blob.casefold():
            for index, path in enumerate(assets, 1):
                if maker.casefold() in path.casefold():
                    return index
    return 1


def _encode(row, version, family):
    from bl3save.datalib import ArbitraryBits
    db = oak._dw().serial_db
    balance, inventory, maker, core, extra = row
    bits = ArbitraryBits()
    bits.append_value(128,8)
    bits.append_value(version,7)
    def put(category,index):
        width=db.get_num_bits(category,version)
        if not 0 < index < 1<<width or index>len(db.db[category]["assets"]):
            raise ValueError("The item catalog has a part that could not be found.")
        bits.append_value(index,width)
    put("InventoryBalanceData",balance)
    put("InventoryData",inventory)
    put("ManufacturerData",maker)
    bits.append_value(72,7)
    for ids,width,category in ((core,6,family),(extra,4,"InventoryGenericPartData")):
        bits.append_value(len(ids),width)
        for index in ids:
            put(category,index)
    bits.append_value(0,20)  # no opaque extra data, customizations or rerolls
    raw=oak._serial_cls("bl3")._encrypt_serial(bits.get_data(),4,0)
    check=oak._parse(raw,"bl3")
    if (check.level!=72 or not check.parts_parsed or
        [i for _,i in check._parts]!=core or [i for _,i in check._generic_parts]!=extra or
        [check._balance_idx,check._invdata_idx,check._manufacturer_idx]!=list(row[:3])):
        raise ValueError("A catalog item did not pass its check.")
    return oak.serial_to_code(raw,"BL3")


def _draft(balance, family, assets):
    """Suggest catalog parts by an exact unique asset folder or name token."""
    identity=balance.rsplit(".",1)[-1].casefold()
    folder=re.search(r"/_unique/([^/]+)/",balance,re.I)
    key=folder[1].casefold() if folder else identity.split("_")[-1]
    if len(key)<4 or key in {"common","uncommon","rare","veryrare","legendary","unique","elemental"}:
        return []
    candidates={}
    for i,path in enumerate(assets,1):
        title=path.rsplit(".",1)[-1].casefold()
        if key not in title.split("_") and "/"+key+"/" not in path.casefold():
            continue
        # Include only a unique candidate per role. Never take a random competing part.
        tokens=title.split("_")
        slot=next((t for t in tokens if t in {"barrel","material","body","stock","grip","sight","aug","ability","unique","element"}),None)
        if slot:
            candidates.setdefault(slot,[]).append(i)
    return [ids[0] for ids in candidates.values() if len(ids)==1]


@lru_cache(maxsize=1)
def _studio():
    data=json.loads(Path(__file__).with_name("data").joinpath("studio_bl3_parts.json").read_text("ascii"))
    library=oak._dw()
    version=library.serial_db.max_version
    if version!=data["version"]:
        raise ValueError("The item catalog is out of date.")
    db=library.serial_db.db
    balances=db["InventoryBalanceData"]["assets"]
    layouts=defaultdict(list)
    families=defaultdict(Counter)
    for row in data["layouts"]:
        index,inv,maker=row[:3]
        family=library.invkey_db.get(balances[index-1])
        families[family][inv,maker]+=1
        layouts[index].append(row)
    def index_of(category,name):
        return next(i for i,p in enumerate(db[category]["assets"],1) if p.endswith("."+name))
    families["BPInvPart_HW_COV_C"][index_of("InventoryData","WT_HW_COV"),index_of("ManufacturerData","CoV")]+=1
    results=[]
    taken={str(library.name_db.get(balance) or "").casefold() for balance in balances if library.name_db.get(balance)}
    inventories=db["InventoryData"]["assets"]
    makers=db["ManufacturerData"]["assets"]
    for index,balance in enumerate(balances,1):
        name=library.name_db.get(balance)
        family=library.invkey_db.get(balance) or infer_family(balance)
        if not name and "/SkagLady/" in balance:
            name="Skag Lady · COV heavy shock"
        unnamed_unique = (not name) and ("/_unique/" in balance.casefold() or "/_uniques/" in balance.casefold())
        # Include identifiable unique balance records that have no player-facing
        # name or saved layout. These are references from the local serial DB,
        # not proof of unreleased loot or of in-game equipability.
        asset_only = unnamed_unique and not layouts.get(index) and not skip_unique(balance)
        if not name and not layouts.get(index) and not asset_only:
            continue
        if unnamed_unique and skip_unique(balance) and not name:
            continue
        if family not in db:
            continue
        if family not in families and not asset_only:
            continue
        if not name:
            name=unique_name(balance, taken)
            taken.add(name.casefold())
        builds=layouts.get(index)
        draft=not builds
        if draft:
            if family in families and families[family]:
                (inv,maker),_=families[family].most_common(1)[0]
            else:
                inv=_pick_inventory(family, inventories)
                maker=_pick_manufacturer(family, makers, balance)
            if asset_only:
                maker=_pick_manufacturer(family, makers, balance) or maker
            picks=_draft(balance,family,db[family]["assets"])
            builds=[[index,inv,maker,picks,[]]]
        for number,row in enumerate(builds,1):
            maker=db["ManufacturerData"]["assets"][row[2]-1].rsplit(".",1)[-1]
            category=family.removeprefix("BPInvPart_").removesuffix("_C").replace("_"," ")
            label=("Build "+str(number)) if not draft else ("Draft · review suggested parts" if row[3] else "Frame · choose parts")
            addable = False
            if asset_only:
                label="May be an enemy-only or mission-only item"
                addable = True
            try:
                code=_encode(row,version,family)
            except (ValueError, TypeError, AssertionError, IndexError, KeyError):
                continue
            results.append(dict(name=name,code=code,level=72,
                manufacturer=maker,type=category,variant=label,frame=draft and not addable,balance=balance))
    return sorted(results,key=lambda x:(x["frame"],x["name"].casefold()))


def _custom_path():
    from config import ROOT
    return ROOT/"StarterLibraryUser"/"bl3-custom.csv"


@lru_cache(maxsize=1)
def _custom(path,stamp):
    if not stamp:
        return []
    rows=[]
    with path.open(encoding="utf-8-sig",newline="") as stream:
        for item in csv.DictReader(stream):
            code=(item.get("code") or item.get("Item - Code") or "").strip()
            name=(item.get("name") or item.get("Item - Name") or "").strip()
            if not code or not name:
                continue
            try:
                raw=oak.validated_code(code,"bl3")
                ser=oak._parse(raw,"bl3")
                if ser.level:
                    rows.append(dict(name=name,level=ser.level,code=oak.serial_to_code(raw,"BL3"),
                                     variant="Local import",balance=ser._balance))
            except (ValueError,TypeError,AssertionError,IndexError,KeyError):
                continue
    return rows


def _items():
    path=_custom_path()
    try:
        local=_custom(path,path.stat().st_mtime_ns)
    except (OSError,UnicodeError,csv.Error):
        local=[]
    return local+_studio()


def _words(text):
    return re.sub(r"[^a-z0-9]","",text.casefold())


def search(query="",offset=0,item_type="",rarity=""):
    from .library_page import page_results
    terms=[_words(word) for word in query.split()]
    def matches(item):
        key=_words(" ".join(str(item.get(field) or "") for field in ("name","manufacturer","type","variant","balance")))
        return all(word in key for word in terms)
    catalog=_items()
    hits=[item for item in catalog if matches(item)]
    hits.sort(key=lambda r:_words(r["name"])!=_words(query))
    return page_results(hits, offset, item_type, rarity, filter_source=catalog)
