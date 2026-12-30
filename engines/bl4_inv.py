"""BL4 YAML inventory helpers (backpack / bank / equipped / lost loot)."""
from __future__ import annotations

from typing import Any

from .bl4_serial import looks_like_userial, update_serial_level_flexible


def detect_kind(data: dict) -> str:
    if isinstance(data, dict) and isinstance(data.get("state"), dict) and (
        "inventory" in data["state"] or "char_name" in data["state"] or "experience" in data["state"]
    ):
        return "character"
    if isinstance(data, dict) and isinstance(data.get("domains"), dict):
        return "profile"
    if isinstance(data, dict) and "unlockables" in data and "state" not in data:
        return "profile"
    return "unknown"


def _bank_map(data: dict) -> Any:
    try:
        bank = data["domains"]["local"]["shared"]["inventory"]["items"]["bank"]
        # Profile may store null until first bank item exists
        if bank is None:
            return None
        return bank
    except Exception:
        pass
    try:
        return data["domains"]["local"]["shared"]["inventory"]["bank"]
    except Exception:
        return None


def _inv_root(data: dict) -> dict | None:
    try:
        inv = data["state"]["inventory"]
        return inv if isinstance(inv, dict) else None
    except Exception:
        return None


def _inv_items(data: dict) -> dict | None:
    inv = _inv_root(data)
    if not isinstance(inv, dict):
        return None
    items = inv.get("items")
    return items if isinstance(items, dict) else None


def bag_container(data: dict, bag: str) -> Any:
    bag = (bag or "backpack").lower()
    if bag in ("bank", "profile_bank"):
        return _bank_map(data)
    inv = _inv_root(data)
    items = _inv_items(data)
    if bag == "equipped":
        # Real saves: state.inventory.equipped_inventory.equipped (sibling of items)
        if isinstance(inv, dict):
            eq = inv.get("equipped_inventory")
            if isinstance(eq, dict) and "equipped" in eq:
                return eq.get("equipped")
            if eq is not None:
                return eq
        if isinstance(items, dict):
            eq = items.get("equipped_inventory")
            if isinstance(eq, dict):
                return eq.get("equipped")
            return eq
        return None
    if bag in ("lost_loot", "lostloot"):
        # Real saves: state.lostloot.items (list)
        try:
            ll = data["state"]["lostloot"]
            if isinstance(ll, dict) and "items" in ll:
                return ll.get("items")
            if isinstance(ll, list):
                return ll
        except Exception:
            pass
        if isinstance(items, dict):
            for key in ("lost_loot", "lostloot", "lost_loot_inventory"):
                if key in items:
                    return items[key]
        return None
    if bag != "backpack" or items is None:
        return None
    return items.get("backpack")


def ensure_bag(data: dict, bag: str) -> Any:
    bag = (bag or "backpack").lower()
    if bag not in {"backpack", "bank", "profile_bank", "equipped", "lost_loot", "lostloot"}:
        raise ValueError("That bag is not available.")
    existing = bag_container(data, bag)
    if isinstance(existing, (list, dict)):
        return existing
    if existing is not None:
        raise ValueError("The items in this save could not be read.")
    if bag in ("bank", "profile_bank"):
        domains = data.setdefault("domains", {})
        local = domains.setdefault("local", {})
        shared = local.setdefault("shared", {})
        inv = shared.setdefault("inventory", {})
        items = inv.setdefault("items", {})
        bank = items.get("bank")
        if bank is None:
            items["bank"] = {}
        return items["bank"]
    state = data.setdefault("state", {})
    if bag in ("lost_loot", "lostloot"):
        ll = state.setdefault("lostloot", {})
        if ll is None:
            ll = state["lostloot"] = {}
        if not isinstance(ll, dict):
            raise ValueError("The lost loot in this save could not be read.")
        items = ll.get("items")
        if items is None:
            ll["items"] = []
        return ll["items"]
    inv = state.setdefault("inventory", {})
    if bag == "equipped":
        eq_wrap = inv.setdefault("equipped_inventory", {})
        if not isinstance(eq_wrap, dict):
            inv["equipped_inventory"] = {"equipped": {}}
            eq_wrap = inv["equipped_inventory"]
        eq_wrap.setdefault("equipped", {})
        return eq_wrap["equipped"]
    items = inv.setdefault("items", {})
    cur = items.get("backpack")
    if cur is None:
        items["backpack"] = {}
    return items["backpack"]


def _entry_serial(v: Any) -> tuple[str | None, Any]:
    if isinstance(v, dict):
        return (v.get("serial") if isinstance(v.get("serial"), str) else None), v.get("state_flags") or v.get("flags")
    if isinstance(v, list) and v:
        first = v[0]
        if isinstance(first, dict):
            return (first.get("serial") if isinstance(first.get("serial"), str) else None), first.get("state_flags") or first.get("flags")
        if isinstance(first, str):
            return first, None
    if isinstance(v, str):
        return v, None
    return None, None


def _enrich_serial_row(row: dict[str, Any]) -> dict[str, Any]:
    from . import bl4_serial as ser

    serial = str(row.get("serial") or "")
    row["name"] = row["label"] = "Unidentified item · " + str(row.get("slot") or row["index"])
    if not ser.looks_like_userial(serial):
        return row
    info = ser.enrich_serial_identity(serial)
    if info.get("level") is not None:
        row["level"] = int(info["level"])
    if info.get("item_type"):
        row["item_type"] = info["item_type"]
    if info.get("manufacturer"):
        row["manufacturer"] = info["manufacturer"]
    if info.get("name"):
        row["name"] = info["name"]
        row["label"] = info.get("label") or info["name"]
    if info.get("deserialized"):
        row["deserialized"] = info["deserialized"]
    if info.get("rarity"):
        row["rarity"] = info["rarity"]
    if info.get("legendary"):
        row["legendary"] = info["legendary"]
    if info.get("type_id") is not None:
        row["type_id"] = info["type_id"]
    if info.get("parts"):
        row["parts"] = info["parts"]
    if info.get("stats"):
        row["stats"] = info["stats"]
    if info.get("red_text"):
        row["red_text"] = info["red_text"]
    if info.get("element"):
        row["element"] = info["element"]
    return row


def list_bag_items(data: dict, bag: str) -> list[dict[str, Any]]:
    container = bag_container(data, bag)
    rows: list[dict[str, Any]] = []
    bag_name = "bank" if bag == "profile_bank" else bag
    if container is None:
        return rows

    if isinstance(container, list):
        for i, v in enumerate(container):
            serial, flags = _entry_serial(v)
            if not serial:
                continue
            rows.append(
                _enrich_serial_row(
                    {
                        "index": i,
                        "slot": f"[{i}]",
                        "bag": bag_name,
                        "serial": serial,
                        "code": serial,
                        "flags": flags,
                        "favorite": bool(flags) and bool(int(flags) & 2),
                        "junk": bool(flags) and bool(int(flags) & 4),
                        "label": serial[:48] + ("…" if len(serial) > 48 else ""),
                        "name": serial[:32],
                    }
                )
            )
        return rows

    if isinstance(container, dict):
        indexed = []
        for k, v in container.items():
            # equipped: slot -> [ {serial} ] or {serial}
            if isinstance(v, list):
                for j, entry in enumerate(v):
                    serial, flags = _entry_serial(entry)
                    if serial:
                        indexed.append((str(k), j, serial, flags, entry if isinstance(entry, dict) else None))
            else:
                serial, flags = _entry_serial(v)
                if serial:
                    indexed.append((str(k), None, serial, flags, v if isinstance(v, dict) else None))

        def sort_key(t):
            name = t[0]
            if name.startswith("slot_"):
                try:
                    return (0, int(name.split("_", 1)[1]), t[1] or 0)
                except Exception:
                    return (1, name, t[1] or 0)
            return (1, name, t[1] or 0)

        indexed.sort(key=sort_key)
        for i, (slot, sub, serial, flags, _entry) in enumerate(indexed):
            rows.append(
                _enrich_serial_row(
                    {
                        "index": i,
                        "slot": slot if sub is None else f"{slot}[{sub}]",
                        "bag": bag_name,
                        "serial": serial,
                        "code": serial,
                        "flags": flags,
                        "equipped_slot": slot if bag_name == "equipped" else None,
                        "label": serial[:48] + ("…" if len(serial) > 48 else ""),
                        "name": serial[:32],
                        "favorite": bool(flags) and bool(int(flags) & 2),
                        "junk": bool(flags) and bool(int(flags) & 4),
                    }
                )
            )
    return rows


def next_slot_name(container: dict) -> str:
    max_n = -1
    for k in container.keys():
        if str(k).startswith("slot_"):
            try:
                max_n = max(max_n, int(str(k).split("_", 1)[1]))
            except Exception:
                pass
    return f"slot_{max_n + 1}"


def add_serial(data: dict, bag: str, serial: str, *, state_flags: Any = None, copies: int = 1) -> int:
    container = ensure_bag(data, bag)
    added = 0
    entry_base: dict[str, Any] = {"serial": serial, "flags": 1,
                                 "state_flags": 1 if state_flags is None else state_flags}
    if isinstance(container, list):
        for _ in range(max(1, int(copies))):
            container.append(dict(entry_base))
            added += 1
        return added
    if not isinstance(container, dict):
        return 0
    for _ in range(max(1, int(copies))):
        slot = next_slot_name(container)
        if bag == "equipped":
            container[slot] = [dict(entry_base)]
        else:
            container[slot] = dict(entry_base)
        added += 1
    return added


def replace_serials_at_indexes(data: dict, bag: str, indexes: list[int], serial: str) -> int:
    """Overwrite selected bag entries with a new @U serial (keeps flags when present)."""
    rows = list_bag_items(data, bag)
    container = bag_container(data, bag)
    serial = str(serial or "").strip()
    if not serial or container is None:
        return 0
    n = 0
    by_index = {row["index"]: row for row in rows}
    for i in set(map(int, indexes)):
        row = by_index.get(i)
        if row is None:
            continue
        if isinstance(container, list):
            cur = container[i]
            if isinstance(cur, dict):
                cur["serial"] = serial
            else:
                container[i] = {"serial": serial}
            n += 1
            continue
        slot = str(row.get("slot") or "")
        if "[" in slot:
            base, rest = slot.split("[", 1)
            sub = int(rest.rstrip("]"))
            cur = container.get(base)
            if isinstance(cur, list) and 0 <= sub < len(cur):
                ent = cur[sub]
                if isinstance(ent, dict):
                    ent["serial"] = serial
                else:
                    cur[sub] = {"serial": serial}
                n += 1
        elif slot in container:
            cur = container[slot]
            if isinstance(cur, dict):
                cur["serial"] = serial
            elif isinstance(cur, list) and cur:
                if isinstance(cur[0], dict):
                    cur[0]["serial"] = serial
                else:
                    cur[0] = {"serial": serial}
            else:
                container[slot] = {"serial": serial}
            n += 1
    return n


def replace_with_equipped_mirrors(data: dict, bag: str, indexes: list[int], serial: str) -> int:
    if bag not in {"backpack", "equipped"}:
        return replace_serials_at_indexes(data, bag, indexes, serial)
    selected = {int(index) for index in indexes}
    rows = list_bag_items(data, bag)
    opposite = "equipped" if bag == "backpack" else "backpack"
    mirrors = list_bag_items(data, opposite)
    matched = []
    for row in rows:
        if row["index"] not in selected:
            continue
        candidates = [other["index"] for other in mirrors if other["serial"] == row["serial"]]
        own = [other for other in rows if other["serial"] == row["serial"]]
        if candidates and (len(own) != 1 or len(candidates) != 1):
            raise ValueError("You have several identical copies of this item, so Studio can't tell which one is equipped.")
        matched.extend(candidates)
    n = replace_serials_at_indexes(data, bag, indexes, serial)
    if matched:
        replace_serials_at_indexes(data, opposite, matched, serial)
    return n


def remove_indexes(data: dict, bag: str, indexes: list[int]) -> int:
    rows = list_bag_items(data, bag)
    container = bag_container(data, bag)
    removed = 0
    if isinstance(container, list):
        for idx in sorted(set(indexes), reverse=True):
            if 0 <= idx < len(container):
                del container[idx]
                removed += 1
        return removed
    if not isinstance(container, dict):
        return 0
    for idx in sorted(set(indexes), reverse=True):
        if not (0 <= idx < len(rows)):
            continue
        slot = str(rows[idx].get("slot") or "")
        # slot may be "slot_0" or "slot_0[0]"
        if "[" in slot:
            base, rest = slot.split("[", 1)
            sub = int(rest.rstrip("]"))
            cur = container.get(base)
            if isinstance(cur, list) and 0 <= sub < len(cur):
                del cur[sub]
                if not cur:
                    del container[base]
                removed += 1
        elif slot in container:
            del container[slot]
            removed += 1
    return removed


def clear_lost_loot(data: dict) -> int:
    c = bag_container(data, "lost_loot")
    if isinstance(c, list):
        n = len(c)
        c.clear()
        return n
    if isinstance(c, dict):
        n = len(c)
        c.clear()
        return n
    return 0


def walk_set_levels(data: dict, level: int, *, bags: list[str] | None = None) -> int:
    updated = 0

    def patch_node(node: Any) -> int:
        n = 0
        if isinstance(node, dict):
            for k, v in list(node.items()):
                if str(k).lower() == "serial" and isinstance(v, str) and looks_like_userial(v):
                    nv = update_serial_level_flexible(v, level)
                    if nv != v:
                        node[k] = nv
                        n += 1
                else:
                    n += patch_node(v)
        elif isinstance(node, list):
            for v in node:
                n += patch_node(v)
        return n

    if bags:
        for bag in bags:
            c = bag_container(data, bag)
            if c is not None:
                updated += patch_node(c)
        return updated

    for bag in ("backpack", "equipped", "lost_loot", "bank"):
        c = bag_container(data, bag)
        if c is not None:
            updated += patch_node(c)
    return updated


def character_level(data: dict) -> int | None:
    from .bl4_progression import experience_entry

    row = experience_entry(data, "Character") or {}
    return row.get("level") or row.get("Level")


def dedupe_bag(data: dict, bag: str) -> int:
    rows = list_bag_items(data, bag)
    seen: set[str] = set()
    duplicates = []
    for row in rows:
        ser = row["serial"]
        if ser in seen:
            duplicates.append(row["index"])
        else:
            seen.add(ser)
    return remove_indexes(data, bag, duplicates)


def duplicate_bag(data: dict, bag: str, *, level: int | None = None) -> int:
    rows = list_bag_items(data, bag)
    added = 0
    for row in rows:
        ser = row["serial"]
        if level is not None:
            ser = update_serial_level_flexible(ser, level)
        added += add_serial(data, bag, ser, state_flags=row.get("flags"))
    return added


def set_levels_at_indexes(data: dict, bag: str, indexes: list[int], level: int) -> int:
    selected = set(map(int, indexes))
    rows = [row for row in list_bag_items(data, bag) if row["index"] in selected]
    updated = 0
    for row in rows:
        serial = update_serial_level_flexible(row["serial"], level)
        if serial != row["serial"]:
            updated += replace_with_equipped_mirrors(data, bag, [row["index"]], serial)
    return updated


def merge_bag_from(dest: dict, src: dict, bag: str, *, level: int | None = None) -> int:
    rows = list_bag_items(src, bag)
    added = 0
    for row in rows:
        ser = row["serial"]
        if level is not None:
            ser = update_serial_level_flexible(ser, level)
        added += add_serial(dest, bag, ser, state_flags=row.get("flags"))
    return added


def set_flags_at_indexes(data: dict, bag: str, indexes: list[int], *, favorite: bool | None = None, junk: bool | None = None) -> int:
    rows = list_bag_items(data, bag)
    container = bag_container(data, bag)
    n = 0

    def apply_flags(entry: dict) -> bool:
        cur = int(entry.get("state_flags") or entry.get("flags") or 1)
        fav = bool(cur & 2) if favorite is None else favorite
        jk = bool(cur & 4) if junk is None else junk
        # Keep unrelated state bits when toggling the two item marks.
        new = cur & ~6
        if fav:
            new |= 2
        if jk:
            new |= 4
        if new != cur:
            entry["state_flags"] = new
            return True
        return False

    by_index = {row["index"]: row for row in rows}
    for idx in set(map(int, indexes)):
        row = by_index.get(idx)
        if row is None:
            continue
        if isinstance(container, list):
            entry = container[idx]
            if isinstance(entry, dict) and apply_flags(entry):
                n += 1
            continue
        if not isinstance(container, dict):
            continue
        slot = str(row.get("slot") or "")
        if "[" in slot:
            base, rest = slot.split("[", 1)
            sub = int(rest.rstrip("]"))
            cur = container.get(base)
            if isinstance(cur, list) and 0 <= sub < len(cur) and isinstance(cur[sub], dict):
                if apply_flags(cur[sub]):
                    n += 1
        else:
            entry = container.get(slot)
            if isinstance(entry, dict) and apply_flags(entry):
                n += 1
    return n
