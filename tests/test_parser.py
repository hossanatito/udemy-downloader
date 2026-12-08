"""Regression tests for the curriculum parsers (Phase 2A of docs/FIX_PLAN.md).

Every "used to crash" test takes the saved curriculum, blanks the field that the old code read without a
guard, and parses it again.
"""

import logging

import pytest

from udemy_downloader.constants import LOGGER_NAME
from udemy_downloader.parser import (
    extract_download,
    extract_m3u8,
    extract_media_sources,
    extract_mpd,
    extract_subtitles,
    extract_supplementary_assets,
    parse_lecture,
    strip_media_license_tokens,
    upgrade_parsed_data,
)

from helpers import FakeResponse, FakeSession, FakeYoutubeDL, find_lecture, fixture_text

HLS_ROOT = "https://media.example.invalid/assets/960001/hls/"
HLS_MASTER_URL = f"{HLS_ROOT}index.m3u8?token=FAKE_TOKEN"
MPD_URL = "https://media.example.invalid/assets/960004/manifest.mpd?token=FAKE_TOKEN"


def parse(lecture, tmp_path, *, skip_hls=True, session=None):
    """parse_lecture() with the defaults a video download would use."""
    return parse_lecture(lecture, skip_hls=skip_hls, session=session, hls_temp_dir=tmp_path / "hls")


def asset_of(parsed, lecture_id=920001):
    """The raw asset of a lecture, as it came from the api."""
    return find_lecture(parsed, lecture_id)["data"]["asset"]


# --- whole lectures ---------------------------------------------------------------------------------


def test_parse_lecture_video_without_drm(parsed_course, tmp_path):
    result = parse(find_lecture(parsed_course, 920001), tmp_path)

    assert result["is_encrypted"] is False
    assert result["type"] == "Video"
    assert result["asset_id"] == 960001
    assert result["sources_count"] == 3
    # the label is the height, and the width comes from the table of usual video sizes
    assert [(s["height"], s["width"], s["type"]) for s in result["sources"]] == [
        ("1080", "1920", "video"),
        ("720", "1280", "video"),
        ("480", "854", "video"),
    ]
    assert (
        result["sources"][0]["download_url"]
        == "https://media.example.invalid/assets/960001/1080.mp4?token=FAKE_TOKEN"
    )
    # video lectures have no extension: the download code assumes mp4
    assert "extension" not in result
    assert result["subtitle_count"] == 2
    assert [(s["language"], s["extension"]) for s in result["subtitles"]] == [("en", "vtt"), ("de", "vtt")]
    # the lecture's own files: a pdf, the source code and a link
    assert [(a["type"], a["filename"]) for a in result["assets"]] == [
        ("file", "001 worksheet.pdf"),
        ("source_code", "001 starter.zip"),
        ("external_link", "001 link"),
    ]
    assert result["assets_count"] == 3


def test_parse_lecture_video_with_drm_reads_the_dash_manifest(parsed_course, tmp_path):
    result = parse(find_lecture(parsed_course, 920004), tmp_path)

    assert result["is_encrypted"] is True
    assert "sources" not in result
    # one entry per height; for each one only the highest-bitrate video stream is kept
    assert [(s["height"], s["width"], s["format_id"], s["tbr"]) for s in result["video_sources"]] == [
        ("1080", "1920", "video_1080,audio_128", 3500),
        ("720", "1280", "video_720,audio_128", 1500),
        ("480", "854", "video_480,audio_128", 800),
    ]
    assert all(
        s["type"] == "dash" and s["extension"] == "mp4" and s["download_url"] == MPD_URL
        for s in result["video_sources"]
    )
    assert result["sources_count"] == 3
    assert [s["language"] for s in result["subtitles"]] == ["en"]


def test_parse_lecture_article(parsed_course, tmp_path):
    result = parse(find_lecture(parsed_course, 920003), tmp_path)

    assert result["extension"] == "html"
    assert result["html_content"].startswith("<p>Before writing any code")
    assert result["is_encrypted"] is False
    # the article is also offered as a downloadable asset (for --skip-lectures --download-assets)
    assert [(a["type"], a["id"], a["extension"]) for a in result["assets"]] == [("article", 3, "html")]
    assert result["assets"][0]["body"] == result["html_content"]


def test_parse_lecture_downloadable_asset(parsed_course, tmp_path):
    result = parse(find_lecture(parsed_course, 920002), tmp_path)

    assert result["sources_count"] == 0
    assert result["html_content"] is None
    assert [(a["type"], a["filename"], a["extension"], a["id"]) for a in result["assets"]] == [
        ("ebook", "002 course-slides.pdf", "pdf", 960002)
    ]


def test_parse_lecture_leaves_its_input_untouched(parsed_course, tmp_path):
    lecture = find_lecture(parsed_course, 920001)
    captions = lecture["data"]["asset"]["captions"]

    result = parse(lecture, tmp_path)

    # the old parser popped "data" off the lecture
    assert lecture["data"]["asset"]["captions"] is captions
    assert "data" in lecture
    assert len(result["subtitles"]) == 2 == len(captions)


def test_parse_lecture_without_an_asset_has_nothing_to_download(parsed_course, tmp_path):
    """A lecture whose asset is missing has no sources at all; downloading it is skipped, not a crash."""
    lecture = find_lecture(parsed_course, 920005)
    lecture["data"]["asset"] = None

    result = parse(lecture, tmp_path)

    assert result["assets"] == []
    assert result["assets_count"] == 0
    assert "sources" not in result
    assert "subtitles" not in result
    assert "is_encrypted" not in result


def test_parse_lecture_counts_sources_and_subtitles(parsed_course, tmp_path):
    result = parse(find_lecture(parsed_course, 920005), tmp_path)

    assert (result["sources_count"], result["subtitle_count"]) == (1, 0)
    assert result["subtitles"] == []


# --- Track 2A: the None guards ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("lecture_id", "asset_type", "handled_as"),
    [(920001, "Video", "video"), (920003, "Article", "article"), (920002, "E-Book", "ebook")],
)
def test_asset_type_null_falls_back_to_the_camel_case_key(
    parsed_course, tmp_path, caplog, lecture_id, asset_type, handled_as
):
    """asset_type was read with .lower() before the camel-case fallback could run."""
    asset = asset_of(parsed_course, lecture_id)
    asset["asset_type"] = None
    asset["assetType"] = asset_type

    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        result = parse(find_lecture(parsed_course, lecture_id), tmp_path)

    if handled_as == "video":
        # its streams are read
        assert result["is_encrypted"] is False and result["sources_count"] == 3
    else:
        # offered as a downloadable file
        assert [a["type"] for a in result["assets"]] == [handled_as]
    assert "Unknown asset type" not in caplog.text


@pytest.mark.parametrize("asset_type", [None, "", "SomethingNew"])
def test_asset_type_null_or_unknown_is_a_warning_not_a_crash(parsed_course, tmp_path, caplog, asset_type):
    asset = asset_of(parsed_course)
    asset["asset_type"] = asset_type

    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        result = parse(find_lecture(parsed_course, 920001), tmp_path)

    assert f"Unknown asset type: {(asset_type or '').lower()}" in caplog.text
    # a video is still a video, whatever the api calls its asset
    assert result["sources_count"] == 3


def test_source_without_label_or_type_is_skipped(parsed_course, tmp_path, caplog):
    """label.lower() and type.replace() raised AttributeError on None."""
    videos = asset_of(parsed_course)["stream_urls"]["Video"]
    videos[0]["label"] = None
    videos[1]["type"] = None
    videos[3]["label"] = "Audio"  # the audio rendition of a stream isn't a lecture video

    with caplog.at_level(logging.DEBUG, logger=LOGGER_NAME):
        result = parse(find_lecture(parsed_course, 920001), tmp_path)

    # a source without a height can't be ranked, so it is left out
    assert [s["height"] for s in result["sources"]] == ["720", "480"]
    # the type is only used for the file extension, which is then empty
    assert result["sources"][0]["extension"] == ""
    assert "Skipping video source None" in caplog.text


def test_source_with_an_automatic_height_is_skipped(parsed_course, tmp_path):
    """int("Auto") raised ValueError later, while the sources were sorted."""
    asset_of(parsed_course)["stream_urls"]["Video"][0]["label"] = "Auto"

    result = parse(find_lecture(parsed_course, 920001), tmp_path)

    assert [s["height"] for s in result["sources"]] == ["720", "480"]


def test_source_without_a_url_is_skipped(parsed_course, tmp_path):
    asset_of(parsed_course)["stream_urls"]["Video"][0]["file"] = None

    result = parse(find_lecture(parsed_course, 920001), tmp_path)

    assert [s["height"] for s in result["sources"]] == ["720", "480"]


def test_supplementary_asset_without_a_type_or_title_is_skipped(parsed_course, tmp_path):
    """asset_type.lower() and sanitize_filename(title) raised on None."""
    supplementary = find_lecture(parsed_course, 920001)["data"]["supplementary_assets"]
    supplementary[0]["asset_type"] = None
    supplementary[1]["title"] = None

    result = parse(find_lecture(parsed_course, 920001), tmp_path)

    assert [(a["type"], a["title"]) for a in result["assets"]] == [
        ("source_code", "Untitled asset"),
        ("external_link", "GitHub repository"),
    ]


@pytest.mark.parametrize(
    "download_urls",
    [
        {"File": []},  # [0] on an empty list raised IndexError
        {"File": [{}]},
        {"File": [{"file": None}]},
    ],
)
def test_download_asset_with_an_empty_download_list_is_skipped_with_a_warning(caplog, download_urls):
    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        result = extract_download(
            {"id": 7, "filename": "notes.pdf", "download_urls": download_urls}, 4, "File", "file"
        )

    assert result == []
    assert "Asset 'notes.pdf' has no download url, skipping it" in caplog.text


@pytest.mark.parametrize("download_urls", [{}, None, "not a dict"])
def test_download_asset_without_download_urls_is_skipped(download_urls):
    assert (
        extract_download({"id": 7, "filename": "notes.pdf", "download_urls": download_urls}, 4, "File", "file") == []
    )


def test_download_asset_without_a_filename_is_named_after_its_id():
    """Joining the lecture number onto None raised TypeError."""
    entry = extract_download(
        {"id": 971011, "download_urls": {"File": [{"file": "https://x.invalid/a"}]}}, 2, "File", "file"
    )

    assert entry == [
        {
            "type": "file",
            "filename": "002 971011",
            "extension": "",
            "download_url": "https://x.invalid/a",
            "id": 971011,
        }
    ]


def test_download_asset_keeps_the_extension_and_title():
    entry = extract_download(
        {"id": 7, "filename": "slides.pdf", "download_urls": {"Presentation": [{"file": "https://x.invalid/s.pdf"}]}},
        12,
        "Presentation",
        "presentation",
        title="Slides",
    )

    assert entry[0]["filename"] == "012 slides.pdf"
    assert entry[0]["extension"] == "pdf"
    assert entry[0]["title"] == "Slides"


def test_supplementary_assets_ignore_other_types_and_non_dicts():
    """The api also returns types that aren't downloaded (e.g. video), and nothing is made of them."""
    assets = [{"id": 1, "title": "Intro clip", "asset_type": "Video"}, "not a dict", None]

    assert extract_supplementary_assets(assets, 1) == []


def caption(**fields):
    return {"_class": "caption", "url": "https://x.invalid/en.vtt", **fields}


@pytest.mark.parametrize(
    ("track", "language"),
    [
        (caption(language="en", locale_id="en_US"), "en"),
        # the language is matched on locale_id when the api leaves the name out
        (caption(locale_id="fr_FR"), "fr"),
        (caption(srclang="nl"), "nl"),
        (caption(label="Polski"), "Polski"),
        # no language at all: the old code read track["locale_id"] and raised KeyError
        (caption(), None),
        (caption(locale_id=None, language=None), None),
    ],
)
def test_caption_language(track, language):
    result = extract_subtitles([track])

    assert [s["language"] for s in result] == ([language] if language else [])


def test_captions_that_are_no_caption_tracks_or_have_no_url_are_skipped(caplog):
    tracks = [
        {"_class": "transcript", "locale_id": "en_US"},
        caption(language="en"),
        caption(language="de", url=None),
        "not a dict",
    ]

    with caplog.at_level(logging.DEBUG, logger=LOGGER_NAME):
        result = extract_subtitles(tracks)

    assert [s["language"] for s in result] == ["en"]
    assert "Skipping a caption track without a language" not in caplog.text


@pytest.mark.parametrize("tracks", [None, "en_US", []])
def test_captions_missing_or_of_the_wrong_type(tracks):
    assert extract_subtitles(tracks) == []


def test_caption_extension_follows_the_download_url():
    tracks = [
        caption(language="en", url="https://x.invalid/a.vtt?token=1"),
        caption(language="de", url="https://x.invalid/a.srt"),
    ]

    assert [s["extension"] for s in extract_subtitles(tracks)] == ["vtt", "srt"]


# --- HLS ----------------------------------------------------------------------------------------------


@pytest.mark.parametrize("url", ["https://media.example.invalid/stream.m3u8", None, ""])
def test_hls_url_without_an_asset_id_is_skipped(tmp_path, caplog, url):
    """search(url).group("id") raised AttributeError when the url had no asset id, or was None."""
    session = FakeSession()

    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        result = extract_m3u8(session, url, tmp_path)

    assert result == []
    assert "Could not find the asset id in the HLS url" in caplog.text
    assert session.requests == []
    assert list(tmp_path.iterdir()) == []


def hls_session(master, variant="#EXTM3U\n"):
    """A session that serves the master playlist and a variant playlist for each of its streams."""
    streams = [line for line in master.splitlines() if line and not line.startswith("#")]
    routes = {HLS_MASTER_URL: FakeResponse(text=master)}
    for stream in streams:
        routes[stream.split("?")[0]] = FakeResponse(text=variant)
    return FakeSession(routes)


def test_hls_streams_are_saved_to_the_temp_dir_and_listed(tmp_path):
    session = hls_session(fixture_text("hls_master.m3u8"), "#EXTM3U\n#EXTINF:9.6,\nseg_00000.ts\n#EXT-X-ENDLIST\n")
    hls_dir = tmp_path / "hls"

    result = extract_m3u8(session, HLS_MASTER_URL, hls_dir)

    # the audio-only stream has no resolution and is left out
    assert [(s["type"], s["height"], s["width"], s["extension"]) for s in result] == [
        ("hls", 1080, 1920, "mp4"),
        ("hls", 720, 1280, "mp4"),
    ]
    assert [s["download_url"] for s in result] == [
        (hls_dir / "index_960001_1920x1080.m3u8").as_uri(),
        (hls_dir / "index_960001_1280x720.m3u8").as_uri(),
    ]
    # the master playlist is saved as well, and only the two video streams are requested
    assert sorted(p.name for p in hls_dir.iterdir()) == [
        "index_960001.m3u8",
        "index_960001_1280x720.m3u8",
        "index_960001_1920x1080.m3u8",
    ]
    assert len(session.requests) == 3


def test_hls_streams_without_codecs_or_with_a_repeated_height_are_listed_once(tmp_path):
    master = (
        "#EXTM3U\n"
        '#EXT-X-STREAM-INF:BANDWIDTH=5000000,RESOLUTION=1920x1080,CODECS="avc1.640028,mp4a.40.2"\n'
        "https://media.example.invalid/assets/5/hls/1080/index.m3u8\n"
        '#EXT-X-STREAM-INF:BANDWIDTH=4000000,RESOLUTION=1920x1080,CODECS="avc1.640028,mp4a.40.2"\n'
        "https://media.example.invalid/assets/5/hls/1080b/index.m3u8\n"
        "#EXT-X-STREAM-INF:BANDWIDTH=800000,RESOLUTION=640x360\n"
        "https://media.example.invalid/assets/5/hls/360/index.m3u8\n"
    )
    url = "https://media.example.invalid/assets/5/hls/index.m3u8"
    session = FakeSession(
        {
            url: FakeResponse(text=master),
            "https://media.example.invalid/assets/5/hls/1080/index.m3u8": FakeResponse(text="#EXTM3U\n"),
        }
    )

    result = extract_m3u8(session, url, tmp_path)

    assert [s["height"] for s in result] == [1080]
    # neither the second 1080 stream nor the one without codecs is requested
    assert session.requests == [url, "https://media.example.invalid/assets/5/hls/1080/index.m3u8"]


def test_hls_fetch_failure_is_logged_and_the_streams_so_far_are_kept(tmp_path, caplog):
    master = (
        "#EXTM3U\n"
        '#EXT-X-STREAM-INF:BANDWIDTH=5000000,RESOLUTION=1920x1080,CODECS="avc1.640028,mp4a.40.2"\n'
        "https://media.example.invalid/assets/5/hls/1080/index.m3u8\n"
        '#EXT-X-STREAM-INF:BANDWIDTH=2500000,RESOLUTION=1280x720,CODECS="avc1.64001f,mp4a.40.2"\n'
        "https://media.example.invalid/assets/5/hls/720/index.m3u8\n"
    )
    url = "https://media.example.invalid/assets/5/hls/index.m3u8"
    session = FakeSession(
        {
            url: FakeResponse(text=master),
            "https://media.example.invalid/assets/5/hls/1080/index.m3u8": FakeResponse(text="#EXTM3U\n"),
            "https://media.example.invalid/assets/5/hls/720/index.m3u8": FakeResponse(status_code=403),
        }
    )

    with caplog.at_level(logging.ERROR, logger=LOGGER_NAME):
        result = extract_m3u8(session, url, tmp_path)

    assert [s["height"] for s in result] == [1080]
    assert "while fetching hls streams" in caplog.text


@pytest.mark.parametrize("label", ["Auto", None, "1080"])
def test_an_hls_playlist_is_fetched_whatever_its_label(parsed_course, tmp_path, label):
    """A playlist is ranked by the resolutions inside it, not by its own label.

    The guard for heights that aren't numbers ("Auto", a missing one) used to run before the HLS check,
    which silently dropped every HLS playlist.
    """
    session = hls_session(fixture_text("hls_master.m3u8"))
    lecture = find_lecture(parsed_course, 920001)
    lecture["data"]["asset"]["stream_urls"]["Video"][3]["label"] = label

    result = parse_lecture(lecture, skip_hls=False, session=session, hls_temp_dir=tmp_path / "hls")

    assert [s["type"] for s in result["sources"]] == ["video", "video", "video", "hls", "hls"]
    assert [s["height"] for s in result["sources"][3:]] == [1080, 720]
    assert result["sources"][3]["download_url"] == (tmp_path / "hls" / "index_960001_1920x1080.m3u8").as_uri()


def test_hls_streams_are_not_fetched_with_skip_hls(parsed_course, tmp_path):
    session = hls_session(fixture_text("hls_master.m3u8"))

    result = parse(find_lecture(parsed_course, 920001), tmp_path, skip_hls=True, session=session)

    assert [s["type"] for s in result["sources"]] == ["video", "video", "video"]
    assert session.requests == []


def test_skip_hls_is_ignored_without_a_session(parsed_course, tmp_path):
    result = parse(find_lecture(parsed_course, 920001), tmp_path, skip_hls=False)

    assert [s["type"] for s in result["sources"]] == ["video", "video", "video"]
    assert not (tmp_path / "hls").exists()


# --- DASH ----------------------------------------------------------------------------------------------


def test_mpd_without_an_audio_track_is_video_only(caplog, mpd_formats):
    """Silent lectures (#303) have no audio format to add to the video one."""
    mpd_formats(
        [
            {
                "format_id": "v1080",
                "ext": "mp4",
                "vcodec": "avc1.640028",
                "acodec": "none",
                "height": 1080,
                "tbr": 3500.0,
            },
            {
                "format_id": "v720",
                "ext": "mp4",
                "vcodec": "avc1.64001f",
                "acodec": "none",
                "height": 720,
                "tbr": 1500.0,
            },
        ]
    )

    with caplog.at_level(logging.DEBUG, logger=LOGGER_NAME):
        result = extract_mpd(MPD_URL)

    assert [s["format_id"] for s in result] == ["v1080", "v720"]
    assert "No audio track found in MPD" in caplog.text


def test_mpd_failure_is_logged_and_returns_no_sources(monkeypatch, caplog):
    def fail(self, url, **kwargs):
        raise RuntimeError("manifest unavailable")

    monkeypatch.setattr(FakeYoutubeDL, "extract_info", fail)

    with caplog.at_level(logging.ERROR, logger=LOGGER_NAME):
        result = extract_mpd(MPD_URL)

    assert result == []
    assert "Error fetching MPD streams" in caplog.text


# --- saved data ---------------------------------------------------------------------------------------


def test_strip_media_license_tokens_removes_every_token(curriculum):
    stripped = strip_media_license_tokens(curriculum)

    assert "media_license_token" not in stripped["results"][1]["asset"]
    assert "FAKE_MEDIA_LICENSE_TOKEN" not in str(stripped)
    assert stripped["results"][1]["asset"]["id"] == 960001
    # the caller's data is left alone
    assert curriculum["results"][1]["asset"]["media_license_token"].startswith("FAKE_MEDIA_LICENSE_TOKEN")


def test_upgrade_parsed_data_reads_old_saved_files():
    """Older saved files kept the slug under course_title and the title under title."""
    old = {"course_id": 1, "course_title": "the-slug", "title": "The Title", "chapters": [], "bearer_token": "secret"}

    upgraded = upgrade_parsed_data(old)

    assert upgraded["course_slug"] == "the-slug"
    assert upgraded["course_title"] == "The Title"
    assert "title" not in upgraded
    assert "bearer_token" not in upgraded


def test_upgrade_parsed_data_leaves_new_saved_files_alone():
    new = {"course_id": 1, "course_title": "The Title", "course_slug": "the-slug", "chapters": []}

    assert upgrade_parsed_data(new) == new


def test_media_sources_that_are_not_objects_are_skipped():
    # nothing here is a DASH manifest, so no manifest is fetched
    assert extract_media_sources([None, "a string", 42, {"type": "video/mp4", "src": "x.mp4"}]) == []
