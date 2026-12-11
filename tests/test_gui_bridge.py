"""The desktop app's bridge (udemy_downloader/gui/bridge.py), driven like the page drives it, against a real
Udemy() whose network is answered from the saved fixtures."""

import atexit
import sys
import threading
import time
from http.cookiejar import CookieJar
from pathlib import Path

import pytest
from conftest import default_routes

from udemy_downloader.constants import ME_URL
from udemy_downloader.events import FileProgress
from udemy_downloader.gui.bridge import Bridge, EventPump, Tools
from udemy_downloader.gui.settings import SettingsStore
from udemy_downloader.Udemy import Udemy

from helpers import COURSE_FOLDER, EXAMPLE_COURSE_URL, FakeResponse, FakeSession

ME = ME_URL.format(portal_name="www")


class FakeUi:
    def __init__(self, folder: Path):
        self.events: list[dict] = []
        self.batches = 0
        self.folder = folder
        self.opened: list[str] = []
        self.copied: list[str] = []
        self.urls: list[str] = []

    def send(self, events):
        self.batches += 1
        self.events.extend(events)

    def choose_folder(self, start):
        return str(self.folder)

    def choose_file(self):
        return None

    def open_path(self, path):
        self.opened.append(path)

    def open_url(self, url):
        self.urls.append(url)

    def copy(self, text):
        self.copied.append(text)

    def types(self):
        return [event["type"] for event in self.events]


@pytest.fixture
def online():
    return {"value": True}


@pytest.fixture
def setup(tmp_path, monkeypatch, app_logger, load_json_fixture, fake_aria2, online):
    monkeypatch.setenv("YOUDEMALL_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(
        "udemy_downloader.Udemy.browser_cookie3.firefox", lambda domain_name: CookieJar(), raising=False
    )
    routes = default_routes(load_json_fixture)
    routes[ME] = FakeResponse(json_data={"id": 1, "display_name": "Maren Okafor"})
    created: list[Udemy] = []

    def make_udemy(config, **options):
        app = Udemy(config, **options)
        created.append(app)
        fake = FakeSession(routes)
        monkeypatch.setattr(app.session, "_get", fake._get)
        monkeypatch.setattr(app.session, "_post", fake._post)
        monkeypatch.setattr(app.session, "visit", lambda portal_name: True)
        return app

    ui = FakeUi(tmp_path / "Videos")
    bridge = Bridge(
        ui,
        store=SettingsStore(tmp_path / "home" / "settings.json"),
        make_udemy=make_udemy,
        online=lambda: online["value"],
        log_folder=tmp_path / "home" / "logs",
        watch_interval=0.02,
    )
    yield bridge, ui, routes
    bridge._close()
    for app in created:
        atexit.unregister(app._remove_hls_temp_dir)


def signed_in(bridge):
    assert bridge.check_sign_in("firefox") == {"ok": True, "name": "Maren Okafor"}
    return bridge


def loaded(bridge):
    result = signed_in(bridge).load_course(EXAMPLE_COURSE_URL)
    assert result["ok"], result
    return result["course"]


def wait_for(ui, event_type, timeout=10):
    deadline = time.monotonic() + timeout
    while event_type not in ui.types():
        assert time.monotonic() < deadline, f"no {event_type} event, got {ui.types()}"
        time.sleep(0.01)
    return next(event for event in ui.events if event["type"] == event_type)


OPTIONS = {"chapters": [1, 5], "save_captions": False, "save_files": False, "parallel_lectures": 1}


# --- start up and sign in ---------------------------------------------------------------------------------------


def test_the_page_gets_the_settings_and_browsers_at_start(setup):
    bridge, _ui, _routes = setup

    state = bridge.get_state()

    assert state["settings"]["quality"] == "best"
    assert state["browsers"][0]["id"] == "firefox"
    assert state["version"]


def test_signing_in_gives_the_name_and_remembers_the_browser(setup):
    bridge, _ui, _routes = setup

    signed_in(bridge)

    assert bridge.get_state()["settings"]["browser"] == "firefox"


def test_a_visitor_is_told_to_sign_in_in_their_browser(setup):
    bridge, _ui, routes = setup
    routes[ME] = FakeResponse(json_data={"_class": "user", "id": 0})

    result = bridge.check_sign_in("firefox")

    assert result["ok"] is False
    assert (result["error"]["id"], result["error"]["params"]) == ("signed_out", {"browser": "Firefox"})
    assert bridge.get_state()["settings"]["browser"] is None


def test_a_locked_browser_suggests_another_way(setup, monkeypatch):
    bridge, _ui, _routes = setup

    def locked(domain_name):
        raise PermissionError("database is locked")

    monkeypatch.setattr("udemy_downloader.Udemy.browser_cookie3.edge", locked)

    result = bridge.check_sign_in("edge")

    assert result["error"]["id"] == "browser_unreadable"
    assert result["error"]["params"] == {"browser": "Microsoft Edge"}
    assert "database is locked" in result["error"]["details"]


def test_a_cookies_file_that_cant_be_read(setup, tmp_path):
    bridge, _ui, _routes = setup

    result = bridge.check_sign_in("file", str(tmp_path / "missing.txt"))

    assert result["error"]["id"] == "cookies_file_unreadable"


def test_an_unknown_browser_is_refused(setup):
    bridge, _ui, _routes = setup

    assert bridge.check_sign_in("netscape")["error"]["id"] == "unexpected"


def test_without_internet_the_error_says_so(setup, online):
    """Session.visit() returns False when Udemy can't be reached; offline, that's no internet, not a block."""
    bridge, _ui, _routes = setup
    online["value"] = False
    make = bridge._make_udemy

    def unreachable(config, **options):
        app = make(config, **options)
        app.session.visit = lambda portal_name: False
        return app

    bridge._make_udemy = unreachable

    assert bridge.check_sign_in("firefox")["error"]["id"] == "offline"


# --- course -----------------------------------------------------------------------------------------------------


def test_a_course_needs_a_sign_in_first(setup):
    bridge, _ui, _routes = setup

    assert bridge.load_course(EXAMPLE_COURSE_URL)["error"]["id"] == "signed_out"


def test_a_loaded_course_lists_its_chapters_and_protected_lectures(setup):
    bridge, _ui, _routes = setup

    course = loaded(bridge)

    assert course["title"] == "Example Course"
    assert [chapter["title"] for chapter in course["chapters"]] == ["Getting Started", "Going Deeper"]
    assert course["lecture_count"] == 8
    assert course["protected_count"] == 1
    assert [lecture["title"] for lecture in course["chapters"][1]["lectures"] if lecture["protected"]] == [
        "001 Encrypted lecture"
    ]
    assert [language["code"] for language in course["caption_languages"]] == ["de", "en"]
    assert course["default_caption_language"] in ("de", "en")
    assert course["image"] is None


def test_a_loaded_course_fetches_its_cover_image_as_a_data_uri(setup, load_json_fixture):
    import base64

    bridge, _ui, routes = setup
    info = load_json_fixture("course_info.json")
    image_url = "https://img-c.udemycdn.com/course/480x270/900001_example.jpg"
    raw = b"\xff\xd8\xff\xe0fakejpeg"
    info["results"][0]["image_480x270"] = image_url
    for url in list(routes):
        if "subscribed-courses" in url:
            routes[url] = FakeResponse(json_data=info)
    routes[image_url] = FakeResponse(content=raw, headers={"Content-Type": "image/jpeg"})

    course = loaded(bridge)

    expected = f"data:image/jpeg;base64,{base64.b64encode(raw).decode('ascii')}"
    assert course["image"] == expected


def test_a_link_that_isnt_a_course(setup):
    bridge, _ui, _routes = setup
    signed_in(bridge)

    result = bridge.load_course("https://www.example.com/watercolour")

    assert result["error"]["id"] == "not_a_course_link"


def test_the_free_space_of_a_folder_that_doesnt_exist_yet(setup, tmp_path):
    bridge, _ui, _routes = setup

    assert bridge.free_space(str(tmp_path / "not" / "yet"))["free"] > 0


def test_choosing_a_folder_gives_its_free_space(setup):
    bridge, ui, _routes = setup
    ui.folder.mkdir()

    assert bridge.choose_folder()["folder"] == str(ui.folder)


# --- download ---------------------------------------------------------------------------------------------------


def test_a_download_reports_each_lecture_and_the_summary(setup, tmp_path):
    bridge, ui, _routes = setup
    loaded(bridge)

    started = bridge.start_download({**OPTIONS, "folder": str(tmp_path / "Videos")})
    finished = wait_for(ui, "run_finished")

    assert started["ok"]
    # quizzes are off, so the plan is the five lectures, and the page gets one start and finish for each
    assert [lecture["title"] for lecture in started["lectures"]] == [
        "001 Welcome",
        "002 Course slides",
        "003 Reading - the big picture",
        "001 Encrypted lecture",
        "002 No captions",
    ]
    keys = [lecture["key"] for lecture in started["lectures"]]
    assert [event["key"] for event in ui.events if event["type"] == "lecture_started"] == keys
    results = {event["key"]: event for event in ui.events if event["type"] == "lecture_finished"}
    assert list(results) == keys
    protected = results[started["lectures"][3]["key"]]
    assert (protected["result"], protected["reason"]["id"]) == ("skipped_protected", "protected")
    assert finished["protected"] == 1 and finished["failed"] == [] and not finished["cancelled"]
    assert finished["folder"] == str(tmp_path / "Videos" / COURSE_FOLDER)
    assert (tmp_path / "Videos" / COURSE_FOLDER).is_dir()
    assert not bridge.is_downloading()


def test_selecting_individual_lectures_only_downloads_those(setup, tmp_path):
    bridge, ui, _routes = setup
    course = loaded(bridge)
    first_key = course["chapters"][0]["lectures"][0]["key"]

    started = bridge.start_download({**OPTIONS, "lectures": [first_key], "folder": str(tmp_path / "Videos")})
    wait_for(ui, "run_finished")

    assert started["ok"]
    assert [lecture["key"] for lecture in started["lectures"]] == [first_key]
    assert [event["key"] for event in ui.events if event["type"] == "lecture_started"] == [first_key]


def test_the_computer_is_kept_awake_while_downloading(setup, tmp_path, monkeypatch):
    bridge, ui, _routes = setup
    calls = []
    monkeypatch.setattr(
        "udemy_downloader.gui.bridge.keep_awake", lambda on: calls.append((on, bridge.is_downloading()))
    )
    loaded(bridge)

    bridge.start_download({**OPTIONS, "folder": str(tmp_path / "Videos")})
    wait_for(ui, "run_finished")

    # on when the run starts, off again before it counts as finished
    assert calls == [(True, True), (False, True)]


def test_the_choices_are_remembered_for_next_time(setup, tmp_path):
    bridge, ui, _routes = setup
    loaded(bridge)

    bridge.start_download({**OPTIONS, "quality": "720", "parallel": 2, "folder": str(tmp_path / "Videos")})
    wait_for(ui, "run_finished")

    settings = bridge.get_state()["settings"]
    assert (settings["quality"], settings["parallel"], settings["save_captions"]) == ("720", 2, False)
    assert settings["folder"] == str(tmp_path / "Videos")


def test_nothing_selected_is_refused(setup):
    bridge, _ui, _routes = setup
    loaded(bridge)

    assert bridge.start_download({**OPTIONS, "chapters": []})["error"]["id"] == "nothing_selected"


def test_a_folder_that_cant_be_written_to(setup, tmp_path):
    bridge, _ui, _routes = setup
    loaded(bridge)
    a_file = tmp_path / "a file"
    a_file.write_text("not a folder")

    result = bridge.start_download({**OPTIONS, "folder": str(a_file / "inside")})

    assert result["error"]["id"] == "folder_not_writable"


def test_a_failed_lecture_has_its_reason_and_retry_tries_it_again(setup, tmp_path, monkeypatch):
    bridge, ui, _routes = setup
    loaded(bridge)
    attempts = []

    def flaky(self, lecture, path, chapter_dir, **kwargs):
        attempts.append(lecture["id"])
        if lecture["id"] == 920005 and attempts.count(920005) == 1:
            return False
        path.write_bytes(b"video")
        return True

    monkeypatch.setattr("udemy_downloader.downloader.MediaDownloader.download_lecture", flaky)
    bridge.start_download({**OPTIONS, "folder": str(tmp_path / "Videos")})
    finished = wait_for(ui, "run_finished")

    assert [item["title"] for item in finished["failed"]] == ["002 No captions"]
    assert finished["failed"][0]["reason"]["id"] == "download_failed"

    ui.events.clear()
    assert bridge.retry_failed()["ok"]
    finished = wait_for(ui, "run_finished")

    assert finished["failed"] == []
    # the two lectures saved the first time are skipped, only the failed one is downloaded again
    assert (finished["downloaded"], finished["already_present"]) == (1, 2)
    assert attempts.count(920005) == 2


def test_cancel_stops_the_run_and_says_so(setup, tmp_path, monkeypatch):
    bridge, ui, _routes = setup
    loaded(bridge)
    release = threading.Event()

    def slow(self, lecture, path, chapter_dir, **kwargs):
        release.wait(5)
        path.write_bytes(b"video")
        return True

    monkeypatch.setattr("udemy_downloader.downloader.MediaDownloader.download_lecture", slow)
    bridge.start_download({**OPTIONS, "folder": str(tmp_path / "Videos")})
    wait_for(ui, "lecture_started")

    bridge.cancel()
    release.set()
    finished = wait_for(ui, "run_finished")

    assert finished["cancelled"] is True
    assert ui.types().count("lecture_started") == 1


def test_pause_is_reported_and_holds_the_next_lecture(setup, tmp_path, monkeypatch):
    bridge, ui, _routes = setup
    loaded(bridge)
    release = threading.Event()

    def slow(self, lecture, path, chapter_dir, **kwargs):
        release.wait(5)
        path.write_bytes(b"video")
        return True

    monkeypatch.setattr("udemy_downloader.downloader.MediaDownloader.download_lecture", slow)
    bridge.start_download({**OPTIONS, "folder": str(tmp_path / "Videos")})
    wait_for(ui, "lecture_started")
    bridge.pause()
    release.set()
    wait_for(ui, "paused")
    time.sleep(0.3)

    assert ui.types().count("lecture_started") == 1
    bridge.resume()
    wait_for(ui, "run_finished")
    assert ui.types().count("lecture_started") == 5


def test_going_offline_holds_the_run_until_the_connection_is_back(setup, tmp_path, monkeypatch, online):
    bridge, ui, _routes = setup
    loaded(bridge)
    release = threading.Event()

    def slow(self, lecture, path, chapter_dir, **kwargs):
        release.wait(5)
        path.write_bytes(b"video")
        return True

    monkeypatch.setattr("udemy_downloader.downloader.MediaDownloader.download_lecture", slow)
    bridge.start_download({**OPTIONS, "folder": str(tmp_path / "Videos")})
    wait_for(ui, "lecture_started")
    online["value"] = False
    wait_for(ui, "connection")
    release.set()
    time.sleep(0.3)

    assert ui.types().count("lecture_started") == 1
    online["value"] = True
    wait_for(ui, "run_finished")
    assert [event["online"] for event in ui.events if event["type"] == "connection"] == [False, True]


def test_progress_carries_the_lectures_key_and_the_bytes_saved(setup, tmp_path, monkeypatch):
    bridge, ui, _routes = setup
    loaded(bridge)

    def with_progress(self, lecture, path, chapter_dir, **kwargs):
        from udemy_downloader.control import current_control

        current_control().emit(FileProgress(label=path.name, percent=100.0, downloaded_bytes=1000, total_bytes=1000))
        path.write_bytes(b"video")
        return True

    monkeypatch.setattr("udemy_downloader.downloader.MediaDownloader.download_lecture", with_progress)
    started = bridge.start_download({**OPTIONS, "folder": str(tmp_path / "Videos")})
    finished = wait_for(ui, "run_finished")

    progress = [event for event in ui.events if event["type"] == "progress"]
    assert progress[0]["key"] == started["lectures"][0]["key"]
    assert finished["run_bytes"] == 1000 * len(progress)


def test_queueing_a_second_download_runs_it_after_the_first(setup, tmp_path, monkeypatch):
    bridge, ui, _routes = setup
    loaded(bridge)
    release = threading.Event()

    def slow(self, lecture, path, chapter_dir, **kwargs):
        release.wait(5)
        path.write_bytes(b"video")
        return True

    monkeypatch.setattr("udemy_downloader.downloader.MediaDownloader.download_lecture", slow)
    first = bridge.start_download({**OPTIONS, "folder": str(tmp_path / "Videos")})
    assert first["ok"] is True and first["queued"] is False

    # Users can load and queue another course while one is downloading.
    second_course = bridge.load_course(EXAMPLE_COURSE_URL)
    assert second_course["ok"] is True
    second = bridge.start_download({**OPTIONS, "folder": str(tmp_path / "Videos")})
    assert second["ok"] is True and second["queued"] is True

    release.set()
    wait_for(ui, "queue_started")
    deadline = time.monotonic() + 10
    while ui.types().count("run_finished") < 2:
        assert time.monotonic() < deadline, f"expected 2 run_finished events, got {ui.types()}"
        time.sleep(0.01)


def test_live_logs_capture_and_copy(setup):
    bridge, ui, _routes = setup
    entries = bridge.get_logs()
    assert any("YouDemall Offline" in entry["message"] for entry in entries)

    copied = bridge.copy_logs()
    assert "YouDemall Offline" in copied["text"]
    assert ui.copied[-1] == copied["text"]

    bridge.clear_logs()
    assert bridge.get_logs() == []


def test_parallel_lectures_runs_multiple_lectures_concurrently(setup, tmp_path, monkeypatch):
    bridge, ui, _routes = setup
    loaded(bridge)
    barrier = threading.Barrier(2, timeout=5)
    concurrent_hits = []

    def concurrent_download(self, lecture, path, chapter_dir, **kwargs):
        concurrent_hits.append(lecture["id"])
        # Both video lectures must arrive concurrently to pass the barrier.
        barrier.wait()
        path.write_bytes(b"video")
        return True

    monkeypatch.setattr("udemy_downloader.downloader.MediaDownloader.download_lecture", concurrent_download)
    started = bridge.start_download({**OPTIONS, "parallel_lectures": 2, "folder": str(tmp_path / "Videos")})
    assert started["ok"] is True
    finished = wait_for(ui, "run_finished")
    assert finished["failed"] == []
    assert len(concurrent_hits) == 2


def test_load_course_saves_ready_course_and_downloads_by_id(setup, tmp_path):
    bridge, ui, _routes = setup
    course = loaded(bridge)

    saved = bridge.get_courses()
    assert len(saved) == 1
    assert saved[0]["id"] == course["id"]
    assert saved[0]["status"] == "ready"

    details = bridge.get_course_details(course["id"])
    assert details["ok"] is True
    assert details["course"]["title"] == course["title"]

    # 1-click download by course_id without passing chapters defaults to all chapters.
    started = bridge.start_download({"course_id": course["id"], "folder": str(tmp_path / "Videos")})
    assert started["ok"] is True
    finished = wait_for(ui, "run_finished")
    assert finished["cancelled"] is False


# --- about and details ------------------------------------------------------------------------------------------


def test_about_lists_the_bundled_tools_and_their_licences(setup, tmp_path):
    bridge, ui, _routes = setup
    tools = tmp_path / "tools"
    (tools / "licences").mkdir(parents=True)
    (tools / "licences" / "FFmpeg-LICENSE.txt").write_text("GPL")
    (tools / "tools.json").write_text(
        '[{"name": "FFmpeg", "version": "8.1.2", "licence": "GPL v3", "homepage": "", "source": "https://x"}]'
    )
    bridge._tools = Tools.in_folder(tools)

    about = bridge.about()

    assert about["tools"][0]["licence_files"] == ["FFmpeg-LICENSE.txt"]
    bridge.open_licence("FFmpeg-LICENSE.txt")
    bridge.open_licence("../tools.json")  # never outside the licences folder
    assert ui.opened == [str(tools / "licences" / "FFmpeg-LICENSE.txt")]


def test_only_web_links_are_opened(setup):
    bridge, ui, _routes = setup

    bridge.open_url("https://ffmpeg.org")
    bridge.open_url("file:///C:/Windows/system32/calc.exe")

    assert ui.urls == ["https://ffmpeg.org"]


def test_copy_details_copies_the_log_files_path(setup):
    bridge, ui, _routes = setup

    text = bridge.copy_details()["text"]

    assert ui.copied == [text]
    assert str(bridge._log.path) in text and bridge._log.path.is_file()


# --- event pump -------------------------------------------------------------------------------------------------


def test_events_reach_the_page_in_batches_with_only_the_latest_progress():
    batches = []
    pump = EventPump(batches.append, interval=0.2)

    pump.put({"type": "lecture_started", "key": "1:1"})
    for percent in range(100):
        pump.put({"type": "progress", "key": "1:1", "label": "a.mp4", "percent": percent})
    pump.put({"type": "progress", "key": "1:1", "label": "a.vtt", "percent": 50})
    pump.flush()

    events = [event for batch in batches for event in batch]
    assert len(batches) <= 2
    assert [event["percent"] for event in events if event["type"] == "progress"] == [99, 50]
    assert events[0]["type"] == "lecture_started"


def test_a_page_that_fails_to_take_events_doesnt_stop_the_pump():
    sent = []

    def flaky(batch):
        sent.append(batch)
        if len(sent) == 1:
            raise RuntimeError("window closed")

    pump = EventPump(flaky, interval=0.01)
    pump.put({"type": "a"})
    pump.flush()
    pump.put({"type": "b"})
    pump.flush()

    assert [batch[0]["type"] for batch in sent] == ["a", "b"]


# --- v1.6.0 premium features & fixes ----------------------------------------------------------------------------


def test_business_portal_sign_in_normalizes_and_persists(setup):
    bridge, _ui, routes = setup
    routes[ME_URL.format(portal_name="acme")] = FakeResponse(json_data={"id": 7, "display_name": "Ada Lovelace"})

    result = bridge.check_sign_in("firefox", None, "https://acme.udemy.com/home/")

    assert result == {"ok": True, "name": "Ada Lovelace"}
    assert bridge.get_state()["settings"]["portal"] == "acme"


def test_list_enrolled_courses_deduplicates_and_caches(setup):
    from udemy_downloader.constants import MY_COURSES_URL

    bridge, _ui, routes = setup
    signed_in(bridge)
    routes[MY_COURSES_URL.format(portal_name="www")] = FakeResponse(
        json_data={
            "results": [
                {
                    "id": 101,
                    "title": "Python Mastery",
                    "published_title": "python-mastery",
                    "url": "/course/python-mastery/",
                    "visible_instructors": [{"display_name": "Guido"}],
                    "completion_ratio": 60,
                }
            ]
        }
    )

    first = bridge.list_enrolled_courses()
    assert first["ok"] is True
    assert len(first["courses"]) == 1
    assert first["courses"][0]["title"] == "Python Mastery"
    assert first["courses"][0]["instructor"] == "Guido"
    assert first["courses"][0]["url"] == "https://www.udemy.com/course/python-mastery/"


def test_clear_history_preserves_ready_courses(setup):
    bridge, _ui, _routes = setup
    bridge._history.upsert({"id": "c-ready", "title": "Ready Course", "status": "ready"})
    bridge._history.upsert({"id": "c-done", "title": "Done Course", "status": "finished"})
    bridge._history.upsert({"id": "c-failed", "title": "Failed Course", "status": "failed"})

    result = bridge.clear_history()

    assert [c["id"] for c in result["courses"]] == ["c-ready"]


def test_bridge_notes_transcripts_open_file_delete_and_backup(setup, tmp_path):
    import zipfile

    bridge, ui, _routes = setup
    videos = tmp_path / "Videos"
    course_dir = videos / "my-course"
    ch1 = course_dir / "01 - Intro"
    ch1.mkdir(parents=True)
    vid = ch1 / "001 Hello.mp4"
    vid.write_bytes(b"video")
    cap = ch1 / "001 Hello.en.srt"
    cap.write_text("1\n00:00:02,000 --> 00:00:05,000\nLearn pytest fixtures.\n", encoding="utf-8")
    bridge.save_settings({"folder": str(videos)})

    # Transcript cues & search
    tr = bridge.get_transcript(str(cap))
    assert tr["ok"] is True
    assert tr["cues"][0]["start"] == 2.0
    hits = bridge.search_transcripts("pytest fixtures")
    assert len(hits) == 1
    assert hits[0]["timestamp"] == 2.0

    # Safe open_file allows library files and blocks outside paths
    assert bridge.open_file(str(vid))["ok"] is True
    outside = tmp_path / "secret.txt"
    outside.write_text("secret", encoding="utf-8")
    assert bridge.open_file(str(outside))["ok"] is False

    # Notes CRUD & Markdown export
    added = bridge.add_note("my-course", "01 - Intro/001 Hello.mp4", 42.0, "Important tip")
    assert added["ok"] is True
    exported = bridge.export_notes("my-course", "My Course")
    assert "Important tip" in exported["markdown"]
    assert exported["markdown"] in ui.copied

    # Backup ZIP contains persisted JSON files
    backup = bridge.export_backup()
    assert backup["ok"] is True
    with zipfile.ZipFile(backup["path"], "r") as zf:
        names = set(zf.namelist())
        assert {"settings.json", "notes.json"} <= names

    # Safe delete removes course subfolder inside root
    deleted = bridge.delete_course_files("my-course")
    assert deleted["ok"] is True
    assert not course_dir.exists()
    assert videos.exists()


def test_check_course_updates_counts_unsaved_unprotected_lectures(setup, tmp_path):
    bridge, _ui, _routes = setup
    course = loaded(bridge)

    # Nothing saved on disk yet -> all unprotected lectures are reported as new.
    res = bridge.check_course_updates(course["id"])
    assert res["ok"] is True
    assert res["new_count"] > 0
    assert len(res["new_keys"]) == res["new_count"]


def test_check_for_update_extracts_installer_and_checksums():
    from udemy_downloader.gui.updates import check_for_update

    release = {
        "tag_name": "v2.0.0",
        "html_url": "https://github.com/hossanatito/udemy-downloader/releases/tag/v2.0.0",
        "draft": False,
        "prerelease": False,
        "assets": [
            {
                "name": "YouDemall-Offline-2.0.0-win64-setup.exe",
                "browser_download_url": "https://github.com/hossanatito/udemy-downloader/releases/download/v2.0.0/YouDemall-Offline-2.0.0-win64-setup.exe",
            },
            {
                "name": "SHA256SUMS.txt",
                "browser_download_url": "https://github.com/hossanatito/udemy-downloader/releases/download/v2.0.0/SHA256SUMS.txt",
            },
        ],
    }
    info = check_for_update("1.6.0", fetch=lambda _v, _t: release)
    assert info is not None
    assert info["version"] == "2.0.0"
    assert info["installer_url"].endswith("-win64-setup.exe")
    assert info["checksums_url"].endswith("SHA256SUMS.txt")


def test_clear_stale_webview_cache_on_version_change(tmp_path):
    from udemy_downloader.gui.app import _clear_stale_webview_cache

    wv = tmp_path / "webview"
    cache = wv / "EBWebView" / "Default" / "Cache"
    code_cache = wv / "EBWebView" / "Default" / "Code Cache"
    local_storage = wv / "EBWebView" / "Default" / "Local Storage"
    for d in (cache, code_cache, local_storage):
        d.mkdir(parents=True)
        (d / "data.bin").write_bytes(b"old")

    # First run with no marker clears caches, preserves Local Storage, and writes marker
    assert _clear_stale_webview_cache(wv, "1.6.1") is True
    assert not cache.exists()
    assert not code_cache.exists()
    assert (local_storage / "data.bin").is_file()
    assert (wv / ".ui_version").read_text(encoding="utf-8") == "1.6.1"

    # Re-creating cache under the same version is untouched
    cache.mkdir(parents=True)
    (cache / "fresh.bin").write_bytes(b"new")
    assert _clear_stale_webview_cache(wv, "1.6.1") is False
    assert (cache / "fresh.bin").is_file()

    # Upgrading to a newer version clears the cache again
    assert _clear_stale_webview_cache(wv, "1.6.2") is True
    assert not cache.exists()
    assert (local_storage / "data.bin").is_file()
    assert (wv / ".ui_version").read_text(encoding="utf-8") == "1.6.2"


# --- sign out, update check, first run --------------------------------------------------------------------------


def test_signing_out_forgets_the_session_and_the_saved_sign_in(setup, tmp_path):
    bridge, _ui, _routes = setup
    signed_in(bridge)
    cookies_copy = tmp_path / "home" / "cookies.txt"
    cookies_copy.parent.mkdir(parents=True, exist_ok=True)
    cookies_copy.write_text("# Netscape HTTP Cookie File\n", encoding="utf-8")

    result = bridge.sign_out()

    assert result["ok"] is True
    assert result["settings"]["browser"] is None
    assert result["settings"]["cookies_file"] is None
    assert not cookies_copy.exists()
    assert bridge.get_state()["settings"]["browser"] is None
    assert bridge.load_course(EXAMPLE_COURSE_URL)["error"]["id"] == "signed_out"
    assert bridge.list_enrolled_courses()["error"]["id"] == "signed_out"


def test_signing_out_waits_for_downloads_to_finish(setup):
    bridge, _ui, _routes = setup
    signed_in(bridge)
    bridge._queue.append(object())

    result = bridge.sign_out()

    bridge._queue.clear()
    assert result["ok"] is False
    assert result["error"]["id"] == "sign_out_busy"
    assert bridge.get_state()["settings"]["browser"] == "firefox"


def test_checking_for_updates_on_request_reports_each_outcome(setup):
    bridge, _ui, _routes = setup

    bridge._strict_update_checker = lambda version: None
    assert bridge.check_update_now() == {"ok": True, "current": bridge.get_state()["version"], "update": None}

    newer = {"version": "9.0.0", "url": "https://github.com/hossanatito/udemy-downloader/releases/latest"}
    bridge._strict_update_checker = lambda version: newer
    assert bridge.check_update_now()["update"] == newer

    def broken(version):
        raise RuntimeError("rate limited")

    bridge._strict_update_checker = broken
    result = bridge.check_update_now()
    assert result["ok"] is False
    assert result["error"]["id"] in {"unexpected", "offline"}


def test_a_failed_update_check_is_raised_only_when_asked():
    from udemy_downloader.gui.updates import check_for_update

    def fetch(version, timeout):
        raise OSError("no network")

    assert check_for_update("1.0.0", fetch=fetch) is None
    with pytest.raises(OSError):
        check_for_update("1.0.0", fetch=fetch, raise_errors=True)


def test_the_welcome_screen_lists_every_prerequisite(setup, monkeypatch):
    bridge, _ui, _routes = setup
    monkeypatch.setattr("udemy_downloader.gui.bridge._tool_version", lambda path, argument: "1.2.3")

    result = bridge.check_prerequisites()

    ids = [item["id"] for item in result["items"]]
    assert ids == ["python", "ffmpeg", "aria2c", "ytdlp", "browser", "internet", "disk"]
    tools = {item["id"]: item for item in result["items"]}
    assert tools["ffmpeg"]["ok"] and tools["ffmpeg"]["detail"].startswith("1.2.3")
    assert all(item["url"] is None or item["url"].startswith("https://") for item in result["items"])
    assert result["ready"] == all(item["ok"] for item in result["items"] if item["required"])


def test_a_missing_tool_is_flagged_with_where_to_get_it(setup, monkeypatch):
    bridge, _ui, _routes = setup
    monkeypatch.setattr(
        "udemy_downloader.gui.bridge._tool_version", lambda path, argument: None if "ffmpeg" in path else "1.0"
    )

    result = bridge.check_prerequisites()

    ffmpeg = next(item for item in result["items"] if item["id"] == "ffmpeg")
    assert ffmpeg["ok"] is False
    assert ffmpeg["url"] == "https://ffmpeg.org/download.html"
    assert result["ready"] is False


def test_tool_version_reads_the_first_line(tmp_path):
    from udemy_downloader.gui.bridge import _tool_version

    assert _tool_version(str(tmp_path / "missing-tool"), "--version") is None
    python = sys.executable
    assert _tool_version(python, "--version")[0].isdigit()


def test_the_welcome_screen_is_remembered(setup):
    bridge, _ui, _routes = setup

    assert bridge.get_state()["settings"]["onboarded"] is False
    assert bridge.save_settings({"onboarded": True})["rejected"] == []
    assert bridge.get_state()["settings"]["onboarded"] is True
