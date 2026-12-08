"""Tests for the Udemy api wrapper (UdemyAPI)."""

import json
import logging

import pytest
from curl_cffi import requests

from udemy_downloader.api import UdemyAPI, extract_course_name
from udemy_downloader.constants import (
    COURSE_SEARCH,
    COURSE_URL,
    LECTURE_URL,
    LOGGER_NAME,
    MY_COURSES_URL,
    PRACTICE_COMPONENTS_URL,
    PRACTICE_QUESTIONS_URL,
    PRACTICE_SUPPLEMENTARY_ASSET_URL,
    PRACTICE_URL,
    PRACTICE_VIDEO_ASSET_URL,
    QUIZ_URL,
    ROLE_PLAY_URL,
    SUBSCRIPTION_COURSES_URL,
)
from udemy_downloader.Session import Session

from helpers import COURSE_ID, COURSE_SLUG, FakeResponse, FakeSession, fixture_text

COURSE_PAGE_URL = f"https://www.udemy.com/course/{COURSE_SLUG}/learn/"
COURSE_INFO_URL = COURSE_URL.format(portal_name="www", course_id=COURSE_ID)
SEARCH_URL = COURSE_SEARCH.format(portal_name="www", course_name=COURSE_SLUG)
MY_COURSES = MY_COURSES_URL.format(portal_name="www")
QUIZZES = QUIZ_URL.format(portal_name="www", quiz_id=930001)
NO_RESULTS = {"count": 0, "next": None, "results": []}


def course(title="Example Course", course_id=COURSE_ID, slug=COURSE_SLUG):
    return {"_class": "course", "id": course_id, "title": title, "published_title": slug, "url": f"/course/{slug}/"}


def course_page_html(course_id):
    args = json.dumps({"courseId": str(course_id), "courseIdHash": "abc123"})
    return f"<html><body><div class='ud-component--course-taking--app' data-module-args='{args}'></div></body></html>"


def role_play_url(portal="www"):
    return ROLE_PLAY_URL.format(portal_name=portal, course_name=COURSE_SLUG, role_play_id=950001)


# --- urls -----------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (f"https://www.udemy.com/course/{COURSE_SLUG}/", ("www", COURSE_SLUG)),
        (f"https://www.udemy.com/course/{COURSE_SLUG}", ("www", COURSE_SLUG)),
        (f"https://www.udemy.com/course/{COURSE_SLUG}/learn/lecture/920001", ("www", COURSE_SLUG)),
        (f"https://www.udemy.com/course/draft/{COURSE_SLUG}/", ("www", COURSE_SLUG)),
        (f"https://www.udemy.com/course/{COURSE_ID}/", ("www", str(COURSE_ID))),
        (f"https://mycompany.udemy.com/course/{COURSE_SLUG}/", ("mycompany", COURSE_SLUG)),
    ],
)
def test_extract_course_name(url, expected):
    assert extract_course_name(url) == expected


@pytest.mark.parametrize(
    "url",
    [
        "https://www.udemy.com/",
        f"https://github.com/{COURSE_SLUG}",
        COURSE_SLUG,
        "",
    ],
)
def test_extract_course_name_rejects_urls_without_a_course(url):
    assert extract_course_name(url) is None


# --- get_json ---------------------------------------------------------------------------------------------


def test_get_json_decodes_the_body():
    api = UdemyAPI(FakeSession({COURSE_INFO_URL: FakeResponse(json_data={"id": COURSE_ID})}))

    assert api.get_json(COURSE_INFO_URL) == {"id": COURSE_ID}


def test_get_json_returns_an_error_response_with_its_detail(caplog):
    api = UdemyAPI(FakeSession({COURSE_INFO_URL: FakeResponse(404, json_data={"detail": "Not found."})}))

    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        data = api.get_json(COURSE_INFO_URL)

    assert data == {"detail": "Not found."}
    assert f"Udemy returned HTTP 404 for {COURSE_INFO_URL}: Not found" in caplog.text
    # only login problems come with the hint
    assert "bearer token" not in caplog.text


def test_get_json_says_what_to_check_when_not_authorized(caplog):
    api = UdemyAPI(FakeSession({COURSE_INFO_URL: FakeResponse(403, json_data={"detail": "Permission denied."})}))

    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        api.get_json(COURSE_INFO_URL)

    assert "HTTP 403" in caplog.text and "Permission denied" in caplog.text
    assert "Check that your bearer token or browser cookies are valid" in caplog.text


def test_get_json_handles_an_error_body_that_is_no_object(caplog):
    api = UdemyAPI(FakeSession({COURSE_INFO_URL: FakeResponse(500, json_data=[{"_class": "course"}])}))

    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        data = api.get_json(COURSE_INFO_URL)

    assert data == [{"_class": "course"}]
    assert f"Udemy returned HTTP 500 for {COURSE_INFO_URL}" in caplog.text


@pytest.mark.parametrize("status_code", [401, 403])
def test_get_json_stops_with_a_hint_when_udemy_sends_a_login_page(caplog, status_code):
    api = UdemyAPI(FakeSession({COURSE_INFO_URL: FakeResponse(status_code, text="<html>Please log in</html>")}))

    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME), pytest.raises(SystemExit) as exit_info:
        api.get_json(COURSE_INFO_URL)

    assert exit_info.value.code == 1
    assert f"unexpected response (HTTP {status_code})" in caplog.text
    assert "Check that your bearer token or browser cookies are valid" in caplog.text


def test_get_json_stops_when_udemy_sends_something_else(caplog):
    api = UdemyAPI(FakeSession({COURSE_INFO_URL: FakeResponse(503, text="<html>Just a moment...</html>")}))

    with caplog.at_level(logging.DEBUG, logger=LOGGER_NAME), pytest.raises(SystemExit) as exit_info:
        api.get_json(COURSE_INFO_URL)

    assert exit_info.value.code == 1
    assert "try again later" in caplog.text
    assert "bearer token" not in caplog.text
    # the body goes to the debug log
    assert "Response body: <html>Just a moment...</html>" in caplog.text


def test_get_json_stops_when_udemy_cannot_be_reached(caplog):
    api = UdemyAPI(FakeSession({COURSE_INFO_URL: requests.exceptions.ConnectionError("offline")}))

    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME), pytest.raises(SystemExit) as exit_info:
        api.get_json(COURSE_INFO_URL)

    assert exit_info.value.code == 1
    assert "Couldn't reach Udemy: offline. Check your internet connection" in caplog.text


# --- get_all_pages -----------------------------------------------------------------------------------------


def test_all_pages_are_followed_and_combined(caplog):
    pages = "https://www.udemy.com/api-2.0/courses/900001/subscriber-curriculum-items/"
    session = FakeSession(
        {
            f"{pages}?page=1": FakeResponse(json_data={"count": 5, "next": f"{pages}?page=2", "results": [1, 2]}),
            f"{pages}?page=2": FakeResponse(json_data={"count": 5, "next": f"{pages}?page=3", "results": [3]}),
            f"{pages}?page=3": FakeResponse(json_data={"count": 5, "next": None, "results": [4, 5]}),
        }
    )

    with caplog.at_level(logging.INFO, logger=LOGGER_NAME):
        data = UdemyAPI(session).get_all_pages(f"{pages}?page=1", description="course curriculum")

    assert data["results"] == [1, 2, 3, 4, 5]
    assert data["count"] == 5
    # the estimate comes from the count and the size of the first page
    assert "Downloading course curriculum.. (Page 2/3)" in caplog.text
    assert "Downloading course curriculum.. (Page 3/3)" in caplog.text
    assert len(session.requests) == 3


def test_a_single_page_makes_a_single_request():
    url = "https://www.udemy.com/api-2.0/quizzes/930001/assessments/"
    session = FakeSession({url: FakeResponse(json_data={"count": 1, "next": None, "results": [{"id": 1}]})})

    assert UdemyAPI(session).get_all_pages(url)["results"] == [{"id": 1}]
    assert session.requests == [url]


def test_a_response_that_is_no_object_has_no_results():
    session = FakeSession({"https://x.invalid/page": FakeResponse(json_data=[1, 2])})

    assert UdemyAPI(session).get_all_pages("https://x.invalid/page") == {"results": []}


@pytest.mark.parametrize("body", [{"detail": "Not found."}, {"count": 0, "next": None}])
def test_a_response_without_a_results_list_has_no_results(body):
    session = FakeSession({"https://x.invalid/page": FakeResponse(json_data=body)})

    assert UdemyAPI(session).get_all_pages("https://x.invalid/page")["results"] == []


def test_an_error_on_a_later_page_keeps_the_pages_so_far(caplog):
    pages = "https://x.invalid/items/"
    session = FakeSession(
        {
            f"{pages}?page=1": FakeResponse(json_data={"count": 4, "next": f"{pages}?page=2", "results": [1]}),
            f"{pages}?page=2": FakeResponse(500, json_data={"detail": "boom"}),
        }
    )

    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        data = UdemyAPI(session).get_all_pages(f"{pages}?page=1")

    assert data["results"] == [1]
    assert "Udemy returned HTTP 500" in caplog.text


# --- extract_course_info ------------------------------------------------------------------------------------


def test_the_course_is_looked_up_by_its_name(load_json_fixture):
    session = FakeSession({SEARCH_URL: FakeResponse(json_data=load_json_fixture("course_info.json"))})

    course_id, portal_name, info = UdemyAPI(session).extract_course_info(COURSE_PAGE_URL)

    assert (course_id, portal_name) == (COURSE_ID, "www")
    assert info["title"] == "Example Course"
    assert session.requests == [SEARCH_URL]


def test_the_course_is_looked_up_by_its_id_when_the_url_holds_one(load_json_fixture):
    url = COURSE_SEARCH.format(portal_name="www", course_name=str(COURSE_ID))
    session = FakeSession({url: FakeResponse(json_data=load_json_fixture("course_info.json"))})

    course_id, _, _ = UdemyAPI(session).extract_course_info(f"https://www.udemy.com/course/{COURSE_ID}/")

    assert course_id == COURSE_ID
    assert session.requests == [url]


def test_the_course_is_looked_up_in_the_other_course_lists_in_turn():
    """Lists are tried in turn until one of them has the course."""
    session = FakeSession(
        {SEARCH_URL: FakeResponse(json_data=NO_RESULTS), MY_COURSES: FakeResponse(json_data={"results": [course()]})}
    )

    course_id, _, found = UdemyAPI(session).extract_course_info(COURSE_PAGE_URL)

    assert (course_id, found["id"]) == (COURSE_ID, COURSE_ID)
    assert session.requests == [SEARCH_URL, MY_COURSES]


def test_a_course_that_no_list_has_is_read_from_its_page():
    session = FakeSession(
        {
            SEARCH_URL: FakeResponse(json_data=NO_RESULTS),
            # the archived courses are the same list with one more parameter
            MY_COURSES: FakeResponse(json_data=NO_RESULTS),
            SUBSCRIPTION_COURSES_URL.format(portal_name="www").split("?")[0]: FakeResponse(json_data=NO_RESULTS),
            "https://www.udemy.com/api-2.0/users/me/subscribed-courses-collections": FakeResponse(
                json_data=NO_RESULTS
            ),
            COURSE_PAGE_URL: FakeResponse(text=course_page_html(COURSE_ID)),
            COURSE_INFO_URL: FakeResponse(json_data=course()),
        }
    )

    course_id, portal_name, info = UdemyAPI(session).extract_course_info(COURSE_PAGE_URL)

    assert (course_id, portal_name, info["published_title"]) == (COURSE_ID, "www", COURSE_SLUG)
    # every list was tried before the page
    assert session.requests[-2:] == [COURSE_PAGE_URL, COURSE_INFO_URL]
    assert len(session.requests) == 7


def test_a_subscription_course_is_read_from_its_page_straight_away():
    session = FakeSession(
        {
            COURSE_PAGE_URL: FakeResponse(text=course_page_html(COURSE_ID)),
            COURSE_INFO_URL: FakeResponse(json_data=course()),
        }
    )

    course_id, _, info = UdemyAPI(session).extract_course_info(COURSE_PAGE_URL, is_subscription_course=True)

    assert (course_id, info["id"]) == (COURSE_ID, COURSE_ID)
    assert session.requests == [COURSE_PAGE_URL, COURSE_INFO_URL]


def test_a_course_page_without_its_data_stops_with_the_causes(caplog):
    session = FakeSession({COURSE_PAGE_URL: FakeResponse(text="<html><body>Please log in</body></html>")})

    with caplog.at_level(logging.ERROR, logger=LOGGER_NAME), pytest.raises(SystemExit) as exit_info:
        UdemyAPI(session).extract_course_info(COURSE_PAGE_URL, is_subscription_course=True)

    assert exit_info.value.code == 1
    assert "Could not find course data" in caplog.text
    assert "cookies.txt" in caplog.text and "should end with /learn" in caplog.text
    assert session.terminated


def test_a_course_that_cannot_be_found_at_all_stops():
    session = FakeSession(
        {
            SEARCH_URL: FakeResponse(json_data=NO_RESULTS),
            MY_COURSES: FakeResponse(json_data=NO_RESULTS),
            COURSE_PAGE_URL: FakeResponse(text=course_page_html(COURSE_ID)),
            COURSE_INFO_URL: FakeResponse(json_data={}),
        }
    )

    with pytest.raises(SystemExit) as exit_info:
        UdemyAPI(session).extract_course_info(COURSE_PAGE_URL, is_subscription_course=True)

    assert exit_info.value.code == 1


def test_course_info_that_is_an_error_is_passed_on_for_the_caller_to_report():
    session = FakeSession(
        {
            COURSE_PAGE_URL: FakeResponse(text=course_page_html(COURSE_ID)),
            COURSE_INFO_URL: FakeResponse(403, json_data={"detail": "Permission denied."}),
        }
    )

    course_id, portal_name, info = UdemyAPI(session).extract_course_info(COURSE_PAGE_URL, is_subscription_course=True)

    assert (course_id, portal_name, info) == (None, "www", {"detail": "Permission denied."})


def test_extract_course_info_stops_on_a_url_without_a_course(caplog):
    session = FakeSession()

    with caplog.at_level(logging.ERROR, logger=LOGGER_NAME), pytest.raises(SystemExit) as exit_info:
        UdemyAPI(session).extract_course_info("https://www.udemy.com/")

    assert exit_info.value.code == 1
    assert "Could not extract course name from URL" in caplog.text
    assert session.requests == []


# --- quizzes ------------------------------------------------------------------------------------------------


def test_a_quiz_is_fetched_with_its_questions(load_json_fixture):
    saved = load_json_fixture("quizzes.json")
    session = FakeSession({QUIZZES: FakeResponse(json_data=saved["normal"])})

    quiz = UdemyAPI(session).get_quiz_with_info("www", 930001)

    assert quiz["_class"] == "assessment"
    assert quiz["_type"] == "normal-quiz"
    assert quiz["contents"] == saved["normal"]["results"]
    assert session.requests == [QUIZZES]


def test_a_coding_assignment_is_split_into_instructions_tests_and_solutions(load_json_fixture):
    session = FakeSession({QUIZZES: FakeResponse(json_data=load_json_fixture("quizzes.json")["coding_assignment"])})

    quiz = UdemyAPI(session).get_quiz_with_info("www", 930001)

    assert quiz["_type"] == "coding-problem"
    assert (quiz["hasInstructions"], quiz["hasTests"], quiz["hasSolutions"]) == (True, True, True)
    assert quiz["contents"]["instructions"].startswith("<p>Implement")
    assert quiz["contents"]["tests"][0]["filename"] == "test_fizzbuzz.py"
    assert quiz["contents"]["solutions"] == []


def test_a_coding_assignment_without_tests_or_solutions_says_so():
    assessment = {
        "_class": "assessment",
        "assessment_type": "coding-problem",
        "prompt": {"instructions": "<p>Go</p>"},
    }
    session = FakeSession({QUIZZES: FakeResponse(json_data={"results": [assessment]})})

    quiz = UdemyAPI(session).get_quiz_with_info("www", 930001)

    assert (quiz["hasInstructions"], quiz["hasTests"], quiz["hasSolutions"]) == (True, False, False)
    assert quiz["contents"]["tests"] == "(None)"


def test_a_coding_problem_among_other_questions_makes_a_normal_quiz(load_json_fixture):
    """Only a coding assignment that is the whole quiz is written as one."""
    saved = load_json_fixture("quizzes.json")
    results = saved["coding_assignment"]["results"] + saved["normal"]["results"]
    session = FakeSession({QUIZZES: FakeResponse(json_data={"results": results})})

    quiz = UdemyAPI(session).get_quiz_with_info("www", 930001)

    assert quiz["_type"] == "normal-quiz"
    assert len(quiz["contents"]) == 3


def test_a_question_without_a_class_makes_a_normal_quiz():
    question = {"id": 1, "assessment_type": "multiple-choice", "prompt": {"question": "<p>Why?</p>"}}
    session = FakeSession({QUIZZES: FakeResponse(json_data={"results": [question]})})

    quiz = UdemyAPI(session).get_quiz_with_info("www", 930001)

    assert quiz["_class"] is None
    assert quiz["_type"] == "normal-quiz"
    assert quiz["contents"] == [question]


def test_a_quiz_without_questions_is_reported_not_a_crash(load_json_fixture, caplog):
    """quiz_json[0] raised IndexError on an empty list."""
    session = FakeSession({QUIZZES: FakeResponse(json_data=load_json_fixture("quizzes.json")["no_questions"])})

    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        quiz = UdemyAPI(session).get_quiz_with_info("www", 930001)

    assert quiz is None
    assert "Quiz 930001 has no questions" in caplog.text


# --- practices ----------------------------------------------------------------------------------------------


def test_a_practice_is_fetched_with_its_instructions_solutions_and_questions(load_json_fixture):
    saved = load_json_fixture("practice.json")
    names = dict(portal_name="www", practice_id=940001, course_id=COURSE_ID)
    session = FakeSession(
        {
            PRACTICE_URL.format(**names): FakeResponse(json_data=saved["practice"]),
            PRACTICE_COMPONENTS_URL.format(component_type="instruction", **names): FakeResponse(
                json_data=saved["instruction_components"]
            ),
            PRACTICE_COMPONENTS_URL.format(component_type="solution", **names): FakeResponse(
                json_data=saved["solution_components"]
            ),
            PRACTICE_QUESTIONS_URL.format(**names): FakeResponse(json_data=saved["questions"]),
        }
    )

    info = UdemyAPI(session).get_practice_with_info("www", COURSE_ID, 940001)

    assert info["_class"] == "practice"
    assert info["estimated_duration"] == 15
    assert [c["id"] for c in info["instructions"]] == [991001, 991002]
    assert [c["id"] for c in info["solutions"]] == [991101]
    assert info["questions"][0]["answer"] == "python --version"
    assert len(session.requests) == 4


def test_the_video_of_a_practice_is_the_largest_mp4():
    url = PRACTICE_VIDEO_ASSET_URL.format(portal_name="www", asset_id=991003)
    api = UdemyAPI(
        FakeSession(
            {
                url: FakeResponse(
                    json_data={
                        "media_sources": [
                            {"type": "video/mp4", "label": "360", "src": "https://x.invalid/360.mp4"},
                            {"type": "video/mp4", "label": "1080", "src": "https://x.invalid/1080.mp4"},
                            {"type": "application/x-mpegURL", "label": "Auto", "src": "https://x.invalid/a.m3u8"},
                            {"type": "video/mp4", "label": "720", "src": "https://x.invalid/720.mp4"},
                        ]
                    }
                )
            }
        )
    )

    assert api.get_practice_video_url("www", 991003) == "https://x.invalid/1080.mp4"


def test_a_practice_video_without_an_mp4_is_reported(caplog):
    url = PRACTICE_VIDEO_ASSET_URL.format(portal_name="www", asset_id=991003)
    api = UdemyAPI(FakeSession({url: FakeResponse(json_data={"media_sources": []})}))

    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        assert api.get_practice_video_url("www", 991003) is None

    assert "No MP4 sources found for practice video asset 991003" in caplog.text


def test_the_file_of_a_practice_asset_is_its_first_download_link():
    url = PRACTICE_SUPPLEMENTARY_ASSET_URL.format(portal_name="www", practice_id=940001, asset_id=991003)
    api = UdemyAPI(
        FakeSession({url: FakeResponse(json_data={"download_urls": {"File": [{"file": "https://x.invalid/a.txt"}]}})})
    )

    assert api.get_practice_asset_url("www", 940001, 991003) == "https://x.invalid/a.txt"


@pytest.mark.parametrize("body", [{}, {"download_urls": None}, {"download_urls": {"File": []}}])
def test_a_practice_asset_without_a_download_link_is_reported(caplog, body):
    url = PRACTICE_SUPPLEMENTARY_ASSET_URL.format(portal_name="www", practice_id=940001, asset_id=991003)
    api = UdemyAPI(FakeSession({url: FakeResponse(json_data=body)}))

    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        assert api.get_practice_asset_url("www", 940001, 991003) is None

    assert "No download link found for practice asset 991003" in caplog.text


# --- licenses and role plays ----------------------------------------------------------------------------------


def lecture_url(lecture_id=920004):
    """The start of the lecture url: the request ends in a random number that keeps caches from answering."""
    return LECTURE_URL.format(portal_name="www", course_id=COURSE_ID, lecture_id=lecture_id, rand="").rsplit("q=", 1)[
        0
    ]


def test_the_media_license_token_of_a_lecture_is_read_from_its_asset():
    session = FakeSession({lecture_url(): FakeResponse(json_data={"asset": {"media_license_token": "a-token"}})})

    assert UdemyAPI(session).get_media_license_token("www", COURSE_ID, 920004) == "a-token"
    assert session.requests[0].startswith(f"{lecture_url()}q=")


def test_a_lecture_without_a_license_token_is_an_error():
    session = FakeSession({lecture_url(): FakeResponse(404, json_data={"detail": "Not found."})})

    with pytest.raises(requests.exceptions.HTTPError):
        UdemyAPI(session).get_media_license_token("www", COURSE_ID, 920004)


@pytest.fixture
def real_session(monkeypatch):
    """A real Session, so that cookies can be set, with _get and _post answered from a table."""
    session = Session()
    session.fake = FakeSession()
    monkeypatch.setattr(session, "_get", session.fake._get)
    monkeypatch.setattr(session, "_post", session.fake._post)
    yield session
    session.terminate()


def test_a_role_play_is_read_from_the_course_page(real_session):
    real_session.fake.routes[role_play_url()] = FakeResponse(text=fixture_text("role_play_page.html"))

    role_play = UdemyAPI(real_session).fetch_role_play("www", COURSE_SLUG, 950001, bearer_token="the-token")

    assert role_play["aiCharacter"]["name"] == "Alex"
    assert real_session.fake.requests == [role_play_url()]
    # the course page only opens for a logged-in browser: the bearer token is set as its session cookie
    assert real_session._session.cookies.get("access_token") == "the-token"


def test_the_role_play_cookie_is_set_for_the_portal_of_the_course(real_session):
    """It used to be set for www.udemy.com whatever the portal, which left business portals locked out."""
    real_session.fake.routes[role_play_url("mycompany")] = FakeResponse(text=fixture_text("role_play_page.html"))

    UdemyAPI(real_session).fetch_role_play("mycompany", COURSE_SLUG, 950001, bearer_token="the-token")

    cookie = next(c for c in real_session._session.cookies.jar if c.name == "access_token")
    assert cookie.domain == "mycompany.udemy.com"
    assert real_session.fake.requests == [role_play_url("mycompany")]


def test_the_cookies_of_a_browser_are_not_replaced_for_a_role_play(real_session):
    """With --browser the account's own session cookie is already there."""
    real_session._session.cookies.set("access_token", "from-the-browser", domain="www.udemy.com")
    real_session.fake.routes[role_play_url()] = FakeResponse(text=fixture_text("role_play_page.html"))

    UdemyAPI(real_session).fetch_role_play("www", COURSE_SLUG, 950001)

    assert real_session._session.cookies.get("access_token") == "from-the-browser"
