"""Tests for what a run writes besides the videos: articles, captions, assets, quizzes and assignments."""

from pathlib import Path

import pytest

from udemy_downloader.constants import ROLE_PLAY_URL
from udemy_downloader.Udemy import write_article
from udemy_downloader.writers import TEMPLATES_DIR

from helpers import (
    CHAPTER_ONE,
    CHAPTER_TWO,
    COURSE_FOLDER,
    COURSE_SLUG,
    PORTAL_NAME,
    FakeResponse,
    entry_of,
    names,
    parse_curriculum,
    run,
)

ARTICLE = "003 Reading - the big picture.html"
ARTICLE_BODY = (
    "<p>Before writing any code, it helps to know <strong>what</strong> the program has to do &amp; why.</p>"
)


def one_chapter_course(*lectures):
    """Parsed data with the given lectures in a single chapter."""
    chapter = {"chapter_title": CHAPTER_ONE, "chapter_index": 1, "lectures": list(lectures)}
    return {"course_slug": COURSE_SLUG, "chapters": [chapter]}


# --- articles (Track 3B) ----------------------------------------------------------------------------------


def test_an_article_is_written_once_from_the_template_under_its_own_title(make_app, parsed_course, monkeypatch):
    """The main loop used to save the article's raw html first, which --download-assets then wrote over."""
    written = []
    real = write_article

    def counting(path, title, body):
        written.append((path, title))
        real(path, title, body)

    monkeypatch.setattr("udemy_downloader.Udemy.write_article", counting)
    app = make_app(download_assets=True)

    course_dir = run(app, parsed_course)

    [(path, title)] = written
    assert path == course_dir / CHAPTER_ONE / ARTICLE
    # the title is the article's own, without the lecture number in front of it
    assert title == "Reading - the big picture"
    template = (TEMPLATES_DIR / "article_template.html").read_text(encoding="utf8")
    assert path.read_text(encoding="utf8") == (
        template.replace("__title_placeholder__", "Reading - the big picture").replace(
            "__data_placeholder__", ARTICLE_BODY
        )
    )


def test_the_title_of_an_article_keeps_numbers_that_are_part_of_it(make_app, fake_aria2):
    """The lecture number used to be cut off with title[4:], which cut into titles like this one."""
    lecture = {
        "index": 1000,
        "lecture_index": 1001,
        "lecture_title": "1000 1984 - the book",
        "_class": "lecture",
        "id": 1,
        "data": {"title": "1984 - the book", "asset": {"asset_type": "Article", "body": "<p>A bright cold day.</p>"}},
    }
    app = make_app(download_assets=True)

    course_dir = run(app, one_chapter_course(lecture))

    page = (course_dir / CHAPTER_ONE / "1000 1984 - the book.html").read_text(encoding="utf8")
    assert "<title>1984 - the book</title>" in page


def test_the_title_of_an_article_whose_entry_has_no_title_is_taken_from_the_lecture(make_app):
    """Some saved entries have no title of their own: the number is cut off the lecture's title instead."""
    lecture = {
        "index": 3,
        "lecture_title": "003 Reading - the big picture",
        "_class": "lecture",
        "id": 1,
        "data": {"asset": {"asset_type": "Article", "body": "<p>The article.</p>"}},
    }
    app = make_app()

    course_dir = run(app, one_chapter_course(lecture))

    page = (course_dir / CHAPTER_ONE / ARTICLE).read_text(encoding="utf8")
    assert "<title>Reading - the big picture</title>" in page
    assert "<p>The article.</p>" in page


def test_the_title_of_an_article_is_escaped_in_the_page(make_app):
    lecture = {
        "index": 1,
        "lecture_title": "001 What's <new>",
        "_class": "lecture",
        "id": 1,
        "data": {"title": 'What\'s <new> & "better"', "asset": {"asset_type": "Article", "body": "<p>Body</p>"}},
    }
    app = make_app()

    course_dir = run(app, one_chapter_course(lecture))

    (page,) = (course_dir / CHAPTER_ONE).glob("001 What*.html")
    text = page.read_text(encoding="utf8")
    assert "<title>What&#x27;s &lt;new&gt; &amp; &quot;better&quot;</title>" in text
    # the title can't bring its own markup into the page
    assert "<new>" not in text


def test_a_lecture_without_html_content_is_reported_not_saved(make_app, fake_aria2, logs):
    """It used to be passed over without a word."""
    lecture = {
        "index": 2,
        "lecture_title": "002 Empty",
        "_class": "lecture",
        "id": 1,
        "data": {"title": "Empty", "asset": {"asset_type": "Article", "body": None}},
    }
    app = make_app()

    course_dir = run(app, one_chapter_course(lecture))

    assert names(course_dir / CHAPTER_ONE) == []
    assert "Lecture '002 Empty' has no html content, skipping it" in logs.text
    assert app.summary["failed"] == []


def test_an_article_without_content_is_reported_when_only_files_are_asked_for(make_app, fake_aria2, logs):
    lecture = {
        "index": 2,
        "lecture_title": "002 Empty",
        "_class": "lecture",
        "id": 1,
        "data": {"title": "Empty", "asset": {"asset_type": "Article", "body": ""}},
    }
    app = make_app(skip_lectures=True, download_assets=True)

    course_dir = run(app, one_chapter_course(lecture))

    assert names(course_dir / CHAPTER_ONE) == []
    assert "Article 'Empty' has no content, skipping it" in logs.text


def test_a_lecture_that_is_only_an_e_book_is_reported_as_having_no_page(make_app, parsed_course, fake_aria2, logs):
    """Its file is saved with --download-assets; there is no html to write for it."""
    app = make_app()

    course_dir = run(app, parsed_course)

    assert "Lecture '002 Course slides' has no html content, skipping it" in logs.text
    assert "002 Course slides.html" not in names(course_dir / CHAPTER_ONE)


# --- captions (Track 3B) -------------------------------------------------------------------------------------


def test_captions_are_saved_next_to_their_video_with_the_videos_name(make_app, parsed_course, fake_aria2):
    """A media player finds the captions of "001 Welcome.mp4" because they carry its name and a language."""
    app = make_app(download_captions=True)

    course_dir = run(app, parsed_course)

    assert names(course_dir / CHAPTER_ONE) == ["001 Welcome.en.srt", "001 Welcome.mp4", ARTICLE]
    # for DRM lectures too, and none for a lecture that has none
    assert names(course_dir / CHAPTER_TWO) == [
        "001 Encrypted lecture.en.srt",
        "001 Encrypted lecture.mp4",
        "002 No captions.mp4",
    ]
    assert (course_dir / CHAPTER_ONE / "001 Welcome.en.srt").read_text(encoding="utf8") == (
        "1\n00:00:01,250 --> 00:00:04,789\nWelcome to the course!\n\n"
    )


def test_captions_default_to_english_with_a_warning(make_app, parsed_course, fake_aria2, logs):
    app = make_app(download_captions=True)

    run(app, parsed_course)

    assert "defaulting to English (en)" in logs.text


@pytest.mark.parametrize(
    ("lang", "expected"),
    [
        ("en", ["001 Welcome.en.srt"]),
        ("de", ["001 Welcome.de.srt"]),
        ("all", ["001 Welcome.de.srt", "001 Welcome.en.srt"]),
        ("fr", []),
    ],
)
def test_only_the_captions_in_the_language_asked_for_are_saved(make_app, parsed_course, fake_aria2, lang, expected):
    app = make_app(download_captions=True, lang=lang)

    course_dir = run(app, parsed_course)

    assert [name for name in names(course_dir / CHAPTER_ONE) if name.endswith(".srt")] == expected


def test_captions_take_the_exact_name_of_their_video_file(make_app, curriculum, fake_aria2):
    """Emojis are cleaned out of file names; the caption has to lose them the same way, or a player won't find it."""
    entry_of(curriculum, 920001)["title"] = "Welcome 🚀 everyone"
    app = make_app(download_captions=True)

    course_dir = run(app, parse_curriculum(curriculum))

    assert names(course_dir / CHAPTER_ONE) == ["001 Welcome  everyone.en.srt", "001 Welcome  everyone.mp4", ARTICLE]


def test_kept_vtt_captions_stay_next_to_the_srt(make_app, parsed_course, fake_aria2):
    app = make_app(download_captions=True, keep_vtt=True)

    course_dir = run(app, parsed_course)

    assert names(course_dir / CHAPTER_ONE) == [
        "001 Welcome.en.srt",
        "001 Welcome.en.vtt",
        "001 Welcome.mp4",
        ARTICLE,
    ]


# --- assets (Tracks 3A and 3B) ---------------------------------------------------------------------------------


def test_assets_are_saved_in_the_chapter_folder_under_the_lectures_number(make_app, parsed_course, fake_aria2):
    app = make_app(download_assets=True)

    course_dir = run(app, parsed_course)
    chapter_one = course_dir / CHAPTER_ONE

    assert names(chapter_one) == [
        "001 Welcome.mp4",
        "001 link.url",
        "001 starter.zip",
        "001 worksheet.pdf",
        "002 course-slides.pdf",
        ARTICLE,
        "external-links.txt",
    ]
    assert (chapter_one / "001 link.url").read_text(encoding="utf8") == (
        "[InternetShortcut]\nURL=https://github.com/example/example-course"
    )
    assert (chapter_one / "external-links.txt").read_text(encoding="utf8") == (
        "\n001 link.url\nhttps://github.com/example/example-course\n"
    )
    # the e-book of the second lecture
    assert (chapter_one / "002 course-slides.pdf").read_bytes() == (
        b"downloaded from https://media.example.invalid/assets/960002/course-slides.pdf?token=FAKE_TOKEN"
    )


def test_assets_that_are_already_there_are_skipped(make_app, parsed_course, fake_aria2, logs):
    """They used to be downloaded again on every run."""
    app = make_app(download_assets=True)
    chapter_one = app.download_dir / COURSE_FOLDER / CHAPTER_ONE
    chapter_one.mkdir(parents=True)
    (chapter_one / "001 worksheet.pdf").write_bytes(b"the worksheet")
    (chapter_one / "001 starter.zip").write_bytes(b"interrupted by an earlier version")
    (chapter_one / "001 starter.zip.aria2").write_bytes(b"aria2c's control file")
    (chapter_one / "002 course-slides.pdf.part").write_bytes(b"interrupted")

    run(app, parsed_course)

    # a finished asset is left alone, an interrupted one is downloaded again
    assert [name for _, _, name in fake_aria2] == [
        "001 Welcome.mp4",
        "001 starter.zip",
        "002 course-slides.pdf",
        "002 No captions.mp4",
    ]
    assert "Asset '001 worksheet.pdf' is already downloaded, skipping" in logs.text


def test_asset_file_names_from_the_api_cannot_leave_the_chapter_folder(make_app, curriculum, fake_aria2):
    """A name with "/" or ".." in it used to be handed to aria2c, and to the .url file, as it was."""
    supplementary = entry_of(curriculum, 920001)["supplementary_assets"]
    supplementary[0]["filename"] = "../../../../outside/evil.pdf"
    supplementary[1]["filename"] = "../../secret.zip"
    supplementary[2]["filename"] = "../../redirect"
    app = make_app(download_assets=True)

    run(app, parse_curriculum(curriculum))

    chapter_one = app.download_dir / COURSE_FOLDER / CHAPTER_ONE
    # the video, the two files and the next lecture's e-book are all saved into the chapter folder
    assert len([1 for _, folder, _ in fake_aria2 if folder == chapter_one]) == 4
    for _, folder, name in fake_aria2:
        assert (folder / name).resolve().parent == folder.resolve()
    (shortcut,) = list(chapter_one.glob("*.url"))
    assert shortcut.resolve().parent == chapter_one.resolve()
    # and nothing else was written beside them: the four downloads, the article, the shortcut and its list
    assert len(names(chapter_one)) == 7


def test_an_asset_that_cannot_be_downloaded_is_reported(make_app, parsed_course, fake_aria2, monkeypatch, logs):
    app = make_app(download_assets=True)

    def failing(url, folder, name, **kwargs):
        if name.endswith(".pdf"):
            raise Exception("Return code from the downloader was non-0 (error)")
        Path(folder, name).write_bytes(b"ok")
        return 0

    monkeypatch.setattr("udemy_downloader.Udemy.download_aria", failing)

    run(app, parsed_course)

    assert app.summary["failed"] == [
        "001 Welcome (asset: 001 worksheet.pdf)",
        "002 Course slides (asset: 002 course-slides.pdf)",
    ]
    assert "> Error downloading asset" in logs.text


# --- quizzes, practice assignments and role plays -----------------------------------------------------------------


def test_quizzes_practices_and_role_plays_are_saved_as_pages(make_app, parsed_course, fake_aria2):
    app = make_app(download_quizzes=True, download_assets=True)

    course_dir = run(app, parsed_course)
    chapter_two = course_dir / CHAPTER_TWO

    assert names(chapter_two) == [
        "001 Encrypted lecture.mp4",
        "002 No captions.mp4",
        "003 Chapter quiz.html",
        "004 Practice assignment.html",
        "004 checklist.txt",
        "005 Role play - kickoff.html",
    ]
    assert "<title>Chapter quiz</title>" in (chapter_two / "003 Chapter quiz.html").read_text(encoding="utf8")
    practice_page = (chapter_two / "004 Practice assignment.html").read_text(encoding="utf8")
    assert "Set up your environment" in practice_page
    assert "Install Python 3.11" in practice_page
    assert "Alex" in (chapter_two / "005 Role play - kickoff.html").read_text(encoding="utf8")
    # the file of the practice assignment, numbered like the assignment
    assert (chapter_two / "004 checklist.txt").read_bytes() == (
        b"downloaded from https://media.example.invalid/practices/940001/checklist.txt?token=FAKE_TOKEN"
    )
    assert app.summary == {"downloaded": 7, "already_present": 0, "failed": [], "skipped_protected": []}


def test_a_role_play_that_cannot_be_read_is_reported(make_app, parsed_course, fake_aria2, logs):
    url = ROLE_PLAY_URL.format(portal_name=PORTAL_NAME, course_name=COURSE_SLUG, role_play_id=950001)
    app = make_app(download_quizzes=True, routes={url: FakeResponse(text="<html><body>Nothing here</body></html>")})

    run(app, parsed_course)

    assert app.summary["failed"] == ["005 Role play - kickoff (role-play)"]
    assert "Could not extract role play" in logs.text
