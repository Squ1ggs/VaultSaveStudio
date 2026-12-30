"""Borderlands 2 profile setting 143: base-32 Badass bonus ranks."""

from __future__ import annotations

ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
MASK = 0x9A3652D9
MAX_BONUS = 9_975_792.3
SAFE_MAX = 99_999.0
MAX_RANK = 0x7FFFFFFF
LABELS = (
    "Maximum health",
    "Shield capacity",
    "Shield recharge delay",
    "Shield recharge rate",
    "Melee damage",
    "Grenade damage",
    "Gun accuracy",
    "Gun damage",
    "Fire rate",
    "Recoil reduction",
    "Reload speed",
    "Elemental effect chance",
    "Elemental effect damage",
    "Critical hit damage",
)
FIELDS = tuple(f"bonus_{label.replace(' ', '_').lower()}" for label in LABELS)
LENGTH = (len(FIELDS) * 32 + 4) // 5


def encode_ranks(rank_list: list[int]) -> str:
    bits = sum((rank ^ MASK) << (position * 32) for position, rank in enumerate(rank_list))
    return "".join(ALPHABET[(bits >> (offset * 5)) & 31] for offset in range(LENGTH))


def blank() -> str:
    return encode_ranks([0] * len(FIELDS))


def ranks(encoded: str) -> list[int]:
    if not encoded:
        return [0] * len(FIELDS)
    if len(encoded) != LENGTH:
        raise ValueError("Unexpected Badass bonus data length")
    bits = sum(ALPHABET.index(character) << (offset * 5) for offset, character in enumerate(encoded))
    return [((bits >> (position * 32)) & 0xFFFFFFFF) ^ MASK for position in range(len(FIELDS))]


def bonuses(encoded: str) -> dict[str, float]:
    return {key: round(rank**0.75, 1) for key, rank in zip(FIELDS, ranks(encoded))}


def update(encoded: str, changes: dict[str, float]) -> str:
    current = ranks(encoded)
    for position, key in enumerate(FIELDS):
        if key not in changes:
            continue
        value = float(changes[key])
        if not 0 <= value <= SAFE_MAX:
            raise ValueError(f"{LABELS[position]} must be between 0 and {SAFE_MAX}")
        rank = int(value ** (4 / 3) + 0.5)
        if rank > MAX_RANK:
            raise ValueError(f"{LABELS[position]} is above the writable Badass bonus max")
        current[position] = rank
    return encode_ranks(current)
