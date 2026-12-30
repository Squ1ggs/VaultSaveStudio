"""Edit campaign records already carried by BL3 and Wonderlands PC saves."""

import hashlib
import math
import re
from pathlib import Path

from .common import PatchResult
from .gvas_oak import GvasFile, is_profile_sg_type


def display_name(asset):
    stem = asset.rsplit("/", 1)[-1].split(".", 1)[0]
    stem = re.sub(r"^(?:Mission|FTS|Challenge|Skill|Ability|EchoLog)_", "", stem, flags=re.I)
    return re.sub(r"_+|(?<=[a-z])(?=[A-Z])", " ", stem).strip() or asset


def skill_tree_name(asset):
    tree = display_name(asset.split(":", 1)[0])
    return re.sub(r"^Ability Tree (?:Branch )?", "", tree, flags=re.I).strip() or tree


def skill_label(asset):
    tree = skill_tree_name(asset)
    detail = asset.split(":", 1)[-1] if ":" in asset else ""
    if not detail:
        return tree
    tier_match = re.search(r"TierData(?:_(\d+))?", detail)
    tier = int(tier_match.group(1)) + 2 if tier_match and tier_match.group(1) else 1
    kind = "Wing augment" if "WingItems" in detail else "Augment" if "Augment" in detail else "Skill"
    item_match = re.search(r"(?:Ability|Augment)(?:_(\d+))?$", detail)
    suffix = item_match.group(1) if item_match and item_match.group(1) is not None else ""
    item = f" {suffix}" if suffix else ""
    lane = "main" if detail.startswith("Tiers_") else "extra"
    slot = "items" if ".Items_" in detail or detail.startswith("Items_") else "direct"
    return f"{tree} · tier {tier} · {kind}{item} · {lane} {slot}"


def number(value, low=0, high=2147483647):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"Enter a whole number between {low} and {high}.")
    return value


def index_rows(rows, attribute):
    indexed = {}
    for index, row in enumerate(rows):
        asset = getattr(row, attribute)
        if asset:
            indexed[f"{index}:{asset}"] = row
    return indexed


class Campaign:
    def __init__(self, path, game, character_cls):
        self.game = game
        raw = path.read_bytes()
        self.gvas = GvasFile(path, raw=raw)
        if is_profile_sg_type(self.gvas.sg_type):
            raise ValueError("Choose a character save to edit its campaign.")
        self.char = character_cls.FromString(self.gvas.protobuf)
        self.revision = hashlib.sha256(raw).hexdigest()
        self.mission_tables = self.char.mission_playthroughs_data
        self.travel_tables = self.char.active_travel_stations_for_playthrough
        self.last_stations = self.char.last_active_travel_station_for_playthrough
        self.last_overworld = getattr(self.char, "last_overworld_travel_station_for_playthrough", None)
        self.skills = index_rows(self.char.ability_data.tree_item_list, "item_asset_path")
        self.pools = index_rows(self.char.resource_pools, "resource_path")
        self.challenges = index_rows(self.char.challenge_data, "challenge_class_path")
        self.echoes = index_rows(self.char.unlocked_echo_logs, "echo_log_path")

    def snapshot(self):
        missions = []
        mission_catalog = {}
        station_catalog = {}
        count = max(1, len(self.mission_tables), len(self.travel_tables), len(self.last_stations))
        if self.last_overworld is not None:
            count = max(count, len(self.last_overworld))
        count = min(count, 2 if self.game == "bl3" else 1)
        for index in range(count):
            table = self.mission_tables[index] if index < len(self.mission_tables) else None
            stations = []
            blocked = []
            if index < len(self.travel_tables):
                for row in self.travel_tables[index].active_travel_stations:
                    asset = row.active_travel_station_name
                    if not asset:
                        continue
                    if row.blacklisted:
                        blocked.append(asset)
                    else:
                        stations.append(asset)
                        station_catalog[asset] = display_name(asset)
            last = self.last_stations[index] if index < len(self.last_stations) else ""
            overworld = self.last_overworld[index] if self.last_overworld is not None and index < len(self.last_overworld) else ""
            records = []
            for row in table.mission_list if table is not None else ():
                asset = row.mission_class_path
                if not asset:
                    continue
                records.append({"asset": asset, "status": row.status, "objectives": list(row.objectives_progress),
                                "viewed": row.has_been_viewed_in_log, "kickoff": row.kickoff_played,
                                "objective_set": row.active_objective_set_path})
                mission_catalog.setdefault(asset, [display_name(asset), len(row.objectives_progress)])
            entry = {"tracked": table.tracked_mission_class_path if table is not None else "", "records": records,
                     "travel": {"last": last, "stations": stations, "blocked": blocked}}
            if self.last_overworld is not None:
                entry["travel"]["overworld"] = overworld
            missions.append(entry)
        return {"game": self.game, "revision": self.revision, "playthrough": self.char.last_play_through_index,
                "play_seconds": self.char.time_played_seconds,
                "vehicles": [v.loadout_save_name or "Loadout "+str(i+1)
                             for i,v in enumerate(self.char.vehicle_loadouts)] if self.game=="bl3" else [],
                "vehicle_index": self.char.vehicle_last_loadout_index,
                "completed": self.char.playthroughs_completed, "save_slot": self.char.save_game_id,
                "xp": self.char.experience_points, "points": self.char.ability_data.ability_points,
                "missions": missions,
                "skills": [{"id": key, "asset": row.item_asset_path,
                            "name": skill_label(row.item_asset_path).removeprefix(skill_tree_name(row.item_asset_path) + " · "),
                            "group": skill_tree_name(row.item_asset_path),
                            "rank": row.points, "max": max(row.points, row.max_points)}
                           for key, row in self.skills.items()
                           if row.points >= 0 and row.max_points >= 0 and (row.max_points > 0 or row.points > 0)],
                "pools": [{"id": key, "asset": row.resource_path, "amount": row.amount}
                          for key, row in self.pools.items() if math.isfinite(row.amount)],
                "challenges": [{"id": key, "asset": row.challenge_class_path,
                                "name": display_name(row.challenge_class_path), "progress": row.progress_counter,
                                "completed": row.currently_completed, "active": row.is_active}
                               for key, row in self.challenges.items()],
                "echoes": [{"id": key, "asset": row.echo_log_path, "name": display_name(row.echo_log_path),
                            "seen": row.has_been_seen_in_log} for key, row in self.echoes.items()],
                "catalog": {"stations": station_catalog, "missions": mission_catalog}}

    def playthrough_index(self, index):
        return number(int(index), 0, 1 if self.game == "bl3" else 0)

    def edit_missions(self, index, edit, source):
        while len(self.mission_tables) <= index:
            self.mission_tables.add()
        target = self.mission_tables[index]
        removed = set(edit.get("remove", []))
        rows = {row.mission_class_path: row for row in target.mission_list}
        if len(rows) != len(target.mission_list):
            raise ValueError("This playthrough lists the same mission twice, so it can't be edited.")
        for change in edit.get("updates", []):
            asset = change["asset"]
            if asset in removed or asset not in source:
                raise ValueError("Choose a mission present in this save.")
            row = rows.get(asset)
            if row is None:
                row = target.mission_list.add()
                row.ParseFromString(source[asset])
                rows[asset] = row
            if change["status"] != row.status:
                row.status = number(change["status"], 0, 4)
            values = [number(value, -2147483648) for value in change["objectives"]]
            if len(values) > 256:
                raise ValueError("Too many mission objectives.")
            row.objectives_progress[:] = values
            row.has_been_viewed_in_log = bool(change["viewed"])
            row.kickoff_played = bool(change["kickoff"])
            objective_set = change["objective_set"]
            if objective_set and not self.asset_path(objective_set):
                raise ValueError("That objective is not valid.")
            row.active_objective_set_path = objective_set
        for i in range(len(target.mission_list) - 1, -1, -1):
            if target.mission_list[i].mission_class_path in removed:
                del target.mission_list[i]
        tracked = edit.get("tracked", target.tracked_mission_class_path)
        if tracked in removed:
            tracked = ""
        if tracked and tracked not in rows and tracked != target.tracked_mission_class_path:
            raise ValueError("Choose a mission present in this playthrough.")
        target.tracked_mission_class_path = tracked

    @staticmethod
    def asset_path(asset):
        return isinstance(asset, str) and len(asset) <= 1024 and bool(re.fullmatch(r"/[\w./-]+", asset))

    def edit_travel(self, index, edit, known):
        requested = list(dict.fromkeys(edit["stations"]))
        if len(requested) > 3000 or any(name not in known and not self.asset_path(name) for name in requested):
            raise ValueError("Choose stations from the list, or enter a valid station ID.")
        last = edit["last"]
        current = self.last_stations[index] if index < len(self.last_stations) else ""
        if last and last not in requested and last != current:
            raise ValueError("Unlock a station before setting it as the last visited station.")
        while len(self.travel_tables) <= index:
            self.travel_tables.add()
        rows = self.travel_tables[index].active_travel_stations
        wanted = set(requested)
        for i in range(len(rows) - 1, -1, -1):
            row = rows[i]
            if row.active_travel_station_name and row.active_travel_station_name not in wanted and not row.blacklisted:
                del rows[i]
        active = {row.active_travel_station_name for row in rows if not row.blacklisted}
        blocked = {row.active_travel_station_name: row for row in rows if row.blacklisted}
        for name in requested:
            if name in active:
                continue
            if name in blocked:
                blocked[name].blacklisted = False
            else:
                rows.add(active_travel_station_name=name)
        while len(self.last_stations) <= index:
            self.last_stations.append("")
        self.last_stations[index] = last
        if "overworld" in edit:
            if self.last_overworld is None:
                raise ValueError("This save has no separate overworld location.")
            overworld = edit["overworld"]
            if overworld and overworld not in self.last_overworld and not self.asset_path(overworld):
                raise ValueError("Enter a valid overworld station ID.")
            if overworld or index < len(self.last_overworld):
                while len(self.last_overworld) <= index:
                    self.last_overworld.append("")
                self.last_overworld[index] = overworld

    def copy_playthrough(self, direction):
        if self.game != "bl3" or direction not in ("0-to-1", "1-to-0"):
            raise ValueError("Choose a Borderlands 3 playthrough to copy.")
        source = int(direction[0])
        destination = 1 - source
        if source >= len(self.mission_tables):
            raise ValueError("The playthrough you're copying from has no missions.")
        for group in (self.mission_tables, self.travel_tables, self.char.game_state_save_data_for_playthrough):
            if source >= len(group):
                continue
            while len(group) <= max(source, destination):
                group.add()
            group[destination].CopyFrom(group[source])
        while len(self.last_stations) <= max(source, destination):
            self.last_stations.append("")
        self.last_stations[destination] = self.last_stations[source]
        if destination == 1:
            self.char.playthroughs_completed = max(1, self.char.playthroughs_completed)

    def apply(self, changes):
        if self.revision != changes["revision"]:
            raise ValueError("This save changed. Open Campaign again to see the latest version.")
        if "copy_playthrough" in changes:
            self.copy_playthrough(changes["copy_playthrough"])
        known = {row.active_travel_station_name for table in self.travel_tables for row in table.active_travel_stations}
        source = {}
        if "missions" in changes:
            for table in self.mission_tables:
                for row in table.mission_list:
                    source.setdefault(row.mission_class_path, row.SerializeToString())
        for key, edit in changes.get("missions", {}).items():
            self.edit_missions(self.playthrough_index(key), edit, source)
        for key, edit in changes.get("travel", {}).items():
            self.edit_travel(self.playthrough_index(key), edit, known)
        spent = 0
        for key, value in changes.get("skills", {}).items():
            row = self.skills[key]
            rank = number(value, 0, max(row.points, row.max_points))
            spent += rank - row.points
            row.points = rank
        if spent:
            points = self.char.ability_data.ability_points - spent
            if points < 0:
                raise ValueError("There are too few unspent skill points for these edits.")
            self.char.ability_data.ability_points = number(points)
        for key, amount in changes.get("pools", {}).items():
            if type(amount) not in (int, float) or not math.isfinite(amount) or not 0 <= amount <= 2147483647:
                raise ValueError("The amount must be zero or more.")
            self.pools[key].amount = amount
        for key, value in changes.get("challenges", {}).items():
            row = self.challenges[key]
            row.progress_counter = number(value["progress"], -2147483648)
            row.currently_completed = bool(value["completed"])
            row.is_active = bool(value["active"])
        for key, seen in changes.get("echoes", {}).items():
            self.echoes[key].has_been_seen_in_log = bool(seen)
        if "play_seconds" in changes:
            self.char.time_played_seconds = number(changes["play_seconds"], 0, 0xffffffff)
        if "vehicle_index" in changes:
            if self.game!="bl3" or not self.char.vehicle_loadouts:
                raise ValueError("Choose a saved Borderlands 3 vehicle.")
            self.char.vehicle_last_loadout_index = number(changes["vehicle_index"],0,len(self.char.vehicle_loadouts)-1)
        if "save_slot" in changes:
            self.char.save_game_id = number(changes["save_slot"], 0, 0xFFFFFFFF)
        if "playthrough" in changes:
            active = self.playthrough_index(changes["playthrough"])
            if active >= len(self.mission_tables) or active > self.char.playthroughs_completed:
                raise ValueError("Choose an unlocked playthrough that has missions.")
            self.char.last_play_through_index = active


def character_class(game):
    if game == "bl3":
        from .bl3 import OakSave_pb2
    else:
        from .ttwl import OakSave_pb2
    return OakSave_pb2.Character


def read(path, game):
    return Campaign(Path(path), game, character_class(game)).snapshot()


def apply(path, game, changes):
    try:
        campaign = Campaign(path, game, character_class(game))
        campaign.apply(changes)
        encoded = campaign.char.SerializeToString()
        if encoded != campaign.gvas.protobuf:
            campaign.gvas.write(path, encoded)
            return PatchResult(True, ["Updated campaign"])
        return PatchResult(True)
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        return PatchResult(False, error=str(exc))
