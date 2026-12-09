"""
The desktop app's bridge: the methods the page calls through pywebview's js_api, and the events pushed back to it.

The contract (method names, arguments, results and events) is documented in docs/gui/bridge.md, and the
frontend's mock bridge (gui/src/bridge/mock.ts) follows it, so keep all three in step.

Every method returns plain data. A step that fails returns {"ok": False, "error": {...}} with an id from the
error catalogue (docs/gui/errors.md) instead of raising, so the page can show the right message. Names starting
with an underscore are hidden from the page (pywebview doesn't expose them).
"""

import base64
import json
import logging
import os
import queue
import re
import shutil
import socket
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from udemy_downloader.config import DownloadConfig
from udemy_downloader.constants import LOGGER_NAME
from udemy_downloader.control import RunControl
from udemy_downloader.errors import Cancelled
from udemy_downloader.events import Event, FileProgress, LectureFinished, LectureStarted, RunFinished
from udemy_downloader.gui import APP_NAME
from udemy_downloader.gui.browsers import BY_ID, list_browsers
from udemy_downloader.gui.messages import error_for, lecture_reason
from udemy_downloader.gui.settings import SettingsStore, data_dir, system_language
from udemy_downloader.gui.updates import check_for_update
from udemy_downloader.parser import extract_subtitles
from udemy_downloader.Udemy import Udemy

logger = logging.getLogger(f"{LOGGER_NAME}.gui")

VERSION = "1.4.3"
# at most this many batches of events a second reach the page
EVENTS_PER_SECOND = 10
LOGS_KEPT = 20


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


class GuiLog:
    """The app's log file in the user's app-data folder; "Copy details" points at it."""

    def __init__(self, folder: Path):
        self.folder = folder
        self.folder.mkdir(parents=True, exist_ok=True)
        for old in sorted(self.folder.glob("*.log"))[:-LOGS_KEPT]:
            old.unlink(missing_ok=True)
        self.path = self.folder / f"{time.strftime('%Y-%m-%d-%H-%M-%S')}.log"
        self.handler = logging.FileHandler(self.path, encoding="utf8")
        self.handler.setFormatter(
            logging.Formatter("[%(asctime)s] [%(name)s] [%(funcName)s:%(lineno)d] %(levelname)s: %(message)s")
        )
        root = logging.getLogger(LOGGER_NAME)
        root.setLevel(logging.INFO)
        root.addHandler(self.handler)

    def close(self) -> None:
        logging.getLogger(LOGGER_NAME).removeHandler(self.handler)
        self.handler.close()


@dataclass
class _Run:
    udemy: Udemy
    control: RunControl
    options: dict
    folder: Path
    course_folder: Path
    videos_wanted: bool
    thread: threading.Thread | None = None
    current: str | None = None
    file_bytes: dict[str, int] = field(default_factory=dict)
    user_paused: bool = False
    offline_paused: bool = False
    online: bool = True
    finished: threading.Event = field(default_factory=threading.Event)
    failed: list[dict] = field(default_factory=list)


def _chapter_name(title: str | None) -> str:
    """ "03 - Wet on wet" as the parser names the folder, "Wet on wet" for the page."""
    return re.sub(r"^\d+ - ", "", title or "")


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
        log_folder: Path | None = None,
        watch_interval: float = 5.0,
    ):
        self._ui = ui
        self._store = store or SettingsStore()
        self._tools = tools or Tools()
        self._make_udemy = make_udemy
        self._online = online
        self._update_checker = update_checker
        self._watch_interval = watch_interval
        self._log = GuiLog(log_folder or data_dir() / "logs")
        self._pump = EventPump(self._send)
        self._lock = threading.Lock()
        self._load_lock = threading.Lock()
        self._udemy: Udemy | None = None
        self._account: str | None = None
        self._run: _Run | None = None
        self._last_options: dict | None = None
        logger.info("%s %s started", APP_NAME, VERSION)

    # --- start up and settings ---------------------------------------------------------------------------------

    def get_state(self) -> dict:
        return {
            "version": VERSION,
            "settings": self._store.settings.to_json(),
            "browsers": list_browsers(),
            "system_language": system_language(),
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

    def check_sign_in(self, browser: str, cookies_file: str | None = None) -> dict:
        if browser != "file" and browser not in BY_ID:
            return self._fail(ValueError(f"unknown browser {browser!r}"))
        if browser == "file" and not cookies_file:
            return {
                "ok": False,
                "error": {"id": "cookies_file_unreadable", "params": {}, "details": "no file chosen"},
            }
        try:
            udemy = self._new_udemy(browser, cookies_file)
            udemy.visit("www")
            udemy.update_auth()
            name = udemy.check_sign_in()
        except Exception as error:
            return self._fail(error, browser=browser)
        with self._lock:
            self._udemy, self._account = udemy, name
        self._store.update({"browser": browser, "cookies_file": cookies_file if browser == "file" else None})
        logger.info("Signed in with %s", browser)
        return {"ok": True, "name": name}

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
            udemy = self._udemy
            if udemy is None:
                return {
                    "ok": False,
                    "error": {"id": "signed_out", "params": {"browser": "your browser"}, "details": ""},
                }
            if self._downloading():
                return self._fail(RuntimeError("a download is running"))
            try:
                udemy.config.course_url = (url or "").strip()
                udemy.config.use_continuous_lecture_numbers = self._store.settings.numbering
                udemy.visit()
                udemy.get_course_info()
                udemy.get_course_content()
                udemy.parse_course()
            except Exception as error:
                return self._fail(error, browser=udemy.config.browser, signed_in=True)
            return {"ok": True, "course": self._course_json(udemy)}

    def _course_json(self, udemy: Udemy) -> dict:
        chapters, languages, protected = [], {}, 0
        for chapter in udemy.parsed_data.get("chapters") or []:
            lectures = []
            for lecture in chapter.get("lectures") or []:
                asset = ((lecture.get("data") or {}).get("asset")) or {}
                # parse_lecture's test: media_sources without stream_urls is the DRM protected kind
                is_protected = asset.get("stream_urls") is None and bool(asset.get("media_sources"))
                protected += is_protected
                for track in extract_subtitles(asset.get("captions"), logger=logger):
                    languages.setdefault(track["language"], _caption_label(asset.get("captions"), track["language"]))
                lectures.append(
                    {
                        "key": lecture_key(chapter.get("chapter_index"), lecture.get("index")),
                        "title": lecture.get("lecture_title"),
                        "kind": lecture.get("_class"),
                        "protected": is_protected,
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
            "title": udemy.course_title,
            "url": udemy.config.course_url,
            "image": self._fetch_course_image(udemy),
            "chapters": chapters,
            "lecture_count": sum(len(chapter["lectures"]) for chapter in chapters),
            "protected_count": protected,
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
        path = Path(folder)
        while not path.exists() and path.parent != path:
            path = path.parent
        try:
            return {"free": shutil.disk_usage(path).free}
        except OSError:
            return {"free": None}

    def open_folder(self, path: str | None = None) -> None:
        target = path or (str(self._run.course_folder) if self._run else self._store.settings.to_json()["folder"])
        self._ui.open_path(target)

    # --- download ----------------------------------------------------------------------------------------------

    def start_download(self, options: dict) -> dict:
        udemy = self._udemy
        if udemy is None or not udemy.parsed_data:
            return {"ok": False, "error": {"id": "unexpected", "params": {}, "details": "no course loaded"}}
        if self._downloading():
            return self._fail(RuntimeError("a download is already running"))
        options = dict(options or {})
        chapters = {int(index) for index in options.get("chapters") or []}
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
        config.h265_encoder = "auto" if settings.h265 else "libx265"
        config.concurrent_downloads = settings.parallel
        config.use_continuous_lecture_numbers = settings.numbering
        udemy.refresh_from_config()
        udemy.download_dir = folder
        udemy.parse_course()
        udemy.chapter_filter = chapters

        lectures = self._plan(udemy, chapters, settings.save_quizzes)
        control = RunControl()
        run = _Run(
            udemy=udemy,
            control=control,
            options=options,
            folder=folder,
            course_folder=udemy.course_dir(),
            videos_wanted=settings.save_videos,
        )
        control.on_event = lambda event: self._on_event(run, event)
        udemy.control = control
        with self._lock:
            self._run = run
            self._last_options = options
        run.thread = threading.Thread(target=self._work, args=(run,), name="youdemall-download", daemon=True)
        run.thread.start()
        threading.Thread(target=self._watch_connection, args=(run,), name="youdemall-online", daemon=True).start()
        logger.info("Download started: %d lectures into %s", len(lectures), run.course_folder)
        return {"ok": True, "lectures": lectures, "folder": str(run.course_folder)}

    _REMEMBERED = (
        "quality",
        "caption_language",
        "save_videos",
        "save_captions",
        "save_files",
        "save_quizzes",
        "h265",
        "parallel",
        "numbering",
    )

    @staticmethod
    def _plan(udemy: Udemy, chapters: set[int], quizzes: bool) -> list[dict]:
        """The lectures the run will go through, in order (the same filters as Udemy._process_chapters)."""
        plan = []
        for chapter in udemy.parsed_data.get("chapters") or []:
            if int(chapter.get("chapter_index")) not in chapters:
                continue
            for lecture in chapter.get("lectures") or []:
                if lecture.get("_class") in ("quiz", "practice", "role-play") and not quizzes:
                    continue
                asset = ((lecture.get("data") or {}).get("asset")) or {}
                plan.append(
                    {
                        "key": lecture_key(chapter.get("chapter_index"), lecture.get("index")),
                        "chapter": _chapter_name(chapter.get("chapter_title")),
                        "chapter_index": chapter.get("chapter_index"),
                        "title": lecture.get("lecture_title"),
                        "protected": asset.get("stream_urls") is None and bool(asset.get("media_sources")),
                    }
                )
        return plan

    def retry_failed(self) -> dict:
        """Run the same download again: everything already saved is skipped, so only what failed is tried."""
        if self._last_options is None:
            return {"ok": False, "error": {"id": "unexpected", "params": {}, "details": "nothing to retry"}}
        return self.start_download(self._last_options)

    def pause(self) -> None:
        if run := self._run:
            run.user_paused = True
            run.control.pause()
            self._pump.put({"type": "paused", "paused": True})

    def resume(self) -> None:
        if run := self._run:
            run.user_paused = False
            if not run.offline_paused:
                run.control.resume()
            self._pump.put({"type": "paused", "paused": False})

    def cancel(self) -> None:
        if run := self._run:
            run.control.cancel()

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
            logger.exception("The download stopped")
            failure = error_for(error, browser=run.udemy.config.browser, signed_in=True, folder=run.folder)
            if failure["id"] in ("blocked", "unexpected") and not self._online():
                failure = {**failure, "id": "offline", "params": {}}
            self._pump.put({"type": "run_error", "error": failure})
        finally:
            keep_awake(False)
            run.finished.set()
            self._pump.flush()

    def _watch_connection(self, run: _Run) -> None:
        """While offline, hold the run before its next file (the one downloading may fail: Retry failed gets it)."""
        while not run.finished.wait(self._watch_interval):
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
            run.current = lecture_key(event.chapter_index, event.lecture_index)
            self._pump.put({"type": "lecture_started", "key": run.current, "title": event.lecture_title})
        elif isinstance(event, FileProgress):
            if event.downloaded_bytes is not None:
                run.file_bytes[event.label] = event.downloaded_bytes
            self._pump.put(
                {
                    "type": "progress",
                    "key": run.current,
                    "label": event.label,
                    "percent": event.percent,
                    "downloaded_bytes": event.downloaded_bytes,
                    "total_bytes": event.total_bytes,
                    "speed": event.speed,
                    "eta": event.eta,
                    "run_bytes": sum(run.file_bytes.values()),
                }
            )
        elif isinstance(event, LectureFinished):
            # lectures run one at a time, so this is the one LectureStarted named (titles can repeat across chapters)
            key = run.current
            reason = lecture_reason(event.result, event.problems, videos_wanted=run.videos_wanted)
            if event.result == "failed":
                run.failed.append({"key": key, "title": event.lecture_title, "reason": reason})
            self._pump.put({"type": "lecture_finished", "key": key, "result": event.result, "reason": reason})
        elif isinstance(event, RunFinished):
            self._pump.put(
                {
                    "type": "run_finished",
                    "downloaded": event.downloaded,
                    "already_present": event.already_present,
                    "protected": len(event.skipped_protected),
                    "failed": run.failed,
                    "cancelled": event.cancelled,
                    "folder": str(run.course_folder),
                    "run_bytes": sum(run.file_bytes.values()),
                }
            )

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
        if run := self._run:
            run.control.cancel()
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
