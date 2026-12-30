param([switch]$ReuseCore, [switch]$SkipUserLibrary, [switch]$IncludeUserLibrary)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

$versionLine = Select-String -Path "config.py" -Pattern 'APP_VERSION\s*=\s*"([^"]+)"'
$version = $versionLine.Matches[0].Groups[1].Value
$core = Join-Path $Root "vss-core.exe"

if (-not $ReuseCore) {
    Write-Host "Building vss-core..."
    Push-Location cores
    try {
        cargo build --release --locked
        if ($LASTEXITCODE -ne 0) { throw "The Rust core build failed." }
        Copy-Item "target\release\vss-core.exe" $core -Force
    } finally {
        Pop-Location
    }
}
if (-not (Test-Path -LiteralPath $core -PathType Leaf)) { throw "vss-core.exe is missing. Build the core first." }

Write-Host "Building Vault Save Studio..."
python -m PyInstaller --noconfirm VaultSaveStudio.spec
if ($LASTEXITCODE -ne 0) { throw "The Windows app build failed. Install requirements.txt before building." }

python -m work.package_portable
if ($LASTEXITCODE -ne 0) { throw "Portable verification failed." }
Write-Host "Portable package verified for $version"
