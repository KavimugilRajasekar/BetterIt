"""Entry point: `python run.py` from the project root."""
import sys
import os
from pathlib import Path

# ── CLI: --version ────────────────────────────────────────────────────────────
if "--version" in sys.argv:
    try:
        _toml = Path(__file__).parent / "pyproject.toml"
        _ver  = "unknown"
        for _line in _toml.read_text(encoding="utf-8").splitlines():
            if _line.startswith("version"):
                _ver = _line.split("=", 1)[1].strip().strip('"').strip("'")
                break
    except Exception:
        _ver = "unknown"
    print(f"BetterIt {_ver}")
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
