"""Performance budgets documented for Studio UI lists and Guard scans."""

from __future__ import annotations

BUDGETS = {
    "coldWorkspaceOpenMs": 1500,
    "shelfFilterMs": 100,
    "shelfVirtualRowHeightPx": 88,
    "shelfVirtualOverscan": 8,
    "provenanceSingleItemMs": 50,
    "provenanceBatch200Ms": 2000,
    "partPickerCachedMs": 100,
    "undoApplyMs": 16,
}


def report() -> dict:
    return {
        "ok": True,
        "budgets": BUDGETS,
        "notes": [
            "Vault Shelf uses windowed virtualization for large collections.",
            "Provenance Guard inspects selection-first; bag scans chunk in the UI.",
            "Codecs stay async relative to the interactive shell.",
        ],
    }
