# Changelog

All notable changes to Better It are documented here.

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
