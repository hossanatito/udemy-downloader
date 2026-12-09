"""Tests for the program around the download: start-up checks, login, keys, saved files, folders and logging."""

import atexit
import builtins
import json
import logging
import os
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from udemy_downloader.constants import COURSE_SEARCH, CURRICULUM_ITEMS_URL, ME_URL
from udemy_downloader.errors import (
    BlockedByUdemy,
    Cancelled,
    ConfirmationUnavailable,
    CookiesUnreadable,
    CourseNotFound,
    KeyfileError,
    NotSignedIn,
    SetupError,
)

from helpers import (
    CHAPTER_ONE,
    COURSE_ID,
    COURSE_SLUG,
    PORTAL_NAME,
    FakeResponse,
    names,
    parse_curriculum,
    run,
)

SEARCH_URL = COURSE_SEARCH.format(portal_name=PORTAL_NAME, course_name=COURSE_SLUG)
CURRICULUM_URL = CURRICULUM_ITEMS_URL.format(portal_name=PORTAL_NAME, course_id=COURSE_ID)
# what the program creates under the base directory when it starts
BASE_ENTRIES = ["devices", "logs", "saved"]


# --- start-up checks ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("aria2c", "ffmpeg", "stopped_by"),
    [
        (False, (True, "ffmpeg version 6.0"), "Failed to find Aria2c"),
        (True, (False, None), "Failed to find FFmpeg"),
        (True, (True, "ffmpeg version 4.4.2-0ubuntu0.1"), "FFmpeg version 4.4 is too old"),
    ],
)
def test_missing_or_old_tools_stop_the_run(make_app, monkeypatch, logs, aria2c, ffmpeg, stopped_by):
    monkeypatch.setattr("udemy_downloader.Udemy.check_for_aria", lambda *_: aria2c)
    monkeypatch.setattr("udemy_downloader.Udemy.check_for_ffmpeg", lambda *_: ffmpeg)
    app = make_app()

    with pytest.raises(SetupError) as error:
        app.pre_check()

    assert stopped_by in str(error.value)


@pytest.mark.parametrize(
    ("version", "message"),
    [
        ("ffmpeg version 5.0-static", "Found FFmpeg version 5.0"),
        # a git build's number can't be read, which is only a warning
        ("ffmpeg version N-116845-gbaf62c4455", "Failed to extract FFmpeg version"),
    ],
)
def test_new_enough_tools_pass(make_app, monkeypatch, logs, version, message):
    monkeypatch.setattr("udemy_downloader.Udemy.check_for_aria", lambda *_: True)
    monkeypatch.setattr("udemy_downloader.Udemy.check_for_ffmpeg", lambda *_: (True, version))
    app = make_app()

    app.pre_check()

    assert message in logs.text


def test_a_missing_device_file_stops_the_run(make_app, logs):
    with pytest.raises(SetupError) as error:
        make_app(device="mine")

    assert "mine.wvd" in str(error.value) and "not found" in str(error.value)


# --- login --------------------------------------------------------------------------------------------------


def test_the_bearer_token_is_sent_and_the_apps_own_login_is_dropped(make_app):
    """The api is talked to as the Android app first; with a token the account's own login replaces that."""
    app = make_app(bearer_token="the-token")

    app.update_auth()

    assert app.session._headers["X-Udemy-Authorization"] == "Bearer the-token"
    assert [key for key in app.session._headers if key.lower() == "authorization"] == []


def test_without_a_token_or_a_browser_the_run_stops(make_app, logs):
    app = make_app()

    with pytest.raises(NotSignedIn, match="No bearer token was provided"):
        app.update_auth()


COOKIES = (
    "# Netscape HTTP Cookie File\n"
    ".udemy.com\tTRUE\t/\tTRUE\t0\taccess_token\tthe-session-token\n"
    ".udemy.com\tTRUE\t/\tFALSE\t1000000000\told_token\texpired years ago\n"
)


def test_cookies_from_a_file_are_used_and_expired_ones_are_dropped(make_app):
    """Exported cookie files mark session cookies with an expiry of 0, which reads as expired long ago."""
    app = make_app(browser="file")
    app.cookies_path.write_text(COOKIES, encoding="utf8")

    app.update_auth()

    assert [cookie.name for cookie in app.cj] == ["access_token"]
    assert app.session._session.cookies.get("access_token") == "the-session-token"
    assert [key for key in app.session._headers if key.lower() == "authorization"] == []


def test_a_missing_cookies_file_is_reported_as_unreadable(make_app):
    app = make_app(browser="file")

    with pytest.raises(CookiesUnreadable) as error:
        app.update_auth()

    assert error.value.browser == "file"
    assert isinstance(error.value, NotSignedIn)
    assert "couldn't be read" in str(error.value)


def test_a_file_that_isnt_a_cookies_file_is_reported_as_unreadable(make_app):
    app = make_app(browser="file")
    app.cookies_path.write_text("<html>not cookies</html>", encoding="utf8")

    with pytest.raises(CookiesUnreadable):
        app.update_auth()


def test_a_browser_whose_cookies_cant_be_read_is_reported_with_its_name(make_app, monkeypatch):
    """browser_cookie3 raises untyped errors, e.g. when Chrome has its cookie database locked."""
    import udemy_downloader.Udemy as udemy_module

    def locked(domain_name):
        raise PermissionError("database is locked")

    monkeypatch.setattr(udemy_module.browser_cookie3, "chrome", locked)
    app = make_app(browser="chrome")

    with pytest.raises(CookiesUnreadable) as error:
        app.update_auth()

    assert error.value.browser == "chrome"
    assert "chrome" in str(error.value) and "database is locked" in str(error.value)


def test_a_visit_that_udemy_turns_away_stops_the_run(make_app, monkeypatch, logs):
    app = make_app()
    monkeypatch.setattr(app.session, "visit", lambda portal_name: False)

    with pytest.raises(BlockedByUdemy, match="Cloudflare"):
        app.visit()


# --- course information -----------------------------------------------------------------------------------------


def test_the_course_is_looked_up_fetched_and_listed_with_info(make_app, logs):
    app = make_app(info=True)

    app.get_course_info()
    app.get_course_content()
    app.parse_course_data()

    assert (app.course_id, app.portal_name, app.course_title, app.course_slug) == (
        COURSE_ID,
        PORTAL_NAME,
        "Example Course",
        COURSE_SLUG,
    )
    assert (app.parsed_data["total_chapters"], app.parsed_data["total_lectures"]) == (2, 8)
    assert "> Successfully fetched 2 chapters and 5 lectures for 'Example Course'" in logs.text
    assert "  > Lecture: 001 Welcome (2 of 3)" in logs.text
    assert (
        "    > Qualities: ['video@1920x1080', 'hls@1920x1080', 'video@1280x720', 'hls@1280x720', 'video@854x480']"
        in logs.text
    )
    # the course is searched for, then its curriculum is fetched; nothing is downloaded
    assert app.fake_session.requests[:2] == [SEARCH_URL, CURRICULUM_URL]
    assert not app.download_dir.exists()


def test_course_info_that_cannot_be_loaded_stops_with_a_clear_message(make_app, logs):
    """It used to fail further on, on the missing course title."""
    no_title = {"count": 1, "next": None, "results": [{"id": COURSE_ID, "published_title": COURSE_SLUG}]}
    app = make_app(routes={SEARCH_URL: FakeResponse(json_data=no_title)})

    with pytest.raises(CourseNotFound) as error:
        app.get_course_info()

    assert "Could not load the course information" in str(error.value)
    assert "enrolled" in str(error.value)
    assert "Traceback" not in logs.text


def test_course_info_of_an_empty_course_is_printed(make_app, logs):
    """The number of lectures being None raised TypeError on the check for large courses."""
    app = make_app()
    app.parsed_data = parse_curriculum({"results": []})

    app.print_course_info()

    assert "> Total Chapters: 0" in logs.text
    assert "> Total Lectures: 0" in logs.text


def test_course_info_lists_the_qualities_with_their_width_and_height(make_app, parsed_course, logs):
    """Lectures without DRM used to have the two swapped."""
    app = make_app()
    app.parsed_data = parsed_course

    app.print_course_info()

    assert "> Course: Example Course" in logs.text
    assert "> Total Chapters: 2" in logs.text
    assert "> Total Lectures: 8" in logs.text
    assert "> Chapter: 01 - Getting Started (1 of 2)" in logs.text
    assert "    > Type: Video" in logs.text
    assert "    > DRM: False" in logs.text and "    > DRM: True" in logs.text
    assert "    > Captions: en, de" in logs.text
    assert "'video@1920x1080'" in logs.text
    assert "'dash@1920x1080'" in logs.text
    assert "video@1080x1920" not in logs.text
    assert "dash@1080x1920" not in logs.text


def with_many_lectures(parsed_course):
    """The course with 101 lectures in its first chapter: too many to fetch the streams of one by one."""
    lectures = [
        {
            "index": n,
            "lecture_index": n,
            "lecture_title": f"{n:03d} Lecture",
            "_class": "lecture",
            "id": n,
            "data": {},
        }
        for n in range(1, 102)
    ]
    first = {**parsed_course["chapters"][0], "lectures": lectures, "lecture_count": 101}
    return {**parsed_course, "chapters": [first], "total_chapters": 1, "total_lectures": 101}


def test_a_course_with_many_lectures_is_not_listed_without_a_terminal_to_confirm_in(make_app, parsed_course, logs):
    app = make_app(info=True)
    app.parsed_data = with_many_lectures(parsed_course)

    with pytest.raises(ConfirmationUnavailable, match="Re-run with --yes to continue anyway"):
        app.print_course_info()

    assert "This course has a lot of lectures!" in logs.text


def test_a_course_with_many_lectures_is_listed_with_yes(make_app, parsed_course, logs):
    app = make_app(info=True, assume_yes=True)
    app.parsed_data = with_many_lectures(parsed_course)

    app.print_course_info()

    assert "> Lecture: 101 Lecture" in logs.text


@pytest.mark.parametrize(
    "answer",
    ["n", "y"],
)
def test_a_course_with_many_lectures_is_listed_after_a_yes_in_a_terminal(
    make_app, parsed_course, logs, monkeypatch, answer
):
    app = make_app(info=True)
    app.parsed_data = with_many_lectures(parsed_course)
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr(builtins, "input", lambda prompt: answer)

    if answer == "y":
        app.print_course_info()
        assert "> Lecture: 101 Lecture" in logs.text
    else:
        with pytest.raises(Cancelled, match="Probably wise") as error:
            app.print_course_info()
        # stopping on purpose isn't a failure
        assert error.value.exit_code == 0


def test_the_question_about_many_lectures_can_be_answered_by_the_caller(make_app, parsed_course, logs):
    """The desktop app asks in a dialog instead of the terminal."""
    questions = []

    def confirm(question):
        questions.append(question)
        return True

    app = make_app(info=True, confirm=confirm)
    app.parsed_data = with_many_lectures(parsed_course)

    app.print_course_info()

    assert questions == ["Continue?"]
    assert "> Lecture: 101 Lecture" in logs.text


# --- keys --------------------------------------------------------------------------------------------------------


def test_a_keyfile_that_is_a_folder_stops_with_an_explanation(make_app, logs):
    """Docker makes a folder of this name when the file is missing on the host."""
    app = make_app()
    app.key_file_path.mkdir()

    with pytest.raises(KeyfileError, match="is a folder, not a file"):
        app.load_keys()

    assert "Traceback" not in logs.text


def test_a_keyfile_that_is_no_json_stops_with_the_reason(make_app, logs):
    app = make_app()
    app.key_file_path.write_text('{"key": ', encoding="utf8")

    with pytest.raises(KeyfileError, match="isn't valid JSON"):
        app.load_keys()

    assert "Traceback" not in logs.text


def test_a_keyfile_that_holds_no_object_stops(make_app, logs):
    app = make_app()
    app.key_file_path.write_text("[1, 2]", encoding="utf8")

    with pytest.raises(KeyfileError, match="must contain a JSON object"):
        app.load_keys()


def test_the_keys_of_the_keyfile_are_shared_with_the_downloader(make_app):
    """A key fetched for one lecture is saved for the next ones."""
    app = make_app()
    app.key_file_path.write_text('{"00112233445566778899aabbccddeeff": "the-key"}', encoding="utf8")

    app.load_keys()

    assert app.keys == {"00112233445566778899aabbccddeeff": "the-key"}
    assert app.downloader.keys is app.keys


def test_without_a_keyfile_there_is_only_a_warning(make_app, logs):
    """Keys can also be fetched with a device while downloading."""
    app = make_app()

    app.load_keys()

    assert app.keys == {}
    assert "Keyfile not found" in logs.text


def test_keys_are_saved_through_a_temporary_file_so_that_a_killed_run_keeps_the_old_ones(make_app, monkeypatch):
    """Writing into the keyfile itself could leave it half written."""
    app = make_app()
    app.key_file_path.write_text('{"old": "key"}', encoding="utf8")
    app.load_keys()
    replaced = []
    real_replace = os.replace
    monkeypatch.setattr(
        "udemy_downloader.Udemy.os",
        SimpleNamespace(
            replace=lambda source, target: replaced.append((source, target)) or real_replace(source, target)
        ),
    )

    app.keys["new"] = "key2"
    app.save_keys()

    assert replaced == [(app.key_file_path.with_name("keyfile.json.tmp"), app.key_file_path)]
    assert json.loads(app.key_file_path.read_text(encoding="utf8")) == {"old": "key", "new": "key2"}
    assert names(app.key_file_path.parent) == ["devices", "keyfile.json", "logs", "saved"]


def test_keys_are_written_into_the_keyfile_when_it_cannot_be_replaced(make_app, monkeypatch):
    """A single file mounted into a container can't be replaced."""
    app = make_app()
    app.key_file_path.write_text('{"old": "key"}', encoding="utf8")
    app.load_keys()

    def refused(source, target):
        raise OSError(1, "Device or resource busy")

    monkeypatch.setattr("udemy_downloader.Udemy.os", SimpleNamespace(replace=refused))

    app.keys["new"] = "key2"
    app.save_keys()

    assert json.loads(app.key_file_path.read_text(encoding="utf8")) == {"old": "key", "new": "key2"}
    assert names(app.key_file_path.parent) == ["devices", "keyfile.json", "logs", "saved"]


# --- saved files --------------------------------------------------------------------------------------------------


def test_the_saved_course_cache_holds_no_license_tokens(make_app, curriculum):
    app = make_app()
    app.course_data = {**curriculum, "portal_name": PORTAL_NAME}
    app.course_id, app.course_title, app.course_slug = COURSE_ID, "Example Course", COURSE_SLUG

    app.save_content_file()

    saved = (app.saved_dir / "course_content.json").read_text(encoding="utf8")
    assert "FAKE_MEDIA_LICENSE_TOKEN" not in saved
    # the name is still asked for in the download urls, but there is no field of that name left
    assert '"media_license_token"' not in saved
    assert json.loads(saved)["course_id"] == COURSE_ID
    # the data in memory is left alone
    assert app.course_data["results"][1]["asset"]["media_license_token"] == "FAKE_MEDIA_LICENSE_TOKEN_960001"


def test_a_saved_course_cache_is_loaded_back(make_app, curriculum, logs):
    app = make_app()
    app.course_data = curriculum
    app.course_id, app.course_title, app.course_slug, app.portal_name = (
        COURSE_ID,
        "Example Course",
        COURSE_SLUG,
        PORTAL_NAME,
    )
    app.save_content_file()

    later = make_app(load_from_file=True)
    later.get_course_content()

    assert (later.course_id, later.course_title, later.course_slug, later.portal_name) == (
        COURSE_ID,
        "Example Course",
        COURSE_SLUG,
        PORTAL_NAME,
    )
    assert len(later.course_data["results"]) == len(curriculum["results"])
    # nothing is fetched from Udemy
    assert later.fake_session.requests == []
    assert "> Successfully fetched 2 chapters and 5 lectures" in logs.text


def test_saved_parsed_data_is_loaded_back_and_can_be_downloaded_from(make_app, parsed_course, fake_aria2):
    app = make_app()
    app.parsed_data = parsed_course
    app.save_parsed_file()

    later = make_app()
    later.load_parsed_file()

    assert later.parsed_data == parsed_course
    assert (later.course_id, later.course_title, later.course_slug, later.portal_name) == (
        COURSE_ID,
        "Example Course",
        COURSE_SLUG,
        PORTAL_NAME,
    )
    course_dir = run(later, later.parsed_data)
    assert names(course_dir / CHAPTER_ONE) == ["001 Welcome.mp4", "003 Reading - the big picture.html"]


def test_parsed_data_of_an_old_saved_file_is_upgraded_and_downloads_into_the_same_folder(
    make_app, parsed_course, fake_aria2
):
    """Older files keep the slug under course_title and the title under title, and still the bearer token."""
    old = {
        **parsed_course,
        "course_title": parsed_course["course_slug"],
        "title": "Example Course",
        "bearer_token": "a-secret-token",
    }
    del old["course_slug"]
    app = make_app()
    (app.saved_dir / "_udemy.json").write_text(json.dumps(old), encoding="utf8")

    app.load_parsed_file()

    assert (app.course_title, app.course_slug) == ("Example Course", COURSE_SLUG)
    assert "bearer_token" not in app.parsed_data
    assert "title" not in app.parsed_data
    # the course must not land in a new folder next to the old one
    run(app, app.parsed_data)
    assert names(app.download_dir) == [COURSE_SLUG]


def test_saving_parsed_data_leaves_out_the_bearer_token(make_app, parsed_course):
    app = make_app()
    app.parsed_data = parsed_course

    app.save_parsed_file()

    assert "bearer_token" not in (app.saved_dir / "_udemy.json").read_text(encoding="utf8")


# --- folders and temporary files -------------------------------------------------------------------------------------


def test_everything_is_kept_under_the_base_directory(make_app, tmp_path):
    base = tmp_path / "base"
    app = make_app()

    assert app.key_file_path == base / "keyfile.json"
    assert app.cookies_path == base / "cookies.txt"
    assert (app.devices_dir, app.saved_dir, app.log_dir) == (base / "devices", base / "saved", base / "logs")
    assert app.paths.temp_dir == base / "temp"
    assert app.log_file_path.parent == base / "logs"
    # the downloads go where --out says
    assert app.download_dir == tmp_path / "out"
    assert names(base) == BASE_ENTRIES


def test_hls_playlists_go_into_a_folder_for_this_run_that_is_deleted_on_exit(make_app, monkeypatch):
    """They used to pile up in a temp folder of the working directory, and in the chapter folders."""
    registered = []
    monkeypatch.setattr(atexit, "register", registered.append)
    app = make_app()

    assert app.hls_temp_dir.parent == app.paths.temp_dir
    assert app.hls_temp_dir.name.startswith("hls-")
    assert registered == [app._remove_hls_temp_dir]

    app.hls_temp_dir.mkdir(parents=True)
    app._remove_hls_temp_dir()
    assert not app.hls_temp_dir.exists()


def test_hls_playlists_of_a_run_are_written_into_the_runs_folder(make_app, parsed_course, fake_aria2):
    app = make_app()

    run(app, parsed_course)

    assert names(app.hls_temp_dir) == [
        "index_960001.m3u8",
        "index_960001_1280x720.m3u8",
        "index_960001_1920x1080.m3u8",
    ]
    course_dir = app.download_dir / COURSE_SLUG
    assert not list(course_dir.rglob("*.m3u8"))


def test_hls_playlists_are_kept_for_a_later_run_when_the_course_is_saved_to_a_file(make_app, monkeypatch):
    registered = []
    monkeypatch.setattr(atexit, "register", registered.append)
    app = make_app(save_to_file=True)

    assert app.hls_temp_dir == app.paths.temp_dir / "hls"
    assert registered == []


def test_log_files_are_named_after_the_time_of_day_with_a_24_hour_hour(make_app, monkeypatch):
    """2 AM and 2 PM used to give the same name, and the files didn't sort by time."""
    two_in_the_afternoon = time.struct_time((2026, 12, 8, 14, 5, 6, 1, 342, -1))
    strftime = time.strftime
    monkeypatch.setattr(time, "strftime", lambda format, value=None: strftime(format, two_in_the_afternoon))
    app = make_app()

    assert app.log_file_path.name == "2026-12-08-14-05-06.log"


def test_the_log_goes_to_the_console_and_to_a_file(make_app):
    app = make_app(log_level_str="warning")

    handlers = app.logger.handlers
    assert [type(handler) for handler in handlers] == [logging.StreamHandler, logging.FileHandler]
    assert Path(handlers[1].baseFilename) == app.log_file_path
    assert app.logger.level == logging.WARNING


def test_curriculum_items_without_a_class_are_left_out_of_the_counts(make_app, curriculum, logs):
    app = make_app()
    app.course_data = curriculum
    app.course_id, app.course_title, app.course_slug, app.portal_name = (
        COURSE_ID,
        "Example Course",
        COURSE_SLUG,
        PORTAL_NAME,
    )
    app.course_data["results"] = app.course_data["results"] + [{"id": 1}, None, "not an item"]
    app.save_content_file()

    later = make_app(load_from_file=True)
    later.get_course_content()

    assert "> Successfully fetched 2 chapters and 5 lectures" in logs.text


def test_the_tools_the_app_ships_with_are_checked(make_app, monkeypatch):
    checked = []
    monkeypatch.setattr("udemy_downloader.Udemy.check_for_aria", lambda path: checked.append(path) or True)
    monkeypatch.setattr(
        "udemy_downloader.Udemy.check_for_ffmpeg", lambda path: checked.append(path) or (True, "ffmpeg version 7.1")
    )
    app = make_app(aria2c_path="tools/aria2c.exe", ffmpeg_path="tools/ffmpeg.exe")

    app.pre_check()

    assert checked == ["tools/aria2c.exe", "tools/ffmpeg.exe"]


# --- the sign in check ---------------------------------------------------------------------------------------

ME = ME_URL.format(portal_name="www")


@pytest.mark.parametrize(
    ("account", "name"),
    [
        (
            {"_class": "user", "id": 123, "title": "Ada L.", "display_name": "Ada Lovelace", "name": "Ada"},
            "Ada Lovelace",
        ),
        ({"_class": "user", "id": 123, "name": "Ada"}, "Ada"),
        ({"_class": "user", "id": 123, "title": "Ada L."}, "Ada L."),
    ],
)
def test_the_sign_in_check_gives_the_accounts_name(make_app, account, name):
    app = make_app(routes={ME: FakeResponse(json_data=account)})

    assert app.check_sign_in() == name
    assert app.fake_session.requests == [ME]


@pytest.mark.parametrize(
    "answer",
    [
        # what Udemy answers a visitor who isn't signed in
        FakeResponse(json_data={"_class": "user", "id": 0}),
        FakeResponse(status_code=401, json_data={"detail": "Authentication credentials were not provided."}),
        FakeResponse(status_code=403, text="<html>Sign in</html>"),
    ],
)
def test_the_sign_in_check_notices_a_visitor(make_app, answer):
    app = make_app(routes={ME: answer})

    with pytest.raises(NotSignedIn):
        app.check_sign_in()


def test_the_sign_in_check_asks_a_business_portal(make_app):
    me = ME_URL.format(portal_name="acme")
    app = make_app(routes={me: FakeResponse(json_data={"id": 1, "display_name": "Ada"})})
    app.config.course_url = "https://acme.udemy.com/course/example-course/"

    assert app.check_sign_in() == "Ada"


def test_the_sign_in_check_works_before_a_course_is_chosen(make_app):
    app = make_app(routes={ME: FakeResponse(json_data={"id": 1, "display_name": "Ada"})})
    app.config.course_url = ""

    assert app.check_sign_in() == "Ada"
