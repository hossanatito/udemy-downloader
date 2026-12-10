import atexit
import json
import logging
import os
import re
import shutil
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from http.cookiejar import CookieJar, MozillaCookieJar
from pathlib import Path

import browser_cookie3
from coloredlogs import ColoredFormatter
from pathvalidate import sanitize_filename
from pywidevine.cdm import Cdm
from pywidevine.device import Device

from udemy_downloader.api import UdemyAPI, extract_course_name
from udemy_downloader.config import AppPaths, DownloadConfig
from udemy_downloader.constants import HEADERS, LOGGER_NAME
from udemy_downloader.control import CANCELLED_MESSAGE, RunControl, use_control, use_lecture_key
from udemy_downloader.downloader import MediaDownloader
from udemy_downloader.errors import (
    BlockedByUdemy,
    Cancelled,
    CookiesUnreadable,
    CourseNotFound,
    InvalidCourseUrl,
    KeyfileError,
    NotSignedIn,
    SetupError,
)
from udemy_downloader.events import (
    Activity,
    LectureFinished,
    LectureResult,
    LectureStarted,
    OnEvent,
    RunFinished,
    ignore_event,
)
from udemy_downloader.firefox_cookies import load_firefox_cookies
from udemy_downloader.parser import (
    DOWNLOADABLE_ASSETS,
    HEIGHT_TO_WIDTH,
    parse_course_data,
    parse_lecture,
    strip_media_license_tokens,
    upgrade_parsed_data,
)
from udemy_downloader.prompts import Confirm, terminal_confirm
from udemy_downloader.Session import Session
from udemy_downloader.utils import (
    check_for_aria,
    check_for_ffmpeg,
    deEmojify,
    download_aria,
    is_downloaded,
    parse_chapter_filter,
)
from udemy_downloader.writers import (
    write_article,
    write_coding_assignment,
    write_external_link,
    write_normal_quiz,
    write_practice,
    write_role_play,
)

__all__ = ["DOWNLOADABLE_ASSETS", "HEIGHT_TO_WIDTH", "Udemy"]

_ORIGINAL_FIREFOX_LOADERS = {
    "firefox": getattr(browser_cookie3, "firefox", None),
    "librewolf": getattr(browser_cookie3, "librewolf", None),
}


class Udemy:
    def __init__(
        self,
        config: DownloadConfig,
        confirm: Confirm = terminal_confirm,
        on_event: OnEvent = ignore_event,
        control: RunControl | None = None,
        configure_logging: bool = True,
    ):
        """configure_logging=False leaves the log handlers to the caller (the desktop app has no console)."""
        self.config = config
        # asks yes/no questions: in the terminal for the command line, in a dialog for the desktop app
        self.confirm = confirm
        # reports progress and lets another thread stop or pause the run (the desktop app's buttons)
        self.control = control or RunControl()
        if on_event is not ignore_event:
            self.control.on_event = on_event
        self.chapter_filter: set[int] | None = None
        self.lecture_filter: set[str] | None = None
        self.keys: dict[str, str] = {}
        self.cj: CookieJar | None = None
        self.logger: logging.Logger
        self.parsed_data: dict = {}
        self.course_data: dict = {}
        self.course_id: int | str | None = None
        self.portal_name: str | None = None
        self.course_title: str | None = None
        self.course_slug: str | None = None
        self.course_image: str | None = None
        self.summary: dict = self._empty_summary()
        self._summary_lock = threading.Lock()

        self.paths = AppPaths.from_base(config.base_dir, config.out)
        self.home_dir = self.paths.base_dir
        self.devices_dir = self.paths.devices_dir
        self.download_dir = self.paths.download_dir
        self.saved_dir = self.paths.saved_dir
        self.key_file_path = self.paths.key_file_path
        self.cookies_path = self.paths.cookies_path
        self.log_dir = self.paths.log_dir
        # HLS playlists are only needed while downloading. Without --save-to-file they go into a folder for this run
        # that is deleted when the program exits; with it they are kept for a later --load-from-file.
        self.hls_temp_dir = self.paths.temp_dir / (
            "hls" if config.save_to_file else f"hls-{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}"
        )
        if not config.save_to_file:
            atexit.register(self._remove_hls_temp_dir)

        self.log_file_path = self.log_dir / f"{time.strftime('%Y-%m-%d-%H-%M-%S')}.log"
        self.log_format = "[%(asctime)s] [%(name)s] [%(funcName)s:%(lineno)d] %(levelname)s: %(message)s"
        self.log_date_format = "%H:%M:%S"
        self.log_level_str = config.log_level_str

        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.saved_dir.mkdir(parents=True, exist_ok=True)
        self.devices_dir.mkdir(parents=True, exist_ok=True)

        if configure_logging:
            self.init_logger()
        else:
            self.logger = logging.getLogger(LOGGER_NAME)

        self.lang = self._caption_language()

        # Process the chapter filter
        if config.chapter_filter_raw:
            self.chapter_filter = parse_chapter_filter(config.chapter_filter_raw)
            self.logger.info("Chapter filter applied: %s", sorted(self.chapter_filter))

        self.device = None
        self.cdm = None
        if config.device:
            self.device_path = self.devices_dir / f"{config.device}.wvd"
            if not self.device_path.exists():
                raise SetupError(f"Device file {self.device_path.relative_to(self.home_dir)} not found!")
            self.device = Device.load(self.device_path)
            self.cdm = Cdm.from_device(self.device)

        self.session = Session(HEADERS)
        self.api = UdemyAPI(self.session, self.logger)
        self.downloader = self._make_downloader()

    def _caption_language(self) -> str | None:
        if not self.config.lang and self.config.download_captions:
            self.logger.warning(
                "You have requested captions be downloaded but have not specified a language, defaulting to English (en)."
            )
            return "en"
        return self.config.lang

    def _make_downloader(self) -> MediaDownloader:
        return MediaDownloader(
            self.config,
            self.api,
            self.keys,
            self.save_keys,
            device=self.device,
            cdm=self.cdm,
            logger=self.logger,
        )

    def refresh_from_config(self) -> None:
        """Pick up changes made to self.config since it was created: the desktop app changes the options for each
        download but keeps the signed in session and the fetched course."""
        self.lang = self._caption_language()
        self.downloader = self._make_downloader()

    @staticmethod
    def _empty_summary() -> dict:
        return {"downloaded": 0, "already_present": 0, "failed": [], "skipped_protected": []}

    def _remove_hls_temp_dir(self) -> None:
        shutil.rmtree(self.hls_temp_dir, ignore_errors=True)

    def init_logger(self) -> None:
        self.log_level = getattr(logging, self.log_level_str.upper(), logging.INFO)

        console_formatter = ColoredFormatter(self.log_format, datefmt=self.log_date_format)
        file_formatter = logging.Formatter(self.log_format, datefmt=self.log_date_format)

        stream = logging.StreamHandler()
        stream.setLevel(self.log_level)
        stream.setFormatter(console_formatter)

        file_handler = logging.FileHandler(self.log_file_path, encoding="utf8")
        file_handler.setFormatter(file_formatter)

        self.logger = logging.getLogger(LOGGER_NAME)
        self.logger.setLevel(self.log_level)
        self.logger.addHandler(stream)
        self.logger.addHandler(file_handler)

    def pre_check(self) -> None:
        is_aria_installed = check_for_aria(self.config.aria2c_path)
        is_ffmpeg_installed, ffmpeg_version = check_for_ffmpeg(self.config.ffmpeg_path)

        if not is_aria_installed:
            raise SetupError("> Failed to find Aria2c!")

        if not is_ffmpeg_installed:
            raise SetupError("> Failed to find FFmpeg!")

        # ffmpeg version check, 5.0+ is required
        match = re.search(r"ffmpeg version (\d+)\.(\d+)", ffmpeg_version or "")
        if match:
            major_version = int(match.group(1))
            minor_version = int(match.group(2))
            if major_version >= 5:
                self.logger.info(f"Found FFmpeg version {major_version}.{minor_version}")
            else:
                raise SetupError(
                    f"FFmpeg version {major_version}.{minor_version} is too old! Please update to version 5 or higher."
                )
        else:
            self.logger.warning("Failed to extract FFmpeg version.")

    def visit(self, portal_name: str | None = None) -> None:
        """Open a session with Udemy: the course link's portal, or the given one (the app signs in before there is
        a course link)."""
        if portal_name is None:
            parsed = extract_course_name(self.config.course_url)
            if not parsed:
                raise InvalidCourseUrl(f"Could not extract portal name from URL: {self.config.course_url}")
            portal_name, _ = parsed
        if not self.session.visit(portal_name):
            raise BlockedByUdemy(
                "> Visit request failed, Udemy's Cloudflare protection may be blocking requests. Try again later."
            )

    def update_auth(self) -> None:
        if self.config.bearer_token:
            self.session._set_auth_headers(self.config.bearer_token)
        else:
            if self.config.browser is None:
                raise NotSignedIn("No bearer token was provided, and no browser for cookie extraction was specified.")

            self.logger.debug("No bearer token was provided, attempting to use browser cookies.")

            if self.config.browser == "file":
                self.cj = MozillaCookieJar(self.cookies_path)
                # exported cookie files mark session cookies with expiry 0, which python treats as expired,
                # so load everything and only drop cookies that really have expired
                try:
                    self.cj.load(ignore_discard=True, ignore_expires=True)
                except OSError as error:  # missing, unreadable, or not a cookies.txt file (LoadError)
                    raise CookiesUnreadable(
                        f"The cookies file {self.cookies_path} couldn't be read: {error}", browser="file"
                    ) from error
                now = time.time()
                for cookie in list(self.cj):
                    if cookie.expires and cookie.expires < now:
                        self.cj.clear(cookie.domain, cookie.path, cookie.name)
            else:
                try:
                    loader = getattr(browser_cookie3, self.config.browser)
                    if (
                        self.config.browser in _ORIGINAL_FIREFOX_LOADERS
                        and loader is _ORIGINAL_FIREFOX_LOADERS[self.config.browser]
                    ):
                        self.cj = load_firefox_cookies(domain_name="udemy.com", browser=self.config.browser)
                    else:
                        self.cj = loader(domain_name="udemy.com")
                except Exception as error:  # noqa: BLE001 - browser_cookie3 raises many kinds, none of them typed
                    raise CookiesUnreadable(
                        f"Couldn't read the Udemy cookies from {self.config.browser}: {error}. "
                        "Close the browser and try again, use another browser, or export a cookies.txt file "
                        "and use --browser file.",
                        browser=self.config.browser,
                    ) from error

            self.session.set_cookiejar(self.cj)

        # the app's basic auth header is replaced by the bearer token (X-Udemy-Authorization) or cookies
        self.session._headers.pop("authorization", None)

    def check_sign_in(self, portal_name: str | None = None) -> str:
        """
        The signed in account's name, for the desktop app's sign in screen. Call visit() and update_auth() first.

        Raises NotSignedIn if Udemy doesn't know who this is, or another DownloaderError if it can't be asked.
        """
        if not portal_name:
            parsed = extract_course_name(self.config.course_url) if self.config.course_url else None
            portal_name = parsed[0] if parsed else "www"
        return self.api.get_account_name(portal_name)

    def get_course_info(self) -> None:
        self.logger.info("> Fetching course information, this may take a minute...")
        if not self.config.load_from_file:
            course_id, portal_name, course_info = self.api.extract_course_info(
                self.config.course_url, self.config.is_subscription_course
            )
            self.course_id = course_id
            self.portal_name = portal_name
            if not course_id or not isinstance(course_info, dict) or not course_info.get("title"):
                raise CourseNotFound(
                    "Could not load the course information. Check that the course URL is correct and that you are enrolled in the course."
                )

            self.course_title = sanitize_filename(course_info["title"])
            self.course_slug = course_info.get("published_title")
            self.course_image = (
                course_info.get("image_480x270")
                or course_info.get("image_750x422")
                or course_info.get("image_240x135")
                or None
            )
            self.logger.info(f"> Successfully fetched course '{self.course_title}'")

    def get_course_content(self) -> None:
        self.logger.info("> Fetching course content, this may take a minute...")
        if self.config.load_from_file:
            self.load_content_file()
        else:
            self.course_data = self.api.extract_course_content(self.portal_name, self.course_id)
            self.course_data["portal_name"] = self.portal_name

        # an item without a _class (or anything that isn't an object) is left out of the counts, not a crash
        classes = [x.get("_class") for x in self.course_data.get("results") or [] if isinstance(x, dict)]
        chapter_count = classes.count("chapter")
        lecture_count = classes.count("lecture")

        self.logger.info(
            f"> Successfully fetched {chapter_count} chapters and {lecture_count} lectures for '{self.course_title}'"
        )

    def save_content_file(self) -> None:
        course_data = strip_media_license_tokens(self.course_data)
        course_data["course_id"] = self.course_id
        course_data["course_title"] = self.course_title
        course_data["course_slug"] = self.course_slug
        course_data["course_image"] = self.course_image
        course_data["portal_name"] = self.portal_name

        with (self.saved_dir / "course_content.json").open(mode="w", encoding="utf8") as f:
            f.write(json.dumps(course_data))

    def load_content_file(self) -> None:
        with (self.saved_dir / "course_content.json").open(mode="r", encoding="utf8") as f:
            self.course_data = json.loads(f.read())

        self.course_id = self.course_data.get("course_id")
        self.portal_name = self.course_data.get("portal_name")
        self.course_title = self.course_data.get("course_title")
        self.course_slug = self.course_data.get("course_slug")
        self.course_image = self.course_data.get("course_image")

    def save_parsed_file(self) -> None:
        with (self.saved_dir / "_udemy.json").open(mode="w", encoding="utf8") as f:
            f.write(json.dumps(self.parsed_data))

    def load_parsed_file(self) -> None:
        with (self.saved_dir / "_udemy.json").open(mode="r", encoding="utf8") as f:
            self.parsed_data = upgrade_parsed_data(json.loads(f.read()))

        self.course_id = self.parsed_data.get("course_id")
        self.portal_name = self.parsed_data.get("portal_name")
        self.course_title = self.parsed_data.get("course_title")
        self.course_slug = self.parsed_data.get("course_slug")

    def _parse_lecture(self, lecture: dict) -> dict:
        return parse_lecture(
            lecture,
            skip_hls=self.config.skip_hls,
            session=self.session,
            hls_temp_dir=self.hls_temp_dir,
            logger=self.logger,
        )

    def parse_course_data(self) -> None:
        if self.course_data.get("detail"):
            self.logger.info("> Terminating Session...")
            self.session.terminate()
            self.logger.info("> Session Terminated.")

        self.parse_course()

        if self.config.save_to_file:
            self.save_parsed_file()
            self.logger.info("> Saved parsed data to json")

        if self.config.info:
            self.print_course_info()
        else:
            self.process_parsed_content()

    def parse_course(self) -> None:
        """Group the fetched course into chapters and lectures (parsed_data), without downloading anything."""
        self.parsed_data = parse_course_data(
            self.course_data,
            course_id=self.course_id,
            course_title=self.course_title,
            course_slug=self.course_slug,
            portal_name=self.portal_name,
            use_continuous_lecture_numbers=self.config.use_continuous_lecture_numbers,
            logger=self.logger,
        )

    def print_course_info(self) -> None:
        course_title = self.parsed_data.get("course_title")
        chapter_count = self.parsed_data.get("total_chapters") or 0
        lecture_count = self.parsed_data.get("total_lectures") or 0

        if lecture_count > 100 and not self.config.assume_yes:
            self.logger.warning(
                "This course has a lot of lectures! Fetching all the information can take a long time as well as spams Udemy's servers. It is NOT recommended to continue! Are you sure you want to do this?"
            )
            if not self.confirm("Continue?"):
                raise Cancelled("Probably wise. Please remove the --info argument and try again.")

        self.logger.info(f"> Course: {course_title}")
        self.logger.info(f"> Total Chapters: {chapter_count}")
        self.logger.info(f"> Total Lectures: {lecture_count}")
        self.logger.info("\n")

        chapters = self.parsed_data.get("chapters") or []
        for chapter in chapters:
            chapter_title = chapter.get("chapter_title")
            chapter_index = chapter.get("chapter_index")
            chapter_lecture_count = chapter.get("lecture_count")
            chapter_lectures = chapter.get("lectures") or []

            if self.chapter_filter is not None and int(chapter_index) not in self.chapter_filter:
                continue

            self.logger.info(f"> Chapter: {chapter_title} ({chapter_index} of {chapter_count})")

            for lecture in chapter_lectures:
                lecture_index = lecture.get("lecture_index")
                lecture_title = lecture.get("lecture_title")
                parsed_lecture = self._parse_lecture(lecture)

                lecture_sources = parsed_lecture.get("sources")
                lecture_is_encrypted = parsed_lecture.get("is_encrypted")
                lecture_extension = parsed_lecture.get("extension")
                lecture_asset_count = parsed_lecture.get("assets_count")
                lecture_subtitles = parsed_lecture.get("subtitles")
                lecture_video_sources = parsed_lecture.get("video_sources")
                lecture_type = parsed_lecture.get("type")

                lecture_qualities: list[str] = []

                if lecture_sources:
                    lecture_sources = sorted(lecture_sources, key=lambda x: int(x.get("height") or 0), reverse=True)
                if lecture_video_sources:
                    lecture_video_sources = sorted(
                        lecture_video_sources, key=lambda x: int(x.get("height") or 0), reverse=True
                    )

                if lecture_is_encrypted and lecture_video_sources is not None:
                    lecture_qualities = [
                        f"{x.get('type')}@{x.get('width')}x{x.get('height')}" for x in lecture_video_sources
                    ]
                elif lecture_is_encrypted is False and lecture_sources is not None:
                    lecture_qualities = [
                        f"{x.get('type')}@{x.get('width')}x{x.get('height')}" for x in lecture_sources
                    ]

                if lecture_extension:
                    continue

                self.logger.info(f"  > Lecture: {lecture_title} ({lecture_index} of {chapter_lecture_count})")
                self.logger.info(f"    > Type: {lecture_type}")
                if lecture_is_encrypted is not None:
                    self.logger.info(f"    > DRM: {lecture_is_encrypted}")
                if lecture_asset_count:
                    self.logger.info(f"    > Asset Count: {lecture_asset_count}")
                if lecture_subtitles:
                    self.logger.info(f"    > Captions: {', '.join(x.get('language') for x in lecture_subtitles)}")
                if lecture_qualities:
                    self.logger.info(f"    > Qualities: {lecture_qualities}")

            if chapter_index != chapter_count:
                self.logger.info("==========================================")

    def course_dir(self) -> Path:
        """The folder the parsed course is saved into."""
        course_name = (
            str(self.parsed_data.get("course_id"))
            if self.config.id_as_course_name
            else self.parsed_data.get("course_slug") or self.parsed_data.get("course_title")
        )
        return self.download_dir / sanitize_filename(course_name)

    def process_parsed_content(self) -> None:
        total_chapters = self.parsed_data.get("total_chapters")
        total_lectures = self.parsed_data.get("total_lectures")
        self.logger.info(f"Chapter(s) ({total_chapters})")
        self.logger.info(f"Lecture(s) ({total_lectures})")

        course_dir = self.course_dir()
        course_dir.mkdir(parents=True, exist_ok=True)

        self.summary = self._empty_summary()
        with use_control(self.control):
            try:
                self._process_chapters(course_dir, total_chapters, total_lectures)
            except Cancelled:
                self.logger.info("> %s", CANCELLED_MESSAGE)
                self.log_summary()
                self._emit_run_finished(cancelled=True)
                raise
        self.log_summary()
        self._emit_run_finished(cancelled=False)

    def _emit_run_finished(self, cancelled: bool) -> None:
        self.control.emit(
            RunFinished(
                downloaded=self.summary["downloaded"],
                already_present=self.summary["already_present"],
                failed=list(self.summary["failed"]),
                skipped_protected=list(self.summary["skipped_protected"]),
                cancelled=cancelled,
            )
        )

    def _lecture_result(self, before: dict) -> tuple[LectureResult, list[str]]:
        """What happened to a lecture, from how the summary changed while it was processed."""
        problems = self.summary["failed"][len(before["failed"]) :]
        if problems:
            return "failed", problems
        if len(self.summary["skipped_protected"]) > len(before["skipped_protected"]):
            return "skipped_protected", []
        if self.summary["downloaded"] > before["downloaded"]:
            return "downloaded", []
        if self.summary["already_present"] > before["already_present"]:
            return "already_present", []
        return "skipped", []

    @staticmethod
    def _outcome_result(outcome: dict) -> tuple[LectureResult, list[str]]:
        problems = list(outcome["failed"])
        if problems:
            return "failed", problems
        if outcome["skipped_protected"]:
            return "skipped_protected", []
        if outcome["downloaded"] > 0:
            return "downloaded", []
        if outcome["already_present"] > 0:
            return "already_present", []
        return "skipped", []

    def _merge_summary(self, outcome: dict) -> None:
        with self._summary_lock:
            self.summary["downloaded"] += outcome["downloaded"]
            self.summary["already_present"] += outcome["already_present"]
            self.summary["failed"].extend(outcome["failed"])
            self.summary["skipped_protected"].extend(outcome["skipped_protected"])

    def _run_one_lecture(
        self,
        chapter_index,
        chapter_title: str,
        chapter_dir: Path,
        lecture: dict,
        total_lectures,
    ) -> None:
        key = f"{chapter_index}:{lecture.get('index')}"
        clazz = lecture.get("_class")
        with use_control(self.control), use_lecture_key(key):
            self.control.checkpoint()
            self.control.emit(
                LectureStarted(
                    chapter_index=chapter_index,
                    chapter_title=chapter_title,
                    lecture_index=lecture.get("index"),
                    lecture_title=lecture.get("lecture_title"),
                    total_lectures=total_lectures,
                )
            )
            outcome = self._empty_summary()
            try:
                self._process_lecture(lecture, clazz, chapter_dir, total_lectures, summary=outcome)
            except Cancelled:
                self._merge_summary(outcome)
                self.control.emit(LectureFinished(lecture.get("lecture_title"), "cancelled", lecture_key=key))
                raise
            self._merge_summary(outcome)
            result, problems = self._outcome_result(outcome)
            self.control.emit(LectureFinished(lecture.get("lecture_title"), result, problems, lecture_key=key))

    def _process_chapters(self, course_dir: Path, total_chapters, total_lectures) -> None:
        jobs: list[tuple[object, str, Path, dict]] = []
        for chapter in self.parsed_data.get("chapters") or []:
            chapter_title: str = chapter.get("chapter_title")
            chapter_index = chapter.get("chapter_index")

            if self.chapter_filter is not None and int(chapter_index) not in self.chapter_filter:
                self.logger.info("Skipping chapter %s as it is not in the specified filter", chapter_index)
                continue

            chapter_dir = course_dir / chapter_title
            chapter_dir.mkdir(parents=True, exist_ok=True)
            self.logger.info(f"======= Processing chapter {chapter_index} of {total_chapters} =======")

            for lecture in chapter.get("lectures") or []:
                clazz = lecture.get("_class")
                if clazz in ("quiz", "practice", "role-play") and not self.config.download_quizzes:
                    continue
                if (
                    self.lecture_filter is not None
                    and f"{chapter_index}:{lecture.get('index')}" not in self.lecture_filter
                ):
                    continue
                jobs.append((chapter_index, chapter_title, chapter_dir, lecture))

        workers = max(1, int(getattr(self.config, "parallel_lectures", 1) or 1))
        if workers <= 1 or len(jobs) <= 1:
            for chapter_index, chapter_title, chapter_dir, lecture in jobs:
                self._run_one_lecture(chapter_index, chapter_title, chapter_dir, lecture, total_lectures)
            return

        pending = iter(jobs)
        active = set()
        cancelled_exc: Cancelled | None = None
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="youdemall-lec") as pool:
            while True:
                while len(active) < workers and cancelled_exc is None:
                    try:
                        self.control.checkpoint()
                    except Cancelled as exc:
                        cancelled_exc = exc
                        break
                    job = next(pending, None)
                    if job is None:
                        break
                    active.add(pool.submit(self._run_one_lecture, *job, total_lectures))

                if not active:
                    break
                done, active = wait(active, return_when=FIRST_COMPLETED)
                for future in done:
                    try:
                        future.result()
                    except Cancelled as exc:
                        cancelled_exc = exc
        if cancelled_exc is not None:
            raise cancelled_exc

    def _process_lecture(
        self,
        lecture: dict,
        clazz,
        chapter_dir: Path,
        total_lectures,
        *,
        summary: dict | None = None,
    ) -> None:
        """Save one curriculum item: a quiz, practice or role play page, or a lecture with its files."""
        target = self.summary if summary is None else summary
        if clazz in ("quiz", "practice", "role-play"):
            lecture_title = lecture.get("lecture_title")
            if (chapter_dir / sanitize_filename(f"{lecture_title}.html")).is_file():
                self.logger.info(f"      > {clazz.capitalize()} '{lecture_title}' is already downloaded, skipping...")
                target["already_present"] += 1
                return
            try:
                if clazz == "quiz":
                    ok = self.process_quiz(lecture, chapter_dir) is not False
                elif clazz == "practice":
                    ok = self.process_practice(lecture, chapter_dir, summary=target) is not False
                else:
                    ok = self.process_role_play(lecture, chapter_dir)
            except Cancelled:
                raise
            except Exception:
                self.logger.exception(f"    > Error processing {clazz}")
                ok = False
            if ok:
                target["downloaded"] += 1
            else:
                target["failed"].append(f"{lecture_title} ({clazz})")
            return

        # one broken lecture must not end the whole run
        try:
            self._process_lecture_entry(lecture, chapter_dir, total_lectures, summary=target)
        except Cancelled:
            raise
        except Exception:
            self.logger.exception("    > Unexpected error while processing lecture %s", lecture.get("lecture_title"))
            target["failed"].append(f"{lecture.get('lecture_title')} (unexpected error)")

    def _process_lecture_entry(
        self,
        lecture: dict,
        chapter_dir: Path,
        total_lectures: int | None,
        *,
        summary: dict | None = None,
    ) -> None:
        """Download one lecture's video, captions and assets."""
        target = self.summary if summary is None else summary
        index = lecture.get("index")
        lecture_title = lecture.get("lecture_title")
        # the title without its lecture number, for article pages. Older saved files have no raw data, so the
        # number is cut off the title there instead.
        raw_title = (lecture.get("data") or {}).get("title") or re.sub(r"^\d+ ", "", lecture_title or "")
        parsed_lecture = self._parse_lecture(lecture)

        lecture_extension = parsed_lecture.get("extension")
        extension = lecture_extension if lecture_extension is not None else "mp4"
        lecture_file_name = deEmojify(sanitize_filename(f"{lecture_title}.{extension}"))
        lecture_path = chapter_dir / lecture_file_name

        if not self.config.skip_lectures:
            self.logger.info(f"  > Processing lecture {index} of {total_lectures}")

            if is_downloaded(lecture_path):
                self.logger.info("      > Lecture '%s' is already downloaded, skipping...", lecture_title)
                target["already_present"] += 1
            elif parsed_lecture.get("is_encrypted") and self.config.skip_protected:
                self.logger.warning(
                    "      > Lecture '%s' is DRM protected, skipping it",
                    lecture_title,
                )
                target["skipped_protected"].append(lecture_title)
            else:
                if extension == "html":
                    html_content = parsed_lecture.get("html_content")
                    if not html_content:
                        self.logger.warning("      > Lecture '%s' has no html content, skipping it", lecture_title)
                    else:
                        lecture_path = chapter_dir / f"{sanitize_filename(lecture_title)}.html"
                        try:
                            article = next(
                                (a for a in parsed_lecture.get("assets") or [] if a.get("type") == "article"),
                                None,
                            )
                            if article is not None:
                                write_article(lecture_path, raw_title, article.get("body") or "")
                            else:
                                with lecture_path.open(mode="w", encoding="utf8") as f:
                                    f.write(html_content.encode("utf8", "ignore").decode("utf8"))
                            target["downloaded"] += 1
                        except Exception:
                            self.logger.exception("    > Failed to write html file")
                            target["failed"].append(lecture_title)
                elif self.downloader.download_lecture(
                    parsed_lecture,
                    lecture_path,
                    chapter_dir,
                    portal_name=self.portal_name,
                    course_id=self.course_id,
                ):
                    target["downloaded"] += 1
                else:
                    target["failed"].append(lecture_title)

        subtitles = parsed_lecture.get("subtitles")
        if self.config.download_captions and subtitles and lecture_extension is None:
            self.logger.info(f"Processing {len(subtitles)} caption(s)...")
            wanted_langs = {part.strip() for part in str(self.lang or "").split(",") if part.strip()}
            matching = [s for s in subtitles if "all" in wanted_langs or s.get("language") in wanted_langs]
            if matching:
                self.control.emit(Activity(step="captions"))
            for subtitle in matching:
                lang = subtitle.get("language")
                if not self.downloader.download_caption(subtitle, lecture_file_name, chapter_dir):
                    target["failed"].append(f"{lecture_title} (caption: {lang})")

        if self.config.download_assets:
            assets = parsed_lecture.get("assets") or []
            self.logger.info(f"    > Processing {len(assets)} asset(s) for lecture...")
            if any(
                a.get("type") in ("audio", "e-book", "file", "presentation", "ebook", "source_code") for a in assets
            ):
                self.control.emit(Activity(step="files"))

            for asset in assets:
                asset_type = asset.get("type")
                file_path = sanitize_filename(asset.get("filename") or "")
                download_url = asset.get("download_url")

                if asset_type == "article":
                    if not self.config.skip_lectures:
                        continue
                    article_path = chapter_dir / f"{sanitize_filename(lecture_title)}.html"
                    if article_path.is_file():
                        self.logger.info("    > Article '%s' is already downloaded", raw_title)
                        continue
                    try:
                        if asset.get("body"):
                            write_article(article_path, raw_title, asset["body"])
                        else:
                            self.logger.warning("    > Article '%s' has no content, skipping it", raw_title)
                    except OSError as e:
                        self.logger.error(f"    > Failed to write html file: {e}")
                elif asset_type == "video":
                    self.logger.warning(
                        "If you're seeing this message, that means that you reached a secret area that I haven't finished! jk I haven't implemented handling for this asset type, please report this at https://github.com/Puyodead1/udemy-downloader/issues so I can add it. When reporting, please provide the following information: "
                    )
                    self.logger.warning("AssetType: Video; AssetData: %s", asset)
                elif asset_type in ("audio", "e-book", "file", "presentation", "ebook", "source_code"):
                    try:
                        if not file_path:
                            self.logger.warning("    > An asset has no file name, skipping it")
                            continue
                        if is_downloaded(chapter_dir / file_path):
                            self.logger.info("    > Asset '%s' is already downloaded, skipping...", file_path)
                            continue
                        aria_kwargs = {"aria2c": self.config.aria2c_path}
                        if self.config.max_download_rate:
                            aria_kwargs["max_rate"] = self.config.max_download_rate
                        ret_code = download_aria(download_url, chapter_dir, file_path, **aria_kwargs)
                        self.logger.debug(f"      > Download return code: {ret_code}")
                    except Cancelled:
                        raise
                    except Exception:
                        self.logger.exception("> Error downloading asset")
                        target["failed"].append(f"{lecture_title} (asset: {file_path})")
                elif asset_type == "external_link":
                    write_external_link(chapter_dir, file_path, download_url)

    def log_summary(self) -> None:
        failed = self.summary["failed"]
        protected = self.summary["skipped_protected"]
        self.logger.info(
            "> Finished: %d downloaded, %d already present, %d failed%s",
            self.summary["downloaded"],
            self.summary["already_present"],
            len(failed),
            f", {len(protected)} skipped (DRM protected)" if protected else "",
        )
        if failed:
            self.logger.warning("> These items failed, run the same command again to retry them:")
            for item in failed:
                self.logger.warning(f"    - {item}")
            self.logger.warning(f"> Details are in the log file: {self.log_file_path}")

    def process_quiz(self, lecture: dict, chapter_dir: Path) -> bool:
        quiz = self.api.get_quiz_with_info(self.portal_name, lecture.get("id"))
        if quiz is None:
            return False
        if quiz["_type"] == "coding-problem":
            write_coding_assignment(quiz, lecture, chapter_dir, logger=self.logger)
        else:
            write_normal_quiz(quiz, lecture, chapter_dir, logger=self.logger)
        return True

    def process_practice(self, lecture: dict, chapter_dir: Path, *, summary: dict | None = None) -> bool:
        practice = self.api.get_practice_with_info(self.portal_name, self.course_id, lecture.get("id"))
        lecture_counter = lecture.get("index")
        self.logger.info(f"  > Processing practice {lecture.get('lecture_index')}")

        components = practice.get("instructions", []) + practice.get("solutions", [])
        for component in components:
            asset = component.get("asset")
            if asset and lecture_counter:
                asset["title"] = f"{lecture_counter:03d} {asset.get('title')}"

        if self.config.download_assets:
            for component in components:
                asset = component.get("asset")
                if asset:
                    self._download_practice_asset(lecture, asset, chapter_dir, summary=summary)

        write_practice(practice, lecture, chapter_dir)
        return True

    def _download_practice_asset(
        self, lecture: dict, asset: dict, chapter_dir: Path, *, summary: dict | None = None
    ) -> None:
        target = self.summary if summary is None else summary
        asset_id = asset.get("id")
        filename = sanitize_filename(asset.get("title") or "")
        try:
            if (asset.get("asset_type") or "").lower() == "video":
                download_url = self.api.get_practice_video_url(self.portal_name, asset_id)
                if not download_url:
                    return
                if not filename.lower().endswith(".mp4"):
                    filename += ".mp4"
            else:
                download_url = self.api.get_practice_asset_url(self.portal_name, lecture.get("id"), asset_id)
                if not download_url:
                    return

            if is_downloaded(chapter_dir / filename):
                self.logger.info(f"    > Practice asset '{filename}' already downloaded")
                return
            aria_kwargs = {"aria2c": self.config.aria2c_path}
            if self.config.max_download_rate:
                aria_kwargs["max_rate"] = self.config.max_download_rate
            ret_code = download_aria(download_url, chapter_dir, filename, **aria_kwargs)
            self.logger.debug(f"      > Download return code: {ret_code}")
        except Cancelled:
            raise
        except Exception:
            self.logger.exception("    > Error downloading practice asset")
            target["failed"].append(f"{lecture.get('lecture_title')} (practice asset: {filename})")

    def process_role_play(self, lecture: dict, chapter_dir: Path) -> bool:
        lecture_index = lecture.get("lecture_index")
        self.logger.info(f"  > Processing role play {lecture_index}")
        role_play = self.api.fetch_role_play(
            self.portal_name, self.course_slug, lecture.get("id"), bearer_token=self.config.bearer_token
        )
        if not role_play:
            self.logger.warning(f"  > Could not extract role play for {lecture_index}.")
            return False
        write_role_play(role_play, lecture, chapter_dir)
        return True

    def load_keys(self) -> None:
        if self.key_file_path.is_dir():
            # Docker creates a folder with this name when the keyfile doesn't exist on the host
            raise KeyfileError(
                f"'{self.key_file_path}' is a folder, not a file. Remove the folder and create the file, e.g. by copying keyfile.example.json."
            )
        if self.key_file_path.exists():
            try:
                with self.key_file_path.open("r", encoding="utf8") as keyfile:
                    loaded = json.loads(keyfile.read())
            except ValueError as error:
                raise KeyfileError(f"The keyfile '{self.key_file_path}' isn't valid JSON: {error}") from error
            except OSError as error:
                raise KeyfileError(f"Could not read the keyfile '{self.key_file_path}': {error}") from error
            if not isinstance(loaded, dict):
                raise KeyfileError(
                    f"The keyfile '{self.key_file_path}' must contain a JSON object of key ids and keys"
                )
            # mutate in place so self.downloader.keys keeps the same reference
            self.keys.clear()
            self.keys.update(loaded)
        elif not self.device:
            self.logger.warning("> Keyfile not found, you may not be able to decrypt DRM content.")

    def save_keys(self) -> None:
        self.logger.debug("> Saving keys to keyfile...")
        content = json.dumps(self.keys)
        tmp_path = self.key_file_path.with_name(self.key_file_path.name + ".tmp")
        try:
            tmp_path.write_text(content, encoding="utf8")
            if self.key_file_path.exists():
                shutil.copymode(self.key_file_path, tmp_path)
            os.replace(tmp_path, self.key_file_path)
        except OSError:
            # a single file mounted into a container (docker) can't be replaced, so write into it instead
            tmp_path.unlink(missing_ok=True)
            self.key_file_path.write_text(content, encoding="utf8")
