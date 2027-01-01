# Vault Save Studio 1.30.5

## Badass stats

- In Borderlands 2, The Pre-Sequel and Dragon Keep, Badass stats can now be set up to 9,975,792.3. That is the most the save can store.
- Studio had been using its own lower max of 99,999 to avoid issues for some users.
- There is still a warning. Very high stats fill the Badass bar quickly, so keep Badass Rank low. A maxed rank with very high stats can reroll the bonuses. You can use the full max at your own caution.
- Dragon Keep **Add boosted XP save** stays on Dragon Keep. A level 99,999 boost copy is no longer treated as a Borderlands 2 save.

Extract the full ZIP to a new writable folder and run **VaultSaveStudio.exe**. Keep **vss-core.exe** beside it. Back up your original saves separately before editing.

# Vault Save Studio 1.30.4

## Badass tokens

- In Borderlands 2, The Pre-Sequel and Dragon Keep, token writes stop at 62,530. That is the most the game can take. Higher token counts can cause problems in game.
- Very high stat bonuses fill the Badass bar quickly, so keep Badass Rank low. A maxed rank with very high stats can reroll the bonuses.
- Dragon Keep **Add boosted XP save** now uses the next free save slot. You do not need to pick a save file.

Extract the full ZIP to a new writable folder and run **VaultSaveStudio.exe**. Keep **vss-core.exe** beside it. Back up your original saves separately before editing.

# Vault Save Studio 1.30.3

## Wonderlands appearance editing and portable packaging

- Studio now reads Wonderlands appearance slots and equipped emotes directly from the character. If an emote points to an invalid slot, Studio leaves the look untouched.
- The portable download has one licence file. You can also open **Help → Credits and licences** to look up individual components.
- Community gear packs are still included.

Extract the full ZIP to a new writable folder and run **VaultSaveStudio.exe**. Keep **vss-core.exe** beside it. Back up your original saves separately before editing.

# Vault Save Studio 1.30.2

## Xbox improvements for Borderlands 3 and Wonderlands

- Borderlands 3 profile edits from Xbox downloads now load correctly in game.
- Characters added from a PC save now use the Xbox save format, so their names show correctly.
- Studio now double-checks Borderlands 3 and Wonderlands profiles before saving an edit.

Adding characters and editing profiles have now been tested on console in both games.

If you have a Borderlands 3 Xbox profile edit from an earlier version that you haven’t uploaded yet, download the game again and redo the edit in 1.30.2.

Fully quit the game on your console before you upload. If the game asks which save to use afterwards, choose the cloud save. Always keep a separate backup outside your game and cloud folders.

# Vault Save Studio 1.30.1

## Add a character to an Xbox Cloud download

Borderlands 3 and Tiny Tina’s Wonderlands now join Borderlands 2 and The Pre-Sequel in supporting **Add character to a free slot**. Open a matching Xbox download, choose a local character and review the new slot. For BL3 and Wonderlands the copy receives its own character ID. The source file stays unchanged.

Choose **Prepare upload**, check the account and slot, then confirm. Studio checks for a newly occupied cloud slot before writing. If the slot is taken, download again and check the character list.

This workflow has been tested with disposable local downloads and simulated transfers. Live Xbox sync and in-game acceptance still need confirmation. Always keep a separate backup outside your game and cloud folders.

# Vault Save Studio 1.30.0

## Borderlands 4

- Live item cards now use the offline calculator from Squ1ggs Boosting Tools. Change a part or level to compare estimated stats with the original item.
- Auto-fit uses the same SQBT data as the card preview across 26 weapon families. Manual editing stays available for custom builds.
- Card calculations run in the background. The calculator releases its catalog after two idle minutes.
- Corrected flat magazine bonuses that could disappear when the base capacity changed. Primary elemental gear can show damage over time and effect chance.

## Preview limits

Estimates can differ from game values, especially accuracy, shotgun damage and DPS. Unknown parts, custom mods and unusual combinations can leave a card incomplete. Confirm important builds in game before replacing your original save.

# Vault Save Studio 1.29.0

## Changes since 1.28.1

- Borderlands 4 now keeps the item catalog in memory across card previews. Changing a part or level can reuse the same local calculator. If the worker exits, the next calculation starts a new one.
- Help includes the Studio freeware terms and updated runtime credits. The portable ZIP includes readable copies.
- The guide covers file selection, account ranks, item editing, backups and Xbox downloads.

## Known limits

Use the [game and platform guide](FEATURE_MATRIX.md) to check your save type. Card values are estimates before character buffs. Hybrid builds and unsupported combinations may behave differently in game. Auto-fit can leave unresolved requirements. Check the warnings before applying changes.

Encrypted Vita files and sealed PS4 packages require a supported decrypted file. Studio cannot sign Xbox 360 CON packages. Borderlands 4 does not support Xbox Cloud Saves. The original Borderlands garage is read-only. Dragon Keep has no Torgue Token field.

Keep independent backups. A successful file check cannot confirm that a game or console will accept an edit.
