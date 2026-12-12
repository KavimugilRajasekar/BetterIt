#Requires -Version 5.1
<#
.SYNOPSIS
    BetterIt installer - installs and updates BetterIt.exe from GitHub Releases.

.DESCRIPTION
    Flow
    ----
    1. Show the source repository (https://github.com/KavimugilRajasekar/BetterIt)
       and ask the user to confirm they obtained this script from there.

    2. Fetch the latest release from GitHub
       (https://github.com/KavimugilRajasekar/BetterIt/releases/latest).

    3. If BetterIt.exe is already installed:
         a. Read the installed version — primarily from the version.txt
            record the installer maintains next to the exe; secondarily by
            running  BetterIt.exe --version  (the exe answers --version
            before the single-instance guard, so it works even while
            another instance is running; its output is console-facing).
         b. Compare it with the latest release tag.
         c. Install only if an update is required — but ALWAYS verify every
            required component (BetterIt.exe, version.txt, README.txt,
            HOW-IT-WORKS.txt, startup shortcut target, legacy leftovers)
            and repair anything missing or stale, even when the version is
            already current.

    4. Install BetterIt.exe (per-user, no admin required) to
       %LOCALAPPDATA%\Programs\BetterIt\BetterIt.exe  together with
       user documentation (README.txt, HOW-IT-WORKS.txt).

    5. Create the startup shortcut:
       C:\Users\{UserName}\AppData\Roaming\Microsoft\Windows\Start Menu\
       Programs\Startup\BetterIt.lnk

.NOTES
    GitHub  : https://github.com/KavimugilRajasekar/BetterIt
    Releases: https://github.com/KavimugilRajasekar/BetterIt/releases
    No administrator privileges required: everything is installed under the
    current user's profile.
#>

$ErrorActionPreference = "Stop"

# -----------------------------------------------------------------------------
# Constants
# -----------------------------------------------------------------------------

$RepoOwner = "KavimugilRajasekar"
$RepoName  = "BetterIt"

$RepoUrl       = "https://github.com/$RepoOwner/$RepoName"
$ReleasesUrl   = "https://github.com/$RepoOwner/$RepoName/releases"
$LatestApiUrl  = "https://api.github.com/repos/$RepoOwner/$RepoName/releases/latest"

# Per-user install: no elevation needed
$InstallDir  = Join-Path $env:LOCALAPPDATA "Programs\BetterIt"
$TargetExe   = Join-Path $InstallDir "BetterIt.exe"
$VersionFile = Join-Path $InstallDir "version.txt"

# Legacy locations from older installers (v1.0.x); cleaned up when found
$LegacyDirs  = @("C:\BetterIt", (Join-Path $env:ProgramFiles "BetterIt"))

$StartupDir    = [Environment]::GetFolderPath("Startup")
$StartupLnk    = Join-Path $StartupDir "BetterIt.lnk"
$LegacyLnk     = Join-Path $StartupDir "BetterIt-Installer.lnk"

$TempDir = Join-Path $env:TEMP "BetterItSetup"

$ApiHeaders = @{
    "User-Agent" = "BetterIt-Installer"
    "Accept"     = "application/vnd.github+json"
}

# -----------------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------------

function New-Shortcut {
    param(
        [string]$TargetPath,
        [string]$ShortcutPath,
        [string]$WorkingDirectory = "",
        [string]$Description      = ""
    )
    $wsh      = New-Object -ComObject WScript.Shell
    $shortcut = $wsh.CreateShortcut($ShortcutPath)
    $shortcut.TargetPath       = $TargetPath
    $shortcut.WorkingDirectory = $WorkingDirectory
    $shortcut.Description      = $Description
    $shortcut.WindowStyle      = 1
    $shortcut.IconLocation     = "$TargetExe,0"
    $shortcut.Save()
}

function Invoke-Download {
    param(
        [string]$Uri,
        [string]$OutFile,
        [string]$Label = "Downloading"
    )

    $ProgressPreference = "SilentlyContinue"

    # Expected size via HEAD request (best effort)
    $totalBytes = 0
    try {
        $head = Invoke-WebRequest -Uri $Uri -Method Head -Headers $ApiHeaders -UseBasicParsing
        $hdr = $head.Headers["Content-Length"]
        if ($hdr) { $totalBytes = [long]($hdr | Select-Object -First 1) }
    } catch { }

    # Download asynchronously while we animate
    $client = New-Object System.Net.WebClient
    $client.Headers.Add("User-Agent", "BetterIt-Installer")
    $client.Proxy = [System.Net.WebRequest]::GetSystemWebProxy()
    $client.Proxy.Credentials = [System.Net.CredentialCache]::DefaultCredentials
    $task = $client.DownloadFileTaskAsync([Uri]$Uri, $OutFile)

    $spinner = @("|", "/", "-", "\")
    $frame   = 0
    $lastPct = -1

    while (-not $task.IsCompleted) {
        $downloaded = 0
        try {
            $fi = Get-Item $OutFile -ErrorAction SilentlyContinue
            if ($fi) { $downloaded = $fi.Length }
        } catch { }

        $dlMB   = [math]::Round($downloaded / 1MB, 1)
        $line   = ""

        if ($totalBytes -gt 0) {
            $pct    = [int]($downloaded / $totalBytes * 100)
            if ($pct -gt 100) { $pct = 100 }
            $totMB  = [math]::Round($totalBytes / 1MB, 1)
            $filled = [int]([math]::Floor($pct / 4))
            $bar    = ("#" * $filled) + ("-" * (25 - $filled))
            $line   = "  $($spinner[$frame % 4]) [${bar}] ${pct}%  ${dlMB} / ${totMB} MB"
            $lastPct = $pct
        }
        else {
            $line = "  $($spinner[$frame % 4]) ${Label} ... ${dlMB} MB"
        }

        # Pad to a fixed width so shorter lines overwrite cleanly
        if ($line.Length -lt 70) { $line = $line.PadRight(70) }
        Write-Host "`r$line" -NoNewline

        $frame++
        Start-Sleep -Milliseconds 150
    }

    Write-Host "`r$(" " * 70)`r" -NoNewline

    if (-not (Test-Path $OutFile)) {
        throw "Download failed - file not found after transfer: $OutFile"
    }
    $size = (Get-Item $OutFile).Length
    if ($size -le 0) {
        throw "Download failed - file is empty: $OutFile"
    }

    $sizeMB = [math]::Round($size / 1MB, 1)
    Write-Host ("  [OK] $Label complete - ${sizeMB} MB") -ForegroundColor Green
    return $true
}

function ConvertTo-VerParts([string]$v) {
    # "v1.0.3-beta" -> @(1, 0, 3)
    $core = (($v -replace "^[vV]", "") -split "-")[0]
    return ($core -split "\." | ForEach-Object {
        $n = 0
        if ([int]::TryParse($_, [ref]$n)) { $n } else { 0 }
    })
}

function Test-VersionGreater([string]$Left, [string]$Right) {
    # Returns $true when version Left is strictly greater than version Right.
    # NOTE: params must not be named $A/$B with locals $a/$b - PowerShell
    # variables are case-insensitive, and a [string]-typed param would
    # silently coerce the returned version array to a single string.
    if (-not $Left -or -not $Right) { return $false }
    $leftParts  = @(ConvertTo-VerParts $Left)
    $rightParts = @(ConvertTo-VerParts $Right)
    $len = [Math]::Max($leftParts.Count, $rightParts.Count)
    for ($i = 0; $i -lt $len; $i++) {
        $x = if ($i -lt $leftParts.Count)  { $leftParts[$i] }  else { 0 }
        $y = if ($i -lt $rightParts.Count) { $rightParts[$i] } else { 0 }
        if ($x -gt $y) { return $true }
        if ($x -lt $y) { return $false }
    }
    return $false
}

function Get-InstalledVersion {
    # Read the installed version.
    #
    # Order matters: version.txt is the machine-readable record this
    # installer writes on every install/update, so it is read FIRST — it is
    # always pipe-friendly. BetterIt.exe is a windowed (GUI-subsystem)
    # PyInstaller build: its `--version` output goes to the CALLER's console
    # buffer (visible to a human in cmd/PowerShell) rather than to a
    # redirected stdout pipe, so the exe attempt is only a secondary signal —
    # kept mainly for legacy installs (C:\BetterIt or Program Files\BetterIt
    # from v1.0.x), which never wrote version.txt.
    if (Test-Path $VersionFile) {
        try {
            $v = (Get-Content $VersionFile -Raw).Trim() -replace "^[vV]", ""
            if ($v -match "^\d+(\.\d+)+") { return $Matches[0] }
        } catch { }
    }
    $exe = $TargetExe
    if (-not (Test-Path $exe)) {
        foreach ($d in $LegacyDirs) {
            $candidate = Join-Path $d "BetterIt.exe"
            if (Test-Path $candidate) { $exe = $candidate; break }
        }
    }
    if (Test-Path $exe) {
        try {
            $verOutput = & $exe "--version" 2>&1
            foreach ($token in ($verOutput -split "\s+")) {
                $clean = $token -replace "^[vV]", ""
                if ($clean -match "^\d+(\.\d+)+") { return $Matches[0] }
            }
        } catch { }
    }
    return ""
}

function Test-LegacyInstall {
    foreach ($d in $LegacyDirs) {
        if (Test-Path (Join-Path $d "BetterIt.exe")) { return $true }
    }
    return $false
}

function Remove-LegacyInstall {
    # Best-effort cleanup of old v1.0.x locations. The Program Files
    # copy may need an admin terminal; if it cannot be removed we just
    # leave it (the per-user install takes over regardless).
    foreach ($d in $LegacyDirs) {
        if (Test-Path $d) {
            Write-Host "  > Removing old install at $d ..." -ForegroundColor Gray
            try {
                $proc = Get-Process -Name "BetterIt" -ErrorAction SilentlyContinue
                if ($proc) { Stop-Process -Name "BetterIt" -Force -ErrorAction SilentlyContinue; Start-Sleep -Seconds 1 }
                Remove-Item $d -Recurse -Force -ErrorAction Stop
                Write-Host "  [OK] Removed." -ForegroundColor Green
            } catch {
                Write-Host "  [!] Could not remove $d (needs an admin terminal)." -ForegroundColor Yellow
                Write-Host "      Remove it manually later - it is no longer used." -ForegroundColor Yellow
            }
        }
    }
    if (Test-Path $LegacyLnk) {
        Remove-Item $LegacyLnk -Force -ErrorAction SilentlyContinue
    }
}

function Write-Documentation {
    # Writes the user-facing documentation into the install directory.
    $readme = @"
BETTER IT
=========

Version : see version.txt
Repo    : $RepoUrl
Releases: $ReleasesUrl

WHAT IS THIS?
------------
A system-wide writing assistant for Windows. Select text in ANY
application, press Ctrl+Space, and a floating window opens with an
improved version of your text. Click Replace to paste it back.

FILES IN THIS FOLDER
-------------------
BetterIt.exe        The application. Runs in the background with a
                    tray icon. Right-click the tray icon to quit.
version.txt         The currently installed version.
README.txt          This file.
HOW-IT-WORKS.txt    How the application works, end to end.

WHERE IS MY DATA STORED?
-----------------------
Your settings, tags and API keys live in:

    %APPDATA%\BetterIt\

That folder is never touched by updates. This application itself is
installed under your own user profile (no admin rights needed):

    %LOCALAPPDATA%\Programs\BetterIt\

UNINSTALL
---------
Easiest: run the uninstaller (see the repository README):

    irm "https://raw.githubusercontent.com/KavimugilRajasekar/BetterIt/main/BetterIt/installer/Uninstall-BetterIt.ps1" | iex

It removes this folder, the startup shortcut and (if you agree)
%APPDATA%\BetterIt. Manual steps:

1. Quit BetterIt (tray icon -> Quit).
2. Delete the folder %LOCALAPPDATA%\Programs\BetterIt.
3. Delete the startup shortcut:
   %APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\BetterIt.lnk
4. (Optional) delete %APPDATA%\BetterIt to remove your settings.

UPDATES
-------
Re-run the install command from the repository README at any time.
The script detects the installed version and only downloads when a
newer release exists.
"@

    $howItWorks = @"
HOW BETTER IT WORKS
===================

1. TRIGGER
   BetterIt runs silently in the background and listens for the
   global hotkey  Ctrl+Space.

2. EXTRACTION
   When the hotkey fires, BetterIt simulates Ctrl+C to copy the text
   currently selected in the active window.

3. PROCESSING
   The captured text is sent to the configured LLM (via OpenRouter)
   together with the active transformation prompt (grammar, tone,
   format, ...).

4. PRESENTATION
   The improved text appears in an always-on-top floating window for
   review.

5. INTEGRATION
   Clicking Replace puts the improved text on the clipboard and
   simulates Ctrl+V, so the text lands back in the original
   application. Press Esc to dismiss the window instead.

CONFIGURATION
-------------
Press Ctrl+Space, then open Settings (gear icon) to configure:
   - API key (stored in %APPDATA%\BetterIt\config.json)
   - Model selection
   - Tags / transformation presets
   - Hotkey behaviour
"@

    Set-Content -Path (Join-Path $InstallDir "README.txt") `
                -Value $readme -Encoding UTF8
    Set-Content -Path (Join-Path $InstallDir "HOW-IT-WORKS.txt") `
                -Value $howItWorks -Encoding UTF8
}

# -----------------------------------------------------------------------------
# Component verification & repair
# -----------------------------------------------------------------------------

function Get-ShortcutTarget {
    param([string]$ShortcutPath)
    try {
        $wsh = New-Object -ComObject WScript.Shell
        $sc  = $wsh.CreateShortcut($ShortcutPath)
        return [string]$sc.TargetPath
    } catch { return "" }
}

function Test-InstallComponents {
    # Returns a hashtable describing which required install components are
    # present AND current. Anything false here (or Legacy = true) is a
    # candidate for repair. Compares version.txt against $script:KnownVersion,
    # which the main flow sets to the release version being kept/installed.
    $verFileOk = $false
    if (Test-Path $VersionFile) {
        try {
            $v = (Get-Content $VersionFile -Raw).Trim() -replace "^[vV]", ""
            if ($v -match "^\d+(\.\d+)+") {
                $verFileOk = ($Matches[0] -eq $script:KnownVersion)
            }
        } catch { }
    }
    $docsOk = (Test-Path (Join-Path $InstallDir "README.txt")) -and
              (Test-Path (Join-Path $InstallDir "HOW-IT-WORKS.txt"))

    $shortcutOk = $false
    if (Test-Path $StartupLnk) {
        $shortcutOk = ((Get-ShortcutTarget $StartupLnk) -ieq $TargetExe)
    }

    $legacyPresent = (Test-Path $LegacyLnk)
    foreach ($d in $LegacyDirs) {
        if (Test-Path $d) { $legacyPresent = $true }
    }

    return @{
        Exe         = (Test-Path $TargetExe)
        VersionFile = $verFileOk
        Docs        = $docsOk
        Shortcut    = $shortcutOk
        Legacy      = $legacyPresent   # true = stale leftovers present
    }
}

function Invoke-ComponentRepair {
    param([hashtable]$State, [string]$VersionToRecord)
    $fixed = @()

    if (-not $State.Docs) {
        Write-Documentation
        $fixed += "user documentation (README.txt, HOW-IT-WORKS.txt)"
    }
    if (-not $State.VersionFile) {
        Set-Content -Path $VersionFile -Value $VersionToRecord -Encoding ASCII
        $fixed += "version.txt"
    }
    if (-not $State.Shortcut) {
        if (-not (Test-Path $StartupDir)) {
            New-Item -ItemType Directory -Path $StartupDir -Force | Out-Null
        }
        Remove-Item $LegacyLnk -Force -ErrorAction SilentlyContinue
        New-Shortcut `
            -TargetPath       $TargetExe `
            -ShortcutPath     $StartupLnk `
            -WorkingDirectory $InstallDir `
            -Description      "BetterIt - system-wide writing assistant"
        $fixed += "startup shortcut"
    }
    if ($State.Legacy) {
        Remove-LegacyInstall
        $fixed += "legacy leftovers"
    }
    return ,$fixed
}

function Show-ComponentStatus {
    param([string]$VersionToRecord)
    $st = Test-InstallComponents

    Write-Host ""
    Write-Host "  Install verification:" -ForegroundColor White

    $exeTxt = "[MISSING]"; if ($st.Exe)         { $exeTxt = "[OK]" }
    Write-Host "    BetterIt.exe            $exeTxt"

    $verTxt = "[STALE]";  if ($st.VersionFile)  { $verTxt = "[OK] (v$VersionToRecord)" }
    Write-Host "    version.txt             $verTxt"

    $docTxt = "[MISSING]"; if ($st.Docs)        { $docTxt = "[OK] (README.txt, HOW-IT-WORKS.txt)" }
    Write-Host "    User documentation      $docTxt"

    $lnkTxt = "[BROKEN]"; if ($st.Shortcut)     { $lnkTxt = "[OK]" }
    Write-Host "    Startup shortcut        $lnkTxt"

    $legTxt = "[PRESENT]"; if (-not $st.Legacy) { $legTxt = "[NONE]" }
    Write-Host "    Legacy leftovers        $legTxt"
}

# -----------------------------------------------------------------------------
# Main
# -----------------------------------------------------------------------------

$installSuccess = $false

try {
    Clear-Host
    Write-Host ""
    Write-Host "  BetterIt Installer" -ForegroundColor Cyan
    Write-Host "  ---------------------------------------------" -ForegroundColor DarkGray
    Write-Host ""

    # -- Step 1: Confirmation ---------------------------------------------
    Write-Host "  This script installs/updates BetterIt on your system." -ForegroundColor White
    Write-Host ""
    Write-Host "  Source repository:" -ForegroundColor Gray
    Write-Host "  $RepoUrl" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "  Make sure you downloaded this script from the official" -ForegroundColor Gray
    Write-Host "  repository above (see the README for the install command)." -ForegroundColor Gray
    Write-Host ""

    $answer = Read-Host "  Did you get this script from the official repository? (Y/N)"
    if (-not $answer -or $answer -notmatch "^[Yy]") {
        Write-Host ""
        Write-Host "  Aborted. Please get the script from:" -ForegroundColor Yellow
        Write-Host "  $RepoUrl" -ForegroundColor Cyan
        Write-Host ""
        Read-Host "  Press Enter to continue"
        return
    }

    # -- Step 2: Fetch latest release from GitHub --------------------------
    Write-Host ""
    Write-Host "  > Fetching the latest release from GitHub..." -ForegroundColor Gray

    $release = Invoke-RestMethod -Uri $LatestApiUrl -Headers $ApiHeaders -Method Get

    if (-not $release -or -not $release.tag_name) {
        throw "Could not retrieve the latest release. Check your internet connection."
    }

    $latestTag = ($release.tag_name -replace "^[vV]", "").Trim()
    $latestVer = $latestTag
    # Reference version used by the component verifier (version.txt content).
    $script:KnownVersion = $latestVer

    # Find the BetterIt.exe asset in the release
    $asset = $release.assets |
        Where-Object { $_.name -ieq "BetterIt.exe" } |
        Select-Object -First 1

    if (-not $asset) {
        $asset = $release.assets |
            Where-Object { $_.name -imatch "^BetterIt.*\.exe$" -and $_.name -inotmatch "installer" } |
            Select-Object -First 1
    }

    if (-not $asset) {
        $assetNames = ($release.assets | ForEach-Object { $_.name }) -join ", "
        throw "BetterIt.exe was not found in the latest release ($latestTag). Assets: $assetNames"
    }

    $downloadUrl = $asset.browser_download_url
    Write-Host "  [OK] Latest release: v$latestVer ($($asset.name))" -ForegroundColor Green
    Write-Host "       $ReleasesUrl" -ForegroundColor DarkGray

    # -- Step 3: Version check (update only when required) -----------------
    $installedVer  = Get-InstalledVersion
    $hasNewInstall = (Test-Path $TargetExe)
    $hasLegacy     = (Test-LegacyInstall)

    if ($installedVer -and $hasNewInstall) {
        Write-Host ""
        Write-Host "  Installed version : v$installedVer" -ForegroundColor White
        Write-Host "  Latest release    : v$latestVer" -ForegroundColor White

        if (-not (Test-VersionGreater $latestVer $installedVer)) {
            # Up to date — still verify every component and repair gaps
            # (missing docs, stale version.txt, broken/missing startup
            # shortcut, legacy leftovers) before exiting.
            # Nothing is downloaded here, so version.txt must match the
            # INSTALLED exe's version — which may be newer than the remote
            # latest release (e.g. a branch build installed ahead of a tag).
            $script:KnownVersion = $installedVer
            $state    = Test-InstallComponents
            $repaired = Invoke-ComponentRepair -State $state -VersionToRecord $installedVer
            if ($repaired.Count -gt 0) {
                Write-Host ""
                Write-Host "  [FIXED] Repaired: $($repaired -join ', ')." -ForegroundColor Yellow
            }
            Show-ComponentStatus -VersionToRecord $installedVer

            Write-Host ""
            Write-Host "  BetterIt is already up to date. Nothing to download." -ForegroundColor Green
            Write-Host ""
            $run = Read-Host "  Launch BetterIt anyway? (Y/N)"
            if ($run -match "^[Yy]") {
                Start-Process -FilePath $TargetExe -WorkingDirectory $InstallDir
            }
            Write-Host ""
            Read-Host "  Press Enter to continue"
            return
        }

        Write-Host ""
        Write-Host "  A newer version is available. Updating..." -ForegroundColor Cyan
    }
    elseif ($hasNewInstall -and -not $installedVer) {
        Write-Host ""
        Write-Host "  BetterIt.exe is present but its version could not be read." -ForegroundColor Yellow
        Write-Host "  Reinstalling the latest release to repair it..." -ForegroundColor Cyan
    }
    elseif ($installedVer -and -not $hasNewInstall) {
        if ($hasLegacy) {
            Write-Host ""
            Write-Host "  An older installation was found (v$installedVer, system location)." -ForegroundColor White
            Write-Host "  Moving BetterIt to your user profile..." -ForegroundColor Cyan
        }
        else {
            Write-Host ""
            Write-Host "  An existing install is incomplete (missing BetterIt.exe)." -ForegroundColor Yellow
            Write-Host "  Reinstalling to repair it..." -ForegroundColor Cyan
        }
    }
    else {
        Write-Host ""
        Write-Host "  BetterIt is not installed yet. Proceeding with a fresh install..." -ForegroundColor Yellow
    }

    # Stop a running instance so the exe file is not locked.
    # Uses the PID file (works for both BetterIt.exe and python run.py)
    # and falls back to process-name matching.
    $pidFile = Join-Path $env:LOCALAPPDATA "BetterIt\betterit.pid"

    $stoppedViaFile = $false
    if (Test-Path $pidFile) {
        try {
            $runningPid = [int](Get-Content $pidFile -Raw).Trim()
            $runningProc = Get-Process -Id $runningPid -ErrorAction SilentlyContinue
            if ($runningProc) {
                Write-Host "  > Stopping BetterIt (PID $runningPid, '$($runningProc.ProcessName)')..." -ForegroundColor Gray
                Stop-Process -Id $runningPid -Force -ErrorAction SilentlyContinue
                $waited = 0
                while ((Get-Process -Id $runningPid -ErrorAction SilentlyContinue) -and $waited -lt 10) {
                    Start-Sleep -Milliseconds 500; $waited++
                }
                Write-Host "  [OK] Stopped." -ForegroundColor Green
                $stoppedViaFile = $true
            }
        } catch { }
    }

    if (-not $stoppedViaFile) {
        $proc = Get-Process -Name "BetterIt" -ErrorAction SilentlyContinue
        if ($proc) {
            Write-Host "  > Stopping BetterIt.exe..." -ForegroundColor Gray
            Stop-Process -Name "BetterIt" -Force -ErrorAction SilentlyContinue
            $waited = 0
            while ((Get-Process -Name "BetterIt" -ErrorAction SilentlyContinue) -and $waited -lt 10) {
                Start-Sleep -Milliseconds 500; $waited++
            }
            Write-Host "  [OK] Stopped." -ForegroundColor Green
        }
    }

    # -- Step 4: Install to the user profile -------------------------------
    Write-Host ""
    Write-Host "  > Creating $InstallDir ..." -ForegroundColor Gray
    if (-not (Test-Path $InstallDir)) {
        New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null
    }

    Write-Host "  > Preparing download..." -ForegroundColor Gray

    if (Test-Path $TempDir) {
        Remove-Item $TempDir -Recurse -Force -ErrorAction SilentlyContinue
    }
    New-Item -ItemType Directory -Path $TempDir -Force | Out-Null

    $tempExe = Join-Path $TempDir "BetterIt.exe"
    Invoke-Download -Uri $downloadUrl -OutFile $tempExe -Label "Downloading BetterIt.exe (v$latestVer)"

    Write-Host "  > Installing to $TargetExe ..." -ForegroundColor Gray
    Copy-Item -Path $tempExe -Destination $TargetExe -Force

    if (-not (Test-Path $TargetExe)) {
        throw "BetterIt.exe could not be placed in $InstallDir."
    }
    Write-Host "  [OK] BetterIt.exe installed (v$latestVer)." -ForegroundColor Green

    # Record the installed version
    Set-Content -Path $VersionFile -Value $latestVer -Encoding ASCII

    # Documentation for the user
    Write-Host "  > Writing user documentation..." -ForegroundColor Gray
    Write-Documentation
    Write-Host "  [OK] Documentation written (README.txt, HOW-IT-WORKS.txt)." -ForegroundColor Green

    # Cleanup temp
    Remove-Item $TempDir -Recurse -Force -ErrorAction SilentlyContinue

    # Remove old v1.0.x system-level installs, if any
    if ($hasLegacy) { Remove-LegacyInstall }

    # -- Step 5: Startup shortcut -----------------------------------------
    Write-Host "  > Creating startup shortcut..." -ForegroundColor Gray
    Write-Host "        $StartupLnk" -ForegroundColor DarkGray

    if (-not (Test-Path $StartupDir)) {
        New-Item -ItemType Directory -Path $StartupDir -Force | Out-Null
    }

    # Remove any stale shortcuts from previous layouts
    Remove-Item (Join-Path $StartupDir "BetterIt-Installer.lnk") -Force -ErrorAction SilentlyContinue

    New-Shortcut `
        -TargetPath       $TargetExe `
        -ShortcutPath     $StartupLnk `
        -WorkingDirectory $InstallDir `
        -Description      "BetterIt - system-wide writing assistant"

    if (-not (Test-Path $StartupLnk)) {
        throw "Startup shortcut could not be created at: $StartupLnk"
    }
    Write-Host "  [OK] BetterIt will start automatically with Windows." -ForegroundColor Green

    # -- Step 6: Verify every installed component --------------------------
    Write-Host ""
    Write-Host "  > Verifying installed components..." -ForegroundColor Gray
    $finalState = Test-InstallComponents
    if (-not $finalState.Exe) {
        throw "Verification failed: BetterIt.exe is missing after installation."
    }
    $fixedFinal = Invoke-ComponentRepair -State $finalState -VersionToRecord $latestVer
    if ($fixedFinal.Count -gt 0) {
        Write-Host "  [FIXED] Repaired during verification: $($fixedFinal -join ', ')." -ForegroundColor Yellow
    }
    Show-ComponentStatus -VersionToRecord $latestVer

    # -- Step 7: Finish ------------------------------------------------
    Write-Host ""
    Write-Host "  Installation complete." -ForegroundColor Green
    Write-Host "  Version  : v$latestVer" -ForegroundColor White
    Write-Host "  Location : $TargetExe" -ForegroundColor White
    Write-Host "  Data     : %APPDATA%\BetterIt" -ForegroundColor White
    Write-Host ""

    $run = Read-Host "  Start BetterIt now? (Y/N)"
    if ($run -match "^[Yy]") {
        Start-Process -FilePath $TargetExe -WorkingDirectory $InstallDir
        Write-Host ""
        Write-Host "  BetterIt is running. Press Ctrl+Space anywhere to use it." -ForegroundColor Cyan
    }

    $installSuccess = $true
}
catch {
    $ProgressPreference = "Continue"
    Write-Host ""
    Write-Host "  BetterIt Installation Failed" -ForegroundColor Red
    Write-Host "  ---------------------------------------------" -ForegroundColor DarkGray
    Write-Host ""
    Write-Host "  $($_.Exception.Message)" -ForegroundColor Red
    Write-Host ""
    Write-Host "  Please check your internet connection and try again." -ForegroundColor Gray
    Write-Host "  Script source: $RepoUrl" -ForegroundColor Gray
}
finally {
    Write-Host ""
    Read-Host "  Press Enter to continue"
    # Script ends here - the calling terminal stays open.
}
