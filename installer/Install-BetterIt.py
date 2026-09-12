"""
BetterIt Installer
GitHub: https://github.com/KavimugilRajasekar/BetterIt

Single-file Python GUI installer for Windows.
Requires: Python 3.8+  |  stdlib only (tkinter, ctypes, urllib, subprocess)

Flow
────
  1. Fetch https://api.github.com/repos/KavimugilRajasekar/BetterIt/releases/latest
     Run  "C:\\Program Files\\BetterIt\\BetterIt.exe" --version  to get installed ver.

  2. Decide:
       · EXE absent                        → new installation
       · EXE present, release is newer     → update available
       · EXE present, version is current   → print message, exit (no GUI)

  3. Show PromptApp — tells the user what will happen (new install / update).
       · "Yes"  → request UAC, re-launch elevated with --do-install [--is-update]
       · "No"   → close UI silently

  4. Elevated re-launch skips straight to InstallerApp, which runs the steps
     and ends with a completion (or failure) dialog.

Install behaviour
─────────────────
  New installation
    • Download BetterIt.exe from latest release
    • Save to  C:\\Program Files\\BetterIt\\BetterIt.exe
    • Create startup shortcut  shell:startup → BetterIt.lnk

  Update
    • Download latest BetterIt.exe
    • Stop any running BetterIt.exe process
    • Delete old  C:\\Program Files\\BetterIt\\BetterIt.exe
    • Write new one in its place
    • Verify / recreate startup shortcut if missing
"""

# ── stdlib ─────────────────────────────────────────────────────────────────
import ctypes
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

# ── Tcl/Tk path fix (MUST happen before tkinter is imported) ───────────────
# When PyInstaller re-launches the exe with UAC elevation the working directory
# becomes C:\WINDOWS\system32, so the Tcl interpreter cannot locate init.tcl
# via relative paths.  We resolve the bundled paths and set the env vars so
# Tcl finds them regardless of the current working directory.
if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
    _mei = Path(sys._MEIPASS)

    def _find_init_tcl(base: Path) -> Path | None:
        """Return the directory that contains init.tcl, searching one level deep."""
        if (base / "init.tcl").exists():
            return base
        for sub in base.iterdir() if base.exists() else []:
            if sub.is_dir() and (sub / "init.tcl").exists():
                return sub
        return None

    def _find_tk_tcl(base: Path) -> Path | None:
        """Return the directory that contains tk.tcl, searching one level deep."""
        if (base / "tk.tcl").exists():
            return base
        for sub in base.iterdir() if base.exists() else []:
            if sub.is_dir() and (sub / "tk.tcl").exists():
                return sub
        return None

    _tcl_found = _find_init_tcl(_mei / "tcl")
    _tk_found  = _find_tk_tcl(_mei / "tk")

    if _tcl_found:
        os.environ["TCL_LIBRARY"] = str(_tcl_found)
    if _tk_found:
        os.environ["TK_LIBRARY"]  = str(_tk_found)

# ── tkinter ────────────────────────────────────────────────────────────────
import tkinter as tk

# ══════════════════════════════════════════════════════════════════════════════
# 1.  Asset resolution
# ══════════════════════════════════════════════════════════════════════════════

def _bundle_root() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent


def _project_root() -> Path:
    if getattr(sys, "frozen", False):
        return _bundle_root()
    return Path(__file__).resolve().parent.parent


_BUNDLE = _bundle_root()
_ROOT   = _project_root()


def _asset(rel_bundle: str, rel_project: str) -> Path:
    p = _BUNDLE / rel_bundle
    if p.exists():
        return p
    return _ROOT / rel_project


ASSET_LOGO     = _asset("BetterIt-Installer.png",         "installer/BetterIt-Installer.png")
FONT_COMFORTAA = _asset("Comfortaa-VariableFont_wght.ttf", "fonts/Comfortaa/Comfortaa-VariableFont_wght.ttf")
FONT_PLAYWRITE = _asset("PlaywriteUSModern.ttf",            "fonts/Playwrite_US_Modern/PlaywriteUSModern.ttf")

# ══════════════════════════════════════════════════════════════════════════════
# 2.  Constants
# ══════════════════════════════════════════════════════════════════════════════

REPO_OWNER = "KavimugilRajasekar"
REPO_NAME  = "BetterIt"
API_URL    = f"https://api.github.com/repos/{REPO_OWNER}/{REPO_NAME}/releases/latest"

INSTALL_DIR   = Path("C:\\Program Files\\BetterIt")
INSTALLED_EXE = INSTALL_DIR / "BetterIt.exe"
STARTUP_DIR   = (
    Path(os.environ.get("APPDATA", ""))
    / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
)
SHORTCUT_PATH = STARTUP_DIR / "BetterIt.lnk"
TEMP_DIR      = Path(tempfile.gettempdir()) / "BetterItInstaller"
TEMP_EXE      = TEMP_DIR / "BetterIt.exe"

_API_HEADERS = {
    "User-Agent": "BetterIt-Installer",
    "Accept":     "application/vnd.github+json",
}

# Sentinels for the elevated re-launch
_FLAG_DO_INSTALL = "--do-install"
_FLAG_IS_UPDATE  = "--is-update"

# ══════════════════════════════════════════════════════════════════════════════
# 3.  Version helpers
# ══════════════════════════════════════════════════════════════════════════════

def _read_installed_version() -> str:
    """
    Run BetterIt.exe --version and return a version string like "0.1.0".
    Returns "" when the exe is absent or the call fails.
    """
    if not INSTALLED_EXE.exists():
        return ""
    try:
        result = subprocess.run(
            [str(INSTALLED_EXE), "--version"],
            capture_output=True, text=True, timeout=8,
        )
        out = (result.stdout or result.stderr or "").strip()
        for token in reversed(out.split()):
            clean = token.lstrip("vV")
            if clean and clean[0].isdigit():
                return clean
        return out or ""
    except Exception:
        return ""


def _fetch_latest_release() -> dict:
    """Fetch latest GitHub release metadata; returns {} on any error."""
    try:
        req = urllib.request.Request(API_URL, headers=_API_HEADERS)
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read().decode())
    except Exception:
        return {}


def _normalise_ver(v: str) -> tuple:
    v = v.lstrip("vV").split("-")[0]
    parts = []
    for seg in v.split("."):
        try:
            parts.append(int(seg))
        except ValueError:
            break
    return tuple(parts)


def _is_newer(latest: str, installed: str) -> bool:
    return _normalise_ver(latest) > _normalise_ver(installed)


# ══════════════════════════════════════════════════════════════════════════════
# 4.  Admin elevation
# ══════════════════════════════════════════════════════════════════════════════

def _is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _elevate_and_install(is_update: bool = False) -> None:
    """
    Re-launch this script with UAC elevation.
    Passes --do-install (and --is-update when upgrading) to the elevated copy.
    """
    extra_flags = [_FLAG_DO_INSTALL]
    if is_update:
        extra_flags.append(_FLAG_IS_UPDATE)

    # Carry through any user-supplied args that are NOT our sentinels
    passthrough = " ".join(
        f'"{a}"' for a in sys.argv[1:]
        if a not in (_FLAG_DO_INSTALL, _FLAG_IS_UPDATE)
    )
    sentinel = " ".join(extra_flags)
    combined = f"{passthrough} {sentinel}".strip()

    if getattr(sys, "frozen", False):
        # Running as a compiled exe
        ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.argv[0], combined, None, 1,
        )
    else:
        # Running as a plain .py script
        params = f'"{os.path.abspath(sys.argv[0])}" {combined}'
        ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable, params, None, 1,
        )
    sys.exit(0)


# ══════════════════════════════════════════════════════════════════════════════
# 5.  Theme
# ══════════════════════════════════════════════════════════════════════════════

BG           = "#f2fff2"
BG_CARD      = "#ffffff"
BG_STEP      = "#eef7ee"
BG_TRACK     = "#d4ead4"
BG_HERO      = "#d7f5d7"
ACCENT       = "#1b5e20"
ACCENT_MID   = "#2e7d32"
ACCENT_HOVER = "#388e3c"
ACCENT_LIGHT = "#a8d5a8"
TEXT_DARK    = "#0a2e0a"
TEXT_MID     = "#386038"
TEXT_DIM     = "#4a7a4a"
TEXT_WHITE   = "#ffffff"
TEXT_RED     = "#c0392b"
TEXT_GREEN   = "#00a86b"
BORDER       = "#0a0a0a"

WIN_W = 560
WIN_H = 660

# ══════════════════════════════════════════════════════════════════════════════
# 6.  Font loading
# ══════════════════════════════════════════════════════════════════════════════

def _load_font(path: Path) -> bool:
    if not path.exists():
        return False
    try:
        return ctypes.windll.gdi32.AddFontResourceExW(str(path), 0x10, 0) > 0
    except Exception:
        return False


_comfortaa_ok = _load_font(FONT_COMFORTAA)
_playwrite_ok = _load_font(FONT_PLAYWRITE)

F_DISPLAY = "Playwrite US Modern" if _playwrite_ok else "Comfortaa" if _comfortaa_ok else "Segoe UI"
F_BODY    = "Comfortaa"            if _comfortaa_ok else "Segoe UI"

# ══════════════════════════════════════════════════════════════════════════════
# 7.  Step states
# ══════════════════════════════════════════════════════════════════════════════

STEP_PENDING = "pending"
STEP_RUNNING = "running"
STEP_DONE    = "done"
STEP_ERROR   = "error"

_SPIN     = ["◐", "◓", "◑", "◒"]
_ICON_MAP = {
    STEP_PENDING: ("○", TEXT_DIM),
    STEP_RUNNING: ("◉", ACCENT_MID),
    STEP_DONE:    ("✓", TEXT_GREEN),
    STEP_ERROR:   ("✗", TEXT_RED),
}

# ══════════════════════════════════════════════════════════════════════════════
# 8.  Shared UI primitives
# ══════════════════════════════════════════════════════════════════════════════

def _make_btn(parent, text: str, bg: str, fg: str,
              hover_bg: str, font_size: int = 10,
              bold: bool = True, pady: int = 8, padx: int = 18) -> tk.Label:
    f   = (F_BODY, font_size, "bold") if bold else (F_BODY, font_size)
    btn = tk.Label(
        parent, text=text, bg=bg, fg=fg, font=f,
        cursor="hand2", pady=pady, padx=padx,
        highlightbackground=BORDER, highlightthickness=2,
    )
    btn.bind("<Enter>", lambda _: btn.config(bg=hover_bg))
    btn.bind("<Leave>", lambda _: btn.config(bg=bg))
    return btn


def _make_secondary_btn(parent, text: str) -> tk.Label:
    btn = tk.Label(
        parent, text=text,
        bg=BG_CARD, fg=ACCENT, font=(F_BODY, 10, "bold"),
        cursor="hand2", pady=8, padx=18,
        highlightbackground=BORDER, highlightthickness=2,
    )
    btn.bind("<Enter>", lambda _: btn.config(bg=ACCENT_LIGHT, fg=TEXT_DARK))
    btn.bind("<Leave>", lambda _: btn.config(bg=BG_CARD, fg=ACCENT))
    return btn


class TitleBar(tk.Frame):
    def __init__(self, parent, root_win, title: str, **kw):
        super().__init__(parent, bg=BG, height=46, **kw)
        self.pack_propagate(False)
        self._root   = root_win
        self._drag_x = self._drag_y = 0

        self._thumb = None
        if ASSET_LOGO.exists():
            try:
                self._thumb = tk.PhotoImage(file=str(ASSET_LOGO)).subsample(3, 3)
                lbl_logo = tk.Label(self, image=self._thumb, bg=BG)
                lbl_logo.pack(side=tk.LEFT, padx=(14, 6))
                self._bind_drag(lbl_logo)
            except Exception:
                pass

        lbl_title = tk.Label(
            self, text=title, bg=BG, fg=TEXT_DARK,
            font=(F_DISPLAY, 11), anchor="w",
        )
        lbl_title.pack(side=tk.LEFT, padx=(4, 0))
        self._bind_drag(lbl_title)

        close = tk.Label(self, text=" × ", bg=BG, fg=TEXT_MID,
                         font=(F_BODY, 13, "bold"), cursor="hand2")
        close.pack(side=tk.RIGHT, padx=(0, 10))
        close.bind("<Button-1>", lambda _: root_win.destroy())
        close.bind("<Enter>",    lambda _: close.config(fg=TEXT_WHITE, bg=TEXT_RED))
        close.bind("<Leave>",    lambda _: close.config(fg=TEXT_MID,   bg=BG))

        # Bind drag to the frame itself (catches clicks on empty areas)
        self.bind("<ButtonPress-1>", self._drag_start)
        self.bind("<B1-Motion>",     self._drag_move)

    def _bind_drag(self, widget: tk.Widget):
        """Propagate drag bindings to child widgets so the whole bar is draggable."""
        widget.bind("<ButtonPress-1>", self._drag_start)
        widget.bind("<B1-Motion>",     self._drag_move)

    def _drag_start(self, e):
        self._drag_x, self._drag_y = e.x_root - self._root.winfo_x(), \
                                     e.y_root - self._root.winfo_y()

    def _drag_move(self, e):
        self._root.geometry(
            f"+{e.x_root - self._drag_x}"
            f"+{e.y_root - self._drag_y}"
        )


# ══════════════════════════════════════════════════════════════════════════════
# 9.  GradientBar
# ══════════════════════════════════════════════════════════════════════════════

class GradientBar(tk.Canvas):
    H = 8

    def __init__(self, parent, width: int = 500, **kw):
        super().__init__(parent, width=width, height=self.H,
                         bg=BG, highlightthickness=0, **kw)
        self._w     = width
        self._phase = 0
        self._run   = False
        self.create_rectangle(0, 0, width, self.H, fill=BG_TRACK, outline="")
        self._bar = self.create_rectangle(0, 0, 0, self.H, fill=ACCENT_MID, outline="")

    def set(self, pct: float):
        w = int(self._w * max(0.0, min(100.0, pct)) / 100)
        self.coords(self._bar, 0, 0, w, self.H)

    def start_indeterminate(self):
        self._run = True
        self._bounce()

    def stop_indeterminate(self):
        self._run = False

    def _bounce(self):
        if not self._run:
            return
        self._phase = (self._phase + 4) % 200
        blk = 150
        x1  = int((self._w + blk) * abs(self._phase - 100) / 100) - blk
        self.coords(self._bar, max(0, x1), 0, min(self._w, x1 + blk), self.H)
        self.after(14, self._bounce)


# ══════════════════════════════════════════════════════════════════════════════
# 10. StepRow
# ══════════════════════════════════════════════════════════════════════════════

class StepRow(tk.Frame):
    def __init__(self, parent, label: str, **kw):
        super().__init__(parent, bg=BG_STEP, **kw)
        self._icon_var = tk.StringVar(value=_ICON_MAP[STEP_PENDING][0])
        self._spinning = False
        self._spin_idx = 0

        self._icon_lbl = tk.Label(
            self, textvariable=self._icon_var,
            bg=BG_STEP, fg=TEXT_DIM,
            font=(F_BODY, 11), width=2,
        )
        self._icon_lbl.pack(side=tk.LEFT, padx=(16, 6))

        self._text_lbl = tk.Label(
            self, text=label,
            bg=BG_STEP, fg=TEXT_DIM,
            font=(F_BODY, 10), anchor="w",
        )
        self._text_lbl.pack(side=tk.LEFT, fill=tk.X, expand=True, pady=10)

    def set_state(self, state: str):
        self._spinning = (state == STEP_RUNNING)
        icon, color    = _ICON_MAP.get(state, _ICON_MAP[STEP_PENDING])
        if state == STEP_RUNNING:
            self._spin_idx = 0
            self._icon_var.set(_SPIN[0])
            self._icon_lbl.config(fg=color)
            self._text_lbl.config(fg=TEXT_DARK, font=(F_BODY, 10, "bold"))
            self._do_spin()
        else:
            self._spinning = False
            self._icon_var.set(icon)
            self._icon_lbl.config(fg=color)
            self._text_lbl.config(
                fg=TEXT_MID  if state == STEP_DONE  else
                   TEXT_RED  if state == STEP_ERROR else TEXT_DIM,
                font=(F_BODY, 10),
            )

    def _do_spin(self):
        if not self._spinning:
            return
        self._spin_idx = (self._spin_idx + 1) % len(_SPIN)
        self._icon_var.set(_SPIN[self._spin_idx])
        self.after(110, self._do_spin)


# ══════════════════════════════════════════════════════════════════════════════
# 11. PromptApp  — shown BEFORE elevation
# ══════════════════════════════════════════════════════════════════════════════

class PromptApp(tk.Tk):
    """
    Informs the user about what will happen and asks for confirmation.
    No admin rights needed yet.

    Clicking "Yes" sets confirmed=True then destroys the window.
    Clicking "No"  destroys the window without setting the flag.
    """

    W = 520

    def __init__(self, is_new_install: bool,
                 installed_ver: str, latest_tag: str):
        super().__init__()
        self._is_new   = is_new_install
        self._inst_ver = installed_ver
        self._latest   = latest_tag
        self._confirmed = False

        self.title("Better It — Installer")
        self.resizable(False, False)
        self.configure(bg=BG)
        self.overrideredirect(True)
        self.attributes("-topmost", True)   # always above other windows

        self._logo_img = None
        if ASSET_LOGO.exists():
            try:
                self._logo_img = tk.PhotoImage(file=str(ASSET_LOGO))
                self.iconphoto(True, self._logo_img)
            except Exception:
                pass

        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        h = 380 if is_new_install else 430
        self.geometry(f"{self.W}x{h}+{(sw - self.W) // 2}+{(sh - h) // 2}")

        self._build()

    @property
    def confirmed(self) -> bool:
        return self._confirmed

    # ── layout ────────────────────────────────────────────────────────────

    def _build(self):
        outer = tk.Frame(self, bg=BORDER, padx=3, pady=3)
        outer.pack(fill=tk.BOTH, expand=True)

        inner = tk.Frame(outer, bg=BG)
        inner.pack(fill=tk.BOTH, expand=True)

        title_text = (
            "Better It  ·  New Installation"
            if self._is_new else
            "Better It  ·  Update Available"
        )
        TitleBar(inner, self, title=title_text).pack(fill=tk.X)
        tk.Frame(inner, bg=ACCENT, height=3).pack(fill=tk.X, padx=18)

        # ── Body card ─────────────────────────────────────────────────────
        card = tk.Frame(inner, bg=BG_CARD,
                        highlightbackground=BORDER, highlightthickness=2)
        card.pack(fill=tk.X, padx=18, pady=(16, 0))

        row = tk.Frame(card, bg=BG_CARD)
        row.pack(fill=tk.X, padx=20, pady=(18, 8))

        self._card_logo = None
        if ASSET_LOGO.exists():
            try:
                raw    = tk.PhotoImage(file=str(ASSET_LOGO))
                factor = max(1, raw.width() // 56)
                self._card_logo = raw.subsample(factor, factor)
                tk.Label(row, image=self._card_logo,
                         bg=BG_CARD).pack(side=tk.LEFT, padx=(0, 16))
            except Exception:
                pass

        txt = tk.Frame(row, bg=BG_CARD)
        txt.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        if self._is_new:
            headline = "Install Better It"
            subline  = "System-wide AI writing assistant for Windows"
        else:
            headline = "A new version of Better It is available"
            subline  = "Would you like to update now?"

        tk.Label(txt, text=headline, bg=BG_CARD, fg=TEXT_DARK,
                 font=(F_BODY, 12, "bold"), anchor="w").pack(anchor="w")
        tk.Label(txt, text=subline, bg=BG_CARD, fg=TEXT_MID,
                 font=(F_BODY, 9), anchor="w").pack(anchor="w", pady=(4, 0))

        # Version row
        ver_frame = tk.Frame(card, bg=BG_STEP,
                             highlightbackground=ACCENT_LIGHT,
                             highlightthickness=1)
        ver_frame.pack(fill=tk.X, padx=20, pady=(10, 20))
        self._build_version_row(ver_frame)

        # ── Admin note ────────────────────────────────────────────────────
        note = tk.Frame(inner, bg=BG)
        note.pack(fill=tk.X, padx=20, pady=(12, 0))
        tk.Label(
            note,
            text="⚠  Administrator permission will be requested to proceed.",
            bg=BG, fg=TEXT_DIM, font=(F_BODY, 8), anchor="w",
        ).pack(anchor="w")

        # ── Buttons: No / Yes ─────────────────────────────────────────────
        btn_row = tk.Frame(inner, bg=BG)
        btn_row.pack(pady=(14, 20))

        no_btn = _make_secondary_btn(btn_row, "   No   ")
        no_btn.pack(side=tk.LEFT, padx=(0, 12))
        no_btn.bind("<Button-1>", lambda _: self.destroy())

        action_text = "   Yes, Install   " if self._is_new else "   Yes, Update   "
        yes_btn = _make_btn(btn_row, action_text,
                            bg=ACCENT, fg=TEXT_WHITE, hover_bg=ACCENT_HOVER)
        yes_btn.pack(side=tk.LEFT)
        yes_btn.bind("<Button-1>", self._on_confirm)

    def _build_version_row(self, parent):
        row = tk.Frame(parent, bg=BG_STEP)
        row.pack(fill=tk.X, padx=18, pady=10)

        if self._is_new:
            self._ver_pill(row, "Version", self._latest or "—", ACCENT)
        else:
            self._ver_pill(row, "Installed", self._inst_ver or "—", TEXT_DIM)
            tk.Label(row, text="  →  ", bg=BG_STEP, fg=TEXT_DIM,
                     font=(F_BODY, 11, "bold")).pack(side=tk.LEFT)
            self._ver_pill(row, "Latest", self._latest or "—", ACCENT)

    @staticmethod
    def _ver_pill(parent, label: str, value: str, color: str):
        f = tk.Frame(parent, bg=BG_STEP)
        f.pack(side=tk.LEFT, padx=8)
        tk.Label(f, text=f"{label}  ", bg=BG_STEP, fg=TEXT_DIM,
                 font=(F_BODY, 8)).pack(side=tk.LEFT)
        tk.Label(f, text=value, bg=BG_STEP, fg=color,
                 font=(F_BODY, 10, "bold")).pack(side=tk.LEFT)

    def _on_confirm(self, _=None):
        self._confirmed = True
        self.destroy()


# ══════════════════════════════════════════════════════════════════════════════
# 12. InstallerApp  — runs AFTER elevation
# ══════════════════════════════════════════════════════════════════════════════

class InstallerApp(tk.Tk):

    STEPS_FRESH = [
        "Checking for latest release",
        "Downloading BetterIt.exe",
        "Preparing installation directory",
        "Installing to C:\\Program Files\\BetterIt",
        "Adding to Windows Startup",
        "Launching BetterIt",
    ]
    STEPS_UPDATE = [
        "Checking for latest release",
        "Downloading BetterIt.exe",
        "Stopping existing BetterIt process",
        "Removing old version & installing new",
        "Verifying Windows Startup shortcut",
        "Launching BetterIt",
    ]

    def __init__(self, is_update: bool = False):
        super().__init__()
        self._is_update = is_update
        self.STEPS = self.STEPS_UPDATE if is_update else self.STEPS_FRESH

        self.title("BetterIt Installer")
        self.resizable(False, False)
        self.configure(bg=BG)
        self.overrideredirect(True)
        self.attributes("-topmost", True)   # always above other windows

        self._icon_img = None
        if ASSET_LOGO.exists():
            try:
                self._icon_img = tk.PhotoImage(file=str(ASSET_LOGO))
                self.iconphoto(True, self._icon_img)
            except Exception:
                pass

        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{WIN_W}x{WIN_H}+{(sw - WIN_W) // 2}+{(sh - WIN_H) // 2}")

        self._step_widgets: list[StepRow] = []
        self._build_ui()
        self._build_steps()
        self.after(300, self._start_install)

    # ── UI ────────────────────────────────────────────────────────────────

    def _build_ui(self):
        outer = tk.Frame(self, bg=BORDER, padx=3, pady=3)
        outer.pack(fill=tk.BOTH, expand=True)

        inner = tk.Frame(outer, bg=BG)
        inner.pack(fill=tk.BOTH, expand=True)
        self._inner = inner

        TitleBar(inner, self, title="Better It  ·  Installing…").pack(fill=tk.X)
        tk.Frame(inner, bg=ACCENT, height=3).pack(fill=tk.X, padx=18)

        # Hero card
        hero = tk.Frame(inner, bg=BG_HERO,
                        highlightbackground=BORDER, highlightthickness=2)
        hero.pack(fill=tk.X, padx=18, pady=(14, 0))

        left = tk.Frame(hero, bg=BG_HERO)
        left.pack(side=tk.LEFT, padx=(18, 6), pady=14)

        self._hero_logo = None
        if ASSET_LOGO.exists():
            try:
                raw    = tk.PhotoImage(file=str(ASSET_LOGO))
                factor = max(1, raw.width() // 64)
                self._hero_logo = raw.subsample(factor, factor)
                tk.Label(left, image=self._hero_logo, bg=BG_HERO).pack()
            except Exception:
                pass

        right = tk.Frame(hero, bg=BG_HERO)
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(8, 18), pady=14)

        tk.Label(right, text="Better It", bg=BG_HERO, fg=TEXT_DARK,
                 font=(F_DISPLAY, 20, "bold"), anchor="w").pack(anchor="w")
        tk.Label(right,
                 text="System-wide AI writing assistant for Windows",
                 bg=BG_HERO, fg=TEXT_MID,
                 font=(F_BODY, 9), anchor="w").pack(anchor="w", pady=(3, 0))
        tk.Label(right,
                 text="github.com/KavimugilRajasekar/BetterIt",
                 bg=BG_HERO, fg=TEXT_DIM,
                 font=(F_BODY, 8), anchor="w").pack(anchor="w", pady=(2, 0))

        self._ver_var = tk.StringVar(value=_ver_banner())
        tk.Label(right, textvariable=self._ver_var,
                 bg=BG_HERO, fg=ACCENT,
                 font=(F_BODY, 8, "bold"), anchor="w").pack(anchor="w", pady=(4, 0))

        # Progress
        tk.Frame(inner, bg=BG, height=12).pack()
        self._progress = GradientBar(inner, width=WIN_W - 40)
        self._progress.pack(padx=20)

        self._status_var = tk.StringVar(value="Preparing…")
        self._status_lbl = tk.Label(
            inner, textvariable=self._status_var,
            bg=BG, fg=TEXT_DIM, font=(F_BODY, 9), anchor="w",
        )
        self._status_lbl.pack(anchor="w", padx=22, pady=(5, 10))

        # Steps card
        self._steps_outer = tk.Frame(
            inner, bg=BG_CARD,
            highlightbackground=BORDER, highlightthickness=2,
        )
        self._steps_outer.pack(fill=tk.X, padx=18, pady=(0, 14))

        # Info label
        self._info_var = tk.StringVar(value="")
        self._info_lbl = tk.Label(
            inner, textvariable=self._info_var,
            bg=BG, fg=TEXT_MID, font=(F_BODY, 9),
            justify="left", anchor="w", wraplength=WIN_W - 44,
        )
        self._info_lbl.pack(anchor="w", padx=22)

    def _build_steps(self):
        for i, label in enumerate(self.STEPS):
            row = StepRow(self._steps_outer, label)
            row.pack(fill=tk.X)
            if i < len(self.STEPS) - 1:
                tk.Frame(self._steps_outer, bg=ACCENT_LIGHT,
                         height=1).pack(fill=tk.X, padx=16)
            self._step_widgets.append(row)

    # ── thread-safe helpers ───────────────────────────────────────────────

    def _ui(self, fn):
        self.after(0, fn)

    def _set_step(self, idx: int, state: str):
        self._ui(lambda: self._step_widgets[idx].set_state(state))

    def _set_status(self, msg: str, color: str = TEXT_DIM):
        def _apply():
            self._status_var.set(msg)
            self._status_lbl.config(fg=color)
        self._ui(_apply)

    def _set_progress(self, pct: float):
        self._ui(lambda: self._progress.set(pct))

    # ── install thread ────────────────────────────────────────────────────

    def _start_install(self):
        self._progress.start_indeterminate()
        threading.Thread(target=self._run_install, daemon=True).start()

    def _run_install(self):
        try:
            self._do_install()
        except _InstallerError as exc:
            self._on_failure(str(exc), exc.detail)
        except Exception as exc:
            self._on_failure("An unexpected error occurred.", str(exc))

    def _do_install(self):

        # ── Step 0 · fetch release ────────────────────────────────────────
        self._set_step(0, STEP_RUNNING)
        self._set_status("Checking latest release on GitHub…")

        try:
            req = urllib.request.Request(API_URL, headers=_API_HEADERS)
            with urllib.request.urlopen(req, timeout=12) as r:
                release = json.loads(r.read().decode())
        except urllib.error.URLError as exc:
            reason = str(exc.reason) if hasattr(exc, "reason") else str(exc)
            if isinstance(getattr(exc, "reason", None), socket.gaierror):
                raise _InstallerError(
                    "No internet connection.",
                    "Could not reach GitHub. Check your network and try again.",
                ) from exc
            raise _InstallerError(
                "GitHub API request failed.",
                f"HTTP error while fetching release metadata:\n{exc}",
            ) from exc
        except (TimeoutError, socket.timeout) as exc:
            raise _InstallerError(
                "Connection timed out.",
                "GitHub did not respond within 12 seconds. Try again later.",
            ) from exc
        except json.JSONDecodeError as exc:
            raise _InstallerError(
                "Invalid response from GitHub API.",
                f"Could not parse release JSON:\n{exc}",
            ) from exc

        version = (release.get("tag_name") or release.get("name") or "").strip()
        if not version:
            raise _InstallerError(
                "No release tag found.",
                "The GitHub API returned a release with no version tag.",
            )

        assets = release.get("assets", [])
        asset  = next(
            (a for a in assets if a["name"].lower() == "betterit.exe"), None
        ) or next(
            (a for a in assets
             if "betterit" in a["name"].lower() and a["name"].lower().endswith(".exe")),
            None,
        )

        if not asset:
            raise _InstallerError(
                "BetterIt.exe not found in release.",
                f"Release {version} has no BetterIt.exe asset.\n"
                f"Assets: {[a['name'] for a in assets]}",
            )

        download_url = asset["browser_download_url"]
        file_size    = asset.get("size", 0)

        self._set_step(0, STEP_DONE)
        self._progress.stop_indeterminate()
        self._set_progress(14)

        # ── Step 1 · download ─────────────────────────────────────────────
        self._set_step(1, STEP_RUNNING)
        self._set_status(f"Downloading BetterIt {version}…")

        try:
            TEMP_DIR.mkdir(parents=True, exist_ok=True)
        except PermissionError as exc:
            raise _InstallerError(
                "Cannot create temp directory.",
                f"Permission denied:\n{TEMP_DIR}\n{exc}",
            ) from exc

        downloaded = 0
        chunk      = 65_536

        try:
            dl_req = urllib.request.Request(download_url, headers=_API_HEADERS)
            with urllib.request.urlopen(dl_req, timeout=120) as resp:
                total = int(resp.headers.get("Content-Length", 0))
                try:
                    fout = open(TEMP_EXE, "wb")
                except PermissionError as exc:
                    raise _InstallerError(
                        "Cannot write to temp directory.",
                        f"Permission denied:\n{TEMP_EXE}\n{exc}",
                    ) from exc
                with fout:
                    while True:
                        data = resp.read(chunk)
                        if not data:
                            break
                        fout.write(data)
                        downloaded += len(data)
                        if total > 0:
                            pct      = 14 + int(56 * downloaded / total)
                            done_mb  = downloaded / 1_048_576
                            total_mb = total      / 1_048_576
                            self._set_progress(pct)
                            self._set_status(
                                f"Downloading BetterIt {version}…  "
                                f"{done_mb:.1f} / {total_mb:.1f} MB"
                            )
        except urllib.error.URLError as exc:
            raise _InstallerError("Download failed.", f"Network error:\n{exc}") from exc
        except (TimeoutError, socket.timeout) as exc:
            raise _InstallerError(
                "Download timed out.",
                "The download stalled for over 2 minutes.",
            ) from exc
        except OSError as exc:
            raise _InstallerError(
                "Disk error during download.",
                f"Could not write BetterIt.exe to disk:\n{exc}",
            ) from exc

        if not TEMP_EXE.exists() or TEMP_EXE.stat().st_size == 0:
            raise _InstallerError("Download incomplete.", "BetterIt.exe appears to be empty.")

        if file_size > 0 and TEMP_EXE.stat().st_size < file_size * 0.95:
            raise _InstallerError(
                "Download incomplete.",
                f"Expected ~{file_size // 1024} KB, got "
                f"{TEMP_EXE.stat().st_size // 1024} KB.",
            )

        self._set_step(1, STEP_DONE)
        self._set_progress(70)

        # ── Step 2 · stop running process (update) / prepare dir (fresh) ────
        self._set_step(2, STEP_RUNNING)

        if self._is_update:
            # Must kill the running process so Windows releases the file lock
            # before we overwrite BetterIt.exe.  The new exe re-launches itself
            # at the end (point c), so no user disruption is permanent.
            self._set_status("Stopping existing BetterIt process…")
            try:
                subprocess.run(
                    ["taskkill", "/F", "/IM", "BetterIt.exe"],
                    capture_output=True, timeout=10,
                )
            except (subprocess.TimeoutExpired, FileNotFoundError):
                pass
            time.sleep(0.5)
        else:
            # Fresh install — nothing is running yet; just ensure the directory exists.
            self._set_status("Preparing installation directory…")
            try:
                INSTALL_DIR.mkdir(parents=True, exist_ok=True)
            except PermissionError as exc:
                raise _InstallerError(
                    "Permission denied creating install directory.",
                    f"Could not create {INSTALL_DIR}:\n{exc}",
                ) from exc

        self._set_step(2, STEP_DONE)
        self._set_progress(78)

        # ── Step 3 · install / update ─────────────────────────────────────
        self._set_step(3, STEP_RUNNING)

        if self._is_update:
            # UPDATE: remove only the old exe, keep the directory intact
            self._set_status("Removing old BetterIt.exe…")
            try:
                if INSTALLED_EXE.exists():
                    INSTALLED_EXE.unlink()
                INSTALL_DIR.mkdir(parents=True, exist_ok=True)
                shutil.copy2(TEMP_EXE, INSTALLED_EXE)
            except PermissionError as exc:
                raise _InstallerError(
                    "Permission denied during update.",
                    f"Could not replace {INSTALLED_EXE}.\n{exc}",
                ) from exc
            except OSError as exc:
                raise _InstallerError(
                    "File system error during update.",
                    f"Could not replace BetterIt.exe:\n{exc}",
                ) from exc
        else:
            # FRESH INSTALL: create directory and copy exe
            # Note: we do NOT remove the entire directory so that
            # BetterIt-Installer.exe (placed there by the PS1 script) is preserved.
            self._set_status("Installing to C:\\Program Files\\BetterIt…")
            try:
                INSTALL_DIR.mkdir(parents=True, exist_ok=True)
                shutil.copy2(TEMP_EXE, INSTALLED_EXE)
            except PermissionError as exc:
                raise _InstallerError(
                    "Permission denied during installation.",
                    f"Could not write to {INSTALL_DIR}.\n{exc}",
                ) from exc
            except OSError as exc:
                raise _InstallerError(
                    "File system error during installation.",
                    f"Could not copy BetterIt.exe:\n{exc}",
                ) from exc

        if not INSTALLED_EXE.exists():
            raise _InstallerError(
                "Installation verification failed.",
                f"{INSTALLED_EXE} was not found after copy.",
            )

        self._set_step(3, STEP_DONE)
        self._set_progress(87)

        # ── Step 4 · startup shortcut ─────────────────────────────────────
        self._set_step(4, STEP_RUNNING)

        if self._is_update:
            # UPDATE: verify shortcut; recreate only if missing
            self._set_status("Verifying Windows Startup shortcut…")
            try:
                STARTUP_DIR.mkdir(parents=True, exist_ok=True)
                if not SHORTCUT_PATH.exists():
                    _create_shortcut(
                        target=str(INSTALLED_EXE),
                        shortcut_path=str(SHORTCUT_PATH),
                        working_dir=str(INSTALL_DIR),
                        description="BetterIt",
                        icon=f"{INSTALLED_EXE},0",
                    )
            except (subprocess.CalledProcessError, PermissionError, OSError) as exc:
                raise _InstallerError(
                    "Could not verify/create startup shortcut.",
                    str(exc),
                ) from exc

            if not SHORTCUT_PATH.exists():
                raise _InstallerError(
                    "Startup shortcut missing after update.",
                    f"Expected: {SHORTCUT_PATH}",
                )
        else:
            # FRESH INSTALL: always create the shortcut
            self._set_status("Adding BetterIt to Windows Startup…")
            try:
                STARTUP_DIR.mkdir(parents=True, exist_ok=True)
                if SHORTCUT_PATH.exists():
                    SHORTCUT_PATH.unlink()
                _create_shortcut(
                    target=str(INSTALLED_EXE),
                    shortcut_path=str(SHORTCUT_PATH),
                    working_dir=str(INSTALL_DIR),
                    description="BetterIt",
                    icon=f"{INSTALLED_EXE},0",
                )
            except subprocess.CalledProcessError as exc:
                raise _InstallerError(
                    "Could not create startup shortcut.",
                    f"PowerShell error:\n{exc.stderr.decode(errors='replace')}",
                ) from exc
            except PermissionError as exc:
                raise _InstallerError(
                    "Permission denied creating shortcut.",
                    f"Cannot write to {STARTUP_DIR}:\n{exc}",
                ) from exc

            if not SHORTCUT_PATH.exists():
                raise _InstallerError(
                    "Startup shortcut not found after creation.",
                    f"Expected: {SHORTCUT_PATH}",
                )

        self._set_step(4, STEP_DONE)
        self._set_progress(95)
        shutil.rmtree(TEMP_DIR, ignore_errors=True)

        # ── Step 5 · launch ───────────────────────────────────────────────
        self._set_step(5, STEP_RUNNING)
        self._set_status("Launching BetterIt…")

        # BetterIt.exe manages its own single-instance lifecycle — it closes
        # any previously running copy and starts fresh.  We just fire it and
        # let it handle the rest (spec point c).
        try:
            subprocess.Popen(
                [str(INSTALLED_EXE)],
                cwd=str(INSTALL_DIR),
                # Detach completely so the installer closing doesn't affect it
                creationflags=0x00000008,  # DETACHED_PROCESS
            )
        except OSError as exc:
            raise _InstallerError(
                "Could not launch BetterIt.",
                f"Failed to start {INSTALLED_EXE}:\n{exc}",
            ) from exc

        time.sleep(0.5)
        self._set_step(5, STEP_DONE)
        self._set_progress(100)

        file_ver = _get_file_version(str(INSTALLED_EXE)) or version
        self._on_success(file_ver, version, str(INSTALLED_EXE))

    # ── completion screens ────────────────────────────────────────────────

    def _on_success(self, file_ver: str, release_ver: str, location: str):
        def _draw():
            action = "Update" if self._is_update else "Installation"
            self._set_status(f"{action} completed successfully.", TEXT_GREEN)
            self._info_var.set(
                f"Version : {file_ver}     Release : {release_ver}\n"
                f"Location : {location}"
            )
            self._info_lbl.config(fg=TEXT_MID)

            hint = tk.Frame(self._inner, bg=BG_STEP,
                            highlightbackground=ACCENT, highlightthickness=2)
            hint.pack(fill=tk.X, padx=18, pady=(12, 0))
            tk.Label(
                hint,
                text="Better It is running in the background.\n"
                     "Press  Ctrl + Space  to open the configuration.",
                bg=BG_STEP, fg=TEXT_DARK, font=(F_BODY, 9),
                anchor="w", pady=10, padx=16, justify="left",
            ).pack(anchor="w")

            btn = _make_btn(self._inner, "   Close   ",
                            bg=ACCENT, fg=TEXT_WHITE,
                            hover_bg=ACCENT_HOVER, font_size=11)
            btn.pack(pady=(14, 16))
            btn.bind("<Button-1>", lambda _: self.destroy())

        self._ui(_draw)

    def _on_failure(self, headline: str, detail: str = ""):
        def _draw():
            self._set_status("Installation failed.", TEXT_RED)

            for row in self._step_widgets:
                if row._spinning or row._icon_var.get() in _SPIN:
                    row._spinning = False
                    row.set_state(STEP_ERROR)

            self._progress.stop_indeterminate()
            self._progress.set(0)

            err = tk.Frame(self._inner, bg="#fce8e8",
                           highlightbackground=TEXT_RED, highlightthickness=2)
            err.pack(fill=tk.X, padx=18, pady=(8, 0))

            tk.Label(err, text=headline, bg="#fce8e8", fg=TEXT_RED,
                     font=(F_BODY, 10, "bold"),
                     anchor="w", padx=16, pady=10).pack(anchor="w")

            if detail:
                tk.Label(err, text=detail, bg="#fce8e8", fg="#7a2020",
                         font=(F_BODY, 8), anchor="w", justify="left",
                         wraplength=WIN_W - 60, padx=16,
                         pady=(0, 10)).pack(anchor="w")

            tk.Label(self._inner,
                     text="Check your connection and run the installer again.",
                     bg=BG, fg=TEXT_DIM, font=(F_BODY, 8)).pack(pady=(8, 0))

            btn = _make_btn(self._inner, "   Close   ",
                            bg=TEXT_RED, fg=TEXT_WHITE,
                            hover_bg="#e74c3c", font_size=11)
            btn.pack(pady=(10, 16))
            btn.bind("<Button-1>", lambda _: self.destroy())

        self._ui(_draw)


# ══════════════════════════════════════════════════════════════════════════════
# 13. Custom exception
# ══════════════════════════════════════════════════════════════════════════════

class _InstallerError(Exception):
    def __init__(self, headline: str, detail: str = ""):
        super().__init__(headline)
        self.detail = detail


# ══════════════════════════════════════════════════════════════════════════════
# 14. Helpers
# ══════════════════════════════════════════════════════════════════════════════

def _ver_banner() -> str:
    lt = _latest_tag_cache
    iv = _installed_ver_cache
    if iv and lt:
        return f"Installed : {iv}  →  Latest : {lt}"
    if lt:
        return f"Installing  {lt}"
    if iv:
        return f"Currently installed : {iv}"
    return ""


def _create_shortcut(target, shortcut_path, working_dir="",
                     description="", icon="", window_style=1):
    ps = (
        f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{shortcut_path}');"
        f"$s.TargetPath='{target}';"
        f"$s.WorkingDirectory='{working_dir}';"
        f"$s.Description='{description}';"
        f"$s.WindowStyle={window_style};"
        f"$s.IconLocation='{icon}';"
        f"$s.Save()"
    )
    subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
        check=True, capture_output=True,
    )


def _get_file_version(exe_path: str) -> str:
    try:
        result = subprocess.run(
            [exe_path, "--version"],
            capture_output=True, text=True, timeout=8,
        )
        out = (result.stdout or result.stderr or "").strip()
        for token in reversed(out.split()):
            clean = token.lstrip("vV")
            if clean and clean[0].isdigit():
                return clean
        return out or ""
    except Exception:
        return ""


# ══════════════════════════════════════════════════════════════════════════════
# 15. Entry point
# ══════════════════════════════════════════════════════════════════════════════

# Module-level caches shared between the check phase and InstallerApp
_latest_tag_cache    = ""
_installed_ver_cache = ""

if __name__ == "__main__":

    # ── Elevated re-launch: skip straight to installation ─────────────────
    if _FLAG_DO_INSTALL in sys.argv:
        _is_update = _FLAG_IS_UPDATE in sys.argv
        app = InstallerApp(is_update=_is_update)
        app.mainloop()
        sys.exit(0)

    # ── Normal (non-elevated) run: check versions ─────────────────────────
    print("Better It Installer — checking…")

    installed_ver = _read_installed_version()
    release_data  = _fetch_latest_release()
    latest_tag    = (release_data.get("tag_name") or
                     release_data.get("name") or "").strip()

    # Populate caches so _ver_banner() works inside InstallerApp
    _latest_tag_cache    = latest_tag
    _installed_ver_cache = installed_ver

    # ── Decision ──────────────────────────────────────────────────────────
    is_new_install = not INSTALLED_EXE.exists()          # exe absent → fresh install
    needs_update   = (
        INSTALLED_EXE.exists()
        and bool(latest_tag)
        and (not installed_ver or _is_newer(latest_tag, installed_ver))
    )

    if not is_new_install and not needs_update:
        # Up to date
        if installed_ver:
            print(f"Better It {installed_ver} is already up to date. Nothing to do.")
        else:
            print("Better It is not installed and the latest release could not be fetched.")
            print("Check your internet connection and try again.")
        sys.exit(0)

    # ── Show prompt (no UAC yet) ───────────────────────────────────────────
    prompt = PromptApp(
        is_new_install=is_new_install,
        installed_ver=installed_ver,
        latest_tag=latest_tag,
    )
    prompt.mainloop()

    if not prompt.confirmed:
        # User clicked "No"
        print("Installation cancelled by user.")
        sys.exit(0)

    # ── User clicked "Yes" → request admin and re-launch ──────────────────
    print("Requesting administrator permission…")
    _elevate_and_install(is_update=needs_update)
