"""Tests for reading Firefox/LibreWolf cookies (WAL, schema v16 ms expiry, multi-profile, Store/XDG paths)."""

import json
import sqlite3
import time
from pathlib import Path

import lz4.block
import pytest

from udemy_downloader.firefox_cookies import (
    find_firefox_cookie_dbs,
    load_firefox_cookies,
    read_firefox_cookie_db,
)


def _create_cookie_db(
    db_path: Path,
    rows: list[tuple],
    *,
    schema_version: int = 16,
    wal: bool = False,
    keep_open: bool = False,
) -> sqlite3.Connection | None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db_path)
    if wal:
        con.execute("PRAGMA journal_mode=WAL;")
        con.execute("PRAGMA wal_autocheckpoint=0;")
    con.execute(f"PRAGMA user_version={schema_version};")
    con.execute(
        """
        CREATE TABLE moz_cookies (
            id INTEGER PRIMARY KEY,
            originAttributes TEXT NOT NULL DEFAULT '',
            name TEXT,
            value TEXT,
            host TEXT,
            path TEXT,
            expiry INTEGER,
            lastAccessed INTEGER DEFAULT 0,
            creationTime INTEGER DEFAULT 0,
            isSecure INTEGER DEFAULT 0,
            isHttpOnly INTEGER DEFAULT 0
        )
        """
    )
    con.commit()
    if rows:
        con.executemany(
            "INSERT INTO moz_cookies (originAttributes, name, value, host, path, expiry, lastAccessed, isSecure, isHttpOnly) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
        con.commit()
    if keep_open:
        return con
    con.close()
    return None


def test_reads_live_cookies_from_sqlite_wal_while_firefox_is_open(tmp_path):
    """Recent logins sit in cookies.sqlite-wal while Firefox is running; copying only cookies.sqlite misses them."""
    db_path = tmp_path / "profile" / "cookies.sqlite"
    future_ms = int((time.time() + 3600) * 1000)
    # Create empty table first, checkpoint, then insert into WAL without checkpointing
    con = _create_cookie_db(db_path, [], schema_version=16, wal=True, keep_open=True)
    try:
        con.execute("PRAGMA wal_checkpoint(TRUNCATE);")
        con.execute(
            "INSERT INTO moz_cookies (originAttributes, name, value, host, path, expiry, lastAccessed, isSecure, isHttpOnly) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("", "access_token", "live-wal-token", ".udemy.com", "/", future_ms, 100, 1, 1),
        )
        con.commit()
        assert db_path.with_name("cookies.sqlite-wal").stat().st_size > 0

        cj = read_firefox_cookie_db(db_path, domain_name="udemy.com")
    finally:
        con.close()

    cookies = {c.name: c for c in cj}
    assert cookies["access_token"].value == "live-wal-token"
    assert cookies["access_token"].expires == future_ms // 1000


def test_normalizes_firefox_142_millisecond_expiry_and_drops_expired(tmp_path):
    db_path = tmp_path / "profile" / "cookies.sqlite"
    now = 1_800_000_000
    _create_cookie_db(
        db_path,
        [
            ("", "access_token", "fresh", ".udemy.com", "/", (now + 600) * 1000, 10, 1, 1),
            ("", "old_cookie", "stale", ".udemy.com", "/", (now - 600) * 1000, 10, 1, 1),
            ("", "session_cookie", "sess", ".udemy.com", "/", 0, 10, 1, 1),
        ],
        schema_version=16,
    )

    cj = read_firefox_cookie_db(db_path, domain_name="udemy.com", now=now)
    by_name = {c.name: c for c in cj}

    assert set(by_name) == {"access_token", "session_cookie"}
    assert by_name["access_token"].expires == now + 600
    assert by_name["session_cookie"].expires is None


def test_default_container_wins_over_container_cookies(tmp_path):
    db_path = tmp_path / "profile" / "cookies.sqlite"
    future = int(time.time() + 3600)
    _create_cookie_db(
        db_path,
        [
            ("", "access_token", "default-token", ".udemy.com", "/", future, 10, 1, 1),
            ("^userContextId=2", "access_token", "container-token", ".udemy.com", "/", future, 999, 1, 1),
        ],
        schema_version=15,
    )

    cj = read_firefox_cookie_db(db_path, domain_name="udemy.com")
    assert {c.name: c.value for c in cj}["access_token"] == "default-token"


def test_reads_session_cookies_from_recovery_jsonlz4(tmp_path):
    profile = tmp_path / "profile"
    db_path = profile / "cookies.sqlite"
    _create_cookie_db(db_path, [], schema_version=16)

    backups = profile / "sessionstore-backups"
    backups.mkdir()
    payload = json.dumps(
        {
            "cookies": [
                {"host": ".udemy.com", "path": "/", "name": "dj_session_id", "value": "lz4-sess", "secure": True},
                {"host": ".example.com", "path": "/", "name": "other", "value": "ignored"},
            ]
        }
    ).encode("utf-8")
    (backups / "recovery.jsonlz4").write_bytes(b"mozLz40\0" + lz4.block.compress(payload))

    cj = read_firefox_cookie_db(db_path, domain_name="udemy.com")
    assert {c.name: c.value for c in cj} == {"dj_session_id": "lz4-sess"}


def test_picks_profile_with_udemy_auth_across_multiple_profiles(tmp_path):
    appdata = tmp_path / "Roaming"
    profiles = appdata / "Mozilla" / "Firefox" / "Profiles"
    future = int(time.time() + 3600) * 1000

    # Profile A has no Udemy login; Profile B has Udemy login
    _create_cookie_db(
        profiles / "aaa.default" / "cookies.sqlite",
        [("", "cf_clearance", "anon", ".udemy.com", "/", future, 200, 1, 1)],
        schema_version=16,
    )
    _create_cookie_db(
        profiles / "bbb.default-release" / "cookies.sqlite",
        [("", "access_token", "signed-in", ".udemy.com", "/", future, 100, 1, 1)],
        schema_version=16,
    )

    cj = load_firefox_cookies(
        domain_name="udemy.com",
        browser="firefox",
        environ={"APPDATA": str(appdata)},
        platform="win32",
    )
    assert {c.name: c.value for c in cj}["access_token"] == "signed-in"


def test_discovers_microsoft_store_firefox_on_windows(tmp_path):
    local = tmp_path / "Local"
    store_db = (
        local
        / "Packages"
        / "Mozilla.Firefox_n80bbvh6b1yt2"
        / "LocalCache"
        / "Roaming"
        / "Mozilla"
        / "Firefox"
        / "Profiles"
        / "abc.default-release"
        / "cookies.sqlite"
    )
    _create_cookie_db(store_db, [], schema_version=16)

    found = find_firefox_cookie_dbs("firefox", environ={"LOCALAPPDATA": str(local)}, platform="win32")
    assert found == [store_db]


def test_discovers_xdg_firefox_on_linux(tmp_path):
    xdg_db = tmp_path / ".config" / "mozilla" / "firefox" / "abc.default-release" / "cookies.sqlite"
    _create_cookie_db(xdg_db, [], schema_version=16)

    found = find_firefox_cookie_dbs("firefox", environ={}, home=tmp_path, platform="linux")
    assert found == [xdg_db]


def test_raises_when_no_firefox_profile_exists(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_firefox_cookies(domain_name="udemy.com", environ={}, home=tmp_path, platform="linux")
