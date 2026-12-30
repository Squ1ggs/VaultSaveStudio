"""Structured list editing. All indices and collection names are derived from the opened save."""
import math
from copy import deepcopy
from . import willow_wire as wire

class Lists:
    def __init__(self):
        self.data={}
        self.handlers={}

    def register(self,key,rows,defaults,handler,tracked="",choices=()):
        self.data[key]=dict(rows=rows,defaults=defaults,tracked=tracked,choices=list(choices))
        self.handlers[key]=handler

    def change(self,op):
        key=op["list"]
        spec=self.data[key]
        rows=spec["rows"]
        index=op.get("index")
        if index is not None and (type(index)!=int or not 0<=index<len(rows)):
            raise ValueError("Select a current entry.")
        if op["action"]=="remove" and index is not None:
            if rows[index]["asset"].casefold()==spec["tracked"].casefold():
                raise ValueError("Change the tracked mission or current station in Campaign first.")
            self.handlers[key](index,None)
            del rows[index]
        elif op["action"]=="add":
            if len(rows)>=20000:raise ValueError("Collection limit reached.")
            row={}
            for name,default in spec["defaults"].items():
                raw=op["values"][name]
                if not isinstance(raw,str) or len(raw)>1024 or not raw.strip() or not raw.isprintable():
                    raise ValueError("Fill in "+name+" with a non-empty value.")
                if type(default)==bool:
                    if raw not in ("true","false"):raise ValueError("Choose true or false.")
                    row[name]=raw=="true"
                elif type(default)==str:row[name]=raw.strip()
                else:
                    v=type(default)(raw)
                    maximum=0xffffffff if name in ("active","xp","level","dlc_package_id") else 0x7fffffff
                    if not math.isfinite(v) or not 0<=v<=maximum:raise ValueError("Invalid number for "+name)
                    row[name]=v
            if any(row.get(n,0)>1 for n in ("from_dlc","uncovered")):raise ValueError("Use 0 or 1 for flags.")
            if spec["choices"] and row["asset"] not in spec["choices"]:raise ValueError("Choose a listed game asset.")
            def identity(r):return (r["asset"].casefold(),r.get("play_through_idx"))
            if any(identity(x)==identity(row) for x in rows):raise ValueError("This entry already exists. Choose a different asset or playthrough.")
            self.handlers[key](index,row)
            rows.append(row)
        else:raise ValueError("Choose Add or Remove.")
        return key

def project(engine,game,path,uid,op=None):
    lists=Lists()
    raw=path.read_bytes()
    if game=="bl1":
        from .bl1_campaign import Campaign
        model=Campaign(raw)
        doc=model.snapshot()
        def register(name,items,defaults,tracked=""):
            def mutate(i,row):
                if row is None:del items[i]
                elif name=="Travel stations":items.append(row["asset"])
                else:
                    record=deepcopy(items[i]) if i is not None else {}
                    record.update({"id" if k=="asset" else k:v for k,v in row.items()})
                    if name.startswith(("Missions","ECHO")):record.setdefault("dlc",[0,0])
                    if name.startswith("Missions"):record["objectives"]=[]
                    items.append(record)
            rows=[{"asset":r} if isinstance(r,str) else {k:r["id" if k=="asset" else k] for k in defaults} for r in items]
            lists.register(name,rows,defaults,mutate,tracked)
        register("Travel stations",doc["travel"]["stations"],dict(asset=""),doc["travel"]["station"])
        register("Skills",doc["skills"],dict(asset="",level=1,xp=0,active=0))
        register("Ammo pools",doc["ammo"],dict(asset="",pool="",remaining=0.0,rank=0))
        for i,t in enumerate(doc["missions"]):register(f"Missions · run {i+1}",t["records"],dict(asset="",status=1),t["tracked"])
        for i,t in enumerate(doc["echoes"] or []):register(f"ECHO logs · run {i+1}",t["records"],dict(asset=""))
        def save():path.write_bytes(model.apply(doc))
    elif game in ("bl2","tps","aodk"):
        from .willow_campaign import Campaign,text,val,records,mission
        m=Campaign(raw,"bl2" if game=="aodk" else game,engine._app([str(path),"-q"]))
        player=m.player
        mission_edits={}
        def register(key,num,layout=None,tracked=""):
            entries=player.get(num,[])
            def extract(entry):
                if not layout:return dict(asset=entry[1].decode("utf8"))
                record=wire.read_protobuf(entry[1])
                return dict(asset=text(record,1),**{name:val(record,field) for name,field in layout.items()})
            def mutate(i,row):
                if row is None:del entries[i]
                else:
                    value=row["asset"].encode()
                    if layout:
                        record=wire.read_protobuf(entries[i][1]) if i is not None else {}
                        record[1]=[[2,value]]
                        for name,field in layout.items():record[field]=[[0,row[name]]]
                        value=wire.write_protobuf(record)
                    entries.append([2,value])
                player[num]=entries
            lists.register(key,[extract(r) for r in entries],dict(asset="",**{k:0 for k in layout or {}}),mutate,tracked)
        if game!="tps":register("Travel stations",16,tracked=text(player,17))
        else:
            def travel(i,t):
                rows=[dict(asset=v.decode()) for _,v in t.get(7,[])]
                def mutate(index,row):
                    if row is None:del t[7][index]
                    else:t.setdefault(7,[]).append([2,row["asset"].encode()])
                    player[18][i][1]=wire.write_protobuf(t)
                lists.register(f"Travel stations · run {i+1}",rows,dict(asset=""),mutate,text(t,8))
            for i,t in enumerate(m.tables):travel(i,t)
        register("Explored areas",46)
        register("Applied customizations",35)
        register("Skills",8,dict(rank=2,grade_points=3,equipped_slot_index=4))
        register("Region stages",29,dict(stage=2,from_dlc=3,pack=4,play_through_idx=5))
        register("World discoveries",30,dict(uncovered=2))
        def missions(i,t):
            rows=[mission(r) for r in records(t,3)]
            def mutate(index,row):
                if row is None:edit={"remove":[rows[index]["asset"]]}
                else:
                    if row["status"]>255:raise ValueError("Mission status must fit one byte.")
                    edit={"updates":[dict(row,objectives=[],reward=False)]}
                m.apply_missions(i,edit)
                mission_edits[i]=edit
                player[18][i][1]=wire.write_protobuf(t)
            lists.register(f"Missions · run {i+1}",[{k:r[k] for k in ("asset","status","stage")} for r in rows],
                           dict(asset="",status=1,stage=1),mutate,text(t,2),m.catalog["missions"])
        for i,t in enumerate(m.tables):missions(i,t)
        if game=="aodk":
            for key,spec in lists.data.items():
                if key.startswith("Missions"):spec["choices"]=[k for k in spec["choices"] if "aster" in k.lower()]
        def save():engine._commit_character(path,wire.encode_player(wire.write_protobuf(player)),before=raw,mission_edits=mission_edits)
    elif game in ("bl3","ttwl"):
        from . import bl3,ttwl
        from .gvas_oak import GvasFile,is_profile_sg_type
        container=GvasFile(path)
        if is_profile_sg_type(container.sg_type):raise ValueError("Choose a character.")
        doc=(bl3 if game=="bl3" else ttwl).OakSave_pb2.Character.FromString(container.protobuf)
        def register(name,seq,asset=None,tracked="",**defaults):
            def extract(v):
                if not asset:return dict(asset=v)
                return dict(asset=getattr(v,asset),**{k:getattr(v,k) for k in defaults})
            def mutate(i,row):
                if row is None:del seq[i]
                elif asset:
                    new=seq.add()
                    if i is not None and not name.startswith("Missions"):new.CopyFrom(seq[i])
                    for k,v in row.items():setattr(new,asset if k=="asset" else k,v)
                    row.update(extract(new))
                else:seq.append(row["asset"])
            lists.register(name,[extract(v) for v in seq],dict(asset="",**defaults),mutate,tracked)
        register("Regions",doc.saved_regions,"region_path",game_stage=1,play_through_idx=0,dlc_package_id=0)
        register("ECHO logs",doc.unlocked_echo_logs,"echo_log_path",has_been_seen_in_log=False)
        register("Game stats",doc.game_stats_data,"stat_path",stat_value=0)
        register("Resource pools",doc.resource_pools,"resource_path",amount=0.0)
        register("Skills",doc.ability_data.tree_item_list,"item_asset_path",points=1,max_points=1,tree_identifier=0)
        register("Storage upgrades",doc.sdu_list,"sdu_data_path",sdu_level=1)
        if game=="bl3":register("Vehicle parts",doc.vehicle_parts_unlocked)
        if game=="bl3":register("Vehicle chassis",doc.vehicles_unlocked_data,"asset_path",just_unlocked=False)
        register("Selected customizations",doc.selected_customizations)
        for i,t in enumerate(doc.mission_playthroughs_data):
            register(f"Missions · run {i+1}",t.mission_list,"mission_class_path",t.tracked_mission_class_path,status=1,dlc_package_id=0)
        for i,t in enumerate(doc.active_travel_stations_for_playthrough):
            tracked=doc.last_active_travel_station_for_playthrough
            register(f"Travel stations · run {i+1}",t.active_travel_stations,"active_travel_station_name",tracked[i] if i<len(tracked) else "",blacklisted=False)
        def save():container.write(path,doc.SerializeToString())
    elif game=="bl4":
        doc=engine._load(path,uid)
        state=doc["state"]
        def register(name,items,asset=None):
            if not isinstance(items,list):return
            def mutate(i,row):
                if row is None:del items[i]
                elif asset:
                    record=deepcopy(items[i]) if i is not None else {"challenge_bitfield":[0]}
                    record[asset]=row["asset"]
                    items.append(record)
                else:items.append(row["asset"])
            rows=[dict(asset=v[asset] if asset else v) for v in items]
            if all(isinstance(r["asset"],str) for r in rows):lists.register(name,rows,dict(asset=""),mutate)
        register("Unique rewards",state.get("unique_rewards"))
        register("Challenge objectives",state.get("challenge_objectives"),"challenge_ident")
        def save():engine._save(path,doc,uid)
    else:raise ValueError("Unsupported character.")
    if op is not None:
        key=lists.change(op)
        save()
        return key,lists.data[key]["rows"]
    return lists.data

