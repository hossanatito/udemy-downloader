"""
What a download run reports while it works, for the desktop app (and anything else that wants to show progress).

Pass a callback to Udemy(..., on_event=...): it is called with one of these objects at each step. It is called on the
thread that runs the download, so a user interface should hand the event over to its own thread.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

# what happened to one lecture
LectureResult = Literal[
    "downloaded",  # something new was saved
    "already_present",  # everything was already on disk from an earlier run
    "skipped",  # nothing to save with the chosen options
    "skipped_protected",  # the video is DRM protected and there is no way to decrypt it
    "failed",  # at least one part of the lecture couldn't be saved
    "cancelled",  # the run was stopped while working on this lecture
]


@dataclass(frozen=True)
class LectureStarted:
    chapter_index: int | None
    chapter_title: str | None
    lecture_index: int | None
    lecture_title: str | None
    # counts every lecture of the course, so it can drive an overall progress bar
    total_lectures: int | None


@dataclass(frozen=True)
class FileProgress:
    """How far a tool (aria2c, yt-dlp) has got with one file. Any value the tool didn't report is None."""

    label: str
    percent: float | None = None
    downloaded_bytes: int | None = None
    total_bytes: int | None = None
    # bytes per second
    speed: float | None = None
    # seconds left
    eta: int | None = None
    lecture_key: str | None = None


@dataclass(frozen=True)
class Activity:
    """What the active lecture is doing right now, or a background warning/retry the user should see."""

    step: Literal["video", "captions", "files", "encoding", "warning"]
    message: str = ""
    level: Literal["info", "warning", "error"] = "info"
    lecture_key: str | None = None


@dataclass(frozen=True)
class LectureFinished:
    lecture_title: str | None
    result: LectureResult
    # one line per part that failed, e.g. "001 Welcome (caption: en)"
    problems: list[str] = field(default_factory=list)
    lecture_key: str | None = None


@dataclass(frozen=True)
class RunFinished:
    downloaded: int
    already_present: int
    failed: list[str]
    skipped_protected: list[str]
    cancelled: bool = False


Event = LectureStarted | FileProgress | Activity | LectureFinished | RunFinished
OnEvent = Callable[[Event], None]


def ignore_event(event: Event) -> None:
    """The default callback: the command line shows its progress in the log instead."""
