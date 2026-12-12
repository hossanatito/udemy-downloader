"""Tests for persistent course history, watch progress, library scanning, and the local media server."""

from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from udemy_downloader.gui.library import (
    CourseHistoryStore,
    MediaServer,
    NotesStore,
    WatchProgressStore,
    parse_transcript_cues,
    scan_library,
    search_library_transcripts,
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
    assert lecture["kind"] == "video"
    assert lecture["captions"][0]["lang"] == "en"


def _course(folder, chapters):
    for chapter, lectures in chapters.items():
        (folder / chapter).mkdir(parents=True)
        for lecture in lectures:
            (folder / chapter / f"{lecture}.mp4").write_bytes(b"fake-video-bytes")
    return folder


def test_chapter_folders_never_show_as_courses_of_their_own(tmp_path):
    # the bridge passes each tracked course folder as a root too, so the media server can serve it
    root = tmp_path / "Videos"
    postman = _course(
        root / "mastering-postman",
        {"01 - Scripting in Postman": ["001 Intro", "002 Tests"], "02 - Working with Collection": ["001 Runs"]},
    )
    other = _course(root / "sketching", {"01 - Lines": ["001 Pencil"]})
    history = [{"id": "postman", "title": "Mastering Postman", "folder": str(postman)}]

    courses = scan_library([root, postman], history, {})

    assert sorted(course["title"] for course in courses) == ["Mastering Postman", "sketching"]
    postman_course = next(course for course in courses if course["id"] == "postman")
    assert [chapter["title"] for chapter in postman_course["chapters"]] == [
        "Scripting in Postman",
        "Working with Collection",
    ]
    assert postman_course["lecture_count"] == 3
    assert next(course for course in courses if course["title"] == "sketching")["lecture_count"] == 1
    assert other.is_dir()


def test_an_added_folder_that_is_one_course_shows_as_one_course(tmp_path):
    course_dir = _course(tmp_path / "Downloads" / "api-testing", {"01 - Basics": ["001 A"], "02 - Auth": ["001 B"]})

    courses = scan_library([course_dir], [], {})

    assert len(courses) == 1
    assert courses[0]["title"] == "Api Testing"
    assert courses[0]["lecture_count"] == 2


def test_a_course_folder_used_as_the_download_folder_is_still_one_course(tmp_path):
    course_dir = _course(tmp_path / "postman", {"01 - Basics": ["001 A"], "02 - Auth": ["001 B"]})
    history = [{"id": "postman", "title": "Postman", "folder": str(course_dir)}]

    courses = scan_library([course_dir, course_dir / "01 - Basics"], history, {})

    assert [course["title"] for course in courses] == ["Postman"]


def test_scan_library_indexes_html_articles_resources_and_transcript_search(tmp_path):
    root = tmp_path / "Videos"
    course_dir = root / "docker-deep-dive"
    ch1 = course_dir / "01 - Basics"
    ch1.mkdir(parents=True)
    (ch1 / "001 Intro.mp4").write_bytes(b"video-data")
    (ch1 / "001 Intro.en.vtt").write_text(
        "WEBVTT\n\n00:00:01.000 --> 00:00:04.500\nWelcome to Docker volumes.\n\n00:01:05.000 --> 00:01:09.000\nBind mounts vs named volumes.\n",
        encoding="utf-8",
    )
    (ch1 / "002 Cheat Sheet.html").write_text("<h1>Cheat Sheet</h1>", encoding="utf-8")
    (ch1 / "slides.pdf").write_bytes(b"%PDF-1.4 fake")

    courses = scan_library([root], [], {})
    assert len(courses) == 1
    ch = courses[0]["chapters"][0]
    assert [(lec["title"], lec["kind"]) for lec in ch["lectures"]] == [
        ("001 Intro", "video"),
        ("002 Cheat Sheet", "article"),
    ]
    assert len(ch["resources"]) == 1
    assert ch["resources"][0]["name"] == "slides.pdf"
    assert ch["resources"][0]["ext"] == "PDF"

    cues = parse_transcript_cues(ch1 / "001 Intro.en.vtt")
    assert len(cues) == 2
    assert cues[1]["start"] == 65.0
    assert "named volumes" in cues[1]["text"]

    hits = search_library_transcripts(courses, "named volumes")
    assert len(hits) == 1
    assert hits[0]["match_in"] == "transcript"
    assert hits[0]["timestamp"] == 65.0
    assert hits[0]["lecture_id"] == "01 - Basics/001 Intro.mp4"


def test_notes_store_adds_sorts_deletes_and_exports_markdown(tmp_path):
    store = NotesStore(tmp_path / "notes.json")
    n2 = store.add_note("course-a", "01/001 Intro.mp4", 95.0, "Check the config file")
    n1 = store.add_note("course-a", "01/001 Intro.mp4", 12.5, "Great diagram")

    notes = store.get_course_notes("course-a")["01/001 Intro.mp4"]
    assert [n["id"] for n in notes] == [n1["id"], n2["id"]]

    md = store.export_markdown("course-a", "Docker Deep Dive")
    assert "# Docker Deep Dive - Study Notes" in md
    assert "- **[00:12]** Great diagram" in md
    assert "- **[01:35]** Check the config file" in md

    assert store.delete_note("course-a", "01/001 Intro.mp4", n1["id"]) is True
    assert len(NotesStore(tmp_path / "notes.json").get_course_notes("course-a")["01/001 Intro.mp4"]) == 1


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
