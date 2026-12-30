"""Keep every mission playthrough already stored on a BL2 or TPS character."""

from __future__ import annotations

from xsave_bridge.games.bl2.protobuf import read_fields
from xsave_bridge.games.bl2.wsg import Bl2WsgError, unwrap_player


def table_payloads(raw: bytes) -> list[bytes]:
    fields = read_fields(unwrap_player(raw))
    return [bytes(value) for number, _wire, value in fields if number == 18]


def playthrough_count(raw: bytes) -> int:
    return len(table_payloads(raw))


def require_same_tables(before: bytes, after: bytes) -> None:
    if table_payloads(before) != table_payloads(after):
        raise Bl2WsgError("This edit would change or drop a saved playthrough.")
