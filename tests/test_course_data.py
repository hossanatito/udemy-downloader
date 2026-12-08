"""Tests for grouping a saved curriculum into chapters and lectures (parse_course_data)."""

import logging

import pytest

from udemy_downloader.constants import LOGGER_NAME

from helpers import find_lecture, parse_curriculum


def entry_of(curriculum, title):
    """A raw curriculum item by its title."""
    return next(entry for entry in curriculum["results"] if entry["title"] == title)


# --- a normal course ----------------------------------------------------------------------------------


def test_the_curriculum_is_grouped_into_numbered_chapters_and_lectures(parsed_course):
    # a chapter is numbered by its place among all the course's items, as the course page numbers it
    assert [
        (c["chapter_title"], c["chapter_id"], c["chapter_index"], c["lecture_count"])
        for c in parsed_course["chapters"]
    ] == [
        ("01 - Getting Started", 910001, 1, 3),
        ("05 - Going Deeper", 910002, 5, 5),
    ]
    assert (parsed_course["total_chapters"], parsed_course["total_lectures"]) == (2, 8)


def test_lectures_are_numbered_from_1_in_every_chapter(parsed_course):
    # quizzes, practice assignments and role plays are numbered like lectures
    assert [
        (lecture["index"], lecture["lecture_title"], lecture["_class"])
        for c in parsed_course["chapters"]
        for lecture in c["lectures"]
    ] == [
        (1, "001 Welcome", "lecture"),
        (2, "002 Course slides", "lecture"),
        (3, "003 Reading - the big picture", "lecture"),
        (1, "001 Encrypted lecture", "lecture"),
        (2, "002 No captions", "lecture"),
        (3, "003 Chapter quiz", "quiz"),
        (4, "004 Practice assignment", "practice"),
        (5, "005 Role play - kickoff", "role-play"),
    ]


def test_continuous_lecture_numbers_run_through_the_whole_course(curriculum):
    parsed = parse_curriculum(curriculum, use_continuous_lecture_numbers=True)

    assert [lecture["index"] for chapter in parsed["chapters"] for lecture in chapter["lectures"]] == list(
        range(1, 9)
    )
    assert find_lecture(parsed, 920005)["lecture_title"] == "005 No captions"
    assert find_lecture(parsed, 950001)["lecture_title"] == "008 Role play - kickoff"


def test_each_lecture_keeps_its_place_in_the_course_and_its_api_entry(parsed_course):
    welcome = find_lecture(parsed_course, 920001)

    # the api's own position, which is what the course page shows
    assert welcome["lecture_index"] == 2
    assert welcome["id"] == 920001
    # the entry as it came from the api, for the requests made while downloading
    assert welcome["data"]["asset"]["id"] == 960001


def test_the_course_is_described_by_id_title_and_slug(parsed_course):
    assert parsed_course["course_id"] == 900001
    assert parsed_course["course_title"] == "Example Course"
    assert parsed_course["course_slug"] == "example-course"
    assert parsed_course["portal_name"] == "www"


def test_parsed_data_holds_nothing_but_the_course(curriculum):
    """The bearer token used to be copied in here and stripped out again when the file was saved."""
    parsed = parse_curriculum(curriculum)

    assert set(parsed) == {
        "course_id",
        "course_title",
        "course_slug",
        "portal_name",
        "chapters",
        "total_chapters",
        "total_lectures",
    }
    assert "bearer_token" not in str(parsed)


def test_lecture_without_a_title_is_called_untitled(curriculum):
    del entry_of(curriculum, "Welcome")["title"]

    parsed = parse_curriculum(curriculum)

    assert find_lecture(parsed, 920001)["lecture_title"] == "001 Untitled"


# --- Track 2A: items with missing fields --------------------------------------------------------------


@pytest.mark.parametrize(
    ("chapter", "expected_titles"),
    [
        ("Getting Started", ("01 - Getting Started", "05 - Going Deeper")),
        ("Going Deeper", ("01 - Getting Started", "02 - Going Deeper")),
    ],
)
def test_chapter_without_an_object_index_is_numbered_by_its_place(curriculum, chapter, expected_titles):
    """Formatting None as a number raised TypeError."""
    del entry_of(curriculum, chapter)["object_index"]

    parsed = parse_curriculum(curriculum)

    # a chapter without an index gets the next free number instead of its place in the course
    assert tuple(c["chapter_title"] for c in parsed["chapters"]) == expected_titles


def test_chapter_without_a_title_is_called_untitled(curriculum):
    """The title was read with entry["title"], which raised KeyError when it was missing."""
    del entry_of(curriculum, "Going Deeper")["title"]

    parsed = parse_curriculum(curriculum)

    assert parsed["chapters"][1]["chapter_title"] == "05 - Untitled chapter"
    assert len(parsed["chapters"][1]["lectures"]) == 5


def test_item_of_an_unknown_class_before_any_chapter_is_skipped(curriculum, caplog):
    """The item was filed under chapters[-1], an empty list at that point: IndexError."""
    curriculum["results"].insert(0, {"_class": "session", "id": 1, "title": "Live session", "object_index": 1})

    with caplog.at_level(logging.DEBUG, logger=LOGGER_NAME):
        parsed = parse_curriculum(curriculum)

    assert "Skipping 'session' at position 1" in caplog.text
    assert [c["chapter_title"] for c in parsed["chapters"]] == ["01 - Getting Started", "05 - Going Deeper"]
    assert parsed["total_lectures"] == 8


@pytest.mark.parametrize("clazz", [None, "catalog-goal", "coding-exercise"])
def test_items_the_downloader_does_not_handle_are_skipped(curriculum, caplog, clazz):
    curriculum["results"].append({"_class": clazz, "id": 2, "title": "Something else", "object_index": 11})

    with caplog.at_level(logging.DEBUG, logger=LOGGER_NAME):
        parsed = parse_curriculum(curriculum)

    assert "Skipping" in caplog.text
    assert parsed["total_lectures"] == 8


def test_lecture_before_any_chapter_gets_a_chapter_of_its_own(curriculum):
    """Courses don't have to start with a chapter."""
    curriculum["results"].remove(entry_of(curriculum, "Getting Started"))

    parsed = parse_curriculum(curriculum)

    first = parsed["chapters"][0]
    assert (first["chapter_title"], first["chapter_id"], first["chapter_index"]) == ("02 - Welcome", 920001, 2)
    # the lectures up to the next chapter entry belong to it
    assert [lecture["id"] for lecture in first["lectures"]] == [920001, 920002, 920003]
    assert parsed["total_lectures"] == 8


def test_lecture_without_an_id_is_skipped(curriculum, caplog):
    entry_of(curriculum, "No captions")["id"] = None

    with caplog.at_level(logging.DEBUG, logger=LOGGER_NAME):
        parsed = parse_curriculum(curriculum)

    assert "Lecture: ID is None, skipping" in caplog.text
    assert 920005 not in [lecture["id"] for chapter in parsed["chapters"] for lecture in chapter["lectures"]]
    assert find_lecture(parsed, 920004) and find_lecture(parsed, 930001)


# --- Track 3D: duplicate chapters ----------------------------------------------------------------------


def test_a_chapter_listed_twice_is_listed_once(curriculum, caplog):
    """The old check compared the chapter title with the list of chapters, so it never matched."""
    curriculum["results"].append(dict(entry_of(curriculum, "Getting Started")))

    with caplog.at_level(logging.DEBUG, logger=LOGGER_NAME):
        parsed = parse_curriculum(curriculum)

    assert "Skipping duplicate chapter at position 11" in caplog.text
    assert [c["chapter_title"] for c in parsed["chapters"]] == ["01 - Getting Started", "05 - Going Deeper"]
    assert parsed["total_lectures"] == 8


def test_two_chapters_with_the_same_name_are_both_kept(curriculum):
    entry_of(curriculum, "Going Deeper")["title"] = "Getting Started"

    parsed = parse_curriculum(curriculum)

    assert len(parsed["chapters"]) == 2
    assert parsed["total_lectures"] == 8


# --- nothing to download -------------------------------------------------------------------------------


@pytest.mark.parametrize("course_data", [{"results": []}, {}, {"results": None}])
def test_an_empty_course_has_no_chapters_and_no_totals(course_data):
    parsed = parse_curriculum(course_data)

    assert parsed["chapters"] == []
    assert "total_chapters" not in parsed
    assert "total_lectures" not in parsed
