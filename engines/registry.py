from __future__ import annotations

from .aodk import AODKEngine
from .bl1 import BL1Engine
from .bl2 import BL2Engine, TPSEngine
from .bl3 import BL3Engine
from .bl4 import BL4Engine
from .ttwl import TTWLEngine

GAMES = [
    BL1Engine(),
    BL2Engine(),
    AODKEngine(),
    TPSEngine(),
    BL3Engine(),
    TTWLEngine(),
    BL4Engine(),
]

_BY_ID = {g.id: g for g in GAMES}


def get_engine(game_id: str):
    if game_id not in _BY_ID:
        raise KeyError(game_id)
    return _BY_ID[game_id]
