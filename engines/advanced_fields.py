"""Typed field projection for Advanced. Paths are enumerated from the working file."""
import math
import struct

def fields(engine,game,path,uid,changes=None):
    pending=dict(changes or {})
    rows=[]
    def scalar(name,value,locked=False):
        if type(value) not in (int,str,float,bool) or isinstance(value,float) and not math.isfinite(value):
            return value
        if isinstance(value,str) and (len(value)>2048 or "\0" in value):return value
        if len(rows)>=120000:raise ValueError("Too many stored fields for the raw editor.")
        old=str(value)
        locked=locked or any(k in name.lower() for k in ("serial","golden_key","skeleton_key","account_id","save_game_guid","platform_id","xuid","entitlement","premium_currency","inventory_category_list","shift_id"))
        rows.append(dict(path=name,value=old,kind=type(value).__name__,locked=locked))
        if locked or name not in pending:return value
        text=pending.pop(name)
        if not isinstance(text,str) or len(text)>2048 or any(ord(c)<32 for c in text):raise ValueError("Enter a single value without control characters.")
        if type(value)==bool:
            if text.lower() not in ("true","false"):raise ValueError("Enter True or False.")
            return text.lower()=="true"
        if type(value)==float and not math.isfinite(float(text)):raise ValueError("Enter a finite number.")
        if type(value)==int and not -(1<<63)<=int(text)<1<<64:raise ValueError("Integer outside the supported range.")
        return type(value)(text)
    before=path.read_bytes()
    if game=="bl1":
        from .bl1_wsg import parse_wsg
        data=bytearray(before)
        w=parse_wsg(before)
        def patch(name,offset,typ="I"):
            if offset is None:return
            value=struct.unpack_from(w.endian+typ,before,offset)[0]
            result=scalar(name,value)
            if result!=value and name=="character.equip" and not 0<=result<=4:raise ValueError("Choose zero to four weapon slots.")
            if result!=value:struct.pack_into(w.endian+typ,data,offset,result)
        for key in ("level","experience","skill_points","cash","finished_pt1","backpack","equip"):
            patch("character."+key,getattr(w,"off_"+key))
        for i,(name,off) in enumerate(w.skills):
            for j,key in enumerate(("rank","experience","in_use")):patch(f"skills[{i}].{name}.{key}",off+j*4)
        for i,(name,off) in enumerate(w.ammo):
            patch(f"ammo[{i}].{name}.remaining",off,"f")
            patch(f"ammo[{i}].{name}.level",off+4)
        from .bl1_wsg import character_appearance
        appearance=character_appearance(before)
        if appearance:
            name,colors,start,end=appearance
            newname=scalar("character.name",name)
            for index,label in enumerate(("primary","secondary","tertiary")):
                for channel,c in enumerate(("red","green","blue")):patch(f"appearance.{label}.{c}",end+4*index+channel,"B")
            if newname!=name:
                if not newname or len(newname)>32:raise ValueError("Use 1 to 32 characters.")
                encoded=newname.encode("cp1252")+bytes(1)
                data[start:end]=struct.pack(w.endian+"i",len(encoded))+encoded
        def save():path.write_bytes(data)
    elif game in ("bl2","tps","aodk"):
        from . import willow_wire as wire
        data=wire.read_protobuf(wire.decode_player(before))
        labels={1:"Class",2:"Level",3:"XP",4:"Skill points",7:"Completed runs",8:"Skills",11:"Resources",15:"Challenges",16:"Travel stations",17:"Last station",18:"Playthroughs",19:"Appearance",20:"Save slot",29:"Regions",41:"Bank",49:"Active run",53:"Items",54:"Weapons",56:"Bank capacity"}
        labels.update({5:"Specialist points",6:"Currency",12:"Legacy items",13:"Inventory slots",14:"Legacy weapons",
                       21:"Plot mission",23:"Used marketing codes",24:"Notifications",25:"Play time",26:"Saved date",
                       27:"Expansions",30:"Discoveries",31:"Badass mode",32:"Weapon mementos",33:"Item mementos",
                       34:"Save GUID",35:"Customizations",36:"Black market upgrades",37:"Active mission",38:"Challenges",
                       39:"Level unlocks",40:"One-off challenges",42:"Challenge prestige",43:"Lockouts",44:"DLC class",
                       45:"Class package",46:"Explored areas",47:"Protected keys",48:"Key notifications",50:"New playthrough notice",
                       51:"Default weapon",52:"Training",55:"Badass bonuses disabled",57:"Vehicle customizations",
                       58:"Steering",59:"Third playthrough",60:"Overpower levels",61:"Selected overpower level"})
        names={(8,3):"Grade points",(8,4):"Equipped slot",(29,3):"From DLC",(29,4):"DLC package",(29,5):"Playthrough",(30,1):"Discovery",(30,2):"Uncovered",(13,1):"Backpack",(13,2):"Weapon slots",(19,1):"Name",(19,2):"Primary",(19,3):"Secondary",(19,4):"Tertiary",(8,1):"Skill",(8,2):"Rank",(11,3):"Amount",(18,3):"Mission",(18,3,2):"Status",(18,3,5):"Objective",(18,3,8):"Reward",(18,3,11):"Stage",(29,2):"Stage"}
        nested={(12,),(13,),(14,),(19,2),(19,3),(19,4),(27,),(30,),(32,),(33,),(38,),(40,),(41,),(43,),(57,),(8,),(11,),(18,),(18,3),(19,),(29,),(53,),(54,)}
        def walk(msg,trail=(),base=""):
            for k,entries in msg.items():
                keys=trail+(k,)
                label=names.get(keys,labels.get(k,"") if not trail else "")
                for i,entry in enumerate(entries):
                    typ,value=entry
                    name=f"{base}#{k} {label}".rstrip()+f"[{i}]"
                    if keys[0] in (47,48,34,23,24):
                        scalar(name,str(len(value))+" bytes" if typ==2 else value,True)
                        continue
                    if typ==2:
                        if keys in nested:
                            try:child=wire.read_protobuf(value)
                            except (ValueError,IndexError):child=None
                            if child is not None:
                                old=wire.write_protobuf(child)
                                walk(child,keys,name+".")
                                new=wire.write_protobuf(child)
                                if new!=old:entry[1]=new
                                continue
                        if keys in {(18,3,5),(6,),(9,),(10,),(36,),(39,)}:
                            vals=wire.read_repeated_protobuf_value(value,0)
                            new=[scalar(f"{name}.{j}",v) for j,v in enumerate(vals)]
                            if any(v!=old and not 0<=v<=2147483647 for v,old in zip(new,vals)):raise ValueError("Packed integers must fit a nonnegative 32-bit field.")
                            if new!=vals:entry[1]=wire.write_repeated_protobuf_value(new,0)
                            continue
                        try:text=value.decode("utf8")
                        except UnicodeError:text=None
                        if text is not None and text.isprintable() and len(text)<1024:
                            new=scalar(name,text,keys not in {(35,),(46,),(52,),(57,2),(19,1),(17,),(16,),(18,7),(18,8)})
                            if text!=new:entry[1]=new.encode()
                        else:scalar(name,f"{len(value)} bytes",True)
                    elif keys==(11,3) and typ==5:
                        n=struct.unpack("<f",struct.pack("<I",value))[0]
                        if math.isfinite(n):entry[1]=struct.unpack("<I",struct.pack("<f",scalar(name,n)))[0]
                    else:
                        result=scalar(name,value)
                        if result!=value and len(keys)==3 and keys[0]==19 and not 0<=result<=255:raise ValueError("Enter a color channel from 0 to 255.")
                        if result!=value and not 0<=result<1<<({0:64,1:64,5:32}[typ]):raise ValueError("Use an unsigned field value within its storage width.")
                        entry[1]=result
        walk(data)
        def save():engine._commit_character(path,wire.encode_player(wire.write_protobuf(data)),before=before)
    elif game in ("bl3","ttwl"):
        from .gvas_oak import GvasFile,is_profile_sg_type
        from . import bl3,ttwl
        container=GvasFile(path)
        if is_profile_sg_type(container.sg_type):raise ValueError("Use Profile for account edits.")
        data=(bl3 if game=="bl3" else ttwl).OakSave_pb2.Character()
        data.ParseFromString(container.protobuf)
        def walk(msg,base=""):
            for f,val in msg.ListFields():
                repeated=f.is_repeated if hasattr(f,"is_repeated") else f.label==3
                if f.message_type and f.message_type.GetOptions().map_entry:continue
                for i,v in enumerate(val if repeated else [val]):
                    name=base+f.name+(f"[{i}]" if repeated else "")
                    if f.message_type:walk(v,name+".")
                    elif isinstance(v,bytes):scalar(name,str(len(v))+" bytes",True)
                    else:
                        result=scalar(name,v)
                        if result!=v:
                            if repeated:val[i]=result
                            else:setattr(msg,f.name,result)
        walk(data)
        def save():container.write(path,data.SerializeToString())
    elif game=="bl4":
        from .bl4_inv import detect_kind
        data=engine._load(path,uid)
        if detect_kind(data)!="character":raise ValueError("Open a character for raw editing.")
        def walk(obj,base):
            for key,val in (obj.items() if isinstance(obj,dict) else enumerate(obj)):
                name=base+(f"[{key}]" if isinstance(obj,list) else ("." if base else "")+str(key))
                if isinstance(val,(dict,list)):walk(val,name)
                else:
                    new=scalar(name,val,isinstance(val,str) and val.startswith("@U"))
                    if new!=val:obj[key]=new
        walk(data,"")
        def save():engine._save(path,data,uid)
    else:raise ValueError("Select a supported character.")
    if pending:raise ValueError("Unknown or protected field. Reload the working copy.")
    if changes:
        if len({r["path"] for r in rows})!=len(rows):raise ValueError("Ambiguous field paths. No changes saved.")
        save()
    return rows

