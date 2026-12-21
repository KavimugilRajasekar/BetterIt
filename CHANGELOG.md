# Changelog

All notable changes to Better It are documented here.

## [2.0.0] — 2026-12-21

### Added
* **Protective Layer for `.env` files & secrets** — when a `.env` file (in Explorer or an editor) or `.env`-style credentials are accidentally selected and the hotkey is pressed, BetterIt immediately stops the process with a `Protected — Stopped` toast before opening the UI or sending anything to the AI. Also enforced as a guard inside `llm.transform_text`.
* **System Tray Menu (`Open Settings`, `Re-Start`, `Quit`)** — right-clicking the tray icon now offers `Open Settings` (automatically disabled when Settings is already open), `Re-Start` (cleanly quits and relaunches BetterIt), and `Quit`.
* **Startup Update Notification** — once on each launch/boot, BetterIt checks GitHub Releases in the background and shows a native system tray notification if a newer version is available (clicking it opens the release page).

### Changed
* Version bump to 2.0.0.

## [1.0.4] — 2026-12-12

### Added
* **Quick Replace error toast (`QRErrorToast`)** — a polished screen-centered
  toast replaces the tiny pencil-pill error display. Shows `pencil.png` icon,
  the actual error reason from the API (not a generic label), and auto-dismisses
  with a fade after 2 seconds.
* **Delete Profile confirmation popup** — same compact themed dialog pattern
  as the tag delete: "Delete Profile" title bar, profile name in red, single
  Delete button.
* `markdown>=3.4` added to project dependencies.

### Changed
* **Settings — Edit Tags page:**
  * Tag list uses a custom `TagItemDelegate` with `TextWordWrap | TextWrapAnywhere`
    — long names and single long words wrap to the next row, never truncated with `…`.
  * Separator lines between tags drawn via `TagListWidget.paintEvent`.
  * Tag names use Playwrite US Modern brand font.
  * Selected tag colour lightened to `#5a9e60`.
  * Raw/Markdown toggle checked colour lightened to `#85bb8a` (lighter than selected tag).
  * Instructions Markdown preview rendered via the `markdown` package as styled
    HTML (extensions: `fenced_code`, `tables`, `nl2br`, `sane_lists`). Code blocks
    get a green-tinted background with a 4px left accent bar.
  * Delete confirmation redesigned — compact 360×200 popup, message and tag name
    flush together (zero spacing), single Delete button, no Cancel.
* **Settings — General page:** "General Preferences" heading uses `PageTitle`
  style (Playwrite US Modern, 20px, 800 weight).
* **Settings — AI Model page:**
  * "Add Model" button icon removed.
  * "AI Profile Spaces & Models" heading uses `PageTitle` style.
  * API key masked as `sk-  •••••••••••••  {last4}` — larger field (44px),
    15px bold Comfortaa, green-tinted read-only background.
  * Delete profile triggers a confirmation popup before removal.
* **Quick Replace errors** now show the real API/LLM reason instead of
  generic mapped strings. Jumbled-word result shown as a human-readable sentence.

## [1.0.3] — 2026-12-12

### Fixed
* **Single-instance enforcement actually works now.** The old mutex
  "already exists" check read `GetLastError()` through ctypes in the
  documented-unreliable way, so a second launch — including the common
  `python run.py` alongside `BetterIt.exe` pair — randomly believed it
  was the first instance and both kept running. Detection now uses
  `WinDLL(..., use_last_error=True)` with explicit 64-bit-safe
  prototypes, launches reliably find and stop the previous instance
  (PID record verified by image name + creation time, `BetterIt.exe`
  process scan that never touches the launcher's own parent/child
  tree, and a strict last-resort command-line match for dev-mode
  `run.py` runners), and an unstoppable (e.g. elevated) instance now
  ends the new launch with a clear error dialog instead of running a
  duplicate.
* Crash on the floating window's expand buttons: `ExpandOverlay` was
  called with the pre-refactor `target_edit=` keyword. The overlay now
  also supports single-editor (raw-only) mode used by the Original and
  Improved panes.
* Held `Ctrl+Space` auto-repeat could fire the hotkey twice (debounce
  raised to 0.8 s).
* `BetterIt.exe --version` printed nothing: the windowed (GUI-subsystem)
  PyInstaller build has no stdout (`sys.stdout` is None). The `--version`
  path now attaches to the calling process's console and writes the
  version line there, so it is visible when run from cmd / PowerShell.
  The installer reads the pipe-friendly `version.txt` record first and
  treats the exe output only as a secondary, human-facing signal.

### Changed
* **Hotkey is fully disabled while any BetterIt UI is open:** the
  floating window, Settings (standalone or opened from the floating
  window), and Settings minimized into the floating pencil ball all
  block the hotkey until closed.
* Bare hotkey with nothing selected always opens standalone Settings
  (Minimize + Close); it no longer resurrects a leftover text window.
* Settings opened from the floating window shows **Return + Close
  (no Minimize)** and is application-modal; closing or returning from
  it brings the floating window — with its selected text — back so the
  user can polish or close it.
* Installer now verifies every required component on every run —
  BetterIt.exe, `version.txt` (must equal the kept/installed release),
  README.txt / HOW-IT-WORKS.txt, the startup shortcut's target, and
  leftover legacy installs — and repairs anything missing, stale, or
  retargeted even when the version check says "already up to date";
  a fresh verification report is printed after each install.

## [1.0.2] — 2026-12-10

### Changed
* **Installer no longer requires administrator privileges.**
  BetterIt now installs per-user to `%LOCALAPPDATA%\Programs\BetterIt\`
  instead of `C:\BetterIt`, so `irm ... | iex` runs in any normal
  PowerShell terminal with no UAC prompt.
* Self-elevation block removed from both `Install-BetterIt.ps1` and
  `Uninstall-BetterIt.ps1`; the scripts run entirely in the current
  user context.
* Animated progress bar added to the download step (spinner + 25-cell
  bar + live MB counter).

### Added
* `Uninstall-BetterIt.ps1` — one-command complete removal:
  stops the running process, deletes the install folder and startup
  shortcut, handles legacy system-level installs (best effort), and
  asks separately before removing user data (`%APPDATA%\BetterIt`).
* Legacy install migration: when the installer detects a v1.0.x
  `C:\BetterIt` or `C:\Program Files\BetterIt` install it migrates
  silently to the new per-user location and cleans up the old folder.

### Fixed
* `irm | iex` no longer prints a spurious `#Requires` error — the
  UTF-8 BOM that caused PowerShell 5.1 to misparse the first line has
  been removed from both scripts.
* Version comparison bug (`$A`/`$a` case-insensitive collision in
  PowerShell) that caused the update check to always report
  "already up to date" — parameters renamed to `$Left`/`$Right`.

## [1.0.1] — 2026-12-10

### Added
* Version display now reads from the package (`__version__`), shown on the
  About screen and via `BetterIt.exe --version`.
* User documentation (`README.txt`, `HOW-IT-WORKS.txt`) written into
  the install directory.
* Source & Architecture Guide (`BetterIt/README.md`).
* `CHANGELOG.md`, `SECURITY.md`, `SUPPORT.md`, `LICENSE` added to the
  repository root.

### Changed
* **Installer rewritten** (`installer/Install-BetterIt.ps1`):
  * Asks the user to confirm they obtained the script from the official
    repository before doing anything.
  * Installs directly to `C:\BetterIt\BetterIt.exe` (no second bootstrap
    installer stage).
  * Compares the installed version with the latest GitHub release and only
    downloads when an update is required.
  * Creates the startup shortcut `...\Startup\BetterIt.lnk`.
  * Stops a running instance before updating so the executable is not locked.
* Repository restructured: application source under `BetterIt/`,
  community documents at the repository root.
* Fonts moved from `fonts/` into `assets/fonts/` (single bundle root).

### Fixed
* Stale `config.json` bundle reference removed from build files.
* `.gitignore` no longer blanket-ignores `*.json`.

### Removed
* Duplicate PyInstaller spec (`run.spec`) and unused dev launchers
  (`run_ui.py`, `run_api.py`).
* Unused static font weights.

## [1.0.0] — Initial Release

* System-wide writing assistant: select text anywhere, `Ctrl+Space`,
  grammar-corrected result in an always-on-top floating window, **Replace**
  pastes it back.
* OpenRouter-powered LLM backend with configurable key spaces and models.
* Tag Manager for custom transformation presets (tags).
* Bundled fonts (Comfortaa, Playwrite US Modern) and single-instance guard.
* Windows installer script with startup shortcut.
