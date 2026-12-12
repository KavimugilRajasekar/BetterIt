# Changelog

All notable changes to Better It are documented here.

## [1.0.4] — 2026-12-12

### Changed
* **Settings — Edit Tags page:** tag list now uses a custom delegate with
  word-wrap and `TextWrapAnywhere` so long names and single long words
  always wrap to the next row instead of being truncated with `…`.
  Separator lines between tags are drawn via a custom `TagListWidget`
  paintEvent. Tag names use the Playwrite US Modern brand font.
* **Settings — Edit Tags page:** Instructions Markdown preview now uses
  the `markdown` Python package (with `fenced_code`, `tables`, `nl2br`,
  `sane_lists` extensions) rendered as styled HTML, replacing Qt's
  built-in `setMarkdown`. Code blocks get a visible green-tinted
  background with a left accent bar.
* **Settings — Edit Tags page:** Delete confirmation dialog redesigned —
  compact 360×200 popup with "Delete Tag" title bar, message and tag
  name flush together, single Delete button (no Cancel).
* **Settings — General page:** "General Preferences" heading uses a new
  `PageTitle` style (Playwrite US Modern, 20px, 800 weight).
* **Settings — AI Model page:** "Add Model" button icon removed.
* `markdown>=3.4` added to project dependencies.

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
