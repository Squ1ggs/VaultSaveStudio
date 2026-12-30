"""Studio's character record editor for Willow 2 titles."""
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
import json
import re
import struct

from . import willow_wire as wire
from .bl3_xp import REQUIRED_XP

_POOLS = {
    "rifle": ("Combat_Rifle",280,140), "pistol": ("Repeater_Pistol",200,100),
    "launcher": ("Rocket_Launcher",12,3), "shotgun": ("Combat_Shotgun",80,20),
    "smg": ("Patrol_SMG",360,180), "sniper": ("Sniper_Rifle",48,12),
    "grenade": ("Grenade_Protean",3,1), "laser": ("Combat_Laser",500,120),
}
_CHALLENGE = struct.Struct("<HBIBI")


@lru_cache(maxsize=2)
def targets(game):
    source = Path(__file__).with_name("data") / (game+"_challenge_targets.json")
    items = {}
    for key,(asset,goal) in json.loads(source.read_text("utf8")).items():
        _,group,task = asset.rsplit(".",2)
        def pretty(text):
            return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text.replace("_"," ")).strip()
        label = pretty(task.removeprefix(group+"_").removeprefix("Challenge_"))
        items[int(key)] = SimpleNamespace(name=label,levels=(goal,),category=SimpleNamespace(name=pretty(group)))
    return items


class ContainerState(type):
    @property
    def _xbox_inner(cls):
        return wire._format.get()[0]

    @_xbox_inner.setter
    def _xbox_inner(cls,magic):
        wire._format.set((magic,"<",magic or b"WSG"))

    @property
    def item_sizes(cls):
        from .willow_items import _ITEM_SIZES
        return _ITEM_SIZES


class WillowCodec(metaclass=ContainerState):
    required_xp = list(REQUIRED_XP)
    required_xp[71] = 9520931
    unwrap_player_data = staticmethod(wire.decode_player)
    wrap_player_data = staticmethod(wire.encode_player)

    def __init__(self, game):
        self.game = "tps" if game=="tps" else "bl2"
        self.item_struct_version = 10 if self.game=="tps" else 7
        self.ammo_resources = {}
        self.black_market_ammo = {}
        for kind,(suffix,base,increment) in _POOLS.items():
            if kind=="laser" and self.game!="tps":
                continue
            self.ammo_resources[kind] = ("D_Resources.AmmoResources.Ammo_"+suffix,
                                         "D_Resourcepools.AmmoPools.Ammo_"+suffix+"_Pool")
            self.black_market_ammo[kind] = [base+i*increment for i in range(8)]
        self.ammo_resource_lookup = {v[0]:k for k,v in self.ammo_resources.items()}

    @property
    def challenges(self):
        return targets(self.game)

    @property
    def item_sizes(self):
        return type(self).item_sizes

    def unwrap_item(self,raw):
        from .willow_items import _unpack_values
        payload,key = wire.item_bytes(raw)
        kind = raw[0] >> 7
        return kind,_unpack_values(kind,payload,self.item_sizes),key

    def wrap_item(self,*,is_weapon,values,key):
        packed = wire.pack_slots(self.item_sizes[is_weapon],values)
        return wire.encode_item((is_weapon<<7)|self.item_struct_version,key,packed)

    def unwrap_challenges(self,data):
        marker,length,count = struct.unpack_from("<IIH",data)
        end = 10+count*_CHALLENGE.size
        if length!=end-8 or end>len(data):
            raise ValueError("The challenges in this save could not be read.")
        names = ("id","first_one","total_value","second_one","previous_value")
        rows = [dict(zip(names,fields)) for fields in _CHALLENGE.iter_unpack(data[10:end])]
        return dict(unknown=marker,challenges=rows,tail=data[end:])

    def wrap_challenges(self,record):
        rows = record["challenges"]
        body = b"".join(_CHALLENGE.pack(r["id"],r["first_one"],r["total_value"],
                                        r["second_one"],r["previous_value"]) for r in rows)
        return struct.pack("<IIH",record["unknown"],len(body)+2,len(rows))+body+record.get("tail",b"")

    def edit_character(self,raw,actions):
        from . import tps_progression as progress
        from .bl2_hybrid import counters, set_counters
        p = wire.read_protobuf(wire.decode_player(raw))
        log = []
        def nested(index,key,entry):
            record = wire.read_protobuf(progress.field(p,index,b""))
            record[key] = [entry]
            p[index] = [[2,wire.write_protobuf(record)]]

        if "set_level" in actions:
            level = int(actions["set_level"])
            cap = 99999
            if not 1<=level<=cap:
                raise ValueError(f"Choose a level from 1 to {cap}.")
            xp = self.required_xp[level-1] if level <= len(self.required_xp) else 2147483647
            p[2],p[3] = [[0,level]],[[0,xp]]
            log.append(f"Level {level}")
        if actions.get("set_name"):
            nested(19,1,[2,str(actions["set_name"]).encode("utf8")])
            log.append("Updated character name")
        currency = None
        for index,names in enumerate((("money",),("moonstone","eridium") if self.game=="tps" else ("eridium",))):
            number = next((int(actions["set_"+key]) for key in names if "set_"+key in actions),None)
            if number is None and any(actions.get("max_"+key) for key in names):
                number = 99999 if index else 99999999
            if number is not None:
                if not 0 <= number <= 2147483647:
                    raise ValueError("That amount must be a whole number, zero or more.")
                if currency is None:
                    currency = wire.read_repeated_protobuf_value(progress.field(p,6,b""),0)
                while len(currency)<=index:
                    currency.append(0)
                currency[index] = number
                log.append(f"{names[0]} {number}")
        if currency is not None:
            p[6] = [[2,wire.write_repeated_protobuf_value(currency,0)]]
        if actions.get("unlock_tvhm"):
            if self.game=="bl2":
                completed,active = counters(p)
                if not completed:
                    set_counters(p,1,active)
            elif not progress.field(p,7):
                p[7]=[[0,1]]
            log.append("Unlocked True Vault Hunter Mode")
        sdus = {}
        if actions.get("max_backpack"):
            sdus["backpack"]=9
        if self.game=="bl2":
            if actions.get("unlock_slots_bl2"):
                nested(13,2,[0,4])
                log.append("Unlocked weapon slots")
            if actions.get("max_bank_bl2"):
                sdus["bank"]=9
            if actions.get("max_ammo_bl2"):
                sdus.update(dict.fromkeys(self.ammo_resources,7))
        if sdus:
            log.extend(progress._set_sdus(p,{self.game+"_sdu_ranks":sdus},self.game))
        if self.game=="bl2" and (actions.get("max_ammo_bl2") or actions.get("refill_ammo_bl2")):
            if actions.get("max_ammo_bl2"):
                existing = {progress.field(wire.read_protobuf(v),1) for _,v in p.get(11,[])}
                for resource,pool in self.ammo_resources.values():
                    if resource.encode() not in existing:
                        row = {1:[[2,resource.encode()]],2:[[2,pool.encode()]]}
                        p.setdefault(11,[]).append([2,wire.write_protobuf(row)])
            progress._refill(p,self)
            log.append("Refilled ammo")
        if not log:
            return raw,log
        result = wire.encode_player(wire.write_protobuf(p))
        if wire.read_protobuf(wire.decode_player(result))!=p:
            raise ValueError("The edited character did not pass its check. Nothing was changed.")
        return result,log
