"""Export a single, opt-in BL1 PythonSDK passive replacement. No save writes."""
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

PASSIVES = {
    "Brick": ["gd_Skills2_Brick.Tank.Hardened", "gd_Skills2_Brick.Tank.Endowed"],
    "Lilith": ["gd_Skills2_Lilith.Controller.Diva", "gd_Skills2_Lilith.Elemental.Quicksilver"],
    "Mordecai": ["gd_skills2_Mordecai.Sniper.Focus", "gd_skills2_Mordecai.Gunslinger.Deadly"],
    "Roland": ["gd_skills2_Roland.Medic.Fitness", "gd_skills2_Roland.Support.Impact"],
}

RUNTIME = '''
from mods_base import build_mod, hook
from unrealsdk import find_object
from unrealsdk.hooks import Type

# A skill set is shared across saves. Only restore a slot we still own.
_change = None


def restore():
    global _change
    if _change is not None:
        tree, branch, tier, index, before, after = _change
        slots = getattr(tree, branch).Tiers[tier].Skills
        if slots[index] == after:
            slots[index] = before
        _change = None


@hook("WillowGame.WillowGFxLobbySinglePlayer:LaunchSaveGame", Type.PRE)
def prepare(obj, args, ret, func):
    global _change
    try:
        restore()
        tree = find_object("PlayerSkillSetDefinition", TREE)
        before = find_object("SkillDefinition", REMOVE)
        after = find_object("SkillDefinition", ADD)
        if tree is None or before is None or after is None:
            raise ValueError("Missing skill definition")
        matches = []
        for branch in ("LeftBranch", "MiddleBranch", "RightBranch"):
            for tier, row in enumerate(getattr(tree, branch).Tiers):
                for index, skill in enumerate(row.Skills):
                    if skill == after:
                        raise ValueError("Donor passive already present")
                    if skill == before:
                        matches.append((branch, tier, index))
        if len(matches) != 1:
            raise ValueError("Expected one original passive")
        branch, tier, index = matches[0]
        slots = getattr(tree, branch).Tiers[tier].Skills
        _change = (tree, branch, tier, index, before, after)
        slots[index] = after
        if getattr(tree, branch).Tiers[tier].Skills[index] != after:
            raise ValueError("Tree rejected replacement")
        print("Scooter's Toolbox tree slot changed", REMOVE, "->", ADD)
    except Exception as error:
        print("Scooter's Toolbox hybrid error", error)


build_mod(on_disable=restore)
'''


def export_mod(body):
    hunter, old, new = (body.get(k) for k in ("hunter", "remove", "add"))
    if old not in PASSIVES.get(hunter, ()) or not any(new in ids for h, ids in PASSIVES.items() if h != hunter):
        raise ValueError("Choose one of this hunter's passives and one from a different hunter.")
    path = Path(body["path"])
    if path.suffix.lower() != ".zip":
        raise ValueError("Choose a new ZIP file name.")
    tree = old.split(".")[0] + ".SkillSet.PlayerSkillSet_" + hunter
    code = f"TREE = {tree!r}\nREMOVE = {old!r}\nADD = {new!r}\n" + RUNTIME
    name = f"{hunter} with {new.split('.')[-1]}"
    meta = f"""[project]
name = "ScooterHybrid"
version = "0.1.0"
authors = [{{name = "Vault Save Studio"}}]
description = "Experimental solo tree swap. Replaces {old.split('.')[-1]} for every {hunter} save. Restart before switching characters."

[tool.sdkmod]
name = "Scooter's Toolbox - {name}"
mod_type = "Standard"
supported_games = "BL1"
coop_support = "Unknown"
auto_enable = false
"""
    buffer = BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        archive.writestr("ScooterHybrid/__init__.py", code)
        archive.writestr("ScooterHybrid/pyproject.toml", meta)
    with path.open("xb") as output:
        output.write(buffer.getvalue())
    return {"ok": True, "name": name}
