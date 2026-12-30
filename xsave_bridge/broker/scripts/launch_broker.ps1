# XSave Bridge — start storage_broker.ps1 inside the Xbox PC app package (current user, no elevation).
# Original MIT implementation. Not affiliated with Microsoft.
param(
  [Parameter(Mandatory = $true)]
  [ValidatePattern('^[^"\r\n]+$')]
  [string]$Metadata,

  [Parameter(Mandatory = $true)]
  [ValidatePattern('^[^"\r\n]+$')]
  [string]$Output,

  [Parameter(Mandatory = $true)]
  [ValidatePattern('^XSaveBridge-[0-9a-f]{32}$')]
  [string]$PipeName
)

$ErrorActionPreference = 'Stop'
$brokerScript = Join-Path $PSScriptRoot 'storage_broker.ps1'
$brokerArgs = '-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "' + $brokerScript + '" -Metadata "' + $Metadata + '" -PipeName "' + $PipeName + '" -ReadyFile "' + $Output + '"'
$powershell = Join-Path $env:SystemRoot 'System32/WindowsPowerShell/v1.0/powershell.exe'

function Write-LauncherError([string]$message, [string]$errorType = 'LauncherError', [string]$hresult = '') {
  $record = [ordered]@{
    launcherError = $message
    errorType     = $errorType
    hresult       = $hresult
    complete      = $true
  }
  try {
    [IO.File]::WriteAllText($Output, ($record | ConvertTo-Json -Compress), (New-Object Text.UTF8Encoding $false))
  }
  catch { }
}

try {
  $pkg = Get-AppxPackage -Name Microsoft.GamingApp -ErrorAction SilentlyContinue
  if ($null -eq $pkg) {
    Write-LauncherError 'Xbox PC app (Microsoft.GamingApp) is not installed'
    exit 1
  }

  Invoke-CommandInDesktopPackage `
    -PackageFamilyName 'Microsoft.GamingApp_8wekyb3d8bbwe' `
    -AppId 'Microsoft.Xbox.App' `
    -Command $powershell `
    -Args $brokerArgs `
    -PreventBreakaway `
    -ErrorAction Stop

  # Stay alive until the in-package broker writes ready/error (or we time out).
  $deadline = (Get-Date).AddSeconds(85)
  $readyObj = $null
  while ((Get-Date) -lt $deadline) {
    if (Test-Path -LiteralPath $Output) {
      try {
        $readyObj = Get-Content -LiteralPath $Output -Raw -ErrorAction Stop | ConvertFrom-Json
        if ($readyObj.ok -or $readyObj.ready -or $readyObj.error -or $readyObj.launcherError -or $readyObj.complete) {
          break
        }
      }
      catch { }
    }
    Start-Sleep -Milliseconds 250
  }
  if ($null -eq $readyObj) {
    Write-LauncherError 'Timed out waiting for Xbox app broker ready signal'
    exit 1
  }
  if (-not ($readyObj.ok -or $readyObj.ready)) {
    exit 1
  }
  # Keep this process alive for the in-package broker lifetime so host "process"
  # handles stay meaningful — do not exit 0 at ready (that made alive=false).
  $brokerPid = 0
  try { $brokerPid = [int]$readyObj.pid } catch { $brokerPid = 0 }
  if ($brokerPid -gt 0) {
    while ($true) {
      try {
        Get-Process -Id $brokerPid -ErrorAction Stop | Out-Null
        Start-Sleep -Seconds 1
      }
      catch { break }
    }
  }
  exit 0
}
catch {
  $hr = ('0x{0:X8}' -f ($_.Exception.HResult -band 0xffffffffL))
  Write-LauncherError ([string]$_.Exception.Message) $_.Exception.GetType().FullName $hr
  throw
}
