"""
How far a download has got, for FileProgress events.

yt-dlp prints a progress line for each step (see YTDLP_PROGRESS_ARGS), which run_logged reads as it comes.

aria2c can't be read that way: when its output goes to a pipe it is held back until aria2c exits. Instead its control
file (<file>.aria2), which it rewrites every second with --auto-save-interval=1, is read while it runs.
"""

import re
import struct
import threading
import time
from collections.abc import Callable
from pathlib import Path

from udemy_downloader.events import FileProgress

# the line yt-dlp prints with YTDLP_PROGRESS_TEMPLATE; any value it doesn't know is "NA"
_YTDLP_LINE = re.compile(r"^\[progress\] (\S+) (\S+) (\S+) (\S+) (\S+)$")
YTDLP_PROGRESS_TEMPLATE = (
    "download:[progress] %(progress.downloaded_bytes)s %(progress.total_bytes)s "
    "%(progress.total_bytes_estimate)s %(progress.speed)s %(progress.eta)s"
)
# arguments that make yt-dlp print one parseable progress line at a time
YTDLP_PROGRESS_ARGS = ["--newline", "--progress-template", YTDLP_PROGRESS_TEMPLATE]

# aria2c keeps track of a piece in progress in blocks of this size
_ARIA2_BLOCK = 16 * 1024


def _number(text: str) -> float | None:
    try:
        return float(text)
    except ValueError:
        return None


def parse_progress(line: str, label: str) -> FileProgress | None:
    """A FileProgress for a progress line from yt-dlp, or None for any other line."""
    match = _YTDLP_LINE.match(line)
    if not match:
        return None
    downloaded, total, estimate, speed, eta = (_number(value) for value in match.groups())
    total = total or estimate
    percent = None
    if downloaded is not None and total:
        percent = min(100.0, round(downloaded * 100 / total, 1))
    return FileProgress(
        label=label,
        percent=percent,
        downloaded_bytes=None if downloaded is None else int(downloaded),
        total_bytes=None if total is None else int(total),
        speed=speed,
        eta=None if eta is None else int(eta),
    )


def _count_bits(data: bytes) -> int:
    return sum(bin(byte).count("1") for byte in data)


def read_aria2_control_file(path: Path) -> tuple[int, int] | None:
    """
    (bytes downloaded, total bytes) from an aria2c control file, or None if there is none or it can't be read.

    The format is described at https://aria2.github.io/manual/en/html/technical-notes.html: a bitfield of the
    finished pieces, then for each piece in progress a bitfield of its finished blocks.
    """
    try:
        data = path.read_bytes()
        version = struct.unpack_from(">H", data, 0)[0]
        # version 1 is big endian, version 0 the byte order of the machine that wrote it (little endian on Windows)
        order = ">" if version == 1 else "<"
        offset = 2 + 4  # version, extension
        (hash_length,) = struct.unpack_from(f"{order}I", data, offset)
        offset += 4 + hash_length
        piece_length, total, _uploaded, bitfield_length = struct.unpack_from(f"{order}IQQI", data, offset)
        offset += 24
        done = _count_bits(data[offset : offset + bitfield_length]) * piece_length
        offset += bitfield_length
        (in_flight,) = struct.unpack_from(f"{order}I", data, offset)
        offset += 4
        for _ in range(in_flight):
            _index, _length, blocks_length = struct.unpack_from(f"{order}III", data, offset)
            offset += 12
            done += _count_bits(data[offset : offset + blocks_length]) * _ARIA2_BLOCK
            offset += blocks_length
    except (OSError, struct.error):
        # not written yet, being rewritten, or already removed because the download is complete
        return None
    return min(done, total), total


class Aria2Watcher:
    """Reads an aria2c control file twice a second while aria2c runs and reports the progress."""

    def __init__(self, control_file: Path, label: str, emit: Callable[[FileProgress], None], interval=0.5):
        self.control_file = control_file
        self.label = label
        self.emit = emit
        self.interval = interval
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="aria2-progress", daemon=True)
        self._last: tuple[float, int] | None = None

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc_info):
        self._stop.set()
        self._thread.join()

    def _run(self) -> None:
        while not self._stop.wait(self.interval):
            self.check()

    def check(self) -> None:
        state = read_aria2_control_file(self.control_file)
        if state is None:
            return
        done, total = state
        now = time.monotonic()
        if self._last is not None and done == self._last[1]:
            # aria2c rewrites the file once a second, so half the reads find nothing new
            return
        speed = eta = None
        if self._last is not None and done > self._last[1]:
            speed = (done - self._last[1]) / (now - self._last[0])
            eta = round((total - done) / speed) if total else None
        self._last = (now, done)
        self.emit(
            FileProgress(
                label=self.label,
                percent=round(done * 100 / total, 1) if total else None,
                downloaded_bytes=done,
                total_bytes=total or None,
                speed=speed,
                eta=eta,
            )
        )
