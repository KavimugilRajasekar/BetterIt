#Requires -Version 5.1
<#
.SYNOPSIS
    BetterIt uninstaller - removes BetterIt completely from the system.

.DESCRIPTION
    Removes, in order:

    1. The running BetterIt process (if any).
    2. The installation directory  C:\BetterIt  (exe, docs, version file).
    3. The Windows startup shortcut  ...\Startup\BetterIt.lnk
       (plus any legacy  BetterIt-Installer.lnk  from older installs).
    4. Legacy install location  C:\Program Files\BetterIt  (older builds).
    5. The user data directory  %APPDATA%\BetterIt
       (settings, tags and API keys) - ASKED SEPARATELY, because this
       deletes the API keys the user configured.

    The script self-elevates to Administrator when needed.

.NOTES
    GitHub: https://github.com/KavimugilRajasekar/BetterIt
    Install command and docs: see the repository README.
#>

$ErrorActionPreference = "Stop"

# -----------------------------------------------------------------------------
# Constants
# -----------------------------------------------------------------------------

$RepoUrl   = "https://github.com/KavimugilRajasekar/BetterIt"

$InstallDir     = "C:\BetterIt"
$LegacyDir      = Join-Path $env:ProgramFiles "BetterIt"
$UserDir        = Join-Path $env:APPDATA "BetterIt"

$StartupDir     = [Environment]::GetFolderPath("Startup")
$StartupLnk     = Join-Path $StartupDir "BetterIt.lnk"
$LegacyLnk      = Join-Path $StartupDir "BetterIt-Installer.lnk"

# -----------------------------------------------------------------------------
# Self-elevation (re-launch as Administrator if needed)
# -----------------------------------------------------------------------------

$currentIdentity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal       = New-Object Security.Principal.WindowsPrincipal($currentIdentity)

if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Host "  Requesting administrator privileges..." -ForegroundColor Cyan

    # When run via "irm ... | iex" there is no script file on disk,
    # so download the script to a temp file and elevate that instead.
    $elevatePath = $PSCommandPath
    if (-not $elevatePath) {
        $rawUrl     = "https://raw.githubusercontent.com/KavimugilRajasekar/BetterIt/main/BetterIt/installer/Uninstall-BetterIt.ps1"
        $elevatePath = Join-Path $env:TEMP "Uninstall-BetterIt.ps1"
        $ProgressPreference = "SilentlyContinue"
        Invoke-WebRequest -Uri $rawUrl -OutFile $elevatePath -UseBasicParsing
        $ProgressPreference = "Continue"
    }

    Start-Process -FilePath "powershell.exe" `
        -ArgumentList "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "`"$elevatePath`"" `
        -Verb RunAs
    exit
}

# -----------------------------------------------------------------------------
# Main
# -----------------------------------------------------------------------------

try {
    Clear-Host
    Write-Host ""
    Write-Host "  BetterIt Uninstaller" -ForegroundColor Cyan
    Write-Host "  ---------------------------------------------" -ForegroundColor DarkGray
    Write-Host ""

    # -- 0. Is there anything to remove? ------------------------------------
    $installed = (Test-Path $InstallDir) -or (Test-Path $LegacyDir) -or
                 (Test-Path $StartupLnk) -or (Test-Path $UserDir)

    if (-not $installed) {
        Write-Host "  BetterIt is not installed on this system. Nothing to do." -ForegroundColor Yellow
        Write-Host ""
        Read-Host "  Press Enter to close"
        exit 0
    }

    # -- 1. Stop the running application -------------------------------------
    $proc = Get-Process -Name "BetterIt" -ErrorAction SilentlyContinue
    if ($proc) {
        Write-Host "  > Stopping the running BetterIt..." -ForegroundColor Gray
        Stop-Process -Name "BetterIt" -Force -ErrorAction SilentlyContinue
        Start-Sleep -Seconds 2
        Write-Host "  [OK] Stopped." -ForegroundColor Green
    }
    else {
        Write-Host "  > BetterIt is not running." -ForegroundColor Gray
    }

    # -- 2. Remove the installation directory --------------------------------
    if (Test-Path $InstallDir) {
        Write-Host "  > Removing $InstallDir ..." -ForegroundColor Gray
        Remove-Item $InstallDir -Recurse -Force -ErrorAction SilentlyContinue
        if (-not (Test-Path $InstallDir)) {
            Write-Host "  [OK] Removed." -ForegroundColor Green
        }
        else {
            throw "Could not fully remove $InstallDir (file in use?)."
        }
    }
    else {
        Write-Host "  > Install directory not present ($InstallDir)." -ForegroundColor Gray
    }

    # -- 3. Remove the startup shortcut (plus legacy) -------------------------
    foreach ($lnk in @($StartupLnk, $LegacyLnk)) {
        if (Test-Path $lnk) {
            Write-Host "  > Removing startup shortcut $(Split-Path $lnk -Leaf) ..." -ForegroundColor Gray
            Remove-Item $lnk -Force -ErrorAction SilentlyContinue
            Write-Host "  [OK] Removed." -ForegroundColor Green
        }
    }
    if (-not (Test-Path $StartupLnk) -and -not (Test-Path $LegacyLnk)) {
        Write-Host "  [OK] Startup folder is clean." -ForegroundColor Green
    }

    # -- 4. Remove legacy install location (older builds) --------------------
    if (Test-Path $LegacyDir) {
        Write-Host "  > Removing legacy location $LegacyDir ..." -ForegroundColor Gray
        Remove-Item $LegacyDir -Recurse -Force -ErrorAction SilentlyContinue
        Write-Host "  [OK] Removed." -ForegroundColor Green
    }

    # -- 5. User data (settings, tags, API keys) - ask separately -------------
    Write-Host ""
    if (Test-Path $UserDir) {
        Write-Host "  User data (settings, tags, API keys) found in:" -ForegroundColor White
        Write-Host "    $UserDir" -ForegroundColor White
        Write-Host ""
        $keep = Read-Host "  Delete it too? This removes your API keys. (Y/N)"
        if ($keep -match "^[Yy]") {
            Remove-Item $UserDir -Recurse -Force -ErrorAction SilentlyContinue
            if (-not (Test-Path $UserDir)) {
                Write-Host "  [OK] User data removed." -ForegroundColor Green
            }
            else {
                Write-Host "  [!] Some files in $UserDir could not be removed." -ForegroundColor Yellow
            }
        }
        else {
            Write-Host "  [OK] User data kept (reinstalling will reuse your settings)." -ForegroundColor Green
        }
    }
    else {
        Write-Host "  No user data found ($UserDir)." -ForegroundColor Gray
    }

    # -- Done -----------------------------------------------------------------
    Write-Host ""
    Write-Host "  BetterIt has been removed from this system." -ForegroundColor Green
    Write-Host ""
    Write-Host "  If you ever want it back:" -ForegroundColor Gray
    Write-Host "  $RepoUrl" -ForegroundColor Cyan
    Write-Host ""
    Read-Host "  Press Enter to close"
    exit 0
}
catch {
    Clear-Host
    Write-Host ""
    Write-Host "  BetterIt Uninstall Failed" -ForegroundColor Red
    Write-Host "  ---------------------------------------------" -ForegroundColor DarkGray
    Write-Host ""
    Write-Host "  $($_.Exception.Message)" -ForegroundColor Red
    Write-Host ""
    Read-Host "  Press Enter to close"
    exit 1
}
