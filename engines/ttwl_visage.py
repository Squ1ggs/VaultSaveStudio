"""Wonderlands Visage — character looks / selected customizations."""

from __future__ import annotations

from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from typing import Any

from .common import PatchResult


class _Appearance:
    """Read a Wonderlands look directly from Studio's character working copy."""

    def __init__(self, path: Path):
        from ttwlsave import OakSave_pb2
        from .gvas_oak import GvasFile, is_profile_sg_type

        self.container = GvasFile(path)
        if is_profile_sg_type(self.container.sg_type):
            raise ValueError("Open a Wonderlands character save for Visage.")
        self.save = OakSave_pb2.Character.FromString(self.container.protobuf)

    def selections(self):
        from ttwlsave import Customization, profile_customizations_to_type

        slots = {category.value: None for category in Customization if category != Customization.EMOTE}
        paths = self.save.selected_customizations
        for path in paths:
            category = profile_customizations_to_type.get(path)
            if category is None:
                return None, []
            if category != Customization.EMOTE:
                slots[category.value] = path

        emotes = []
        for index in self.save.equipped_emote_customizations:
            if index == -1:
                emotes.append(None)
            elif 0 <= index < len(paths) and profile_customizations_to_type[paths[index]] == Customization.EMOTE:
                emotes.append(paths[index])
            else:
                # Preserve unfamiliar emote references instead of silently remapping them.
                return None, []
        return slots, emotes

    def details(self):
        character = self.save
        fields = {
            "Overdrive Sliders": character.disable_customization_suppression,
            "Voice Pack": character.player_voice.data,
            "Voice Pitch": character.player_voice.pitch,
            "Pronouns": character.player_pronoun_selection,
        }
        links = {entry.customization_name: entry.active for entry in character.customization_link_data}
        for key, enabled in links.items():
            fields[key.removesuffix("Link") + " Symmetry"] = "On" if enabled else "Off"
        # A linked pair takes its value from the primary slider.
        sliders = ("LeftEyePosX", "LeftEyePosY", "LeftEyeRot", "LeftEyeScale",
                   "LeftEarScale", "NosePosY", "NoseScale", "MouthPosY",
                   "MouthUpperLipScale", "BodyScale", "HeadAndNeck_Scale")
        visible = set(sliders)
        if not links.get("EyeLink"):
            visible.update(name.replace("Left", "Right") for name in sliders if name.startswith("LeftEye"))
        if not links.get("EarLink"):
            visible.add("RightEarScale")
        if not links.get("MouthLink"):
            visible.add("MouthLowerLipScale")
        for item in character.custom_float_customizations:
            if item.name in visible:
                fields[item.name + " Slider"] = item.value
        return fields


@lru_cache(maxsize=1)
def _choices_by_slot() -> dict[str, list[dict[str, str]]]:
    """Build picker options from the vendored ttwlsave customization catalog."""
    from ttwlsave import profile_customizations_to_type

    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    for path, cat in profile_customizations_to_type.items():
        slot_id = str(getattr(cat, "value", cat))
        label = str(path).rsplit(".", 1)[-1]
        grouped[slot_id].append({"value": str(path), "label": label})
    for slot_id, rows in grouped.items():
        rows.sort(key=lambda row: row["label"].casefold())
        grouped[slot_id] = rows
    return dict(grouped)


def inspect_visage(path: Path) -> dict[str, Any]:
    char = _Appearance(path)
    catalog = _choices_by_slot()
    selected, emotes = char.selections()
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
    special = char.details()
    slots = []
    for key, value in selected.items():
        label = key.title()
        slot_id = key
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
    char = _Appearance(path)
    selected = changes.get("selected") or {}
    emotes = changes.get("emotes")
    if not selected and emotes is None:
        return PatchResult(False, error="No Visage changes to apply.")

    # Only rewrite an appearance when every saved reference is understood.
    current, current_emotes = char.selections()
    if current is None:
        return PatchResult(False, error="This character has looks Studio doesn't recognise, so they can't be edited safely.")

    mapping = {}
    for key, value in current.items():
        slot = key
        choice = selected.get(slot, value)
        if choice and choice != value and not any(row["value"] == choice for row in _choices_by_slot().get(slot, [])):
            return PatchResult(False, error=f"Choose a listed option for {slot}.")
        mapping[key] = choice

    if set(selected) - current.keys():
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
    except (TypeError, ValueError):
        return PatchResult(False, error="The new look could not be saved.")

    char.container.write(Path(path), char.save.SerializeToString())
    return PatchResult(True, ["Updated Visage"])
