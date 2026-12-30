"""BL4 @U custom-Base85 serial helpers — level patch algorithm from Scooter Toolbox (owned)."""
from __future__ import annotations

CUSTOM_B85_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz!#$%&()*+-;<=>?@^_`{|}~"
B85_IDX = {ch: i for i, ch in enumerate(CUSTOM_B85_ALPHABET)}
BIT_REVERSE8 = bytes(int(f"{b:08b}"[::-1], 2) for b in range(256))

LEVEL_PREFIX = "0110000000011001000001100"
MISSING_LEVEL_PATTERN = "0110000000011000100001"


def custom_base85_decode(data: str) -> bytes:
    data = str(data or "")
    if data[:2].upper() == "@U":
        data = data[2:]
    data = "".join(data.split()).replace("/", "|")
    if not data:
        return b""
    for i, ch in enumerate(data):
        if ch not in B85_IDX:
            raise ValueError("The item code has a character that isn't allowed.")
    pad_len = (5 - (len(data) % 5)) % 5
    last = CUSTOM_B85_ALPHABET[-1]
    if pad_len:
        data += last * pad_len
    raw_len = (len(data) // 5) * 4
    out = bytearray(raw_len)
    o = 0
    for i in range(0, len(data), 5):
        acc = 0
        for j in range(5):
            acc = acc * 85 + B85_IDX[data[i + j]]
        out[o] = (acc >> 24) & 0xFF
        out[o + 1] = (acc >> 16) & 0xFF
        out[o + 2] = (acc >> 8) & 0xFF
        out[o + 3] = acc & 0xFF
        o += 4
    usable = raw_len - pad_len if pad_len else raw_len
    return bytes(BIT_REVERSE8[b] for b in out[:usable])


def bytes_to_custom_b85(raw: bytes) -> str:
    # reverse bit-mirror then encode
    mirrored = bytes(BIT_REVERSE8[b] for b in raw)
    pad = (4 - (len(mirrored) % 4)) % 4
    if pad:
        mirrored += b"\x00" * pad
    chars: list[str] = []
    for i in range(0, len(mirrored), 4):
        acc = (mirrored[i] << 24) | (mirrored[i + 1] << 16) | (mirrored[i + 2] << 8) | mirrored[i + 3]
        chunk = ["0"] * 5
        for j in range(4, -1, -1):
            chunk[j] = CUSTOM_B85_ALPHABET[acc % 85]
            acc //= 85
        chars.extend(chunk)
    if pad:
        chars = chars[:-pad]
    return "".join(chars)


def _bits_from_bytes(data: bytes) -> str:
    return "".join(f"{b:08b}" for b in data)


def _bits_to_bytes(bits: str) -> bytes:
    if len(bits) % 8:
        bits = bits + "0" * (8 - (len(bits) % 8))
    return bytes(int(bits[i : i + 8], 2) for i in range(0, len(bits), 8))


def _header_after_type_offset(binary: str) -> int:
    pos = 7
    if binary[pos : pos + 3] != "100":
        return -1
    pos += 3
    while True:
        if pos + 5 > len(binary):
            return -1
        cont = binary[pos + 4] == "1"
        pos += 5
        if not cont:
            return pos


def _parse_varint_chunks(binary: str):
    idx = _header_after_type_offset(binary)
    if idx == -1 or binary[idx : idx + len(LEVEL_PREFIX)] != LEVEL_PREFIX:
        return None
    pos = idx + len(LEVEL_PREFIX)
    value_bits = ""
    while True:
        chunk = binary[pos : pos + 5]
        if len(chunk) < 5:
            return None
        value_bits += chunk[:4]
        cont = chunk[4] == "1"
        pos += 5
        if not cont:
            break
    value = int(value_bits[::-1], 2) if value_bits else 0
    return {"value": value, "start": idx + len(LEVEL_PREFIX), "end": pos}


def _encode_varint_chunks(value: int, min_chunks: int | None = None) -> str:
    bits = f"{int(value):b}"[::-1]
    bits = bits.rstrip("0")
    if len(bits) < 4:
        bits = bits.ljust(4, "0")
    chunks = [bits[i : i + 4].ljust(4, "0") for i in range(0, len(bits), 4)]
    if min_chunks:
        while len(chunks) < min_chunks:
            chunks.append("0000")
    out = ""
    for i, chunk in enumerate(chunks):
        cont = "1" if i < len(chunks) - 1 else "0"
        out += chunk + cont
    return out


def read_serial_level(serial: str) -> int | None:
    try:
        decoded = custom_base85_decode(serial)
    except Exception:
        return None
    binary = _bits_from_bytes(decoded)
    parsed = _parse_varint_chunks(binary)
    if not parsed:
        return None
    return int(parsed["value"])


def update_serial_level(serial: str, new_level: int) -> str:
    if not serial or not isinstance(serial, str):
        return serial
    try:
        decoded = custom_base85_decode(serial)
    except Exception:
        return serial
    binary = _bits_from_bytes(decoded)
    parsed = _parse_varint_chunks(binary)
    max_delta = 32
    if parsed:
        new_binary = (
            binary[: parsed["start"]]
            + _encode_varint_chunks(new_level, (parsed["end"] - parsed["start"]) // 5)
            + binary[parsed["end"] :]
        )
    else:
        miss_idx = _header_after_type_offset(binary)
        if miss_idx != -1 and binary[miss_idx : miss_idx + len(MISSING_LEVEL_PATTERN)] == MISSING_LEVEL_PATTERN:
            insert_pos = miss_idx + 12
            insert_bits = "1001000001100" + _encode_varint_chunks(new_level) + "00"
            new_binary = binary[:insert_pos] + insert_bits + binary[insert_pos:]
            max_delta += 8
        else:
            return serial
    b85 = bytes_to_custom_b85(_bits_to_bytes(new_binary)).replace("|", "/")
    new_serial = "@U" + b85
    if abs(len(new_serial) - len(serial)) > max_delta:
        return serial
    # preserve @U vs @u
    if serial.startswith("@u"):
        return "@u" + new_serial[2:]
    return new_serial


def update_serial_level_flexible(serial: str, new_level: int) -> str:
    L = int(new_level)
    s0 = str(serial or "")
    if not 0 <= L <= 65535:
        raise ValueError("That item level is too high or too low.")
    decoded = deserialize_serial(s0)
    if decoded.get("complete") and len(decoded["header"]) >= 4:
        if decoded["level"] == L:
            return s0
        tokens = decoded["text"].split(" ", 7)
        if len(tokens) == 8 and tokens[1] == tokens[3] == tokens[5] == ",":
            tokens[6] = str(L)
            return encode_deserialized(" ".join(tokens))
    a = update_serial_level(s0, L)
    if a != s0:
        return a
    # Deserialized header: n,n,n,LEVEL|...
    import re

    m = re.match(r"^(\s*\d+\s*,\s*\d+\s*,\s*\d+\s*,\s*)(\d+)(\s*\|[\s\S]*)$", s0.strip().strip("\"'"))
    if m:
        return m.group(1) + str(L) + m.group(3)
    return s0


def looks_like_userial(s: str) -> bool:
    t = str(s or "").strip().strip("\"'")
    return t.upper().startswith("@U") and len(t) > 8


class _BitReader:
    """LSB-oriented reader over a contiguous bitstream string of '0'/'1'."""

    def __init__(self, bits: str):
        self.bits = bits
        self.pos = 0

    def remaining(self) -> int:
        return len(self.bits) - self.pos

    def read(self, n: int) -> str | None:
        if n <= 0:
            return ""
        if self.pos + n > len(self.bits):
            return None
        out = self.bits[self.pos : self.pos + n]
        self.pos += n
        return out

    def read_int_lsb(self, n: int) -> int | None:
        raw = self.read(n)
        if raw is None:
            return None
        return int(raw[::-1], 2) if raw else 0


def _read_varint_payload(br: _BitReader) -> int | None:
    """Nibble-based varint (LSB-first nibbles + continuation), max 4 blocks."""
    value = 0
    shift = 0
    for _ in range(4):
        nibble = br.read(4)
        cont = br.read(1)
        if nibble is None or cont is None:
            return None
        value |= int(nibble[::-1], 2) << shift
        shift += 4
        if cont == "0":
            return value
    return value


def _read_varbit_payload(br: _BitReader) -> int | None:
    length = br.read_int_lsb(5)
    if length is None:
        return None
    if length == 0:
        return 0
    return br.read_int_lsb(length)


def _read_part(br: _BitReader) -> str | None:
    idx = _read_varint_payload(br)
    if idx is None:
        return None
    flag = br.read(1)
    if flag is None:
        return None
    if flag == "1":
        val = _read_varint_payload(br)
        term = br.read(3)
        if val is None or term != "000":
            return None
        return f"{{{idx}:{val}}}"
    more = br.read(2)
    if more is None:
        return None
    if more == "10":
        return f"{{{idx}}}"
    if more == "01":
        # list: expect SEP2 then values until SEP1
        vals: list[int] = []
        while True:
            if br.remaining() < 2:
                return None
            peek2 = br.bits[br.pos : br.pos + 2]
            if peek2 == "00":
                br.read(2)
                break
            if peek2 == "01":
                br.read(2)
                continue
            tok3 = br.read(3)
            if tok3 is None:
                break
            if tok3 == "100":
                v = _read_varint_payload(br)
            elif tok3 == "110":
                v = _read_varbit_payload(br)
            else:
                return None
            if v is None:
                return None
            vals.append(v)
        return f"{{{idx}:[{' '.join(str(v) for v in vals)}]}}"
    return None


def deserialize_serial(serial: str) -> dict:
    """
    Deserialize @U serial into Nicnl-style string + header fields.
    Algorithm from public BL4 serial RE (Nicnl / bl4.dev book) — owned reimplementation.
    """
    out: dict = {"ok": False, "text": "", "header": [], "level": None, "strings": [], "parts": 0}
    if not looks_like_userial(serial):
        return out
    try:
        raw = custom_base85_decode(serial)
        bits = _bits_from_bytes(raw)
    except Exception as e:
        out["error"] = str(e)
        return out
    br = _BitReader(bits)
    magic = br.read(7)
    if magic != "0010000":
        out["error"] = "This is not a Borderlands 4 item code."
        return out
    tokens: list[str] = []
    header_nums: list[int] = []
    in_header = True
    strings: list[str] = []
    parts = 0
    safety = 0
    while br.remaining() >= 2 and safety < 4000:
        safety += 1
        b2 = br.bits[br.pos : br.pos + 2]
        if b2 == "00":
            br.read(2)
            tokens.append("|")
            in_header = False
            # trailing terminator + padding
            if br.remaining() < 8:
                break
            continue
        if b2 == "01":
            br.read(2)
            tokens.append(",")
            continue
        tok = br.read(3)
        if tok is None:
            break
        if tok == "100":
            v = _read_varint_payload(br)
            if v is None:
                break
            tokens.append(str(v))
            if in_header:
                header_nums.append(v)
        elif tok == "110":
            v = _read_varbit_payload(br)
            if v is None:
                break
            tokens.append(str(v))
            if in_header:
                header_nums.append(v)
        elif tok == "101":
            p = _read_part(br)
            if p is None:
                break
            tokens.append(p)
            parts += 1
            in_header = False
        elif tok == "111":
            n = _read_varint_payload(br)
            if n is None or n > 256:
                break
            chars = []
            ok = True
            for _ in range(n):
                ch = br.read_int_lsb(7)
                if ch is None:
                    ok = False
                    break
                chars.append(chr(ch))
            if not ok:
                break
            s = "".join(chars)
            import json
            tokens.append(json.dumps(s))
            strings.append(s)
            in_header = False
        else:
            break
    text = " ".join(tokens)
    complete = bool(tokens and tokens[-1] == "|" and not br.bits[br.pos:].strip("0"))
    out.update(
        {
            "ok": True,
            "complete": complete,
            "text": text.strip(),
            "tokens": tokens,
            "header": header_nums,
            "level": header_nums[3] if len(header_nums) >= 4 else None,
            "strings": strings,
            "parts": parts,
            "type_id": header_nums[0] if header_nums else None,
        }
    )
    return out


def encode_deserialized(text: str) -> str:
    import json
    import re

    def varint(value):
        if not 0 <= value <= 65535:
            raise ValueError("One of the part numbers is too high.")
        return _encode_varint_chunks(value)

    def integer(value):
        length = int(value).bit_length()
        if length > 31:
            raise ValueError("One of the numbers in the item code is too high.")
        varbit = "110" + f"{length:05b}"[::-1] + (f"{int(value):0{length}b}"[::-1] if length else "")
        if length <= 16:
            return min(("100" + varint(int(value)), varbit), key=len)
        return varbit

    token_pattern = re.compile(r'\s*(\||,|\d+|\{\s*\d+\s*(?::\s*(?:\d+|\[\s*(?:\d+\s*)*\]))?\s*\}|"(?:[^"\\]|\\.)*")')
    stream = ["0010000"]
    pos = 0
    last = ""
    while text[pos:].strip():
        match = token_pattern.match(text, pos)
        if not match:
            raise ValueError(f"The readable parts text has a mistake near character {pos + 1}.")
        token = match[1]
        pos = match.end()
        last = token
        if token == "|" or token == ",":
            stream.append("00" if token == "|" else "01")
        elif token.startswith('"'):
            value = json.loads(token)
            if len(value) > 256 or not value.isascii():
                raise ValueError("That text is too long, or has characters that aren't allowed.")
            stream.append("111" + varint(len(value)) + "".join(f"{ord(ch):07b}"[::-1] for ch in value))
        elif token.startswith("{"):
            index, separator, value = token[1:-1].partition(":")
            value = value.strip()
            start = "101" + varint(int(index))
            if not separator:
                stream.append(start + "010")
            elif value.startswith("["):
                stream.append(start + "00101" + "".join(integer(v) for v in value[1:-1].split()) + "00")
            else:
                stream.append(start + "1" + varint(int(value)) + "000")
        else:
            stream.append(integer(token))
    if last != "|":
        raise ValueError("The readable parts text must end with a |.")
    code = "@U" + bytes_to_custom_b85(_bits_to_bytes("".join(stream))).replace("|", "/")
    decoded = deserialize_serial(code)
    if not decoded.get("complete") or len(decoded["header"]) < 4:
        raise ValueError("This item is incomplete.")
    return code


from functools import lru_cache

@lru_cache(maxsize=1)
def _slot_guidance():
    import json
    from pathlib import Path
    return json.loads((Path(__file__).parent/"data"/"bl4_slot_guidance.json").read_text("utf8"))


@lru_cache(maxsize=1)
def _weapon_fit():
    import gzip,json
    from pathlib import Path
    with gzip.open(Path(__file__).parent/"data"/"bl4_weapon_fit.json.gz") as f:
        return json.load(f)


def _split_part_token(token: str) -> list[str]:
    """Turn a family list `{fam:[a b c]}` into one token per part ID."""
    text = str(token or "").strip()
    if not (text.startswith("{") and text.endswith("}") and ":[" in text):
        return [text] if text else []
    inner = text[1:-1]
    family, _, rest = inner.partition(":")
    rest = rest.strip()
    if rest.startswith("[") and rest.endswith("]"):
        rest = rest[1:-1]
    ids = [piece for piece in rest.split() if piece]
    if not family.strip().isdigit() or not ids:
        return [text]
    return [f"{{{int(family)}:{int(piece)}}}" if piece.isdigit() else text for piece in ids]


def _token_option(token: str, type_id: int | None) -> dict:
    refs = _iter_part_refs(token)
    labels = []
    paths = []
    for family, pid in refs:
        meta = _resolve_part_meta(type_id, family, pid)
        if meta:
            labels.append(f"{meta.get('part_type') or 'Part'} · {meta['name']}")
            if meta.get("path"):
                paths.append(meta["path"])
        else:
            labels.append(f"{family}:{pid}" if family is not None else str(pid))
    return {"value": token, "label": " + ".join(labels) if labels else token, "path": " · ".join(paths)}


def _part_blocks(tokens: list[str]) -> list[tuple[int, int]]:
    blocks = []
    for i, token in enumerate(tokens):
        if token.startswith("{"):
            if blocks and blocks[-1][1] == i:
                start, _ = blocks[-1]
                blocks[-1] = (start, i + 1)
            else:
                blocks.append((i, i + 1))
    if not blocks:
        blocks.append((len(tokens) - 1, len(tokens) - 1))
    return blocks


def _part_options(data: dict) -> tuple[list[dict], list[tuple[int | None, int]]]:
    current_family = data["type_id"]
    refs = _iter_part_refs(data["text"])
    families = {family for family, _ in refs if family is not None}
    options = []
    for key, meta in _part_names().items():
        family, _, part = key.partition(":")
        if part and int(family) in families | {current_family}:
            spec = part if int(family) == current_family else key
            category = meta.get("part_type") or "Part"
            options.append({"value": "{" + spec + "}", "label": f"{category} · {meta['name']}",
                            "path": " · ".join([meta.get("path", ""), *meta.get("alternates", [])]).strip(" ·")})
    options.sort(key=lambda option: option["label"].casefold())
    return options, refs


def _editor_model(data: dict) -> dict:
    from .bl4_progression import LEVEL_CAP

    tokens = data["tokens"]
    blocks = _part_blocks(tokens)
    options, refs = _part_options(data)
    seen = {option["value"] for option in options}
    extras = []
    for start, end in blocks:
        for token in tokens[start:end]:
            for piece in [token, *_split_part_token(token)]:
                if piece not in seen:
                    extras.append(_token_option(piece, data["type_id"]))
                    seen.add(piece)
    if extras:
        options = options + extras
    groups = []
    for i, (start, end) in enumerate(blocks):
        values = []
        for token in tokens[start:end]:
            values.extend(_split_part_token(token))
        groups.append({
            "id": "parts" if len(blocks) == 1 else f"parts{i}",
            "label": "Parts" if len(blocks) == 1 else f"Parts {i + 1}",
            "max": 512,
            "values": values,
            "options": options,
        })
    resolved = sum(_resolve_part_meta(data["type_id"], family, index) is not None for family, index in refs)
    level = int(data["level"])
    return {
        "guided": {"level": data["level"], "parts": [tokens[start:end] for start, end in blocks]},
        "fields": [{"id": "level", "label": "Item level", "type": "number", "value": level,
                    "min": 1, "max": max(LEVEL_CAP, level)}],
        "groups": groups,
        "type_id": data.get("type_id"),
        "help": f"Named {resolved} of {len(refs)} parts. Set the level and search for parts by name. Then generate a code and choose Apply changes or Save as new item.",
    }


def _structured_guided(code: str, structured: dict) -> dict:
    model = _editor_model(deserialize_serial(code))
    fields = structured.get("fields") or {}
    selections = structured.get("groups")
    if not isinstance(selections, dict):
        raise ValueError("Choose the parts to include in this item.")
    parts = []
    for group, original in zip(model["groups"], model["guided"]["parts"]):
        if group["id"] not in selections:
            raise ValueError("The parts changed. Open the item editor again.")
        chosen = list(selections[group["id"]])
        expanded = []
        for token in original:
            expanded.extend(_split_part_token(token))
        parts.append(list(original) if chosen == expanded else chosen)
    return {"level": int(fields.get("level", model["guided"]["level"])), "parts": parts}


def part_editor(code: str, values=None, *, guided=None, structured=None):
    if structured is not None:
        guided = _structured_guided(code, structured)
    data = deserialize_serial(code)
    if not data.get("complete") or len(data["header"]) < 4:
        raise ValueError("The serial contains an unsupported token layout")
    if values is not None:
        return code if values[0] == data["text"] else encode_deserialized(values[0])
    tokens = data["tokens"]
    blocks = []
    for i, token in enumerate(tokens):
        if token.startswith("{"):
            if blocks and blocks[-1][1] == i:
                start, _ = blocks[-1]
                blocks[-1] = (start, i + 1)
            else:
                blocks.append((i, i + 1))
    if not blocks:
        blocks.append((len(tokens) - 1, len(tokens) - 1))
    if guided is not None:
        import re
        from .bl4_progression import LEVEL_CAP

        level = int(guided["level"])
        if not 1 <= level <= LEVEL_CAP and level != data["level"]:
            raise ValueError(f"Item level must be between 1 and {LEVEL_CAP}")
        groups = guided["parts"]
        if len(groups) != len(blocks):
            raise ValueError("The parts changed. Open the item editor again.")
        pattern = re.compile(r"\{\d+(?::(?:\d+|\[(?:\s*\d+)*\s*\]))?\}")
        for (start, end), parts in reversed(list(zip(blocks, groups))):
            if len(parts) > 512 or any(not pattern.fullmatch(part) for part in parts):
                raise ValueError("One of the parts is not valid. Choose a part from the list.")
            tokens[start:end] = parts
        header_numbers = [i for i, token in enumerate(tokens[:tokens.index("|")]) if token.isdecimal()]
        tokens[header_numbers[3]] = str(level)
        text = " ".join(tokens)
        if text == data["text"]:
            return code
        encoded = encode_deserialized(text)
        check = deserialize_serial(encoded)
        # Trailing empty sections encode as the same zero bits as byte padding.
        while len(tokens)>1 and tokens[-2:]==["|","|"]:
            tokens.pop()
        if not check.get("complete") or check["tokens"] != tokens:
            raise ValueError("Part order could not be verified. Try a different part or restore this item.")
        return encoded
    current_family = data["type_id"]
    refs = _iter_part_refs(data["text"])
    families = {family for family, _ in refs if family is not None}
    rules = _slot_guidance()
    options = []
    for key, meta in _part_names().items():
        family, _, part = key.partition(":")
        seen = rules["seen"].get(f"{current_family}:{key}",0)
        if part and (seen or int(family) in families | {current_family}):
            spec = part if int(family) == current_family else key
            category = meta.get("part_type") or "Part"
            rank,limit = rules["slots"].get(f"{current_family}:{category}",[None,None])
            options.append({"slot":category,"rank":rank,"limit":limit,"seen":seen,
                            "effects":rules["effects"].get(key,[]),"value": "{" + spec + "}", "label": f"{category} · {meta['name']}",
                            "path": " · ".join([meta.get("path", ""), *meta.get("alternates", [])]).strip(" ·")})
    options.sort(key=lambda option: option["label"].casefold())
    resolved = sum(_resolve_part_meta(current_family, family, index) is not None for family, index in refs)
    from .bl4_progression import LEVEL_CAP
    group_model = _editor_model(data)
    return {"type_id": current_family, "groups":group_model["groups"], "fit":_weapon_fit().get(str(current_family)),"guided": {"family":current_family,"cap":LEVEL_CAP,"level": data["level"], "parts": [tokens[start:end] for start, end in blocks]},
            "fields": [{"label": "Item level", "value": data["level"], "id":"level", "type":"number", "decoded":data["text"],
                        "options": options}],
            "help": f"Named parts recognized: {resolved} of {len(refs)}. Choose a replacement to preview its effect on the card."}


# Common @Ug* fourth-char category hints (weak — prefer family map)
_TYPE_CHAR_LABELS = {
    "r": "Weapon",
    "e": "Equipment",
    "d": "Equipment",
    "w": "Weapon",
    "u": "Utility",
    "f": "Consumable",
    "c": "Class Mod",
    "b": "Shield",
    "a": "Artifact",
    "g": "Grenade",
    "x": "Repkit",
    "y": "Enhancement",
    "z": "Heavy",
}

_FAMILY_NAMES: dict[str, dict] | None = None
_PART_NAMES: dict[str, dict] | None = None


def _family_names() -> dict[str, dict]:
    global _FAMILY_NAMES
    if _FAMILY_NAMES is None:
        from pathlib import Path
        import json

        p = Path(__file__).resolve().parent / "data" / "bl4_family_names.json"
        try:
            _FAMILY_NAMES = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            _FAMILY_NAMES = {}
    return _FAMILY_NAMES


def _part_names() -> dict[str, dict]:
    global _PART_NAMES
    if _PART_NAMES is None:
        from pathlib import Path
        import json

        p = Path(__file__).resolve().parent / "data" / "bl4_part_names.json"
        try:
            _PART_NAMES = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            _PART_NAMES = {}
    return _PART_NAMES


def _iter_part_refs(deserialized_text: str) -> list[tuple[int | None, int]]:
    """Parse `{id}`, `{fam:id}`, `{fam:[a b c]}` tokens into (family|None, id) refs."""
    import re

    refs: list[tuple[int | None, int]] = []
    for raw in re.findall(r"\{([^}]+)\}", deserialized_text or ""):
        tok = raw.strip()
        if not tok:
            continue
        if ":[" in tok:
            fam_s, rest = tok.split(":", 1)
            try:
                fam = int(fam_s)
            except ValueError:
                continue
            inner = rest.strip()
            if inner.startswith("[") and inner.endswith("]"):
                inner = inner[1:-1]
            for piece in inner.split():
                try:
                    refs.append((fam, int(piece)))
                except ValueError:
                    continue
            continue
        if ":" in tok:
            a, b = tok.split(":", 1)
            try:
                refs.append((int(a), int(b)))
            except ValueError:
                continue
            continue
        try:
            refs.append((None, int(tok)))
        except ValueError:
            continue
    return refs


def _resolve_part_meta(type_id: int | None, fam: int | None, pid: int) -> dict | None:
    table = _part_names()
    family = type_id if fam is None else fam
    return table.get(f"{family}:{pid}") if family is not None else None


def _enrich_from_parts(deserialized_text: str, type_id: int | None) -> dict:
    """Pick rarity + legendary title from deserialized part indexes."""
    title = None
    rarity = None
    rarity_rank = {
        "common": 1,
        "uncommon": 2,
        "rare": 3,
        "epic": 4,
        "legendary": 5,
        "pearlescent": 6,
    }
    best_rank = 0
    for fam, pid in _iter_part_refs(deserialized_text):
        meta = _resolve_part_meta(type_id, fam, pid)
        if not meta:
            continue
        r = meta.get("rarity")
        if r and rarity_rank.get(str(r), 0) >= best_rank:
            rarity = str(r)
            best_rank = rarity_rank.get(str(r), 0)
        name = meta.get("name")
        ptype = meta.get("part_type") or ""
        if not name:
            continue
        # Prefer legendary perk / titled rarity over plain Common/Epic labels
        bare = str(name).strip().lower()
        if bare in {"common", "uncommon", "rare", "epic", "legendary", "pearlescent"}:
            continue
        if bare.startswith("comp ") or "(white)" in bare or "(green)" in bare:
            continue
        titled = ptype in {"Rarity", "Legendary Perks"} or str(r or "").lower() in {"legendary", "pearlescent"}
        if not titled:
            continue
        pretty = str(name).split("(", 1)[0].strip() or str(name)
        if ptype == "Legendary Perks" or str(r or "").lower() == "legendary" or ("(" in str(name)):
            title = pretty
        elif title is None and str(r or "").lower() == "pearlescent":
            title = pretty
    return {"title": title, "rarity": rarity}


_STAT_LABELS = {
    "damage_scale": "Damage scale",
    "firerate_value": "Fire rate",
    "accuracy_value": "Accuracy",
    "spread_value": "Spread",
    "capacity": "Capacity",
    "rechargerate": "Recharge",
    "projectilespershot_value": "Projectiles",
    "delay": "Delay",
}
_PART_STATS: dict[str, list] | None = None


def _part_stats_table() -> dict[str, list]:
    global _PART_STATS
    if _PART_STATS is None:
        from pathlib import Path
        import json

        path = Path(__file__).resolve().parents[1] / "web" / "toolbox" / "assets" / "data" / "parts_stats.json"
        try:
            raw = json.loads(path.read_text(encoding="utf-8")).get("by_part_code") or {}
            _PART_STATS = {str(key).casefold(): rows for key, rows in raw.items()}
        except Exception:
            _PART_STATS = {}
    return _PART_STATS


def _decorate_part(row: dict) -> dict:
    path = str(row.get("path") or "")
    stats = []
    seen = set()
    for entry in _part_stats_table().get(path.casefold()) or []:
        field = entry.get("stat_field")
        if field in _STAT_LABELS and field not in seen:
            seen.add(field)
            stats.append({"label": _STAT_LABELS[field], "value": entry.get("stat_value"), "field": field})
    if stats:
        row = dict(row)
        row["stats"] = stats
    return row


def _card_stats(parts: list[dict]) -> list[dict]:
    stats = []
    for part in parts:
        for entry in part.get("stats") or []:
            stats.append({
                "label": f"{part.get('slot') or 'Part'} · {entry['label']}",
                "value": entry.get("value"),
            })
            if len(stats) >= 8:
                return stats
    return stats


def gear_families() -> list[dict]:
    rows = []
    for key, meta in _family_names().items():
        if str(meta.get("category") or "") == "Character":
            continue
        try:
            value = int(key)
        except ValueError:
            continue
        kind = str(meta.get("item_type") or meta.get("category") or "")
        label = _clean_display_name(str(meta.get("name") or key))
        if not label or label.casefold() == "gadgets":
            label = kind or str(key)
        rows.append({"value": value, "label": label, "path": " ".join(part for part in (label, kind) if part)})
    rows.sort(key=lambda row: (row["label"].casefold(), row["value"]))
    return rows


def enrich_serial_identity(serial: str) -> dict:
    """Best-effort human fields for inventory rows."""
    s = str(serial or "").strip()
    info = {
        "serial": s,
        "name": None,
        "item_type": None,
        "manufacturer": None,
        "level": None,
        "label": None,
        "deserialized": None,
        "type_id": None,
        "rarity": None,
        "legendary": None,
        "parts": [],
        "stats": [],
        "red_text": None,
        "element": None,
    }
    if not looks_like_userial(s):
        return info
    if s.upper().startswith("@UG") and len(s) >= 4:
        ch = s[3]
        info["item_type"] = _TYPE_CHAR_LABELS.get(ch) or _TYPE_CHAR_LABELS.get(ch.lower())
    dec = deserialize_serial(s)
    fam = None
    if dec.get("ok"):
        info["deserialized"] = dec.get("text")
        if dec.get("level") is not None:
            info["level"] = int(dec["level"])
        if dec.get("type_id") is not None:
            info["type_id"] = int(dec["type_id"])
            fam = _family_names().get(str(int(dec["type_id"])))
        part_meta = _enrich_from_parts(str(dec.get("text") or ""), info.get("type_id"))
        if part_meta.get("rarity"):
            info["rarity"] = part_meta["rarity"]
        if part_meta.get("title"):
            info["legendary"] = part_meta["title"]
        # Named part rows for the inspector
        part_rows: list[dict] = []
        for part_family, pid in _iter_part_refs(str(dec.get("text") or "")):
            meta = _resolve_part_meta(info.get("type_id"), part_family, pid)
            key = f"{part_family}:{pid}" if part_family is not None else str(pid)
            if meta:
                part_rows.append(
                    {
                        "slot": meta.get("part_type") or "part",
                        "name": meta.get("name") or key,
                        "id": key,
                        "path": meta.get("path"),
                        "alternates": meta.get("alternates", []),
                        "rarity": meta.get("rarity"),
                    }
                )
            elif len(part_rows) < 40:
                part_rows.append({"slot": "part", "name": key, "id": key})
        if part_rows:
            info["parts"] = [_decorate_part(row) for row in part_rows[:80]]
            info["stats"] = _card_stats(info["parts"])
            element = next((row["name"] for row in info["parts"] if "element" in str(row.get("slot") or "").casefold()
                            or "element" in str(row.get("name") or "").casefold()), None)
            if element:
                info["element"] = element
            if part_meta.get("title"):
                info["red_text"] = part_meta["title"]
        if dec.get("strings"):
            info["name"] = dec["strings"][0]
        elif part_meta.get("title") and fam:
            base = fam.get("name") or info.get("item_type") or "Item"
            # Prefer legendary title as the primary identity
            pretty = part_meta["title"]
            if info.get("level") is not None:
                info["name"] = f"Lv {info['level']} {pretty}"
            else:
                info["name"] = pretty
            info["item_type"] = fam.get("item_type") or info.get("item_type")
            maker = fam.get("manufacturer") or None
            info["manufacturer"] = None if str(maker or "").casefold() in {"gadgets", "characters", ""} else maker
            # Keep family as secondary hint when title is short perk name
            if base and pretty and base.lower() not in pretty.lower() and "(" in pretty:
                info["name"] = f"{info['name']} · {base}"
        elif fam:
            info["name"] = fam.get("name") or info["name"]
            info["item_type"] = fam.get("item_type") or info.get("item_type")
            maker = fam.get("manufacturer") or None
            info["manufacturer"] = None if str(maker or "").casefold() in {"gadgets", "characters", ""} else maker
            if part_meta.get("title"):
                info["name"] = part_meta["title"]
            if info.get("level") is not None and info.get("name"):
                if not str(info["name"]).startswith("Lv "):
                    info["name"] = f"Lv {info['level']} {info['name']}"
        elif part_meta.get("title"):
            info["name"] = (
                f"Lv {info['level']} {part_meta['title']}" if info.get("level") is not None else part_meta["title"]
            )
        elif dec.get("type_id") is not None:
            cat = info.get("item_type") or "Item"
            tid = int(dec["type_id"])
            info["name"] = f"Lv {info['level']} {cat} #{tid}" if info.get("level") is not None else f"{cat} #{tid}"
        elif info.get("level") is not None and info.get("item_type"):
            info["name"] = f"Lv {info['level']} {info['item_type']}"
    if info["name"] is None:
        lvl = read_serial_level(s)
        if lvl is not None:
            info["level"] = lvl
            cat = info.get("item_type") or "item"
            info["name"] = f"Lv {lvl} {cat}"
    if info["name"]:
        info["name"] = _clean_display_name(info["name"])
        info["label"] = info["name"]
    return info


def _clean_display_name(name: str) -> str:
    text = str(name or "").strip()
    text = text.replace(" gadgets ", " ").replace("Gadgets ", "")
    if text.casefold().startswith("gadgets "):
        text = text[8:].strip()
    return " ".join(text.split())
