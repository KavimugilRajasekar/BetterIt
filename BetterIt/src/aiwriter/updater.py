"""Startup GitHub release check for BetterIt."""
from __future__ import annotations

import re
import requests

try:
    from . import __version__
except ImportError:
    __version__ = "0.0.0"

GITHUB_HOME_URL = "https://github.com/KavimugilRajasekar/BetterIt"
GITHUB_LATEST_RELEASE_URL = (
    "https://api.github.com/repos/KavimugilRajasekar/BetterIt/releases/latest"
)
GITHUB_RELEASES_PAGE_URL = (
    "https://github.com/KavimugilRajasekar/BetterIt/releases/latest"
)

_LEADING_V_RE = re.compile(r"^[vV]+")


def parse_version(version_str: str) -> tuple[int, ...]:
    """Parse a semantic version string like 'v2.0.1' into a tuple of ints."""
    cleaned = _LEADING_V_RE.sub("", (version_str or "").strip())
    if not cleaned:
        return ()
    # Drop any pre-release / build metadata suffix (e.g. '2.1.0-beta.1' -> '2.1.0')
    core = cleaned.split("-", 1)[0].split("+", 1)[0]
    parts: list[int] = []
    for part in core.split("."):
        if not part.isdigit():
            return ()
        parts.append(int(part))
    return tuple(parts)


def is_newer_version(latest: str, current: str) -> bool:
    """Return True if *latest* represents a strictly newer version than *current*."""
    latest_parts = parse_version(latest)
    current_parts = parse_version(current)
    if not latest_parts or not current_parts:
        return False

    width = max(len(latest_parts), len(current_parts))
    latest_padded = latest_parts + (0,) * (width - len(latest_parts))
    current_padded = current_parts + (0,) * (width - len(current_parts))
    return latest_padded > current_padded


def check_for_update(
    current_version: str = __version__,
    *,
    timeout: float = 8.0,
) -> tuple[str, str] | None:
    """Query GitHub Releases once for a newer BetterIt version.

    Returns ``(latest_version, release_url)`` if an update is available, else ``None``.
    Never raises on network or parsing failures.
    """
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"BetterIt/{current_version}",
    }
    try:
        response = requests.get(
            GITHUB_LATEST_RELEASE_URL,
            headers=headers,
            timeout=timeout,
        )
        if response.status_code != 200:
            return None
        data = response.json()
        tag_name = str(data.get("tag_name") or "").strip()
        if not tag_name or not is_newer_version(tag_name, current_version):
            return None
        clean_version = _LEADING_V_RE.sub("", tag_name)
        return clean_version, GITHUB_HOME_URL
    except Exception:
        return None
