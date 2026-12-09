"""Tests for stopping and pausing a run (control.py) as run_logged and the tools see it."""

import ast
import logging
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from udemy_downloader.constants import LOGGER_NAME
from udemy_downloader.control import NO_WINDOW, RunControl, current_control, terminate_process_tree, use_control
from udemy_downloader.errors import Cancelled
from udemy_downloader.events import FileProgress
from udemy_downloader.utils import run_logged

# a tool that reports some progress and then takes far longer than any test should wait
SLOW_TOOL = "import sys, time\nprint('[progress] 1 9 NA NA NA', flush=True)\ntime.sleep(60)\n"


def in_thread(target, seconds=20):
    """Run target on a thread like the desktop app does; returns (thread, result) where result gets "value" or
    "error" once it ends."""
    result = {}

    def run():
        try:
            result["value"] = target()
        except BaseException as error:  # noqa: BLE001 - handed back to the test
            result["error"] = error

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return thread, result


def wait_for(condition, seconds=20):
    deadline = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.01)


# --- progress ----------------------------------------------------------------------------------------------


def test_progress_lines_become_events_and_stay_out_of_the_log(caplog):
    events = []
    script = "print('[progress] 2 8 NA NA NA')\nprint('[progress] 4 8 NA 1.0 4')\nprint('[download] 100%')"

    with caplog.at_level(logging.DEBUG, logger=LOGGER_NAME), use_control(RunControl(events.append)):
        assert run_logged([sys.executable, "-c", script], "YTDLP", label="001 Welcome.mp4") == 0

    assert [(e.label, e.percent) for e in events] == [("001 Welcome.mp4", 25.0), ("001 Welcome.mp4", 50.0)]
    assert "[YTDLP]: '[download] 100%'" in caplog.text
    assert "[progress]" not in caplog.text


def test_progress_is_labelled_with_the_tool_when_no_file_is_named():
    events = []

    with use_control(RunControl(events.append)):
        run_logged([sys.executable, "-c", "print('[progress] 1 2 NA NA NA')"], "YTDLP")

    assert events == [FileProgress(label="YTDLP", percent=50.0, downloaded_bytes=1, total_bytes=2)]


def test_aria2c_colours_do_not_reach_the_log(caplog):
    script = "print('12/08 [\\x1b[1;32mNOTICE\\x1b[0m] Download complete')"

    with caplog.at_level(logging.DEBUG, logger=LOGGER_NAME):
        run_logged([sys.executable, "-c", script], "ARIA2")

    assert "[NOTICE] Download complete" in caplog.text


def test_a_broken_progress_display_does_not_stop_the_download(caplog):
    def broken(event):
        raise RuntimeError("the window was closed")

    with use_control(RunControl(broken)):
        assert run_logged([sys.executable, "-c", "print('[progress] 1 2 NA NA NA')"], "YTDLP") == 0

    assert "The progress callback failed" in caplog.text


def test_outside_a_run_nothing_stops_or_pauses():
    control = current_control()

    control.checkpoint()
    assert not control.cancelled and not control.paused


# --- stopping ------------------------------------------------------------------------------------------------


def test_stopping_ends_the_running_tool_and_raises_cancelled():
    control = RunControl()
    # the Stop button is pressed as soon as the tool reports progress
    control.on_event = lambda event: control.cancel()

    started = time.monotonic()
    with use_control(control), pytest.raises(Cancelled, match="Run it again to continue where it left off"):
        run_logged([sys.executable, "-c", SLOW_TOOL], "ARIA2")

    assert time.monotonic() - started < 30


def test_stopping_also_ends_the_programs_the_tool_started():
    """yt-dlp starts aria2c: if only yt-dlp ended, aria2c would keep the output open and the download going."""
    tool = (
        "import subprocess, sys\n"
        f"subprocess.Popen([sys.executable, '-c', {SLOW_TOOL!r}])\n"
        "import time; time.sleep(60)\n"
    )
    control = RunControl()
    control.on_event = lambda event: control.cancel()

    def download():
        with use_control(control):
            return run_logged([sys.executable, "-c", tool], "YTDLP")

    thread, result = in_thread(download)
    thread.join(30)

    assert not thread.is_alive(), "the program the tool started was left running"
    assert isinstance(result["error"], Cancelled)


def test_a_tool_is_not_started_once_the_run_was_stopped(tmp_path):
    marker = tmp_path / "started"
    control = RunControl()
    control.cancel()

    with use_control(control), pytest.raises(Cancelled):
        run_logged([sys.executable, "-c", f"open({str(marker)!r}, 'w')"], "ARIA2")

    assert not marker.exists()


# --- pausing -------------------------------------------------------------------------------------------------


def test_a_paused_run_starts_its_next_tool_only_once_resumed(tmp_path):
    marker = tmp_path / "started"
    control = RunControl()
    control.pause()
    assert control.paused

    def download():
        with use_control(control):
            return run_logged([sys.executable, "-c", f"open({str(marker)!r}, 'w')"], "ARIA2")

    thread, result = in_thread(download)
    time.sleep(0.3)
    assert thread.is_alive() and not marker.exists()

    control.resume()
    thread.join(20)

    assert result == {"value": 0}
    assert marker.exists()


def test_pausing_lets_the_running_tool_finish():
    control = RunControl()
    control.on_event = lambda event: control.pause()
    script = "print('[progress] 1 2 NA NA NA', flush=True); import time; time.sleep(0.2); print('done')"

    with use_control(control):
        assert run_logged([sys.executable, "-c", script], "YTDLP") == 0

    assert control.paused


def test_stopping_a_paused_run_ends_it_without_starting_anything(tmp_path):
    marker = tmp_path / "started"
    control = RunControl()
    control.pause()

    def download():
        with use_control(control):
            return run_logged([sys.executable, "-c", f"open({str(marker)!r}, 'w')"], "ARIA2")

    thread, result = in_thread(download)
    wait_for(lambda: thread.is_alive())
    control.cancel()
    thread.join(20)

    assert isinstance(result["error"], Cancelled)
    assert not marker.exists()
    assert not control.paused


def test_every_tool_is_started_without_a_console_window():
    """In the windowed desktop app every tool would otherwise flash a console window on Windows."""
    import udemy_downloader

    calls = []
    for source in Path(udemy_downloader.__file__).parent.glob("*.py"):
        for node in ast.walk(ast.parse(source.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "subprocess"
                and node.func.attr in {"Popen", "run", "call", "check_call", "check_output"}
            ):
                keywords = {keyword.arg for keyword in node.keywords}
                calls.append((f"{source.name}:{node.lineno}", "creationflags" in keywords))
    assert len(calls) >= 5
    assert [where for where, ok in calls if not ok] == []


def test_no_window_is_only_set_on_windows():
    assert NO_WINDOW == (0x08000000 if os.name == "nt" else 0)


def _is_running(pid: int) -> bool:
    if os.name == "nt":
        found = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True, check=False
        ).stdout
        return str(pid) in found.split()
    try:
        state = Path(f"/proc/{pid}/stat").read_text().split(") ", 1)[1][0]
    except (OSError, IndexError):
        return False
    return state not in "ZX"  # a zombie has ended, it's only waiting for its parent


@pytest.mark.skipif(os.name != "nt" and not Path("/proc").is_dir(), reason="needs /proc to find child processes")
def test_stop_ends_the_tool_and_the_programs_it_started(tmp_path):
    """yt-dlp starts aria2c and ffmpeg; ending only yt-dlp would leave them downloading (taskkill /T on Windows)."""
    pid_file = tmp_path / "grandchild.pid"
    sleeper = "import time; time.sleep(60)"
    parent = (
        "import subprocess, sys, time\n"
        f"child = subprocess.Popen([sys.executable, '-c', {sleeper!r}])\n"
        f"open({str(pid_file)!r}, 'w').write(str(child.pid))\n"
        "time.sleep(60)\n"
    )
    process = subprocess.Popen([sys.executable, "-c", parent])
    try:
        deadline = time.monotonic() + 20
        while not (pid_file.exists() and pid_file.read_text()):
            assert time.monotonic() < deadline, "the child process never started"
            time.sleep(0.05)
        grandchild = int(pid_file.read_text())
        assert _is_running(grandchild)

        terminate_process_tree(process)
        process.wait(timeout=10)

        deadline = time.monotonic() + 10
        while _is_running(grandchild):
            assert time.monotonic() < deadline, "the program the tool started is still running"
            time.sleep(0.05)
    finally:
        if process.poll() is None:
            process.kill()
