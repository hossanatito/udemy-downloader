"""
Stopping and pausing a download run from another thread, e.g. the desktop app's Stop and Pause buttons.

The run sets the RunControl it was given as the current one (see use_control), so run_logged can find it without
every download function having to pass it along. A context variable is used, so it belongs to the thread that runs the
download and doesn't leak into other threads.
"""

import contextlib
import dataclasses
import logging
import os
import signal
import subprocess
import threading
from collections.abc import Iterator
from contextvars import ContextVar
from pathlib import Path

from udemy_downloader.constants import LOGGER_NAME
from udemy_downloader.errors import Cancelled
from udemy_downloader.events import Event, OnEvent, ignore_event

logger = logging.getLogger(f"{LOGGER_NAME}.control")

CANCELLED_MESSAGE = "Download stopped. Run it again to continue where it left off."


class RunControl:
    def __init__(self, on_event: OnEvent = ignore_event):
        self.on_event = on_event
        self._lock = threading.Lock()
        self._cancelled = threading.Event()
        self._resumed = threading.Event()
        self._resumed.set()
        self._processes: set[subprocess.Popen] = set()

    # --- called from the user interface ------------------------------------------------------------------------

    def cancel(self) -> None:
        """Stop the run: all running tools are ended, their partial files kept so the next run can continue them."""
        with self._lock:
            self._cancelled.set()
            processes = list(self._processes)
        # a paused run is waiting to start its next file, let it see that it has to stop
        self._resumed.set()
        for process in processes:
            terminate_process_tree(process)

    def pause(self) -> None:
        """Finish the file that is downloading now, then wait before starting the next one."""
        self._resumed.clear()

    def resume(self) -> None:
        self._resumed.set()

    @property
    def cancelled(self) -> bool:
        return self._cancelled.is_set()

    @property
    def paused(self) -> bool:
        return not self._resumed.is_set() and not self.cancelled

    # --- called by the download --------------------------------------------------------------------------------

    def emit(self, event: Event) -> None:
        try:
            key = _lecture_key.get()
            if key is not None and hasattr(event, "lecture_key") and getattr(event, "lecture_key") is None:
                event = dataclasses.replace(event, lecture_key=key)
            self.on_event(event)
        except Exception:
            # a broken progress display mustn't break the download
            logger.exception("The progress callback failed")

    def checkpoint(self) -> None:
        """Wait while paused, then raise Cancelled if the run was stopped. Call it before starting each file."""
        self._resumed.wait()
        if self.cancelled:
            raise Cancelled(CANCELLED_MESSAGE)

    def attach(self, process: subprocess.Popen) -> None:
        """Remember the running tool so cancel() can end it."""
        with self._lock:
            self._processes.add(process)
            cancelled = self.cancelled
        if cancelled:
            # cancel() came between starting the tool and this call
            terminate_process_tree(process)

    def detach(self, process: subprocess.Popen | None = None) -> None:
        with self._lock:
            if process is None:
                self._processes.clear()
            else:
                self._processes.discard(process)


_current: ContextVar[RunControl | None] = ContextVar("udemy_downloader_run_control", default=None)
_lecture_key: ContextVar[str | None] = ContextVar("udemy_downloader_lecture_key", default=None)


def current_control() -> RunControl:
    """The control of the run on this thread, or one that never stops or pauses outside a run."""
    return _current.get() or RunControl()


def current_lecture_key() -> str | None:
    return _lecture_key.get()


@contextlib.contextmanager
def use_control(control: RunControl) -> Iterator[RunControl]:
    token = _current.set(control)
    try:
        yield control
    finally:
        _current.reset(token)


@contextlib.contextmanager
def use_lecture_key(key: str | None) -> Iterator[str | None]:
    token = _lecture_key.set(key)
    try:
        yield key
    finally:
        _lecture_key.reset(token)


def _child_pids(pid: int) -> list[int]:
    """The processes pid started, and the ones they started (Linux only, elsewhere none are found)."""
    children = []
    for task in Path(f"/proc/{pid}/task").glob("*"):
        try:
            children += [int(child) for child in (task / "children").read_text().split()]
        except (OSError, ValueError):
            continue
    return [grandchild for child in children for grandchild in [child, *_child_pids(child)]]


# Every tool is started with this, so a windowed app (the desktop app built with PyInstaller) doesn't flash a console
# window for each one. 0 (no flags) everywhere but Windows.
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def terminate_process_tree(process: subprocess.Popen) -> None:
    """End a tool and the programs it started (yt-dlp starts aria2c and ffmpeg)."""
    if process.poll() is not None:
        return
    if os.name == "nt":
        # /T ends the whole tree, which terminate() alone doesn't do on Windows
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=NO_WINDOW,
        )
        return
    for pid in reversed(_child_pids(process.pid)):
        with contextlib.suppress(OSError):
            os.kill(pid, signal.SIGTERM)
    with contextlib.suppress(OSError):
        process.terminate()
