"""Fakes and helper functions shared by the tests. Fixtures are in conftest.py."""

import copy
import json
from pathlib import Path

from curl_cffi import requests

from udemy_downloader.parser import parse_course_data

FIXTURES_DIR = Path(__file__).parent / "fixtures"

# the course that the saved fixtures belong to
EXAMPLE_COURSE_URL = "https://www.udemy.com/course/example-course/"
COURSE_ID = 900001
COURSE_SLUG = "example-course"
PORTAL_NAME = "www"

# the folders the saved course is downloaded into: one for the course's slug, then one per chapter.
# A chapter is numbered by its place among all the course's items, which is why the second one is 05.
COURSE_FOLDER = COURSE_SLUG
CHAPTER_ONE = "01 - Getting Started"
CHAPTER_TWO = "05 - Going Deeper"


# a caption file as aria2c would save it, for the fake download
SAMPLE_VTT = "WEBVTT\n\n00:00:01.250 --> 00:00:04.789\nWelcome to the course!\n"


def fixture_text(name: str) -> str:
    return (FIXTURES_DIR / name).read_text(encoding="utf-8")


def parse_curriculum(curriculum: dict, **options) -> dict:
    """parse_course_data() on the saved curriculum, with its course id and names filled in."""
    return parse_course_data(
        curriculum,
        course_id=COURSE_ID,
        course_title="Example Course",
        course_slug=COURSE_SLUG,
        portal_name=PORTAL_NAME,
        **options,
    )


def entry_of(curriculum: dict, item_id: int) -> dict:
    """A raw curriculum item by its id."""
    return next(entry for entry in curriculum["results"] if entry.get("id") == item_id)


def find_lecture(parsed: dict, lecture_id: int) -> dict:
    """A lecture entry of parsed data by its id."""
    return next(
        lecture for chapter in parsed["chapters"] for lecture in chapter["lectures"] if lecture["id"] == lecture_id
    )


def run(app, parsed: dict) -> Path:
    """Download a parsed course with app, as after the course info was fetched; returns the course folder."""
    app.course_id = COURSE_ID
    app.portal_name = PORTAL_NAME
    app.course_slug = COURSE_SLUG
    app.parsed_data = parsed
    app.process_parsed_content()
    return app.download_dir / COURSE_FOLDER


def names(folder: Path) -> list[str]:
    """The names of the entries of a folder, sorted."""
    return sorted(path.name for path in folder.iterdir())


class FakeResponse:
    """Just enough of a curl_cffi Response for the code under test."""

    def __init__(self, status_code=200, text="", json_data=None, headers=None, content=b""):
        self.status_code = status_code
        self.reason = "OK" if status_code < 400 else "Error"
        self.text = text
        self.headers = headers or {}
        self.content = content
        self._json = json_data

    @property
    def ok(self):
        return self.status_code < 400

    def json(self):
        if self._json is None:
            raise ValueError("No JSON object could be decoded")
        return copy.deepcopy(self._json)

    def raise_for_status(self):
        if not self.ok:
            raise requests.exceptions.HTTPError(f"HTTP {self.status_code} {self.reason}")


class FakeSession:
    """Stands in for Session: _get and _post answer from a {url: FakeResponse} table.

    A url is matched exactly, or by the longest table entry it starts with. The table may also hold an
    exception, which is raised instead.
    """

    def __init__(self, routes=None):
        self.routes = dict(routes or {})
        self.requests: list[str] = []
        self.terminated = False

    def _get(self, url, params=None):
        self.requests.append(url)
        return self._answer(url)

    def _post(self, url, data, redirect=True):
        self.requests.append(url)
        return self._answer(url)

    def terminate(self):
        self.terminated = True

    def _answer(self, url):
        matches = [key for key in self.routes if url == key or url.startswith(key)]
        if not matches:
            raise AssertionError(f"no saved response for {url}")
        answer = self.routes[max(matches, key=len)]
        if isinstance(answer, Exception):
            raise answer
        return answer


class FakeYoutubeDL:
    """yt_dlp.YoutubeDL, with the format list read from mpd_formats.json."""

    formats = None

    def __init__(self, params=None):
        self.params = params

    def extract_info(self, url, download=False, force_generic_extractor=False):
        formats = FakeYoutubeDL.formats or json.loads(fixture_text("mpd_formats.json"))["formats"]
        return {"formats": copy.deepcopy(formats)}
