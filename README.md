<div align="center">
<img src="screenshots/vault-save-studio.png" width="268" alt="Vault Save Studio · Open, Edit, Review, Install">
<p>One Windows editor for seven Borderlands games</p>
<p><strong>1.30.5</strong> · Windows x64 · Portable · Free for personal use</p>

[Download for Windows · Portable ZIP](https://github.com/Squ1ggs/VaultSaveStudio/releases/download/v1.30.5/VaultSaveStudio-1.30.5-portable.zip) · [Getting started](#getting-started) · [Game and platform guide](FEATURE_MATRIX.md) · [Editing guide](GUIDE.md) · [Release notes](CHANGELOG.md)
</div>

**Edit your Xbox Cloud saves and upload changes straight from Studio.** In Borderlands 2 and The Pre-Sequel, you can open your Xbox profile to change **Badass Rank, unspent tokens and individual bonuses**. Open a character instead to change your level, loadout or progress.

Xbox Cloud downloads and uploads are available for **Borderlands, Borderlands 2, The Pre-Sequel, Assault on Dragon Keep, Borderlands 3 and Tiny Tina’s Wonderlands**. Borderlands 4 supports local files only for now.

**Bring another character to Xbox** in BL2, The Pre-Sequel, BL3 and Wonderlands. Choose a matching local save and Studio will stage a copy in a free slot for review.

**Always keep a separate backup of your saves and profiles.** Before editing, copy the whole save folder somewhere outside the game’s save folder and any cloud sync folders. Keep the originals until you’ve loaded the edited save in game and checked your progress.

![Borderlands 4 Auto-fit showing a barrel swap and changes to damage, magazine size and DPS](screenshots/swap.png)

## A note from Squ1ggs

I’ve been working on Vault Save Studio for a while. It grew out of my work on XSave Bridge, Scooter’s Toolbox and Squ1ggs Boosting Tools. I wanted to open a Borderlands save, change a build or fix a profile, and know exactly what I was about to put back into the game. That’s why the same working copy, review and backup steps run through all seven workspaces.

I’d planned to wait until every feature on my list was in. As word spread about what’s possible with Xbox cloud saves and Badass Rank editing, more people started exploring it too. I think it’s time to put it in your hands. I want making a change and undoing it to feel just as straightforward in every game.

**This is my starting point for the public release.** If something behaves differently on your setup, [tell me which game, edition and platform you used](CONTRIBUTING.md). Please keep your saves and account details private.

— Squ1ggs

## Getting started

1. Download [VaultSaveStudio-1.30.5-portable.zip](https://github.com/Squ1ggs/VaultSaveStudio/releases/download/v1.30.5/VaultSaveStudio-1.30.5-portable.zip). The separate source archive is for building the app yourself.
2. Extract the entire ZIP to a writable folder. Keep **VaultSaveStudio.exe** and **vss-core.exe** together. Windows 10 or 11 x64 needs the [WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/) and [Visual C++ x64 Redistributable](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist).
3. Close the game and back up your saves. Launch **VaultSaveStudio.exe**, select your game and choose **Add save**.
4. Choose **Open to edit**. Use **Review** to check changes and undo edits. Export to a new file for your first test.

## Choose the right file

| I want to… | Start here |
| --- | --- |
| Change level, currency, equipment or progress | Open a character and choose **Character** or **Items**. |
| Edit Badass Rank, tokens or bonuses | Open the matching BL2 or Pre-Sequel profile and choose **Profile & Badass Rank**. These changes affect multiple characters. |
| Start another character | Choose **Add save → New character** and pick an unused slot. |
| Work with Xbox Cloud Saves | Choose a supported title and open **Xbox Cloud Saves**. Edit a local download. Preparing and confirming an upload are separate steps. |
| Inspect individual fields | Use **Review → Advanced** for searchable records, editable collections and a read-only hex view. |

![Borderlands 2 profile workspace with separate Badass Rank and unspent token fields](screenshots/rank.png)

## Seven workspaces

| Game | Highlights |
| --- | --- |
| Borderlands Classic & Enhanced | Proficiencies, equipment parts and campaign progress |
| Borderlands 2 | Badass bonuses, OP levels, loadouts and hybrid saves |
| Borderlands: The Pre-Sequel | Skill trees, Fusion, vehicle unlocks and profile editing |
| Tiny Tina’s Assault on Dragon Keep | Extra True Vault Hunter playthrough, boosted XP copies, skills and equipment |
| Borderlands 3 | Class changes, Mayhem, Guardian Rank and named gear parts |
| Tiny Tina’s Wonderlands | Fatemakers, inventory and Myth Rank |
| Borderlands 4 | Guided gear editing, live weapon cards and Scooter’s Toolbox |

In **Borderlands 4**, try a part to preview its effect before committing. **Manual** preserves your part order for hybrid builds. **Auto-fit** fills known dependencies and can replace occupied slots. Review its warnings. The live card uses the Squ1ggs Boosting Tools calculator to estimate base stats before skills and buffs. No separate calculator download is needed.

### Another run through Dragon Keep

Choose **Add boosted XP save** to create a separate level 99,999 character with True Vault Hunter selected. Studio puts that copy in the next free save slot. The extra playthrough may appear in the menu. Studio raises lower saved region and mission stages toward 35, so kills and missions may award a little more XP. The game can reset scaling. Don’t expect instant levels.

## Bringing a save across platforms

![Add a save dialog with local, Xbox and PlayStation options](screenshots/sources.png)

PlayStation support has had some testing, but it could use a little more. As always, if you run into any bugs or issues on any platform, [let me know](CONTRIBUTING.md) so I can look into them.

### Upload an edited Xbox save

1. Pick the game, open **Xbox Cloud Saves**, connect your account and download your save.
2. Edit the character or profile in your working copy. **Install locally** updates the downloaded files on your PC.
3. Choose **Prepare upload**, check the account and changed files, then **Review upload** and confirm.

**Adding another character?** In **BL2, The Pre-Sequel, BL3 and Wonderlands**, open a matching Xbox download and select **Add character to a free slot**. Choose a local character save, check the new slot, then prepare and confirm the upload. This has been tested on console in BL3 and Wonderlands. Fully quit the game before you upload. See the [platform guide](FEATURE_MATRIX.md#console-files) for console file requirements.

## Support and credits

Vault Save Studio, XSave Bridge, Scooter’s Toolbox and Squ1ggs Boosting Tools are projects by Squ1ggs. Studio uses the Boosting Tools calculator for Borderlands 4 item previews. Community gear packs are credited in the [gear library](engines/data/starter_library/SOURCES.md).

[Report a problem](CONTRIBUTING.md) · [Privacy and security](SECURITY.md) · [Freeware licence](LICENSE.txt) · [Third-party notices](third_party/NOTICES.txt)

I’ve put the source here so you can see how Studio handles your saves and [build it yourself](BUILDING.md). You’re welcome to inspect it and make personal builds. Please ask before reusing Studio code in another editor or distributing a modified build. See the [source licence](SOURCE-LICENSE.md) for the details. Separately licensed components keep their own terms.

Vault Save Studio is an unofficial community tool by Squ1ggs. It is independent of Gearbox, 2K, Microsoft and Sony.
