"""
Where the desktop app keeps its files, and the choices it remembers between launches.

Everything lives in the user's own folders, never next to the app (which may be in Program Files):

- settings: %APPDATA%\\YouDemall Offline\\settings.json
- logs, the course cache and temporary files: %LOCALAPPDATA%\\YouDemall Offline

Elsewhere (for development) the XDG folders are used. YOUDEMALL_HOME puts both in one folder, for tests.
"""

import json
import logging
import os
import re
import sys
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from udemy_downloader.constants import LOGGER_NAME
from udemy_downloader.gui import APP_NAME

logger = logging.getLogger(f"{LOGGER_NAME}.gui")

QUALITIES = ("best", "1080", "720", "480")
THEMES = ("system", "light", "dark")
H265_ENCODERS = ("auto", "libx265", "nvenc", "qsv", "amf")
H265_PRESETS = ("ultrafast", "superfast", "veryfast", "faster", "fast", "medium", "slow")
SPEED_LIMITS = ("unlimited", "1M", "2M", "5M", "10M", "20M")
POST_ACTIONS = ("none", "notify", "sleep", "shutdown")
PLAYER_SPEEDS = (0.75, 1.0, 1.25, 1.5, 2.0)
MIN_H265_CRF = 18
MAX_H265_CRF = 35
MAX_PARALLEL = 10
MAX_PARALLEL_LECTURES = 4
_PORTAL_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")


def config_dir() -> Path:
    """Folder for settings.json (roams with the Windows profile)."""
    if home := os.environ.get("YOUDEMALL_HOME"):
        return Path(home)
    if os.name == "nt":
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / APP_NAME
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "youdemall-offline"


def data_dir() -> Path:
    """Folder for logs, the course cache and temporary files (stays on this PC)."""
    if home := os.environ.get("YOUDEMALL_HOME"):
        return Path(home)
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / APP_NAME
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "youdemall-offline"


def _known_folder(guid: str) -> Path | None:
    """A Windows known folder (Videos, Downloads) wherever the user moved it, or None."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes
    from uuid import UUID

    class GUID(ctypes.Structure):
        _fields_ = [("data", ctypes.c_ubyte * 16)]

    folder_id = GUID()
    folder_id.data[:] = UUID(guid).bytes_le
    path = ctypes.c_wchar_p()
    shell32 = ctypes.windll.shell32
    if shell32.SHGetKnownFolderPath(ctypes.byref(folder_id), 0, None, ctypes.byref(path)) != 0:
        return None
    try:
        return Path(path.value)
    finally:
        ctypes.windll.ole32.CoTaskMemFree(ctypes.cast(path, wintypes.LPVOID))


VIDEOS = "18989B1D-99B5-455B-841C-AB7C74E4DDFC"
DOWNLOADS = "374DE290-123F-4565-9164-39C4925E467B"


def default_folder() -> Path:
    """The user's Videos folder, else Downloads, else their home folder."""
    for candidate in (
        _known_folder(VIDEOS),
        Path.home() / "Videos",
        _known_folder(DOWNLOADS),
        Path.home() / "Downloads",
    ):
        if candidate is not None and candidate.is_dir():
            return candidate
    return Path.home()


def system_language() -> str:
    """The two-letter code of Windows' display language (en, de, pt...), for the caption language."""
    if os.name == "nt":
        import ctypes
        import locale

        code = locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage())
        if code:
            return code.split("_")[0]
    for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
        value = os.environ.get(name)
        if value and value not in ("C", "POSIX") and not value.startswith("C."):
            return value.split("_")[0].split(".")[0]
    return "en"


def normalize_portal(value: str | None) -> str:
    """Normalize a Udemy subdomain or host (e.g. 'acme.udemy.com' -> 'acme', empty -> 'www')."""
    raw = (value or "").strip().lower()
    if raw.startswith("https://"):
        raw = raw[8:]
    elif raw.startswith("http://"):
        raw = raw[7:]
    raw = raw.split("/", 1)[0]
    if raw.endswith(".udemy.com"):
        raw = raw[: -len(".udemy.com")]
    return raw or "www"


@dataclass
class Settings:
    # sign in: a browser id from browsers.py, or "file" with cookies_file
    browser: str | None = None
    cookies_file: str | None = None
    portal: str = "www"
    # what to save, and how
    folder: str | None = None  # None: default_folder()
    quality: str = "best"
    caption_language: str | None = None  # None: the system language if the course has it
    save_videos: bool = True
    save_captions: bool = True
    save_files: bool = True
    save_quizzes: bool = False
    h265: bool = False
    h265_encoder: str = "auto"
    h265_crf: int = 28
    h265_preset: str = "medium"
    parallel: int = 4
    parallel_lectures: int = 2
    speed_limit: str = "unlimited"
    post_download_action: str = "notify"
    min_free_mb: int = 500
    numbering: bool = False
    keep_vtt: bool = False
    id_as_course_name: bool = False
    player_speed: float = 1.0
    player_autoplay: bool = True
    extra_library_folders: list[str] = field(default_factory=list)
    theme: str = "system"
    # the welcome screen (prerequisites check) was finished once
    onboarded: bool = False

    def to_json(self) -> dict:
        data = asdict(self)
        data["folder"] = self.folder or str(default_folder())
        return data

    def update(self, changes: dict) -> list[str]:
        """Apply the valid changes, return the names of the ones that weren't."""
        rejected = []
        for name, value in changes.items():
            if name == "portal" and isinstance(value, str):
                value = normalize_portal(value)
            if name == "player_speed" and isinstance(value, (int, float)) and not isinstance(value, bool):
                value = float(value)
            if not _valid(name, value):
                rejected.append(name)
                continue
            setattr(self, name, list(value) if name == "extra_library_folders" else value)
        return rejected


_FIELDS = {field.name: field for field in fields(Settings)}


def _valid(name: str, value) -> bool:
    if name not in _FIELDS:
        return False
    if name == "portal":
        return isinstance(value, str) and bool(_PORTAL_RE.match(value))
    if name == "quality":
        return value in QUALITIES
    if name == "theme":
        return value in THEMES
    if name == "h265_encoder":
        return value in H265_ENCODERS
    if name == "h265_preset":
        return value in H265_PRESETS
    if name == "speed_limit":
        return value in SPEED_LIMITS
    if name == "post_download_action":
        return value in POST_ACTIONS
    if name == "min_free_mb":
        return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 50_000
    if name == "player_speed":
        return isinstance(value, (int, float)) and not isinstance(value, bool) and float(value) in PLAYER_SPEEDS
    if name == "h265_crf":
        return isinstance(value, int) and not isinstance(value, bool) and MIN_H265_CRF <= value <= MAX_H265_CRF
    if name == "parallel":
        return isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= MAX_PARALLEL
    if name == "parallel_lectures":
        return isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= MAX_PARALLEL_LECTURES
    if name == "extra_library_folders":
        return isinstance(value, list) and all(isinstance(item, str) and item.strip() != "" for item in value)
    if name in ("browser", "cookies_file", "folder", "caption_language"):
        return value is None or (isinstance(value, str) and value != "")
    return isinstance(value, bool)


class SettingsStore:
    """settings.json, read once and written whenever something changes."""

    def __init__(self, path: Path | None = None):
        self.path = path or config_dir() / "settings.json"
        self.settings = self._load()

    def _load(self) -> Settings:
        settings = Settings()
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return settings
        except (OSError, ValueError):
            logger.warning("Couldn't read %s, starting with the default settings", self.path, exc_info=True)
            return settings
        if isinstance(data, dict):
            rejected = settings.update(data)
            if rejected:
                logger.info("Ignored these settings: %s", ", ".join(sorted(rejected)))
        return settings

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(asdict(self.settings), indent=2), encoding="utf-8")
        temporary.replace(self.path)

    def update(self, changes: dict) -> list[str]:
        rejected = self.settings.update(changes)
        self.save()
        return rejected

    def reset(self) -> None:
        """Back to the defaults, but stay signed in."""
        self.settings = Settings(
            browser=self.settings.browser,
            cookies_file=self.settings.cookies_file,
            portal=self.settings.portal,
        )
        self.save()


def frozen_resource(*parts: str) -> Path:
    """A file shipped with the app: inside the PyInstaller bundle, or in the repository when run from source."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return base.joinpath(*parts)
