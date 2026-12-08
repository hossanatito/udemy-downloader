"""Tests for the command line (main.py)."""

import argparse
import logging
import sys

import pytest

from udemy_downloader.config import DownloadConfig
from udemy_downloader.constants import LOGGER_NAME
from udemy_downloader.errors import Cancelled, NotSignedIn, SetupError
from udemy_downloader.main import chapter_filter, course_url, int_in_range, main

from helpers import EXAMPLE_COURSE_URL


class Stopped(Exception):
    """Raised in place of the first request, so that main() can be run in a test."""


@pytest.fixture
def started(monkeypatch):
    """Runs main() until it has built the config; returns the config it built."""
    built = []

    def fake_udemy(config):
        built.append(config)
        raise Stopped()

    monkeypatch.setattr("udemy_downloader.main.Udemy", fake_udemy)
    return built


def run_main(monkeypatch, started, *arguments):
    monkeypatch.setattr(sys, "argv", ["udl", *arguments])
    with pytest.raises(Stopped):
        main()
    (config,) = started
    return config


# --- the values an option may have ------------------------------------------------------------------------------


@pytest.mark.parametrize(("value", "expected"), [("16", 16), ("1", 1), ("30", 30)])
def test_a_number_inside_the_range(value, expected):
    assert int_in_range(1, 30)(value) == expected


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("0", "must be between 1 and 30, got 0"),
        ("31", "must be between 1 and 30, got 31"),
        ("-1", "must be between 1 and 30, got -1"),
        ("abc", "'abc' is not a whole number"),
        ("2.5", "'2.5' is not a whole number"),
    ],
)
def test_a_number_outside_the_range_is_rejected(value, message):
    with pytest.raises(argparse.ArgumentTypeError, match=message):
        int_in_range(1, 30)(value)


@pytest.mark.parametrize(
    "url",
    [
        "https://www.udemy.com/course/example-course/",
        "http://www.udemy.com/course/example-course",
        "https://mycompany.udemy.com/course/example-course/learn/lecture/920001",
        "https://www.udemy.com/course/900001/",
    ],
)
def test_a_course_url(url):
    assert course_url(url) == url


@pytest.mark.parametrize(
    "url",
    ["example-course", "https://github.com/udemy.com/course/example-course/", "https://udemy.com.evil.example/"],
)
def test_urls_that_are_no_course_on_udemy_are_rejected(url):
    with pytest.raises(argparse.ArgumentTypeError, match="doesn't look like a Udemy course URL"):
        course_url(url)


def test_a_chapter_filter_is_checked_when_it_is_read():
    assert chapter_filter("1,3-5") == "1,3-5"

    with pytest.raises(argparse.ArgumentTypeError, match="the start is after the end"):
        chapter_filter("5-3")


# --- the options end up in the config ------------------------------------------------------------------------------


def test_the_options_are_passed_on_as_one_config(monkeypatch, started):
    config = run_main(
        monkeypatch,
        started,
        EXAMPLE_COURSE_URL,
        "-b",
        "the-token",
        "-q",
        "720",
        "-l",
        "de",
        "-cd",
        "8",
        "--base-dir",
        "D:/udemy",
        "--out",
        "D:/videos",
        "--download-assets",
        "--download-captions",
        "--download-quizzes",
        "--keep-vtt",
        "--skip-hls",
        "--use-h265",
        "--h265-crf",
        "20",
        "--h265-preset",
        "faster",
        "-n",
        "--chapter",
        "1,3",
        "--log-level",
        "debug",
        "-y",
        "--save-to-file",
        "--load-from-file",
    )

    assert isinstance(config, DownloadConfig)
    assert (config.course_url, config.bearer_token, config.quality, config.lang) == (
        EXAMPLE_COURSE_URL,
        "the-token",
        720,
        "de",
    )
    assert (config.concurrent_downloads, config.base_dir, config.out) == (8, "D:/udemy", "D:/videos")
    assert (config.download_assets, config.download_captions, config.download_quizzes) == (True, True, True)
    assert (config.keep_vtt, config.skip_hls, config.use_h265, config.use_nvenc) == (True, True, True, False)
    assert (config.h265_crf, config.h265_preset) == (20, "faster")
    assert (config.use_continuous_lecture_numbers, config.chapter_filter_raw) == (True, "1,3")
    # the log level is put under the name the program uses, whatever case it was given in
    assert config.log_level_str == "DEBUG"
    assert (config.assume_yes, config.save_to_file, config.load_from_file) == (True, True, True)
    # options that weren't given keep their defaults
    assert (config.skip_lectures, config.info, config.id_as_course_name, config.device) == (False, False, False, None)


@pytest.mark.parametrize("option", ["--browser", "--device"])
def test_an_option_takes_a_value(monkeypatch, started, option):
    config = run_main(
        monkeypatch, started, EXAMPLE_COURSE_URL, option, "firefox" if option == "--browser" else "mine"
    )

    assert (config.browser, config.device) == (("firefox", None) if option == "--browser" else (None, "mine"))


def test_nvenc_its_own_presets_and_the_browser_for_cookies(monkeypatch, started):
    config = run_main(
        monkeypatch, started, EXAMPLE_COURSE_URL, "--use-nvenc", "--h265-preset", "P7", "--browser", "edge"
    )

    assert (config.use_nvenc, config.use_h265, config.h265_preset, config.browser) == (True, False, "p7", "edge")


@pytest.mark.parametrize("encoder", ["auto", "libx265", "nvenc", "qsv", "amf"])
def test_the_h265_encoder_can_be_chosen(monkeypatch, started, encoder):
    config = run_main(monkeypatch, started, EXAMPLE_COURSE_URL, "--h265-encoder", encoder.upper())

    assert config.h265_encoder == encoder


def test_the_h265_encoder_is_libx265_unless_chosen(monkeypatch, started):
    assert run_main(monkeypatch, started, EXAMPLE_COURSE_URL).h265_encoder == "libx265"


def test_nvenc_presets_go_with_the_nvenc_encoder(monkeypatch, started):
    config = run_main(monkeypatch, started, EXAMPLE_COURSE_URL, "--h265-encoder", "nvenc", "--h265-preset", "p6")

    assert config.h265_preset == "p6"


# --- what is refused -------------------------------------------------------------------------------------------------


def usage_error(monkeypatch, capsys, *arguments):
    """argparse ends the program with exit code 2 and a message on stderr; returns the message."""
    monkeypatch.setattr(sys, "argv", ["udl", *arguments])
    with pytest.raises(SystemExit) as exit_info:
        main()
    assert exit_info.value.code == 2
    return capsys.readouterr().err


def test_a_bearer_token_and_a_browser_cannot_be_used_together(monkeypatch, capsys):
    message = usage_error(monkeypatch, capsys, EXAMPLE_COURSE_URL, "-b", "the-token", "--browser", "chrome")

    assert "not allowed with argument" in message


def test_a_course_url_has_to_be_given(monkeypatch, capsys):
    message = usage_error(monkeypatch, capsys, "example-course")

    assert "doesn't look like a Udemy course URL" in message


def test_an_unknown_browser_is_rejected(monkeypatch, capsys):
    message = usage_error(monkeypatch, capsys, EXAMPLE_COURSE_URL, "--browser", "netscape")

    assert "invalid choice: 'netscape'" in message


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (("--h265-preset", "p4"), "is an NVENC preset, use it with --use-nvenc"),
        (("--use-nvenc", "--h265-preset", "slowish"), "isn't a valid preset for NVENC"),
        (("--h265-preset", "turbo"), "isn't a valid preset"),
        (("--h265-preset", "p9", "--use-nvenc"), "isn't a valid preset for NVENC"),
        (("--h265-encoder", "auto", "--h265-preset", "p4"), "is an NVENC preset"),
        (("--h265-encoder", "qsv", "--use-nvenc"), "can't be used with --h265-encoder qsv"),
        (("--h265-encoder", "vaapi"), "invalid choice: 'vaapi'"),
    ],
)
def test_a_preset_the_encoder_does_not_have_is_rejected(monkeypatch, capsys, arguments, message):
    error = usage_error(monkeypatch, capsys, EXAMPLE_COURSE_URL, *arguments)

    assert message in error


def test_a_quality_outside_the_range_is_rejected(monkeypatch, capsys):
    error = usage_error(monkeypatch, capsys, EXAMPLE_COURSE_URL, "-q", "5000")

    assert "must be between 1 and 4320, got 5000" in error


# --- errors that stop the run ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("error", "exit_code", "level"),
    [
        (NotSignedIn("No bearer token was provided"), 1, "CRITICAL"),
        (SetupError("> Failed to find FFmpeg!"), 1, "CRITICAL"),
        (Cancelled("Probably wise. Please remove the --info argument and try again."), 0, "INFO"),
    ],
)
def test_an_error_that_stops_the_run_is_logged_and_becomes_the_exit_code(
    monkeypatch, caplog, error, exit_code, level
):
    def fake_udemy(config):
        raise error

    monkeypatch.setattr("udemy_downloader.main.Udemy", fake_udemy)
    monkeypatch.setattr(sys, "argv", ["udl", EXAMPLE_COURSE_URL])

    with caplog.at_level(logging.INFO, logger=LOGGER_NAME), pytest.raises(SystemExit) as exit_info:
        main()

    assert exit_info.value.code == exit_code
    assert [(record.levelname, record.getMessage()) for record in caplog.records] == [(level, str(error))]


def test_an_output_path_that_is_a_file_stops_the_run(monkeypatch, tmp_path, caplog):
    class App:
        def __init__(self, config):
            pass

        def pre_check(self):
            pass

    output = tmp_path / "a-file"
    output.write_text("", encoding="utf8")
    monkeypatch.setattr("udemy_downloader.main.Udemy", App)
    monkeypatch.setattr(sys, "argv", ["udl", EXAMPLE_COURSE_URL, "-o", str(output)])

    with caplog.at_level(logging.INFO, logger=LOGGER_NAME), pytest.raises(SystemExit) as exit_info:
        main()

    assert exit_info.value.code == 1
    assert "The output path is a file" in caplog.text
