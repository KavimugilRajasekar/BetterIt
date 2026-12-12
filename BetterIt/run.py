"""Entry point: `python run.py` from the project root."""
import sys
import os
from pathlib import Path

# ── CLI: --version ────────────────────────────────────────────────────────────

def _emit_version(message: str) -> None:
    """Print *message* so the caller can capture it.

    ``python run.py --version`` has a normal stdout, but the packaged
    BetterIt.exe is a windowed (GUI-subsystem) PyInstaller build: it is born
    without a console and with ``sys.stdout`` set to None, so ``print()``
    can never reach the terminal — which made ``BetterIt.exe --version``
    print nothing. When stdout is missing, attach to the CALLING process's
    console (cmd / PowerShell / the installer) and write the message there.
    """
    wrote = False
    try:
        if sys.stdout is not None:
            print(message)
            sys.stdout.flush()
            wrote = True
    except Exception:
        wrote = False
    if wrote:
        return
    try:
        import ctypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetConsoleWindow.restype = ctypes.c_void_p
        kernel32.AttachConsole.argtypes = [ctypes.c_uint]
        ATTACH_PARENT_PROCESS = 0xFFFFFFFF
        if kernel32.GetConsoleWindow() or kernel32.AttachConsole(ATTACH_PARENT_PROCESS):
            con = os.open("CONOUT$", os.O_WRONLY)
            try:
                os.write(con, (message + "\r\n").encode("utf-8", "replace"))
            finally:
                os.close(con)
    except Exception:
        pass  # never let version reporting break the app


if "--version" in sys.argv:
    _ver = "unknown"
    try:
        _toml = Path(__file__).parent / "pyproject.toml"
        for _line in _toml.read_text(encoding="utf-8").splitlines():
            if _line.startswith("version"):
                _ver = _line.split("=", 1)[1].strip().strip('"').strip("'")
                break
    except Exception:
        pass
    if _ver == "unknown":
        # Frozen (PyInstaller onefile) build: pyproject.toml is not bundled,
        # but the aiwriter package and its __version__ always are.
        try:
            sys.path.insert(0, str(Path(__file__).parent / "src"))
            from aiwriter import __version__ as _pkg_ver
            _ver = _pkg_ver
        except Exception:
            _ver = "unknown"
    _emit_version(f"BetterIt {_ver}")
    sys.exit(0)

# Ensure the 'src' directory is in the Python path so we can import 'aiwriter'
src_path = str(Path(__file__).parent / "src")
if src_path not in sys.path:
    sys.path.insert(0, src_path)

# Kill any previous BetterIt instance before starting (works for both
# `python run.py` and the built BetterIt.exe, since both use this file).
from aiwriter.single_instance import ensure_single_instance
ensure_single_instance()

from aiwriter.app import main

if __name__ == "__main__":
    main()
