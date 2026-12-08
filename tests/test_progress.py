"""Tests for reading how far aria2c and yt-dlp have got (progress.py)."""

import struct
import time

import pytest

from udemy_downloader.events import FileProgress
from udemy_downloader.progress import (
    YTDLP_PROGRESS_TEMPLATE,
    Aria2Watcher,
    parse_progress,
    read_aria2_control_file,
)

# --- aria2c's control file ----------------------------------------------------------------------------------


def control_file(path, *, total, piece=1024 * 1024, pieces_done=(), in_flight=(), version=1):
    """An aria2c control file: in_flight holds (piece index, finished 16 KiB blocks) pairs."""
    order = ">" if version == 1 else "<"
    piece_count = -(-total // piece)
    bitfield = bytearray(-(-piece_count // 8))
    for index in pieces_done:
        bitfield[index // 8] |= 0x80 >> (index % 8)
    data = struct.pack(">H", version) + struct.pack(f"{order}II", 0, 0)
    data += struct.pack(f"{order}IQQI", piece, total, 0, len(bitfield)) + bytes(bitfield)
    data += struct.pack(f"{order}I", len(in_flight))
    for index, blocks in in_flight:
        block_bits = bytearray(piece // (16 * 1024) // 8)
        for block in range(blocks):
            block_bits[block // 8] |= 0x80 >> (block % 8)
        data += struct.pack(f"{order}III", index, piece, len(block_bits)) + bytes(block_bits)
    path.write_bytes(data)
    return path


@pytest.mark.parametrize("version", [0, 1])
def test_the_bytes_done_are_read_from_aria2cs_control_file(tmp_path, version):
    """Version 1 is what aria2c writes today; version 0 files are in the byte order of the machine."""
    path = control_file(
        tmp_path / "a.part.aria2", total=3 * 1024 * 1024, pieces_done=[0], in_flight=[(1, 32)], version=version
    )

    # one whole piece, and half of the next one
    assert read_aria2_control_file(path) == (1024 * 1024 + 32 * 16 * 1024, 3 * 1024 * 1024)


def test_the_bytes_done_never_pass_the_size(tmp_path):
    """The last piece is shorter than the others."""
    path = control_file(tmp_path / "a.part.aria2", total=1500 * 1024, pieces_done=[0, 1])

    assert read_aria2_control_file(path) == (1500 * 1024, 1500 * 1024)


def test_a_missing_or_half_written_control_file_is_no_progress(tmp_path):
    path = control_file(tmp_path / "a.part.aria2", total=3 * 1024 * 1024, pieces_done=[0])

    assert read_aria2_control_file(tmp_path / "missing.aria2") is None
    path.write_bytes(path.read_bytes()[:20])
    assert read_aria2_control_file(path) is None


def test_the_watcher_reports_each_change_with_speed_and_time_left(tmp_path, monkeypatch):
    path = tmp_path / "a.part.aria2"
    events = []
    # the times of the reads that find a file: a second apart, then half a second later
    clock = iter([10.0, 11.0, 11.5])
    monkeypatch.setattr("udemy_downloader.progress.time.monotonic", lambda: next(clock))
    watcher = Aria2Watcher(path, "001 Welcome.mp4", events.append)

    watcher.check()  # not written yet
    control_file(path, total=4 * 1024 * 1024, pieces_done=[0])
    watcher.check()
    control_file(path, total=4 * 1024 * 1024, pieces_done=[0, 1])
    watcher.check()
    # half a second later aria2c hasn't rewritten the file yet
    watcher.check()

    assert events == [
        FileProgress(label="001 Welcome.mp4", percent=25.0, downloaded_bytes=1024**2, total_bytes=4 * 1024**2),
        FileProgress(
            label="001 Welcome.mp4",
            percent=50.0,
            downloaded_bytes=2 * 1024**2,
            total_bytes=4 * 1024**2,
            speed=1024**2,
            eta=2,
        ),
    ]


def test_the_watcher_reads_the_file_until_it_is_stopped(tmp_path):
    path = control_file(tmp_path / "a.part.aria2", total=1024, pieces_done=[])
    events = []

    with Aria2Watcher(path, "a", events.append, interval=0.01):
        deadline = time.monotonic() + 10
        while not events and time.monotonic() < deadline:
            time.sleep(0.01)

    assert events[0].percent == 0.0


# --- yt-dlp ------------------------------------------------------------------------------------------------


def test_a_ytdlp_progress_line_is_read():
    progress = parse_progress("[progress] 1048576 3145728 NA 948118.1041511885 2", "001 Welcome.mp4")

    assert progress == FileProgress(
        label="001 Welcome.mp4",
        percent=33.3,
        downloaded_bytes=1048576,
        total_bytes=3145728,
        speed=948118.1041511885,
        eta=2,
    )


def test_ytdlp_falls_back_to_its_estimate_of_the_size():
    """For HLS yt-dlp only knows the size of the fragments so far, and estimates the rest."""
    progress = parse_progress("[progress] 500 NA 2000.5 NA NA", "a")

    assert progress.total_bytes == 2000
    assert progress.percent == 25.0
    assert progress.speed is None
    assert progress.eta is None


def test_a_ytdlp_line_with_nothing_known_is_still_progress():
    assert parse_progress("[progress] NA NA NA NA NA", "a") == FileProgress(label="a")


@pytest.mark.parametrize(
    "line",
    [
        "[download] Destination: 001 Welcome.mp4",
        "[#6ef290 0.9MiB/3.0MiB(31%) CN:1 DL:912KiB ETA:2s]",
        "[progress] 1 2 3",
        "",
    ],
)
def test_other_lines_are_not_progress(line):
    assert parse_progress(line, "a") is None


def test_ytdlp_prints_the_line_the_parser_reads():
    """The template that is handed to yt-dlp and the parser must agree on the fields."""
    fields = YTDLP_PROGRESS_TEMPLATE.removeprefix("download:").split(" ")

    assert fields[0] == "[progress]"
    assert len(fields) == 6
