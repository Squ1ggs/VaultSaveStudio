"""Scooter's Toolbox BL4 parity audit — Studio vs Toolbox account surfaces.

Audit only. Implement missing deltas inside the Scooter-backed BL4 workspace;
do not fork a second BL4 editor.
"""

from __future__ import annotations

AUDIT = [
    {
        "id": "cosmetics-unlock-all",
        "surface": "Cosmetics unlock-all",
        "toolbox": True,
        "studio": True,
        "gap": None,
        "notes": "engines/bl4_cosmetics.py + Toolbox cosmetics tools.",
    },
    {
        "id": "vault-cards",
        "surface": "Vault Cards 1–5",
        "toolbox": True,
        "studio": "partial",
        "gap": "Studio profile fields cover tokens, points, and the active card; challenge lists stay in Toolbox.",
        "notes": "Keep single entry point: BL4 workspace iframe.",
    },
    {
        "id": "sdu",
        "surface": "Storage / ammo SDU ranks",
        "toolbox": True,
        "studio": True,
        "gap": None,
        "notes": "engines/bl4_progression.py.",
    },
    {
        "id": "discovery",
        "surface": "Map discovery / gbx_discovery_pg",
        "toolbox": True,
        "studio": False,
        "gap": "No Studio-native discovery blob editor; use Scooter’s Toolbox Save/YAML tools.",
        "notes": "Do not duplicate Toolbox discovery UI.",
    },
    {
        "id": "fog",
        "surface": "Map fog reveal",
        "toolbox": True,
        "studio": False,
        "gap": "clearMapFog lives in Toolbox only.",
        "notes": "Parity = deep-link/document, not a second fog writer.",
    },
    {
        "id": "black-market",
        "surface": "Black market slots",
        "toolbox": True,
        "studio": True,
        "gap": None,
        "notes": "Checked PC profile stores two blackmarket_items plus trackerstate under domains.local.shared. Used pools stay untouched.",
    },
    {
        "id": "provenance-guard",
        "surface": "Legit / closest repair for @U serials",
        "toolbox": True,
        "studio": True,
        "gap": None,
        "notes": "engines/bl4_provenance.py uses Scooter-backed bl4_serial heuristics.",
    },
    {
        "id": "ps5-saves",
        "surface": "PS5 .sav decrypt / re-encrypt",
        "toolbox": True,
        "studio": True,
        "gap": None,
        "notes": "Fixed-key AES wrapper in engines/bl4_platforms.py; Studio handoff + Convert Wizard PC↔PS5.",
    },
    {
        "id": "switch-saves",
        "surface": "Nintendo Switch saves",
        "toolbox": False,
        "studio": False,
        "gap": "No Switch dump/format map yet — see docs/bl4-switch-feasibility.md.",
        "notes": "Blocked on Switch save samples / confirmation that a Switch SKU exists.",
    },
]


def report() -> dict:
    missing = [row for row in AUDIT if row["studio"] is False]
    partial = [row for row in AUDIT if row["studio"] == "partial"]
    return {
        "ok": True,
        "items": AUDIT,
        "missingCount": len(missing),
        "partialCount": len(partial),
        "recommendation": (
            "Keep Scooter’s Toolbox as the BL4 brain. Studio adds Guard + convert; "
            "discovery blobs and fog stay Toolbox-owned; black market slots are on the Studio profile form."
        ),
    }
