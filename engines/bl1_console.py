"""Byte-order conversion for extracted Classic WSG characters, never console packages."""
import struct
from .bl1_bank import BANK_ID, SECONDARY_PACK_ID, Bank, Backpack, dlc_sections
from .bl1_character import verify
from .bl1_wsg import WsgError


def swap(raw):
    model = verify(raw, allow_console=True)
    if model.info.is_enhanced or model.info.revision not in (0x21,0x23,0x26):
        raise WsgError("Choose an unlocked Classic Borderlands save.")
    endian = model.info.endian
    out = bytearray(raw)
    pos = 3

    def skip(n):
        nonlocal pos
        if n<0 or pos+n>len(raw):
            raise WsgError("This Classic save is incomplete.")
        pos+=n

    def reverse(size=4):
        start=pos
        skip(size)
        out[start:pos]=raw[start:pos][::-1]

    def integer():
        value=struct.unpack_from(endian+"I",raw,pos)[0]
        reverse()
        return value

    def words(n):
        if n>100000:
            raise WsgError("This Classic save looks damaged.")
        for _ in range(n):
            reverse()

    def string():
        length=struct.unpack_from(endian+"i",raw,pos)[0]
        reverse()
        if abs(length)>8192:
            raise WsgError("This Classic save can't be converted.")
        if length<0:
            for _ in range(-length):
                reverse(2)
        else:
            skip(length)

    def inventory(parts):
        for _ in range(integer()):
            for _ in range(parts):
                string()
            words(3)

    def boundary(end):
        if pos!=end:
            raise WsgError("This Classic save has something Studio can't convert. Nothing was written.")

    reverse()
    skip(4)
    reverse()
    string()
    words(6)
    for _ in range(integer()):
        string()
        words(3)
    words(4)
    for _ in range(integer()):
        string()
        string()
        words(2)
    inventory(9)
    words(2)
    inventory(14)
    stats=integer()
    if stats:
        if integer()!=3 or integer()!=stats-8:
            raise WsgError("The challenges in this save can't be converted.")
        count=struct.unpack_from(endian+"H",raw,pos)[0]
        reverse(2)
        if stats!=10+count*7:
            raise WsgError("The challenges in this save can't be converted.")
        for _ in range(count):
            if raw[pos+(1 if endian=="<" else 0)] not in (6,7):
                raise WsgError("The challenges in this save can't be converted.")
            reverse(2)
            skip(1)
            reverse()
    boundary(model.travel_start)
    for _ in range(integer()):
        string()
    string()
    boundary(model.travel_end)
    words(8)
    for _ in range(integer()):
        reverse()
        string()
        for _ in range(integer()):
            string()
            words(3)
            for _ in range(integer()):
                string()
                reverse()
    boundary(model.missions_end)
    reverse()
    string()
    string()
    skip(12)  # byte colors
    reverse()
    for _ in range(2):
        words(integer())
    boundary(model.echoes_start)
    for _ in range(integer()):
        reverse()
        for _ in range(integer()):
            string()
            words(2)
    boundary(model.echoes_end)
    reverse()
    for key,section in dlc_sections(raw).items():
        words(2)
        boundary(section.start)
        if key==BANK_ID:
            bank=Bank(raw)
            skip(1)
            words(2)
            for item in bank.items:
                skip(1)
                for index,part in enumerate(item.part_bytes):
                    marker=part[0]
                    skip(1)
                    if marker==32:
                        for _ in range(6):
                            string()
                    else:
                        skip(24)
                    if index==2:
                        reverse()
                if any(item.footer[:8]):
                    raise WsgError("The bank in this save can't be converted.")
                skip(10)
                if item.weapon:
                    reverse()
                else:
                    skip(1)
        elif key==SECONDARY_PACK_ID:
            skip(1)
            if raw[section.start]:
                inventory(9)
                inventory(14)
        elif key==0xFF052012 and section.end-pos==16:
            skip(16)  # preserve opaque identity bytes
        elif key==0x32235947 and section.end-pos==1:
            skip(1)
        elif key==0x02151984 and not any(raw[pos:section.end]):
            skip(section.end-pos)
        else:
            raise WsgError("This save has DLC data Studio can't convert.")
        boundary(section.end)
    if any(raw[pos:]):
        raise WsgError("The end of this save can't be converted.")
    return bytes(out)


def convert(raw,mode):
    original=verify(raw,allow_console=True)
    source=original.info.endian
    expected={"pc-to-big":"<","big-to-pc":">"}
    if mode not in expected or source!=expected[mode]:
        raise WsgError("This save is already in that format. Choose the other direction.")
    result=swap(raw)
    converted=verify(result,allow_console=True)
    def comparable(model):
        data=model.snapshot()
        del data["revision"]
        return data,model.appearance[:2],model.info.level,model.info.cash
    def gear(data):
        return [(r["code"],r.get("equip_slot")) for r in Backpack(data).items+Bank(data).rows()]
    if (converted.info.endian==source or comparable(converted)!=comparable(original)
            or gear(raw)!=gear(result) or swap(result)!=raw):
        raise WsgError("The converted character did not pass its check, so it was not kept.")
    return result

