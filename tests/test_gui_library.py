"""Tests for persistent course history, watch progress, library scanning, and the local media server."""

from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from udemy_downloader.gui.library import (
    CourseHistoryStore,
    MediaServer,
    WatchProgressStore,
    scan_library,
    srt_to_webvtt,
)


def test_course_history_persists_and_normalizes_interrupted_runs(tmp_path):
    path = tmp_path / "courses.json"
    store = CourseHistoryStore(path)
    store.upsert({"id": "watercolor", "title": "Watercolor", "status": "downloading", "total_lectures": 10})
    store.upsert({"id": "sketching", "title": "Sketching", "status": "finished", "total_lectures": 5})

    # Re-opening normalizes any mid-flight run to stopped.
    reloaded = CourseHistoryStore(path)
    by_id = {c["id"]: c for c in reloaded.list()}
    assert by_id["watercolor"]["status"] == "stopped"
    assert by_id["sketching"]["status"] == "finished"

    assert reloaded.remove("sketching") is True
    assert [c["id"] for c in CourseHistoryStore(path).list()] == ["watercolor"]


def test_watch_progress_tracks_positions_and_auto_watched(tmp_path):
    path = tmp_path / "watch_progress.json"
    store = WatchProgressStore(path)
    store.save_progress("course-1", "ch1/001.mp4", 30.0, 100.0)
    assert store.get("course-1")["watched"] == []

    # Crossing 90% automatically marks the lecture as watched.
    store.save_progress("course-1", "ch1/001.mp4", 92.0, 100.0)
    assert store.get("course-1")["watched"] == ["ch1/001.mp4"]

    # Explicit toggle off works too.
    store.save_progress("course-1", "ch1/001.mp4", 92.0, 100.0, watched=False)
    assert WatchProgressStore(path).get("course-1")["watched"] == []


def test_scan_library_discovers_chapters_videos_and_captions(tmp_path):
    root = tmp_path / "Videos"
    course_dir = root / "python-bootcamp"
    ch1 = course_dir / "01 - Getting Started"
    ch1.mkdir(parents=True)
    (ch1 / "001 Welcome.mp4").write_bytes(b"fake-video-bytes")
    (ch1 / "001 Welcome.en.srt").write_text("1\n00:00:00,000 --> 00:00:02,000\nHello\n", encoding="utf-8")
    (ch1 / "002 Empty.mp4").write_bytes(b"")  # zero-byte incomplete file ignored

    history = [
        {
            "id": "python-bootcamp",
            "title": "Python Bootcamp",
            "folder": str(course_dir),
            "image": "data:image/png;base64,AA",
        }
    ]
    progress = {"python-bootcamp": {"watched": ["01 - Getting Started/001 Welcome.mp4"], "last_watched_at": 1000}}

    courses = scan_library([root], history, progress)
    assert len(courses) == 1
    course = courses[0]
    assert course["title"] == "Python Bootcamp"
    assert course["lecture_count"] == 1
    assert course["watched_count"] == 1
    assert course["chapters"][0]["title"] == "Getting Started"
    lecture = course["chapters"][0]["lectures"][0]
    assert lecture["title"] == "001 Welcome"
    assert lecture["captions"][0]["lang"] == "en"


def test_srt_to_webvtt_converts_timestamps():
    srt = "1\n00:00:01,250 --> 00:00:04,500\nHello world\n"
    vtt = srt_to_webvtt(srt)
    assert vtt.startswith("WEBVTT\n\n")
    assert "00:00:01.250 --> 00:00:04.500" in vtt


def test_media_server_serves_ranges_converts_srt_and_blocks_outside_files(tmp_path):
    allowed = tmp_path / "library"
    allowed.mkdir()
    video = allowed / "lesson.mp4"
    video.write_bytes(b"0123456789abcdef")
    caption = allowed / "lesson.en.srt"
    caption.write_text("1\n00:00:00,500 --> 00:00:02,000\nHi there\n", encoding="utf-8")
    secret = tmp_path / "secret.txt"
    secret.write_text("nope", encoding="utf-8")

    server = MediaServer([allowed])
    try:
        video_url = server.url_for(video)
        req = Request(video_url, headers={"Range": "bytes=4-9"})
        with urlopen(req, timeout=5) as resp:
            assert resp.status == 206
            assert resp.read() == b"456789"
            assert resp.headers["Content-Range"] == "bytes 4-9/16"

        srt_url = server.url_for(caption)
        with urlopen(srt_url, timeout=5) as resp:
            assert resp.status == 200
            assert "text/vtt" in resp.headers["Content-Type"]
            body = resp.read().decode("utf-8")
            assert body.startswith("WEBVTT")
            assert "00:00:00.500 --> 00:00:02.000" in body

        # Outside root is rejected with 403
        outside_url = server.url_for(secret)
        with pytest.raises(HTTPError) as exc:
            urlopen(outside_url, timeout=5)
        assert exc.value.code == 403

        # Bad token is rejected with 403
        bad_token_url = video_url.replace("token=", "token=wrong-")
        with pytest.raises(HTTPError) as exc:
            urlopen(bad_token_url, timeout=5)
        assert exc.value.code == 403
    finally:
        server.stop()
