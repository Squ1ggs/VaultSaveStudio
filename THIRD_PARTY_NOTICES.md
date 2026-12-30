# Third-party notices

| Component | Role | License / note |
|-----------|------|----------------|
| Python | runtime | PSF |
| protobuf / google.protobuf | Oak message decoding | See the bundled protobuf license |
| PyYAML | BL4 YAML | MIT |
| pycryptodome | BL4 AES | See bundled PyCryptodome copyright and licence terms |
| PyInstaller | packaging | GPL with exception |
| apocalyptech Oak bindings, bl3save and ttwlsave | BL3/TTWL format bindings | zlib/libpng — see `third_party/notices/APOCALYPTECH-ZLIB.txt` |
| Studio Willow codec | BL2, TPS and Dragon Keep | Local implementation. Challenge identifiers and numeric goals were cross-checked against game format data in the previous apocalyptech / pclifford tooling. No library code or challenge descriptions are distributed. |
| Gibbed Borderlands 2 and BorderlandsOz GameInfo | PC asset IDs and names | See `third_party/notices/GIBBED-BORDERLANDS2.txt` and `third_party/notices/GIBBED-BORDERLANDSOZ.txt` |
| monokrome/bl4 | Supplementary BL4 part names | BSD 2-Clause, see `third_party/notices/MONOKROME-BL4.txt` |
| Studio BL3 catalog | Local gear layouts and database-generated drafts | Generated from numeric slot choices and the existing Oak serial and naming databases. The Oak notices still apply. |
| Sparfire’s gear codes via [oloko64/borderlands-2-item-codes](https://github.com/oloko64/borderlands-2-item-codes/tree/20b66de8ccfb529aca7b371b0c0135231427c545) | Offline BL2 gear library | Validated and deduplicated CSV derived from the Markdown catalog, see `third_party/notices/OLOKO64-BL2-MIT.txt` |

Vault Save Studio includes the embedded XSave Bridge components under their MIT notice. Open Help → Credits and licences for the bundled texts. BL2 and TPS model and texture bytes are read at runtime from locally installed games after file checks. Dragon Keep can display BL2 reference assets. The preview renderer and estimated shapes are implemented in Studio.

The BL2 Badass bonus codec references the profile format documented by [swimmesberger/bo2-profile-editor](https://github.com/swimmesberger/bo2-profile-editor).

The BL4 workspace bundles Scooter’s Toolbox V2 by Squ1ggs. Its license and contributor notices are bundled alongside its assets.

Studio generates the BL1 campaign index from locally installed Classic and Enhanced game definitions, including mission objectives and challenge thresholds. WSG counter mappings and legacy asset aliases retain compatibility with older saves. Challenge IDs were previously cross-checked against [LiquidDeath911's WillowTree release](https://github.com/LiquidDeath911/WillowTree). Studio supports WillowTree text and Locker interchange. No WillowTree program or PartsDb export is required.

BL2 and TPS vehicle paint choices come from the open character and local game installations. Studio ships generated name indexes including labels from game localization data.

For the Willow campaign editor, BL2 mission names, station names, and skill labels were cross-checked against [KillianM00’s BL2 Save Editor](https://github.com/KillianM00/bl2-save-editor). The catalogs also use asset IDs and game metadata observed in BL2 and TPS save records. Studio implements the campaign and appearance workflows in its own code.

Studio generates BL2 extra runs from the mission catalog and the open character. Pending rewards are built from existing serials and Studio slot rules. The old xcier/Project-2 template is excluded. A roster fingerprint recognizes older exports. BL1 preset design also referenced observed Project-2 combinations. The build does not include those saves.

Studio builds the BL3 and Wonderlands cosmetic selectors at runtime using the apocalyptech bl3save and ttwlsave tables covered by the included zlib notices. The separate research exports, unused CLI scripts and second copy of the Wonderlands bindings are excluded. BL4 builds its cosmetic selector from the existing Toolbox unlock table and labels; the separate BL4 research JSON is not bundled. Toolbox data provenance remains in scope.

The generated Oak bindings use schemas originating from Gibbed/Borderlands3Protos and the apocalyptech projects. The original schema files are omitted.

## Runtime and licence texts

Open **Help → Credits and licences** for the bundled terms. The portable download also includes the [licence directory](third_party/notices) and [XSave Bridge licence](XSaveBridge-LICENSE.txt).

The Windows build uses CPython, Tcl/Tk, OpenSSL, zlib, libffi, WebView2 and Python packages listed in PYTHON-PACKAGES.txt. VSS-CORE-dependencies.txt covers the native helper. The Toolbox assets include Go WebAssembly, js-yaml, pako and CryptoJS.

The unmodified certifi CA bundle is distributed under MPL 2.0. [Download the corresponding certifi source distribution](https://pypi.org/project/certifi/2026.11.20/#files).

Vault Save Studio UI, safety workflow, and engine wrappers are original Squ1ggs / project code.
Borderlands is a trademark of Gearbox / 2K. This project is unofficial.

BL1 gear preview bundles a Studio index of game identifiers, names and numerical definitions read from installed Classic and GOTY Enhanced packages. Studio implements the calculation and preview. The scaling and spread relationships can be cross-checked against the documented [part effects](https://blmodding.wikidot.com/prefix-title-effects) and [original damage measurements](https://borderlands.fandom.com/wiki/Forum:Gun_Damage_Math%3F).

## Borderlands 4 item cards

The live preview uses the offline Squ1ggs Boosting Tools calculator, adapted for Vault Save Studio by Squ1ggs. The stat and Auto-fit indexes are generated from the local SQBT Nexus data export. Game names and data remain the property of their respective owners. Stat previews are estimates.
