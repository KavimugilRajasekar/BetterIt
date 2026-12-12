# BetterIt — Source & Architecture Guide

This directory contains the **source of the Better It application**.
For the user-facing overview (what the app does, installation, usage), see the
**[root README](../README.md)** first — this document is about how the source
is organized and how it works.

## Directory Structure

```text
BetterIt/
├── run.py                 # Entry point: version flag, single-instance guard, launches the app
├── pyproject.toml         # Package metadata (name: aiwriter, version), dependencies
├── BetterIt.spec          # PyInstaller build recipe (used to produce BetterIt.exe)
├── build_exe.py           # One-command build wrapper around PyInstaller
│
├── src/aiwriter/          # The application package
│   ├── __init__.py        #    __version__ + get_resource_path() (dev / frozen-resource resolver)
│   ├── app.py             #    Orchestrator: tray icon, hotkey wiring, LLM worker thread, paste-back
│   ├── window.py          #    Floating correction window (UI) + bundled font loading
│   ├── settings.py        #    Settings / Tag Manager window (key spaces, models, tags)
│   ├── theme.py           #    Central QSS stylesheet (mint/green BetterIt aesthetic)
│   ├── hotkey.py          #    Global Ctrl+Space listener (keyboard library)
│   ├── clipboard.py       #    Simulated copy/paste (Ctrl+C / Ctrl+V) via Windows APIs
│   ├── llm.py             #    OpenRouter API client + rewrite prompt construction
│   ├── tag_store.py       #    Persistence: tags, config, key spaces in %APPDATA%\BetterIt
│   ├── single_instance.py #    Named-mutex guard so only one BetterIt runs at a time
│   └── tags.json          #    Default transformation tags bundled into the exe
│
├── assets/                # Icons + fonts (bundled into the exe)
│   ├── *.png              #    App icon, tray/settings icons, flow diagram image
│   └── fonts/             #    Comfortaa + Playwrite US Modern (OFL licensed)
│
├── installer/
│   ├── Install-BetterIt.ps1   # User-facing install/update script (see root README)
│   └── Uninstall-BetterIt.ps1 # Complete removal: app, shortcut, legacy, user data
│
└── public/                # Repo documentation media
    ├── demo.mp4           #    Demo video embedded in the root README
    └── flow_doc.png       #    Pipeline diagram embedded in the root README
```

## How the Source Works

### 1. Entry point — `run.py`

* `--version` prints the version straight from `pyproject.toml`.
* Puts `src/` on the Python path, enforces a single instance, then calls
  `aiwriter.app:main`.
* The same file is what PyInstaller freezes, so `BetterIt.exe` and
  `python run.py` behave identically.

### 2. Orchestrator — `app.py`

* Creates the Qt application, system tray icon, and right-click menu.
* Owns the end-to-end loop:
  hotkey fired → `window.show_for_text(...)` → user picks a tag →
  `GrammarWorker` (a `QThread`) calls `llm.transform_text` off the UI thread →
  result returned to the floating window → **Replace** triggers the paste-back.

### 3. Capture & replace — `clipboard.py` + `hotkey.py`

* `hotkey.py` registers the global `Ctrl+Space` listener.
* `clipboard.py` simulates `Ctrl+C` to extract the selection, and `Ctrl+V`
  to put the improved text back into the previously active window.

### 4. The AI call — `llm.py`

* Talks to OpenRouter's chat-completions endpoint.
* The active key space supplies the API key and model
  (see `tag_store.get_active_api_key()`).
* Wraps failures in `GrammarError` so the UI can show a friendly message.

### 5. UI — `window.py`, `settings.py`, `theme.py`

* `window.py` — the always-on-top floating correction window; also loads the
  bundled fonts (`assets/fonts/...`) at startup.
* `settings.py` — the Settings window with four pages:
  - **Edit Tags** — custom `TagItemDelegate` for word-wrapped tag names, separator lines via `TagListWidget`, Markdown preview rendered via the `markdown` package as styled HTML, themed delete confirmation dialogs.
  - **General** — always-on-top toggle, Quick Replace toggle, default tag selector.
  - **AI Model** — profile spaces with masked API keys (`sk-  •••••••••••••  {last4}`), model reachability testing, delete confirmation popups.
  - **About** — version, pipeline diagram, tips.
  Quick Replace errors surface as a screen-centered `QRErrorToast` (pencil icon, real API reason, 2-second fade).
* `theme.py` — the shared QSS theme so every widget follows the same design.

### 6. Persistence — `tag_store.py`

All user data lives in **`%APPDATA%\BetterIt\`** (never inside the repo or
the exe):

| File | Contents |
| --- | --- |
| `config.json` | settings, key spaces (incl. API keys), selected model |
| `tags.json` | user-defined transformation tags |

`src/aiwriter/tags.json` only provides the defaults bundled into fresh
installs.

### 7. Single instance — `single_instance.py`

A named Windows mutex ensures a second launch kills the old process (or
exits), depending on launch mode — so you never end up with two hotkey
listeners fighting.

## Development

```powershell
cd BetterIt                 # this directory

python -m venv .venv
.venv\Scripts\activate

pip install -e .
python run.py
```

If `pip install -e .` fails because of the `keyboard` library on Windows,
run the terminal as Administrator.

### Environment Configuration

No `.env` file is required. API keys and models are managed inside the
application (Tag Manager → Key Spaces) and stored in
`%APPDATA%\BetterIt\config.json`. An `OPEN_ROUTER` environment variable
works as a development fallback if you prefer shell-level configuration.

### Running

`python run.py` runs the app in the background with a tray icon.
Right-click the tray icon and select **Quit** to stop it.

## Building the Executable

From this directory:

```powershell
pip install pyinstaller
python build_exe.py
```

This produces a single-file `dist/BetterIt.exe` bundling:

* `run.py` (entry point)
* the whole `assets/` tree (icons + fonts)
* `src/aiwriter/tags.json` (default tags)

`BetterIt.spec` is the equivalent declarative recipe if you invoke
PyInstaller directly:

```powershell
pyinstaller BetterIt.spec
```

Attach the resulting `BetterIt.exe` to a GitHub release tagged `v<version>`
— the installer script (see the
[root README](../README.md#installation)) pulls exactly that asset and
installs it to `%LOCALAPPDATA%\Programs\BetterIt\` (no admin required).

## Releases

1. Bump `version` in `pyproject.toml` **and** `__version__` in
   `src/aiwriter/__init__.py` (the About screen reads `__version__`).
2. Add a `## [x.y.z]` entry to `CHANGELOG.md` at the root.
3. Build the exe (above).
4. Create a GitHub release tagged `v<version>` and attach `BetterIt.exe`.
5. The install command in the root README picks it up automatically.

Current version: **v1.0.4**
