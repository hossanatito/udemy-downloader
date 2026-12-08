import logging
import random
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from http.cookiejar import CookieJar

from curl_cffi import requests

from udemy_downloader.constants import HEADERS, LOGGER_NAME, VISIT_URL

logger = logging.getLogger(LOGGER_NAME)

MAX_RETRIES = 10
RETRY_STATUS_CODES = (429, 502, 503)
# the wait doubles with every attempt, with jitter so retries from different clients don't line up
RETRY_DELAY_BASE = 0.8
RETRY_DELAY_MAX = 30.0
# never wait longer than this, even if Retry-After asks for more
RETRY_AFTER_MAX = 120.0


class UdemyRequestError(Exception):
    """A request was rejected with an error status"""

    def __init__(self, status_code: int, reason, url: str):
        self.status_code = status_code
        self.reason = reason
        self.url = url
        super().__init__(f"{status_code} {reason}")


def _retry_after_seconds(value) -> float | None:
    """Seconds to wait from a Retry-After header (a number of seconds or an HTTP date), or None"""
    if not value:
        return None
    try:
        seconds = float(value)
    except ValueError:
        try:
            retry_at = parsedate_to_datetime(value)
        except (TypeError, ValueError):
            return None
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=timezone.utc)
        seconds = (retry_at - datetime.now(timezone.utc)).total_seconds()
    # a negative value (-1 means "never retry") falls back to the usual backoff
    return seconds if seconds >= 0 else None


def _retry_delay(attempt: int, retry_after: float | None = None) -> float:
    if retry_after is not None:
        return min(retry_after, RETRY_AFTER_MAX)
    return min(random.uniform(0, RETRY_DELAY_BASE * 2 ** (attempt - 1)), RETRY_DELAY_MAX)


class Session(object):
    def __init__(self, headers=None):
        # impersonate a real browser's TLS fingerprint to get past Cloudflare
        self._session = requests.Session(impersonate="chrome120")
        headers = dict(HEADERS if headers is None else headers)
        # the impersonated browser supplies its own User-Agent
        headers.pop("User-Agent", None)
        self._session.headers.update(headers)
        # alias the live session headers so updates are sent with requests
        self._headers = self._session.headers

    def visit(self, portal_name: str) -> bool:
        """Make a visit request to pick up the Cloudflare cookies before using the API"""
        url = VISIT_URL.format(portal_name=portal_name)
        logger.info(f"Visiting {url} to clear Cloudflare...")
        try:
            r = self._session.get(url, timeout=120)
        except requests.exceptions.RequestException as e:
            logger.error(f"Request Exception: {e}")
            return False

        if "challenge-platform" in r.text or "<title>Just a moment...</title>" in r.text:
            logger.error("Cloudflare Challenge triggered. Fingerprint failed.")
            return False
        if not r.ok:
            logger.error(f"Visit request failed: {r.status_code}")
            return False
        logger.debug("Visit request successful")
        return True

    def _set_auth_headers(self, bearer_token=""):
        # the token is sent as X-Udemy-Authorization; the caller drops the app's basic Authorization header
        self._headers["X-Udemy-Authorization"] = "Bearer {}".format(bearer_token)

    def _get(self, url, params=None):
        """GET a url, retrying rate limits, server errors, timeouts and connection errors"""
        r = None
        for attempt in range(1, MAX_RETRIES + 1):
            # a long timeout avoids "Operation timed out after 30002 milliseconds" on slow responses
            try:
                r = self._session.get(url, params=params, timeout=120)
            except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as error:
                if attempt == MAX_RETRIES:
                    raise
                delay = _retry_delay(attempt)
                logger.warning(
                    f"Request to {url} failed ({type(error).__name__}), retrying in {delay:.1f}s (attempt {attempt}/{MAX_RETRIES})..."
                )
                time.sleep(delay)
                continue

            if r.status_code not in RETRY_STATUS_CODES:
                if not r.ok:
                    logger.error(f"Failed request {url}: {r.status_code} {r.reason}")
                return r

            if attempt == MAX_RETRIES:
                logger.error(f"Failed request {url}: {r.status_code} {r.reason}")
                return r
            delay = _retry_delay(attempt, _retry_after_seconds(r.headers.get("Retry-After")))
            logger.warning(
                f"{r.status_code} {r.reason}, retrying in {delay:.1f}s (attempt {attempt}/{MAX_RETRIES})..."
            )
            time.sleep(delay)
        return r

    def _post(self, url, data, redirect=True):
        r = self._session.post(url, data=data, allow_redirects=redirect, timeout=120)
        if not r.ok:
            logger.debug(f"Response body: {r.text}")
            raise UdemyRequestError(r.status_code, r.reason, url)
        return r

    def set_cookiejar(self, cookiejar: CookieJar):
        self._session.cookies.update(cookiejar)

    def terminate(self):
        self._session.close()
