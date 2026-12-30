"""Read and update the campaign sections of a Borderlands WSG."""

import hashlib
import json
import math
import struct
from copy import deepcopy
from functools import lru_cache
from pathlib import Path

from .bl1_wsg import WsgError, _read_string, list_inventory, parse_wsg

CLASSES = {
    "gd_Brick.Character.CharacterClass_Brick": "Brick",
    "gd_Roland.Character.CharacterClass_Roland": "Roland",
    "gd_lilith.Character.CharacterClass_Lilith": "Lilith",
    "gd_mordecai.Character.CharacterClass_Mordecai": "Mordecai",
}


class Campaign:
    def __init__(self, raw, info=None, items=None):
        self.info = info or parse_wsg(raw)
        self.raw = raw
        self.asset_bytes = {}
        self.view = memoryview(raw)
        self.endian = self.info.endian
        self.class_start = 15
        self.class_end = self.info.off_level
        items = list_inventory(raw) if items is None else items
        self.offset = max((row["block_end"] for row in items if row["kind"] == "weapon"),
                          default=self.info.off_backpack + 12)
        self.skills = []
        for asset, offset in self.info.skills:
            level, xp, active = struct.unpack_from(self.endian + "III", self.raw, offset)
            self.skills.append({"id": asset, "level": level, "xp": xp, "active": active})
        self.ammo = []
        offset = self.info.ammo_start + 4
        for asset, tail in self.info.ammo:
            _, pool_start = _read_string(self.view, offset, self.endian)
            pool, _ = _read_string(self.view, pool_start, self.endian)
            remaining, rank = struct.unpack_from(self.endian + "fI", self.raw, tail)
            self.ammo.append({"id": asset, "pool": pool, "remaining": remaining if math.isfinite(remaining) else None, "rank": rank})
            offset = tail + 8
        stats_length, = self.numbers("I")
        self.challenge_offsets = {}
        self.challenges = {}
        if stats_length >= 10 and self.offset + stats_length <= len(raw):
            block, length, count = struct.unpack_from(self.endian + "IIH", raw, self.offset)
            if block == 3 and length == stats_length - 8 == 2 + count * 7:
                for index in range(count):
                    entry = self.offset + 10 + index * 7
                    stat_id, _, value = struct.unpack_from(self.endian + "BHi", raw, entry)
                    if self.endian == ">" and raw[entry] in (6,7):
                        stat_id = raw[entry+1]
                    key = str(stat_id)
                    if key in self.challenges:
                        self.challenges.clear()
                        self.challenge_offsets.clear()
                        break
                    self.challenges[key] = value
                    self.challenge_offsets[key] = entry + 3
        self.offset += stats_length

        self.travel_start = self.offset
        self.stations = [self.string() for _ in range(self.count())]
        self.station = self.string()
        self.travel_end = self.offset

        self.save_slot_offset = self.offset + 20
        self.save_slot, = struct.unpack_from(self.endian + "I", raw, self.save_slot_offset)
        self.offset += 32
        self.missions_start = self.offset
        self.missions = []
        for playthrough in range(self.count(20)):
            marker, = self.numbers("I")
            tracked = self.string()
            missions = []
            for _ in range(self.count()):
                asset = self.string()
                status, dlc, dlc2 = self.numbers("iii")
                objectives = []
                for _ in range(self.count()):
                    objective = self.string()
                    progress, = self.numbers("i")
                    objectives.append([objective, progress])
                missions.append({"id": asset, "status": status, "dlc": [dlc, dlc2], "objectives": objectives})
            self.missions.append({"playthrough": playthrough, "marker": marker, "tracked": tracked, "records": missions})
        self.missions_end = self.offset

        self.play_time, = self.numbers("I")
        self.string()  # save timestamp
        name_start = self.offset
        name = self.string()
        colors_start = self.offset
        colors = [raw[self.offset + i:self.offset + i + 3].hex() for i in (0, 4, 8)]
        self.offset += 12
        self.head, = self.numbers("I")
        self.appearance = name, colors, name_start, colors_start
        self.echoes = None
        try:
            self.offset += 85 if self.info.is_enhanced else 0
            for _ in range(2):
                count = self.count()
                self.offset += count * 4
            self.echoes_start = self.offset
            tables = []
            for playthrough in range(self.count(20)):
                marker, = self.numbers("I")
                records = []
                for _ in range(self.count()):
                    asset = self.string()
                    dlc, dlc2 = self.numbers("ii")
                    records.append({"id": asset, "dlc": [dlc, dlc2]})
                tables.append({"playthrough": playthrough, "marker": marker, "records": records})
            self.echoes_end = self.offset
            self.echoes = tables
        except (WsgError, struct.error):
            pass

    def count(self, maximum=5000):
        value, = self.numbers("I")
        if value > maximum:
            raise WsgError("The campaign part of this save looks damaged.")
        return value

    def string(self):
        start = self.offset
        value, self.offset = _read_string(self.view, self.offset, self.endian)
        self.asset_bytes.setdefault(value, (start, self.offset))
        return value

    def numbers(self, fmt):
        codec = struct.Struct(self.endian + fmt)
        if self.offset + codec.size > len(self.raw):
            raise WsgError("The campaign part of this save is incomplete. Choose a complete character or backup.")
        values = codec.unpack_from(self.raw, self.offset)
        self.offset += codec.size
        return values

    def revision(self):
        return hashlib.sha256(self.raw).hexdigest()

    def snapshot(self):
        return {"revision": self.revision(), "travel": {"station": self.station, "stations": self.stations.copy()},
                "missions": deepcopy(self.missions), "echoes": deepcopy(self.echoes), "head": self.head,
                "play_time": self.play_time, "save_slot": self.save_slot, "class_path": self.info.class_path,
                "skills": deepcopy(self.skills), "ammo": deepcopy(self.ammo), "challenges": self.challenges.copy()}

    def pack(self, fmt, *values):
        if any(type(value) is not int for value in values):
            raise WsgError("Campaign values must be whole numbers")
        return struct.pack(self.endian + fmt, *values)

    def asset(self, value):
        if not isinstance(value, str):
            raise WsgError("That name is not valid.")
        if value in self.asset_bytes:
            start, end = self.asset_bytes[value]
            return self.raw[start:end]
        if len(value) > 1024 or (value and not value.isprintable()):
            raise WsgError("That name is not valid.")
        if not value:
            return self.pack("i", 0)
        try:
            payload = value.encode("cp1252") + b"\0"
            return self.pack("i", len(payload)) + payload
        except UnicodeEncodeError:
            payload = (value + "\0").encode("utf-16-le" if self.endian == "<" else "utf-16-be")
            return self.pack("i", -(len(payload) // 2)) + payload

    def array(self, entries, encode, maximum=5000):
        if not isinstance(entries, list) or len(entries) > maximum:
            raise WsgError("The campaign list is not valid.")
        return self.pack("I", len(entries)) + b"".join(map(encode, entries))

    def mission(self, row):
        return (self.asset(row["id"]) + self.pack("iii", row["status"], *row["dlc"])
                + self.array(row["objectives"], lambda pair: self.asset(pair[0]) + self.pack("i", pair[1])))

    def tables(self, entries, is_missions):
        def encode(table):
            prefix = self.pack("I", table["marker"])
            if is_missions:
                return prefix + self.asset(table["tracked"]) + self.array(table["records"], self.mission)
            return prefix + self.array(table["records"], lambda row: self.asset(row["id"]) + self.pack("ii", *row["dlc"]))
        return self.array(entries, encode, 20)

    def pool(self, row):
        amount = row["remaining"]
        if type(amount) not in (int, float) or not math.isfinite(amount) or not 0 <= amount <= 0xFFFFFFFF:
            raise WsgError("Ammo must be zero or more.")
        return (self.asset(row["id"]) + self.asset(row["pool"])
                + struct.pack(self.endian + "f", amount) + self.pack("I", row["rank"]))

    def apply(self, changes):
        if changes.get("revision") != self.revision():
            raise WsgError("This save changed. Open Campaign again to see the latest version.")
        current = self.snapshot()
        edits = []
        travel = changes.get("travel", current["travel"])
        if travel != current["travel"]:
            payload = self.array(travel["stations"], self.asset) + self.asset(travel["station"])
            edits.append((self.travel_start, self.travel_end, payload))
        for key in ("missions", "echoes"):
            if key in changes and changes[key] != current[key]:
                if current[key] is None:
                    raise WsgError("This save has no ECHO logs to edit.")
                edits.append((getattr(self, f"{key}_start"), getattr(self, f"{key}_end"),
                              self.tables(changes[key], key == "missions")))
        for key, offset in (("head", self.appearance[3] + 12), ("play_time", self.missions_end),
                            ("save_slot", self.save_slot_offset)):
            if key in changes and changes[key] != current[key]:
                edits.append((offset, offset + 4, self.pack("I", changes[key])))
        if "skills" in changes and changes["skills"] != current["skills"]:
            payload = self.array(changes["skills"], lambda row:
                                 self.asset(row["id"]) + self.pack("III", row["level"], row["xp"], row["active"]), 512)
            edits.append((self.info.skill_start, self.info.skill_end, payload))
        if "ammo" in changes and changes["ammo"] != current["ammo"]:
            payload = self.array(changes["ammo"], self.pool, 64)
            edits.append((self.info.ammo_start, self.info.ammo_end, payload))
        if "class_path" in changes and changes["class_path"] != self.info.class_path:
            if changes["class_path"] not in CLASSES:
                raise WsgError("Choose one of the four Borderlands Vault Hunters")
            edits.append((self.class_start, self.class_end, self.asset(changes["class_path"])))
        if "challenges" in changes:
            if changes["challenges"].keys() != self.challenges.keys():
                raise WsgError("The challenge counters do not match this save.")
            for key, value in changes["challenges"].items():
                if value != self.challenges[key]:
                    offset = self.challenge_offsets[key]
                    edits.append((offset, offset + 4, self.pack("i", value)))
        result = self.raw
        for start, end, payload in sorted(edits, reverse=True):
            result = result[:start] + payload + result[end:]
        parsed = Campaign(result).snapshot()
        expected = deepcopy({key: value for key, value in changes.items() if key != "revision"})
        for row in expected.get("ammo", []):
            if row["remaining"] is not None:
                row["remaining"], = struct.unpack("<f", struct.pack("<f", row["remaining"]))
        if any(parsed[key] != value for key, value in expected.items()):
            raise WsgError("The campaign changes did not pass their check. Nothing was changed.")
        return result


@lru_cache(maxsize=1)
def campaign_catalog():
    data = json.loads((Path(__file__).parent / "data" / "bl1_campaign.json").read_text(encoding="utf-8"))
    from .bl1_hunter_mod import PASSIVES
    data["passives"] = PASSIVES
    return {**data, "classes": CLASSES}


TRANSFER_SECTIONS = ("missions", "travel", "echoes", "skills", "ammo", "challenges")


def merge_missing(key,previous,incoming):
    """Keep the destination's values, markers, tracking and current location."""
    target=deepcopy(previous)
    def extend(rows,extra,identify):
        existing={identify(r).casefold() for r in rows}
        for r in extra:
            name=identify(r).casefold()
            if name not in existing:
                rows.append(deepcopy(r))
                existing.add(name)
    if key=="travel":
        extend(target["stations"],incoming["stations"],lambda name:name)
    elif key in ("missions","echoes"):
        for table in incoming:
            slot=table["playthrough"]
            if type(slot) is not int or not 0<=slot<=len(target):
                raise WsgError("Missing playthroughs can't be merged. Add the earlier one first.")
            if slot==len(target):
                if slot>=2:
                    raise WsgError("Only normal playthroughs can be added when merging.")
                target.append({"playthrough":slot,"marker":slot,"records":[],
                               **({"tracked":"None"} if key=="missions" else {})})
            extend(target[slot]["records"],table["records"],lambda row:row["id"])
    else:
        raise WsgError("Merge supports missions, travel and ECHO logs only.")
    return target


def transfer_preview(current, record, selected=None, revision=None, merge=False):
    """Check a partial section replacement in memory without changing either file."""
    if revision and revision != current.revision():
        raise WsgError("The character changed. Open Campaign again before copying anything.")
    if not isinstance(record, dict) or record.get("format") != "vault-save-studio-bl1-campaign":
        raise WsgError("Choose a Borderlands campaign file exported by Studio, or a PC character.")
    if selected is None:
        selected = TRANSFER_SECTIONS[:3]
    if not selected or any(k not in TRANSFER_SECTIONS for k in selected):
        raise WsgError("Choose at least one campaign section.")
    previous = current.snapshot()
    changes, counts, skipped = {}, {}, []

    def count(key, value):
        if key in ("missions", "echoes"):
            return sum(len(table["records"]) for table in value)
        return len(value["stations"]) if key == "travel" else len(value)

    for key in selected:
        incoming = record.get(key)
        if incoming is None or previous[key] is None:
            skipped.append(key)
            continue
        if not isinstance(incoming, type(previous[key])):
            raise WsgError(f"The {key} section is not valid.")
        if key == "skills" and str(record.get("class_path", "")).casefold() != current.info.class_path.casefold():
            raise WsgError("Skills can only be copied to the same Vault Hunter. Deselect skills to copy the rest.")
        if key == "challenges" and not incoming:
            skipped.append(key)
            continue
        if merge:
            try:
                incoming=merge_missing(key,previous[key],incoming)
            except (KeyError,IndexError,TypeError,AttributeError) as exc:
                raise WsgError("One of the selected sections is not valid.") from exc
        changes[key] = incoming
    if not changes:
        raise WsgError("None of the selected sections are available in both files.")
    try:
        current.apply({"revision":current.revision(), **changes})
        for key, value in changes.items():
            counts[key] = [count(key, previous[key]), count(key, value)]
    except (KeyError, TypeError, IndexError, AttributeError, struct.error, OverflowError) as exc:
        raise WsgError("One of the selected sections is incomplete.") from exc
    return {"ok":True, "changes":changes, "counts":counts, "skipped":skipped}

