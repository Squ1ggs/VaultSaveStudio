"""TPS hybrid saves. Extra playthroughs keep TVHM counters and use mission stage 497."""
from collections import Counter
from functools import lru_cache
import json
from pathlib import Path

from . import bl2 as _bl2  # noqa: F401  # vendored borderlands on sys.path
from .willow_campaign import (BaseApp, Campaign, catalog, mission, read_protobuf,
                              records, set_value, string, text, val, write_protobuf)

READY = "GD_Co_ToroToro.M_ToroToro"


@lru_cache(maxsize=1)
def template():
    return json.loads((Path(__file__).parent / "data" / "tps_hybrid.json").read_text("utf8"))


def decode_fields(payload):
    row = {}
    for key, entries in payload.items():
        decoded = []
        for wire, value in entries:
            if isinstance(value, str):
                value = bytes.fromhex(value)
            decoded.append([wire, value])
        row[int(key)] = decoded
    return row


def save_platform(raw):
    try:
        BaseApp.unwrap_player_data(raw)
    except Exception as exc:
        raise ValueError("Open a Pre-Sequel character from PC or Xbox first.") from exc
    return "xbox" if raw[:3] == b"WSG" else "pc"


def boost_table():
    ref = template()
    table = decode_fields(ref["table_fields"])
    table[3] = []
    known = catalog("tps")["missions"]
    for item in ref["missions"]:
        if item["asset"] not in known:
            raise ValueError("A mission could not be found: " + item["asset"])
        table[3].append([2, write_protobuf(decode_fields(item["fields"]))])
    return table


def ready_row():
    return next(decode_fields(item["fields"]) for item in template()["missions"] if item["asset"] == READY)


def ensure_base_tables(model):
    """Copy the latest playthrough forward until the three normal tables exist."""
    if not model.player.get(18):
        raise ValueError("This save has no missions for that playthrough.")
    while len(model.player[18]) < 3:
        wire, payload = model.player[18][-1]
        model.player[18].append([wire, payload])
    model.tables = records(model.player, 18)


def prepare_boost(model):
    if len(model.tables) > 3:
        raise ValueError("This save already has an extra playthrough. It was left alone.")
    ensure_base_tables(model)
    model.player[18].append([2, write_protobuf(boost_table())])
    regions = model.player.setdefault(29, [])
    seen = Counter()
    stage = template()["stage"]
    for i, region in enumerate(records(model.player, 29)):
        if val(region, 5) == 3:
            key = (text(region, 1), val(region, 3), val(region, 4))
            seen[key] += 1
            set_value(region, 2, stage)
            regions[i] = [2, write_protobuf(region)]
    for item in template()["regions"]:
        key = (item["asset"], item["dlc"], item["pack"])
        if seen[key]:
            seen[key] -= 1
            continue
        region = {1: [[2, string(item["asset"])]], 2: [[0, item["stage"]]],
                  3: [[0, item["dlc"]]], 4: [[0, item["pack"]]], 5: [[0, 3]]}
        regions.append([2, write_protobuf(region)])


def extra_table(model):
    if len(model.tables) < 4:
        raise ValueError("This needs an extra playthrough that is already in the save.")
    table = model.tables[3]
    rows = records(table, 3)
    matches = [i for i, row in enumerate(rows) if text(row, 1) == READY]
    if len(matches) != 1:
        raise ValueError("Studio doesn't recognise this extra playthrough. Use your original copy.")
    row = rows[matches[0]]
    if val(row, 11) != template()["stage"]:
        raise ValueError("Studio doesn't recognise this extra playthrough. Use your original copy.")
    if any(text(pending, 1).casefold() == READY.casefold() for pending in records(table, 4)):
        raise ValueError("This mission already has a reward waiting. Use the copy you made before turning in.")
    return table, matches[0], row


def restore_ready(model):
    table, index, row = extra_table(model)
    if val(row, 2) == 3:
        raise ValueError("The Torgue-o! Torgue-o! turn-in is already ready.")
    ready = ready_row()
    for field in (2, 5, 6, 8, 10, 11):
        row[field] = ready[field]
    table[3][index] = [2, write_protobuf(row)]
    model.player[18][3] = [2, write_protobuf(table)]


def apply(model, plan):
    if model.game != "tps":
        raise ValueError("Choose a Pre-Sequel character.")
    raw = getattr(model, "raw_tps", None)
    if not raw or model.app is None:
        raise ValueError("Open a Pre-Sequel character that has missions.")
    platform = save_platform(raw)
    player = model.player
    completed, active = val(player, 7), val(player, 49)
    if not text(player, 1) or not model.tables:
        raise ValueError("Open a character that has missions.")
    if plan.get("boost") is not True:
        raise ValueError("Choose a boost run.")
    if plan.get("restore") is True or plan.get("rearm") is True:
        restore_ready(model)
    else:
        prepare_boost(model)
    result = model.app.wrap_player_data(write_protobuf(player))
    if save_platform(result) != platform:
        raise ValueError("The save did not pass its check. Nothing was changed.")
    reopened = read_protobuf(BaseApp.unwrap_player_data(result))
    if reopened != player:
        raise ValueError("The save did not pass its check. Nothing was changed.")
    tables = records(reopened, 18)
    ready = [mission(row) for row in records(tables[3], 3) if text(row, 1) == READY]
    if len(ready) != 1 or ready[0]["status"] != 3 or ready[0]["stage"] != template()["stage"]:
        raise ValueError("The boosted mission did not pass its check. Nothing was changed.")
    if val(reopened, 7) != completed or val(reopened, 49) != active:
        raise ValueError("The playthroughs did not pass their check. Nothing was changed.")
    return result


def inspect(path):
    raw = Path(path).read_bytes()
    model = Campaign(raw, "tps", None)
    player = model.player
    tables = []
    for i, table in enumerate(model.tables):
        rows = records(table, 3)
        tables.append(dict(index=i, stored=val(table, 1, None), tracked=text(table, 2), count=len(rows),
                           ready=sum(val(row, 2) == 3 for row in rows), pending=len(table.get(4, [])),
                           toro=next((mission(row) for row in rows if text(row, 1) == READY), None)))
    can_restore = False
    can_rearm = False
    try:
        _, _, row = extra_table(model)
        status = val(row, 2)
        can_rearm = status == 4
        can_restore = status != 3
    except ValueError:
        pass
    return dict(ok=True, revision=model.revision, completed=val(player, 7), active=val(player, 49),
                rearm=can_rearm, restore=can_restore, tables=tables, xp=val(player, 3), level=val(player, 2),
                regions=sum(val(row, 5) == 3 for row in records(player, 29)), stage=template()["stage"],
                ready=READY)
