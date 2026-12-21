"""Protective layer that blocks .env files and secret credentials before AI calls."""
from __future__ import annotations

import os
import re
from typing import Iterable

# Matches .env, .env.local, .env.production, prod.env, etc.
_ENV_BASENAME_RE = re.compile(r"^(?:\.env(?:\.[A-Za-z0-9_.-]+)?|.+?\.env)$", re.IGNORECASE)

# Matches .env filenames inside editor/terminal window titles
# e.g. ".env - BetterIt - Visual Studio Code", "● .env.local - Notepad"
_ENV_TITLE_RE = re.compile(
    r"(?:^|[\s\\/:*\"'●•\[\(])\.env(?:\.[A-Za-z0-9_.-]+)?(?=$|[\s\]\)\"'*—–-])",
    re.IGNORECASE,
)

# Standard KEY=value line in .env files (supports optional `export `)
_ENV_LINE_RE = re.compile(r"^[ \t]*(?:export[ \t]+)?([A-Za-z_][A-Za-z0-9_]*)[ \t]*=(.*)$")
_UPPER_ENV_LINE_RE = re.compile(r"^[ \t]*(?:export[ \t]+)?([A-Z][A-Z0-9_]{1,})[ \t]*=(.*)$")

# Sensitive key name fragments commonly found in .env files
_SENSITIVE_KEY_RE = re.compile(
    r"(?:API[_-]?KEY|SECRET|TOKEN|PASSWORD|PASSWD|PWD|PRIVATE[_-]?KEY|"
    r"AUTH|CREDENTIAL|DATABASE_URL|CONNECTION_STRING|DSN|"
    r"OPEN_ROUTER|OPENROUTER|OPENAI|ANTHROPIC|GEMINI|STRIPE|AWS_|GITHUB_|SLACK_)",
    re.IGNORECASE,
)

# High-confidence secret/token value patterns
_SECRET_VALUE_PATTERNS = (
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
    re.compile(r"\bsk-or-v1-[A-Za-z0-9]{16,}\b"),
    re.compile(r"\bsk-(?:proj|ant|live|test)-[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"),
    re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{10,}\b"),
)


def is_env_filename(name_or_path: str) -> bool:
    """Return True if *name_or_path* refers to a .env file."""
    cleaned = (name_or_path or "").strip().strip('"').strip("'")
    if not cleaned:
        return False
    # Normalize both Windows and POSIX separators
    normalized = cleaned.replace("\\", "/").rstrip("/")
    basename = os.path.basename(normalized)
    return bool(_ENV_BASENAME_RE.match(basename))


def window_title_is_env(title: str) -> bool:
    """Return True if the foreground window title indicates an open .env file."""
    if not title:
        return False
    return bool(_ENV_TITLE_RE.search(title))


def looks_like_env_content(text: str) -> bool:
    """Return True if *text* looks like a .env file, .env path, or secret credentials."""
    raw = (text or "").strip()
    if not raw:
        return False

    # Single-line file path pointing to a .env file
    if "\n" not in raw and "\r" not in raw and len(raw) < 512:
        if is_env_filename(raw) and ("/" in raw or "\\" in raw or raw.lower().startswith(".env")):
            return True

    # High-confidence secret/token signatures anywhere in the text
    for pattern in _SECRET_VALUE_PATTERNS:
        if pattern.search(raw):
            return True

    lines = [line.strip() for line in raw.splitlines() if line.strip()]
    non_comment_lines = [line for line in lines if not line.startswith("#")]
    if not non_comment_lines:
        return False

    upper_env_count = 0
    for line in non_comment_lines:
        match = _ENV_LINE_RE.match(line)
        if match:
            key, value = match.group(1), match.group(2).strip()
            # A single sensitive KEY=value with a non-empty value is enough to block
            if value and _SENSITIVE_KEY_RE.search(key):
                return True
        if _UPPER_ENV_LINE_RE.match(line):
            upper_env_count += 1

    # Multiple UPPER_SNAKE_CASE=value lines making up the majority of the selection
    if upper_env_count >= 2 and (upper_env_count / len(non_comment_lines)) >= 0.6:
        return True

    return False


def check_sensitive_input(
    text: str = "",
    *,
    file_paths: Iterable[str] | None = None,
    window_title: str = "",
) -> str | None:
    """Inspect clipboard files, active window title, and selected text.

    Returns a user-facing block reason if sensitive .env data is detected, or None if safe.
    """
    if file_paths:
        for path in file_paths:
            if is_env_filename(path):
                return (
                    "Blocked: .env file detected. "
                    "BetterIt stopped before sending anything to the AI."
                )

    if (text or "").strip() and window_title_is_env(window_title):
        return (
            "Blocked: Active window is a .env file. "
            "BetterIt stopped before sending anything to the AI."
        )

    if looks_like_env_content(text):
        return (
            "Blocked: Selection looks like .env or secret credentials. "
            "BetterIt stopped before sending anything to the AI."
        )

    return None
