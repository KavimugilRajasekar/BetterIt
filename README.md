# Better It

> **v1.0.4** — Select text in any application, press **Ctrl+Space**, and a floating window opens with a grammar-corrected version. Click **Replace** to paste it back.

> Curious about how the source is designed, or want to build it yourself?
> See the **[Source & Architecture Guide](BetterIt/README.md)** inside the [`BetterIt/`](BetterIt) directory.

## Demo

<video src="BetterIt/public/demo.mp4" controls width="600"></video>

## Installation

### Windows

Better It can be installed directly from the latest GitHub release using PowerShell.

Open any **PowerShell** terminal (no administrator privileges needed) and run:

```powershell
irm "https://raw.githubusercontent.com/KavimugilRajasekar/BetterIt/main/BetterIt/installer/Install-BetterIt.ps1" | iex
```

The script will first ask you to confirm that you obtained it from the official repository:

> <https://github.com/KavimugilRajasekar/BetterIt>

The installer will then automatically:

* Fetch the latest Better It release from [GitHub Releases](https://github.com/KavimugilRajasekar/BetterIt/releases).
* Check the installed version (if any) against the latest release and **install only when an update is required**.
* Install the latest `BetterIt.exe` to `%LOCALAPPDATA%\Programs\BetterIt\` (per-user, no admin rights required).
* Show an animated progress bar while downloading.
* Write user documentation (`README.txt`, `HOW-IT-WORKS.txt`) next to the executable.
* Create a startup shortcut at `C:\Users\{UserName}\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\Startup\BetterIt.lnk` so Better It starts with Windows.
* Offer to start Better It immediately.
* Display the installed version after installation.

Once installation is complete, Better It will run in the background. Re-running the same command at any time performs an update check and only downloads when a newer release exists.

Press **Ctrl+Space** at any time to open the Better It configuration window.

> **Note:** No administrator privileges are required — the whole
> application installs under your own user profile
> (`%LOCALAPPDATA%\Programs\BetterIt`).

### Uninstall

Run the uninstaller in PowerShell (as Administrator, or let it self-elevate):

```powershell
irm "https://raw.githubusercontent.com/KavimugilRajasekar/BetterIt/main/BetterIt/installer/Uninstall-BetterIt.ps1" | iex
```

It removes everything: the running instance, the per-user install folder, the startup shortcut, and any legacy `C:\BetterIt` / `C:\Program Files\BetterIt` installs (the latter may need an admin terminal). It asks separately before deleting your user data (`%APPDATA%\BetterIt` — settings, tags, and API keys), so you can keep those for a future reinstall.

Manual alternative:

1. Quit Better It (right-click the tray icon → **Quit**).
2. Delete the folder `%LOCALAPPDATA%\Programs\BetterIt`.
3. Delete the startup shortcut: `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\BetterIt.lnk`.
4. Optionally delete `%APPDATA%\BetterIt` to remove your settings, tags, and API keys.

## Configuration

Better It provides configuration through its application window.

Press:

```text
Ctrl + Space
```

to open the Better It configuration.

You can configure options such as the API settings, model, and hotkey from the application.

## Usage

1. Select text in any application.
2. Press **Ctrl+Space**.
3. Pick a tag (transformation style) and click **Correct**.
4. Review the improved text.
5. Click **Replace** to paste it back into the original application.
6. Press **Esc** to dismiss the window.

### Quick Replace mode

Enable **Quick Replace** in Settings → General to skip the floating window entirely.
Select text, press **Ctrl+Space**, and BetterIt silently transforms and pastes it back
in one step. If the AI returns an error, a 2-second toast appears centered on screen
showing the actual reason from the API — not a generic message.

### Settings

Open Settings with **Ctrl+Space** when no text is selected, or via the ⚙ button in the
floating window. Settings has four pages:

| Page | What you can do |
| --- | --- |
| **Edit Tags** | Create, rename, and delete transformation tags. Each tag has a name and a Markdown instruction prompt. The Markdown tab renders a live preview using the `markdown` package. |
| **General** | Set the default tag, toggle Always on Top, toggle Quick Replace. |
| **AI Model** | Manage profile spaces — each with its own API key (masked `sk-  •••••••••••••  {last4}`) and list of models. Test any model's reachability live. |
| **About** | Version info, execution pipeline diagram, tips & shortcuts. |

## Application Pipeline

![Application Flow](BetterIt/public/flow_doc.png)

The application operates in a linear pipeline:

1. **Trigger:** The system monitors for the `Ctrl+Space` hotkey.

2. **Extraction:** Upon trigger, Better It simulates a `Ctrl+C` command to capture the currently selected text from the active window.

3. **Processing:** The captured text is transmitted to the configured LLM API with a grammar-correction prompt.

4. **Presentation:** The resulting text is rendered in an always-on-top floating window for user review.

5. **Integration:** Upon clicking **Replace**, Better It sets the system clipboard to the corrected text and simulates `Ctrl+V` to insert it back into the original application.

A deeper, module-by-module breakdown of this pipeline lives in the
[Source & Architecture Guide](BetterIt/README.md#how-the-source-works).

## Known Limitations

* Certain applications that block programmatic clipboard access may not work.
* Switching active windows between triggering Better It and replacing the text can cause the paste to land in the wrong application.
* Centering is optimized for single-monitor setups.
* Responses are not streamed; the UI waits for the full API response.
* Windows only.

## Future Roadmap

* Live text synchronization.
* Additional actions such as **Formal**, **Casual**, **Shorten**, and **Expand**.
* Local LLM integration via Ollama.
* OS accessibility and UI Automation for direct replacement.
* Theme toggles.
* Cross-platform support for macOS and Linux.

## Troubleshooting

### Hotkey not working

Make sure Better It is running and check whether another application is already using `Ctrl+Space`.

If necessary, run Better It with appropriate Windows permissions.

### API Errors

Verify your API configuration and make sure your computer has an active internet connection.

### Paste failure

Some applications, particularly certain Electron-based applications, may ignore simulated `Ctrl+V` operations.

### Installation problems

Make sure PowerShell is running normally (no admin needed) and run the installation command again:

```powershell
irm "https://raw.githubusercontent.com/KavimugilRajasekar/BetterIt/main/BetterIt/installer/Install-BetterIt.ps1" | iex
```

## Development

Everything about developing, running, and building Better It from source is
documented in the **[Source & Architecture Guide](BetterIt/README.md)** —
directory structure, module responsibilities, data flow, and the build
pipeline.

Quick start:

```powershell
git clone https://github.com/KavimugilRajasekar/BetterIt.git
cd BetterIt\BetterIt

python -m venv .venv
.venv\Scripts\activate

pip install -e .
python run.py
```

The application runs in the background with a tray icon. To exit, right-click the tray icon and select **Quit**.

## Collaboration

We welcome contributions. Please refer to the following files for more information:

* [Contributing Guidelines](CONTRIBUTING.md)
* [Code of Conduct](CODE_OF_CONDUCT.md)
* [Source & Architecture Guide](BetterIt/README.md) — start here if you want to change code.

## Project Documents

| Document | Purpose |
| --- | --- |
| [Changelog](CHANGELOG.md) | Release history |
| [Security Policy](SECURITY.md) | Reporting vulnerabilities, key-handling notes |
| [Support Guide](SUPPORT.md) | Getting help, filing bugs, feature requests |
| [License](LICENSE) | MIT |

## License

Released under the [MIT License](LICENSE). Bundled fonts are licensed
separately under the SIL Open Font License (see
[`BetterIt/assets/fonts/`](BetterIt/assets/fonts)).
