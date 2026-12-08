"""Tests for the files written from templates: articles, quizzes, practices, role plays and links."""

import json

from udemy_downloader.api import UdemyAPI
from udemy_downloader.constants import QUIZ_URL
from udemy_downloader.writers import (
    TEMPLATES_DIR,
    json_for_script,
    write_article,
    write_coding_assignment,
    write_external_link,
    write_normal_quiz,
    write_practice,
    write_role_play,
)

from helpers import FakeResponse, FakeSession

URL = "https://github.com/example/example-course"


def template(name):
    return (TEMPLATES_DIR / name).read_text(encoding="utf8")


def lecture(lecture_title="003 Chapter quiz", **entry):
    """A lecture of parsed data, as the download loop passes it to the writers."""
    data = {
        "id": 930001,
        "title": "Chapter quiz",
        "description": "<p>Check what you learned.</p>",
        "pass_percent": 65,
    }
    return {"lecture_title": lecture_title, "lecture_index": 8, "data": {**data, **entry}}


def embedded_data(page, variable):
    """The object assigned to `variable` in a page's script."""
    return json.loads(page.split(f"const {variable} = ", 1)[1].split(";", 1)[0])


# --- articles ------------------------------------------------------------------------------------------


def test_an_article_is_the_template_with_its_title_and_body(tmp_path):
    path = tmp_path / "003 Reading - the big picture.html"
    body = "<p>Hello <strong>world</strong></p>"

    write_article(path, "Reading - the big picture", body)

    expected = template("article_template.html")
    expected = expected.replace("__title_placeholder__", "Reading - the big picture").replace(
        "__data_placeholder__", body
    )
    assert path.read_text(encoding="utf8") == expected


def test_the_title_of_an_article_is_escaped(tmp_path):
    path = tmp_path / "article.html"
    title = '<img src=x onerror="alert(1)"> & more'

    write_article(path, title, "<p>Body</p>")

    page = path.read_text(encoding="utf8")
    assert "<title>&lt;img src=x onerror=&quot;alert(1)&quot;&gt; &amp; more</title>" in page
    assert "<img src=x" not in page
    # the body is the article itself: it stays as it is
    assert '<div class="article-asset-container"><p>Body</p></div>' in page


def test_an_article_is_saved_as_utf8(tmp_path):
    path = tmp_path / "article.html"

    write_article(path, "Café — 日本語", "<p>Grüße</p>")

    assert "<title>Café — 日本語</title>".encode("utf8") in path.read_bytes()


# --- quizzes, assignments, role plays ----------------------------------------------------------------------


def test_json_for_script_cannot_close_the_script_tag_early():
    prompt = "</script><script>alert(1)</script>"

    text = json_for_script({"prompt": prompt})

    assert "</script>" not in text
    assert json.loads(text)["prompt"] == prompt


def test_a_quiz_page_holds_its_title_and_questions(tmp_path, load_json_fixture):
    assessments = load_json_fixture("quizzes.json")["normal"]["results"]

    path = write_normal_quiz({"contents": assessments}, lecture(), tmp_path)

    assert path.parent == tmp_path and path.name == "003 Chapter quiz.html"
    page = path.read_text(encoding="utf8")
    assert "<title>Chapter quiz</title>" in page
    data = json.loads(page.split('id="quiz-data-script" type="application/json">', 1)[1].split("</script>", 1)[0])
    assert data == {
        "id": 930001,
        "title": "Chapter quiz",
        "description": "<p>Check what you learned.</p>",
        "pass_score": 65,
        "assessments": assessments,
    }


def test_a_question_cannot_end_the_quiz_data_script_early(tmp_path, load_json_fixture):
    assessments = load_json_fixture("quizzes.json")["normal"]["results"]
    assessments[0]["prompt"]["question"] = "<p></script><script>alert(1)</script></p>"

    page = write_normal_quiz({"contents": assessments}, lecture(), tmp_path).read_text(encoding="utf8")

    assert page.count("</script>") == template("quiz_template.html").count("</script>")


def test_a_quiz_with_no_title_score_or_description_still_gets_its_page(tmp_path):
    page = write_normal_quiz(
        {"contents": []}, lecture("003 Quiz", title=None, description=None, pass_percent=None), tmp_path
    )

    assert page.name == "003 Quiz.html"
    assert "<title></title>" in page.read_text(encoding="utf8")


def coding_assignment_quiz(load_json_fixture):
    """A coding assignment as the api wrapper prepares it."""
    url = QUIZ_URL.format(portal_name="www", quiz_id=930001)
    saved = load_json_fixture("quizzes.json")["coding_assignment"]
    api = UdemyAPI(FakeSession({url: FakeResponse(json_data=saved)}))

    return api.get_quiz_with_info("www", 930001)


def test_a_coding_assignment_page_lists_instructions_tests_and_solutions(tmp_path, load_json_fixture):
    path = write_coding_assignment(
        coding_assignment_quiz(load_json_fixture), lecture("003 Coding assignment"), tmp_path
    )

    assert path.name == "003 Coding assignment.html"
    data = embedded_data(path.read_text(encoding="utf8"), "quizData")
    assert data["title"] == "003 Coding assignment"
    assert (data["hasInstructions"], data["hasTests"], data["hasSolutions"]) == (True, True, True)
    assert data["tests"][0]["filename"] == "test_fizzbuzz.py"


def practice(load_json_fixture):
    saved = load_json_fixture("practice.json")
    return {
        **saved["practice"],
        "instructions": saved["instruction_components"]["results"],
        "solutions": saved["solution_components"]["results"],
        "questions": saved["questions"]["results"],
    }


def test_a_practice_page_holds_the_assignment(tmp_path, load_json_fixture):
    path = write_practice(practice(load_json_fixture), lecture("004 Practice assignment"), tmp_path)

    assert path.name == "004 Practice assignment.html"
    data = embedded_data(path.read_text(encoding="utf8"), "quizData")
    assert data["title"] == "004 Practice assignment"
    assert data["estimated_duration"] == 15
    assert [component["id"] for component in data["instructions"]] == [991001, 991002]
    assert data["questions"][0]["answer"] == "python --version"


def test_a_role_play_page_holds_the_scenario(tmp_path):
    role_play = {
        "scenario": "Walk through the Q3 roadmap.",
        "learnerRole": "Project Lead",
        "meeting": {"title": "Quarterly Roadmap Review", "goalsList": ["Align on scope"]},
        "aiCharacter": {"name": "Alex", "role": "Stakeholder", "details": "Prefers brief answers."},
    }

    path = write_role_play(role_play, lecture("005 Role play - kickoff"), tmp_path)

    assert path.name == "005 Role play - kickoff.html"
    data = embedded_data(path.read_text(encoding="utf8"), "rpData")
    assert data == {"title": "005 Role play - kickoff", **role_play}


def test_a_role_play_without_a_meeting_or_character_still_gets_its_page(tmp_path):
    path = write_role_play({"scenario": "Introduce yourself."}, lecture("005 Role play"), tmp_path)

    data = embedded_data(path.read_text(encoding="utf8"), "rpData")
    assert data["scenario"] == "Introduce yourself."
    assert data["meeting"] == {"title": "", "goalsList": []}
    assert data["aiCharacter"] == {"name": "", "role": "", "details": ""}


# --- external links ------------------------------------------------------------------------------------------


def test_an_external_link_is_saved_as_a_shortcut_and_listed_in_the_links_file(tmp_path):
    write_external_link(tmp_path, "001 link", URL)

    assert (tmp_path / "001 link.url").read_text(encoding="utf8") == f"[InternetShortcut]\nURL={URL}"
    assert (tmp_path / "external-links.txt").read_text(encoding="utf8") == f"\n001 link.url\n{URL}\n"


def test_a_link_is_listed_once_however_often_it_is_written(tmp_path):
    write_external_link(tmp_path, "001 link", URL)
    write_external_link(tmp_path, "001 LINK", URL)
    write_external_link(tmp_path, "002 other", "https://example.invalid/other")

    listing = (tmp_path / "external-links.txt").read_text(encoding="utf8")
    assert listing.count(URL) == 1
    assert listing.endswith("002 other.url\nhttps://example.invalid/other\n")


def test_a_link_without_a_name_is_called_link(tmp_path):
    write_external_link(tmp_path, "", URL)

    assert (tmp_path / "link.url").is_file()


def test_links_outside_ascii_are_saved_as_utf8(tmp_path):
    url = "https://example.invalid/über?kurs=日本語"

    write_external_link(tmp_path, "001 link", url)

    assert (tmp_path / "001 link.url").read_text(encoding="utf8") == f"[InternetShortcut]\nURL={url}"
    assert (tmp_path / "external-links.txt").read_text(encoding="utf8") == f"\n001 link.url\n{url}\n"


def test_an_undecodable_line_in_the_links_file_does_not_stop_the_link_from_being_listed(tmp_path):
    (tmp_path / "external-links.txt").write_bytes(b"old\xff\xfe link.url\r\n")

    write_external_link(tmp_path, "001 link", URL)

    assert (
        (tmp_path / "external-links.txt")
        .read_text(encoding="utf8", errors="ignore")
        .endswith(f"001 link.url\n{URL}\n")
    )
