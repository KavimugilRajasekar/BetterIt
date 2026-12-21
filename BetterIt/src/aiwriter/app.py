"""The top-level application: wires the hotkey, the floating window, the LLM
worker, and the clipboard paste-back into a single end-to-end loop.
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import webbrowser
from typing import Optional

from dotenv import load_dotenv
from PySide6.QtCore import QObject, QThread, QTimer, Signal, Slot, Qt
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget

from . import __version__, clipboard, llm
from .hotkey import GlobalHotkey
from .protector import check_sensitive_input
from .settings import QuickReplaceToast, TransientPencilLoader, QRErrorToast, UpdateToast
from .single_instance import ensure_single_instance, release_single_instance
from .updater import check_for_update
from .window import FloatingWindow, load_fonts


# --- LLM worker thread ------------------------------------------------------

class GrammarWorker(QObject):
    """Runs `llm.transform_text` off the GUI thread."""

    finished = Signal(str)  # the transformed text
    failed = Signal(str)    # an error message

    def __init__(self, text: str, prompt: str = "") -> None:
        super().__init__(None)  # Worker is created without parent to allow thread move
        self._text = text
        self._prompt = prompt

    @Slot()
    def run(self) -> None:
        try:
            transformed = llm.transform_text(self._text, prompt=self._prompt)
        except llm.GrammarError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:  # safety net
            self.failed.emit(f"Unexpected error: {exc}")
        else:
            self.finished.emit(transformed)


# --- Application ------------------------------------------------------------

class AIWriterApp(QObject):
    """Owns the QApplication, the floating window, and the hotkey listener."""

    _update_found = Signal(str, str)  # (latest_version, release_url)

    def __init__(self) -> None:
        super().__init__()
        # Enforce single instance — kills any previous BetterIt process.
        # ensure_single_instance() is idempotent: if run.py already called it
        # this call is a no-op (mutex is already owned by this process).
        ensure_single_instance()

        # Load .env before anything tries to read API keys.
        load_dotenv()

        from .tag_store import TagStore
        self._store = TagStore()
        if not self._store.get_active_api_key():
            print(
                "OpenRouter API key is not configured yet. Press Ctrl+Space with no text to configure it in Settings.",
                file=sys.stderr,
            )

        if os.name == "nt":
            self._register_windows_app_id()

        self._qt = QApplication(sys.argv)
        self._qt.setApplicationName("BetterIt")
        self._qt.setApplicationDisplayName("BetterIt")
        self._qt.setQuitOnLastWindowClosed(False)  # tray-only lifecycle

        # Load bundled typography cleanly on start
        load_fonts()

        self._window = FloatingWindow(self._store)
        self._hotkey = GlobalHotkey(os.environ.get("HOTKEY", "ctrl+space"))
        self._worker: Optional[GrammarWorker] = None
        self._worker_thread: Optional[QThread] = None
        self._source_hwnd: int = 0
        # Quick-Replace worker (separate from the normal FloatingWindow worker)
        self._qr_worker: Optional[GrammarWorker] = None
        self._qr_thread: Optional[QThread] = None
        self._qr_hwnd: int = 0
        # Pause quick-replace / normal hotkey while Settings window is visible
        self._settings_open: bool = False
        self._floating_open: bool = False  # True while FloatingWindow itself is visible
        self._active_qr_loader: Optional[QWidget] = None

        # Startup update-check state (daemon thread so shutdown never blocks/crashes)
        self._shutting_down: bool = False
        self._update_url: str = ""
        self._update_found.connect(self._on_update_available, Qt.ConnectionType.QueuedConnection)

        self._setup_tray()
        self._connect_signals()
        self._hotkey.start()
        QTimer.singleShot(2500, self._start_update_check)

    # -- Wiring ------------------------------------------------------------

    def _setup_tray(self) -> None:
        from . import get_resource_path
        icon_path = get_resource_path("assets/pencil.png")
        icon = QIcon(icon_path) if os.path.exists(icon_path) else self._qt.style().standardIcon(
            self._qt.style().StandardPixmap.SP_DialogApplyButton
        )
        self._tray = QSystemTrayIcon(icon, self._qt)
        self._tray.setToolTip("BetterIt AI Writer")

        menu = QMenu()
        self._open_settings_action = QAction("Open Settings", menu)
        self._open_settings_action.triggered.connect(self._open_settings_from_tray)
        menu.addAction(self._open_settings_action)

        restart_action = QAction("Re-Start", menu)
        restart_action.triggered.connect(self._restart)
        menu.addAction(restart_action)

        menu.addSeparator()

        quit_action = QAction("Quit", menu)
        quit_action.triggered.connect(self._quit)
        menu.addAction(quit_action)

        menu.aboutToShow.connect(self._sync_tray_menu_state)
        self._tray_menu = menu
        self._tray.setContextMenu(menu)
        self._tray.messageClicked.connect(self._on_tray_message_clicked)
        self._tray.show()

    def _connect_signals(self) -> None:
        # Hotkey fires in a worker thread; since AIWriterApp is a QObject,
        # Qt queues the signal onto the GUI thread automatically.
        self._hotkey.triggered.connect(self._on_hotkey, Qt.ConnectionType.QueuedConnection)
        # Window asks us to do work with text and prompt
        self._window.correct_requested.connect(self._on_correct_requested)
        self._window.replace_requested.connect(self._on_replace_requested)
        self._window.closed.connect(self._on_window_closed)
        # Suppress hotkey while any BetterIt UI (floating window OR settings) is visible
        self._window.settings_opened.connect(self._on_settings_opened)
        self._window.settings_closed.connect(self._on_settings_closed)
        self._window.ui_became_visible.connect(self._on_floating_opened)
        self._window.ui_became_hidden.connect(self._on_floating_closed)

    # -- Slots -------------------------------------------------------------

    @Slot()
    def _on_settings_opened(self) -> None:
        self._settings_open = True
        self._sync_tray_menu_state()

    @Slot()
    def _on_settings_closed(self) -> None:
        self._settings_open = False
        self._sync_tray_menu_state()

    def _is_settings_open(self) -> bool:
        """Return True if Settings (or its minimized pencil ball) is currently open."""
        sw = getattr(self._window, "_settings_window", None)
        if sw is not None and sw.isVisible():
            return True
        if sw is not None and getattr(sw, "_ball", None) is not None and sw._ball.isVisible():
            return True
        return bool(self._settings_open)

    @Slot()
    def _sync_tray_menu_state(self) -> None:
        """Disable 'Open Settings' in the tray menu when Settings is already open."""
        if hasattr(self, "_open_settings_action"):
            self._open_settings_action.setEnabled(not self._is_settings_open())

    @Slot()
    def _open_settings_from_tray(self) -> None:
        if self._is_settings_open():
            return
        self._window.reopen()

    @Slot()
    def _on_floating_opened(self) -> None:
        self._floating_open = True

    @Slot()
    def _on_floating_closed(self) -> None:
        self._floating_open = False

    @Slot()
    def _on_hotkey(self) -> None:
        """User pressed Ctrl+Space somewhere. Route it by current UI state."""
        # While the floating window is up, the hotkey is disabled entirely.
        if self._floating_open or self._window.isVisible():
            return

        sw = getattr(self._window, "_settings_window", None)

        # While Settings is up — visible or minimized into the pencil ball —
        # the hotkey is disabled entirely. The user must close Settings (or
        # press Return when it was opened from the floating window) before the
        # hotkey becomes usable again.
        if sw is not None and sw.isVisible():
            return
        if sw is not None and getattr(sw, "_ball", None) is not None and sw._ball.isVisible():
            return

        # Capture the source window *before* we touch the clipboard, so the
        # paste-back step knows where to land.
        self._source_hwnd = clipboard.get_foreground_hwnd()
        try:
            selected = clipboard.read_selected()
        except Exception as exc:
            self._window.show_error(f"Could not read selection: {exc}")
            return

        # Protective layer: stop before opening the UI or calling the AI if a
        # .env file or secret credentials were accidentally selected.
        dropped_files = clipboard.get_clipboard_files()
        win_title = clipboard.get_window_title(self._source_hwnd)
        block_reason = check_sensitive_input(
            selected, file_paths=dropped_files, window_title=win_title
        )
        if block_reason:
            QRErrorToast.show_on_screen(block_reason, title="Protected — Stopped")
            return

        if not selected or not selected.strip():
            # Nothing selected → open standalone Settings (Minimize + Close).
            self._window.reopen()
            return

        # --- Quick Replace mode ---
        if self._store.get_config("quick_replace", False):
            self._qr_hwnd = self._source_hwnd
            self._start_quick_replace(selected)
            return

        self._window.show_for_text(selected)

    # -- LLM wiring --------------------------------------------------------

    @Slot(str, str)
    def _on_correct_requested(self, text: str, prompt: str = "") -> None:
        """User clicked Polish / Transform. Run the LLM in a worker thread."""
        self._cleanup_worker()

        thread = QThread()
        worker = GrammarWorker(text, prompt=prompt)
        worker.moveToThread(thread)

        thread.started.connect(worker.run)
        worker.finished.connect(self._on_llm_finished, Qt.ConnectionType.QueuedConnection)
        worker.failed.connect(self._on_llm_failed, Qt.ConnectionType.QueuedConnection)

        worker.finished.connect(thread.quit, Qt.ConnectionType.QueuedConnection)
        worker.failed.connect(thread.quit, Qt.ConnectionType.QueuedConnection)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)

        self._worker = worker
        self._worker_thread = thread
        thread.start()

    @Slot(str)
    def _on_llm_finished(self, corrected: str) -> None:
        self._window.show_improved(corrected)

    @Slot(str)
    def _on_llm_failed(self, message: str) -> None:
        self._window.show_error(message)

    @Slot(str)
    def _on_replace_requested(self, corrected: str) -> None:
        """User clicked Replace. Paste into the source app."""
        self._window.hide()
        QTimer.singleShot(50, lambda: self._do_paste(corrected))

    def _do_paste(self, corrected: str) -> None:
        try:
            clipboard.focus_window(self._source_hwnd)
            clipboard.paste_back(corrected)
        except Exception as exc:
            self._window.show_error(f"Could not paste: {exc}")

    def _on_window_closed(self) -> None:
        pass

    # -- Helpers -----------------------------------------------------------

    def _cleanup_worker(self) -> None:
        if self._worker_thread is not None:
            try:
                if self._worker_thread.isRunning():
                    self._worker_thread.quit()
                    self._worker_thread.wait(1000)
            except Exception:
                pass
            self._worker_thread = None
        self._worker = None

    def _cleanup_qr_worker(self) -> None:
        if self._qr_thread is not None:
            try:
                if self._qr_thread.isRunning():
                    self._qr_thread.quit()
                    self._qr_thread.wait(1000)
            except Exception:
                pass
            self._qr_thread = None
        self._qr_worker = None

    def _start_quick_replace(self, text: str) -> None:
        """Launch an LLM transform in the background and auto-paste the result."""
        self._cleanup_qr_worker()

        # Show loading indicator — proxy to ball if visible, else transient loader.
        ball_visible = False
        sw = getattr(self._window, "_settings_window", None)
        if sw and getattr(sw, "_ball", None) and sw._ball.isVisible():
            ball_visible = True

        if ball_visible:
            self._window.set_settings_ball_loading(True)
            self._active_qr_loader = sw._ball
        else:
            loader = TransientPencilLoader()
            loader.set_loading(True)
            self._active_qr_loader = loader

        try:
            from . import llm as _llm
            prompt = _llm._get_active_prompt()
        except Exception:
            prompt = ""

        thread = QThread()
        worker = GrammarWorker(text, prompt=prompt)
        worker.moveToThread(thread)

        thread.started.connect(worker.run)
        worker.finished.connect(self._on_qr_finished, Qt.ConnectionType.QueuedConnection)
        worker.failed.connect(self._on_qr_failed, Qt.ConnectionType.QueuedConnection)

        worker.finished.connect(thread.quit, Qt.ConnectionType.QueuedConnection)
        worker.failed.connect(thread.quit, Qt.ConnectionType.QueuedConnection)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)

        self._qr_worker = worker
        self._qr_thread = thread
        thread.start()

    @Slot(str)
    def _on_qr_finished(self, corrected: str) -> None:
        """Quick Replace succeeded — paste result back silently."""
        stripped = corrected.strip()
        if not stripped or "jumple" in stripped.lower():
            self._show_qr_error("AI returned jumbled words")
            return

        loader = self._active_qr_loader
        QTimer.singleShot(80, lambda: self._do_qr_paste(corrected, loader))

    @Slot(str)
    def _on_qr_failed(self, message: str) -> None:
        """Quick Replace LLM call failed — show a toast instead of the full window."""
        self._show_qr_error(message)

    def _do_qr_paste(self, corrected: str, loader: Optional[QWidget] = None) -> None:
        try:
            clipboard.focus_window(self._qr_hwnd)
            clipboard.paste_back(corrected)
            self._clear_qr_loader(loader)
        except Exception as exc:
            self._show_qr_error(f"Could not paste: {exc}")

    def _show_qr_error(self, message: str) -> None:
        """Show the actual error reason from the LLM/API in a polished screen toast."""
        # Map internal codes to readable sentences but keep real API messages intact
        clean_msg = message

        if "jumple" in clean_msg.lower() or "jumbled" in clean_msg.lower():
            clean_msg = "This text looks like jumbled words — could not transform it."
        elif "API Key is not configured" in clean_msg:
            clean_msg = "API key not configured. Open Settings → AI Model to add your key."
        elif "timed out" in clean_msg.lower():
            clean_msg = "Request timed out. Check your network connection and try again."
        elif "Network error" in clean_msg:
            clean_msg = "Network error. Check your internet connection and try again."
        elif "OpenRouter API error" in clean_msg:
            # Extract the real API error message after the HTTP status
            if "): " in clean_msg:
                clean_msg = clean_msg.split("): ", 1)[-1].strip()
            elif "): " not in clean_msg and ":" in clean_msg:
                clean_msg = clean_msg.split(":", 1)[-1].strip()
        elif "Unexpected response format" in clean_msg:
            clean_msg = "Unexpected response from the API. Try again."
        elif "empty" in clean_msg.lower():
            clean_msg = "The AI returned an empty response. Try again."

        if len(clean_msg) > 120:
            clean_msg = clean_msg[:117] + "..."

        # Stop the loader first
        if self._active_qr_loader:
            loader = self._active_qr_loader
            if isinstance(loader, TransientPencilLoader):
                loader.set_loading(False)
                loader.hide()
            self._active_qr_loader = None

        QRErrorToast.show_on_screen(clean_msg)

    def _clear_qr_loader(self, loader: Optional[QWidget] = None) -> None:
        """Reset the active QR loader to IDLE and hide if transient."""
        target = loader or self._active_qr_loader
        if target:
            if isinstance(target, TransientPencilLoader):
                target.set_error(None)
                target.set_loading(False)
                target.hide()
            else:
                self._window.set_settings_ball_loading(False)

            if target == self._active_qr_loader:
                self._active_qr_loader = None

    def _start_update_check(self) -> None:
        """Check GitHub Releases once on startup in a daemon background thread."""
        if self._shutting_down:
            return

        def _worker() -> None:
            result = check_for_update()
            if result is not None and not self._shutting_down:
                latest_version, release_url = result
                self._update_found.emit(latest_version, release_url)

        threading.Thread(target=_worker, name="BetterIt-UpdateCheck", daemon=True).start()

    def _register_windows_app_id(self) -> None:
        """Register a per-user AppUserModelID so Windows 10/11 allows tray toasts."""
        app_id = "BetterIt.AIWriter"
        try:
            import ctypes
            import winreg
            from . import get_resource_path

            with winreg.CreateKey(
                winreg.HKEY_CURRENT_USER,
                rf"Software\Classes\AppUserModelId\{app_id}",
            ) as key:
                winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, "BetterIt")
                icon_path = get_resource_path("assets/pencil.png")
                if os.path.exists(icon_path):
                    winreg.SetValueEx(key, "IconUri", 0, winreg.REG_SZ, icon_path)

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
        except Exception:
            pass

    @Slot(str, str)
    def _on_update_available(self, latest_version: str, release_url: str) -> None:
        """Show a native system tray notification and an update toast when a newer release exists."""
        if self._shutting_down:
            return
        self._update_url = release_url
        try:
            if hasattr(self, "_tray") and QSystemTrayIcon.supportsMessages():
                self._tray.showMessage(
                    "BetterIt Update Available",
                    f"Version v{latest_version} is available (you have v{__version__}). "
                    "Click to open BetterIt on GitHub.",
                    QSystemTrayIcon.MessageIcon.Information,
                    8000,
                )
        except Exception:
            pass
        try:
            UpdateToast.show_update(latest_version, __version__, release_url)
        except Exception:
            pass

    @Slot()
    def _on_tray_message_clicked(self) -> None:
        if self._update_url:
            try:
                webbrowser.open(self._update_url)
            except Exception:
                pass

    def _shutdown_resources(self) -> None:
        """Stop workers, hotkey listener, tray icon, and single-instance mutex."""
        self._shutting_down = True
        self._cleanup_worker()
        self._cleanup_qr_worker()
        self._hotkey.stop()
        if hasattr(self, "_tray"):
            self._tray.hide()
        release_single_instance()

    def _quit(self) -> None:
        self._shutdown_resources()
        self._qt.quit()

    @Slot()
    def _restart(self) -> None:
        """Auto-quit the current instance and spawn a fresh BetterIt process."""
        self._shutdown_resources()

        if getattr(sys, "frozen", False):
            cmd = [sys.executable]
        else:
            entry = (
                os.path.abspath(sys.argv[0])
                if sys.argv and sys.argv[0]
                else os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "run.py"))
            )
            cmd = [sys.executable, entry]

        env = os.environ.copy()
        for var in ("_MEIPASS2", "_PYI_ARCHIVE_FILE", "_PYI_SPLASH_IPC"):
            env.pop(var, None)

        creationflags = 0
        if os.name == "nt":
            creationflags = (
                getattr(subprocess, "DETACHED_PROCESS", 0)
                | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            )

        try:
            subprocess.Popen(
                cmd,
                env=env,
                close_fds=True,
                creationflags=creationflags,
            )
        except Exception as exc:
            QRErrorToast.show_on_screen(f"Could not restart BetterIt: {exc}", title="Restart Failed")
            return

        self._qt.quit()

    # -- Entry point -------------------------------------------------------

    def run(self) -> int:
        return self._qt.exec()


def main() -> int:
    app = AIWriterApp()
    return app.run()


if __name__ == "__main__":
    sys.exit(main())
