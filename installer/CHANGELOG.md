# BetterIt Installer — Changelog

All notable changes made to the system **before** and **after** installation are
documented here. This file covers the installer itself; for BetterIt application
release notes see the [GitHub Releases](https://github.com/KavimugilRajasekar/BetterIt/releases) page.

---

## System State: Before Installation

| Area | State |
|---|---|
| `C:\Program Files\BetterIt\` | Does not exist |
| `BetterIt.exe` in Program Files | Not present |
| Windows Startup shortcut | Not present |
| BetterIt process | Not running |
| Registry entries | None |

The installer performs a clean install regardless of whether a previous version
is present. If BetterIt is already installed, the installer stops the running
process, removes the existing directory, and installs fresh from the latest
GitHub release.

---

## System State: After Installation

| Area | State |
|---|---|
| `C:\Program Files\BetterIt\` | Created |
| `C:\Program Files\BetterIt\BetterIt.exe` | Installed (latest release) |
| `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\BetterIt.lnk` | Created — BetterIt launches at Windows startup |
| BetterIt process | Running in background |
| Registry entries | None — startup is shortcut-based only |

---

## Installer Versions

---

### [Unreleased] — Python GUI Installer

**Added**
- Single-file Python GUI installer (`Install-BetterIt.py`) replacing the
  PowerShell-only approach.
- Dark/green themed frameless window using BetterIt's own visual identity.
- Custom fonts loaded from project assets: **Comfortaa** and **Playwrite US Modern**.
- `pencil.png` used as the installer window icon (from `assets/`).
- Animated indeterminate progress bar during GitHub API fetch.
- Real-time MB download progress bar during `BetterIt.exe` download.
- Six labelled step rows with live spinner → ✓ / ✗ state transitions.
- Auto-elevation to Administrator via `ShellExecuteW` — no manual "Run as Admin"
  required.
- Graceful error screen with full error message on any failure.
- Draggable frameless window (drag by title bar).
- Close button with hover-to-red effect.
- Post-install summary card: version, release tag, install path, hotkey hint.

**Changed**
- Startup shortcut now created via inline PowerShell (`WScript.Shell` COM) —
  no `pywin32` dependency required.
- Download uses chunked streaming with live progress instead of
  `Invoke-WebRequest` blocking call.

**Fixed**
- Previous PowerShell installer did not report download percentage.
- Spinner animation in PS1 used background jobs that could leak on failure;
  Python threading model is fully cleaned up on error.

---

### [1.0.0] — PowerShell Installer (`Install-BetterIt.ps1`)

**Added**
- Initial PowerShell installer distributed via `irm | iex` one-liner.
- GitHub Releases API integration to always fetch the latest `BetterIt.exe`.
- Automatic stop of any running `BetterIt` process before upgrade.
- Installation to `C:\Program Files\BetterIt\`.
- Windows Startup shortcut creation via `WScript.Shell` COM object.
- Spinner animation using background jobs.
- Clean error screen with exception message on failure.
- Post-install screen showing version, release tag, and install path.

---

## What the Installer Does NOT Change

- No registry keys are written (startup is shortcut-only).
- No environment variables are modified.
- No firewall rules are created.
- No services are registered.
- BetterIt does not install any browser extensions or drivers.

---

## Uninstallation

To completely remove BetterIt from your system:

1. Stop the process:
   ```powershell
   Stop-Process -Name BetterIt -Force -ErrorAction SilentlyContinue
   ```

2. Remove the install directory:
   ```powershell
   Remove-Item "C:\Program Files\BetterIt" -Recurse -Force
   ```

3. Remove the startup shortcut:
   ```powershell
   $startup = [Environment]::GetFolderPath("Startup")
   Remove-Item "$startup\BetterIt.lnk" -Force -ErrorAction SilentlyContinue
   ```

After these steps the system is returned to the **Before Installation** state
described above.
