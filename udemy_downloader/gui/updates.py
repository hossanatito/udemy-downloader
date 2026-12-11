"""
Check GitHub Releases for a newer version of YouDemall Offline.

Never installs anything automatically: if a newer non-draft, non-prerelease version exists, it returns its version
and releases page URL so the UI can show the update banner ("A new version is available." / "Get it"). Network or
API errors are swallowed and treated as "no update", so offline users or rate-limited runners are never bothered.
"""

import hashlib
import json
import logging
import re
import urllib.request
from collections.abc import Callable
from pathlib import Path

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
    raise_errors: bool = False,
) -> dict | None:
    """Return update metadata {'version', 'url', 'installer_url', 'checksums_url'} if a newer release exists.

    With raise_errors, a network or API failure is raised instead of read as "no update", for a check the user asked
    for (About > Check for updates), where "you're up to date" would be wrong."""
    try:
        release = fetch(current_version, timeout)
    except Exception:
        if raise_errors:
            raise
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
    installer_url: str | None = None
    checksums_url: str | None = None
    for asset in release.get("assets") or []:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name") or "")
        dl = str(asset.get("browser_download_url") or "")
        if not dl.startswith("https://github.com/"):
            continue
        if name.lower().endswith("-setup.exe"):
            installer_url = dl
        elif name.upper() == "SHA256SUMS.TXT":
            checksums_url = dl
    info: dict[str, str] = {"version": tag.lstrip("v"), "url": url}
    if installer_url:
        info["installer_url"] = installer_url
    if checksums_url:
        info["checksums_url"] = checksums_url
    return info


def download_and_verify_installer(
    installer_url: str,
    dest_dir: Path,
    *,
    checksums_url: str | None = None,
    timeout: float = 60.0,
) -> Path:
    """Download a GitHub Release installer and verify its SHA-256 digest when SHA256SUMS.txt is provided."""
    if not installer_url.startswith("https://github.com/"):
        raise ValueError("Refusing to download installer from untrusted URL")
    dest_dir.mkdir(parents=True, exist_ok=True)
    filename = Path(installer_url.split("?", 1)[0]).name or "YouDemall-Offline-setup.exe"
    target = dest_dir / filename
    tmp = target.with_suffix(target.suffix + ".part")

    req = urllib.request.Request(installer_url, headers={"User-Agent": "YouDemall-Offline"})
    hasher = hashlib.sha256()
    with urllib.request.urlopen(req, timeout=timeout) as resp, tmp.open("wb") as handle:  # noqa: S310
        while chunk := resp.read(64 * 1024):
            hasher.update(chunk)
            handle.write(chunk)
    actual_sha = hasher.hexdigest().lower()

    if checksums_url and checksums_url.startswith("https://github.com/"):
        sum_req = urllib.request.Request(checksums_url, headers={"User-Agent": "YouDemall-Offline"})
        with urllib.request.urlopen(sum_req, timeout=15.0) as resp:  # noqa: S310
            sums_text = resp.read().decode("utf-8", errors="replace")
        expected_sha = None
        for line in sums_text.splitlines():
            parts = line.strip().split()
            if len(parts) >= 2 and parts[-1].lstrip("*") == filename:
                expected_sha = parts[0].lower()
                break
        if expected_sha and expected_sha != actual_sha:
            tmp.unlink(missing_ok=True)
            raise ValueError(f"Installer checksum mismatch for {filename}")

    tmp.replace(target)
    return target
