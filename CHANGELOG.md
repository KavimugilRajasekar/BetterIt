# Changelog

All notable changes to Better It are documented here.

## [1.0.1] — 2026-12-10

### Added
* Version display now reads from the package (`__version__`), shown on the
  About screen and via `BetterIt.exe --version`.
* User documentation (`README.txt`, `HOW-IT-WORKS.txt`) written into
  `C:\BetterIt\` during installation.
* Source & Architecture Guide (`BetterIt/README.md`).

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
  * Self-elevation works under `irm | iex` (downloads itself to temp).
  * Pure-ASCII with UTF-8 BOM so Windows PowerShell 5.1 parses it reliably.
* Repository restructured: application source under `BetterIt/`, community
  documents at the repository root.

### Fixed
* Stale `config.json` bundle references removed from the build files —
  PyInstaller builds no longer reference a non-existent file.
* `.gitignore` no longer blanket-ignores `*.json`, which risked excluding the
  default tags file from fresh clones.

### Removed
* Duplicate PyInstaller spec (`run.spec`) and unused dev launchers
  (`run_ui.py`, `run_api.py`).
* Unused static font weights; fonts moved under `assets/fonts/`.

## [1.0.0] — Initial Release

* System-wide writing assistant: select text anywhere, `Ctrl+Space`,
  grammar-corrected result in an always-on-top floating window, **Replace**
  pastes it back.
* OpenRouter-powered LLM backend with configurable key spaces and models.
* Tag Manager for custom transformation presets (tags).
* Bundled fonts (Comfortaa, Playwrite US Modern) and single-instance guard.
* Windows installer script with startup shortcut.
