"""Willow message wire fields, inventory records and save containers."""
from collections import Counter
from contextvars import ContextVar
from hashlib import sha1
from heapq import heapify, heappop, heappush
from io import BytesIO
import struct
from zlib import crc32, compress as zlib_compress, decompress as zlib_decompress, error as ZlibError
import lzokay


class BorderlandsError(ValueError):
    pass


def _number(n):
    if n < 0:
        n += 1 << 64
    if not 0 <= n < 1 << 64:
        raise ValueError("A number is too high to save.")
    result = bytearray()
    while n >= 128:
        result.append(128 | (n & 127))
        n >>= 7
    result.append(n)
    return result


def _take(stream, length):
    if length > len(stream.getbuffer()) - stream.tell():
        raise BorderlandsError("This save is incomplete.")
    return stream.read(length)


def _varint(stream):
    value = 0
    for shift in range(0,70,7):
        piece = _take(stream,1)[0]
        value |= (piece & 127) << shift
        if piece < 128 and value.bit_length() <= 64:
            return value
    raise BorderlandsError("This save looks damaged.")


def _value(stream, wire):
    if wire == 0:
        return _varint(stream)
    if wire == 2:
        return _take(stream, _varint(stream))
    if wire in (1,5):
        return int.from_bytes(_take(stream,8 if wire==1 else 4),"little")
    raise BorderlandsError("This save has something Studio can't read.")


def _encode(wire,value):
    if wire == 0:
        return _number(value)
    if wire == 2:
        return _number(len(value)) + value
    if wire in (1,5):
        return value.to_bytes(8 if wire==1 else 4,"little")
    raise BorderlandsError("This save has something Studio can't read.")


def read_protobuf(data):
    stream = BytesIO(data)
    result = {}
    while stream.tell() < len(data):
        index, wire = divmod(_varint(stream),8)
        if not 0 < index < 1 << 29:
            raise BorderlandsError("This save looks damaged.")
        result.setdefault(index,[]).append([wire,_value(stream,wire)])
    return result


def write_protobuf(message):
    return b"".join(_number(field*8+wire) + _encode(wire,value)
                    for field,entries in message.items() for wire,value in entries)


def read_repeated_protobuf_value(data, wire):
    stream = BytesIO(data)
    values = []
    while stream.tell() < len(data):
        values.append(_value(stream,wire))
    return values


def write_repeated_protobuf_value(values, wire):
    return b"".join(_encode(wire,v) for v in values)


def wrap_float(value):
    return [5,int.from_bytes(struct.pack("<f",value),"little")]


def unwrap_float(value):
    return struct.unpack("<f",value.to_bytes(4,"little"))[0]


def _inflate(data, length):
    if not 0 < length <= 32*1024*1024:
        raise BorderlandsError("This save is an unexpected size.")
    # The WSG tree is stored preorder, with a leading 1 for an eight-bit leaf.
    position = 0
    def bit():
        nonlocal position
        i,j = divmod(position,8)
        if i >= len(data):
            raise BorderlandsError("This save is incomplete.")
        position += 1
        return (data[i] >> (7-j)) & 1

    branches = []
    def node(depth=0):
        if bit():
            symbol = 0
            for _ in range(8):
                symbol = symbol*2 + bit()
            return symbol
        if depth >= 255 or len(branches) >= 255:
            raise BorderlandsError("This save looks damaged.")
        i = len(branches)
        branches.append(None)
        branches[i] = (node(depth+1),node(depth+1))
        return 256+i

    root = node()
    if root < 256:
        return bytes([root])*length
    out = bytearray()
    cursor = root
    for i in range(position,len(data)*8):
        cursor = branches[cursor-256][(data[i>>3] >> (7-(i&7))) & 1]
        if cursor < 256:
            out.append(cursor)
            if len(out)==length:
                return bytes(out)
            cursor = root
    raise BorderlandsError("This save is incomplete.")


def _deflate(data):
    counts = Counter(data)
    if len(counts)==1:
        counts[next(iter(counts)) ^ 1] = 0
    heap = [(count,key,key) for key,count in counts.items()]
    heapify(heap)
    serial = 256
    while len(heap)>1:
        a,_,left = heappop(heap)
        b,_,right = heappop(heap)
        heappush(heap,(a+b,serial,(left,right)))
        serial += 1
    out = bytearray()
    pending = bits = 0
    def emit(value,width):
        nonlocal pending,bits
        pending = pending << width | value
        bits += width
        while bits >= 8:
            bits -= 8
            out.append(pending >> bits)
            pending &= (1<<bits)-1
    codes = {}
    def visit(tree,code=0,n=0):
        if isinstance(tree,int):
            emit(256+tree,9)
            codes[tree] = (code,n)
        else:
            emit(0,1)
            for side,child in enumerate(tree):
                visit(child,code*2+side,n+1)
    visit(heap[0][2])
    for symbol in data:
        emit(*codes[symbol])
    emit(0,(-bits)%8)
    return bytes(out)+bytes(4)


_format = ContextVar("willow_envelope",default=(b"", "<", b"WSG"))
_chunk_size = ContextVar("willow_chunk_size", default=0)
_compress = ContextVar("willow_compress", default="lzo")


def _decode_outer(payload, expected):
    """Decode a single LZO/zlib stream or a table of independently compressed LZO blocks."""
    if len(payload) >= 12:
        count = int.from_bytes(payload[:4], "big")
        table_end = 4 + count * 8
        if 1 <= count <= 256 and table_end <= len(payload):
            table = [struct.unpack_from(">II", payload, 4 + 8 * i) for i in range(count)]
            sizes = [unpacked for _, unpacked in table]
            if (all(0 < packed <= len(payload) and 0 < unpacked <= 1024 * 1024 for packed, unpacked in table)
                    and len(set(sizes)) == 1
                    and sum(packed for packed, _ in table) == len(payload) - table_end
                    and (count - 1) * sizes[0] < expected <= count * sizes[0]):
                blocks = []
                offset = table_end
                for index, (packed, unpacked) in enumerate(table):
                    wanted = min(unpacked, expected - index * unpacked)
                    try:
                        part = lzokay.decompress(payload[offset:offset + packed], wanted)
                    except lzokay.LzokayError as exc:
                        raise BorderlandsError("This save looks damaged.") from exc
                    if len(part) != wanted:
                        raise BorderlandsError("This save is an unexpected size.")
                    blocks.append(part)
                    offset += packed
                return b"".join(blocks), sizes[0], "lzo"
    try:
        return lzokay.decompress(payload, expected), 0, "lzo"
    except lzokay.LzokayError as lzo_exc:
        try:
            expanded = zlib_decompress(payload)
        except ZlibError as exc:
            raise BorderlandsError("This save could not be opened. It may be damaged or from another game.") from exc
        if len(expanded) != expected:
            raise BorderlandsError("This save is an unexpected size.")
        return expanded, 0, "zlib"


def decode_player(raw):
    inner = raw[:3] in (b"WSG",b"PSG")
    chunk_size = 0
    compress = "lzo"
    if inner:
        body = raw
        compress = "lzo"
    else:
        if len(raw)<25 or sha1(raw[20:]).digest()!=raw[:20]:
            raise BorderlandsError("This save looks damaged or was changed by another tool.")
        size = int.from_bytes(raw[20:24],"big")
        if not 19 < size <= 64*1024*1024:
            raise BorderlandsError("This save is an unexpected size.")
        expanded, chunk_size, compress = _decode_outer(raw[24:],size)
        if len(expanded)!=size:
            raise BorderlandsError("This save is an unexpected size.")
        body = expanded[4:]
    if len(body)<16 or body[:3] not in (b"WSG",b"PSG"):
        raise BorderlandsError("This is not a Borderlands 2, Pre-Sequel or Dragon Keep save.")
    endian = "<" if body[3]==2 else ">"
    version,checksum,length = struct.unpack_from(endian+"III",body,3)
    if version!=2:
        raise BorderlandsError("This version of the save isn't supported.")
    data = _inflate(body[15:],length)
    if crc32(data)!=checksum:
        raise BorderlandsError("This save looks damaged or was changed by another tool.")
    _format.set((body[:3] if inner else b"",endian,body[:3]))
    _chunk_size.set(chunk_size)
    _compress.set(compress)
    return data


def encode_player(data):
    if not data:
        raise BorderlandsError("This save has no character in it.")
    inner,endian,magic = _format.get()
    body = (inner or magic)+struct.pack(endian+"III",2,crc32(data),len(data))+_deflate(data)
    if inner:
        return body
    block = struct.pack(">I",len(body))+body
    chunk_size = _chunk_size.get()
    if _compress.get() == "zlib":
        payload = struct.pack(">I",len(block))+zlib_compress(block)
    elif chunk_size:
        parts = [lzokay.compress(block[i:i + chunk_size]) for i in range(0, len(block), chunk_size)]
        if len(parts) > 256:
            raise BorderlandsError("This save is too large.")
        payload = (struct.pack(">II", len(block), len(parts)) +
                   b"".join(struct.pack(">II", len(part), chunk_size) for part in parts) + b"".join(parts))
    else:
        payload = struct.pack(">I",len(block))+lzokay.compress(block)
    return sha1(payload).digest()+payload


def rotate_data_right(data,steps):
    pos = -steps % len(data)
    return data[pos:]+data[:pos]


def xor_data(data,state):
    state &= 0xffffffff
    result = bytearray(data)
    for index,byte in enumerate(data):
        state = (279470273*state) % 4294967291
        result[index] = byte ^ (state & 255)
    return bytes(result)


def item_bytes(raw):
    if len(raw)<8:
        raise BorderlandsError("An item in this save is incomplete.")
    key = int.from_bytes(raw[1:5],"big",signed=True)
    return rotate_data_right(xor_data(raw[5:],key>>5),key&31)[2:],key


def encode_item(tag,key,packed):
    header = struct.pack(">Bi",tag,key)
    crc = crc32(header+b"\xff\xff"+packed.ljust(33,b"\xff"))
    text = struct.pack(">H",(crc ^ (crc >> 16)) & 65535)+packed
    return header+xor_data(rotate_data_right(text,-(key&31)),key>>5)


def replace_raw_item_key(data,key):
    return encode_item(data[0],key,item_bytes(data)[0])


def pack_slots(widths,values):
    packed = width = 0
    for size,value in zip(widths,values):
        if value is None:
            break
        if not 0 <= value < 1<<size:
            raise BorderlandsError("One of the item values is too high.")
        packed |= value << width
        width += size
    extra = (-width)%8
    return (packed | (((1<<extra)-1)<<width)).to_bytes((width+extra)//8,"little")
