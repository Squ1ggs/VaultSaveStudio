"""Borderlands 2 profile setting 143, a base-32 string of bonus ranks."""

ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
MASK = 0x9A3652D9
MAX_BONUS = 9_975_792.3
SAFE_MAX = MAX_BONUS
MAX_RANK = 0x7FFFFFFF
LABELS = (
    "Maximum health", "Shield capacity", "Shield recharge delay", "Shield recharge rate",
    "Melee damage", "Grenade damage", "Gun accuracy", "Gun damage", "Fire rate",
    "Recoil reduction", "Reload speed", "Elemental effect chance", "Elemental effect damage",
    "Critical hit damage",
)
FIELDS = {f"bonus_{label.replace(' ', '_').lower()}": label for label in LABELS}
LENGTH = (len(FIELDS) * 32 + 4) // 5


def encode_ranks(rank_list):
    bits = sum((rank ^ MASK) << (position * 32) for position, rank in enumerate(rank_list))
    return "".join(ALPHABET[(bits >> (offset * 5)) & 31] for offset in range(LENGTH))


def blank():
    return encode_ranks([0] * len(FIELDS))


def ranks(encoded):
    if not encoded:
        return [0] * len(FIELDS)
    if len(encoded) != LENGTH:
        raise ValueError("The Badass bonuses in this profile could not be read.")
    bits = sum(ALPHABET.index(character) << (offset * 5) for offset, character in enumerate(encoded))
    return [((bits >> (position * 32)) & 0xFFFFFFFF) ^ MASK for position in range(len(FIELDS))]


def bonuses(encoded):
    return dict(zip(FIELDS, (round(rank ** 0.75, 1) for rank in ranks(encoded))))


def update(encoded, changes):
    current = ranks(encoded)
    for position, key in enumerate(FIELDS):
        if key in changes:
            value = float(changes[key])
            if not 0 <= value <= SAFE_MAX:
                raise ValueError(f"{FIELDS[key]} must be between 0 and {SAFE_MAX}")
            rank = int(value ** (4 / 3) + 0.5)
            if rank > MAX_RANK:
                raise ValueError(f"{FIELDS[key]} is higher than the game can store.")
            current[position] = rank
    return encode_ranks(current)


__vss_component__ = "VaultSaveStudio/bar/1/4de6f8467d594aba855a96d4e7fc229f"
