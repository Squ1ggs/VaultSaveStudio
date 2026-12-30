"""Build empty local gear frames for the parts workbench."""
import secrets


def frame(game, kind, selection=None):
    if game in {"bl2", "tps", "aodk"}:
        from engines import willow_items as w
        weapon = int(kind == "weapon")
        groups = ["WeaponTypes" if weapon else "ItemTypes", "BalanceDefs", "Manufacturers"]
        options = [[o for o in w._catalog("tps" if game == "tps" else "bl2", group, 0) if o.get("path")] for group in groups]
        labels = ["Type", "Balance", "Manufacturer"]
    elif game == "bl4":
        from engines.bl4_serial import gear_families
        labels = ["Item"]
        options = [gear_families()]
    elif game in {"bl3", "ttwl"}:
        from engines import oak_items as oak
        # Build the options from the serial database without a seed item.
        library = oak._dw(game)
        version = library.serial_db.max_version
        db = library.serial_db.db
        labels = ["Balance", "Item kind", "Manufacturer"]
        options = [[dict(value=i, label=p.split(".")[-1], path=p)
                    for i,p in enumerate(db[category]["assets"],1)
                    if n or library.invkey_db.get(p) in db]
                   for n,category in enumerate(["InventoryBalanceData","InventoryData","ManufacturerData"])]
    else:
        raise ValueError("Use the item builder made for this game.")
    if selection is None:
        return dict(ok=True, labels=labels, options=options)
    picks = list(map(int, selection))
    level = picks[-1]
    chosen = picks[:-1]
    if not 1 <= level <= {"aodk":35,"ttwl":40,"bl3":72,"tps":70,"bl4":70}.get(game,90):
        raise ValueError("Choose a level in range")
    if len(chosen) != len(labels):
        raise ValueError("Fill in every field.")
    for name,idx,choices in zip(labels,chosen,options):
        if not any(o["value"] == idx for o in choices):
            raise ValueError("Choose a listed " + name)
    key = secrets.randbits(31)
    if game == "bl4":
        from engines.bl4_serial import encode_deserialized, part_editor
        type_id = chosen[0]
        seed = secrets.randbelow(65535) + 1
        code = encode_deserialized(f"{type_id} , 0 , 1 , {level} | 2 , {seed} | | |")
        part_editor(code)
        return dict(ok=True, code=code)
    a, b, c = chosen
    if game in {"bl2","tps","aodk"}:
        codec = w.serial_codec(game)
        values = [0,a,b,c,level,level]+[None]*11
        raw = codec.wrap_item(is_weapon=weapon, values=values, key=key)
        code = w.format_code(raw,game)
        w.part_editor(code,game)
    else:
        # Build a fresh frame from the game's field widths. No starter serial or gear CSV.
        if game == "bl3":
            from bl3save.datalib import ArbitraryBits
        else:
            from ttwlsave.datalib import ArbitraryBits
        bits = ArbitraryBits()
        bits.append_value(128, 8)
        bits.append_value(version, 7)
        for category, value in zip(("InventoryBalanceData", "InventoryData", "ManufacturerData"), (a,b,c)):
            bits.append_value(value, library.serial_db.get_num_bits(category, version))
        bits.append_value(level, 7)
        for width in (6, 4, 8, 4, 8):  # parts, generics, extra data, customs, rerolls
            bits.append_value(0, width)
        if game == "ttwl":
            bits.append_value(0, 7)  # chaos tier
        raw = oak._serial_cls(game)._encrypt_serial(bits.get_data(), 5 if game == "ttwl" else 4, key)
        code = oak.serial_to_code(raw, "WL" if game == "ttwl" else "BL3")
        oak.part_editor(code,game)
    return dict(ok=True,code=code)

