import json
import logging
import math
import random
import re

from bs4 import BeautifulSoup
from curl_cffi import requests

from udemy_downloader.constants import (
    COLLECTION_URL,
    COURSE_SEARCH,
    COURSE_URL,
    CURRICULUM_ITEMS_PARAMS,
    CURRICULUM_ITEMS_URL,
    LECTURE_URL,
    LOGGER_NAME,
    ME_URL,
    MY_COURSES_URL,
    PRACTICE_COMPONENTS_URL,
    PRACTICE_QUESTIONS_URL,
    PRACTICE_SUPPLEMENTARY_ASSET_URL,
    PRACTICE_URL,
    PRACTICE_VIDEO_ASSET_URL,
    QUIZ_URL,
    ROLE_PLAY_URL,
    SUBSCRIPTION_COURSES_URL,
)
from udemy_downloader.errors import (
    BlockedByUdemy,
    CourseNotFound,
    InvalidCourseUrl,
    NetworkError,
    NotSignedIn,
)
from udemy_downloader.Session import Session
from udemy_downloader.utils import extract_role_play


def extract_course_name(url: str) -> tuple[str, str] | None:
    """
    @author r0oth3x49
    """
    obj = re.search(
        r"(?i)(?://(?P<portal_name>.+?).udemy.com/(?:course(/draft)*/)?(?P<name_or_id>[a-zA-Z0-9_-]+))",
        url,
    )
    if obj:
        return obj.group("portal_name"), obj.group("name_or_id")
    return None


def _elem_value_or_none(elem: dict | None, key: str):
    return elem[key] if elem and key in elem else "(None)"


class UdemyAPI:
    def __init__(self, session: Session, logger: logging.Logger | None = None):
        self.session = session
        self.logger = logger or logging.getLogger(LOGGER_NAME)

    def get_json(self, url: str, params=None):
        """GET a url and decode the json body; raises a DownloaderError if the request or decoding fails"""
        try:
            r = self.session._get(url, params)
        except requests.exceptions.RequestException as error:
            raise NetworkError(
                f"Couldn't reach Udemy: {error}. Check your internet connection and try again."
            ) from error

        auth_hint = (
            "Check that your bearer token or browser cookies are valid and that you're enrolled in this course."
        )
        try:
            data = r.json()
        except ValueError:
            # usually a login, captcha or block page instead of an API response
            self.logger.debug(f"Response body: {r.text[:1000]}")
            if r.status_code in (401, 403):
                error_type, hint = NotSignedIn, auth_hint
            else:
                error_type = BlockedByUdemy
                hint = "Udemy may be blocking the request or having problems, try again later."
            raise error_type(
                f"Udemy returned an unexpected response (HTTP {r.status_code}) for {url}. {hint}", r.status_code
            )

        if not r.ok:
            detail = data.get("detail") if isinstance(data, dict) else None
            self.logger.warning(
                f"Udemy returned HTTP {r.status_code} for {url}"
                + (f": {detail.rstrip('.')}" if detail else "")
                + (f". {auth_hint}" if r.status_code in (401, 403) else "")
            )
        return data

    def get_all_pages(self, url: str, params=None, description: str = "data") -> dict:
        """GET a paginated api url and return the first page with every page's results combined"""
        data = self.get_json(url, params)
        if not isinstance(data, dict):
            return {"results": []}
        data.setdefault("results", [])
        _next = data.get("next")
        page_size = len(data["results"]) or 1
        est_page_count = math.ceil((data.get("count") or 0) / page_size)
        page = 1
        while _next:
            page += 1
            self.logger.info(f"> Downloading {description}.. (Page {page}/{est_page_count})")
            resp = self.get_json(_next)
            _next = resp.get("next")
            results = resp.get("results")
            if results and isinstance(results, list):
                data["results"].extend(results)
        return data

    def _subscribed_courses(self, portal_name: str, course_name: str) -> list:
        url = COURSE_SEARCH.format(portal_name=portal_name, course_name=course_name)
        return self.get_json(url).get("results", [])

    def _extract_course_info_json(self, portal_name: str, course_id: str | int) -> dict:
        url = COURSE_URL.format(portal_name=portal_name, course_id=course_id)
        return self.get_json(url)

    def extract_course_content(self, portal_name: str, course_id: str | int) -> dict:
        url = CURRICULUM_ITEMS_URL.format(portal_name=portal_name, course_id=course_id)
        return self.get_all_pages(url, CURRICULUM_ITEMS_PARAMS, "course curriculum")

    @staticmethod
    def _extract_course(response: list | None, course_name: str) -> dict:
        if response:
            for entry in response:
                course_id = str(entry.get("id"))
                published_title = entry.get("published_title")
                if course_name in (published_title, course_id):
                    return entry
        return {}

    def _my_courses(self, portal_name: str) -> list:
        url = MY_COURSES_URL.format(portal_name=portal_name)
        return self.get_all_pages(url, description="your courses").get("results", [])

    def _subscription_course_enrollments(self, portal_name: str) -> list:
        # courses from a subscription plan (e.g. Personal Plan) are listed separately
        url = SUBSCRIPTION_COURSES_URL.format(portal_name=portal_name)
        return self.get_all_pages(url, description="subscription courses").get("results", [])

    def _subscribed_collection_courses(self, portal_name: str) -> list:
        url = COLLECTION_URL.format(portal_name=portal_name)
        results = self.get_json(url).get("results", [])
        return [course for collection in results for course in collection.get("courses", [])]

    def _archived_courses(self, portal_name: str) -> list:
        url = MY_COURSES_URL.format(portal_name=portal_name)
        return self.get_json(f"{url}&is_archived=true").get("results", [])

    def list_enrolled_courses(self, portal_name: str = "www") -> list[dict]:
        """Return deduplicated enrolled, subscription, collection, and archived courses for the account."""
        sources: list[tuple[str, bool, object]] = [
            ("enrolled", False, self._my_courses),
            ("subscription", False, self._subscription_course_enrollments),
            ("collection", False, self._subscribed_collection_courses),
            ("archived", True, self._archived_courses),
        ]
        by_id: dict[str, dict] = {}
        for source_name, archived, fetcher in sources:
            try:
                items = fetcher(portal_name) or []
            except Exception as error:  # noqa: BLE001 - optional buckets like Personal Plan may 403/404
                self.logger.debug("Couldn't fetch %s courses: %s", source_name, error)
                continue
            for entry in items:
                if not isinstance(entry, dict):
                    continue
                cid = entry.get("id")
                title = entry.get("title")
                if not cid or not title:
                    continue
                key = str(cid)
                if key in by_id:
                    continue
                published_title = entry.get("published_title") or key
                raw_url = entry.get("url") or f"/course/{published_title}/"
                if raw_url.startswith("http://") or raw_url.startswith("https://"):
                    full_url = raw_url
                else:
                    full_url = (
                        f"https://{portal_name}.udemy.com{raw_url if raw_url.startswith('/') else '/' + raw_url}"
                    )
                instructors = entry.get("visible_instructors") or []
                instructor = ""
                if isinstance(instructors, list) and instructors and isinstance(instructors[0], dict):
                    instructor = instructors[0].get("display_name") or instructors[0].get("title") or ""
                by_id[key] = {
                    "id": key,
                    "slug": str(published_title).lower(),
                    "title": str(title),
                    "url": full_url,
                    "image_url": entry.get("image_240x135") or entry.get("image_480x270") or None,
                    "instructor": str(instructor),
                    "completion_ratio": int(entry.get("completion_ratio") or 0),
                    "archived": archived or bool(entry.get("is_archived")),
                    "source": source_name,
                }
        return list(by_id.values())

    def _extract_subscription_course_info(self, url: str):
        course_html = self.session._get(url).text
        soup = BeautifulSoup(course_html, "lxml")
        data = soup.find("div", {"class": "ud-component--course-taking--app"})
        if not data:
            self.session.terminate()
            raise CourseNotFound(
                "Could not find course data. Possible causes are: Missing cookies.txt file, incorrect url (should end with /learn), not logged in to Udemy in specified browser, or not logged into Udemy with the correct account."
            )
        data_args = data.attrs["data-module-args"]
        data_json = json.loads(data_args)
        return data_json.get("courseId")

    def extract_course_info(
        self, url: str, is_subscription_course: bool = False
    ) -> tuple[int | str | None, str, dict]:
        parsed = extract_course_name(url)
        if not parsed:
            raise InvalidCourseUrl(f"Could not extract course name from URL: {url}")
        portal_name, course_name = parsed
        course: dict = {}

        if not is_subscription_course:
            for fetcher in (
                lambda: self._subscribed_courses(portal_name, course_name),
                lambda: self._my_courses(portal_name),
                lambda: self._subscription_course_enrollments(portal_name),
                lambda: self._subscribed_collection_courses(portal_name),
                lambda: self._archived_courses(portal_name),
            ):
                course = self._extract_course(fetcher(), course_name)
                if course:
                    break

        if not course or is_subscription_course:
            course_id = self._extract_subscription_course_info(url)
            course = self._extract_course_info_json(portal_name, course_id)

        if course:
            return course.get("id"), portal_name, course

        raise CourseNotFound(
            "Course id not found. It seems either you are not enrolled or you have to visit the course at least once"
            " while you are logged in."
        )

    def get_quiz(self, portal_name: str, quiz_id: str | int) -> list:
        url = QUIZ_URL.format(portal_name=portal_name, quiz_id=quiz_id)
        return self.get_all_pages(url).get("results", [])

    def get_account_name(self, portal_name: str) -> str:
        """The signed in account's name; raises NotSignedIn if Udemy answers for a visitor who isn't signed in."""
        data = self.get_json(ME_URL.format(portal_name=portal_name))
        if not isinstance(data, dict) or not data.get("id"):
            raise NotSignedIn(
                "Udemy doesn't recognise this sign in. Sign in again, or check your bearer token or browser cookies."
            )
        return data.get("display_name") or data.get("name") or data.get("title") or ""

    def get_quiz_with_info(self, portal_name: str, quiz_id: str | int) -> dict | None:
        resp: dict = {"_class": None, "_type": None, "contents": None}
        quiz_json = self.get_quiz(portal_name, quiz_id)
        if not quiz_json:
            self.logger.warning(f"Quiz {quiz_id} has no questions")
            return None

        is_only_one = len(quiz_json) == 1 and quiz_json[0].get("_class") == "assessment"
        is_coding_assignment = is_only_one and quiz_json[0].get("assessment_type") == "coding-problem"

        resp["_class"] = quiz_json[0].get("_class")

        if is_only_one and is_coding_assignment:
            assignment = quiz_json[0]
            prompt = assignment["prompt"]

            resp["_type"] = assignment["assessment_type"]
            resp["contents"] = {
                "instructions": _elem_value_or_none(prompt, "instructions"),
                "tests": _elem_value_or_none(prompt, "test_files"),
                "solutions": _elem_value_or_none(prompt, "solution_files"),
            }
            resp["hasInstructions"] = resp["contents"]["instructions"] != "(None)"
            resp["hasTests"] = not isinstance(resp["contents"]["tests"], str)
            resp["hasSolutions"] = not isinstance(resp["contents"]["solutions"], str)
        else:
            resp["_type"] = "normal-quiz"
            resp["contents"] = quiz_json

        return resp

    def get_practice_with_info(self, portal_name: str, course_id: str | int, practice_id: str | int) -> dict:
        def url_for(template: str, **kwargs) -> str:
            return template.format(
                portal_name=portal_name,
                practice_id=practice_id,
                course_id=course_id,
                **kwargs,
            )

        practice = self.get_json(url_for(PRACTICE_URL))
        return {
            "_class": practice.get("_class"),
            "description": practice.get("description"),
            "estimated_duration": practice.get("estimated_duration"),
            "instructions": self.get_all_pages(url_for(PRACTICE_COMPONENTS_URL, component_type="instruction")).get(
                "results", []
            ),
            "solutions": self.get_all_pages(url_for(PRACTICE_COMPONENTS_URL, component_type="solution")).get(
                "results", []
            ),
            "questions": self.get_all_pages(url_for(PRACTICE_QUESTIONS_URL)).get("results", []),
        }

    def get_practice_video_url(self, portal_name: str, asset_id: str | int) -> str | None:
        url = PRACTICE_VIDEO_ASSET_URL.format(portal_name=portal_name, asset_id=asset_id)
        media_sources = self.get_json(url).get("media_sources") or []
        mp4_sources = [source for source in media_sources if source.get("type") == "video/mp4" and source.get("src")]
        if not mp4_sources:
            self.logger.warning(f"    > No MP4 sources found for practice video asset {asset_id}")
            return None
        best = max(mp4_sources, key=lambda x: int(x.get("label") or 0))
        return best.get("src")

    def get_practice_asset_url(self, portal_name: str, practice_id: str | int, asset_id: str | int) -> str | None:
        url = PRACTICE_SUPPLEMENTARY_ASSET_URL.format(
            portal_name=portal_name,
            practice_id=practice_id,
            asset_id=asset_id,
        )
        files = (self.get_json(url).get("download_urls") or {}).get("File")
        if not files:
            self.logger.warning(f"    > No download link found for practice asset {asset_id}")
            return None
        return files[0].get("file")

    def get_media_license_token(self, portal_name: str, course_id: str | int, lecture_id: str | int) -> str:
        lecture_url = LECTURE_URL.format(
            portal_name=portal_name,
            course_id=course_id,
            lecture_id=lecture_id,
            rand=random.random(),
        )
        r = self.session._get(lecture_url)
        r.raise_for_status()
        return r.json()["asset"]["media_license_token"]

    def fetch_role_play(
        self,
        portal_name: str,
        course_slug: str,
        role_play_id: str | int,
        bearer_token: str | None = None,
    ) -> dict | None:
        # the role play is only available in the course page, which needs the access_token cookie
        cookies = self.session._session.cookies
        if bearer_token and not cookies.get("access_token"):
            cookies.set("access_token", bearer_token, domain=f"{portal_name}.udemy.com")

        url = ROLE_PLAY_URL.format(portal_name=portal_name, course_name=course_slug, role_play_id=role_play_id)
        return extract_role_play(self.session._get(url).text)
