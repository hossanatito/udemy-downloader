import atexit
import json
import logging
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from curl_cffi import requests

from udemy_downloader.config import DownloadConfig
from udemy_downloader.constants import (
    COURSE_SEARCH,
    COURSE_URL,
    CURRICULUM_ITEMS_URL,
    LOGGER_NAME,
    PRACTICE_COMPONENTS_URL,
    PRACTICE_QUESTIONS_URL,
    PRACTICE_SUPPLEMENTARY_ASSET_URL,
    PRACTICE_URL,
    QUIZ_URL,
    ROLE_PLAY_URL,
)
from udemy_downloader.Udemy import Udemy

from helpers import (
    COURSE_ID,
    COURSE_SLUG,
    EXAMPLE_COURSE_URL,
    FIXTURES_DIR,
    PORTAL_NAME,
    SAMPLE_VTT,
    FakeResponse,
    FakeSession,
    FakeYoutubeDL,
    fixture_text,
    parse_curriculum,
)


@pytest.fixture
def fixtures_dir() -> Path:
    return FIXTURES_DIR


@pytest.fixture
def load_fixture(fixtures_dir):
    def _load(name: str) -> str:
        return fixture_text(name)

    return _load


@pytest.fixture
def load_json_fixture():
    def _load(name: str):
        return json.loads(fixture_text(name))

    return _load


@pytest.fixture
def curriculum(load_json_fixture) -> dict:
    """The saved subscriber-curriculum-items response of the example course."""
    return load_json_fixture("curriculum.json")


@pytest.fixture
def parsed_course(curriculum) -> dict:
    """The saved curriculum after parse_course_data()."""
    return parse_curriculum(curriculum)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Fail the test instead of letting it reach Udemy: every Session goes through request()."""

    def blocked(self, method, url, **kwargs):
        raise AssertionError(f"the test tried to reach the network: {method} {url}")

    monkeypatch.setattr(requests.Session, "request", blocked)


# the tools the downloader starts; tests marked `real_tools` run the real ones
TOOLS = {"aria2c", "ffmpeg", "yt-dlp", "yt_dlp"}


@pytest.fixture(autouse=True)
def no_real_tools(monkeypatch, request):
    """Fail the test if it starts aria2c, ffmpeg or yt-dlp instead of using the fakes.

    A forgotten fake would otherwise hang on retries, or download something into tmp_path.
    """
    if request.node.get_closest_marker("real_tools"):
        return
    real_popen, real_run = subprocess.Popen, subprocess.run

    def guard(args):
        """The name of the tool the test tried to start, or None."""
        program = args[0] if isinstance(args, (list, tuple)) and args else None
        tool = Path(program).stem.lower() if isinstance(program, str) else None
        if tool in TOOLS:
            raise AssertionError(f"the test tried to start {tool}: use the fake_aria2 or tools fixture")

    class GuardedPopen(real_popen):
        def __init__(self, args, *more, **options):
            guard(args)
            super().__init__(args, *more, **options)

    def guarded_run(args, *more, **options):
        guard(args)
        return real_run(args, *more, **options)

    monkeypatch.setattr(subprocess, "Popen", GuardedPopen)
    monkeypatch.setattr(subprocess, "run", guarded_run)


@pytest.fixture
def logs(caplog):
    """caplog with every message of the application logger captured, whatever its level."""
    with caplog.at_level(logging.DEBUG, logger=LOGGER_NAME):
        yield caplog


@pytest.fixture(autouse=True)
def fake_ytdlp(monkeypatch):
    """extract_mpd() reads the DASH manifest through yt-dlp; answer it from the saved format list."""
    monkeypatch.setattr("udemy_downloader.parser.yt_dlp", SimpleNamespace(YoutubeDL=FakeYoutubeDL))


@pytest.fixture
def mpd_formats(monkeypatch):
    """Serve a custom format list from the fake yt-dlp for one test."""

    def _set(formats):
        monkeypatch.setattr(FakeYoutubeDL, "formats", formats)

    return _set


@pytest.fixture
def app_logger():
    """The application logger. Handlers and the level set by Udemy() are reset after the test."""
    logger = logging.getLogger(LOGGER_NAME)
    level, handlers = logger.level, list(logger.handlers)
    yield logger
    for handler in list(logger.handlers):
        if handler not in handlers:
            logger.removeHandler(handler)
            handler.close()
    logger.setLevel(level)


def default_routes(load_json_fixture) -> dict:
    """Responses for every url that the saved fixtures refer to."""
    quizzes = load_json_fixture("quizzes.json")
    practice = load_json_fixture("practice.json")
    course = load_json_fixture("course_info.json")
    hls_root = "https://media.example.invalid/assets/960001/hls/"
    hls_variant = FakeResponse(text=fixture_text("hls_variant.m3u8"))
    return {
        COURSE_SEARCH.format(portal_name=PORTAL_NAME, course_name=COURSE_SLUG): FakeResponse(json_data=course),
        COURSE_URL.format(portal_name=PORTAL_NAME, course_id=COURSE_ID): FakeResponse(json_data=course["results"][0]),
        CURRICULUM_ITEMS_URL.format(portal_name=PORTAL_NAME, course_id=COURSE_ID): FakeResponse(
            json_data=load_json_fixture("curriculum.json")
        ),
        f"{hls_root}index.m3u8": FakeResponse(text=fixture_text("hls_master.m3u8")),
        f"{hls_root}1080/": hls_variant,
        f"{hls_root}720/": hls_variant,
        f"{hls_root}audio/": hls_variant,
        QUIZ_URL.format(portal_name=PORTAL_NAME, quiz_id=930001): FakeResponse(json_data=quizzes["normal"]),
        PRACTICE_URL.format(portal_name=PORTAL_NAME, practice_id=940001, course_id=COURSE_ID): FakeResponse(
            json_data=practice["practice"]
        ),
        PRACTICE_COMPONENTS_URL.format(
            portal_name=PORTAL_NAME, practice_id=940001, component_type="instruction", course_id=COURSE_ID
        ): FakeResponse(json_data=practice["instruction_components"]),
        PRACTICE_COMPONENTS_URL.format(
            portal_name=PORTAL_NAME, practice_id=940001, component_type="solution", course_id=COURSE_ID
        ): FakeResponse(json_data=practice["solution_components"]),
        PRACTICE_QUESTIONS_URL.format(portal_name=PORTAL_NAME, practice_id=940001, course_id=COURSE_ID): FakeResponse(
            json_data=practice["questions"]
        ),
        PRACTICE_SUPPLEMENTARY_ASSET_URL.format(portal_name=PORTAL_NAME, practice_id=940001, asset_id=991003): (
            FakeResponse(json_data=practice["asset_download_urls"])
        ),
        ROLE_PLAY_URL.format(portal_name=PORTAL_NAME, course_name=COURSE_SLUG, role_play_id=950001): FakeResponse(
            text=fixture_text("role_play_page.html")
        ),
        # posted to when a device asks for a license; tests that get that far stub the CDM out
        "https://www.udemy.com/media-license-server/validate-auth-token": FakeResponse(content=b"license"),
    }


@pytest.fixture
def make_app(tmp_path, monkeypatch, app_logger, load_json_fixture):
    """Build Udemy() inside tmp_path, with the network answered from the saved fixtures.

    Extra routes are merged over the default ones. app.fake_session records every url requested. Downloading
    the tracks of a DRM lecture is covered by test_downloader.py; here it only saves the lecture.
    """
    created: list[Udemy] = []

    def handle_segments(url, format_id, lecture_id, video_title, output_path, chapter_dir, **kwargs):
        Path(output_path).write_bytes(b"a DRM lecture, decrypted and merged")
        return True

    def _make(routes=None, confirm=None, on_event=None, control=None, **config_overrides) -> Udemy:
        config = DownloadConfig(
            course_url=EXAMPLE_COURSE_URL,
            base_dir=tmp_path / "base",
            out=tmp_path / "out",
            **config_overrides,
        )
        extras = {"confirm": confirm, "on_event": on_event, "control": control}
        app = Udemy(config, **{name: value for name, value in extras.items() if value is not None})
        created.append(app)
        all_routes = default_routes(load_json_fixture)
        all_routes.update(routes or {})
        app.fake_session = FakeSession(all_routes)
        # looked up on the instance, so these shadow the real methods
        monkeypatch.setattr(app.session, "_get", app.fake_session._get)
        monkeypatch.setattr(app.session, "_post", app.fake_session._post)
        monkeypatch.setattr(app.downloader, "handle_segments", handle_segments)
        return app

    yield _make

    for app in created:
        atexit.unregister(app._remove_hls_temp_dir)


@pytest.fixture
def fake_aria2(monkeypatch):
    """download_aria() saves the file itself instead of running aria2c (a caption as a real caption, anything
    else with the url as its content); returns the (url, folder, filename) calls."""
    calls = []

    def fake(url, file_dir, filename, **kwargs):
        calls.append((url, Path(file_dir), filename))
        content = SAMPLE_VTT.encode("utf8") if filename.endswith(".vtt") else b"downloaded from " + url.encode("utf8")
        Path(file_dir, filename).write_bytes(content)
        return 0

    # the modules that imported it by name
    for module in ("udemy_downloader.Udemy", "udemy_downloader.downloader"):
        monkeypatch.setattr(f"{module}.download_aria", fake)
    return calls
