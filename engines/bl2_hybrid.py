"""BL2 hybrid saves. Keep mission-table positions separate from optional IDs."""
from collections import Counter
from functools import lru_cache
import hashlib
from pathlib import Path
import struct

import lzokay

from .bl2 import VIRTUAL_ITEM
from .willow_campaign import (BaseApp, Campaign, catalog, integer, mission, read_protobuf,
                              records, set_value, string, text, val, write_protobuf,
                              write_repeated_protobuf_value)
from .willow_items import _asset_names, _PART_SLOTS

FIRE = "GD_Z1_RockPaperGenocide.M_RockPaperGenocide_Fire"
ROLE = {2: [1, 2, 3, 4, 5, 6, 7, 8, 20, 21, 22, 13, 14, 15],
        3: [1, 12, 2, *range(3, 12), 13, 14]}


# Only a roster fingerprint is needed to recognize older Studio exports.
LEGACY_ROSTER = "e0e39ef0bf11573d7711874cdd8635c243be8a6ba7545fdcbfb4c3a91e793330"


def build_rewards():
    """Build editable reward records from the existing serial library, in UI order."""
    from .bl2_library import _items
    from .willow_items import part_editor

    presets = [
        ("Captain Blade's Otto Idol", "Blade relic / Juggernaut", "Juggernaut"),
        ("Bonus Package", "Bonus Package / Juggernaut", "Juggernaut"),
        ("The Sham", "Absorption shield / Impact", "Impact"),
        ("Legendary Soldier", "Soldier class mod / Juggernaut", "Juggernaut"),
        ("Ahab", "Ahab / Railgun + Infinity", None),
        ("Infinity", "Vladof pistol / Conference Call + Fibber", None),
        ("Deliverance", "Deliverance shotgun", None),
        ("Baby Maker", "Tediore SMG / Dahl parts", None),
        ("Maggie", "Maggie pistol", None),
        ("Lyuda", "Vladof sniper / Lyudmila", None),
    ]
    codes = {}
    for item in _items():
        codes.setdefault(item["gear"], item["code"])
    result = []
    for base, name, stack in presets:
        draft = part_editor(codes[base], "bl2")
        kind = 3 if stack else 2
        offset = 15 if stack else 16
        fields = {str(i):0 for i in range(offset,offset+4)}
        for slot, index in zip(ROLE[kind], (2,3,1,*range(6,17)), strict=True):
            field = draft["fields"][index]
            options = draft["catalogs"][field["catalog"]]
            path = next((o.get("path") for o in options if o["value"] == field["value"]), None)
            if path:
                fields[str(slot)] = path
        if stack:
            effect = "Accessory7_Impact_Legendary" if stack=="Impact" else "Accessory8_Juggernaut_Legendary"
            for slot in range(3,12):
                fields[str(slot)] = "GD_Shields.Accessory."+effect
        elif base=="Ahab":
            fields["6"] = "GD_Weap_SniperRifles.Barrel.SR_Barrel_Alien_RailGun"
            fields["21"] = "GD_Weap_Pistol.Barrel.Pistol_Barrel_Vladof_Infinity"
        elif base=="Infinity":
            fields["6"] = "GD_Weap_Shotgun.Barrel.SG_Barrel_Hyperion_ConferenceCall"
            fields["21"] = "GD_Weap_Pistol.Barrel.Fibber.Pistol_Barrel_Bandit_Fibber_1"
        elif base=="Baby Maker":
            fields["1"] = "GD_Weap_SMG.A_Weapons.SMG_Dahl"
        result.append(dict(name=name,kind=kind,fields=fields))
    return result


@lru_cache(maxsize=1)
def template():
    tracked = "GD_Z1_Surgery.M_PerformSurgery"
    missions = []
    for asset, (_, count, dlc, pack, _) in catalog("bl2")["missions"].items():
        if dlc:
            continue
        if asset == FIRE:
            status, progress = 3, [1,1]
        elif asset == tracked:
            status, progress = 1, [0]*count
        elif asset.startswith(FIRE.rsplit("_",1)[0]+"_"):
            status, progress = 0, [0]*count
        else:
            status, progress = 4, [1]*count
        missions.append((asset,status,dlc,pack,progress,int(status!=0),[],int(status!=0)))
    return dict(stage=999999999, region_stage=9999999, tracked=tracked,
                missions=missions, gear=build_rewards())


@lru_cache(maxsize=1)
def assets():
    return {group: set(table.values()) for group, table in _asset_names("bl2").items()}


def expansion(player):
    matches = []
    for index, row in enumerate(records(player, 53)):
        if val(row, 1) == VIRTUAL_ITEM and (-val(row, 2) & 255) == 2:
            matches.append((index, row))
    if len(matches) > 1:
        raise ValueError("The playthroughs in this save don't match each other.")
    return matches[0] if matches else (None, {})


def counters(player):
    _, row = expansion(player)
    return (val(player, 7) + (val(row, 4) & 255),
            val(player, 49) + ((-val(row, 2) >> 8) & 0x7fffff))


def set_counters(player, completed, active):
    # Gibbed SaveExpansion type 2 stores deltas beyond the legacy fields.
    index, row = expansion(player)
    if active > completed:
        raise ValueError("Unlock this playthrough before selecting it.")
    if completed > 1:
        if not row:
            row = {1:[[2, VIRTUAL_ITEM]], 3:[[0, 0]]}
        set_value(row, 2, (1 << 64) - (2 + (max(0, active-1) << 8)))
        set_value(row, 4, completed-1)
        entry = [2, write_protobuf(row)]
        if index is None:
            player.setdefault(53, []).append(entry)
        else:
            player[53][index] = entry
    elif index is not None:
        del player[53][index]
        if not player[53]:
            del player[53]
    set_value(player, 7, min(1, completed))
    set_value(player, 49, min(1, active))


def boost_table(tables=()):
    ref = template()
    table = {2:[[2, string(ref["tracked"])]], 3:[]}
    for name, status, dlc, pack, progress, objective, sub, heard in ref["missions"]:
        if name not in catalog("bl2")["missions"]:
            raise ValueError("A mission could not be found: "+name)
        row = {1:[[2, string(name)]]}
        for key, value in ((2,status),(3,dlc),(4,pack),(6,objective),(8,0),(10,heard),(11,ref["stage"])):
            set_value(row, key, value)
        if progress is not None:
            set_value(row, 5, write_repeated_protobuf_value(progress, 0), 2)
        if sub:
            set_value(row, 7, write_repeated_protobuf_value(sub, 0), 2)
        table[3].append([2, write_protobuf(row)])
    # Retain native DLC progression and unknown mission fields from the latest
    # applicable run. Do not copy pending rewards or add unowned DLC missions.
    base = {r[0] for r in ref["missions"]}
    extras = {}
    for source in tables[:3]:
        for row in records(source,3):
            name = text(row,1)
            if val(row,3) and name and name not in base:
                set_value(row,11,ref["stage"])
                extras[name] = [2,write_protobuf(row)]
    table[3].extend(extras.values())
    return table


def ensure_base_tables(model):
    """Copy the latest playthrough forward until Normal, TVHM, and UVHM tables exist."""
    if not model.player.get(18):
        raise ValueError("This save has no missions for that playthrough.")
    while len(model.player[18]) < 3:
        wire, payload = model.player[18][-1]
        model.player[18].append([wire, payload])
    model.tables = records(model.player, 18)


def local_run(path, model):
    """Import only mission and region data from a recognized local fourth run."""
    source = Path(path)
    if not source.is_file() or source.stat().st_size > 32*1024*1024:
        raise ValueError("Choose a Borderlands 2 character file.")
    try:
        donor = Campaign(source.read_bytes(), "bl2", None)
        table, index, fire = recognized_boost(donor)
        if val(fire,11) != template()["stage"]:
            raise ValueError("This fourth run uses a different mission level.")
        ready = next(r for r in records(boost_table(),3) if text(r,1)==FIRE)
        rows = records(table,3)
        rows[index] = ready
        result = {3:[[2,write_protobuf(r)] for r in rows]}
        if 2 in table:
            result[2] = table[2]
        regions = [(text(r,1),val(r,3),val(r,4)) for r in records(donor.player,29)
                   if val(r,5)==3 and text(r,1)]
        return result, regions
    finally:
        # Restore the destination wrapper context after reading another platform.
        BaseApp.unwrap_player_data(model.raw_bl2)


def prepare_boost(model, donor_path=None):
    player = model.player
    ref = template()
    if len(model.tables) > 3:
        raise ValueError("This save already has an extra playthrough. It was left alone.")
    completed, active = counters(player)
    if completed > 2 or active > 2:
        raise ValueError("This save already has extra playthrough progress. It was left alone.")
    ensure_base_tables(model)
    run, donor_regions = local_run(donor_path,model) if donor_path else (boost_table(model.tables),[])
    player[18].append([2, write_protobuf(run)])
    set_counters(player, 3, 2)
    # Preserve all original region rows outside index 3. For existing index-3
    # entries patch only the stage, and add missing reference regions.
    regions = player.setdefault(29, [])
    seen = Counter()
    for i, region in enumerate(records(player, 29)):
        if val(region, 5) == 3:
            key = (text(region, 1), val(region, 3), val(region, 4))
            seen[key] += 1
            set_value(region, 2, ref["region_stage"])
            regions[i] = [2, write_protobuf(region)]
    # Populate the extra run from the character's own region identifiers.
    available = {(text(r,1),val(r,3),val(r,4)) for r in records(player,29)
                 if val(r,5)<3 and text(r,1)}
    for name, dlc, pack in donor_regions or sorted(available):
        if seen[name,dlc,pack]:
            seen[name,dlc,pack] -= 1
            continue
        region = {1:[[2,string(name)]], 2:[[0,ref["region_stage"]]], 3:[[0,dlc]], 4:[[0,pack]], 5:[[0,3]]}
        regions.append([2, write_protobuf(region)])


def recognized_boost(model):
    if len(model.tables) < 4:
        raise ValueError("This needs an extra playthrough that is already in the save.")
    table = model.tables[3]
    rows = records(table, 3)
    expected = {r[0] for r in template()["missions"]}
    names = [text(row,1) for row in rows]
    base = {text(r,1) for r in rows if not val(r,3)}
    legacy = hashlib.sha256("\n".join(sorted(names)).encode()).hexdigest()==LEGACY_ROSTER
    if not legacy and (len(names)!=len(set(names)) or base!=expected or
                       any(val(row,11)!=template()["stage"] for row in rows if not val(row,3))):
        raise ValueError("Studio doesn't recognise this extra playthrough. Use your original copy.")
    index = next(i for i,r in enumerate(rows) if text(r,1)==FIRE)
    if any(text(r,1).casefold()==FIRE.casefold() for r in records(table,4)):
        raise ValueError("This mission already has a reward waiting. Use the copy you made before turning in.")
    return table, index, rows[index]


def consumed_turn_in(model):
    table, index, row = recognized_boost(model)
    if val(row,11)!=template()["stage"] or val(row,2)!=4:
        raise ValueError("Only a completed fire mission can be reset.")
    return table,index,row


def restore_ready(model):
    table, index, row = recognized_boost(model)
    if val(row, 2) == 3:
        raise ValueError("The fire turn-in is already ready.")
    ready = next(r for r in records(boost_table(),3) if text(r,1)==FIRE)
    for field in (2,5,6,8,10,11):
        row[field] = ready[field]
    table[3][index] = [2,write_protobuf(row)]
    model.player[18][3] = [2,write_protobuf(table)]


def rearm(model):
    consumed_turn_in(model)
    restore_ready(model)


def slot_names(kind):
    return dict(zip(ROLE[kind], ("Balance","Manufacturer","Type",*_PART_SLOTS[int(kind==2)])))


def reward(plan):
    ref = template()["gear"]
    recipe = ref[integer(plan["recipe"], 0, len(ref)-1)]
    kind = recipe["kind"]
    fields = {int(k):v for k,v in recipe["fields"].items()}
    for key, path in plan.get("parts", {}).items():
        slot = int(key)
        if slot not in ROLE[kind]:
            raise ValueError("That reward part is not valid.")
        if not path and slot in ROLE[kind][3:]:
            fields.pop(slot, None)
        else:
            fields[slot] = path
    for index, slot in enumerate(ROLE[kind]):
        if slot not in fields and index >= 3:
            continue
        groups = (("BalanceDefs",), ("Manufacturers",),
                  ("WeaponTypes" if kind==2 else "ItemTypes",), ("WeaponParts","ItemParts"))[min(index,3)]
        if not any(fields.get(slot) in assets()[group] for group in groups):
            raise ValueError("Studio doesn't recognise this Borderlands 2 part: "+slot_names(kind)[slot])
    fields[17 if kind==2 else 16] = integer(plan["grade"], 0, 90)
    return kind, {k:[[2,string(v)]] if isinstance(v,str) else [[0,v]] for k,v in fields.items()}


def eligible(table):
    pending = {text(r,1).casefold() for r in records(table,4)}
    rows = records(table,3)
    names = Counter(text(r,1).casefold() for r in rows)
    return [text(r,1) for r in rows if val(r,2)==4 and not val(r,8) and not val(r,3)
            and text(r,1).casefold() not in pending and names[text(r,1).casefold()]==1
            and text(r,1) in catalog("bl2")["missions"]]


def save_platform(raw: bytes) -> str:
    """Return pc or xbox for a BL2 character save."""
    if raw[:3] == b"WSG":
        versions = {struct.unpack_from("<I", raw, 3)[0], struct.unpack_from(">I", raw, 3)[0]}
        if versions.isdisjoint({2, 0x02000000}):
            raise ValueError("Open a Borderlands 2 character save first.")
        return "xbox"
    try:
        BaseApp.unwrap_player_data(raw)
    except Exception as exc:
        raise ValueError("Open a Borderlands 2 character save first.") from exc
    return "pc"


def apply(model, plan):
    if model.game != "bl2":
        raise ValueError("Choose a Borderlands 2 character.")
    raw = model.raw_bl2
    platform = save_platform(raw)
    player = model.player
    if not text(player,1) or not model.tables:
        raise ValueError("Open a character that has missions.")
    boost = plan.get("boost") is True
    gear = plan.get("gear")
    if not boost and not gear:
        raise ValueError("Choose a boost run or a reward item.")
    if boost:
        if plan.get("rearm") is True:
            rearm(model)
        elif plan.get("restore") is True:
            restore_ready(model)
        else:
            prepare_boost(model,plan.get("run_source"))
    if gear:
        idx = integer(gear["table"],0,min(2,len(model.tables)-1))
        table = model.tables[idx]
        name = gear["mission"]
        if name not in eligible(table):
            raise ValueError("Choose a completed main-game mission with no reward waiting.")
        key, gear_row = reward(gear)
        pending = {1:[[2,string(name)]],key:[[2,write_protobuf(gear_row)]],6:[[0,0]],7:[[0,0]]}
        # Append one pending reward while retaining all existing table bytes.
        player[18][idx][1] += write_protobuf({4:[[2,write_protobuf(pending)]]})
    result = model.app.wrap_player_data(write_protobuf(player))
    if save_platform(result) != platform:
        raise ValueError("The save did not pass its check. Nothing was changed.")
    reopened = read_protobuf(BaseApp.unwrap_player_data(result))
    if reopened != player:
        raise ValueError("The save did not pass its check. Nothing was changed.")
    tables = records(reopened,18)
    if boost:
        ready = [mission(r) for r in records(tables[3],3) if text(r,1)==FIRE]
        prepared = plan.get("rearm") is not True and plan.get("restore") is not True
        if (prepared and counters(reopened)[0] != 3) or len(ready)!=1 or ready[0] != dict(asset=FIRE,status=3,objectives=[1,1],reward=False,stage=template()["stage"]):
            raise ValueError("The boosted mission did not pass its check. Nothing was changed.")
    if gear and records(tables[idx],4)[-1] != pending:
        raise ValueError("The reward item did not pass its check. Nothing was changed.")
    return result


def reward_builds(tables):
    """Expose only known, editable assets. Never import a donor mission or opaque payload."""
    found = {}
    for table in tables:
        for pending in records(table, 4):
            for kind, slots in ROLE.items():
                for row in records(pending, kind):
                    grade = val(row, 17 if kind == 2 else 16, -1)
                    parts = {str(k): text(row, k) for k in slots}
                    key = (kind, grade, *parts.values())
                    if key in found:
                        continue
                    recipe = next(i for i, r in enumerate(template()["gear"]) if r["kind"] == kind)
                    plan = dict(recipe=recipe, grade=grade, parts=parts)
                    try:
                        reward(plan)
                    except (ValueError, TypeError, KeyError):
                        continue
                    found[key] = dict(plan, name=parts["1"].split(".")[-1])
    return list(found.values())


def inspect(path):
    model = Campaign(Path(path).read_bytes(),"bl2",None)
    p = model.player
    completed, active = counters(p)
    tables = []
    for i, t in enumerate(model.tables):
        rows = records(t,3)
        tables.append(dict(index=i, stored=val(t,1,None), tracked=text(t,2), count=len(rows),
                           ready=sum(val(r,2)==3 for r in rows), pending=len(t.get(4,[])),
                           eligible=eligible(t) if i<3 else [],
                           fire=next((mission(r) for r in rows if text(r,1)==FIRE),None)))
    can_rearm = False
    can_restore = False
    try:
        consumed_turn_in(model)
        can_rearm = True
    except ValueError:
        try:
            _, _, row = recognized_boost(model)
            can_restore = val(row, 2) != 3
        except ValueError:
            pass
    return dict(ok=True, revision=model.revision, completed=completed, active=active, rearm=can_rearm,
                restore=can_restore, builds=reward_builds(model.tables),
                tables=tables, xp=val(p,3), level=val(p,2), caps={str(n):BaseApp.required_xp[n-1] for n in (50,61,72,80)},
                regions=sum(val(r,5)==3 for r in records(p,29)), gear=template()["gear"],
                slots={k:list(slot_names(k).items()) for k in ROLE}, stage=template()["stage"], regionStage=template()["region_stage"])
