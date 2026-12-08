import shutil

from udemy_downloader.vtt_to_srt import convert


def test_convert_preserves_milliseconds_multiline_utf8_and_unescapes_html(tmp_path, fixtures_dir):
    shutil.copy(fixtures_dir / "sample_captions.vtt", tmp_path / "lesson.vtt")

    convert(tmp_path, "lesson")

    srt_path = tmp_path / "lesson.srt"
    assert srt_path.exists()
    assert (tmp_path / "lesson.vtt").exists()

    expected = (
        "1\n"
        "00:00:01,250 --> 00:00:04,789\n"
        "Welcome to the course & let's begin!\n"
        "\n"
        "2\n"
        "00:00:05,000 --> 00:00:08,500\n"
        "Line one with <tags>\n"
        'Line two with "quotes"\n'
        "\n"
        "3\n"
        "01:02:03,456 --> 01:02:05,005\n"
        "Café — 日本語\n"
        "\n"
    )
    assert srt_path.read_text(encoding="utf-8") == expected


def test_convert_short_mm_ss_timestamps_and_str_directory(tmp_path):
    vtt = tmp_path / "short.vtt"
    vtt.write_text(
        "WEBVTT\n\n00:01.500 --> 00:03.025\nHello\n",
        encoding="utf-8",
    )

    convert(str(tmp_path), "short")

    assert (tmp_path / "short.srt").read_text(encoding="utf-8") == ("1\n00:00:01,500 --> 00:00:03,025\nHello\n\n")


def test_convert_empty_vtt_produces_empty_srt(tmp_path):
    (tmp_path / "empty.vtt").write_text("WEBVTT\n\n", encoding="utf-8")

    convert(tmp_path, "empty")

    assert (tmp_path / "empty.srt").read_text(encoding="utf-8") == ""
