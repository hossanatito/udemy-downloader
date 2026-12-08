"""Tests for a whole download run: what it saves, and what the summary says at the end."""

import pytest

from helpers import CHAPTER_ONE, CHAPTER_TWO, COURSE_FOLDER, COURSE_ID, COURSE_SLUG, names, run

# --- a failing lecture must not end the run ----------------------------------------------------------------


def test_a_lecture_that_fails_to_download_is_reported_and_the_run_goes_on(make_app, parsed_course, monkeypatch):
    app = make_app()
    attempted = []

    def download(lecture, path, chapter_dir, **kwargs):
        attempted.append(lecture["id"])
        if lecture["id"] == 920004:
            return False  # for example because aria2c exited with an error
        path.write_bytes(b"video")
        return True

    monkeypatch.setattr(app.downloader, "download_lecture", download)

    run(app, parsed_course)

    # all three video lectures were tried, the failing one in the middle
    assert attempted == [920001, 920004, 920005]
    assert app.summary["failed"] == ["001 Encrypted lecture"]
    # the article of the first chapter and the lecture after the failed one were still saved
    assert app.summary["downloaded"] == 3
    course_dir = app.download_dir / COURSE_FOLDER
    assert names(course_dir / CHAPTER_ONE) == ["001 Welcome.mp4", "003 Reading - the big picture.html"]
    assert names(course_dir / CHAPTER_TWO) == ["002 No captions.mp4"]

    # the summary names the failure, and says where to read up on it
    log = app.log_file_path.read_text(encoding="utf8")
    assert "> Finished: 3 downloaded, 0 already present, 1 failed" in log
    assert "> These items failed, run the same command again to retry them:" in log
    assert "    - 001 Encrypted lecture" in log
    assert str(app.log_file_path) in log


def test_a_lecture_that_raises_an_unexpected_error_is_reported_with_its_traceback(
    make_app, parsed_course, monkeypatch, logs, fake_aria2
):
    """Whatever goes wrong inside a lecture, it must not end the run."""
    app = make_app()
    parse = app._parse_lecture

    def exploding(lecture):
        if lecture["id"] == 920001:
            raise KeyError("a field the parser did not expect")
        return parse(lecture)

    monkeypatch.setattr(app, "_parse_lecture", exploding)

    run(app, parsed_course)  # this used to end the whole run at its first lecture

    assert app.summary["failed"] == ["001 Welcome (unexpected error)"]
    # with the traceback, so that it can be reported
    assert "Unexpected error while processing lecture 001 Welcome" in logs.text
    assert "Traceback (most recent call last)" in logs.text
    assert "KeyError: 'a field the parser did not expect'" in logs.text
    # everything after it was still processed
    assert app.summary["downloaded"] == 3
    assert (app.download_dir / COURSE_FOLDER / CHAPTER_ONE / "003 Reading - the big picture.html").is_file()


def test_a_quiz_that_fails_is_reported_and_the_run_goes_on(make_app, parsed_course, fake_aria2, monkeypatch, logs):
    app = make_app(download_quizzes=True)
    real = app.api.get_quiz_with_info

    def quiz_info(portal_name, quiz_id):
        if quiz_id == 930001:
            raise RuntimeError("quiz unavailable")
        return real(portal_name, quiz_id)

    monkeypatch.setattr(app.api, "get_quiz_with_info", quiz_info)

    run(app, parsed_course)

    assert app.summary["failed"] == ["003 Chapter quiz (quiz)"]
    # the practice and the role play after it were still saved
    assert app.summary["downloaded"] == 6
    assert names(app.download_dir / COURSE_FOLDER / CHAPTER_TWO) == [
        "001 Encrypted lecture.mp4",
        "002 No captions.mp4",
        "004 Practice assignment.html",
        "005 Role play - kickoff.html",
    ]
    assert "Error processing quiz" in logs.text


def test_captions_and_assets_that_fail_are_reported_under_their_lecture(
    make_app, parsed_course, fake_aria2, monkeypatch
):
    app = make_app(download_captions=True, download_assets=True)
    monkeypatch.setattr(app.downloader, "download_caption", lambda *args: False)

    def failing(url, folder, name, **kwargs):
        raise Exception("Return code from the downloader was non-0 (error)")

    # only the asset downloads fail (the lecture loop imported download_aria by name)
    monkeypatch.setattr("udemy_downloader.Udemy.download_aria", failing)

    run(app, parsed_course)

    assert app.summary["failed"] == [
        "001 Welcome (caption: en)",
        "001 Welcome (asset: 001 worksheet.pdf)",
        "001 Welcome (asset: 001 starter.zip)",
        "002 Course slides (asset: 002 course-slides.pdf)",
        "001 Encrypted lecture (caption: en)",
    ]
    # the videos themselves are fine
    assert (app.download_dir / COURSE_FOLDER / CHAPTER_ONE / "001 Welcome.mp4").is_file()


def test_a_second_run_finds_everything_already_there(make_app, parsed_course, fake_aria2, logs):
    app = make_app(download_quizzes=True)
    course_dir = run(app, parsed_course)
    assert app.summary["downloaded"] == 7

    app.process_parsed_content()

    assert app.summary == {"downloaded": 0, "already_present": 7, "failed": [], "skipped_protected": []}
    assert "Quiz '003 Chapter quiz' is already downloaded, skipping" in logs.text
    assert names(course_dir / CHAPTER_TWO) == [
        "001 Encrypted lecture.mp4",
        "002 No captions.mp4",
        "003 Chapter quiz.html",
        "004 Practice assignment.html",
        "005 Role play - kickoff.html",
    ]


# --- what a run saves --------------------------------------------------------------------------------------


def test_a_run_saves_the_videos_and_the_article_and_nothing_else(make_app, parsed_course, fake_aria2):
    app = make_app()

    course_dir = run(app, parsed_course)

    assert names(course_dir) == [CHAPTER_ONE, CHAPTER_TWO]
    assert names(course_dir / CHAPTER_ONE) == ["001 Welcome.mp4", "003 Reading - the big picture.html"]
    assert names(course_dir / CHAPTER_TWO) == ["001 Encrypted lecture.mp4", "002 No captions.mp4"]
    # the largest source of each lecture is taken
    assert [name for _, _, name in fake_aria2] == ["001 Welcome.mp4", "002 No captions.mp4"]
    assert fake_aria2[0][0] == "https://media.example.invalid/assets/960001/1080.mp4?token=FAKE_TOKEN"
    # three videos and the article
    assert app.summary == {"downloaded": 4, "already_present": 0, "failed": [], "skipped_protected": []}


def test_the_quality_asked_for_is_used_for_every_lecture(make_app, parsed_course, fake_aria2):
    app = make_app(quality=480)

    run(app, parsed_course)

    # 480 for the lecture that has it, the only one there is (720) for the other
    assert [url.rsplit("/", 1)[-1] for url, _, _ in fake_aria2] == [
        "480.mp4?token=FAKE_TOKEN",
        "720.mp4?token=FAKE_TOKEN",
    ]


def test_lectures_are_not_downloaded_when_only_their_files_are_asked_for(make_app, parsed_course, fake_aria2):
    app = make_app(skip_lectures=True, download_captions=True, download_assets=True)

    course_dir = run(app, parsed_course)

    # an article is a lecture's page, so it is saved with the files rather than with the videos
    assert names(course_dir / CHAPTER_ONE) == [
        "001 Welcome.en.srt",
        "001 link.url",
        "001 starter.zip",
        "001 worksheet.pdf",
        "002 course-slides.pdf",
        "003 Reading - the big picture.html",
        "external-links.txt",
    ]
    assert names(course_dir / CHAPTER_TWO) == ["001 Encrypted lecture.en.srt"]
    assert [name for _, _, name in fake_aria2] == [
        "001 Welcome.en.vtt",
        "001 worksheet.pdf",
        "001 starter.zip",
        "002 course-slides.pdf",
        "001 Encrypted lecture.en.vtt",
    ]


def test_only_the_chapters_asked_for_are_downloaded(make_app, parsed_course, fake_aria2, logs):
    app = make_app(chapter_filter_raw="5")

    course_dir = run(app, parsed_course)

    assert names(course_dir) == [CHAPTER_TWO]
    assert "Skipping chapter 1 as it is not in the specified filter" in logs.text


@pytest.mark.parametrize(
    ("options", "folder"),
    [({}, COURSE_FOLDER), ({"id_as_course_name": True}, str(COURSE_ID))],
)
def test_the_course_folder_is_named_after_the_slug_or_the_course_id(make_app, parsed_course, options, folder):
    app = make_app(**options)

    run(app, parsed_course)

    assert names(app.download_dir) == [folder]


def test_a_course_without_chapters_is_finished_quietly(make_app, logs):
    app = make_app()

    run(app, {"course_slug": COURSE_SLUG, "course_title": "Example Course", "chapters": [], "total_chapters": 0})

    assert app.summary == {"downloaded": 0, "already_present": 0, "failed": [], "skipped_protected": []}
    assert names(app.download_dir / COURSE_FOLDER) == []
    assert "> Finished: 0 downloaded, 0 already present, 0 failed" in logs.text
