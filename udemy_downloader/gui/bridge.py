"""
The desktop app's bridge: the methods the page calls through pywebview's js_api, and the events pushed back to it.

The contract (method names, arguments, results and events) is documented in docs/gui/bridge.md, and the
frontend's mock bridge (gui/src/bridge/mock.ts) follows it, so keep all three in step.

Every method returns plain data. A step that fails returns {"ok": False, "error": {...}} with an id from the
error catalogue (docs/gui/errors.md) instead of raising, so the page can show the right message. Names starting
with an underscore are hidden from the page (pywebview doesn't expose them).
"""

import base64
import functools
import json
import logging
import os
import platform
import queue
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import zipfile
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from pathvalidate import sanitize_filename

from udemy_downloader.config import DownloadConfig
from udemy_downloader.constants import LOGGER_NAME
from udemy_downloader.control import NO_WINDOW, RunControl
from udemy_downloader.errors import Cancelled
from udemy_downloader.events import Activity, Event, FileProgress, LectureFinished, LectureStarted, RunFinished
from udemy_downloader.gui import APP_NAME
from udemy_downloader.gui.browsers import BY_ID, list_browsers
from udemy_downloader.gui.library import (
    CourseHistoryStore,
    MediaServer,
    NotesStore,
    WatchProgressStore,
    course_id_for,
    parse_transcript_cues,
    scan_library,
    search_library_transcripts,
)
from udemy_downloader.gui.messages import error_for, lecture_reason
from udemy_downloader.gui.notify import perform_power_action, send_notification
from udemy_downloader.gui.settings import SettingsStore, data_dir, normalize_portal, system_language
from udemy_downloader.gui.taskbar import TaskbarProgress
from udemy_downloader.gui.updates import check_for_update, download_and_verify_installer
from udemy_downloader.parser import extract_subtitles
from udemy_downloader.Udemy import Udemy
from udemy_downloader.utils import deEmojify, is_downloaded

logger = logging.getLogger(f"{LOGGER_NAME}.gui")

VERSION = "1.7.0"
# at most this many batches of events a second reach the page
EVENTS_PER_SECOND = 10
LOGS_KEPT = 20
LIVE_LOG_LIMIT = 500


class Ui(Protocol):
    """What the bridge needs from the window (gui/app.py has the real one, the tests a fake)."""

    def send(self, events: list[dict]) -> None: ...
    def choose_folder(self, start: str | None) -> str | None: ...
    def choose_file(self) -> str | None: ...
    def open_path(self, path: str) -> None: ...
    def open_url(self, url: str) -> None: ...
    def copy(self, text: str) -> None: ...


@dataclass(frozen=True)
class Tools:
    """The programs the downloader runs, and the folder with their licences and tools.json."""

    ffmpeg: str = "ffmpeg"
    aria2c: str = "aria2c"
    ytdlp: str = "yt-dlp"
    folder: Path | None = None

    @classmethod
    def in_folder(cls, folder: Path) -> "Tools":
        """The bundled copies, or the ones on PATH for any that aren't there (when run from source)."""
        exe = ".exe" if os.name == "nt" else ""

        def find(name: str) -> str:
            path = folder / f"{name}{exe}"
            return str(path) if path.is_file() else name

        return cls(find("ffmpeg"), find("aria2c"), find("yt-dlp"), folder)

    def about(self) -> list[dict]:
        if self.folder is None:
            return []
        try:
            tools = json.loads((self.folder / "tools.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        licences = sorted((self.folder / "licences").glob("*")) if (self.folder / "licences").is_dir() else []
        for tool in tools:
            tool["licence_files"] = [
                path.name for path in licences if path.name.lower().startswith(tool["name"].lower())
            ]
        return tools


def keep_awake(on: bool) -> None:
    """Stop Windows from going to sleep while this thread downloads ("Your computer will stay awake..."); the
    screen may still turn off. Windows clears it on its own if the thread ends without calling this again."""
    if os.name != "nt":
        return
    import ctypes

    es_continuous, es_system_required = 0x80000000, 0x00000001
    ctypes.windll.kernel32.SetThreadExecutionState(es_continuous | (es_system_required if on else 0))


def check_online(host: str = "www.udemy.com", timeout: float = 3) -> bool:
    try:
        with socket.create_connection((host, 443), timeout=timeout):
            return True
    except OSError:
        return False


class EventPump:
    """Hands events to the page from a thread of its own, in batches, keeping only the latest progress per file."""

    def __init__(self, send: Callable[[list[dict]], None], interval: float = 1 / EVENTS_PER_SECOND):
        self._send = send
        self._interval = interval
        self._queue: queue.Queue = queue.Queue()
        self._thread = threading.Thread(target=self._loop, name="youdemall-events", daemon=True)
        self._thread.start()

    def put(self, event: dict) -> None:
        self._queue.put(event)

    def flush(self) -> None:
        """Wait until everything put so far has been sent."""
        done = threading.Event()
        self._queue.put(done)
        done.wait(5)

    def _loop(self) -> None:
        while True:
            batch: list[dict] = []
            waiting: list[threading.Event] = []
            item = self._queue.get()
            deadline = time.monotonic() + self._interval
            while True:
                if isinstance(item, threading.Event):
                    waiting.append(item)
                else:
                    batch.append(item)
                remaining = deadline - time.monotonic()
                if remaining <= 0 or waiting:
                    break
                try:
                    item = self._queue.get(timeout=remaining)
                except queue.Empty:
                    break
            batch = self._coalesce(batch)
            if batch:
                try:
                    self._send(batch)
                except Exception:
                    logger.exception("Couldn't send events to the page")
            for done in waiting:
                done.set()

    @staticmethod
    def _coalesce(batch: list[dict]) -> list[dict]:
        """Drop progress updates that a later one in the same batch replaces."""
        last = {}
        for position, event in enumerate(batch):
            if event.get("type") == "progress":
                last[(event.get("key"), event.get("label"))] = position
        return [
            event
            for position, event in enumerate(batch)
            if event.get("type") != "progress" or last[(event.get("key"), event.get("label"))] == position
        ]


class _LiveLogHandler(logging.Handler):
    """Captures recent log records in memory and forwards them to the Activity log UI."""

    def __init__(self, on_entry: Callable[[dict], None] | None = None):
        super().__init__(level=logging.INFO)
        self._lock = threading.Lock()
        self._entries: deque[dict] = deque(maxlen=LIVE_LOG_LIMIT)
        self._counter = 0
        self._on_entry = on_entry

    def emit(self, record: logging.LogRecord) -> None:
        try:
            message = record.getMessage()
        except Exception:
            message = str(record.msg)
        with self._lock:
            self._counter += 1
            entry = {
                "id": self._counter,
                "timestamp": time.strftime("%H:%M:%S", time.localtime(record.created)),
                "level": record.levelname,
                "logger": record.name,
                "message": message,
            }
            self._entries.append(entry)
        if self._on_entry is not None:
            try:
                self._on_entry(entry)
            except Exception:
                pass

    def entries(self) -> list[dict]:
        with self._lock:
            return list(self._entries)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()


class GuiLog:
    """The app's log file in the user's app-data folder; "Copy details" points at it."""

    def __init__(self, folder: Path, on_entry: Callable[[dict], None] | None = None):
        self.folder = folder
        self.folder.mkdir(parents=True, exist_ok=True)
        for old in sorted(self.folder.glob("*.log"))[:-LOGS_KEPT]:
            old.unlink(missing_ok=True)
        self.path = self.folder / f"{time.strftime('%Y-%m-%d-%H-%M-%S')}.log"
        self.handler = logging.FileHandler(self.path, encoding="utf8")
        self.handler.setFormatter(
            logging.Formatter("[%(asctime)s] [%(name)s] [%(funcName)s:%(lineno)d] %(levelname)s: %(message)s")
        )
        self.live = _LiveLogHandler(on_entry=on_entry)
        root = logging.getLogger(LOGGER_NAME)
        root.setLevel(logging.INFO)
        root.addHandler(self.handler)
        root.addHandler(self.live)

    def entries(self) -> list[dict]:
        return self.live.entries()

    def clear(self) -> None:
        self.live.clear()

    def close(self) -> None:
        root = logging.getLogger(LOGGER_NAME)
        root.removeHandler(self.handler)
        root.removeHandler(self.live)
        self.handler.close()


@dataclass
class _Run:
    udemy: Udemy
    control: RunControl
    options: dict
    folder: Path
    course_folder: Path
    videos_wanted: bool
    course_id: str = ""
    course_title: str = ""
    lectures: list[dict] = field(default_factory=list)
    thread: threading.Thread | None = None
    current: str | None = None
    file_bytes: dict[str, int] = field(default_factory=dict)
    user_paused: bool = False
    offline_paused: bool = False
    online: bool = True
    finished: threading.Event = field(default_factory=threading.Event)
    failed: list[dict] = field(default_factory=list)
    had_error: bool = False
    summary: dict | None = None


@dataclass
class _QueuedRun:
    course_id: str
    course_title: str
    udemy: Udemy
    options: dict
    folder: Path
    course_folder: Path
    lectures: list[dict]
    videos_wanted: bool


def _chapter_name(title: str | None) -> str:
    """ "03 - Wet on wet" as the parser names the folder, "Wet on wet" for the page."""
    return re.sub(r"^\d+ - ", "", title or "")


def _tool_version(path: str, argument: str) -> str | None:
    """The version a program reports, or None if it can't be found or run."""
    executable = path if Path(path).is_file() else shutil.which(path)
    if not executable:
        return None
    try:
        result = subprocess.run(
            [executable, argument],
            capture_output=True,
            text=True,
            timeout=15,
            creationflags=NO_WINDOW,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    first = ((result.stdout or result.stderr).strip().splitlines() or [""])[0]
    match = re.search(r"(?:version\s+)?(\d[\w.\-]*)", first)
    return match.group(1) if match else (first[:40] or "Found")


def _free_space(folder: str) -> int | None:
    """Free bytes on the drive of the folder, or of its nearest existing parent."""
    path = Path(folder)
    while not path.exists() and path.parent != path:
        path = path.parent
    try:
        return shutil.disk_usage(path).free
    except OSError:
        return None


def lecture_key(chapter_index, lecture_index) -> str:
    return f"{chapter_index}:{lecture_index}"


class Bridge:
    def __init__(
        self,
        ui: Ui,
        *,
        store: SettingsStore | None = None,
        tools: Tools | None = None,
        make_udemy: Callable[..., Udemy] = Udemy,
        online: Callable[[], bool] = check_online,
        update_checker: Callable[[str], dict | None] = check_for_update,
        strict_update_checker: Callable[[str], dict | None] = functools.partial(check_for_update, raise_errors=True),
        log_folder: Path | None = None,
        watch_interval: float = 5.0,
    ):
        self._ui = ui
        self._store = store or SettingsStore()
        self._tools = tools or Tools()
        self._make_udemy = make_udemy
        self._online = online
        self._update_checker = update_checker
        self._strict_update_checker = strict_update_checker
        self._watch_interval = watch_interval
        self._pump = EventPump(self._send)
        self._log = GuiLog(log_folder or data_dir() / "logs", on_entry=self._on_log_entry)
        self._history = CourseHistoryStore()
        self._progress = WatchProgressStore()
        self._notes = NotesStore()
        self._media = MediaServer()
        self._taskbar = TaskbarProgress()
        self._lock = threading.Lock()
        self._load_lock = threading.Lock()
        self._udemy: Udemy | None = None
        self._loaded_udemy: Udemy | None = None
        self._loaded_course: dict | None = None
        self._courses_cache: dict[str, tuple[Udemy, dict]] = {}
        self._enrolled_cache: list[dict] | None = None
        self._auth_browser: str | None = None
        self._auth_cookies_file: str | None = None
        self._auth_portal: str = self._store.settings.portal or "www"
        self._account: str | None = None
        self._run: _Run | None = None
        self._queue: deque[_QueuedRun] = deque()
        self._last_options: dict | None = None
        self._last_udemy: Udemy | None = None
        self._last_course_id: str | None = None
        logger.info("%s %s started", APP_NAME, VERSION)

    def _on_log_entry(self, entry: dict) -> None:
        self._pump.put({"type": "log", "entry": entry})

    # --- start up and settings ---------------------------------------------------------------------------------

    def get_state(self) -> dict:
        return {
            "version": VERSION,
            "settings": self._store.settings.to_json(),
            "browsers": list_browsers(),
            "system_language": system_language(),
            "courses": self._history.list(),
        }

    def list_browsers(self) -> list[dict]:
        return list_browsers()

    def save_settings(self, changes: dict) -> dict:
        rejected = self._store.update(changes if isinstance(changes, dict) else {})
        return {"settings": self._store.settings.to_json(), "rejected": rejected}

    def reset_settings(self) -> dict:
        self._store.reset()
        return {"settings": self._store.settings.to_json(), "rejected": []}

    # --- sign in -----------------------------------------------------------------------------------------------

    def choose_cookies_file(self) -> str | None:
        return self._ui.choose_file()

    def check_sign_in(self, browser: str, cookies_file: str | None = None, portal: str | None = None) -> dict:
        if browser != "file" and browser not in BY_ID:
            return self._fail(ValueError(f"unknown browser {browser!r}"))
        if browser == "file" and not cookies_file:
            return {
                "ok": False,
                "error": {"id": "cookies_file_unreadable", "params": {}, "details": "no file chosen"},
            }
        active_portal = normalize_portal(portal) if portal is not None else (self._store.settings.portal or "www")
        try:
            udemy = self._new_udemy(browser, cookies_file)
            udemy.visit(active_portal)
            udemy.update_auth()
            name = udemy.check_sign_in(active_portal)
        except Exception as error:
            return self._fail(error, browser=browser)
        with self._lock:
            self._udemy, self._account = udemy, name
            self._auth_browser = browser
            self._auth_cookies_file = cookies_file if browser == "file" else None
            self._auth_portal = active_portal
            self._enrolled_cache = None
        self._store.update(
            {
                "browser": browser,
                "cookies_file": cookies_file if browser == "file" else None,
                "portal": active_portal,
            }
        )
        logger.info("Signed in with %s (portal: %s)", browser, active_portal)
        return {"ok": True, "name": name}

    def sign_out(self) -> dict:
        """Forget the sign in: the session and its cookies in memory, the app's own cookies.txt copy, and the
        browser or cookies file remembered in settings. The browser itself is never touched. Refused while a
        download runs or waits, since those use the session."""
        with self._lock:
            if self._downloading() or self._queue:
                return {
                    "ok": False,
                    "error": {"id": "sign_out_busy", "params": {}, "details": "a download is running or queued"},
                }
            sessions = [self._udemy, self._loaded_udemy, self._last_udemy]
            sessions += [udemy for udemy, _course in self._courses_cache.values()]
            self._udemy = self._loaded_udemy = self._last_udemy = None
            self._account = None
            self._auth_browser = None
            self._auth_cookies_file = None
            self._loaded_course = None
            self._courses_cache.clear()
            self._enrolled_cache = None
        for udemy in sessions:
            if udemy is None:
                continue
            udemy.cj = None
            try:
                udemy.session._session.cookies.clear()
            except Exception:  # noqa: BLE001 - a session without a cookie jar has nothing to clear
                pass
        cookies_copy = data_dir() / "cookies.txt"
        try:
            cookies_copy.unlink(missing_ok=True)
        except OSError:
            logger.warning("Couldn't delete %s", cookies_copy, exc_info=True)
        self._store.update({"browser": None, "cookies_file": None})
        logger.info("Signed out: the saved sign in was cleared")
        return {"ok": True, "settings": self._store.settings.to_json()}

    def list_enrolled_courses(self, refresh: bool = False) -> dict:
        """Fetch all enrolled, subscription, collection, and archived Udemy courses for the signed-in account."""
        with self._lock:
            if not refresh and self._enrolled_cache is not None:
                return {"ok": True, "courses": list(self._enrolled_cache)}
            udemy = self._udemy
            browser = self._auth_browser
            cookies_file = self._auth_cookies_file
            portal = self._auth_portal or self._store.settings.portal or "www"
        if udemy is None:
            return {
                "ok": False,
                "error": {"id": "signed_out", "params": {"browser": "your browser"}, "details": ""},
            }
        try:
            client = udemy
            if browser:
                client = self._new_udemy(browser, cookies_file)
                client.visit(portal)
                client.update_auth()
            items = client.api.list_enrolled_courses(portal)
        except Exception as error:
            return self._fail(error, browser=browser, signed_in=True)
        with self._lock:
            self._enrolled_cache = list(items)
        logger.info("Found %d enrolled course(s) on %s.udemy.com", len(items), portal)
        return {"ok": True, "courses": items}

    def _new_udemy(self, browser: str, cookies_file: str | None) -> Udemy:
        config = DownloadConfig(
            course_url="",
            browser=browser,
            base_dir=data_dir(),
            ffmpeg_path=self._tools.ffmpeg,
            aria2c_path=self._tools.aria2c,
            ytdlp_path=self._tools.ytdlp,
            skip_protected=True,
            assume_yes=True,
        )
        udemy = self._make_udemy(config, confirm=lambda question: True, configure_logging=False)
        if browser == "file":
            udemy.cookies_path = Path(cookies_file)
        udemy.log_file_path = self._log.path
        return udemy

    # --- course ------------------------------------------------------------------------------------------------

    def load_course(self, url: str) -> dict:
        with self._load_lock:
            if self._udemy is None:
                return {
                    "ok": False,
                    "error": {"id": "signed_out", "params": {"browser": "your browser"}, "details": ""},
                }
            # Use a fresh Udemy instance if a download is running or self._udemy is already cached for another course.
            with self._lock:
                udemy_in_use = self._downloading() or any(u is self._udemy for u, _ in self._courses_cache.values())
                portal = self._auth_portal or self._store.settings.portal or "www"
            if udemy_in_use and self._auth_browser:
                try:
                    udemy = self._new_udemy(self._auth_browser, self._auth_cookies_file)
                    udemy.visit(portal)
                    udemy.update_auth()
                except Exception as error:
                    return self._fail(error, browser=self._auth_browser, signed_in=True)
            else:
                udemy = self._udemy
            try:
                udemy.config.course_url = (url or "").strip()
                udemy.config.use_continuous_lecture_numbers = self._store.settings.numbering
                udemy.config.id_as_course_name = self._store.settings.id_as_course_name
                udemy.visit()
                udemy.get_course_info()
                udemy.get_course_content()
                udemy.parse_course()
            except Exception as error:
                return self._fail(error, browser=udemy.config.browser, signed_in=True)
            course_data = self._course_json(udemy)
            course_id = course_data["id"]
            with self._lock:
                self._loaded_udemy = udemy
                self._loaded_course = course_data
                self._courses_cache[course_id] = (udemy, course_data)
            existing = self._history.get(course_id)
            keep_status = existing and existing.get("status") in ("downloading", "queued")
            self._history.upsert(
                {
                    "id": course_id,
                    "url": course_data["url"],
                    "title": course_data["title"],
                    "image": course_data["image"] or (existing.get("image") if existing else None),
                    "folder": existing.get("folder", "") if existing else "",
                    "status": existing["status"] if keep_status else "ready",
                    "total_lectures": course_data["lecture_count"],
                    "downloaded": existing.get("downloaded", 0) if existing else 0,
                    "already_present": existing.get("already_present", 0) if existing else 0,
                    "protected": course_data["protected_count"],
                    "failed": existing.get("failed", 0) if existing else 0,
                    "run_bytes": existing.get("run_bytes", 0) if existing else 0,
                }
            )
            self._pump.put({"type": "courses_updated", "courses": self._history.list()})
            return {"ok": True, "course": course_data}

    def get_course_details(self, course_id: str) -> dict:
        """Return cached chapter/lecture details for a saved course, or re-load its URL if needed."""
        with self._lock:
            cached = self._courses_cache.get(course_id)
            if cached is not None:
                udemy, course_data = cached
                self._loaded_udemy = udemy
                self._loaded_course = course_data
                return {"ok": True, "course": course_data}
        entry = self._history.get(course_id)
        if not entry or not entry.get("url"):
            return {"ok": False, "error": {"id": "unexpected", "params": {}, "details": "course not found"}}
        return self.load_course(entry["url"])

    def check_course_updates(self, course_id: str) -> dict:
        """Reload a saved course's curriculum and report how many unprotected lectures aren't yet saved on disk."""
        entry = self._history.get(course_id)
        if not entry or not entry.get("url"):
            return {"ok": False, "error": {"id": "unexpected", "params": {}, "details": "course not found"}}
        reloaded = self.load_course(entry["url"])
        if not reloaded.get("ok"):
            return reloaded
        with self._lock:
            cached = self._courses_cache.get(reloaded["course"]["id"])
        if cached is None:
            return {"ok": False, "error": {"id": "unexpected", "params": {}, "details": "course cache missing"}}
        udemy, course_data = cached
        folder_str = entry.get("folder") or ""
        course_dir = (
            Path(folder_str)
            if folder_str
            else Path(self._store.settings.to_json()["folder"]) / udemy.course_dir().name
        )
        new_keys: list[str] = []
        for chapter in udemy.parsed_data.get("chapters") or []:
            chapter_dir = course_dir / str(chapter.get("chapter_title") or "")
            for lecture in chapter.get("lectures") or []:
                clazz = lecture.get("_class")
                if clazz in ("quiz", "practice", "role-play") and not self._store.settings.save_quizzes:
                    continue
                asset = ((lecture.get("data") or {}).get("asset")) or {}
                is_protected = asset.get("stream_urls") is None and bool(asset.get("media_sources"))
                if is_protected:
                    continue
                title = lecture.get("lecture_title") or ""
                key = lecture_key(chapter.get("chapter_index"), lecture.get("index"))
                if clazz in ("quiz", "practice", "role-play"):
                    exists = (chapter_dir / sanitize_filename(f"{title}.html")).is_file()
                else:
                    asset_type = (asset.get("asset_type") or asset.get("assetType") or "").lower()
                    if asset_type == "article":
                        exists = (chapter_dir / sanitize_filename(f"{title}.html")).is_file()
                    else:
                        video_name = deEmojify(sanitize_filename(f"{title}.mp4"))
                        exists = is_downloaded(chapter_dir / video_name)
                if not exists:
                    new_keys.append(key)
        return {
            "ok": True,
            "course_id": reloaded["course"]["id"],
            "new_count": len(new_keys),
            "new_keys": new_keys,
            "total_lectures": course_data["lecture_count"],
        }

    def _course_json(self, udemy: Udemy) -> dict:
        chapters, languages, protected, total_duration = [], {}, 0, 0
        for chapter in udemy.parsed_data.get("chapters") or []:
            lectures = []
            for lecture in chapter.get("lectures") or []:
                asset = ((lecture.get("data") or {}).get("asset")) or {}
                # parse_lecture's test: media_sources without stream_urls is the DRM protected kind
                is_protected = asset.get("stream_urls") is None and bool(asset.get("media_sources"))
                protected += is_protected
                duration = int(asset.get("time_estimation") or 0)
                if not is_protected and duration > 0:
                    total_duration += duration
                for track in extract_subtitles(asset.get("captions"), logger=logger):
                    languages.setdefault(track["language"], _caption_label(asset.get("captions"), track["language"]))
                lectures.append(
                    {
                        "key": lecture_key(chapter.get("chapter_index"), lecture.get("index")),
                        "title": lecture.get("lecture_title"),
                        "kind": lecture.get("_class"),
                        "protected": is_protected,
                        "duration": duration,
                    }
                )
            chapters.append(
                {
                    "index": chapter.get("chapter_index"),
                    "title": _chapter_name(chapter.get("chapter_title")),
                    "lectures": lectures,
                }
            )
        codes = sorted(languages)
        wanted = self._store.settings.caption_language or system_language()
        default = next((code for code in codes if code.split("_")[0] == wanted.split("_")[0]), None)
        default = default or next((code for code in codes if code.startswith("en")), codes[0] if codes else None)
        return {
            "id": course_id_for(url=udemy.config.course_url, title=udemy.course_title),
            "title": udemy.course_title,
            "url": udemy.config.course_url,
            "image": self._fetch_course_image(udemy),
            "chapters": chapters,
            "lecture_count": sum(len(chapter["lectures"]) for chapter in chapters),
            "protected_count": protected,
            "total_duration_seconds": total_duration,
            "caption_languages": [{"code": code, "label": languages[code]} for code in codes],
            "default_caption_language": default,
        }

    @staticmethod
    def _fetch_course_image(udemy: Udemy) -> str | None:
        """Fetch the course cover image as a data URI so the page displays it under its strict img-src CSP."""
        image_url = getattr(udemy, "course_image", None)
        if not isinstance(image_url, str) or not image_url.startswith("https://"):
            return None
        try:
            response = udemy.session._get(image_url)
            if not getattr(response, "ok", False):
                return None
            content = getattr(response, "content", b"")
            if not content or len(content) > 1_500_000:
                return None
            headers = getattr(response, "headers", None) or {}
            content_type = ""
            for key, value in headers.items():
                if str(key).lower() == "content-type":
                    content_type = str(value).split(";", 1)[0].strip().lower()
                    break
            if content_type and not content_type.startswith("image/"):
                return None
            mime = content_type if content_type.startswith("image/") else "image/jpeg"
            return f"data:{mime};base64,{base64.b64encode(content).decode('ascii')}"
        except Exception as error:  # noqa: BLE001 - thumbnail is decorative; never fail load_course
            logger.debug("Couldn't fetch course image %s: %s", image_url, error)
            return None

    # --- folders -----------------------------------------------------------------------------------------------

    def choose_folder(self) -> dict | None:
        folder = self._ui.choose_folder(self._store.settings.to_json()["folder"])
        if not folder:
            return None
        return {"folder": folder, "free": self.free_space(folder)["free"]}

    def free_space(self, folder: str) -> dict:
        return {"free": _free_space(folder)}

    def open_folder(self, path: str | None = None) -> None:
        target = path or (str(self._run.course_folder) if self._run else self._store.settings.to_json()["folder"])
        self._ui.open_path(target)

    # --- download & queue --------------------------------------------------------------------------------------

    def start_download(self, options: dict) -> dict:
        options = dict(options or {})
        requested_id = options.get("course_id")
        udemy: Udemy | None = None
        loaded_course: dict | None = None
        if requested_id:
            with self._lock:
                cached = self._courses_cache.get(str(requested_id))
                if cached is not None:
                    udemy, loaded_course = cached
            if udemy is None:
                entry = self._history.get(str(requested_id))
                if entry and entry.get("url"):
                    reloaded = self.load_course(entry["url"])
                    if not reloaded.get("ok"):
                        return reloaded
                    with self._lock:
                        cached = self._courses_cache.get(str(requested_id))
                        if cached is not None:
                            udemy, loaded_course = cached
        if udemy is None:
            with self._lock:
                udemy = self._loaded_udemy or self._udemy
                loaded_course = self._loaded_course
        if udemy is None or not udemy.parsed_data:
            return {"ok": False, "error": {"id": "unexpected", "params": {}, "details": "no course loaded"}}
        raw_lectures = options.get("lectures")
        lecture_filter = {str(key) for key in raw_lectures} if raw_lectures is not None else None
        raw_chapters = options.get("chapters")
        if raw_chapters is None and lecture_filter is None:
            # 1-click Download from a saved dashboard card defaults to all chapters.
            chapters = {int(ch.get("chapter_index")) for ch in udemy.parsed_data.get("chapters") or []}
        else:
            chapters = {int(index) for index in raw_chapters or []}
        if lecture_filter is not None:
            if not lecture_filter:
                return {"ok": False, "error": {"id": "nothing_selected", "params": {}, "details": ""}}
            if not chapters:
                chapters = {int(key.split(":", 1)[0]) for key in lecture_filter if ":" in key}
        if not chapters:
            return {"ok": False, "error": {"id": "nothing_selected", "params": {}, "details": ""}}
        folder = Path(options.get("folder") or self._store.settings.to_json()["folder"])
        try:
            folder.mkdir(parents=True, exist_ok=True)
            probe = folder / f".youdemall-{os.getpid()}.tmp"
            probe.write_bytes(b"")
            probe.unlink()
        except OSError as error:
            if not isinstance(error, PermissionError) and error.errno != 28:  # ENOSPC
                error = PermissionError(str(error))
            return self._fail(error, folder=folder)

        remembered = {name: options[name] for name in self._REMEMBERED if name in options}
        remembered["folder"] = str(folder)
        self._store.update(remembered)
        settings = self._store.settings

        config = udemy.config
        config.skip_lectures = not settings.save_videos
        config.download_captions = settings.save_captions
        config.lang = options.get("caption_language") or settings.caption_language
        config.download_assets = settings.save_files
        config.download_quizzes = settings.save_quizzes
        config.quality = None if settings.quality == "best" else int(settings.quality)
        config.use_h265 = settings.h265
        config.h265_encoder = settings.h265_encoder if settings.h265 else "libx265"
        config.h265_crf = settings.h265_crf
        config.h265_preset = settings.h265_preset
        config.concurrent_downloads = settings.parallel
        config.parallel_lectures = settings.parallel_lectures
        config.max_download_rate = None if settings.speed_limit == "unlimited" else settings.speed_limit
        config.use_continuous_lecture_numbers = settings.numbering
        config.keep_vtt = settings.keep_vtt
        config.id_as_course_name = settings.id_as_course_name
        udemy.refresh_from_config()
        udemy.download_dir = folder
        udemy.parse_course()
        udemy.chapter_filter = chapters
        udemy.lecture_filter = lecture_filter

        lectures = self._plan(udemy, chapters, settings.save_quizzes, lecture_filter)
        course_folder = udemy.course_dir()
        course_title = udemy.course_title or course_folder.name
        course_id = course_id_for(url=udemy.config.course_url, folder=course_folder, title=course_title)
        image = (
            loaded_course.get("image")
            if loaded_course and loaded_course.get("url") == udemy.config.course_url
            else None
        )

        with self._lock:
            is_busy = self._downloading()
            self._last_options = options
            self._last_udemy = udemy
            self._last_course_id = course_id
            # Detach loaded_udemy once claimed by a run/queue so future loads won't overwrite it.
            if self._loaded_udemy is udemy:
                self._loaded_udemy = None

            status = "queued" if is_busy else "downloading"
            self._history.upsert(
                {
                    "id": course_id,
                    "url": udemy.config.course_url,
                    "title": course_title,
                    "image": image,
                    "folder": str(course_folder),
                    "status": status,
                    "total_lectures": len(lectures),
                    "downloaded": 0,
                    "already_present": 0,
                    "protected": 0,
                    "failed": 0,
                    "run_bytes": 0,
                    "last_options": options,
                }
            )
            self._pump.put({"type": "courses_updated", "courses": self._history.list()})

            if is_busy:
                self._queue.append(
                    _QueuedRun(
                        course_id=course_id,
                        course_title=course_title,
                        udemy=udemy,
                        options=options,
                        folder=folder,
                        course_folder=course_folder,
                        lectures=lectures,
                        videos_wanted=settings.save_videos,
                    )
                )
                logger.info("Queued download: %s (%d lectures)", course_title, len(lectures))
                return {
                    "ok": True,
                    "queued": True,
                    "course_id": course_id,
                    "lectures": lectures,
                    "folder": str(course_folder),
                }

            self._launch_run_locked(
                course_id=course_id,
                course_title=course_title,
                udemy=udemy,
                options=options,
                folder=folder,
                course_folder=course_folder,
                lectures=lectures,
                videos_wanted=settings.save_videos,
            )
        return {
            "ok": True,
            "queued": False,
            "course_id": course_id,
            "lectures": lectures,
            "folder": str(course_folder),
        }

    def _launch_run_locked(
        self,
        *,
        course_id: str,
        course_title: str,
        udemy: Udemy,
        options: dict,
        folder: Path,
        course_folder: Path,
        lectures: list[dict],
        videos_wanted: bool,
    ) -> _Run:
        control = RunControl()
        run = _Run(
            udemy=udemy,
            control=control,
            options=options,
            folder=folder,
            course_folder=course_folder,
            videos_wanted=videos_wanted,
            course_id=course_id,
            course_title=course_title,
            lectures=lectures,
        )
        control.on_event = lambda event: self._on_event(run, event)
        udemy.control = control
        self._run = run
        self._taskbar.set_progress(0, max(1, len(lectures)), state="normal")
        run.thread = threading.Thread(target=self._work, args=(run,), name="youdemall-download", daemon=True)
        run.thread.start()
        threading.Thread(target=self._watch_connection, args=(run,), name="youdemall-online", daemon=True).start()
        logger.info("Download started: %d lectures into %s", len(lectures), run.course_folder)
        return run

    _REMEMBERED = (
        "quality",
        "caption_language",
        "save_videos",
        "save_captions",
        "save_files",
        "save_quizzes",
        "h265",
        "h265_encoder",
        "h265_crf",
        "h265_preset",
        "parallel",
        "parallel_lectures",
        "speed_limit",
        "numbering",
        "keep_vtt",
        "id_as_course_name",
    )

    @staticmethod
    def _plan(
        udemy: Udemy,
        chapters: set[int],
        quizzes: bool,
        lecture_filter: set[str] | None = None,
    ) -> list[dict]:
        """The lectures the run will go through, in order (the same filters as Udemy._process_chapters)."""
        plan = []
        for chapter in udemy.parsed_data.get("chapters") or []:
            if int(chapter.get("chapter_index")) not in chapters:
                continue
            for lecture in chapter.get("lectures") or []:
                if lecture.get("_class") in ("quiz", "practice", "role-play") and not quizzes:
                    continue
                key = lecture_key(chapter.get("chapter_index"), lecture.get("index"))
                if lecture_filter is not None and key not in lecture_filter:
                    continue
                asset = ((lecture.get("data") or {}).get("asset")) or {}
                plan.append(
                    {
                        "key": key,
                        "chapter": _chapter_name(chapter.get("chapter_title")),
                        "chapter_index": chapter.get("chapter_index"),
                        "title": lecture.get("lecture_title"),
                        "protected": asset.get("stream_urls") is None and bool(asset.get("media_sources")),
                    }
                )
        return plan

    def retry_failed(self) -> dict:
        """Run the same download again: everything already saved is skipped, so only what failed is tried."""
        with self._lock:
            options = self._last_options
            if self._loaded_udemy is None and self._last_udemy is not None:
                self._loaded_udemy = self._last_udemy
        if options is None:
            return {"ok": False, "error": {"id": "unexpected", "params": {}, "details": "nothing to retry"}}
        return self.start_download(options)

    def pause(self) -> None:
        if run := self._run:
            run.user_paused = True
            run.control.pause()
            self._taskbar.set_progress(len(run.file_bytes), max(1, len(run.lectures)), state="paused")
            self._pump.put({"type": "paused", "paused": True})

    def resume(self) -> None:
        if run := self._run:
            run.user_paused = False
            if not run.offline_paused:
                run.control.resume()
            self._taskbar.set_progress(len(run.file_bytes), max(1, len(run.lectures)), state="normal")
            self._pump.put({"type": "paused", "paused": False})

    def cancel(self) -> None:
        with self._lock:
            run = self._run
        if run:
            run.control.cancel()

    def cancel_all(self) -> dict:
        """Cancel the active download and return any queued courses to ready state."""
        cleared_ids: list[str] = []
        with self._lock:
            while self._queue:
                cleared_ids.append(self._queue.popleft().course_id)
            run = self._run
        for cid in cleared_ids:
            self._history.update(cid, status="ready")
        courses = self._history.list()
        if cleared_ids:
            self._pump.put({"type": "courses_updated", "courses": courses})
        if run:
            run.control.cancel()
        return {"ok": True, "courses": courses}

    def move_queued(self, course_id: str, direction: str) -> dict:
        """Move a queued course up or down in the pending download queue."""
        with self._lock:
            items = list(self._queue)
            idx = next((i for i, item in enumerate(items) if item.course_id == course_id), -1)
            if idx != -1:
                if direction == "up" and idx > 0:
                    items[idx - 1], items[idx] = items[idx], items[idx - 1]
                elif direction == "down" and idx < len(items) - 1:
                    items[idx], items[idx + 1] = items[idx + 1], items[idx]
                self._queue = deque(items)
            order = [item.course_id for item in self._queue]
        return {"ok": True, "queue": order}

    def is_downloading(self) -> bool:
        return self._downloading()

    def _downloading(self) -> bool:
        run = self._run
        return run is not None and not run.finished.is_set()

    def _work(self, run: _Run) -> None:
        keep_awake(True)
        try:
            run.udemy.process_parsed_content()
        except Cancelled:
            pass  # RunFinished(cancelled=True) was already sent
        except Exception as error:
            run.had_error = True
            logger.exception("The download stopped")
            failure = error_for(error, browser=run.udemy.config.browser, signed_in=True, folder=run.folder)
            if failure["id"] in ("blocked", "unexpected") and not self._online():
                failure = {**failure, "id": "offline", "params": {}}
            self._pump.put({"type": "run_error", "error": failure})
        finally:
            keep_awake(False)
            run.finished.set()
            summary = run.summary or {}
            if run.had_error:
                status = "failed"
            elif summary.get("cancelled"):
                status = "stopped"
            elif summary.get("failed"):
                status = "failed"
            else:
                status = "finished"
            if run.course_id:
                self._history.update(
                    run.course_id,
                    status=status,
                    downloaded=summary.get("downloaded", 0),
                    already_present=summary.get("already_present", 0),
                    protected=summary.get("protected", 0),
                    failed=len(summary.get("failed", [])),
                    run_bytes=summary.get("run_bytes", sum(run.file_bytes.values())),
                )
            next_item: _QueuedRun | None = None
            with self._lock:
                if self._queue:
                    next_item = self._queue.popleft()
                    self._history.update(next_item.course_id, status="downloading")
                    self._launch_run_locked(
                        course_id=next_item.course_id,
                        course_title=next_item.course_title,
                        udemy=next_item.udemy,
                        options=next_item.options,
                        folder=next_item.folder,
                        course_folder=next_item.course_folder,
                        lectures=next_item.lectures,
                        videos_wanted=next_item.videos_wanted,
                    )
            self._pump.put({"type": "courses_updated", "courses": self._history.list()})
            if next_item is not None:
                self._pump.put(
                    {
                        "type": "queue_started",
                        "course_id": next_item.course_id,
                        "title": next_item.course_title,
                        "lectures": next_item.lectures,
                        "folder": str(next_item.course_folder),
                    }
                )
            elif not summary.get("cancelled") and not run.had_error:
                post_action = self._store.settings.post_download_action
                if post_action == "notify":
                    send_notification(APP_NAME, f"Finished saving {run.course_title or 'your course'}.")
                elif post_action in ("sleep", "shutdown"):
                    send_notification(APP_NAME, f"Downloads finished. Preparing to {post_action}...")
                    self._pump.put({"type": "post_action", "action": post_action})
            self._pump.flush()

    def _watch_connection(self, run: _Run) -> None:
        """While offline or critically low on disk space, hold the run before its next file."""
        disk_warned = False
        while not run.finished.wait(self._watch_interval):
            # Disk safety floor guard
            min_mb = int(self._store.settings.min_free_mb or 0)
            if min_mb > 0 and not disk_warned and not run.user_paused:
                free = self.free_space(str(run.folder)).get("free")
                if free is not None and free < min_mb * 1024 * 1024:
                    disk_warned = True
                    run.user_paused = True
                    run.control.pause()
                    logger.warning("Low disk space (%d MB free), pausing download", free // (1024 * 1024))
                    self._pump.put({"type": "paused", "paused": True})
                    self._pump.put(
                        {
                            "type": "activity",
                            "key": run.current,
                            "step": "warning",
                            "message": f"Paused automatically: less than {min_mb} MB free on this drive.",
                            "level": "error",
                        }
                    )

            online = self._online()
            if online == run.online:
                continue
            run.online = online
            self._pump.put({"type": "connection", "online": online})
            if not online:
                run.offline_paused = True
                run.control.pause()
                logger.info("No internet connection, holding the download")
            else:
                run.offline_paused = False
                if not run.user_paused:
                    run.control.resume()
                logger.info("Back online, continuing")

    def _on_event(self, run: _Run, event: Event) -> None:
        if isinstance(event, LectureStarted):
            key = lecture_key(event.chapter_index, event.lecture_index)
            run.current = key
            self._pump.put({"type": "lecture_started", "key": key, "title": event.lecture_title})
        elif isinstance(event, FileProgress):
            key = event.lecture_key or run.current
            with self._lock:
                if event.downloaded_bytes is not None:
                    run.file_bytes[f"{key}:{event.label}"] = event.downloaded_bytes
                total_bytes = sum(run.file_bytes.values())
            self._pump.put(
                {
                    "type": "progress",
                    "key": key,
                    "label": event.label,
                    "percent": event.percent,
                    "downloaded_bytes": event.downloaded_bytes,
                    "total_bytes": event.total_bytes,
                    "speed": event.speed,
                    "eta": event.eta,
                    "run_bytes": total_bytes,
                }
            )
        elif isinstance(event, Activity):
            key = event.lecture_key or run.current
            self._pump.put(
                {
                    "type": "activity",
                    "key": key,
                    "step": event.step,
                    "message": event.message,
                    "level": event.level,
                }
            )
        elif isinstance(event, LectureFinished):
            key = event.lecture_key or run.current
            reason = lecture_reason(event.result, event.problems, videos_wanted=run.videos_wanted)
            if event.result == "failed":
                with self._lock:
                    run.failed.append({"key": key, "title": event.lecture_title, "reason": reason})
            self._taskbar.set_progress(
                min(len(run.lectures), len(run.file_bytes) + 1),
                max(1, len(run.lectures)),
                state="paused" if run.user_paused else "normal",
            )
            self._pump.put({"type": "lecture_finished", "key": key, "result": event.result, "reason": reason})
        elif isinstance(event, RunFinished):
            with self._lock:
                failed = list(run.failed)
                total_bytes = sum(run.file_bytes.values())
            summary = {
                "downloaded": event.downloaded,
                "already_present": event.already_present,
                "protected": len(event.skipped_protected),
                "failed": failed,
                "cancelled": event.cancelled,
                "folder": str(run.course_folder),
                "run_bytes": total_bytes,
            }
            run.summary = summary
            self._taskbar.clear()
            self._pump.put({"type": "run_finished", "course_id": run.course_id, **summary})

    # --- courses, library, player & logs -----------------------------------------------------------------------

    def get_courses(self) -> list[dict]:
        return self._history.list()

    def remove_course(self, course_id: str) -> dict:
        with self._lock:
            self._queue = deque(item for item in self._queue if item.course_id != course_id)
        self._history.remove(course_id)
        courses = self._history.list()
        self._pump.put({"type": "courses_updated", "courses": courses})
        return {"ok": True, "courses": courses}

    def clear_history(self) -> dict:
        keep_ids = set()
        with self._lock:
            if self._downloading() and self._run:
                keep_ids.add(self._run.course_id)
            for item in self._queue:
                keep_ids.add(item.course_id)
        for entry in self._history.list():
            if entry["id"] not in keep_ids and entry.get("status") not in ("downloading", "queued", "ready"):
                self._history.remove(entry["id"])
        courses = self._history.list()
        self._pump.put({"type": "courses_updated", "courses": courses})
        return {"ok": True, "courses": courses}

    def _allowed_media_roots(self) -> list[Path]:
        settings_json = self._store.settings.to_json()
        roots: list[Path] = [Path(settings_json["folder"])]
        for extra in settings_json.get("extra_library_folders") or []:
            if extra:
                roots.append(Path(extra))
        for entry in self._history.list():
            folder = entry.get("folder")
            if folder:
                roots.append(Path(folder))
        return roots

    def get_library(self) -> list[dict]:
        roots = self._allowed_media_roots()
        self._media.set_roots(roots)
        return scan_library(roots, self._history.list(), self._progress.all())

    def save_watch_progress(
        self,
        course_id: str,
        lecture_id: str,
        position: float,
        duration: float,
        watched: bool | None = None,
    ) -> dict:
        progress = self._progress.save_progress(course_id, lecture_id, position, duration, watched=watched)
        return {"ok": True, "progress": progress}

    def get_media_url(self, path: str) -> dict:
        roots = self._allowed_media_roots()
        self._media.set_roots(roots)
        target = Path(path)
        if not self._media._is_allowed(target):
            return {"ok": False, "error": {"id": "unexpected", "params": {}, "details": "file not in library"}}
        return {"ok": True, "url": self._media.url_for(target)}

    def open_file(self, path: str) -> dict:
        """Open a downloaded video, article, or resource file with the OS default application."""
        roots = self._allowed_media_roots()
        self._media.set_roots(roots)
        target = Path(path)
        if not self._media._is_allowed(target):
            return {"ok": False, "error": {"id": "unexpected", "params": {}, "details": "file not in library"}}
        self._ui.open_path(str(target))
        return {"ok": True}

    def get_transcript(self, path: str) -> dict:
        """Parse a downloaded .vtt or .srt caption file into timestamped cues."""
        roots = self._allowed_media_roots()
        self._media.set_roots(roots)
        target = Path(path)
        if not self._media._is_allowed(target):
            return {"ok": False, "error": {"id": "unexpected", "params": {}, "details": "file not in library"}}
        return {"ok": True, "cues": parse_transcript_cues(target)}

    def search_transcripts(self, query: str) -> list[dict]:
        """Full-text search across lecture titles and caption transcripts in the offline library."""
        return search_library_transcripts(self.get_library(), query)

    def get_notes(self, course_id: str) -> dict[str, list[dict]]:
        return self._notes.get_course_notes(course_id)

    def add_note(self, course_id: str, lecture_id: str, timestamp: float, text: str) -> dict:
        if not (text or "").strip():
            return {"ok": False, "error": {"id": "unexpected", "params": {}, "details": "empty note"}}
        note = self._notes.add_note(course_id, lecture_id, timestamp, text)
        return {"ok": True, "note": note, "notes": self._notes.get_course_notes(course_id)}

    def delete_note(self, course_id: str, lecture_id: str, note_id: str) -> dict:
        self._notes.delete_note(course_id, lecture_id, note_id)
        return {"ok": True, "notes": self._notes.get_course_notes(course_id)}

    def export_notes(self, course_id: str, course_title: str = "") -> dict:
        title = course_title or (self._history.get(course_id) or {}).get("title") or course_id
        markdown = self._notes.export_markdown(course_id, title)
        self._ui.copy(markdown)
        return {"ok": True, "markdown": markdown}

    def delete_course_files(self, course_id: str) -> dict:
        """Safely delete a downloaded course folder from disk (must be a child folder inside an allowed root)."""
        library = self.get_library()
        course = next((item for item in library if item["id"] == course_id), None)
        if course is None:
            return {
                "ok": False,
                "error": {"id": "unexpected", "params": {}, "details": "course not found in library"},
            }
        target = Path(course["folder"]).resolve()
        # Only allow deleting a folder that is strictly inside a configured download/library root (never a root itself).
        settings_json = self._store.settings.to_json()
        scan_roots = [Path(settings_json["folder"]).resolve()]
        for extra in settings_json.get("extra_library_folders") or []:
            try:
                scan_roots.append(Path(extra).resolve())
            except OSError:
                continue
        allowed = any(target != root and root in target.parents for root in scan_roots)
        if not allowed:
            return {
                "ok": False,
                "error": {"id": "folder_not_writable", "params": {"folder": str(target)}, "details": "outside root"},
            }
        try:
            shutil.rmtree(target)
        except OSError as error:
            return self._fail(error, folder=target)
        self._history.update(course_id, status="ready", downloaded=0, already_present=0, run_bytes=0, folder="")
        courses = self._history.list()
        self._pump.put({"type": "courses_updated", "courses": courses})
        return {"ok": True, "library": self.get_library(), "courses": courses}

    def add_library_folder(self) -> dict | None:
        folder = self._ui.choose_folder(self._store.settings.to_json()["folder"])
        if not folder:
            return None
        current = list(self._store.settings.extra_library_folders)
        if folder not in current and folder != self._store.settings.to_json()["folder"]:
            current.append(folder)
            self._store.update({"extra_library_folders": current})
        return {"settings": self._store.settings.to_json(), "library": self.get_library()}

    def remove_library_folder(self, folder: str) -> dict:
        current = [f for f in self._store.settings.extra_library_folders if f != folder]
        self._store.update({"extra_library_folders": current})
        return {"settings": self._store.settings.to_json(), "library": self.get_library()}

    def export_backup(self) -> dict:
        """Create a portable backup ZIP of settings, course history, watch progress, and study notes."""
        backup_dir = data_dir() / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        archive = backup_dir / f"youdemall-backup-{time.strftime('%Y-%m-%d-%H%M%S')}.zip"
        candidates = [
            ("settings.json", self._store.path),
            ("courses.json", self._history.path),
            ("watch_progress.json", self._progress.path),
            ("notes.json", self._notes.path),
        ]
        try:
            with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for arcname, src in candidates:
                    if src.is_file():
                        zf.write(src, arcname=arcname)
        except OSError as error:
            return self._fail(error, folder=backup_dir)
        self._ui.open_path(str(backup_dir))
        logger.info("Exported backup to %s", archive)
        return {"ok": True, "path": str(archive)}

    def get_logs(self) -> list[dict]:
        return self._log.entries()

    def clear_logs(self) -> None:
        self._log.clear()

    def copy_logs(self) -> dict:
        lines = [f"[{entry['timestamp']}] [{entry['level']}] {entry['message']}" for entry in self._log.entries()]
        text = "\n".join(lines) or f"{APP_NAME} {VERSION}\nLog file: {self._log.path}"
        self._ui.copy(text)
        return {"text": text}

    # --- about and details -------------------------------------------------------------------------------------

    def about(self) -> dict:
        return {"version": VERSION, "tools": self._tools.about(), "log_folder": str(self._log.folder)}

    def open_licence(self, file_name: str) -> None:
        if self._tools.folder is None:
            return
        licences = self._tools.folder / "licences"
        path = licences / Path(file_name).name  # never outside the licences folder
        if path.is_file():
            self._ui.open_path(str(path))

    def open_url(self, url: str) -> None:
        if isinstance(url, str) and url.startswith("https://"):
            self._ui.open_url(url)

    def open_log_folder(self) -> None:
        self._ui.open_path(str(self._log.folder))

    def copy_details(self) -> dict:
        text = f"{APP_NAME} {VERSION}\nLog file: {self._log.path}"
        self._ui.copy(text)
        return {"text": text}

    def check_update(self) -> dict | None:
        return self._update_checker(VERSION)

    def check_update_now(self) -> dict:
        """The check the user asks for on the About screen: unlike check_update, a failure is reported."""
        try:
            update = self._strict_update_checker(VERSION)
        except Exception as error:
            return self._fail(error)
        logger.info("Checked for updates: %s", f"{update['version']} is available" if update else "up to date")
        return {"ok": True, "current": VERSION, "update": update}

    # --- first run ---------------------------------------------------------------------------------------------

    def check_prerequisites(self) -> dict:
        """What the app needs to run, for the welcome screen: each item found or missing, with where to get it."""
        frozen = bool(getattr(sys, "frozen", False))
        items = [
            {
                "id": "python",
                "name": "Python",
                "ok": sys.version_info >= (3, 11),
                "detail": f"{platform.python_version()}" + (", built into the app" if frozen else ""),
                "required": True,
                "url": "https://www.python.org/downloads/",
            }
        ]
        for tool_id, name, path, argument, url in (
            ("ffmpeg", "FFmpeg", self._tools.ffmpeg, "-version", "https://ffmpeg.org/download.html"),
            ("aria2c", "aria2", self._tools.aria2c, "--version", "https://github.com/aria2/aria2/releases/latest"),
            ("ytdlp", "yt-dlp", self._tools.ytdlp, "--version", "https://github.com/yt-dlp/yt-dlp/releases/latest"),
        ):
            version = _tool_version(path, argument)
            bundled = self._tools.folder is not None and Path(path).parent == self._tools.folder
            items.append(
                {
                    "id": tool_id,
                    "name": name,
                    "ok": version is not None,
                    "detail": (version + (", built into the app" if bundled else "")) if version else "Not found",
                    "required": True,
                    "url": url,
                }
            )
        browsers = [browser for browser in list_browsers() if browser["installed"]]
        cookies_file = self._store.settings.cookies_file
        has_file = bool(cookies_file) and Path(cookies_file).is_file()
        items.append(
            {
                "id": "browser",
                "name": "A supported web browser",
                "ok": bool(browsers) or has_file,
                "detail": ", ".join(browser["name"] for browser in browsers[:3]) or "None found",
                "required": True,
                "url": "https://www.mozilla.org/firefox/new/",
            }
        )
        online = self._online()
        items.append(
            {
                "id": "internet",
                "name": "Internet connection",
                "ok": online,
                "detail": "Udemy can be reached" if online else "Udemy can't be reached",
                "required": True,
                "url": None,
            }
        )
        folder = self._store.settings.to_json()["folder"]
        free = _free_space(folder)
        needed = self._store.settings.min_free_mb * 1024 * 1024
        items.append(
            {
                "id": "disk",
                "name": "Free disk space",
                "ok": free is None or free >= needed,
                "detail": f"{free / 1024**3:.1f} GB free in {folder}" if free is not None else folder,
                "required": False,
                "url": None,
            }
        )
        ready = all(item["ok"] for item in items if item["required"])
        logger.info(
            "Prerequisites %s",
            "all found"
            if ready
            else "missing: " + ", ".join(item["name"] for item in items if item["required"] and not item["ok"]),
        )
        return {"ready": ready, "items": items}

    def install_update(
        self,
        installer_url: str | None = None,
        checksums_url: str | None = None,
        fallback_url: str | None = None,
    ) -> dict:
        """Download and verify a Windows installer from GitHub Releases and launch it, or open the release page."""
        if os.name != "nt" or not installer_url:
            if fallback_url and fallback_url.startswith("https://"):
                self._ui.open_url(fallback_url)
            return {"ok": True, "launched": False}
        try:
            installer = download_and_verify_installer(
                installer_url,
                data_dir() / "updates",
                checksums_url=checksums_url,
            )
            self._ui.open_path(str(installer))
            logger.info("Launched verified update installer: %s", installer)
            return {"ok": True, "launched": True, "path": str(installer)}
        except Exception as error:
            logger.warning("In-app update download failed, falling back to browser: %s", error)
            if fallback_url and fallback_url.startswith("https://"):
                self._ui.open_url(fallback_url)
            return self._fail(error)

    def run_post_action(self, action: str) -> dict:
        """Execute a confirmed post-download power action ('sleep' or 'shutdown')."""
        return {"ok": perform_power_action(action)}

    # --- helpers -----------------------------------------------------------------------------------------------

    def _fail(self, error: BaseException, **context) -> dict:
        logger.warning(
            "%s: %s", type(error).__name__, error, exc_info=not isinstance(error, (ValueError, RuntimeError))
        )
        failure = error_for(error, **context)
        if failure["id"] in ("blocked", "unexpected") and not self._online():
            failure = {**failure, "id": "offline", "params": {}}
        return {"ok": False, "error": failure}

    def _send(self, events: list[dict]) -> None:
        self._ui.send(events)

    def _close(self) -> None:
        with self._lock:
            self._queue.clear()
            run = self._run
        if run:
            run.control.cancel()
        self._taskbar.clear()
        self._media.stop()
        self._log.close()


def _caption_label(tracks, language: str) -> str:
    """The name Udemy shows for a caption language, e.g. "English [Auto]", or its code."""
    for track in tracks or []:
        if isinstance(track, dict) and language in (
            track.get("language"),
            track.get("srclang"),
            track.get("locale_id"),
        ):
            return track.get("video_label") or track.get("label") or language
    return language
