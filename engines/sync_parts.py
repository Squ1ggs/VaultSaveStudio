"""Copy one item's parts onto another item of the same family."""
from __future__ import annotations


def family_key(game: str, code: str):
    game = str(game or "").casefold()
    if game == "bl1":
        from .bl1_gear import parse

        gear = parse(code)
        family = gear.parts[2 if gear.kind == "weapon" else 1]
        if not family or family.casefold() == "none":
            raise ValueError("Choose a Borderlands weapon or item.")
        return ("bl1", gear.kind, family.casefold())
    if game in {"bl2", "tps", "aodk"}:
        from . import willow_items

        raw = willow_items.validated_code(code, game)
        weapon, values, _key = willow_items.serial_codec(game).unwrap_item(raw)
        if not values or len(values) < 2:
            raise ValueError("This item has no type, so its parts can't be copied.")
        return ("willow", bool(weapon), int(values[1]))
    if game in {"bl3", "ttwl"}:
        from . import oak_items

        serial = oak_items._parse(oak_items.validated_code(code, game), game)
        if serial.level is None or not serial.can_parse_parts or not serial.parts_parsed or not serial._part_invkey:
            raise ValueError("Studio doesn't recognise the parts on this item, so they can't be copied.")
        return ("oak", serial._part_invkey)
    if game == "bl4":
        from .bl4_serial import deserialize_serial

        decoded = deserialize_serial(code)
        if not decoded.get("complete") or decoded.get("type_id") is None:
            raise ValueError("This Borderlands 4 item could not be read.")
        return ("bl4", int(decoded["type_id"]))
    raise ValueError("Sync Parts is unavailable for this game.")


def synced_code(game: str, source: str, target: str) -> str:
    game = str(game or "").casefold()
    if family_key(game, source) != family_key(game, target):
        raise ValueError("Sync parts only works between items of the same kind.")
    if game == "bl1":
        from .bl1_gear import parse

        donor = parse(source)
        dest = parse(target)
        return dest.edited(parts=donor.parts).code()
    if game in {"bl2", "tps", "aodk"}:
        from . import willow_items

        codec = willow_items.serial_codec(game)
        _weapon, donor, _source_key = codec.unwrap_item(willow_items.validated_code(source, game))
        _weapon, dest, key = codec.unwrap_item(willow_items.validated_code(target, game))
        if len(donor) != len(dest):
            raise ValueError("These items don't have the same part slots.")
        updated = list(dest)
        updated[6:] = list(donor[6:])
        return willow_items.format_code(codec.wrap_item(is_weapon=_weapon, values=updated, key=key), game)
    if game in {"bl3", "ttwl"}:
        from . import oak_items

        donor = oak_items._parse(oak_items.validated_code(source, game), game)
        dest = oak_items._parse(oak_items.validated_code(target, game), game)
        if donor.level is None or dest.level is None or not donor.parts_parsed or not dest.parts_parsed:
            raise ValueError("Studio doesn't recognise the parts on this item, so they can't be copied.")
        dest._parts = list(donor._parts)
        dest._generic_parts = list(donor._generic_parts)
        dest.changed_parts = True
        dest._deparse_serial()
        raw = dest.get_serial_number(orig_seed=True)
        verified = oak_items._parse(raw, game)
        if verified.level != dest.level or not verified.parts_parsed:
            raise ValueError("The changed item did not pass its check. Nothing was changed.")
        return oak_items.serial_to_code(raw, "WL" if game == "ttwl" else "BL3")
    if game == "bl4":
        from .bl4_serial import deserialize_serial, part_editor, _part_blocks

        donor = deserialize_serial(source)
        dest = deserialize_serial(target)
        tokens = donor["tokens"]
        groups = [tokens[start:end] for start, end in _part_blocks(tokens)]
        if not any(groups):
            raise ValueError("Choose a source item with parts.")
        if len(groups) != len(_part_blocks(dest["tokens"])):
            raise ValueError("These items use different part sections. Choose matching items.")
        return part_editor(target, guided={"parts": groups, "level": dest["level"]})
    raise ValueError("Sync Parts is unavailable for this game.")
