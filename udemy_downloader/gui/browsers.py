"""The browsers the app can read a Udemy sign in from, and which of them are on this computer."""

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Browser:
    id: str  # the browser_cookie3 function, and --browser on the command line
    name: str
    # where its profile lives: (environment variable, path below it) on Windows, a path below home elsewhere
    windows: tuple[tuple[str, str], ...]
    other: tuple[str, ...] = ()


# Firefox first: newer Chrome and Edge versions lock their cookies so other programs can't read them
BROWSERS = [
    Browser(
        "firefox",
        "Firefox",
        (
            ("APPDATA", r"Mozilla\Firefox\Profiles"),
            ("LOCALAPPDATA", r"Packages\Mozilla.Firefox_n80bbvh6b1yt2\LocalCache\Roaming\Mozilla\Firefox\Profiles"),
        ),
        (".mozilla/firefox", ".config/mozilla/firefox", "snap/firefox/common/.mozilla/firefox"),
    ),
    Browser("edge", "Microsoft Edge", (("LOCALAPPDATA", r"Microsoft\Edge\User Data"),), (".config/microsoft-edge",)),
    Browser("chrome", "Google Chrome", (("LOCALAPPDATA", r"Google\Chrome\User Data"),), (".config/google-chrome",)),
    Browser(
        "brave",
        "Brave",
        (("LOCALAPPDATA", r"BraveSoftware\Brave-Browser\User Data"),),
        (".config/BraveSoftware/Brave-Browser",),
    ),
    Browser("opera", "Opera", (("APPDATA", r"Opera Software\Opera Stable"),), (".config/opera",)),
    Browser("opera_gx", "Opera GX", (("APPDATA", r"Opera Software\Opera GX Stable"),)),
    Browser("vivaldi", "Vivaldi", (("LOCALAPPDATA", r"Vivaldi\User Data"),), (".config/vivaldi",)),
    Browser("chromium", "Chromium", (("LOCALAPPDATA", r"Chromium\User Data"),), (".config/chromium",)),
    Browser("librewolf", "LibreWolf", (("APPDATA", r"librewolf\Profiles"),), (".librewolf",)),
]
BY_ID = {browser.id: browser for browser in BROWSERS}
RECOMMENDED = "firefox"


def is_installed(browser: Browser, environ=os.environ, home: Path | None = None, windows: bool | None = None) -> bool:
    """True if the browser's profile folder exists, which is what reading its cookies needs."""
    windows = os.name == "nt" if windows is None else windows
    if windows:
        for variable, below in browser.windows:
            base = environ.get(variable)
            if base and (Path(base) / below.replace("\\", os.sep)).is_dir():
                return True
        return False
    home = home or Path.home()
    return any((home / below).is_dir() for below in browser.other)


def list_browsers(**detect) -> list[dict]:
    return [
        {
            "id": browser.id,
            "name": browser.name,
            "installed": is_installed(browser, **detect),
            "recommended": browser.id == RECOMMENDED,
        }
        for browser in BROWSERS
    ]


def browser_name(browser_id: str | None) -> str:
    """The name to show in messages, e.g. "Firefox"."""
    if browser_id == "file":
        return "the cookies file"
    browser = BY_ID.get(browser_id or "")
    return browser.name if browser else (browser_id or "your browser")
