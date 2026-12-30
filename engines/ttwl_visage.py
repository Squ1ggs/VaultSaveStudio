"""Wonderlands Visage — character looks / selected customizations."""

from __future__ import annotations

from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from typing import Any

from .common import PatchResult


def _character(path: Path):
    from ttwlsave import OakSave_pb2
    from ttwlsave.ttwlsave import TTWLSave
    from .gvas_oak import GvasFile, is_profile_sg_type

    class AppearanceCharacter(TTWLSave):
        def __init__(self, filename):
            self.container = GvasFile(Path(filename))
            if is_profile_sg_type(self.container.sg_type):
                raise ValueError("Open a Wonderlands character save for Visage.")
            self.save = OakSave_pb2.Character.FromString(self.container.protobuf)

        def save_file(self, filename):
            self.container.write(Path(filename), self.save.SerializeToString())

    return AppearanceCharacter(path)


@lru_cache(maxsize=1)
def _choices_by_slot() -> dict[str, list[dict[str, str]]]:
    """Build picker options from the vendored ttwlsave customization catalog."""
    from ttwlsave import ttwlsave as lib

    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    for path, cat in (lib.profile_customizations_to_type or {}).items():
        slot_id = str(getattr(cat, "value", cat))
        label = str(path).rsplit(".", 1)[-1]
        grouped[slot_id].append({"value": str(path), "label": label})
    for slot_id, rows in grouped.items():
        rows.sort(key=lambda row: row["label"].casefold())
        grouped[slot_id] = rows
    return dict(grouped)


def inspect_visage(path: Path) -> dict[str, Any]:
    char = _character(path)
    catalog = _choices_by_slot()
    selected, emotes = char.get_selected_customizations(eng=True)
    if selected is None:
        # Unknown customization present — still surface raw paths.
        raw = list(getattr(char.save, "selected_customizations", []) or [])
        return {
            "ok": True,
            "slots": [],
            "emotes": [],
            "special": {},
            "summary": f"{len(raw)} option(s) selected",
            "warning": "This character has looks Studio doesn't recognise. Editing is off so they aren't lost.",
        }
    special = {}
    try:
        special = char.get_special_selected_customizations() or {}
    except Exception:
        special = {}
    slots = []
    for key, value in selected.items():
        label = str(key).replace("_", " ").title() if not hasattr(key, "value") else str(getattr(key, "name", key))
        slot_id = str(getattr(key, "value", key))
        choices = list(catalog.get(slot_id) or [])
        current = value or ""
        if current and not any(row["value"] == current for row in choices):
            choices = [{"value": current, "label": current.rsplit(".", 1)[-1] + " (current)"}] + choices
        slots.append({
            "id": slot_id,
            "label": label,
            "value": current,
            "choices": choices,
        })
    return {
        "ok": True,
        "slots": slots,
        "emotes": list(emotes or []),
        "special": {str(k): v for k, v in special.items()},
        "summary": ", ".join(
            f"{slot['label']}: {(slot['value'] or '—').rsplit('.', 1)[-1]}"
            for slot in slots[:6]
        ) or "No looks selected",
        "warning": "",
        "picker": True,
    }


def apply_visage(path: Path, changes: dict[str, Any]) -> PatchResult:
    """Apply selected customization paths. Values are full asset paths."""
    char = _character(path)
    selected = changes.get("selected") or {}
    emotes = changes.get("emotes")
    if not selected and emotes is None:
        return PatchResult(False, error="No Visage changes to apply.")

    # Rebuild selected_customizations list: keep unknown entries, replace known slots.
    current, current_emotes = char.get_selected_customizations(eng=False)
    if current is None:
        return PatchResult(False, error="This character has looks Studio doesn't recognise, so they can't be edited safely.")

    from ttwlsave import Customization

    mapping = {}
    for key, value in current.items():
        slot = str(getattr(key, "value", key))
        choice = selected.get(slot, value)
        if choice and choice != value and not any(row["value"] == choice for row in _choices_by_slot().get(slot, [])):
            return PatchResult(False, error=f"Choose a listed option for {slot}.")
        mapping[key] = choice

    if set(selected) - {str(getattr(key, "value", key)) for key in current}:
        return PatchResult(False, error="That appearance category isn't available.")

    new_paths = []
    for key, value in mapping.items():
        if value:
            new_paths.append(value)
    emote_paths = list(current_emotes or []) if emotes is None else list(emotes)
    if len(emote_paths) > 4:
        return PatchResult(False, error="Choose at most four emotes.")
    emote_choices = {row["value"] for row in _choices_by_slot().get("Emote", [])}
    if emotes is not None and any(path and path not in emote_choices and path not in current_emotes for path in emote_paths):
        return PatchResult(False, error="Choose listed emotes.")
    indexes = []
    for emote in emote_paths:
        if not emote:
            indexes.append(-1)
            continue
        if emote not in new_paths:
            new_paths.append(emote)
        indexes.append(new_paths.index(emote))
    try:
        char.save.selected_customizations[:] = new_paths
        char.save.equipped_emote_customizations[:] = indexes
    except (TypeError, ValueError) as exc:
        return PatchResult(False, error="The new look could not be saved.")

    char.save_file(str(path))
    return PatchResult(True, ["Updated Visage"])
