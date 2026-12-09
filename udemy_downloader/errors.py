"""
Errors that stop a run.

The download code raises these instead of ending the program, so whoever drives it decides what to do: the command
line logs the message and exits with `exit_code`, and the desktop app shows a message for the error's type.
"""


class DownloaderError(Exception):
    """A problem that stops the run. str(error) is a message for the user"""

    exit_code = 1


class SetupError(DownloaderError):
    """Something on this computer is missing or wrong: a tool, a device file, the output folder"""


class NetworkError(DownloaderError):
    """Udemy couldn't be reached at all"""


class UnexpectedResponse(DownloaderError):
    """Udemy answered with something that isn't an API response, e.g. a login, captcha or block page"""

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class NotSignedIn(UnexpectedResponse):
    """No way to sign in was given, or Udemy refused the token or cookies"""


class CookiesUnreadable(NotSignedIn):
    """The sign in couldn't be read from the browser, or the cookies file couldn't be loaded"""

    def __init__(self, message: str, browser: str):
        super().__init__(message)
        self.browser = browser


class BlockedByUdemy(UnexpectedResponse):
    """Udemy (or Cloudflare in front of it) is turning the requests away"""


class InvalidCourseUrl(DownloaderError):
    """The url doesn't point at a course"""


class CourseNotFound(DownloaderError):
    """The course couldn't be found among the user's courses, usually because they aren't enrolled"""


class KeyfileError(SetupError):
    """keyfile.json can't be used"""


class ConfirmationUnavailable(DownloaderError):
    """A question needs an answer, but there is nobody to ask (no terminal and no --yes)"""


class Cancelled(DownloaderError):
    """The user chose to stop. Not a failure"""

    exit_code = 0
