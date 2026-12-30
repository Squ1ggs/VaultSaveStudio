"""Oak shared currency helpers (hash constants are public format facts)."""
from __future__ import annotations

MONEY_HASH = 618814354
ERIDIUM_HASH = 3679636065


def get_currency(save_msg, currency_hash: int) -> int:
    for cat in save_msg.inventory_category_list:
        if cat.base_category_definition_hash == currency_hash:
            return int(cat.quantity)
    return 0


def set_currency(save_msg, currency_hash: int, quantity: int, shared_mod) -> None:
    for cat in save_msg.inventory_category_list:
        if cat.base_category_definition_hash == currency_hash:
            cat.quantity = int(quantity)
            return
    save_msg.inventory_category_list.append(
        shared_mod.InventoryCategorySaveData(
            base_category_definition_hash=currency_hash,
            quantity=int(quantity),
        )
    )
