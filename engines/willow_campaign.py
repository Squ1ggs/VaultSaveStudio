"""Campaign editing for the native BL2 and TPS character records."""

import hashlib
import json
import math
import re
import struct
from functools import lru_cache
from pathlib import Path

from engines.willow_codec import WillowCodec as BaseApp
from engines.willow_wire import read_protobuf, write_protobuf
from engines.willow_wire import BorderlandsError
from engines.willow_wire import read_repeated_protobuf_value, write_repeated_protobuf_value


@lru_cache(maxsize=2)
def catalog(game):
    return json.loads((Path(__file__).parent / "data" / f"{game}_campaign.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=2)
def skill_trees(game):
    path = Path(__file__).parent / "data" / f"{game}_skill_trees.json"
    return json.loads(path.read_text(encoding="utf-8"))


_RAW_LOCKED = {1, 6, 8, 11, 15, 16, 17, 18, 19, 29, 35, 41, 53, 54, 57}


def _raw_field(key, values):
    wire = values[0][0]
    writable = wire == 0 and len(values) == 1 and key not in _RAW_LOCKED and type(values[0][1]) is int
    return {
        "field": key,
        "count": len(values),
        "wire": wire,
        "value": str(values[0][1]) if wire != 2 else str(sum(len(entry[1]) for entry in values)) + " bytes",
        "number": values[0][1] if writable else None,
        "writable": writable,
    }


def val(message, field, default=0):
    return message.get(field, [[0, default]])[0][1]


def text(message, field):
    return val(message, field, b"").decode("utf-8", errors="replace")


def player_skill_tree(player, game):
    return skill_trees(game).get(text(player, 1).partition(".")[0].casefold())


def native_skill_rows(tree):
    for branch, (group, tiers) in enumerate((tree or {}).get("branches", [])):
        for tier, (minimum, cells) in enumerate(tiers, 1):
            for column, asset, name, cap in cells:
                yield {"asset": asset, "name": name, "group": group, "cap": cap,
                       "branch": branch, "tier": tier, "column": column, "minimum": minimum}


def records(message, field):
    return [read_protobuf(data) for _, data in message.get(field, [])]


def store(message, field, rows):
    message[field] = [[2, write_protobuf(row)] for row in rows]


def label(asset):
    return re.sub(r"_+|(?<=[a-z])(?=[A-Z])", " ", asset.rsplit(".", 1)[-1].removeprefix("Skill_"))


def integer(value, minimum=0, maximum=2147483647):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"Enter a whole number between {minimum} and {maximum}.")
    return value


def string(value):
    if not isinstance(value, str) or len(value) > 512 or (value and not value.isprintable()):
        raise ValueError("Enter a valid ID.")
    return value.encode("utf-8")


def set_value(message, key, value, wire=0):
    message[key] = [[wire, value]]


def mission(row):
    objectives = []
    for wire, data in row.get(5, []):
        objectives.extend(read_repeated_protobuf_value(data, 0) if wire == 2 else [data])
    return {"asset": text(row, 1), "status": val(row, 2), "objectives": objectives,
            "reward": bool(val(row, 8)), "stage": val(row, 11)}


def travel(message, list_field, last_field):
    return {"stations": [value.decode("utf-8", errors="replace") for _, value in message.get(list_field, [])],
            "last": text(message, last_field)}


def set_travel(message, list_field, last_field, edit):
    if not isinstance(edit["stations"], list) or len(edit["stations"]) > 1000:
        raise ValueError("Too many fast travel stations.")
    message[list_field] = [[2, name] for name in dict.fromkeys(map(string, edit["stations"])) if name]
    set_value(message, last_field, string(edit["last"]), 2)


class Campaign:
    def __init__(self, raw, game, app):
        if raw[:3] == b"WSG" and raw[7:11] == b"PLYR":
            raise ValueError("This is a Borderlands 1 character. Choose Borderlands on the left to open it.")
        self.player = read_protobuf(BaseApp.unwrap_player_data(raw))
        self.game = game
        if game == 'bl2':
            self.raw_bl2 = raw
        if game == 'tps':
            self.raw_tps = raw
        self.app = app
        self.revision = hashlib.sha256(raw).hexdigest()
        self.tables = records(self.player, 18)
        self.catalog = catalog(game)
        self.skill_tree = player_skill_tree(self.player, game)

    def challenge_data(self):
        raw = val(self.player, 15, b"")
        return self.app.unwrap_challenges(raw) if raw else None

    def skills(self):
        saved = {}
        for row in records(self.player, 8):
            asset = text(row, 1)
            saved.setdefault(asset.casefold(), (asset, val(row, 2)))
        result = []
        for skill in native_skill_rows(self.skill_tree):
            native_asset = skill["asset"]
            asset, rank = saved.pop(native_asset.casefold(), (native_asset, 0))
            result.append({**skill, "asset": asset, "rank": rank, "max": max(rank, skill["cap"])})
        for key, (asset, rank) in saved.items():
            group = label(asset.split(".")[-2]) if "." in asset else "Other"
            cap = 1 if group.casefold().replace(" ", "") == "actionskill" else 5
            name, group, cap = self.catalog["skills"].get(key, [label(asset), group, cap])
            result.append({"asset": asset, "rank": rank, "name": name, "group": group,
                           "cap": cap, "max": max(rank, cap)})
        return result

    def snapshot(self):
        challenges = []
        try:
            challenge_data = self.challenge_data()
        except (BorderlandsError, ValueError, struct.error):
            challenge_data = None
        for row in (challenge_data or {}).get("challenges", []):
            info = self.app.challenges.get(row["id"])
            if info and info.levels and row["total_value"] >= row["previous_value"]:
                challenges.append({"id": row["id"], "name": info.name, "group": info.category.name,
                                   "goal": info.levels[-1], "progress": row["total_value"] - row["previous_value"]})
        pools = []
        for row in records(self.player, 11):
            amount, = struct.unpack("<f", struct.pack("<I", val(row, 3)))
            if math.isfinite(amount):
                pools.append({"asset": text(row, 1), "amount": amount, "rank": val(row, 4)})
        completed, active = val(self.player, 7), val(self.player, 49)
        if self.game == "bl2":
            from .bl2_hybrid import counters
            completed, active = counters(self.player)
        return {
            "revision": self.revision, "game": self.game,
            "region_stages": [{"id":i,"asset":text(row,1),"stage":val(row,2),"run":val(row,5),
                               "pack":val(row,4)}
                              for i,row in enumerate(records(self.player,29))
                              if text(row,1) and len(row.get(2,[]))==1 and row[2][0][0]==0
                              and 0<=val(row,2)<=2147483647],
            "raw_fields": [_raw_field(key, values) for key, values in sorted(self.player.items()) if values],
            "playthrough": active, "completed": completed,
            "points": val(self.player, 4), "xp": val(self.player, 3), "save_slot": val(self.player, 20),
            "missions": [{"label": index, "tracked": text(row, 2),
                          "records": [mission(record) for record in records(row, 3)],
                          **({"travel": travel(row, 7, 8)} if self.game == "tps" else {})}
                         for index, row in enumerate(self.tables)],
            "travel": travel(self.player, 16, 17) if self.game == "bl2" else None,
            "skill_class": self.skill_tree["name"] if self.skill_tree else "",
            "skills": self.skills(), "pools": pools, "challenges": challenges,
            "catalog": {key: self.catalog[key] for key in ("missions", "stations")},
        }

    def apply_missions(self, index, changes):
        index = integer(index, 0, len(self.tables) - 1)
        table = self.tables[index]
        missions = records(table, 3)
        by_asset = {text(row, 1).casefold(): row for row in missions}
        if len(by_asset) != len(missions):
            raise ValueError("This playthrough lists the same mission twice, so it can't be edited.")
        removed = {row.casefold() for row in changes.get("remove", [])}
        missions = [row for row in missions if text(row, 1).casefold() not in removed]
        for change in changes.get("updates", []):
            asset = string(change["asset"])
            key = change["asset"].casefold()
            if key in removed:
                raise ValueError("Each mission can only be changed once at a time.")
            if key not in by_asset:
                model = self.catalog["missions"].get(change["asset"])
                if model is None:
                    raise ValueError("Choose a mission from this game.")
                row = {1: [[2, asset]], 2: [[0, 1]], 3: [[0, model[2]]],
                       4: [[0, model[3]]], 6: [[0, 0]], 8: [[0, 0]], 10: [[0, 0]], 11: [[0, model[4]]]}
                missions.append(row)
                by_asset[key] = row
            row = by_asset[key]
            set_value(row, 2, integer(change["status"], 0, 255))
            objectives = change["objectives"]
            if not isinstance(objectives, list) or len(objectives) > 256:
                raise ValueError("Too many mission objectives.")
            set_value(row, 5, write_repeated_protobuf_value([integer(value) for value in objectives], 0), 2)
            set_value(row, 8, int(bool(change["reward"])))
            set_value(row, 11, integer(change["stage"]))
        if "tracked" in changes or text(table, 2).casefold() in removed:
            tracked = changes.get("tracked", "")
            if tracked and tracked.casefold() not in {text(row, 1).casefold() for row in missions}:
                raise ValueError("Choose a mission from this playthrough to track.")
            set_value(table, 2, string(tracked), 2)
            if self.game != "bl2" and index == val(self.player, 49):
                set_value(self.player, 37, string(tracked), 2)
        if changes.get("updates") or removed:
            store(table, 3, missions)

    def apply_skills(self, changes):
        rows = records(self.player, 8)
        options = {row["asset"]: row for row in self.skills()}
        if not isinstance(changes, dict) or changes.keys() - options.keys():
            raise ValueError("Choose a skill from this character's tree.")
        saved = {}
        for row in rows:
            saved.setdefault(text(row, 1).casefold(), []).append(row)
        edits = []
        spent = 0
        for asset, value in changes.items():
            option = options[asset]
            rank = integer(value, 0, option["max"])
            matching = saved.get(asset.casefold(), [])
            if len(matching) > 1:
                raise ValueError(f"{option["name"]} appears more than once in this save.")
            if rank != option["rank"]:
                edits.append((asset, rank, matching))
                spent += rank - option["rank"]
        points = val(self.player, 4) - spent
        if points < 0:
            raise ValueError("This build spends more skill points than the character has available.")
        if not edits:
            return
        for asset, rank, matching in edits:
            if matching:
                set_value(matching[0], 2, rank)
            else:
                rows.append({1: [[2, string(asset)]], 2: [[0, rank]], 3: [[0, 0]], 4: [[0, 0]]})
        set_value(self.player, 4, integer(points))
        store(self.player, 8, rows)

    def apply(self, changes):
        if self.revision != changes["revision"]:
            raise ValueError("This save changed. Open Campaign again to see the latest version.")
        if "bl2_hybrid" in changes:
            if set(changes) != {"revision", "bl2_hybrid"}:
                raise ValueError("Apply hybrid changes on their own.")
            from .bl2_hybrid import apply
            return apply(self, changes["bl2_hybrid"])
        if "tps_hybrid" in changes:
            if set(changes) != {"revision", "tps_hybrid"}:
                raise ValueError("Apply hybrid changes on their own.")
            from .tps_hybrid import apply
            return apply(self, changes["tps_hybrid"])
        if "copy_playthrough" in changes:
            if set(changes) != {"revision","copy_playthrough"}:
                raise ValueError("Apply your other changes before copying a playthrough.")
            direction = re.fullmatch(r"([012])-to-([012])", changes["copy_playthrough"])
            if not direction:
                raise ValueError("Choose two normal playthroughs.")
            src, dst = map(int, direction.groups())
            if src == dst or max(src,dst)>=len(self.tables) or not self.tables[src].get(3):
                raise ValueError("Choose a playthrough that has progress, and a different one to replace.")
            source, target = self.tables[src], self.tables[dst]
            if target.get(4):
                raise ValueError("Claim the waiting mission rewards in that playthrough before you replace it.")
            for key in (2,3):
                if key in source:
                    target[key] = source[key]
                else:
                    target.pop(key,None)
            self.player[18][dst] = [2,write_protobuf(target)]
            if self.game=="tps" and val(self.player,49)==dst:
                set_value(self.player,37,string(text(target,2)),2)
            return self.app.wrap_player_data(write_protobuf(self.player))
        if "region_stages" in changes:
            allowed = {r["id"] for r in self.snapshot()["region_stages"]}
            seen = set()
            for key, stage in changes["region_stages"].items():
                index=int(key)
                if index not in allowed or index in seen:
                    raise ValueError("Each region can only be changed once at a time.")
                seen.add(index)
                row=read_protobuf(self.player[29][index][1])
                set_value(row,2,integer(stage))
                encoded=write_protobuf(row)
                if row!=read_protobuf(encoded):
                    raise ValueError("The region levels did not pass their check. Nothing was changed.")
                self.player[29][index][1]=encoded
        for index, edit in changes.get("missions", {}).items():
            self.apply_missions(int(index), edit)
        for index, edit in changes.get("travel", {}).items():
            if self.game == "tps":
                table = self.tables[integer(int(index), 0, len(self.tables) - 1)]
                set_travel(table, 7, 8, edit)
            else:
                set_travel(self.player, 16, 17, edit)
        if "missions" in changes or (self.game == "tps" and "travel" in changes):
            store(self.player, 18, self.tables)
        if "skills" in changes:
            self.apply_skills(changes["skills"])
        if "pools" in changes:
            rows = records(self.player, 11)
            pending = dict(changes["pools"])
            for row in rows:
                asset = text(row, 1)
                if asset in pending:
                    amount = pending.pop(asset)
                    if type(amount) not in (int, float) or not math.isfinite(amount) or not 0 <= amount <= 2147483647:
                        raise ValueError("Ammo must be zero or more.")
                    bits, = struct.unpack("<I", struct.pack("<f", amount))
                    set_value(row, 3, bits, 5)
            if pending:
                raise ValueError("Choose an ammo type this character has.")
            store(self.player, 11, rows)
        if "raw_fields" in changes:
            pending = dict(changes["raw_fields"])
            for key, value in pending.items():
                field = integer(int(key), 1, 512)
                row = next((item for item in self.snapshot()["raw_fields"] if item["field"] == field), None)
                if row is None or not row["writable"]:
                    raise ValueError("That value can't be edited on this character.")
                set_value(self.player, field, integer(int(value), 0, 2147483647))
        if "challenges" in changes:
            data = self.challenge_data()
            pending = dict(changes["challenges"])
            for row in (data or {}).get("challenges", []):
                key = str(row["id"])
                if key in pending:
                    row["total_value"] = integer(pending.pop(key), 0, 0xFFFFFFFF - row["previous_value"]) + row["previous_value"]
            if pending:
                raise ValueError("Choose a challenge from this save.")
            if data is not None:
                set_value(self.player, 15, self.app.wrap_challenges(data), 2)
        if self.game == "bl2" and ("completed" in changes or "playthrough" in changes):
            from .bl2_hybrid import counters, set_counters
            completed, active = counters(self.player)
            if "completed" in changes:
                completed = integer(changes["completed"], 0, max(2,len(self.tables)-1))
            if "playthrough" in changes:
                active = integer(changes["playthrough"], 0, max(2,len(self.tables)-1))
            set_counters(self.player, completed, active)
        for key, field, maximum in (("xp", 3, 2147483647), ("save_slot", 20, 2147483647),
                                    ("completed", 7, 2), ("playthrough", 49, 2)):
            if self.game == "bl2" and key in ("completed","playthrough"):
                continue
            if key in changes:
                number = integer(changes[key], 0, maximum)
                if key == "playthrough":
                    if number > val(self.player, 7):
                        raise ValueError("Unlock this playthrough before making it active.")
                    if number < len(self.tables):
                        set_value(self.player, 37, string(text(self.tables[number], 2)), 2)
                set_value(self.player, field, number)
        return self.app.wrap_player_data(write_protobuf(self.player))
