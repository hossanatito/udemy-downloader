"""
Check GitHub Releases for a newer version of YouDemall Offline.

Never installs anything automatically: if a newer non-draft, non-prerelease version exists, it returns its version
and releases page URL so the UI can show the update banner ("A new version is available." / "Get it"). Network or
API errors are swallowed and treated as "no update", so offline users or rate-limited runners are never bothered.
"""

import json
import logging
import re
import urllib.request
from collections.abc import Callable

from udemy_downloader.constants import LOGGER_NAME

logger = logging.getLogger(f"{LOGGER_NAME}.gui")

RELEASES_API = "https://api.github.com/repos/hossanatito/udemy-downloader/releases/latest"
RELEASES_URL = "https://github.com/hossanatito/udemy-downloader/releases/latest"
_VERSION_RE = re.compile(r"^v?(\d+(?:\.\d+)*)")


def parse_version(text: str | None) -> tuple[int, ...] | None:
    """Parse 'v1.4.0' or '1.4.0' into a comparable tuple of ints, or None if unreadable."""
    if not text or not isinstance(text, str):
        return None
    match = _VERSION_RE.match(text.strip())
    if not match:
        return None
    return tuple(int(part) for part in match.group(1).split("."))


def is_newer(latest: str | None, current: str | None) -> bool:
    """Return True if latest is strictly newer than current (pads shorter tuples with zeros)."""
    a, b = parse_version(latest), parse_version(current)
    if a is None or b is None:
        return False
    width = max(len(a), len(b))
    a = a + (0,) * (width - len(a))
    b = b + (0,) * (width - len(b))
    return a > b


def _fetch_latest_json(current_version: str, timeout: float) -> dict:
    request = urllib.request.Request(
        RELEASES_API,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"YouDemall-Offline/{current_version}",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - fixed https GitHub API URL
        return json.loads(response.read().decode("utf-8"))


def check_for_update(
    current_version: str,
    *,
    fetch: Callable[[str, float], dict] = _fetch_latest_json,
    timeout: float = 5.0,
) -> dict | None:
    """Return {'version': '...', 'url': 'https://...'} if a newer GitHub release exists, else None."""
    try:
        release = fetch(current_version, timeout)
    except Exception:
        logger.debug("Update check skipped", exc_info=True)
        return None
    if not isinstance(release, dict) or release.get("draft") or release.get("prerelease"):
        return None
    tag = release.get("tag_name")
    if not isinstance(tag, str) or not is_newer(tag, current_version):
        return None
    url = release.get("html_url")
    if not isinstance(url, str) or not url.startswith("https://github.com/"):
        url = RELEASES_URL
    return {"version": tag.lstrip("v"), "url": url}
