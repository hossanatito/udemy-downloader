"""Tests for the command-line options (DownloadConfig) and the folders they spread out over (AppPaths)."""

from udemy_downloader.config import AppPaths, DownloadConfig

from helpers import EXAMPLE_COURSE_URL


def test_the_defaults():
    config = DownloadConfig(course_url=EXAMPLE_COURSE_URL)

    assert (config.bearer_token, config.browser, config.lang, config.quality) == (None, None, None, None)
    assert (config.h265_crf, config.h265_preset, config.concurrent_downloads, config.log_level_str) == (
        28,
        "medium",
        1,
        "INFO",
    )
    assert (config.chapter_filter_raw, config.device, config.out, config.base_dir) == (None, None, None, None)
    flags = (
        "is_subscription_course",
        "skip_hls",
        "download_assets",
        "download_captions",
        "download_quizzes",
        "skip_lectures",
        "keep_vtt",
        "load_from_file",
        "save_to_file",
        "info",
        "use_h265",
        "use_nvenc",
        "id_as_course_name",
        "use_continuous_lecture_numbers",
        "assume_yes",
    )
    assert not any(getattr(config, flag) for flag in flags)


def test_without_a_base_directory_everything_is_relative_to_the_working_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    paths = AppPaths.from_base()

    assert paths.base_dir == tmp_path
    assert paths.download_dir == tmp_path / "downloads"
    assert paths.key_file_path == tmp_path / "keyfile.json"


def test_everything_is_kept_under_the_base_directory(tmp_path):
    base = tmp_path / "somewhere else"

    paths = AppPaths.from_base(str(base))

    assert paths.base_dir == base
    assert paths.download_dir == base / "downloads"
    assert (paths.devices_dir, paths.saved_dir, paths.log_dir, paths.temp_dir) == (
        base / "devices",
        base / "saved",
        base / "logs",
        base / "temp",
    )
    assert (paths.key_file_path, paths.cookies_path) == (base / "keyfile.json", base / "cookies.txt")


def test_the_download_folder_can_be_set_on_its_own(tmp_path):
    paths = AppPaths.from_base(tmp_path / "base", out=tmp_path / "videos")

    assert paths.download_dir == tmp_path / "videos"
    # everything else stays under the base directory
    assert paths.key_file_path == tmp_path / "base" / "keyfile.json"
    assert paths.log_dir == tmp_path / "base" / "logs"
