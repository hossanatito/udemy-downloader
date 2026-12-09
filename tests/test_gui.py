"""The desktop app's settings, browser list and error messages (udemy_downloader/gui)."""

import errno
import json
import os
from pathlib import Path

import pytest

from udemy_downloader.errors import (
    BlockedByUdemy,
    CookiesUnreadable,
    CourseNotFound,
    InvalidCourseUrl,
    NetworkError,
    NotSignedIn,
    SetupError,
)
from udemy_downloader.gui import settings as settings_module
from udemy_downloader.gui.browsers import BROWSERS, BY_ID, browser_name, is_installed, list_browsers
from udemy_downloader.gui.messages import error_for, lecture_reason
from udemy_downloader.gui.settings import Settings, SettingsStore, config_dir, data_dir

# --- settings ---------------------------------------------------------------------------------------------------


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("YOUDEMALL_HOME", str(tmp_path / "home"))
    return tmp_path / "home"


def test_settings_and_data_live_in_the_users_folders(home):
    assert config_dir() == home
    assert data_dir() == home


@pytest.mark.skipif(os.name != "nt", reason="Windows folders")
def test_on_windows_settings_roam_and_data_stays_local(monkeypatch, tmp_path):
    monkeypatch.delenv("YOUDEMALL_HOME", raising=False)
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))

    assert config_dir() == tmp_path / "Roaming" / "YouDemall Offline"
    assert data_dir() == tmp_path / "Local" / "YouDemall Offline"


def test_new_settings_are_the_defaults(home):
    settings = SettingsStore().settings

    assert settings == Settings()
    assert settings.save_videos and settings.save_captions and settings.save_files and not settings.save_quizzes
    assert settings.quality == "best" and settings.theme == "system" and not settings.h265


def test_settings_are_remembered_between_launches(home):
    SettingsStore().update({"browser": "firefox", "quality": "720", "folder": "D:\\Kurse", "parallel": 6})

    settings = SettingsStore().settings

    assert (settings.browser, settings.quality, settings.folder, settings.parallel) == (
        "firefox",
        "720",
        "D:\\Kurse",
        6,
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"quality": "4k"},
        {"theme": "purple"},
        {"parallel": 0},
        {"parallel": 99},
        {"parallel": True},
        {"save_videos": "yes"},
        {"folder": ""},
        {"no_such_setting": 1},
    ],
)
def test_invalid_settings_are_rejected(home, changes):
    store = SettingsStore()

    assert store.update(changes) == list(changes)
    assert store.settings == Settings()


def test_a_damaged_settings_file_starts_from_the_defaults(home):
    home.mkdir(parents=True)
    (home / "settings.json").write_text("{not json", encoding="utf-8")

    assert SettingsStore().settings == Settings()


def test_unknown_and_invalid_values_in_the_file_are_ignored(home):
    home.mkdir(parents=True)
    (home / "settings.json").write_text(json.dumps({"quality": "720", "theme": 3, "old": 1}), encoding="utf-8")

    settings = SettingsStore().settings

    assert settings.quality == "720" and settings.theme == "system"


def test_reset_keeps_the_sign_in(home):
    store = SettingsStore()
    store.update({"browser": "file", "cookies_file": "C:\\cookies.txt", "quality": "480", "theme": "dark"})

    store.reset()

    assert store.settings == Settings(browser="file", cookies_file="C:\\cookies.txt")
    assert SettingsStore().settings == store.settings


def test_the_folder_defaults_to_videos_or_downloads(home, tmp_path, monkeypatch):
    monkeypatch.setattr(settings_module.Path, "home", lambda: tmp_path)
    # on Windows the real known folders would be found first
    monkeypatch.setattr(settings_module, "_known_folder", lambda folder_id: None)
    (tmp_path / "Downloads").mkdir()

    assert Settings().to_json()["folder"] == str(tmp_path / "Downloads")
    (tmp_path / "Videos").mkdir()
    assert Settings().to_json()["folder"] == str(tmp_path / "Videos")


# --- browsers ---------------------------------------------------------------------------------------------------


def test_firefox_is_first_and_recommended():
    browsers = list_browsers(environ={}, windows=True)

    assert browsers[0]["id"] == "firefox" and browsers[0]["recommended"]
    assert [browser for browser in browsers if browser["recommended"]] == [browsers[0]]
    assert not any(browser["installed"] for browser in browsers)


def test_a_browser_is_found_by_its_profile_folder(tmp_path):
    (tmp_path / "Roaming" / "Mozilla" / "Firefox" / "Profiles").mkdir(parents=True)
    environ = {"APPDATA": str(tmp_path / "Roaming"), "LOCALAPPDATA": str(tmp_path / "Local")}

    assert is_installed(BY_ID["firefox"], environ=environ, windows=True)
    assert not is_installed(BY_ID["chrome"], environ=environ, windows=True)


def test_every_browser_can_be_read_by_browser_cookie3():
    import browser_cookie3

    assert all(callable(getattr(browser_cookie3, browser.id, None)) for browser in BROWSERS)


def test_browser_names_for_messages():
    assert browser_name("edge") == "Microsoft Edge"
    assert browser_name("file") == "the cookies file"
    assert browser_name(None) == "your browser"


# --- messages ---------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("error", "context", "expected"),
    [
        (NotSignedIn("401"), {"browser": "firefox"}, ("signed_out", {"browser": "Firefox"})),
        (NotSignedIn("401"), {"browser": "firefox", "signed_in": True}, ("sign_in_expired", {"browser": "Firefox"})),
        (CookiesUnreadable("locked", browser="chrome"), {}, ("browser_unreadable", {"browser": "Google Chrome"})),
        (CookiesUnreadable("bad file", browser="file"), {}, ("cookies_file_unreadable", {})),
        (InvalidCourseUrl("x"), {}, ("not_a_course_link", {})),
        (CourseNotFound("x"), {}, ("not_enrolled", {})),
        (BlockedByUdemy("x"), {}, ("blocked", {})),
        (NetworkError("x"), {}, ("offline", {})),
        (
            OSError(errno.ENOSPC, "No space left on device"),
            {"folder": "D:\\Kurse"},
            ("disk_full", {"drive": "D:"}),
        ),
        (PermissionError(errno.EACCES, "denied"), {}, ("folder_not_writable", {})),
        (SetupError("ffmpeg missing"), {}, ("app_damaged", {})),
        (KeyError("surprise"), {}, ("unexpected", {})),
    ],
)
def test_errors_map_to_the_catalogue(error, context, expected):
    result = error_for(error, **context)

    assert (result["id"], result["params"]) == expected
    assert type(error).__name__ in result["details"]


def test_every_error_id_is_in_the_catalogue():
    catalogue = (Path(__file__).resolve().parent.parent / "docs" / "gui" / "errors.md").read_text(encoding="utf-8")
    ids = {"signed_out", "sign_in_expired", "browser_unreadable", "cookies_file_unreadable", "not_a_course_link"}
    ids |= {"not_enrolled", "blocked", "offline", "disk_full", "folder_not_writable", "app_damaged", "unexpected"}
    ids |= {"protected", "video_missing", "download_failed", "caption_failed", "file_failed", "page_failed"}
    ids |= {"lecture_unexpected"}
    assert all(f"| {error_id} |" in catalogue for error_id in ids)


@pytest.mark.parametrize(
    ("result", "problems", "videos", "expected"),
    [
        ("downloaded", [], True, None),
        ("already_present", [], True, None),
        ("skipped_protected", [], True, "protected"),
        ("skipped", [], True, "video_missing"),
        ("skipped", [], False, None),
        ("failed", ["001 Welcome"], True, "download_failed"),
        ("failed", ["001 Welcome (caption: en)"], True, "caption_failed"),
        ("failed", ["001 Welcome (asset: slides.pdf)"], True, "file_failed"),
        ("failed", ["007 Quiz (quiz)"], True, "page_failed"),
        ("failed", ["001 Welcome (unexpected error)"], True, "lecture_unexpected"),
        ("failed", ["001 Welcome (caption: en)", "001 Welcome"], True, "download_failed"),
    ],
)
def test_lecture_reasons(result, problems, videos, expected):
    reason = lecture_reason(result, problems, videos_wanted=videos)

    assert (reason or {}).get("id") == expected


def test_a_file_that_failed_is_named():
    assert lecture_reason("failed", ["001 Welcome (practice asset: brief (v2).pdf)"]) == {
        "id": "file_failed",
        "params": {"file": "brief (v2).pdf"},
    }


# --- splash and self-test ---------------------------------------------------------------------------------------


def test_window_background_follows_theme():
    from udemy_downloader.gui.splash import DARK_BG, LIGHT_BG, NativeSplash, window_background

    assert window_background("dark") == DARK_BG
    assert window_background("light") == LIGHT_BG
    assert window_background("system") in {LIGHT_BG, DARK_BG}
    # Safe no-op on non-Windows; on Windows this only constructs and closes cleanly without showing
    splash = NativeSplash(dark=True)
    if os.name != "nt":
        splash.show()
    splash.close()


def test_selftest_finds_html_templates_and_runs_without_window(tmp_path):
    from udemy_downloader.gui.selftest import _templates_present, run_self_test

    templates = _templates_present()
    assert "article_template.html" in templates and "quiz_template.html" in templates

    out = tmp_path / "results.json"
    run_self_test(
        out,
        with_window=False,
        bundle=tmp_path,
        page=tmp_path / "index.html",
        tools_dir=tmp_path / "tools",
    )
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["checks"]["downloader_imports"]["ok"] is True
    assert data["checks"]["templates_present"]["ok"] is True
    assert "window" not in data["checks"]


# --- update check -----------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("latest", "current", "expected"),
    [
        ("v0.2.0", "0.1.0", True),
        ("1.0.0", "0.9.9", True),
        ("v1.4", "1.3.9", True),
        ("v0.1.0", "0.1.0", False),
        ("0.0.9", "0.1.0", False),
        ("not-a-version", "0.1.0", False),
        (None, "0.1.0", False),
    ],
)
def test_version_comparison(latest, current, expected):
    from udemy_downloader.gui.updates import is_newer

    assert is_newer(latest, current) is expected


def test_check_for_update_returns_newer_release_only():
    from udemy_downloader.gui.updates import RELEASES_URL, check_for_update

    release = {
        "tag_name": "v0.2.0",
        "html_url": "https://github.com/hossanatito/udemy-downloader/releases/tag/v0.2.0",
        "draft": False,
        "prerelease": False,
    }
    assert check_for_update("0.1.0", fetch=lambda _v, _t: release) == {
        "version": "0.2.0",
        "url": "https://github.com/hossanatito/udemy-downloader/releases/tag/v0.2.0",
    }
    assert check_for_update("0.2.0", fetch=lambda _v, _t: release) is None
    assert check_for_update("0.1.0", fetch=lambda _v, _t: {**release, "draft": True}) is None
    assert check_for_update("0.1.0", fetch=lambda _v, _t: {**release, "prerelease": True}) is None
    # Non-GitHub URL falls back to the canonical releases URL
    assert check_for_update("0.1.0", fetch=lambda _v, _t: {**release, "html_url": "http://example.com"}) == {
        "version": "0.2.0",
        "url": RELEASES_URL,
    }
    # Network errors are swallowed
    assert check_for_update("0.1.0", fetch=lambda _v, _t: (_ for _ in ()).throw(OSError("offline"))) is None
