"""
Read Firefox and LibreWolf cookies reliably on Windows, macOS, and Linux.

browser_cookie3 0.20.1 has three issues with current Firefox installations that cause signed-in
sessions to look signed out:
1. It copies only cookies.sqlite without its SQLite WAL/SHM files, missing recent logins while
   Firefox is open.
2. Firefox 142+ (schema version 16+) stores moz_cookies.expiry in milliseconds instead of seconds.
3. It only inspects the first [Install*] entry in profiles.ini and misses Microsoft Store installs,
   Firefox 147+ XDG directories (~/.config/mozilla/firefox), and secondary profiles.
"""

from __future__ import annotations

import configparser
import contextlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time
from http.cookiejar import Cookie, CookieJar
from pathlib import Path

import lz4.block

# Cookies Udemy uses to recognise an authenticated session.
_UDEMY_AUTH_COOKIES = frozenset({"access_token", "dj_session_id", "client_id"})


def _firefox_roots(
    browser: str = "firefox",
    *,
    environ=os.environ,
    home: Path | None = None,
    platform: str | None = None,
) -> list[Path]:
    """Candidate Firefox/LibreWolf data roots for the current OS."""
    plat = sys.platform if platform is None else platform
    home_dir = home or Path.home()
    roots: list[Path] = []

    if browser == "librewolf":
        if plat in ("win32", "cygwin"):
            if appdata := environ.get("APPDATA"):
                roots.append(Path(appdata) / "librewolf")
        elif plat == "darwin":
            roots.append(home_dir / "Library" / "Application Support" / "LibreWolf")
        else:
            roots.extend(
                [
                    home_dir / ".librewolf",
                    home_dir / ".var" / "app" / "io.gitlab.librewolf-community" / ".librewolf",
                ]
            )
        return [root for root in roots if root.is_dir()]

    if plat in ("win32", "cygwin"):
        if appdata := environ.get("APPDATA"):
            roots.append(Path(appdata) / "Mozilla" / "Firefox")
        if local := environ.get("LOCALAPPDATA"):
            packages = Path(local) / "Packages"
            if packages.is_dir():
                for pkg in sorted(packages.glob("Mozilla.Firefox_*")):
                    roots.append(pkg / "LocalCache" / "Roaming" / "Mozilla" / "Firefox")
            roots.append(Path(local) / "Mozilla" / "Firefox")
    elif plat == "darwin":
        roots.append(home_dir / "Library" / "Application Support" / "Firefox")
    else:
        xdg_config = Path(environ["XDG_CONFIG_HOME"]) if environ.get("XDG_CONFIG_HOME") else home_dir / ".config"
        roots.extend(
            [
                # Firefox 147+ respects XDG_CONFIG_HOME
                xdg_config / "mozilla" / "firefox",
                home_dir / ".mozilla" / "firefox",
                home_dir / "snap" / "firefox" / "common" / ".mozilla" / "firefox",
                home_dir / ".var" / "app" / "org.mozilla.firefox" / "config" / "mozilla" / "firefox",
                home_dir / ".var" / "app" / "org.mozilla.firefox" / ".mozilla" / "firefox",
            ]
        )

    seen: set[Path] = set()
    existing: list[Path] = []
    for root in roots:
        if root.is_dir():
            resolved = root.resolve()
            if resolved not in seen:
                seen.add(resolved)
                existing.append(root)
    return existing


def _profile_dirs_from_ini(root: Path) -> list[Path]:
    """Extract profile directories referenced by profiles.ini (handles IsRelative=0 custom paths)."""
    ini_path = root / "profiles.ini"
    if not ini_path.is_file():
        return []
    config = configparser.ConfigParser(interpolation=None)
    try:
        config.read(ini_path, encoding="utf-8")
    except (OSError, configparser.Error):
        return []
    found: list[Path] = []
    for section in config.sections():
        raw_path = config[section].get("Path")
        if not raw_path:
            continue
        is_relative = config[section].get("IsRelative", "1") != "0"
        candidate = (root / raw_path) if is_relative else Path(raw_path)
        if candidate.is_dir():
            found.append(candidate)
    return found


def _cookie_db_mtime(db_path: Path) -> float:
    """Latest modification time across cookies.sqlite and its WAL file (which holds live writes)."""
    mtimes = []
    for candidate in (db_path, db_path.with_name(db_path.name + "-wal")):
        try:
            mtimes.append(candidate.stat().st_mtime)
        except OSError:
            pass
    return max(mtimes) if mtimes else 0.0


def find_firefox_cookie_dbs(
    browser: str = "firefox",
    *,
    environ=os.environ,
    home: Path | None = None,
    platform: str | None = None,
) -> list[Path]:
    """Return all Firefox/LibreWolf cookies.sqlite files, newest (including WAL) first."""
    candidates: list[Path] = []
    seen: set[Path] = set()

    def add(path: Path) -> None:
        if not path.is_file():
            return
        resolved = path.resolve()
        if resolved not in seen:
            seen.add(resolved)
            candidates.append(path)

    for root in _firefox_roots(browser, environ=environ, home=home, platform=platform):
        for profile in _profile_dirs_from_ini(root):
            add(profile / "cookies.sqlite")
        for db in root.glob("*/cookies.sqlite"):
            add(db)
        profiles_dir = root / "Profiles"
        if profiles_dir.is_dir():
            for db in profiles_dir.glob("*/cookies.sqlite"):
                add(db)

    candidates.sort(key=_cookie_db_mtime, reverse=True)
    return candidates


def _make_cookie(
    host: str,
    path: str,
    secure: bool,
    expires: int | None,
    name: str,
    value: str,
    http_only: bool,
) -> Cookie:
    rest = {"HTTPOnly": ""} if http_only else {}
    return Cookie(
        version=0,
        name=name,
        value=value,
        port=None,
        port_specified=False,
        domain=host,
        domain_specified=bool(host),
        domain_initial_dot=host.startswith("."),
        path=path or "/",
        path_specified=bool(path),
        secure=bool(secure),
        expires=expires,
        discard=expires is None,
        comment=None,
        comment_url=None,
        rest=rest,
        rfc2109=False,
    )


def _normalize_expiry(expiry: int | float | None, schema_version: int) -> int | None:
    if expiry is None or expiry == 0:
        return None
    # Firefox 142+ (schema version 16) stores expiry in milliseconds instead of seconds.
    if schema_version >= 16 or expiry > 10**11:
        expiry = expiry / 1000
    return int(expiry)


def _add_session_cookies(profile_dir: Path, cj: CookieJar, domain_name: str) -> None:
    """Load session-only cookies from sessionstore.js and sessionstore-backups/recovery.jsonlz4."""
    session_js = profile_dir / "sessionstore.js"
    if session_js.is_file():
        try:
            data = json.loads(session_js.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        for window in data.get("windows") or []:
            for cookie in window.get("cookies") or []:
                host = cookie.get("host", "")
                if not domain_name or domain_name in host:
                    cj.set_cookie(
                        _make_cookie(
                            host,
                            cookie.get("path", "/"),
                            bool(cookie.get("secure", False)),
                            None,
                            cookie.get("name", ""),
                            cookie.get("value", ""),
                            bool(cookie.get("httponly", False)),
                        )
                    )

    recovery_lz4 = profile_dir / "sessionstore-backups" / "recovery.jsonlz4"
    if recovery_lz4.is_file():
        try:
            raw = recovery_lz4.read_bytes()
            if raw.startswith(b"mozLz40\0"):
                data = json.loads(lz4.block.decompress(raw[8:]))
            else:
                data = {}
        except (OSError, ValueError):
            data = {}
        for cookie in data.get("cookies") or []:
            host = cookie.get("host", "")
            if not domain_name or domain_name in host:
                cj.set_cookie(
                    _make_cookie(
                        host,
                        cookie.get("path", "/"),
                        bool(cookie.get("secure", False)),
                        None,
                        cookie.get("name", ""),
                        cookie.get("value", ""),
                        bool(cookie.get("httponly", False)),
                    )
                )


def read_firefox_cookie_db(db_path: Path, domain_name: str = "udemy.com", *, now: float | None = None) -> CookieJar:
    """Read cookies from a single Firefox cookies.sqlite (including its live -wal/-shm files)."""
    current_time = time.time() if now is None else now
    cj = CookieJar()

    with tempfile.TemporaryDirectory(prefix="youdemall-ff-") as tmpdir:
        tmp_db = Path(tmpdir) / "cookies.sqlite"
        shutil.copy2(db_path, tmp_db)
        # Copy SQLite WAL/SHM sidecars so live cookies written while Firefox is open are visible.
        for suffix in ("-wal", "-shm"):
            sidecar = db_path.with_name(db_path.name + suffix)
            if sidecar.is_file():
                with contextlib.suppress(OSError):
                    shutil.copy2(sidecar, Path(tmpdir) / f"cookies.sqlite{suffix}")

        con = sqlite3.connect(tmp_db)
        try:
            cur = con.cursor()
            schema_version = cur.execute("PRAGMA user_version;").fetchone()[0]
            pattern = f"%{domain_name}%"
            try:
                rows = cur.execute(
                    "SELECT host, path, isSecure, expiry, name, value, isHttpOnly FROM moz_cookies "
                    "WHERE host LIKE ? "
                    "ORDER BY CASE WHEN originAttributes = '' THEN 1 ELSE 0 END ASC, lastAccessed ASC",
                    (pattern,),
                ).fetchall()
            except sqlite3.OperationalError:
                rows = cur.execute(
                    "SELECT host, path, isSecure, expiry, name, value, isHttpOnly FROM moz_cookies WHERE host LIKE ?",
                    (pattern,),
                ).fetchall()
        finally:
            con.close()

    for host, path, secure, raw_expiry, name, value, http_only in rows:
        expiry = _normalize_expiry(raw_expiry, schema_version)
        if expiry is not None and expiry < current_time:
            continue
        cj.set_cookie(_make_cookie(host, path, bool(secure), expiry, name, value, bool(http_only)))

    _add_session_cookies(db_path.parent, cj, domain_name)
    return cj


def _has_udemy_auth(cj: CookieJar) -> bool:
    return any(cookie.name in _UDEMY_AUTH_COOKIES and cookie.value for cookie in cj)


def load_firefox_cookies(
    domain_name: str = "udemy.com",
    *,
    browser: str = "firefox",
    environ=os.environ,
    home: Path | None = None,
    platform: str | None = None,
) -> CookieJar:
    """Load cookies for domain_name from Firefox/LibreWolf, preferring the profile signed in to Udemy."""
    dbs = find_firefox_cookie_dbs(browser, environ=environ, home=home, platform=platform)
    if not dbs:
        raise FileNotFoundError(f"Could not find {browser} cookies database")

    fallback: CookieJar | None = None
    last_error: Exception | None = None
    for db_path in dbs:
        try:
            cj = read_firefox_cookie_db(db_path, domain_name=domain_name)
        except (OSError, sqlite3.Error) as error:
            last_error = error
            continue
        if _has_udemy_auth(cj):
            return cj
        if fallback is None or (len(cj) > 0 and len(fallback) == 0):
            fallback = cj

    if fallback is not None:
        return fallback
    assert last_error is not None
    raise last_error
