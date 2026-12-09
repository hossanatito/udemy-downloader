"""
Turn what the downloader raises or reports into the error catalogue's ids (docs/gui/errors.md), which the page
looks up for the text. Only plain data crosses to the page: {"id": ..., "params": {...}, "details": ...}.
"""

import errno
import re
import traceback
from pathlib import Path, PureWindowsPath

from udemy_downloader.errors import (
    BlockedByUdemy,
    CookiesUnreadable,
    CourseNotFound,
    InvalidCourseUrl,
    NetworkError,
    NotSignedIn,
    SetupError,
)
from udemy_downloader.gui.browsers import browser_name


def _details(error: BaseException) -> str:
    return "".join(traceback.format_exception(type(error), error, error.__traceback__)).strip()


def error_for(error: BaseException, *, browser: str | None = None, signed_in: bool = False, folder=None) -> dict:
    """The catalogue entry for an error that stops a step.

    signed_in: the Sign in step already passed, so NotSignedIn means the sign in expired.
    folder: the download folder, to name its drive when the disk is full.
    """
    params: dict = {}
    if isinstance(error, CookiesUnreadable):
        if error.browser == "file":
            error_id = "cookies_file_unreadable"
        else:
            error_id, params = "browser_unreadable", {"browser": browser_name(error.browser)}
    elif isinstance(error, NotSignedIn):
        error_id = "sign_in_expired" if signed_in else "signed_out"
        params = {"browser": browser_name(browser)}
    elif isinstance(error, InvalidCourseUrl):
        error_id = "not_a_course_link"
    elif isinstance(error, CourseNotFound):
        error_id = "not_enrolled"
    elif isinstance(error, BlockedByUdemy):
        error_id = "blocked"
    elif isinstance(error, NetworkError):
        error_id = "offline"
    elif isinstance(error, OSError) and error.errno == errno.ENOSPC:
        error_id = "disk_full"
        params = {"drive": _drive(folder)}
    elif isinstance(error, PermissionError):
        error_id = "folder_not_writable"
    elif isinstance(error, SetupError):
        error_id = "app_damaged"
    else:
        error_id = "unexpected"
    return {"id": error_id, "params": params, "details": _details(error)}


def _drive(folder) -> str:
    if not folder:
        return "this drive"
    # read as a Windows path wherever this runs, so "D:\\Kurse" is "D:" in tests on any system too
    path = Path(folder)
    return PureWindowsPath(folder).drive or path.anchor or str(path)


_PART = re.compile(r"\((caption: [^)]*|asset: .*|practice asset: .*|quiz|practice|role-play|unexpected error)\)$")


def lecture_reason(result: str, problems: list[str], *, videos_wanted: bool = True) -> dict | None:
    """Why a lecture didn't fully save, as an id from errors.md's second table, or None if it did."""
    if result == "skipped_protected":
        return {"id": "protected", "params": {}}
    if result == "skipped":
        # nothing was saved: with videos wanted, the lecture had none ("Missing sources" in the log)
        return {"id": "video_missing", "params": {}} if videos_wanted else None
    if result != "failed":
        return None
    reasons = [_problem_reason(problem) for problem in problems] or [{"id": "download_failed", "params": {}}]
    # the most serious first: the lecture itself, then its files and captions
    order = ["lecture_unexpected", "download_failed", "page_failed", "file_failed", "caption_failed"]
    return min(reasons, key=lambda reason: order.index(reason["id"]))


def _problem_reason(problem: str) -> dict:
    match = _PART.search(problem)
    if not match:
        return {"id": "download_failed", "params": {}}
    part = match.group(1)
    if part.startswith("caption: "):
        return {"id": "caption_failed", "params": {"language": part.removeprefix("caption: ")}}
    if part.startswith(("asset: ", "practice asset: ")):
        return {"id": "file_failed", "params": {"file": part.split(": ", 1)[1]}}
    if part in ("quiz", "practice", "role-play"):
        return {"id": "page_failed", "params": {}}
    return {"id": "lecture_unexpected", "params": {}}
