"""Fields exposed by Studio's profile workspace."""
from __future__ import annotations

import re
from pathlib import Path

from .common import PatchResult
from .gvas_oak import GvasFile, is_profile_sg_type


def profile_fields(engine, path: Path, user_id: str, changes=None):
    game = engine.id
    fields = []

    def edit(key, label, value, setter, maximum=2_147_483_647, minimum=0, *, group=None):
        field = {"id": key, "label": label, "value": value, "min": minimum, "max": maximum}
        if group is not None:
            field["group"] = group
        fields.append(field)
        if changes is not None and key in changes:
            number = int(changes[key])
            if key == "badass_tokens" and number > 62_530:
                number = 62_530
            if not minimum <= number <= maximum:
                raise ValueError(f"{label} must be between {minimum} and {maximum}")
            setter(number)

    def text(key, label, value, setter, *, group=None, maximum=120):
        field = {"id": key, "label": label, "value": "" if value is None else str(value), "type": "text", "maxlength": maximum}
        if group is not None:
            field["group"] = group
        fields.append(field)
        if changes is not None and key in changes:
            text_value = str(changes[key]).strip()
            if len(text_value) > maximum:
                raise ValueError(f"{label} is too long")
            setter(text_value)

    def flag(key, label, value, setter, *, group=None):
        field = {"id": key, "label": label, "value": bool(value), "type": "checkbox"}
        if group is not None:
            field["group"] = group
        fields.append(field)
        if changes is not None and key in changes:
            raw = changes[key]
            setter(raw in {True, 1, "1", "true", "True", "on"})

    def choice(key, label, value, options, setter, *, group=None):
        field = {"id": key, "label": label, "value": value, "type": "select", "options": list(options)}
        if group is not None:
            field["group"] = group
        fields.append(field)
        if changes is not None and key in changes:
            picked = str(changes[key])
            if picked not in {str(option["value"] if isinstance(option, dict) else option) for option in options}:
                raise ValueError(f"Choose one of the listed options for {label}.")
            setter(picked)

    if game in {"bl1", "bl2", "tps", "aodk"}:
        from . import willow_profile as wp

        from .willow_profile import is_profile_path

        if not is_profile_path(path):
            raise ValueError("Open the game's profile save")
        entries = wp.load_entries(path)
        key_ids = wp.bl1_golden_key_ids(entries) if game == "bl1" else None
        values = wp.summarize(path, include_bonuses=game in {"bl2", "tps", "aodk"}, key_ids=key_ids)
        present = {r.get("id") for r in entries if r["kind"] == "int"} if game == "aodk" else set()
        hidden_keys = set(key_ids or (wp.ID_GOLDEN_KEYS, wp.ID_GOLDEN_KEYS_USED))
        if changes is not None and ("available_golden_keys" in changes or "golden_keys" in changes):
            raise ValueError("Golden Keys can't be edited.")
        if game == "bl1":
            for row in entries:
                setting = row.get("id")
                kind = row["kind"]
                if kind not in {"int", "byte"} or setting in hidden_keys:
                    continue
                edit(f"setting_{setting}", f"Setting {setting} ({kind})", row["value"], lambda _: None,
                     255 if kind == "byte" else 2_147_483_647,
                     0 if kind == "byte" else -2_147_483_648, group="Advanced profile settings")
        if game in {"bl2","tps"} or wp.ID_BADASS_RANK in present:
            edit("badass_rank", "Badass Rank", values["badass_rank"], lambda _: None)
        if game in {"bl2","tps"} or wp.ID_BADASS_TOKENS in present:
            edit("badass_tokens", "Unspent Badass Tokens", values["badass_tokens"], lambda _: None,
                 maximum=max(wp.MAX_BADASS_TOKENS, int(values["badass_tokens"] or 0)))
        if values["badass_bonuses"]:
            from .bl2_badass import FIELDS, SAFE_MAX

            fields.extend({"id": key, "label": f"{FIELDS[key]} (%)", "value": value,
                           "min": 0, "max": SAFE_MAX, "step": 0.1, "group": "Badass stat bonuses"}
                          for key, value in values["badass_bonuses"].items())
        if changes is not None:
            if game in {"bl2", "tps"} and changes.get("max_all_bar") is True:
                return wp.apply_profile_actions(path, {"max_all_bar": True})
            if game in {"bl2", "tps", "aodk"} and changes.get("max_bl2_profile"):
                return wp.apply_profile_actions(path, {"max_bl2_profile": True})
            if game in {"bl2", "tps", "aodk"} and changes.get("max_stats_and_cosmetics"):
                from .willow_cosmetics import unlock_all_named

                notes = []
                try:
                    notes.extend(wp.apply_profile_actions(path, {"max_bl2_profile": True}))
                except ValueError as exc:
                    notes.append(str(exc))
                notes.extend(unlock_all_named(path, game))
                return notes
            _check_keys(fields, changes)
            if game == "bl1":
                settings = {int(key.removeprefix("setting_")): value
                            for key, value in changes.items() if key.startswith("setting_")}
                changes = {key: value for key, value in changes.items() if not key.startswith("setting_")}
                if settings:
                    changes["numeric_settings"] = settings
            bonuses = {key: changes[key] for key in values["badass_bonuses"] if key in changes}
            if bonuses:
                changes = {key: value for key, value in changes.items() if key not in bonuses}
                changes["badass_bonuses"] = bonuses
            return wp.apply_profile_actions(path, changes, key_ids=key_ids)
    elif game in {"bl3", "ttwl"}:
        from . import bl3

        gvas = GvasFile(path)
        if not is_profile_sg_type(gvas.sg_type):
            raise ValueError("Open a profile save to edit account settings")
        if game == "ttwl":
            from ttwlsave import OakProfile_pb2
            from .oak_maps import TTWL_PROFILE_SDUS, myth_rank_for_xp, myth_xp_for_rank

            keys = []
            sdus = list(TTWL_PROFILE_SDUS)
            if changes is not None and "skeleton_keys" in changes:
                raise ValueError("Skeleton Keys can't be edited.")
        else:
            import bl3save
            from .oak_maps import KEY_HASHES, PSDU_TO_ENG, PSDU_TO_MAX, PSDU_TO_PSDUOBJ
            OakProfile_pb2 = bl3.OakProfile_pb2
            keys = [(key, label, KEY_HASHES[source]) for key, label, source in [
                ("diamond_keys", "Diamond Keys", "diamondkey"),
                ("vault_card_1", "Vault Card 1 Keys", "vaultcard1key"),
                ("vault_card_2", "Vault Card 2 Keys", "vaultcard2key"),
                ("vault_card_3", "Vault Card 3 Keys", "vaultcard3key"),
            ]]
            if changes is not None and "golden_keys" in changes:
                raise ValueError("Golden Keys can't be edited.")
            sdus = [(PSDU_TO_ENG[i].lower().replace(" ", ""), PSDU_TO_ENG[i], asset, PSDU_TO_MAX[i])
                    for i, asset in PSDU_TO_PSDUOBJ.items()]
        profile = OakProfile_pb2.Profile.FromString(gvas.protobuf)
        if changes is not None and profile.SerializeToString() != gvas.protobuf:
            raise ValueError("This profile can't be saved safely. Nothing was changed.")

        def set_key(key_hash, number):
            row = next((row for row in profile.bank_inventory_category_list
                        if row.base_category_definition_hash == key_hash), None)
            if row is None:
                row = profile.bank_inventory_category_list.add(base_category_definition_hash=key_hash)
            row.quantity = number

        for key, label, key_hash in keys:
            value = next((row.quantity for row in profile.bank_inventory_category_list
                          if row.base_category_definition_hash == key_hash), 0)
            edit(key, label, value, lambda number, key_hash=key_hash: set_key(key_hash, number))

        def set_sdu(asset, number):
            row = next((row for row in profile.profile_sdu_list if row.sdu_data_path == asset), None)
            if row is None:
                row = profile.profile_sdu_list.add(sdu_data_path=asset)
            row.sdu_level = number

        for key, label, asset, limit in sdus:
            value = next((row.sdu_level for row in profile.profile_sdu_list if row.sdu_data_path == asset), 0)
            edit(key + "_sdu", label + " upgrade level", value, lambda number, asset=asset: set_sdu(asset, number), limit)
        if game == "ttwl":
            prestige = profile.player_prestige
            original_rank = myth_rank_for_xp(prestige.prestige_experience)
            points = prestige.points_spent_by_index_order
            original_total = sum(points)
            groups = ("Archmage", "Blademaster", "Deadeye", "Druid")

            def set_myth_points(index, value):
                if index >= len(points):
                    points.extend([0] * (index + 1 - len(points)))
                points[index] = value

            edit("myth_rank", "Myth Rank", original_rank,
                 lambda n: setattr(prestige, "prestige_experience", myth_xp_for_rank(n)), 100_000)
            from .oak_maps import TTWL_MYTH_RANKS

            for name, label, index, limit in TTWL_MYTH_RANKS:
                edit(f"myth_{name}", label, points[index] if index < len(points) else 0,
                     lambda n, index=index: set_myth_points(index, n), limit or 100_000,
                     group=groups[index // 7])
            if changes is not None:
                rank = myth_rank_for_xp(prestige.prestige_experience)
                allocated = sum(points)
                if allocated - rank > max(0, original_total - original_rank):
                    raise ValueError(f"Allocated {allocated} Myth Points at rank {rank}. Raise your Myth Rank or use fewer points.")
        else:
            rank = profile.guardian_rank
            edit("guardian_rank", "Guardian Rank", rank.guardian_rank,
                 lambda n: setattr(rank, "guardian_rank", n))
            edit("guardian_tokens", "Unspent Guardian Tokens", rank.available_tokens,
                 lambda n: setattr(rank, "available_tokens", n))

            reward_labels = {
                "Accuracy": "Accuracy",
                "ActionSkillCooldown": "Action Skill Cooldown",
                "CriticalDamage": "Critical Damage",
                "FFYLDuration": "Fight For Your Life Duration",
                "FFYLMovementSpeed": "Fight For Your Life Movement Speed",
                "GrenadeDamage": "Grenade Damage",
                "GunDamage": "Gun Damage",
                "GunFireRate": "Gun Fire Rate",
                "MaxHealth": "Maximum Health",
                "MeleeDamage": "Melee Damage",
                "RarityRate": "Loot Rarity",
                "RecoilReduction": "Recoil Reduction",
                "ReloadSpeed": "Reload Speed",
                "ShieldCapacity": "Shield Capacity",
                "ShieldRechargeDelay": "Shield Recharge Delay",
                "ShieldRechargeRate": "Shield Recharge Rate",
                "VehicleDamage": "Vehicle Damage",
                "ElementalDamage": "Elemental Damage",
            }

            def set_guardian_reward(reward_path, number):
                row = next((row for row in rank.rank_rewards if row.reward_data_path == reward_path), None)
                if row is None:
                    row = rank.rank_rewards.add(reward_data_path=reward_path)
                row.num_tokens = number

            for reward_path in sorted(bl3save.guardian_rank_rewards):
                asset_name = reward_path.rsplit("/", 1)[-1].split(".", 1)[0]
                suffix = asset_name.removeprefix("GuardianReward_")
                label = reward_labels.get(suffix, suffix)
                value = next((row.num_tokens for row in rank.rank_rewards
                              if row.reward_data_path == reward_path), 0)
                key = "guardian_" + re.sub(r"(?<!^)(?=[A-Z])", "_", suffix).lower()
                edit(key, label + " Guardian tokens", value,
                     lambda number, reward_path=reward_path: set_guardian_reward(reward_path, number),
                     100_000, group="Guardian Rank")
            edit("science_tokens", "Borderlands Science Tokens", profile.CitizenScienceCSBucksAmount,
                 lambda n: setattr(profile, "CitizenScienceCSBucksAmount", n))
            cards = profile.vault_card

            def set_chests(card_id, number):
                row = next((reward for reward in cards.vault_card_claimed_rewards if reward.vault_card_id == card_id), None)
                if row is None:
                    row = cards.vault_card_claimed_rewards.add(vault_card_id=card_id)
                row.vault_card_chests = number
                if not cards.last_active_vault_card_id:
                    cards.last_active_vault_card_id = card_id

            for card_id in range(1, 4):
                value = next((row.vault_card_chests for row in cards.vault_card_claimed_rewards
                              if row.vault_card_id == card_id), 0)
                edit(f"vault_card_{card_id}_chests", f"Vault Card {card_id} Chests", value,
                     lambda number, card_id=card_id: set_chests(card_id, number))
        if changes is not None:
            _check_keys(fields, changes)
            gvas.write(path, profile.SerializeToString())
    elif game == "bl4":
        from .bl4_inv import detect_kind
        from .bl4_progression import SDU_LABELS, SDU_RANKS, sdu_ranks, set_sdu_ranks

        data = engine._load(path, user_id)
        if detect_kind(data) != "profile":
            raise ValueError("Open a Borderlands 4 account profile")
        local = data.setdefault("domains", {}).setdefault("local", {})
        shared = local.setdefault("shared", {})
        currency = shared.setdefault("currencies", {})
        progression = local.setdefault("progression_shared", {})
        ranks = {}
        for prefix, rank in sdu_ranks(progression).items():
            edit("sdu_" + prefix, SDU_LABELS[prefix] + " upgrade level", rank,
                 lambda number, prefix=prefix: ranks.__setitem__(prefix, number), SDU_RANKS[prefix])
        for key, value in currency.items():
            if type(value) is int:
                label = str(key).replace("vaultcard", "Vault Card ").replace("_", " ").title()
                edit(key, label, value, lambda number, key=key: currency.__setitem__(key, number))
        for row in shared.get("experience") or []:
            if isinstance(row, dict) and row.get("type") and type(row.get("points")) is int:
                label = str(row["type"]).replace("VaultCard", "Vault Card ").replace("_", " ")
                edit(row["type"], label + " Points", row["points"],
                     lambda number, row=row: row.__setitem__("points", number))
        market = shared.get("blackmarket_items")
        if isinstance(market, list):
            for index, row in enumerate(market[:2], 1):
                if not isinstance(row, dict):
                    continue
                text(f"blackmarket_{index}_type", f"Black Market {index} item type",
                     row.get("blackmarket_itemtype"),
                     lambda value, row=row: row.__setitem__("blackmarket_itemtype", value),
                     group="Black Market")
                text(f"blackmarket_{index}_comp", f"Black Market {index} item maker",
                     row.get("blackmarket_itemcomp"),
                     lambda value, row=row: row.__setitem__("blackmarket_itemcomp", value),
                     group="Black Market", maximum=180)
                if type(row.get("blackmarket_gamestage")) is int:
                    edit(f"blackmarket_{index}_level", f"Black Market {index} item level",
                         row.get("blackmarket_gamestage"),
                         lambda number, row=row: row.__setitem__("blackmarket_gamestage", number),
                         70, 1, group="Black Market")
        if "blackmarket_trackerstate" in shared:
            flag("blackmarket_tracker", "Black Market finished",
                 bool(shared.get("blackmarket_trackerstate")),
                 lambda value: shared.__setitem__("blackmarket_trackerstate", value),
                 group="Black Market")
        cards = local.get("vault_cards")
        if isinstance(cards, dict) and cards.get("activated_card"):
            options = [{"value": f"VaultCard0{n}", "label": f"Vault Card {n}"} for n in range(1, 6)]
            current = str(cards.get("activated_card"))
            if current not in {row["value"] for row in options}:
                options.append({"value": current, "label": current})
            choice("vault_card_active", "Active Vault Card", current, options,
                   lambda value: cards.__setitem__("activated_card", value),
                   group="Vault Cards")
        if changes is not None:
            _check_keys(fields, changes)
            if ranks:
                set_sdu_ranks(progression, ranks)
            engine._save(path, data, user_id)

    if changes is not None:
        return [f"Updated {field['label']}" for field in fields if field["id"] in changes]
    return fields


def _check_keys(fields, changes):
    if not changes or changes.keys() - {field["id"] for field in fields}:
        raise ValueError("Those settings can't be changed on this profile.")
