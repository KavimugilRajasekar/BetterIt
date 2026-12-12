#Requires -Version 5.1
<#
.SYNOPSIS
    BetterIt uninstaller - removes BetterIt completely from the system.

.DESCRIPTION
    Removes, in order:

    1. The running BetterIt process (if any) - detects both BetterIt.exe
       and  python run.py  (dev mode) via the PID file written by the app.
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
    The terminal is NOT closed after the script finishes.

.NOTES
    GitHub: https://github.com/KavimugilRajasekar/BetterIt
    Install command and docs: see the repository README.
#>

$ErrorActionPreference = "Stop"

# -----------------------------------------------------------------------------
# Constants
# -----------------------------------------------------------------------------

$RepoUrl    = "https://github.com/KavimugilRajasekar/BetterIt"

$InstallDir = Join-Path $env:LOCALAPPDATA "Programs\BetterIt"
$UserDir    = Join-Path $env:APPDATA "BetterIt"
$PidFile    = Join-Path $env:LOCALAPPDATA "BetterIt\betterit.pid"

# Legacy locations from older installers (v1.0.x)
$LegacyDirs = @("C:\BetterIt", (Join-Path $env:ProgramFiles "BetterIt"))

$StartupDir = [Environment]::GetFolderPath("Startup")
$StartupLnk = Join-Path $StartupDir "BetterIt.lnk"
$LegacyLnk  = Join-Path $StartupDir "BetterIt-Installer.lnk"

# -----------------------------------------------------------------------------
# Helper: stop the running BetterIt instance (exe OR python dev mode)
# -----------------------------------------------------------------------------

function Stop-BetterIt {
    $stopped = $false

    # Method 1 - PID file (works for both BetterIt.exe and python run.py)
    if (Test-Path $PidFile) {
        try {
            $pid = [int](Get-Content $PidFile -Raw).Trim()
            $proc = Get-Process -Id $pid -ErrorAction SilentlyContinue
            if ($proc) {
                Write-Host "  > Stopping BetterIt (PID $pid, '$($proc.ProcessName)')..." -ForegroundColor Gray
                Stop-Process -Id $pid -Force -ErrorAction SilentlyContinue

                $waited = 0
                while ((Get-Process -Id $pid -ErrorAction SilentlyContinue) -and $waited -lt 10) {
                    Start-Sleep -Milliseconds 500
                    $waited++
                }
                $stopped = $true
            }
        } catch { }

        # Remove the PID file regardless - it is inside UserDir which we may
        # delete anyway, but clean it here so it doesn't block an early exit.
        Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
    }

    # Method 2 - fallback: match by process name (BetterIt.exe only)
    $byName = Get-Process -Name "BetterIt" -ErrorAction SilentlyContinue
    if ($byName) {
        Write-Host "  > Stopping BetterIt.exe (process name match)..." -ForegroundColor Gray
        Stop-Process -Name "BetterIt" -Force -ErrorAction SilentlyContinue

        $waited = 0
        while ((Get-Process -Name "BetterIt" -ErrorAction SilentlyContinue) -and $waited -lt 10) {
            Start-Sleep -Milliseconds 500
            $waited++
        }
        $stopped = $true
    }

    if ($stopped) {
        # Confirm nothing is still running
        $stillAlive = (Get-Process -Name "BetterIt" -ErrorAction SilentlyContinue)
        if ($stillAlive) {
            throw "BetterIt is still running and could not be stopped (PID $($stillAlive.Id)). Close it manually and try again."
        }
        Write-Host "  [OK] Stopped." -ForegroundColor Green
    }
    else {
        Write-Host "  > BetterIt is not running." -ForegroundColor Gray
    }
}

# -----------------------------------------------------------------------------
# Main
# -----------------------------------------------------------------------------

$success = $false

try {
    Clear-Host
    Write-Host ""
    Write-Host "  BetterIt Uninstaller" -ForegroundColor Cyan
    Write-Host "  ---------------------------------------------" -ForegroundColor DarkGray
    Write-Host ""

    # -- 0. Is there anything to remove? ------------------------------------
    $installed = (Test-Path $InstallDir) -or (Test-Path $UserDir) -or
                 (Test-Path $StartupLnk) -or (Test-Path $LegacyLnk) -or
                 (Test-Path $PidFile)
    foreach ($d in $LegacyDirs) { if (Test-Path $d) { $installed = $true } }

    if (-not $installed) {
        Write-Host "  BetterIt does not appear to be installed on this system." -ForegroundColor Yellow
        Write-Host ""
        Read-Host "  Press Enter to continue"
        return
    }

    # -- 1. Stop the running application ------------------------------------
    Stop-BetterIt

    # -- 2. Remove the installation directory -------------------------------
    if (Test-Path $InstallDir) {
        Write-Host "  > Removing $InstallDir ..." -ForegroundColor Gray

        # Walk files deepest-first so we know exactly which file is locked
        Get-ChildItem $InstallDir -Recurse -Force -ErrorAction SilentlyContinue |
            Sort-Object FullName -Descending |
            ForEach-Object {
                try {
                    Remove-Item $_.FullName -Force -ErrorAction Stop
                } catch {
                    throw "Cannot remove '$($_.FullName)' - still in use. Close any process using it and try again."
                }
            }

        Remove-Item $InstallDir -Recurse -Force -ErrorAction SilentlyContinue

        if (Test-Path $InstallDir) {
            throw "Could not fully remove $InstallDir. Close any process using it and try again."
        }
        Write-Host "  [OK] $InstallDir removed." -ForegroundColor Green
    }
    else {
        Write-Host "  > Install directory not found ($InstallDir)." -ForegroundColor Gray
    }

    # -- 3. Remove startup shortcuts ----------------------------------------
    foreach ($lnk in @($StartupLnk, $LegacyLnk)) {
        if (Test-Path $lnk) {
            Write-Host "  > Removing shortcut: $(Split-Path $lnk -Leaf) ..." -ForegroundColor Gray
            Remove-Item $lnk -Force -ErrorAction SilentlyContinue
            Write-Host "  [OK] Removed." -ForegroundColor Green
        }
    }
    if (-not (Test-Path $StartupLnk) -and -not (Test-Path $LegacyLnk)) {
        Write-Host "  [OK] Startup folder is clean." -ForegroundColor Green
    }

    # -- 4. Remove legacy install locations (best effort) -------------------
    foreach ($d in $LegacyDirs) {
        if (Test-Path $d) {
            Write-Host "  > Removing legacy location: $d ..." -ForegroundColor Gray
            try {
                Get-ChildItem $d -Recurse -Force -ErrorAction SilentlyContinue |
                    Sort-Object FullName -Descending |
                    ForEach-Object { Remove-Item $_.FullName -Force -ErrorAction SilentlyContinue }
                Remove-Item $d -Recurse -Force -ErrorAction Stop
                Write-Host "  [OK] Removed." -ForegroundColor Green
            }
            catch {
                Write-Host "  [!] Could not fully remove $d (may need an admin terminal)." -ForegroundColor Yellow
                Write-Host "      To remove manually (run as Administrator):" -ForegroundColor Yellow
                Write-Host "      Remove-Item '$d' -Recurse -Force" -ForegroundColor DarkYellow
            }
        }
    }

    # -- 5. User data (settings, tags, API keys) - ask separately -----------
    Write-Host ""
    if (Test-Path $UserDir) {
        Write-Host "  User data found (settings, tags, API keys):" -ForegroundColor White
        Write-Host "    $UserDir" -ForegroundColor White
        Write-Host ""
        $keep = Read-Host "  Delete it too? This removes your API keys permanently. (Y/N)"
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
            Write-Host "  [OK] User data kept. Reinstalling will reuse your settings." -ForegroundColor Green
        }
    }
    else {
        Write-Host "  No user data found ($UserDir)." -ForegroundColor Gray
    }

    $success = $true
}
catch {
    Write-Host ""
    Write-Host "  BetterIt Uninstall Failed" -ForegroundColor Red
    Write-Host "  ---------------------------------------------" -ForegroundColor DarkGray
    Write-Host ""
    Write-Host "  $($_.Exception.Message)" -ForegroundColor Red
}
finally {
    Write-Host ""
    if ($success) {
        Write-Host "  BetterIt has been removed from this system." -ForegroundColor Green
        Write-Host ""
        Write-Host "  If you ever want it back:" -ForegroundColor Gray
        Write-Host "  $RepoUrl" -ForegroundColor Cyan
    }
    Write-Host ""
    Read-Host "  Press Enter to continue"
    # Script ends here - the calling terminal stays open.
}
