"""Pre-Sequel ArbutusUserProfile.dat uses the same Badass profile layout as BL2."""

from __future__ import annotations

from typing import Any

from xsave_bridge.games.bl2.profile import (
    Bl2ProfileError,
    apply_profile_patch as bl2_apply_profile_patch,
    summarize_profile as bl2_summarize_profile,
)

TpsProfileError = Bl2ProfileError


def summarize_profile(raw: bytes) -> dict[str, Any]:
    summary = bl2_summarize_profile(raw)
    summary["stats"] = [row for row in summary.get("stats") or [] if row.get("value") is not None]
    summary["note"] = "Badass Rank lives on ArbutusUserProfile.dat and applies to every character."
    return summary


def apply_profile_patch(raw: bytes, changes: dict[str, Any]) -> tuple[bytes, list[str]]:
    return bl2_apply_profile_patch(raw, changes)
