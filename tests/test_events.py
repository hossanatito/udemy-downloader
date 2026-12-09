"""Tests for what a whole run reports to the desktop app, and for stopping and pausing it between lectures."""

import threading
import time

import pytest

from udemy_downloader.control import RunControl
from udemy_downloader.errors import Cancelled
from udemy_downloader.events import FileProgress, LectureFinished, LectureStarted, RunFinished

from helpers import CHAPTER_ONE, CHAPTER_TWO, names, run


def finished(events):
    return [(e.lecture_title, e.result) for e in events if isinstance(e, LectureFinished)]


# --- events --------------------------------------------------------------------------------------------------


def test_a_run_reports_each_lecture_and_the_end(make_app, parsed_course, fake_aria2):
    events = []
    app = make_app(on_event=events.append)

    run(app, parsed_course)

    started = [e for e in events if isinstance(e, LectureStarted)]
    assert [(e.chapter_index, e.lecture_index, e.lecture_title) for e in started] == [
        (1, 1, "001 Welcome"),
        (1, 2, "002 Course slides"),
        (1, 3, "003 Reading - the big picture"),
        (5, 1, "001 Encrypted lecture"),
        (5, 2, "002 No captions"),
    ]
    assert {e.total_lectures for e in started} == {8}
    assert finished(events) == [
        ("001 Welcome", "downloaded"),
        # a lecture that is only slides has nothing to save without --download-assets
        ("002 Course slides", "skipped"),
        ("003 Reading - the big picture", "downloaded"),
        ("001 Encrypted lecture", "downloaded"),
        ("002 No captions", "downloaded"),
    ]
    # each lecture starts, then finishes, before the next one starts
    kinds = [type(e).__name__ for e in events]
    assert kinds == ["LectureStarted", "LectureFinished"] * 5 + ["RunFinished"]
    assert events[-1] == RunFinished(downloaded=4, already_present=0, failed=[], skipped_protected=[])


def test_quizzes_are_reported_when_they_are_downloaded(make_app, parsed_course, fake_aria2):
    events = []
    app = make_app(on_event=events.append, download_quizzes=True)

    run(app, parsed_course)
    run(app, parsed_course)

    second_run = finished(events)[8:]
    assert second_run[-3:] == [
        ("003 Chapter quiz", "already_present"),
        ("004 Practice assignment", "already_present"),
        ("005 Role play - kickoff", "already_present"),
    ]


def test_a_lecture_with_a_failed_part_is_reported_with_what_failed(make_app, parsed_course, fake_aria2, monkeypatch):
    events = []
    app = make_app(on_event=events.append, download_captions=True)
    monkeypatch.setattr(app.downloader, "download_caption", lambda *args, **kwargs: False)

    run(app, parsed_course)

    welcome = next(e for e in events if isinstance(e, LectureFinished) and e.lecture_title == "001 Welcome")
    # the video was saved, but the lecture isn't complete
    assert welcome.result == "failed"
    assert welcome.problems == ["001 Welcome (caption: en)"]
    assert events[-1].failed == ["001 Welcome (caption: en)", "001 Encrypted lecture (caption: en)"]


def test_the_progress_of_each_file_is_passed_on(make_app, parsed_course, monkeypatch):
    events = []
    app = make_app(on_event=events.append)

    def download(url, file_dir, filename, **kwargs):
        # what run_logged does with aria2c's readout
        app.control.emit(FileProgress(label=filename, percent=50.0))
        (file_dir / filename).write_bytes(b"video")
        return 0

    monkeypatch.setattr("udemy_downloader.downloader.download_aria", download)

    run(app, parsed_course)

    assert [e.label for e in events if isinstance(e, FileProgress)] == ["001 Welcome.mp4", "002 No captions.mp4"]


def test_udemy_uses_the_control_it_is_given(make_app):
    control = RunControl()

    assert make_app(control=control).control is control


# --- stopping ------------------------------------------------------------------------------------------------


def test_a_run_stopped_between_lectures_keeps_what_it_saved(make_app, parsed_course, fake_aria2, logs):
    events = []
    app = make_app()

    def on_event(event):
        events.append(event)
        if isinstance(event, LectureFinished) and event.lecture_title == "001 Welcome":
            app.control.cancel()

    app.control.on_event = on_event

    with pytest.raises(Cancelled):
        course_dir = run(app, parsed_course)

    course_dir = app.download_dir / "example-course"
    assert names(course_dir / CHAPTER_ONE) == ["001 Welcome.mp4"]
    assert finished(events) == [("001 Welcome", "downloaded")]
    assert events[-1] == RunFinished(downloaded=1, already_present=0, failed=[], skipped_protected=[], cancelled=True)
    assert "Download stopped. Run it again to continue where it left off." in logs.text
    assert "> Finished: 1 downloaded, 0 already present, 0 failed" in logs.text


def test_a_run_stopped_during_a_download_is_not_reported_as_a_failure(make_app, parsed_course, monkeypatch):
    events = []
    app = make_app(on_event=events.append)

    def stopped(url, file_dir, filename, **kwargs):
        # what run_logged does when Stop ends aria2c
        app.control.cancel()
        raise Cancelled("stopped")

    monkeypatch.setattr("udemy_downloader.downloader.download_aria", stopped)

    with pytest.raises(Cancelled):
        run(app, parsed_course)

    assert finished(events) == [("001 Welcome", "cancelled")]
    assert app.summary["failed"] == []
    assert events[-1].cancelled is True


@pytest.mark.parametrize("where", ["asset", "caption", "quiz"])
def test_stopping_is_never_mistaken_for_a_failed_part(make_app, parsed_course, monkeypatch, where):
    """The parts of a lecture each catch their own errors so one broken file doesn't end the run: they must let a
    stop through."""
    app = make_app(download_assets=True, download_captions=True, download_quizzes=True, skip_lectures=True)

    def stopped(*args, **kwargs):
        raise Cancelled("stopped")

    monkeypatch.setattr("udemy_downloader.Udemy.download_aria", stopped if where == "asset" else lambda *a, **k: 0)
    monkeypatch.setattr(app.downloader, "download_caption", stopped if where == "caption" else lambda *a, **k: True)
    monkeypatch.setattr(app, "process_quiz", stopped)
    if where == "quiz":
        parsed_course = {**parsed_course, "chapters": parsed_course["chapters"][1:]}
        for lecture in parsed_course["chapters"][0]["lectures"]:
            lecture.pop("subtitles", None)

    with pytest.raises(Cancelled):
        run(app, parsed_course)

    assert app.summary["failed"] == []


# --- pausing -------------------------------------------------------------------------------------------------


def test_a_paused_run_waits_between_lectures_until_resumed(make_app, parsed_course, fake_aria2):
    times = {}
    app = make_app()

    def on_event(event):
        if isinstance(event, LectureFinished) and event.lecture_title == "001 Welcome":
            times["paused"] = time.monotonic()
            app.control.pause()
            threading.Timer(0.3, app.control.resume).start()
        if isinstance(event, LectureStarted) and event.lecture_title == "002 Course slides":
            times["next"] = time.monotonic()

    app.control.on_event = on_event

    run(app, parsed_course)

    assert times["next"] - times["paused"] >= 0.25
    assert app.summary["downloaded"] == 4


# --- protected lectures --------------------------------------------------------------------------------------


def test_protected_lectures_are_skipped_when_asked_to(make_app, parsed_course, fake_aria2, monkeypatch, logs):
    events = []
    app = make_app(on_event=events.append, skip_protected=True, download_captions=True)
    monkeypatch.setattr(app.downloader, "handle_segments", lambda *a, **k: pytest.fail("tried to download DRM"))

    course_dir = run(app, parsed_course)

    # its captions are not protected, so they are still saved
    assert names(course_dir / CHAPTER_TWO) == ["001 Encrypted lecture.en.srt", "002 No captions.mp4"]
    assert ("001 Encrypted lecture", "skipped_protected") in finished(events)
    assert app.summary["skipped_protected"] == ["001 Encrypted lecture"]
    assert app.summary["failed"] == []
    assert events[-1].skipped_protected == ["001 Encrypted lecture"]
    assert "Lecture '001 Encrypted lecture' is DRM protected, skipping it" in logs.text
    assert "> Finished: 3 downloaded, 0 already present, 0 failed, 1 skipped (DRM protected)" in logs.text


def test_protected_lectures_are_tried_by_default(make_app, parsed_course, fake_aria2):
    """The command line still downloads them with a device or keys."""
    app = make_app()

    course_dir = run(app, parsed_course)

    assert "001 Encrypted lecture.mp4" in names(course_dir / CHAPTER_TWO)
    assert app.summary["skipped_protected"] == []
