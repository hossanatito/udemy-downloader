"""Tests for the network layer (Phase 2C of docs/FIX_PLAN.md)."""

import logging
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from types import SimpleNamespace

import pytest
from curl_cffi import requests

from udemy_downloader.constants import HEADERS, LOGGER_NAME, VISIT_URL
from udemy_downloader.Session import (
    MAX_RETRIES,
    RETRY_AFTER_MAX,
    RETRY_DELAY_BASE,
    RETRY_DELAY_MAX,
    Session,
    UdemyRequestError,
    _retry_after_seconds,
    _retry_delay,
)

from helpers import FakeResponse

URL = "https://www.udemy.com/api-2.0/courses/900001/"


class Http:
    """Answers the real session's get() and post() from lists of outcomes.

    Each call uses the next outcome (a FakeResponse, or an exception to raise) and records the call.
    """

    def __init__(self):
        self.get_outcomes: list = []
        self.post_outcomes: list = []
        self.gets: list[tuple] = []
        self.posts: list[tuple] = []

    def get(self, url, **kwargs):
        self.gets.append((url, kwargs))
        return self._answer(self.get_outcomes)

    def post(self, url, **kwargs):
        self.posts.append((url, kwargs))
        return self._answer(self.post_outcomes)

    @staticmethod
    def _answer(outcomes):
        assert outcomes, "the session made more requests than the test answered"
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


@pytest.fixture
def session(monkeypatch):
    """A real Session whose requests never leave the process, and which doesn't really sleep."""
    http = Http()
    real = Session(HEADERS)
    monkeypatch.setattr(real._session, "get", http.get)
    monkeypatch.setattr(real._session, "post", http.post)
    sleeps: list[float] = []
    monkeypatch.setattr("udemy_downloader.Session.time", SimpleNamespace(sleep=sleeps.append))
    real.http = http
    real.sleeps = sleeps
    yield real
    real.terminate()


@pytest.fixture
def no_jitter(monkeypatch):
    """Backoff waits take their upper bound, so that they can be compared exactly."""
    monkeypatch.setattr("udemy_downloader.Session.random", SimpleNamespace(uniform=lambda low, high: high))


def http_date(seconds_from_now: float) -> str:
    return format_datetime(datetime.now(timezone.utc) + timedelta(seconds=seconds_from_now), usegmt=True)


# --- _get ---------------------------------------------------------------------------------------------


def test_a_good_response_is_returned_at_once(session):
    response = FakeResponse(200)
    session.http.get_outcomes = [response]

    assert session._get(URL, {"page_size": 200}) is response
    assert session.http.gets == [(URL, {"params": {"page_size": 200}, "timeout": 120})]
    assert session.sleeps == []


@pytest.mark.parametrize("status_code", [429, 502, 503])
def test_rate_limiting_and_server_errors_are_retried(session, caplog, status_code):
    session.http.get_outcomes = [FakeResponse(status_code, headers={"Retry-After": "7"}), FakeResponse(200)]

    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        response = session._get(URL)

    assert response.status_code == 200
    assert len(session.http.gets) == 2
    # the wait the server asked for
    assert session.sleeps == [7.0]
    assert "retrying in 7.0s (attempt 1/10)" in caplog.text


@pytest.mark.parametrize("status_code", [401, 403, 404, 500])
def test_other_error_responses_are_returned_without_retrying(session, caplog, status_code):
    session.http.get_outcomes = [FakeResponse(status_code)]

    with caplog.at_level(logging.ERROR, logger=LOGGER_NAME):
        response = session._get(URL)

    assert response.status_code == status_code
    assert len(session.http.gets) == 1
    assert session.sleeps == []
    assert f"Failed request {URL}: {status_code}" in caplog.text


def test_a_retry_after_longer_than_the_cap_is_capped(session):
    session.http.get_outcomes = [FakeResponse(429, headers={"Retry-After": "3600"}), FakeResponse(200)]

    session._get(URL)

    assert session.sleeps == [RETRY_AFTER_MAX]


def test_without_retry_after_the_wait_doubles_with_every_attempt(session, no_jitter):
    session.http.get_outcomes = [FakeResponse(429) for _ in range(MAX_RETRIES)]

    session._get(URL)

    # 0.8 s, 1.6 s, 3.2 s ... and never more than the maximum
    assert session.sleeps == [0.8, 1.6, 3.2, 6.4, 12.8, 25.6, 30.0, 30.0, 30.0]


def test_without_retry_after_the_wait_is_jittered_inside_the_backoff_window(session):
    """Clients that start together don't retry together."""
    session.http.get_outcomes = [FakeResponse(503) for _ in range(5)] + [FakeResponse(200)]

    session._get(URL)

    assert len(session.sleeps) == 5
    for attempt, delay in enumerate(session.sleeps, 1):
        assert 0 <= delay < min(RETRY_DELAY_BASE * 2 ** (attempt - 1), RETRY_DELAY_MAX)


@pytest.mark.parametrize("error", [requests.exceptions.Timeout, requests.exceptions.ConnectionError])
def test_network_errors_are_retried_with_backoff_and_then_raised(session, caplog, no_jitter, error):
    """They used to end the run at once."""
    session.http.get_outcomes = [error("network problem") for _ in range(MAX_RETRIES)]

    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME), pytest.raises(error):
        session._get(URL)

    assert len(session.http.gets) == MAX_RETRIES
    assert len(session.sleeps) == MAX_RETRIES - 1
    assert f"retrying in 0.8s (attempt 1/{MAX_RETRIES})" in caplog.text
    assert f"retrying in 30.0s (attempt {MAX_RETRIES - 1}/{MAX_RETRIES})" in caplog.text


def test_a_network_error_that_clears_up_does_not_end_the_run(session):
    session.http.get_outcomes = [
        requests.exceptions.ConnectionError("connection reset"),
        requests.exceptions.Timeout("timed out"),
        FakeResponse(200),
    ]

    assert session._get(URL).status_code == 200
    assert len(session.sleeps) == 2


def test_other_request_errors_are_not_retried(session):
    session.http.get_outcomes = [requests.exceptions.RequestException("bad url")]

    with pytest.raises(requests.exceptions.RequestException):
        session._get(URL)

    assert len(session.http.gets) == 1
    assert session.sleeps == []


def test_giving_up_on_a_server_error_returns_its_last_response(session, caplog):
    session.http.get_outcomes = [FakeResponse(503) for _ in range(MAX_RETRIES)]

    with caplog.at_level(logging.ERROR, logger=LOGGER_NAME):
        response = session._get(URL)

    assert response.status_code == 503
    assert len(session.http.gets) == MAX_RETRIES
    assert f"Failed request {URL}: 503" in caplog.text


# --- _post ---------------------------------------------------------------------------------------------


def test_post_returns_the_response(session):
    response = FakeResponse(200)
    session.http.post_outcomes = [response]

    assert session._post(URL, b"challenge", redirect=False) is response
    assert session.http.posts == [(URL, {"data": b"challenge", "allow_redirects": False, "timeout": 120})]


def test_post_raises_a_request_error_with_the_status_and_url(session, caplog):
    """A failed post used to raise a bare Exception."""
    session.http.post_outcomes = [FakeResponse(403, text="denied")]

    with caplog.at_level(logging.DEBUG, logger=LOGGER_NAME), pytest.raises(UdemyRequestError) as info:
        session._post(URL, b"challenge")

    assert info.value.status_code == 403
    assert info.value.url == URL
    assert str(info.value) == "403 Error"
    # the body is only interesting when debugging a license request
    assert "Response body: denied" in caplog.text


# --- headers -------------------------------------------------------------------------------------------


def test_the_bearer_token_is_sent_in_the_udemy_authorization_header(session):
    session._set_auth_headers("the-token")

    assert session._headers["X-Udemy-Authorization"] == "Bearer the-token"
    # the app's basic authorization header stays what it was: no second Authorization header is added
    assert [key for key in session._session.headers if key.lower() == "authorization"] == ["authorization"]
    assert session._session.headers["authorization"] == HEADERS["authorization"]


def test_the_session_sends_the_android_app_headers(session):
    headers = {key.lower(): value for key, value in session._session.headers.items()}

    # the impersonated browser supplies its own User-Agent
    assert "user-agent" not in headers
    assert headers["x-udemy-client-id"] == HEADERS["x-udemy-client-id"]
    assert headers["x-client-name"] == "Udemy-Android"


# --- visit ---------------------------------------------------------------------------------------------


def test_visit_asks_the_portal_for_its_cookies(session):
    session.http.get_outcomes = [FakeResponse(200, text="<html>Udemy</html>")]

    assert session.visit("www") is True
    assert session.http.gets[0][0] == VISIT_URL.format(portal_name="www")


@pytest.mark.parametrize(
    "response",
    [
        FakeResponse(403, text='<script src="/cdn-cgi/challenge-platform/h/b/orchestrate/jsch/v1"></script>'),
        FakeResponse(200, text="<head><title>Just a moment...</title></head>"),
        FakeResponse(503),
    ],
)
def test_visit_reports_a_cloudflare_challenge_or_an_error(session, caplog, response):
    session.http.get_outcomes = [response]

    with caplog.at_level(logging.ERROR, logger=LOGGER_NAME):
        assert session.visit("www") is False

    assert caplog.text


def test_visit_survives_a_network_error(session, caplog):
    session.http.get_outcomes = [requests.exceptions.ConnectionError("offline")]

    with caplog.at_level(logging.ERROR, logger=LOGGER_NAME):
        assert session.visit("www") is False

    assert "Request Exception" in caplog.text


# --- the wait between retries -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("5", 5.0),
        ("0", 0.0),
        # -1 means "never retry": the usual backoff is used instead
        ("-1", None),
        (None, None),
        ("soon", None),
        ("Wed, 21 Oct 2015 07:28:00 GMT", None),
    ],
)
def test_retry_after_seconds(value, expected):
    assert _retry_after_seconds(value) == expected


def test_retry_after_as_a_date_counts_down_to_that_moment():
    assert 3500 < _retry_after_seconds(http_date(3600)) <= 3600
    # a date in the past doesn't wait
    assert _retry_after_seconds(http_date(-60)) is None


@pytest.mark.parametrize(
    ("attempt", "retry_after", "expected"),
    [
        (1, None, 0.8),  # the upper bound of the first window
        (3, None, 3.2),
        (12, None, 30.0),  # never longer than the maximum
        (1, 5.0, 5.0),
        (1, 1000.0, 120.0),  # even when the server asks for longer
    ],
)
def test_retry_delay(monkeypatch, attempt, retry_after, expected):
    monkeypatch.setattr("udemy_downloader.Session.random", SimpleNamespace(uniform=lambda low, high: high))

    assert _retry_delay(attempt, retry_after) == expected
