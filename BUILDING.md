# Building Vault Save Studio on Windows

For the ready-to-run app, use the [portable download](https://github.com/Squ1ggs/VaultSaveStudio/releases/latest). These steps are for a local personal build under the [source licence](SOURCE-LICENSE.md).

## Tools

Use Windows x64, CPython 3.14 x64 with Tcl/Tk, Rust with the MSVC toolchain, and Visual Studio Build Tools with Desktop development with C++ and a Windows SDK. The app uses Microsoft Edge WebView2 and the x64 Visual C++ runtime.

## Build

Open PowerShell in the repository root. Use an isolated Python environment so the packaging step sees only the packages it needs.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
.\Build Windows EXE.ps1
python -m work.check_windows_release
```

The first build downloads Python packages and Rust crates. The script builds the Rust helper, collects the app and licence texts with PyInstaller, then writes the portable ZIP in the project root. Extract the whole ZIP to a writable folder. Keep both executables together.

## Where to look

| Folder | Contents |
| --- | --- |
| `host` and `bridge` | Windows interface, local API and working-copy operations |
| `engines` | Save formats, validation, character and gear editing |
| `cores` | Rust helper and Cargo lockfile |
| `web` | Workspaces, card calculator and bundled Toolbox interface |
| `xsave_bridge` | Account and cloud integration under its [separate licence](XSaveBridge-LICENSE.txt) |
| `third_party` | Format bindings, supporting data and licence texts |

The repository includes prebuilt data indexes and a bundled WebAssembly component. A local build uses those assets directly. Private test saves, upstream data extraction tools, account data and release signing keys are not required. Test with disposable copies and keep the game closed.
