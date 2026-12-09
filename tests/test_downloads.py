"""Tests for running aria2c and the other tools (utils.py), and for telling finished downloads from interrupted ones."""

import io
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest

from udemy_downloader import utils
from udemy_downloader.constants import LOGGER_NAME
from udemy_downloader.control import RunControl, use_control
from udemy_downloader.errors import Cancelled
from udemy_downloader.events import FileProgress
from udemy_downloader.utils import (
    check_for_aria,
    check_for_ffmpeg,
    download_aria,
    is_downloaded,
    log_subprocess_output,
    run_logged,
)

ARIA2C_INSTALLED = shutil.which("aria2c") is not None


# --- is_downloaded ---------------------------------------------------------------------------------------


def test_a_file_that_exists_is_downloaded(tmp_path):
    path = tmp_path / "001 Welcome.mp4"
    path.write_bytes(b"video")

    assert is_downloaded(path)
    assert is_downloaded(str(path))


def test_a_missing_file_is_not_downloaded(tmp_path):
    assert not is_downloaded(tmp_path / "001 Welcome.mp4")


def test_a_folder_is_not_a_download(tmp_path):
    (tmp_path / "001 Welcome.mp4").mkdir()

    assert not is_downloaded(tmp_path / "001 Welcome.mp4")


def test_a_file_next_to_aria2s_control_file_is_an_interrupted_download(tmp_path):
    """aria2c used to write straight to the final name, so a killed run left a partial file that looked finished."""
    path = tmp_path / "001 Welcome.mp4"
    path.write_bytes(b"the first half of the video")
    (tmp_path / "001 Welcome.mp4.aria2").write_bytes(b"control")

    assert not is_downloaded(path)


def test_a_part_file_is_not_a_finished_download(tmp_path):
    (tmp_path / "001 Welcome.mp4.part").write_bytes(b"half")
    (tmp_path / "001 Welcome.mp4.part.aria2").write_bytes(b"control")

    assert not is_downloaded(tmp_path / "001 Welcome.mp4")


# --- download_aria ---------------------------------------------------------------------------------------


@pytest.fixture
def aria2c(monkeypatch):
    """Stands in for aria2c as download_aria runs it: writes the file named by -o into the folder named by -d."""
    state = SimpleNamespace(exit_code=0, calls=[])

    def run(args, prefix, **kwargs):
        state.calls.append(args)
        if state.exit_code != 0:
            return state.exit_code
        folder, name = args[args.index("-d") + 1], args[args.index("-o") + 1]
        (Path(folder) / name).write_bytes(b"downloaded by aria2c")
        return 0

    monkeypatch.setattr(utils, "run_logged", run)
    return state


def test_the_download_goes_to_a_part_file_that_gets_its_final_name_when_complete(tmp_path, aria2c):
    target = tmp_path / "001 Welcome.mp4"

    download_aria("https://x.invalid/lecture.mp4", tmp_path, "001 Welcome.mp4")

    assert target.read_bytes() == b"downloaded by aria2c"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["001 Welcome.mp4"]
    # aria2c is asked for the .part name: a partial file can never pass for the finished one
    args = aria2c.calls[0]
    assert args[0:2] == ["aria2c", "https://x.invalid/lecture.mp4"]
    assert args[args.index("-o") + 1] == "001 Welcome.mp4.part"
    assert args[args.index("-d") + 1] == str(tmp_path)
    # an interrupted download continues where it stopped, under the same name
    assert "-c" in args
    assert "--auto-file-renaming=false" in args


def test_a_failed_download_raises_and_leaves_nothing_that_looks_complete(tmp_path, aria2c):
    aria2c.exit_code = 1

    with pytest.raises(Exception, match="Return code from the downloader was non-0"):
        download_aria("https://x.invalid/lecture.mp4", tmp_path, "001 Welcome.mp4")

    assert not is_downloaded(tmp_path / "001 Welcome.mp4")
    assert list(tmp_path.iterdir()) == []


def test_a_partial_file_from_an_interrupted_download_is_not_mistaken_for_the_download(tmp_path, aria2c):
    (tmp_path / "001 Welcome.mp4.part").write_bytes(b"half")
    (tmp_path / "001 Welcome.mp4.part.aria2").write_bytes(b"control")

    download_aria("https://x.invalid/lecture.mp4", tmp_path, "001 Welcome.mp4")

    assert (tmp_path / "001 Welcome.mp4").read_bytes() == b"downloaded by aria2c"


def test_an_interrupted_download_of_an_earlier_version_is_replaced_and_its_control_file_removed(tmp_path, aria2c):
    """Those versions wrote to the final name and left its .aria2 file behind."""
    (tmp_path / "001 Welcome.mp4").write_bytes(b"the first half of the video")
    (tmp_path / "001 Welcome.mp4.aria2").write_bytes(b"control")

    download_aria("https://x.invalid/lecture.mp4", tmp_path, "001 Welcome.mp4")

    assert (tmp_path / "001 Welcome.mp4").read_bytes() == b"downloaded by aria2c"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["001 Welcome.mp4"]


# --- run_logged ------------------------------------------------------------------------------------------


def test_the_output_of_a_tool_goes_to_the_debug_log_line_by_line(caplog):
    script = "import sys; print('first line'); print('on stderr', file=sys.stderr); sys.exit(3)"

    with caplog.at_level(logging.DEBUG, logger=LOGGER_NAME):
        code = run_logged([sys.executable, "-c", script], "ARIA2")

    assert code == 3
    assert "[ARIA2]: 'first line'" in caplog.text
    assert "[ARIA2]: 'on stderr'" in caplog.text


def test_a_tool_that_fails_has_the_last_lines_of_its_output_in_the_error_log(caplog):
    script = "import sys\nfor i in range(40): print(f'line {i}')\nsys.exit(2)"

    with caplog.at_level(logging.DEBUG, logger=LOGGER_NAME):
        run_logged([sys.executable, "-c", script], "YTDLP")

    # the reason for a failure shouldn't only be visible with --log-level DEBUG
    error = next(r for r in caplog.records if r.levelno == logging.ERROR)
    assert error.message.startswith("[YTDLP] exited with code 2, last lines of output:")
    assert "line 39" in error.message
    assert "line 5" not in error.message


def test_output_that_is_no_utf8_is_logged_with_the_bad_bytes_replaced(caplog):
    script = "import sys; sys.stdout.buffer.write(b'ok\\xff\\xfeend\\n')"

    with caplog.at_level(logging.DEBUG, logger=LOGGER_NAME):
        code = run_logged([sys.executable, "-c", script], "FFMPEG")

    assert code == 0
    assert "ok\ufffd\ufffdend" in caplog.text


def run_with_a_deadline(args, prefix, seconds=60):
    """run_logged(), failing the test instead of hanging it if the tool's output isn't drained."""
    result = {}

    def target():
        result["code"] = run_logged(args, prefix)

    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    thread.join(seconds)
    assert not thread.is_alive(), f"run_logged hung while running {args[0]}"
    return result["code"]


def test_a_tool_that_writes_more_than_a_pipe_can_hold_does_not_hang(caplog):
    """The old code read stdout to the end before looking at stderr, which could block forever."""
    script = (
        "import sys\n"
        "for _ in range(8000):\n"
        "    sys.stdout.write('o' * 100 + '\\n')\n"
        "    sys.stderr.write('e' * 100 + '\\n')"
    )

    with caplog.at_level(logging.DEBUG, logger=LOGGER_NAME):
        assert run_with_a_deadline([sys.executable, "-c", script], "ARIA2") == 0

    assert "[ARIA2]: '" + "o" * 100 + "'" in caplog.text
    assert "[ARIA2]: '" + "e" * 100 + "'" in caplog.text


def test_log_subprocess_output_returns_the_lines():
    pipe = io.BytesIO(b"  one  \ntwo\r\n\n\xff\n")

    lines = log_subprocess_output("FFMPEG", pipe)

    assert lines == ["one", "two", "", "\ufffd"]


def test_a_tools_output_reaches_the_log_file(make_app):
    """The tools log through a logger of their own. It used to be separate from the application's, so the log
    file that the end-of-run summary points at never had any of their output."""
    app = make_app(log_level_str="DEBUG")

    code = run_logged([sys.executable, "-c", "import sys; print('ARIA2-PROBE'); sys.exit(1)"], "ARIA2")

    assert code == 1
    log = app.log_file_path.read_text(encoding="utf8")
    assert "[ARIA2]: 'ARIA2-PROBE'" in log
    assert "[ARIA2] exited with code 1, last lines of output:" in log


def test_a_failing_tool_is_in_the_log_file_at_the_default_level(make_app):
    app = make_app()

    run_logged([sys.executable, "-c", "import sys; print('FFMPEG-PROBE'); sys.exit(7)"], "FFMPEG")

    log = app.log_file_path.read_text(encoding="utf8")
    assert "[FFMPEG] exited with code 7, last lines of output:\nFFMPEG-PROBE" in log
    # the single lines are only logged at DEBUG
    assert "[FFMPEG]: '" not in log


def test_tool_warnings_and_retries_reach_the_log_at_default_level(make_app):
    app = make_app()
    script = "print('[download] Got error: HTTP Error 503. Retrying (1/3)...'); print('normal line')"

    assert run_logged([sys.executable, "-c", script], "YTDLP") == 0

    log = app.log_file_path.read_text(encoding="utf8")
    assert "[YTDLP] [download] Got error: HTTP Error 503. Retrying (1/3)..." in log
    assert "normal line" not in log


def test_a_cancelled_tool_logs_its_last_output_lines(make_app):
    app = make_app()
    control = RunControl()
    script = "import sys, time; print('YTDLP-LAST-LINE', flush=True); time.sleep(10)"

    def cancel_soon():
        time.sleep(0.2)
        control.cancel()

    threading.Thread(target=cancel_soon, daemon=True).start()
    with use_control(control), pytest.raises(Cancelled):
        run_logged([sys.executable, "-c", script], "YTDLP")

    log = app.log_file_path.read_text(encoding="utf8")
    assert "[YTDLP] cancelled, last lines of output:" in log
    assert "YTDLP-LAST-LINE" in log


# --- the tools are found ----------------------------------------------------------------------------------


def test_a_missing_aria2c_is_noticed(monkeypatch):
    def not_found(args, **kwargs):
        raise FileNotFoundError(args)

    monkeypatch.setattr(subprocess, "Popen", not_found)

    assert check_for_aria() is False


def test_the_tools_are_never_started_by_a_test():
    """A test that forgets to fake a tool fails at once, instead of hanging on retries or downloading something."""
    with pytest.raises(AssertionError, match="the test tried to start aria2c"):
        subprocess.Popen(["aria2c", "-v"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    with pytest.raises(AssertionError, match="the test tried to start ffmpeg"):
        subprocess.run(["ffmpeg", "-version"])
    with pytest.raises(AssertionError, match="the test tried to start yt-dlp"):
        subprocess.Popen(["yt-dlp", "--version"])
    with pytest.raises(AssertionError, match="the test tried to start ffmpeg"):
        # found through PATH or with an extension, as on Windows
        subprocess.Popen([shutil.which("ffmpeg") or "ffmpeg.exe", "-version"])
    # anything else still runs
    assert subprocess.run([sys.executable, "-c", "print('ok')"], capture_output=True).returncode == 0


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not installed")
@pytest.mark.real_tools
def test_ffmpeg_is_found_with_its_version():
    found, version = check_for_ffmpeg()

    assert found is True
    assert version.startswith("ffmpeg version ")


def test_a_missing_ffmpeg_is_noticed(monkeypatch):
    def not_found(args, **kwargs):
        raise FileNotFoundError(args)

    monkeypatch.setattr(subprocess, "run", not_found)

    assert check_for_ffmpeg() == (False, None)


# --- with the real aria2c ----------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def interrupted_server():
    """A local server for one file whose connection drops halfway, until the test lets it finish."""
    body = bytes(range(256)) * 1024  # 256 KiB, less than aria2c's smallest piece
    state = SimpleNamespace(body=body, interrupt=True, ranges=[])

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path.endswith("/missing.bin"):
                self.send_error(404)
                return
            first, last = 0, len(state.body) - 1
            requested = self.headers.get("Range")
            if requested:
                first, last = (int(value) for value in requested.removeprefix("bytes=").split("-"))
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {first}-{last}/{len(state.body)}")
            else:
                self.send_response(200)
            state.ranges.append(requested)
            self.send_header("Content-Length", str(last - first + 1))
            self.end_headers()
            chunk = state.body[first : last + 1]
            if state.interrupt:
                chunk = chunk[: len(chunk) // 2]
            self.wfile.write(chunk)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    state.url = f"http://127.0.0.1:{server.server_port}/lecture.bin"
    state.missing_url = f"http://127.0.0.1:{server.server_port}/missing.bin"
    yield state
    server.shutdown()
    server.server_close()


@pytest.mark.skipif(not ARIA2C_INSTALLED, reason="aria2c is not installed")
@pytest.mark.real_tools
def test_an_interrupted_download_is_finished_by_the_next_run_with_the_real_aria2c(tmp_path, interrupted_server):
    server = interrupted_server
    target = tmp_path / "001 Welcome.mp4"

    with pytest.raises(Exception, match="Return code from the downloader was non-0"):
        download_aria(server.url, tmp_path, "001 Welcome.mp4")

    # what a dropped connection leaves behind: a partial file and its control file
    part = tmp_path / "001 Welcome.mp4.part"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["001 Welcome.mp4.part", "001 Welcome.mp4.part.aria2"]
    received = part.stat().st_size
    assert 0 < received < len(server.body)
    assert not is_downloaded(target)
    server.ranges.clear()

    server.interrupt = False
    download_aria(server.url, tmp_path, "001 Welcome.mp4")

    assert is_downloaded(target)
    assert target.read_bytes() == server.body
    assert sorted(p.name for p in tmp_path.iterdir()) == ["001 Welcome.mp4"]
    # the second run didn't start over: it asked for a range that begins after what it already had.
    # aria2c keeps whole pieces only, so the range starts at a piece boundary below the bytes received
    starts = [int(requested.removeprefix("bytes=").split("-")[0]) for requested in server.ranges if requested]
    assert 0 < min(starts) <= received


@pytest.mark.skipif(not ARIA2C_INSTALLED, reason="aria2c is not installed")
@pytest.mark.real_tools
def test_a_missing_file_leaves_nothing_behind_with_the_real_aria2c(tmp_path, interrupted_server):
    with pytest.raises(Exception, match="Return code from the downloader was non-0"):
        download_aria(interrupted_server.missing_url, tmp_path, "001 Missing.mp4")

    assert not is_downloaded(tmp_path / "001 Missing.mp4")
    assert list(tmp_path.iterdir()) == []


@pytest.fixture
def slow_server():
    """A local server for one 2 MiB file that takes about two seconds to send, and answers range requests."""
    body = bytes(range(256)) * 8 * 1024
    state = SimpleNamespace(body=body, ranges=[])

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            first, last = 0, len(body) - 1
            requested = self.headers.get("Range")
            state.ranges.append(requested)
            if requested:
                first_text, _, last_text = requested.removeprefix("bytes=").partition("-")
                first, last = int(first_text), int(last_text or last)
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {first}-{last}/{len(body)}")
            else:
                self.send_response(200)
            self.send_header("Content-Length", str(last - first + 1))
            self.end_headers()
            try:
                for start in range(first, last + 1, 32 * 1024):
                    self.wfile.write(body[start : min(start + 32 * 1024, last + 1)])
                    time.sleep(0.03)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    state.url = f"http://127.0.0.1:{server.server_port}/lecture.bin"
    yield state
    server.shutdown()
    server.server_close()


@pytest.mark.skipif(not ARIA2C_INSTALLED, reason="aria2c is not installed")
@pytest.mark.real_tools
def test_the_real_aria2c_reports_its_progress_while_it_downloads(tmp_path, slow_server):
    """aria2c's own readout only reaches a pipe when it exits, so this needs the control file to work."""
    events = []

    with use_control(RunControl(events.append)):
        download_aria(slow_server.url, tmp_path, "001 Welcome.mp4")

    assert (tmp_path / "001 Welcome.mp4").read_bytes() == slow_server.body
    progress = [event for event in events if isinstance(event, FileProgress)]
    assert progress, "no progress was reported"
    assert {event.label for event in progress} == {"001 Welcome.mp4"}
    assert any(0 < event.percent < 100 for event in progress)
    assert [event.percent for event in progress] == sorted(event.percent for event in progress)
    assert {event.total_bytes for event in progress} == {len(slow_server.body)}


@pytest.mark.skipif(not ARIA2C_INSTALLED, reason="aria2c is not installed")
@pytest.mark.real_tools
def test_a_download_stopped_with_the_real_aria2c_continues_in_the_next_run(tmp_path, slow_server):
    control = RunControl()

    def stop_once_started(event):
        if isinstance(event, FileProgress) and event.downloaded_bytes:
            control.cancel()

    control.on_event = stop_once_started
    started = time.monotonic()
    with use_control(control), pytest.raises(Cancelled):
        download_aria(slow_server.url, tmp_path, "001 Welcome.mp4")

    # stopped well before the two seconds the whole file takes, leaving what's needed to continue
    assert time.monotonic() - started < 1.9
    assert sorted(p.name for p in tmp_path.iterdir()) == ["001 Welcome.mp4.part", "001 Welcome.mp4.part.aria2"]
    slow_server.ranges.clear()

    download_aria(slow_server.url, tmp_path, "001 Welcome.mp4")

    assert (tmp_path / "001 Welcome.mp4").read_bytes() == slow_server.body
    starts = [int(requested.removeprefix("bytes=").split("-")[0]) for requested in slow_server.ranges if requested]
    assert min(starts) > 0


# --- the H.265 encoder with the real ffmpeg --------------------------------------------------------------------


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not installed")
@pytest.mark.real_tools
def test_auto_picks_an_h265_encoder_that_works_with_the_real_ffmpeg():
    """Without a usable graphics card (as on CI) every GPU encoder's test encode fails and libx265 is used.

    Set UDL_EXPECT_NO_GPU=1 where the machine has no graphics card encoder, to check the fallback is taken.
    """
    from udemy_downloader.constants import GPU_H265_ENCODERS
    from udemy_downloader.downloader import gpu_encoder_works, pick_h265_encoder

    picked = pick_h265_encoder("ffmpeg", logging.getLogger(LOGGER_NAME))

    if os.environ.get("UDL_EXPECT_NO_GPU"):
        assert picked == "libx265"
    encoder = GPU_H265_ENCODERS.get(picked, "libx265")
    assert gpu_encoder_works("ffmpeg", encoder), f"{encoder} was picked but can't encode"
