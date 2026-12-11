#Requires -Version 5.1
<#
.SYNOPSIS
    BetterIt uninstaller - removes BetterIt completely from the system.

.DESCRIPTION
    Removes, in order:

    1. The running BetterIt process (if any).
    2. The per-user installation directory
       %LOCALAPPDATA%\Programs\BetterIt  (exe, docs, version file).
    3. The Windows startup shortcut  ...\Startup\BetterIt.lnk
       (plus any legacy  BetterIt-Installer.lnk  from older installs).
    4. Legacy install locations  C:\BetterIt  and
       C:\Program Files\BetterIt  (older builds, best effort).
    5. The user data directory  %APPDATA%\BetterIt
       (settings, tags and API keys) - ASKED SEPARATELY, because this
       deletes the API keys the user configured.

    No administrator privileges required. Legacy system-level folders
    that cannot be removed without elevation are reported instead.

.NOTES
    GitHub: https://github.com/KavimugilRajasekar/BetterIt
    Install command and docs: see the repository README.
#>

$ErrorActionPreference = "Stop"

# -----------------------------------------------------------------------------
# Constants
# -----------------------------------------------------------------------------

$RepoUrl   = "https://github.com/KavimugilRajasekar/BetterIt"

$InstallDir     = Join-Path $env:LOCALAPPDATA "Programs\BetterIt"
$UserDir        = Join-Path $env:APPDATA "BetterIt"

# Legacy locations from older installers (v1.0.x)
$LegacyDirs     = @("C:\BetterIt", (Join-Path $env:ProgramFiles "BetterIt"))

$StartupDir     = [Environment]::GetFolderPath("Startup")
$StartupLnk     = Join-Path $StartupDir "BetterIt.lnk"
$LegacyLnk      = Join-Path $StartupDir "BetterIt-Installer.lnk"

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
    $installed = (Test-Path $InstallDir) -or (Test-Path $UserDir) -or
                 (Test-Path $StartupLnk) -or (Test-Path $LegacyLnk)
    foreach ($d in $LegacyDirs) { if (Test-Path $d) { $installed = $true } }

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

    # -- 4. Remove legacy install locations (older builds, best effort) ------
    foreach ($d in $LegacyDirs) {
        if (Test-Path $d) {
            Write-Host "  > Removing legacy location $d ..." -ForegroundColor Gray
            try {
                Remove-Item $d -Recurse -Force -ErrorAction Stop
                Write-Host "  [OK] Removed." -ForegroundColor Green
            }
            catch {
                Write-Host "  [!] Could not remove $d - it needs an admin terminal." -ForegroundColor Yellow
                Write-Host "      Delete it manually later:  Remove-Item '$d' -Recurse -Force" -ForegroundColor Yellow
            }
        }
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
