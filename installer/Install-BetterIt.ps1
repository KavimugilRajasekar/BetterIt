#Requires -Version 5.1
<#
.SYNOPSIS
    BetterIt bootstrapper — downloads and runs BetterIt-Installer.exe.

.DESCRIPTION
    Flow
    ────
    1. Check whether  C:\Program Files\BetterIt\BetterIt-Installer.exe  exists.

    2. If it does NOT exist:
         a. Create  C:\Program Files\BetterIt\  (if needed).
         b. Download BetterIt-Installer.exe from the GitHub "Installer" release tag.
         c. Add a startup shortcut so the installer can be re-run on next login.
         d. Launch BetterIt-Installer.exe.
         e. Exit this script.

    3. If it already exists:
         a. Launch BetterIt-Installer.exe directly.
         b. Exit this script.

    Both BetterIt-Installer.exe and BetterIt.exe live in
    C:\Program Files\BetterIt\ — the installer manages BetterIt.exe itself.

.NOTES
    GitHub : https://github.com/KavimugilRajasekar/BetterIt
    Requires administrator privileges (self-elevates if needed).
#>

$ErrorActionPreference = "Stop"

# ─────────────────────────────────────────────────────────────────────────────
# Constants
# ─────────────────────────────────────────────────────────────────────────────

$RepoOwner    = "KavimugilRajasekar"
$RepoName     = "BetterIt"
$InstallerTag = "Installer"   # the GitHub release tag that holds BetterIt-Installer.exe

$InstallDir      = Join-Path $env:ProgramFiles "BetterIt"
$InstallerExe    = Join-Path $InstallDir "BetterIt-Installer.exe"

$StartupDir      = [Environment]::GetFolderPath("Startup")
$InstallerShortcut = Join-Path $StartupDir "BetterIt-Installer.lnk"

$TempDir         = Join-Path $env:TEMP "BetterItBootstrap"
$TempInstallerExe = Join-Path $TempDir "BetterIt-Installer.exe"

$ApiTagUrl = "https://api.github.com/repos/$RepoOwner/$RepoName/releases/tags/$InstallerTag"

$ApiHeaders = @{
    "User-Agent" = "BetterIt-Installer"
    "Accept"     = "application/vnd.github+json"
}

# ─────────────────────────────────────────────────────────────────────────────
# Self-elevation  (re-launch as Administrator if needed)
# ─────────────────────────────────────────────────────────────────────────────

$currentIdentity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal       = New-Object Security.Principal.WindowsPrincipal($currentIdentity)

if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Host "  Requesting administrator privileges..." -ForegroundColor Cyan
    $scriptPath = $MyInvocation.MyCommand.Definition
    Start-Process -FilePath "powershell.exe" `
        -ArgumentList "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "`"$scriptPath`"" `
        -Verb RunAs
    exit
}

# ─────────────────────────────────────────────────────────────────────────────
# Helper: create a .lnk shortcut via WScript.Shell COM
# ─────────────────────────────────────────────────────────────────────────────

function New-Shortcut {
    param(
        [string]$TargetPath,
        [string]$ShortcutPath,
        [string]$WorkingDirectory = "",
        [string]$Description      = "",
        [string]$IconLocation     = ""
    )

    $wsh      = New-Object -ComObject WScript.Shell
    $shortcut = $wsh.CreateShortcut($ShortcutPath)
    $shortcut.TargetPath       = $TargetPath
    $shortcut.WorkingDirectory = $WorkingDirectory
    $shortcut.Description      = $Description
    $shortcut.WindowStyle      = 1
    if ($IconLocation) {
        $shortcut.IconLocation = $IconLocation
    }
    $shortcut.Save()
}

# ─────────────────────────────────────────────────────────────────────────────
# Helper: download a file with a simple progress indicator
# ─────────────────────────────────────────────────────────────────────────────

function Invoke-Download {
    param(
        [string]$Uri,
        [string]$OutFile
    )

    $ProgressPreference = "SilentlyContinue"
    Invoke-WebRequest -Uri $Uri -OutFile $OutFile -Headers $ApiHeaders -UseBasicParsing
    $ProgressPreference = "Continue"

    if (-not (Test-Path $OutFile)) {
        throw "Download failed — file not found after transfer: $OutFile"
    }
    if ((Get-Item $OutFile).Length -le 0) {
        throw "Download failed — file is empty: $OutFile"
    }
}

# ─────────────────────────────────────────────────────────────────────────────
# Main
# ─────────────────────────────────────────────────────────────────────────────

try {
    Clear-Host
    Write-Host ""
    Write-Host "  BetterIt Bootstrapper" -ForegroundColor Cyan
    Write-Host "  ─────────────────────────────────────────────" -ForegroundColor DarkGray
    Write-Host ""

    # ── Case A: BetterIt-Installer.exe is already present ─────────────────
    if (Test-Path $InstallerExe) {

        # If BetterIt.exe is also present, check whether it is already up to date
        # by comparing the installed version against the latest GitHub release.
        $BetterItExe = Join-Path $InstallDir "BetterIt.exe"

        if (Test-Path $BetterItExe) {

            Write-Host "  Checking installed version..." -ForegroundColor Gray

            # Read installed version via --version flag
            $installedVer = ""
            try {
                $verOutput = & $BetterItExe "--version" 2>&1
                foreach ($token in ($verOutput -split "\s+" | Select-Object -Last 5)) {
                    $clean = $token -replace "^[vV]", ""
                    if ($clean -match "^\d") {
                        $installedVer = $clean
                        break
                    }
                }
            } catch { }

            # Fetch latest release tag from GitHub
            $latestTag = ""
            try {
                $latestRelease = Invoke-RestMethod `
                    -Uri "https://api.github.com/repos/$RepoOwner/$RepoName/releases/latest" `
                    -Headers $ApiHeaders -Method Get -ErrorAction SilentlyContinue
                $latestTag = if ($latestRelease.tag_name) { $latestRelease.tag_name } `
                             else { $latestRelease.name }
                $latestTag = ($latestTag -replace "^[vV]", "").Trim()
            } catch { }

            # Normalise version strings to comparable arrays of integers
            function ConvertTo-VerParts([string]$v) {
                ($v -replace "^[vV]" -split "-")[0] -split "\." |
                    ForEach-Object { [int]$_ } 
            }

            $isUpToDate = $false
            if ($installedVer -and $latestTag) {
                $inst   = ConvertTo-VerParts $installedVer
                $latest = ConvertTo-VerParts $latestTag
                $len    = [Math]::Max($inst.Count, $latest.Count)
                $isUpToDate = $true
                for ($i = 0; $i -lt $len; $i++) {
                    $a = if ($i -lt $inst.Count)   { $inst[$i] }   else { 0 }
                    $b = if ($i -lt $latest.Count) { $latest[$i] } else { 0 }
                    if ($a -lt $b) { $isUpToDate = $false; break }
                    if ($a -gt $b) { break }
                }
            }

            if ($isUpToDate) {
                Write-Host ""
                Write-Host "  Better It is up to date." -ForegroundColor Green
                Write-Host "  Version : $installedVer" -ForegroundColor White
                Write-Host ""
                exit
            }
        }

        # Either BetterIt.exe is absent (not yet installed) or an update is available —
        # hand off to the installer which handles both cases.
        Write-Host "  BetterIt-Installer.exe found." -ForegroundColor Green
        Write-Host "  Launching installer..." -ForegroundColor Cyan
        Write-Host ""

        Start-Process -FilePath $InstallerExe -WorkingDirectory $InstallDir
        exit
    }

    # ── Case B: First run — download and set up ────────────────────────────
    Write-Host "  BetterIt-Installer.exe not found. Setting up for the first time..." -ForegroundColor Yellow
    Write-Host ""

    # 1. Create install directory
    Write-Host "  > Creating install directory..." -ForegroundColor Gray
    if (-not (Test-Path $InstallDir)) {
        New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null
    }

    # 2. Fetch release metadata for the Installer tag
    Write-Host "  > Fetching release info from GitHub (tag: $InstallerTag)..." -ForegroundColor Gray

    $release = Invoke-RestMethod -Uri $ApiTagUrl -Headers $ApiHeaders -Method Get

    if (-not $release) {
        throw "Could not retrieve release metadata for tag '$InstallerTag'."
    }

    # 3. Find BetterIt-Installer.exe asset
    $asset = $release.assets |
        Where-Object { $_.name -ieq "BetterIt-Installer.exe" } |
        Select-Object -First 1

    if (-not $asset) {
        # Fallback: any exe with "Installer" in the name
        $asset = $release.assets |
            Where-Object { $_.name -match "(?i)BetterIt.*Installer.*\.exe$" } |
            Select-Object -First 1
    }

    if (-not $asset) {
        $assetNames = ($release.assets | ForEach-Object { $_.name }) -join ", "
        throw "BetterIt-Installer.exe was not found in release '$InstallerTag'. Assets: $assetNames"
    }

    $downloadUrl = $asset.browser_download_url

    # 4. Download to temp location
    Write-Host "  > Downloading $($asset.name) ..." -ForegroundColor Gray

    if (-not (Test-Path $TempDir)) {
        New-Item -ItemType Directory -Path $TempDir -Force | Out-Null
    }

    Invoke-Download -Uri $downloadUrl -OutFile $TempInstallerExe

    Write-Host "  [OK] Downloaded successfully." -ForegroundColor Green

    # 5. Move to install directory
    Write-Host "  > Installing to $InstallDir ..." -ForegroundColor Gray

    Copy-Item -Path $TempInstallerExe -Destination $InstallerExe -Force

    if (-not (Test-Path $InstallerExe)) {
        throw "BetterIt-Installer.exe could not be placed in $InstallDir."
    }

    Write-Host "  [OK] BetterIt-Installer.exe installed." -ForegroundColor Green

    # 6. Cleanup temp
    Remove-Item $TempDir -Recurse -Force -ErrorAction SilentlyContinue

    # 7. Add startup shortcut for the installer
    #    (so the installer auto-runs on next login to keep BetterIt up to date)
    Write-Host "  > Adding installer shortcut to Windows Startup..." -ForegroundColor Gray

    if (-not (Test-Path $StartupDir)) {
        New-Item -ItemType Directory -Path $StartupDir -Force | Out-Null
    }

    New-Shortcut `
        -TargetPath       $InstallerExe `
        -ShortcutPath     $InstallerShortcut `
        -WorkingDirectory $InstallDir `
        -Description      "BetterIt Installer" `
        -IconLocation     "$InstallerExe,0"

    if (-not (Test-Path $InstallerShortcut)) {
        throw "Startup shortcut could not be created at: $InstallerShortcut"
    }

    Write-Host "  [OK] Startup shortcut created." -ForegroundColor Green

    # 8. Launch the installer
    Write-Host ""
    Write-Host "  Launching BetterIt-Installer.exe..." -ForegroundColor Cyan
    Write-Host ""

    Start-Process -FilePath $InstallerExe -WorkingDirectory $InstallDir

    # 9. Done — close this script
    Write-Host "  Setup complete. The installer is now running." -ForegroundColor Green
    Write-Host ""
    exit

}
catch {
    $ProgressPreference = "Continue"
    Clear-Host

    Write-Host ""
    Write-Host "  BetterIt Bootstrap Failed" -ForegroundColor Red
    Write-Host "  ─────────────────────────────────────────────" -ForegroundColor DarkGray
    Write-Host ""
    Write-Host "  $($_.Exception.Message)" -ForegroundColor Red
    Write-Host ""
    Write-Host "  Please check your internet connection and try again." -ForegroundColor Gray
    Write-Host ""

    # Keep the window open so the user can read the error
    Read-Host "  Press Enter to close"
    exit 1
}
