# Vault Save Studio 1.30.5

**Always keep a separate backup of your saves and profiles.** Before editing, copy the whole save folder somewhere outside the game’s save folder and any cloud sync folders. Keep the originals until you’ve loaded the edited save in game and checked your progress.

## Getting started

Extract the entire portable ZIP to a writable folder. Keep VaultSaveStudio.exe and vss-core.exe together. Start VaultSaveStudio.exe, choose your game and select **Add save**. Keep a separate copy of any important save.

1. Choose a local character, an account profile, a supported console file or an Xbox download.
2. Choose **Open to edit**. Studio makes a working copy. Character level and money belong to the character. For Badass Rank, Guardian Rank or Myth Rank, open the matching account profile. In Borderlands 2, The Pre-Sequel and Dragon Keep, token writes stop at 62,530, the most the game can take. Higher token counts can cause problems in game. Studio used to stop Badass stats at 99,999. That was Studio's own limit, kept lower to avoid issues for some users. Stats can now go up to 9,975,792.3. There is still a warning: very high stats fill the Badass bar quickly, so keep Badass Rank low. A maxed rank with very high stats can reroll the bonuses. You can use the full max at your own caution.
3. Apply your edits. **Review** includes undo, redo, backups and Advanced tools. For an extra copy, export to a new name.
4. Close the game before installing. **Install** replaces a supported local save after making a backup. Character creation, export and console package output write separate files.

## Creating a character

Use **Add save → New character** and choose a class. The first Borderlands also offers Classic and Enhanced editions. Pick an unused slot. For Borderlands 2, The Pre-Sequel and Dragon Keep, use a name such as Save0002.sav. For Borderlands 3 and Wonderlands, use an unused hexadecimal slot such as A.sav. A new character may use an existing local character as a starting point. Check progression in game before relying on the new save.

## Making gear

**Items → Add gear** opens the catalog. Select an item and choose **Edit parts & stats** to work on a copy or apply changes. Use **New gear**, **New weapon**, **New item** or **Create gear** to start a build. To copy parts, click the source item and check the other items in the same family. **Sync parts** identifies the source before applying the batch.

In Borderlands 4, **Manual** lets you mix parts and keep your chosen order. **Auto-fit** checks known slot requirements when adding or replacing parts. Use **Fit section** to check the current section. Review warnings and choose **Undo part edit** to step back. The weapon card uses the Squ1ggs Boosting Tools calculator to estimate base performance before character bonuses. Unknown parts can make a preview incomplete. The game can change or discard unsupported gear.

**Simple** and **Guided** add a separate item to the local working backpack or profile bank. **Tools → Item code reader** identifies items and reads multiple codes. For full save editing, open **Advanced → Load working copy**. Choose **Apply to working copy** before switching saves.

## Xbox Cloud Saves

Choose a supported game first. Only downloads with a matching Xbox title ID appear in its cloud list. A download with missing or inconsistent title information will not open as an Xbox library. Borderlands 4 has no Xbox Cloud support.

Download, edit the local copy, then choose **Install locally**. In Borderlands 2, The Pre-Sequel, Borderlands 3 and Wonderlands, choose **Add character to a free slot** in an existing Xbox download to stage a matching local character. Check the new slot before uploading. To send changes, choose **Prepare upload**, check the account and affected files, then review and confirm the upload. Fully quit the game on your console first. If the game asks which save to use afterwards, choose the cloud save. Keep a separate backup.

## Advanced editing

**Review → Advanced** contains searchable raw fields, editable collections and a read-only hex inspector. Available records depend on the save. An address such as 0x200 jumps to the row containing that byte. Raw edits can break progress even if Studio can reopen the file. Try changes on a separate character first.

See FEATURE_MATRIX.md for supported workflows and RELEASE_1.30.5.md for changes and limitations.

