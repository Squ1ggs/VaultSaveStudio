"""Keep every mission playthrough that a Willow save already has."""

from __future__ import annotations

from engines.willow_codec import WillowCodec as BaseApp
from engines.willow_wire import read_protobuf

from .willow_campaign import records, text


def signature(raw: bytes) -> list[tuple[str, tuple[str, ...], int]]:
    player = read_protobuf(BaseApp.unwrap_player_data(raw))
    rows = []
    for table in records(player, 18):
        missions = tuple(text(row, 1) for row in records(table, 3))
        rows.append((text(table, 2), missions, len(table.get(4, []))))
    return rows


def require_same(before: bytes, after: bytes) -> None:
    if signature(before) != signature(after):
        raise ValueError("This edit would change or remove a playthrough. Nothing was changed.")


def require_kept(before: bytes, after: bytes) -> None:
    if len(signature(after)) < len(signature(before)):
        raise ValueError("This edit would remove a playthrough. Nothing was changed.")


def require_mission_edits(before: bytes, after: bytes, edits: dict) -> None:
    """Check the exact expected roster and tracking for every run, including untouched runs."""
    expected = signature(before)
    for index, edit in edits.items():
        index = int(index)
        if not 0 <= index < len(expected):
            raise ValueError("That playthrough could not be found.")
        tracked, missions, pending = expected[index]
        removed = {asset.casefold() for asset in edit.get("remove", [])}
        roster = [asset for asset in missions if asset.casefold() not in removed]
        known = {asset.casefold() for asset in roster}
        for update in edit.get("updates", []):
            asset = update["asset"]
            if asset.casefold() not in known:
                roster.append(asset)
                known.add(asset.casefold())
        if "tracked" in edit or tracked.casefold() in removed:
            tracked = edit.get("tracked", "")
        expected[index] = (tracked, tuple(roster), pending)
    if signature(after) != expected:
        raise ValueError("Something else in the playthrough changed. Nothing was saved.")


def require_run_copy(before: bytes, after: bytes, direction: str) -> None:
    src, dst = map(int, direction.split("-to-"))
    previous, current = [read_protobuf(BaseApp.unwrap_player_data(raw))[18] for raw in (before,after)]
    for index, (a,b) in enumerate(zip(previous,current,strict=True)):
        if index != dst and a != b:
            raise ValueError("Another playthrough changed while copying. Nothing was saved.")
    target = read_protobuf(previous[dst][1])
    source = read_protobuf(previous[src][1])
    result = read_protobuf(current[dst][1])
    for key in (2,3):
        if result.pop(key,None) != source.get(key):
            raise ValueError("The copied missions did not pass their check. Nothing was saved.")
        target.pop(key,None)
    if target != result:
        raise ValueError("Something else in the playthrough changed. Nothing was saved.")
