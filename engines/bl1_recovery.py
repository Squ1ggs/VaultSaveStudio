"""Non-destructive raw WSG repair. Every proposed change must reparse before export."""
import hashlib
import struct
from pathlib import Path

from .bl1_bank import BANK_ID, SECONDARY_PACK_ID, Backpack, Bank
from .bl1_campaign import Campaign
from .bl1_wsg import WsgError, parse_wsg, list_inventory

LIMIT = 64 * 1024 * 1024


def read_source(path):
    with Path(path).open("rb") as handle:
        raw = handle.read(LIMIT+1)
    if len(raw)>LIMIT:
        raise WsgError("Choose a character save smaller than 64 MB.")
    return raw


def _repair(raw, backup=None):
    from .bl1_character import verify
    buf = bytearray(raw)
    notes = []
    if len(buf)<15 or (buf[:3]!=b"WSG" and buf[7:11]!=b"PLYR"):
        raise WsgError("Studio can't tell what kind of save this is. Use a good backup.")
    endian = {b"\x02\0\0\0":"<",b"\0\0\0\x02":">"}.get(bytes(buf[3:7]))
    if not endian:
        raise WsgError("Studio doesn't recognise this save. Choose an unlocked character or backup.")
    for start,marker in ((0,b"WSG"),(7,b"PLYR")):
        if buf[start:start+len(marker)]!=marker:
            buf[start:start+len(marker)]=marker
            notes.append("Repair the start of the save" if start == 0 else "Repair the start of the character")

    def number(offset):
        return struct.unpack_from(endian+"I",buf,offset)[0]

    def correct(offset,value,label):
        if number(offset)!=value:
            struct.pack_into(endian+"I",buf,offset,value)
            notes.append(label)

    info=parse_wsg(buf)
    inv=list_inventory(buf)
    offset=max((r["block_end"] for r in inv if r["kind"]=="weapon"),default=info.off_backpack+12)
    if number(offset+4)==3 and len(buf)>=offset+14:
        count=struct.unpack_from(endian+"H",buf,offset+12)[0]
        size=2+7*count
        # Two independent lengths and the actual record headers can recover a lost count.
        inner = number(offset+8)
        if (size != inner and inner >= 9 and number(offset) == inner + 8
                and (inner-2) % 7 == 0 and offset+12+inner <= len(buf)):
            inferred = (inner-2)//7
            if inferred <= 256:
                records = [struct.unpack_from(endian+"HB",buf,offset+14+i*7) for i in range(inferred)]
                if (all(0x600 <= key < 0x800 and kind in (1,5) for key,kind in records)
                        and len({key & 255 for key,_ in records}) == inferred):
                    struct.pack_into(endian+"H",buf,offset+12,inferred)
                    notes.append("Repair the challenge list")
                    count, size = inferred, inner
        # Only trust a count if one independent length still agrees.
        if count and (number(offset)==size+8 or number(offset+8)==size):
            correct(offset,size+8,"Repair the challenge section")
            correct(offset+8,size,"Repair the challenge entries")
    model=Campaign(bytes(buf))
    if model.echoes is None:
        raise WsgError("Missions or ECHO logs are incomplete. Use a complete backup.")
    if not 1<=model.save_slot<=9999:
        correct(model.save_slot_offset,1,"Set the save slot to match the new file name")
    outer=model.echoes_end
    start=outer+4
    end=len(buf)-(80 if info.is_enhanced else 0)
    # Infer the outer size only from complete, independently bounded records.
    cursor=start
    keys=set()
    while cursor+8<=end:
        key,length=number(cursor),number(cursor+4)
        if key in keys or key not in {BANK_ID,SECONDARY_PACK_ID,0x02151984,0x32235947,0xFF052012}:
            break
        keys.add(key)
        cursor+=8+length
    if cursor==end and {BANK_ID,SECONDARY_PACK_ID}<=keys:
        correct(outer,end-start,"Repair the DLC section")

    if backup is not None:
        donor=verify(backup,allow_console=True)
        if (donor.info.endian,donor.info.revision,donor.info.class_path,donor.appearance[0],donor.save_slot)!=(
                endian,info.revision,info.class_path,model.appearance[0],model.save_slot):
            raise WsgError("The backup must be the same edition, hunter, name and slot.")
        tail=backup[donor.echoes_end:]
        current=bytes(buf[outer:])
        if len(current)<32 or len(current)>=len(tail) or not tail.startswith(current):
            raise WsgError("The backup doesn't match the part of the save that is left. Choose another backup.")
        buf.extend(tail[len(current):])
        notes.append("Restore the missing end of the save from your backup")
    if not notes:
        verify(raw,allow_console=True)
        raise WsgError("No damage was found that Studio can repair. Nothing was written.")
    data=bytes(buf)
    verified=verify(data,allow_console=True)
    if verified.echoes_end!=outer:
        raise WsgError("The missions changed during the repair, so nothing was written.")
    return data,notes


def repair(raw, backup=None):
    try:
        return _repair(raw, backup)
    except (struct.error,IndexError,OverflowError) as exc:
        raise WsgError("Part of this save is missing. Choose a matching backup, or restore a complete save.") from exc


def review(body):
    raw=read_source(body["source"])
    backup=read_source(body["backup"]) if body.get("backup") else None
    data,notes=repair(raw,backup)
    model=Campaign(data)
    summary=dict(ok=True,repairs=notes,name=model.appearance[0],level=model.info.level,
                 edition="Enhanced" if model.info.is_enhanced else "Classic",
                 endian=model.info.endian,backpack=len(Backpack(data).items),bank=len(Bank(data).items),
                 revision=hashlib.sha256(raw+hashlib.sha256(data).digest()).hexdigest())
    if body.get("revision") and body["revision"]!=summary["revision"]:
        raise WsgError("The save or backup changed. Check the repair again.")
    return data,summary

