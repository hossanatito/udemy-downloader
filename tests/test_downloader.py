"""Tests for downloading lectures, captions and DRM tracks (downloader.py)."""

import logging
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from udemy_downloader.config import DownloadConfig
from udemy_downloader.constants import FFMPEG_COMMENT, LICENSE_URL, LOGGER_NAME
from udemy_downloader.downloader import MediaDownloader, gpu_encoder_works
from udemy_downloader.errors import Cancelled
from udemy_downloader.progress import YTDLP_PROGRESS_ARGS
from udemy_downloader.Session import UdemyRequestError

from helpers import SAMPLE_VTT, FakeResponse

COURSE = {"portal_name": "www", "course_id": 900001}
MPD_URL = "https://media.example.invalid/assets/960004/manifest.mpd?token=FAKE_TOKEN"
HLS = {
    "type": "hls",
    "height": 1080,
    "width": 1920,
    "extension": "mp4",
    "download_url": "file:///tmp/hls/index_960001_1920x1080.m3u8",
}
KID = "00112233-4455-6677-8899-aabbccddeeff"
KEY = "a1b2c3d4e5f60718293a4b5c6d7e8f90"
# ffmpeg is started at a low priority everywhere but on Windows
FFMPEG = [] if os.name == "nt" else ["nice", "-n", "7"]


def mp4(height):
    return {
        "type": "video",
        "height": str(height),
        "width": str(height * 16 // 9),
        "extension": "mp4",
        "download_url": f"https://x.invalid/{height}.mp4",
    }


def dash(height, tbr):
    return {
        "type": "dash",
        "height": str(height),
        "width": str(height * 16 // 9),
        "format_id": f"v{height},a128",
        "extension": "mp4",
        "download_url": MPD_URL,
        "tbr": tbr,
    }


def lecture(sources, *, is_encrypted=False, lecture_id=920001, title="001 Welcome"):
    return {
        "id": lecture_id,
        "lecture_title": title,
        "is_encrypted": is_encrypted,
        "video_sources" if is_encrypted else "sources": sources,
    }


def caption(language="en", extension="vtt"):
    return {
        "type": "subtitle",
        "language": language,
        "extension": extension,
        "download_url": f"https://x.invalid/{language}.{extension}",
    }


@pytest.fixture
def make_downloader():
    """A MediaDownloader; downloader.saved records the calls to save_keys."""

    def _make(keys=None, api=None, **config):
        saved = []
        downloader = MediaDownloader(
            DownloadConfig(course_url="https://www.udemy.com/course/example-course/", **config),
            api,
            {} if keys is None else keys,
            lambda: saved.append("saved"),
        )
        downloader.saved = saved
        return downloader

    return _make


@pytest.fixture
def chapter_dir(tmp_path):
    path = tmp_path / "01 - Getting Started"
    path.mkdir()
    return path


@pytest.fixture
def tools(monkeypatch):
    """Stands in for the tools started through run_logged and records each command line.

    Tools whose prefix is in `failing` exit with code 1. `on_run` is called with the arguments first, to leave
    files behind the way the real tools do.
    """
    state = SimpleNamespace(failing=set(), calls=[], on_run=None)

    def run(args, prefix, **kwargs):
        state.calls.append((prefix, args))
        if state.on_run is not None:
            state.on_run(args)
        return 1 if prefix in state.failing else 0

    monkeypatch.setattr("udemy_downloader.downloader.run_logged", run)
    return state


def ffmpeg_writes_output(args):
    Path(args[-1]).write_bytes(b"made by ffmpeg")


def yt_dlp_writes_tracks(args):
    """What yt-dlp leaves behind for -P <folder> -o "<id>.encrypted.%(ext)s": a video and an audio track."""
    for ext in ("mp4", "m4a"):
        (Path(args[args.index("-P") + 1]) / args[args.index("-o") + 1].replace("%(ext)s", ext)).write_bytes(b"track")


def yt_dlp_writes_video(args):
    Path(args[args.index("-o") + 1].replace("%(ext)s", "mp4")).write_bytes(b"video")


# --- ffmpeg commands -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("windows", "start"), [("nt", []), ("posix", ["nice", "-n", "7"])], ids=["Windows", "Linux / macOS"]
)
def test_ffmpeg_runs_at_low_priority_except_on_windows(make_downloader, monkeypatch, windows, start):
    monkeypatch.setattr("udemy_downloader.downloader.os", SimpleNamespace(name=windows))

    assert make_downloader().ffmpeg_prefix() == [*start, "ffmpeg"]


def test_nvenc_decodes_the_video_on_the_gpu(make_downloader, monkeypatch):
    monkeypatch.setattr("udemy_downloader.downloader.os", SimpleNamespace(name="nt"))

    downloader = make_downloader(use_nvenc=True)

    assert downloader.ffmpeg_prefix() == ["ffmpeg", "-hwaccel", "cuda", "-hwaccel_output_format", "cuda"]
    assert downloader.h265_args()[:2] == ["-c:v", "hevc_nvenc"]


def test_libx265_arguments(make_downloader):
    downloader = make_downloader(use_h265=True, h265_crf=20, h265_preset="slow")

    assert downloader.h265_args() == ["-c:v", "libx265", "-crf", "20", "-preset", "slow", "-tag:v", "hvc1"]


@pytest.mark.parametrize(
    ("preset", "nvenc_preset"),
    [("ultrafast", "p1"), ("fast", "p3"), ("medium", "p4"), ("veryslow", "p7"), ("p6", "p6")],
)
def test_nvenc_arguments(make_downloader, preset, nvenc_preset):
    """nvenc has its own preset names: the x265 ones are mapped to the closest, and its own pass through."""
    downloader = make_downloader(use_nvenc=True, h265_crf=30, h265_preset=preset)

    assert downloader.h265_args() == [
        "-c:v",
        "hevc_nvenc",
        "-rc",
        "vbr",
        "-cq",
        "30",
        "-b:v",
        "0",
        "-preset",
        nvenc_preset,
        "-tag:v",
        "hvc1",
    ]


def test_asking_for_nvenc_alone_still_encodes_h265(make_downloader):
    assert make_downloader(use_nvenc=True).use_h265 is True
    assert make_downloader().use_h265 is False


@pytest.mark.parametrize("encoder", ["auto", "nvenc", "qsv", "amf"])
def test_choosing_an_encoder_encodes_h265(make_downloader, encoder):
    assert make_downloader(h265_encoder=encoder).use_h265 is True


# --- H.265 encoding ------------------------------------------------------------------------------------


def test_the_video_is_encoded_in_place(make_downloader, chapter_dir, tools):
    video = chapter_dir / "001 Welcome.mp4"
    video.write_bytes(b"original")
    tools.on_run = ffmpeg_writes_output

    assert make_downloader(use_h265=True).encode_h265(video) is True

    assert tools.calls == [
        (
            "FFMPEG",
            [
                *FFMPEG,
                "ffmpeg",
                "-y",
                "-i",
                str(video),
                "-c:v",
                "libx265",
                "-crf",
                "28",
                "-preset",
                "medium",
                "-tag:v",
                "hvc1",
                "-c:a",
                "copy",
                "-f",
                "mp4",
                "-metadata",
                FFMPEG_COMMENT,
                str(video) + ".tmp",
            ],
        )
    ]
    assert video.read_bytes() == b"made by ffmpeg"
    assert [p.name for p in chapter_dir.iterdir()] == ["001 Welcome.mp4"]


def test_a_failed_encoding_keeps_the_original(make_downloader, chapter_dir, tools, caplog):
    video = chapter_dir / "001 Welcome.mp4"
    video.write_bytes(b"original")
    tools.failing.add("FFMPEG")
    tools.on_run = lambda args: Path(args[-1]).write_bytes(b"half encoded")

    assert make_downloader(use_h265=True).encode_h265(video) is False

    assert video.read_bytes() == b"original"
    assert [p.name for p in chapter_dir.iterdir()] == ["001 Welcome.mp4"]
    assert "keeping the original" in caplog.text


# --- muxing ---------------------------------------------------------------------------------------------


def test_muxing_decrypts_both_tracks_and_titles_the_lecture(make_downloader, chapter_dir, tools):
    tools.on_run = ffmpeg_writes_output
    video, audio = chapter_dir / "920004.encrypted.mp4", chapter_dir / "920004.encrypted.m4a"
    output = chapter_dir / "920004.mp4"

    make_downloader().mux_process(video, audio, "001 Encrypted lecture", output, key="a1b2")

    assert tools.calls == [
        (
            "FFMPEG",
            [
                *FFMPEG,
                "ffmpeg",
                "-y",
                "-decryption_key",
                "a1b2",
                "-i",
                str(video),
                "-decryption_key",
                "a1b2",
                "-i",
                str(audio),
                "-c",
                "copy",
                "-fflags",
                "+bitexact",
                "-shortest",
                "-map_metadata",
                "-1",
                "-metadata",
                "title=001 Encrypted lecture",
                "-metadata",
                FFMPEG_COMMENT,
                str(output),
            ],
        )
    ]
    assert output.read_bytes() == b"made by ffmpeg"


def test_a_silent_lecture_is_decrypted_without_an_audio_track(make_downloader, chapter_dir, tools):
    tools.on_run = ffmpeg_writes_output

    make_downloader().mux_process("video.m4s", None, "001 Silent", chapter_dir / "out.mp4", key="a1b2")

    args = tools.calls[0][1]
    assert args.count("-i") == 1
    assert "video.m4s" in args


def test_muxing_encodes_h265_when_asked_for(make_downloader, chapter_dir, tools):
    tools.on_run = ffmpeg_writes_output

    make_downloader(use_h265=True, h265_crf=24).mux_process(
        "video.m4s", "audio.m4a", "001 Lecture", chapter_dir / "o.mp4"
    )

    args = tools.calls[0][1]
    assert args[args.index("-c:v") + 1] == "libx265"
    assert args[args.index("-crf") + 1] == "24"
    # the audio is only copied, as it would be without encoding
    assert ["-c:a", "copy"] == args[args.index("-c:a") : args.index("-c:a") + 2]


def test_a_failed_mux_is_an_error(make_downloader, chapter_dir, tools):
    tools.failing.add("FFMPEG")

    with pytest.raises(Exception, match="non-zero exit code"):
        make_downloader().mux_process("video.m4s", None, "001 Lecture", chapter_dir / "out.mp4", key="a1b2")


# --- lectures without DRM --------------------------------------------------------------------------------


@pytest.mark.parametrize(("quality", "expected"), [(None, 1080), (720, 720), (500, 480), (2000, 1080)])
def test_the_quality_closest_to_the_one_asked_for_is_downloaded(
    make_downloader, chapter_dir, fake_aria2, quality, expected
):
    path = chapter_dir / "001 Welcome.mp4"
    downloader = make_downloader(**({} if quality is None else {"quality": quality}))

    assert downloader.download_lecture(lecture([mp4(480), mp4(1080), mp4(720)]), path, chapter_dir, **COURSE) is True

    # whatever order the api lists them in, they are ranked by height
    assert fake_aria2 == [(f"https://x.invalid/{expected}.mp4", chapter_dir, "001 Welcome.mp4")]
    assert path.is_file()


def test_a_lecture_that_is_already_downloaded_is_skipped(make_downloader, chapter_dir, fake_aria2, logs):
    (chapter_dir / "001 Welcome.mp4").write_bytes(b"video")

    assert (
        make_downloader().download_lecture(
            lecture([mp4(720)]), chapter_dir / "001 Welcome.mp4", chapter_dir, **COURSE
        )
        is True
    )
    assert fake_aria2 == []
    assert "already downloaded" in logs.text


def test_a_lecture_whose_download_was_interrupted_is_downloaded_again(make_downloader, chapter_dir, fake_aria2):
    path = chapter_dir / "001 Welcome.mp4"
    path.write_bytes(b"the first half of the video")
    (chapter_dir / "001 Welcome.mp4.aria2").write_bytes(b"aria2c's control file")

    assert make_downloader().download_lecture(lecture([mp4(720)]), path, chapter_dir, **COURSE) is True
    assert len(fake_aria2) == 1


def test_a_lecture_without_sources_is_a_failure_not_a_crash(make_downloader, chapter_dir, logs):
    """sorted(None) raised TypeError for a lecture that has no asset."""
    without_asset = {"id": 920001, "lecture_title": "001 Welcome", "sources": None}

    assert make_downloader().download_lecture(without_asset, chapter_dir / "x.mp4", chapter_dir, **COURSE) is False
    assert "Missing sources for lecture 001 Welcome" in logs.text


@pytest.mark.parametrize("sources", [[], None])
def test_a_lecture_with_no_sources_is_a_failure(make_downloader, chapter_dir, sources):
    assert make_downloader().download_lecture(lecture(sources), chapter_dir / "x.mp4", chapter_dir, **COURSE) is False


def test_a_failed_download_is_a_failure_not_a_crash(make_downloader, chapter_dir, monkeypatch, caplog):
    def fail(url, folder, name, **kwargs):
        raise Exception("Return code from the downloader was non-0 (error)")

    monkeypatch.setattr("udemy_downloader.downloader.download_aria", fail)

    with caplog.at_level(logging.ERROR, logger=LOGGER_NAME):
        result = make_downloader().download_lecture(
            lecture([mp4(720)]), chapter_dir / "001 Welcome.mp4", chapter_dir, **COURSE
        )

    assert result is False
    assert "Error downloading lecture" in caplog.text


def test_a_downloaded_lecture_is_encoded_to_h265_afterwards(make_downloader, chapter_dir, fake_aria2, tools):
    tools.on_run = ffmpeg_writes_output
    path = chapter_dir / "001 Welcome.mp4"

    make_downloader(use_h265=True).download_lecture(lecture([mp4(720)]), path, chapter_dir, **COURSE)

    assert [prefix for prefix, _ in tools.calls] == ["FFMPEG"]
    assert path.read_bytes() == b"made by ffmpeg"


# --- HLS lectures ------------------------------------------------------------------------------------------


def test_an_hls_lecture_is_downloaded_by_yt_dl_into_the_lectures_folder(make_downloader, chapter_dir, tools):
    tools.on_run = yt_dlp_writes_video
    path = chapter_dir / "001 Welcome.mp4"

    downloader = make_downloader(concurrent_downloads=8)
    assert downloader.download_lecture(lecture([HLS]), path, chapter_dir, **COURSE) is True

    assert tools.calls == [
        (
            "YTDLP",
            [
                "yt-dlp",
                *YTDLP_PROGRESS_ARGS,
                "--ignore-config",
                "--enable-file-urls",
                "--force-generic-extractor",
                "--concurrent-fragments",
                "8",
                "--socket-timeout",
                "30",
                "--retries",
                "3",
                "--fragment-retries",
                "3",
                "--abort-on-unavailable-fragments",
                "-o",
                str(path.with_suffix("")) + ".%(ext)s",
                HLS["download_url"],
            ],
        )
    ]
    assert path.read_bytes() == b"video"


def test_the_hls_output_template_only_changes_the_extension_of_the_lecture(make_downloader, tmp_path, tools):
    """The template used to be made by replacing ".mp4" in the whole path, which also renamed the folder."""
    tools.on_run = yt_dlp_writes_video
    chapter_dir = tmp_path / "01 mp4 basics"
    chapter_dir.mkdir()
    path = chapter_dir / "002 The .mp4 format.mp4"

    make_downloader().download_lecture(lecture([HLS], title="002 The .mp4 format"), path, chapter_dir, **COURSE)

    args = tools.calls[0][1]
    assert args[args.index("-o") + 1] == str(chapter_dir / "002 The .mp4 format") + ".%(ext)s"
    assert path.read_bytes() == b"video"


def test_a_percent_sign_in_the_folder_name_is_escaped_for_yt_dl(make_downloader, tmp_path, tools):
    tools.on_run = yt_dlp_writes_video
    chapter_dir = tmp_path / "100% complete"
    chapter_dir.mkdir()
    path = chapter_dir / "001 Welcome.mp4"

    make_downloader().download_lecture(lecture([HLS]), path, chapter_dir, **COURSE)

    args = tools.calls[0][1]
    assert args[args.index("-o") + 1] == str(chapter_dir).replace("%", "%%") + os.sep + "001 Welcome.%(ext)s"


def test_a_failed_hls_download_is_a_failure(make_downloader, chapter_dir, tools, caplog):
    tools.failing.add("YTDLP")

    assert (
        make_downloader().download_lecture(lecture([HLS]), chapter_dir / "001 Welcome.mp4", chapter_dir, **COURSE)
        is False
    )
    assert "HLS download failed with return code 1" in caplog.text


# --- lectures with DRM -------------------------------------------------------------------------------------


def test_the_largest_dash_stream_is_taken_whatever_order_yt_dl_lists_them_in(
    make_downloader, chapter_dir, monkeypatch, logs
):
    """The last entry of yt-dlp's list used to be taken as the best one, whatever its height."""
    handled = []
    downloader = make_downloader()
    monkeypatch.setattr(downloader, "handle_segments", lambda *args, **kwargs: handled.append((args, kwargs)) or True)
    output = chapter_dir / "001 Encrypted lecture.mp4"

    sources = [dash(480, 800), dash(1080, 3500), dash(720, 1500)]
    result = downloader.download_lecture(
        lecture(sources, is_encrypted=True, lecture_id=920004, title="001 Encrypted lecture"),
        output,
        chapter_dir,
        **COURSE,
    )

    assert result is True
    [(args, kwargs)] = handled
    assert list(args[:4]) == [MPD_URL, "v1080,a128", "920004", "001 Encrypted lecture"]
    assert list(args[4:]) == [output, chapter_dir]
    assert kwargs == COURSE
    assert "Selected quality: 1080" in logs.text


@pytest.mark.parametrize(("quality", "expected"), [(720, "v720,a128"), (2000, "v1080,a128"), (300, "v480,a128")])
def test_the_dash_stream_closest_to_the_quality_asked_for_is_taken(
    make_downloader, chapter_dir, monkeypatch, quality, expected
):
    handled = []
    downloader = make_downloader(quality=quality)
    monkeypatch.setattr(downloader, "handle_segments", lambda *args, **kwargs: handled.append(args) or True)

    sources = [dash(480, 800), dash(1080, 3500), dash(720, 1500)]
    downloader.download_lecture(
        lecture(sources, is_encrypted=True, lecture_id=920004), chapter_dir / "x.mp4", chapter_dir, **COURSE
    )

    assert list(handled[0][:2]) == [MPD_URL, expected]


@pytest.mark.parametrize("sources", [[], None])
def test_a_drm_lecture_without_media_links_is_skipped(make_downloader, chapter_dir, logs, sources):
    result = make_downloader().download_lecture(
        lecture(sources, is_encrypted=True, lecture_id=920004), chapter_dir / "x.mp4", chapter_dir, **COURSE
    )

    assert result is False
    assert "is missing media links" in logs.text


# --- captions ----------------------------------------------------------------------------------------------


def test_captions_are_saved_as_srt_next_to_the_video_and_named_after_it(make_downloader, chapter_dir, fake_aria2):
    """Media players load a subtitle file that has the video's name and the language in it. The old name put
    the lecture number in front and the language after an underscore."""
    assert make_downloader().download_caption(caption(), "001 Welcome.mp4", chapter_dir) is True

    assert [p.name for p in chapter_dir.iterdir()] == ["001 Welcome.en.srt"]
    srt = (chapter_dir / "001 Welcome.en.srt").read_text(encoding="utf8")
    assert srt == "1\n00:00:01,250 --> 00:00:04,789\nWelcome to the course!\n\n"


def test_the_vtt_file_is_kept_when_asked_for(make_downloader, chapter_dir, fake_aria2):
    assert make_downloader(keep_vtt=True).download_caption(caption(), "001 Welcome.mp4", chapter_dir) is True

    assert sorted(p.name for p in chapter_dir.iterdir()) == ["001 Welcome.en.srt", "001 Welcome.en.vtt"]


def test_a_caption_that_is_no_vtt_is_saved_as_it_is(make_downloader, chapter_dir, fake_aria2):
    assert make_downloader().download_caption(caption("de", "srt"), "001 Welcome.mp4", chapter_dir) is True

    assert [p.name for p in chapter_dir.iterdir()] == ["001 Welcome.de.srt"]


@pytest.mark.parametrize("downloaded", ["001 Welcome.en.vtt", "001 Welcome.en.srt"])
def test_a_caption_that_is_already_there_is_skipped(make_downloader, chapter_dir, fake_aria2, logs, downloaded):
    (chapter_dir / downloaded).write_text("", encoding="utf8")

    assert make_downloader().download_caption(caption(), "001 Welcome.mp4", chapter_dir) is True
    assert fake_aria2 == []
    assert "already downloaded" in logs.text


def test_a_caption_without_a_language_is_called_unknown(make_downloader, chapter_dir, fake_aria2):
    make_downloader().download_caption(caption(None), "001 Welcome.mp4", chapter_dir)

    assert [p.name for p in chapter_dir.iterdir()] == ["001 Welcome.unknown.srt"]


def test_a_language_with_a_path_separator_stays_in_the_lecture_folder(make_downloader, chapter_dir, fake_aria2):
    make_downloader().download_caption(caption("pt/BR"), "001 Welcome.mp4", chapter_dir)

    assert [p.parent for p in chapter_dir.iterdir()] == [chapter_dir]
    (saved,) = chapter_dir.iterdir()
    assert saved.name.startswith("001 Welcome.") and "BR" in saved.name and saved.suffix == ".srt"


def test_a_failed_caption_download_is_retried(make_downloader, chapter_dir, monkeypatch, caplog):
    attempts = []

    def flaky(url, folder, name, **kwargs):
        attempts.append(url)
        if len(attempts) < 3:
            raise Exception("connection reset")
        Path(folder, name).write_bytes(SAMPLE_VTT.encode("utf8"))
        return 0

    monkeypatch.setattr("udemy_downloader.downloader.download_aria", flaky)

    with caplog.at_level(logging.ERROR, logger=LOGGER_NAME):
        assert make_downloader().download_caption(caption(), "001 Welcome.mp4", chapter_dir) is True
    assert len(attempts) == 3
    assert "Will retry 2 more times" in caplog.text


def test_a_caption_that_keeps_failing_is_given_up(make_downloader, chapter_dir, monkeypatch, caplog):
    attempts = []

    def always_fails(url, folder, name, **kwargs):
        attempts.append(url)
        raise Exception("connection reset")

    monkeypatch.setattr("udemy_downloader.downloader.download_aria", always_fails)

    with caplog.at_level(logging.ERROR, logger=LOGGER_NAME):
        assert make_downloader().download_caption(caption(), "001 Welcome.mp4", chapter_dir) is False
    assert len(attempts) == 4
    assert "Exceeded retries" in caplog.text


def test_a_caption_that_cannot_be_converted_is_a_failure(make_downloader, chapter_dir, monkeypatch, fake_aria2, logs):
    def cannot_convert(directory, name):
        raise Exception("invalid caption")

    monkeypatch.setattr("udemy_downloader.downloader.convert", cannot_convert)

    assert make_downloader().download_caption(caption(), "001 Welcome.mp4", chapter_dir) is False
    assert "Error converting caption" in logs.text


# --- DRM tracks ---------------------------------------------------------------------------------------------


@pytest.fixture
def drm(make_downloader, chapter_dir, tools, monkeypatch):
    """A downloader for a DRM lecture whose video track has a known Widevine id."""
    kid = SimpleNamespace(hex=KID)
    monkeypatch.setattr("udemy_downloader.downloader.extract_pssh", lambda path: SimpleNamespace(key_ids=[kid]))
    keys = {KID.replace("-", ""): KEY}
    downloader = make_downloader(keys=keys)
    tools.on_run = lambda args: yt_dlp_writes_tracks(args) if args[0] == "yt-dlp" else ffmpeg_writes_output(args)
    return SimpleNamespace(
        downloader=downloader,
        chapter_dir=chapter_dir,
        output=chapter_dir / "001 Encrypted lecture.mp4",
        keys=keys,
        kid=kid,
    )


def segments(drm, url=MPD_URL, format_id="v1080,a128"):
    return drm.downloader.handle_segments(
        url, format_id, "920004", "001 Encrypted lecture", drm.output, drm.chapter_dir, **COURSE
    )


def leftover_tracks(drm):
    """What an earlier, interrupted run leaves in the chapter folder."""
    for name in ("920004.encrypted.mp4", "920004.encrypted.m4a", "920004.mp4"):
        (drm.chapter_dir / name).write_bytes(b"left over")


def test_a_drm_lecture_is_downloaded_decrypted_and_merged(drm, tools, monkeypatch):
    # the tracks are found through the chapter folder: the working directory is never changed
    monkeypatch.setattr(os, "chdir", lambda path: pytest.fail("os.chdir was called"))

    assert segments(drm) is True

    ytdlp = tools.calls[0][1]
    assert ytdlp[0] == "yt-dlp"
    assert ytdlp[ytdlp.index("-P") + 1] == os.path.abspath(drm.chapter_dir)
    assert ytdlp[ytdlp.index("-o") + 1] == "920004.encrypted.%(ext)s"
    assert ytdlp[ytdlp.index("-f") + 1] == "v1080,a128"
    assert ytdlp[-1] == MPD_URL
    # both tracks are decrypted with the key, and the result gets the lecture's name
    ffmpeg = tools.calls[1][1]
    assert ffmpeg[ffmpeg.index("-decryption_key") + 1] == KEY
    assert str(drm.chapter_dir / "920004.encrypted.m4a") in ffmpeg
    assert ffmpeg[ffmpeg.index("title=001 Encrypted lecture") - 1] == "-metadata"
    assert drm.output.read_bytes() == b"made by ffmpeg"
    # neither the tracks nor the merged file before its rename are left behind
    assert [p.name for p in drm.chapter_dir.iterdir()] == ["001 Encrypted lecture.mp4"]


def test_a_silent_drm_lecture_is_merged_without_audio(drm, tools):
    assert segments(drm, format_id="v1080") is True

    ffmpeg = tools.calls[1][1]
    assert ffmpeg.count("-i") == 1
    assert str(drm.chapter_dir / "920004.encrypted.m4a") not in ffmpeg
    assert drm.output.read_bytes() == b"made by ffmpeg"


def test_a_manifest_on_disk_is_removed_after_the_download(drm, tools, tmp_path):
    manifest = tmp_path / "manifest.mpd"
    manifest.write_text("<MPD></MPD>", encoding="utf8")

    assert segments(drm, url=manifest.as_uri()) is True
    assert not manifest.exists()


def test_a_missing_key_is_fetched_with_the_device_and_saved(drm, tools):
    drm.keys.clear()
    kid = drm.kid
    cdm = SimpleNamespace(
        open=lambda: 1,
        get_license_challenge=lambda session, pssh, scope, offline: b"challenge",
        parse_license=lambda session, license_: None,
        get_keys=lambda session, typ: [SimpleNamespace(kid=kid, key=SimpleNamespace(hex=lambda: "f" * 32))],
        close=lambda session: None,
    )
    posted = []

    def post(url, challenge):
        posted.append((url, challenge))
        return FakeResponse(content=b"license")

    drm.downloader.cdm = cdm
    drm.downloader.device = object()
    drm.downloader.api = SimpleNamespace(
        get_media_license_token=lambda *args: "the-media-license-token",
        session=SimpleNamespace(_post=post),
    )

    assert segments(drm) is True

    license_url = LICENSE_URL.format(portal_name="www", auth_token="the-media-license-token")
    assert posted == [(license_url, b"challenge")]
    assert drm.keys == {KID.replace("-", ""): "f" * 32}
    # the key is kept for the next lectures
    assert drm.downloader.saved == ["saved"]
    assert drm.output.read_bytes() == b"made by ffmpeg"


def yt_dlp_fails(drm, tools, monkeypatch):
    tools.failing.add("YTDLP")


def no_pssh_in_the_track(drm, tools, monkeypatch):
    monkeypatch.setattr("udemy_downloader.downloader.extract_pssh", lambda path: None)


def unreadable_track(drm, tools, monkeypatch):
    def unreadable(path):
        raise Exception("File does not exist")

    monkeypatch.setattr("udemy_downloader.downloader.extract_pssh", unreadable)


def no_key_and_no_device(drm, tools, monkeypatch):
    drm.keys.clear()


def no_media_license(drm, tools, monkeypatch):
    drm.keys.clear()
    drm.downloader.device = object()

    def refused(*args):
        raise Exception("404 Not Found")

    drm.downloader.api = SimpleNamespace(get_media_license_token=refused)


def refused_license(drm, tools, monkeypatch):
    drm.keys.clear()
    drm.downloader.device = object()
    drm.downloader.cdm = SimpleNamespace(
        open=lambda: 1, get_license_challenge=lambda *args: b"challenge", close=lambda session: None
    )

    def refused(url, challenge):
        raise UdemyRequestError(403, "Forbidden", url)

    drm.downloader.api = SimpleNamespace(
        get_media_license_token=lambda *args: "token", session=SimpleNamespace(_post=refused)
    )


def license_without_the_key(drm, tools, monkeypatch):
    drm.keys.clear()
    drm.downloader.device = object()
    closed = []
    drm.downloader.cdm = SimpleNamespace(
        open=lambda: 1,
        get_license_challenge=lambda *args: b"challenge",
        parse_license=lambda session, license_: None,
        get_keys=lambda session, typ: [],
        close=closed.append,
    )
    drm.downloader.api = SimpleNamespace(
        get_media_license_token=lambda *args: "token",
        session=SimpleNamespace(_post=lambda url, challenge: FakeResponse(content=b"license")),
    )
    drm.closed = closed


def ffmpeg_fails(drm, tools, monkeypatch):
    tools.failing.add("FFMPEG")


@pytest.mark.parametrize(
    ("break_it", "cause"),
    [
        (yt_dlp_fails, "Return code from the downloader was non-0"),
        (no_pssh_in_the_track, "No Widevine PSSH found in the video track"),
        (unreadable_track, "Couldn't read the downloaded video track"),
        (no_key_and_no_device, "No key found and no device"),
        (no_media_license, "Failed to get media license token"),
        (refused_license, "Failed to get license"),
        (license_without_the_key, "Failed to get decryption key"),
        (ffmpeg_fails, "Muxing returned a non-zero exit code"),
    ],
    ids=[
        "yt-dlp fails",
        "no pssh in the track",
        "unreadable track",
        "no key and no device",
        "no media license",
        "refused license",
        "license without the key",
        "ffmpeg fails",
    ],
)
def test_a_failed_drm_download_leaves_no_temporary_files_behind(drm, tools, monkeypatch, logs, break_it, cause):
    """Temporary track files used to be deleted only when everything went well."""
    leftover_tracks(drm)
    break_it(drm, tools, monkeypatch)

    assert segments(drm) is False

    assert list(drm.chapter_dir.iterdir()) == []
    # the cause is in the log
    assert cause in logs.text
    if break_it is license_without_the_key:
        # the license session is closed whatever the license holds
        assert drm.closed == [1]


# --- the tools' paths -------------------------------------------------------------------------------------------

BUNDLED = {
    "ffmpeg_path": r"C:\Program Files\YouDemall Offline\tools\ffmpeg.exe",
    "aria2c_path": r"C:\Program Files\YouDemall Offline\tools\aria2c.exe",
    "ytdlp_path": r"C:\Program Files\YouDemall Offline\tools\yt-dlp.exe",
}


def test_the_tools_the_app_ships_with_are_used(make_downloader, chapter_dir, tools, fake_aria2):
    downloader = make_downloader(use_h265=True, **BUNDLED)
    tools.on_run = ffmpeg_writes_output
    downloader.download_lecture(lecture([mp4(720)]), chapter_dir / "001 Welcome.mp4", chapter_dir, **COURSE)

    assert tools.calls[0][1][len(FFMPEG)] == BUNDLED["ffmpeg_path"]
    assert downloader.ytdlp_command()[0] == BUNDLED["ytdlp_path"]
    # yt-dlp is told where ffmpeg is, and finds aria2c through PATH, which is the only place it looks
    command = downloader.ytdlp_command()
    assert command[command.index("--ffmpeg-location") + 1] == BUNDLED["ffmpeg_path"]
    assert downloader.ytdlp_env()["PATH"].split(os.pathsep)[0] == str(Path(BUNDLED["aria2c_path"]).parent)


def test_the_aria2c_the_app_ships_with_downloads_the_files(make_downloader, chapter_dir, monkeypatch):
    calls = []
    monkeypatch.setattr(
        "udemy_downloader.downloader.download_aria",
        lambda url, folder, name, **kwargs: calls.append(kwargs) or Path(folder, name).write_bytes(b"x") or 0,
    )

    make_downloader(**BUNDLED).download_lecture(
        lecture([mp4(720)]), chapter_dir / "001 Welcome.mp4", chapter_dir, **COURSE
    )

    assert calls == [{"aria2c": BUNDLED["aria2c_path"]}]


def test_hls_downloads_are_labelled_with_the_lecture(make_downloader, chapter_dir, monkeypatch):
    calls = []
    monkeypatch.setattr("udemy_downloader.downloader.run_logged", lambda args, prefix, **kw: calls.append(kw) or 0)
    downloader = make_downloader(**BUNDLED)

    downloader.download_lecture(lecture([HLS]), chapter_dir / "001 Welcome.mp4", chapter_dir, **COURSE)

    assert calls[0]["label"] == "001 Welcome.mp4"


def test_tools_on_path_need_no_changes(make_downloader):
    downloader = make_downloader()

    assert downloader.ytdlp_command() == ["yt-dlp", *YTDLP_PROGRESS_ARGS]
    assert downloader.ytdlp_env() is None


# --- picking the H.265 encoder -------------------------------------------------------------------------------


@pytest.fixture
def gpu(monkeypatch):
    """Which graphics card encoders "work"; records the ones tried."""
    state = SimpleNamespace(working=set(), tried=[])

    def works(ffmpeg, encoder):
        state.tried.append((ffmpeg, encoder))
        return encoder in state.working

    monkeypatch.setattr("udemy_downloader.downloader.gpu_encoder_works", works)
    return state


@pytest.mark.parametrize(
    ("working", "expected"),
    [
        ({"hevc_nvenc", "hevc_qsv", "hevc_amf"}, "nvenc"),
        ({"hevc_qsv", "hevc_amf"}, "qsv"),
        ({"hevc_amf"}, "amf"),
        (set(), "libx265"),
    ],
)
def test_auto_uses_the_first_graphics_card_encoder_that_works(make_downloader, gpu, working, expected):
    gpu.working = working

    assert make_downloader(use_h265=True, h265_encoder="auto").h265_encoder == expected


def test_the_encoders_are_only_tested_once(make_downloader, gpu):
    downloader = make_downloader(use_h265=True, h265_encoder="auto", ffmpeg_path="tools/ffmpeg.exe")

    downloader.h265_args()
    downloader.h265_args()

    assert gpu.tried == [
        ("tools/ffmpeg.exe", "hevc_nvenc"),
        ("tools/ffmpeg.exe", "hevc_qsv"),
        ("tools/ffmpeg.exe", "hevc_amf"),
    ]


def test_nothing_is_tested_when_an_encoder_is_chosen(make_downloader, gpu):
    assert make_downloader(use_h265=True).h265_encoder == "libx265"
    assert make_downloader(use_nvenc=True, h265_encoder="auto").h265_encoder == "nvenc"
    assert gpu.tried == []


def test_intel_arguments(make_downloader):
    downloader = make_downloader(use_h265=True, h265_encoder="qsv", h265_crf=26, h265_preset="ultrafast")

    assert downloader.h265_args() == [
        "-c:v",
        "hevc_qsv",
        "-global_quality",
        "26",
        "-preset",
        "veryfast",
        "-tag:v",
        "hvc1",
    ]


def test_amd_arguments(make_downloader):
    downloader = make_downloader(use_h265=True, h265_encoder="amf", h265_crf=26, h265_preset="slow")

    assert downloader.h265_args() == [
        "-c:v",
        "hevc_amf",
        "-rc",
        "cqp",
        "-qp_i",
        "26",
        "-qp_p",
        "26",
        "-quality",
        "quality",
        "-tag:v",
        "hvc1",
    ]


def test_an_automatically_picked_nvenc_does_not_decode_on_the_gpu(make_downloader, gpu):
    """CUDA decoding is only used when asked for with --use-nvenc, auto keeps the safer software decoding."""
    gpu.working = {"hevc_nvenc"}
    downloader = make_downloader(use_h265=True, h265_encoder="auto")

    assert downloader.ffmpeg_prefix() == [*FFMPEG, "ffmpeg"]
    assert downloader.h265_args()[:2] == ["-c:v", "hevc_nvenc"]


def test_a_graphics_card_encoder_is_tested_with_a_tiny_encode(monkeypatch):
    calls = []

    def run(args, **kwargs):
        calls.append(args)
        return SimpleNamespace(returncode=0 if "hevc_qsv" in args else 1)

    monkeypatch.setattr("udemy_downloader.downloader.subprocess.run", run)

    assert gpu_encoder_works("ffmpeg", "hevc_qsv") is True
    assert gpu_encoder_works("ffmpeg", "hevc_nvenc") is False
    assert calls[0][:2] == ["ffmpeg", "-hide_banner"]
    assert calls[0][calls[0].index("-c:v") + 1] == "hevc_qsv"


def test_an_encoder_test_that_cannot_run_is_a_failed_test(monkeypatch):
    def missing(args, **kwargs):
        raise FileNotFoundError(args[0])

    monkeypatch.setattr("udemy_downloader.downloader.subprocess.run", missing)

    assert gpu_encoder_works("ffmpeg", "hevc_nvenc") is False


# --- stopping ------------------------------------------------------------------------------------------------


def stops(*args, **kwargs):
    raise Cancelled("stopped")


def test_a_stop_while_encoding_keeps_the_original_and_removes_the_half_encoded_file(
    make_downloader, chapter_dir, tools
):
    video = chapter_dir / "001 Welcome.mp4"
    video.write_bytes(b"original")

    def encoding_is_stopped(args):
        Path(args[-1]).write_bytes(b"half encoded")
        raise Cancelled("stopped")

    tools.on_run = encoding_is_stopped

    with pytest.raises(Cancelled):
        make_downloader(use_h265=True).encode_h265(video)

    assert video.read_bytes() == b"original"
    assert [p.name for p in chapter_dir.iterdir()] == ["001 Welcome.mp4"]


@pytest.mark.parametrize("source", ["mp4", "hls"])
def test_a_stop_while_downloading_a_lecture_is_passed_on(make_downloader, chapter_dir, monkeypatch, source):
    monkeypatch.setattr("udemy_downloader.downloader.download_aria", stops)
    monkeypatch.setattr("udemy_downloader.downloader.run_logged", stops)

    with pytest.raises(Cancelled):
        make_downloader().download_lecture(
            lecture([mp4(720) if source == "mp4" else HLS]), chapter_dir / "001 Welcome.mp4", chapter_dir, **COURSE
        )


def test_a_stop_while_downloading_a_caption_is_not_retried(make_downloader, chapter_dir, monkeypatch):
    calls = []
    monkeypatch.setattr("udemy_downloader.downloader.download_aria", lambda *a, **k: calls.append(a) or stops())

    with pytest.raises(Cancelled):
        make_downloader().download_caption(caption(), "001 Welcome.mp4", chapter_dir)

    assert len(calls) == 1


def test_a_stop_while_downloading_drm_tracks_is_passed_on(drm, tools):
    tools.on_run = stops

    with pytest.raises(Cancelled):
        segments(drm)
