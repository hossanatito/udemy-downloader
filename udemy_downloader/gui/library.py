"""
Persistent course history, watch progress, offline library scanner, and a local HTTP Range media server
for watching downloaded Udemy courses directly inside YouDemall Offline.
"""

from __future__ import annotations

import base64
import json
import logging
import mimetypes
import re
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

from udemy_downloader.constants import LOGGER_NAME
from udemy_downloader.gui.settings import data_dir

logger = logging.getLogger(f"{LOGGER_NAME}.gui")

VIDEO_EXTENSIONS = {".mp4", ".mkv", ".webm", ".m4v"}
ARTICLE_EXTENSIONS = {".html", ".htm"}
CAPTION_EXTENSIONS = {".vtt", ".srt"}
IGNORED_EXTENSIONS = {".aria2", ".part", ".tmp"}

_SRT_TIMESTAMP_RE = re.compile(r"(\d{2}:\d{2}:\d{2}),(\d{3})")
_CUE_TIME_RE = re.compile(
    r"(?:(\d{1,2}):)?(\d{2}):(\d{2})[.,](\d{3})\s*-->\s*(?:(\d{1,2}):)?(\d{2}):(\d{2})[.,](\d{3})"
)
_TAG_RE = re.compile(r"<[^>]+>")
_NATURAL_SPLIT_RE = re.compile(r"(\d+)")


def _natural_key(text: str) -> list[int | str]:
    return [int(part) if part.isdigit() else part.lower() for part in _NATURAL_SPLIT_RE.split(text)]


# the downloader names chapter folders "01 - Introduction" (parser.py)
_CHAPTER_FOLDER_RE = re.compile(r"^\d+\s*-\s+\S")


def _looks_like_course(folder: Path) -> bool:
    """A folder whose subfolders are numbered chapters, as the downloader writes a course."""
    try:
        return any(child.is_dir() and _CHAPTER_FOLDER_RE.match(child.name) for child in folder.iterdir())
    except OSError:
        return False


def _pretty_folder_name(name: str) -> str:
    cleaned = re.sub(r"^\d+\s*-\s*", "", name).strip()
    if "-" in cleaned and " " not in cleaned:
        cleaned = cleaned.replace("-", " ").strip().title()
    return cleaned or name


def _caption_language_from_name(video_stem: str, caption_path: Path) -> str:
    """Extract language tag from '<video_stem>.<lang>.vtt' or '<video_stem>.<lang>.srt'."""
    name = caption_path.stem  # without .vtt / .srt
    if name == video_stem:
        return "default"
    if name.startswith(video_stem + "."):
        suffix = name[len(video_stem) + 1 :].strip()
        if suffix:
            return suffix
    return "default"


def srt_to_webvtt(content: str) -> str:
    """Convert SubRip (.srt) text into WebVTT so HTML5 <track> elements can render it."""
    text = content.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    converted = _SRT_TIMESTAMP_RE.sub(r"\1.\2", text)
    if not converted.lstrip().startswith("WEBVTT"):
        converted = "WEBVTT\n\n" + converted
    return converted


def _hms_to_seconds(hours: str | None, minutes: str, seconds: str, millis: str) -> float:
    return int(hours or 0) * 3600 + int(minutes) * 60 + int(seconds) + int(millis) / 1000.0


def parse_transcript_cues(path: str | Path) -> list[dict]:
    """Parse a .vtt or .srt caption file into structured [{start, end, text}] cues."""
    try:
        raw = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    text = raw.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    cues: list[dict] = []
    blocks = re.split(r"\n{2,}", text)
    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if not lines:
            continue
        match = None
        time_idx = -1
        for idx, line in enumerate(lines):
            m = _CUE_TIME_RE.search(line)
            if m:
                match = m
                time_idx = idx
                break
        if match is None:
            continue
        start = _hms_to_seconds(match.group(1), match.group(2), match.group(3), match.group(4))
        end = _hms_to_seconds(match.group(5), match.group(6), match.group(7), match.group(8))
        cue_lines = lines[time_idx + 1 :]
        body = _TAG_RE.sub("", " ".join(cue_lines)).strip()
        if body:
            cues.append({"start": round(start, 2), "end": round(end, 2), "text": body})
    return cues


def format_timestamp(seconds: float) -> str:
    total = max(0, int(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def course_id_for(url: str | None = None, folder: str | Path | None = None, title: str | None = None) -> str:
    """Stable identifier for a course based on its URL slug, folder name, or title."""
    if url:
        parsed = urlparse(url)
        parts = [part for part in parsed.path.split("/") if part]
        if "course" in parts:
            idx = parts.index("course")
            if idx + 1 < len(parts):
                return parts[idx + 1].lower()
    if folder:
        return Path(folder).name.lower()
    if title:
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
        if slug:
            return slug
    return f"course-{int(time.time() * 1000)}"


class CourseHistoryStore:
    """Persists downloaded/queued course metadata in courses.json."""

    def __init__(self, path: Path | None = None):
        self.path = path or data_dir() / "courses.json"
        self._lock = threading.Lock()
        self._courses: list[dict] = self._load()

    def _load(self) -> list[dict]:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []
        except (OSError, ValueError):
            logger.warning("Couldn't read %s, starting with empty course history", self.path, exc_info=True)
            return []
        if not isinstance(raw, list):
            return []
        cleaned = []
        changed = False
        for item in raw:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            entry = dict(item)
            # Runs that were mid-flight when the app closed are no longer running.
            if entry.get("status") in ("downloading", "queued"):
                entry["status"] = "stopped"
                changed = True
            cleaned.append(entry)
        if changed:
            self._courses = cleaned
            self._save_locked()
        return cleaned

    def _save_locked(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._courses, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def list(self) -> list[dict]:
        with self._lock:
            return [dict(item) for item in self._courses]

    def get(self, course_id: str) -> dict | None:
        with self._lock:
            for item in self._courses:
                if item.get("id") == course_id:
                    return dict(item)
            return None

    def upsert(self, record: dict) -> dict:
        now = int(time.time() * 1000)
        with self._lock:
            course_id = record["id"]
            for idx, existing in enumerate(self._courses):
                if existing.get("id") == course_id:
                    merged = {**existing, **record, "updated_at": now}
                    self._courses[idx] = merged
                    self._save_locked()
                    return dict(merged)
            entry = {"added_at": now, "updated_at": now, **record}
            self._courses.insert(0, entry)
            self._save_locked()
            return dict(entry)

    def update(self, course_id: str, **changes) -> dict | None:
        now = int(time.time() * 1000)
        with self._lock:
            for idx, existing in enumerate(self._courses):
                if existing.get("id") == course_id:
                    merged = {**existing, **changes, "updated_at": now}
                    self._courses[idx] = merged
                    self._save_locked()
                    return dict(merged)
            return None

    def remove(self, course_id: str) -> bool:
        with self._lock:
            before = len(self._courses)
            self._courses = [item for item in self._courses if item.get("id") != course_id]
            if len(self._courses) != before:
                self._save_locked()
                return True
            return False

    def clear(self) -> None:
        with self._lock:
            self._courses = []
            self._save_locked()


class WatchProgressStore:
    """Persists offline video playback positions and watched lecture flags."""

    def __init__(self, path: Path | None = None):
        self.path = path or data_dir() / "watch_progress.json"
        self._lock = threading.Lock()
        self._data: dict[str, dict] = self._load()

    def _load(self) -> dict[str, dict]:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            logger.warning("Couldn't read %s, starting with empty watch progress", self.path, exc_info=True)
            return {}
        return raw if isinstance(raw, dict) else {}

    def _save_locked(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._data, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def all(self) -> dict[str, dict]:
        with self._lock:
            return {key: dict(val) for key, val in self._data.items()}

    def get(self, course_id: str) -> dict:
        with self._lock:
            entry = self._data.get(course_id)
            return dict(entry) if isinstance(entry, dict) else {}

    def save_progress(
        self,
        course_id: str,
        lecture_id: str,
        position: float,
        duration: float,
        watched: bool | None = None,
    ) -> dict:
        now = int(time.time() * 1000)
        with self._lock:
            entry = self._data.get(course_id)
            if not isinstance(entry, dict):
                entry = {"last_lecture": None, "last_watched_at": 0, "positions": {}, "watched": []}
            positions = dict(entry.get("positions") or {})
            watched_set = set(entry.get("watched") or [])

            pos = max(0.0, float(position))
            dur = max(0.0, float(duration))
            positions[lecture_id] = {"position": pos, "duration": dur}

            if watched is True or (watched is None and dur > 0 and pos / dur >= 0.9):
                watched_set.add(lecture_id)
            elif watched is False:
                watched_set.discard(lecture_id)

            updated = {
                "last_lecture": lecture_id,
                "last_watched_at": now,
                "positions": positions,
                "watched": sorted(watched_set),
            }
            self._data[course_id] = updated
            self._save_locked()
            return dict(updated)


class NotesStore:
    """Persists timestamped study notes and bookmarks per course and lecture in notes.json."""

    def __init__(self, path: Path | None = None):
        self.path = path or data_dir() / "notes.json"
        self._lock = threading.Lock()
        self._data: dict[str, dict[str, list[dict]]] = self._load()

    def _load(self) -> dict[str, dict[str, list[dict]]]:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            logger.warning("Couldn't read %s, starting with empty notes", self.path, exc_info=True)
            return {}
        return raw if isinstance(raw, dict) else {}

    def _save_locked(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._data, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def get_course_notes(self, course_id: str) -> dict[str, list[dict]]:
        with self._lock:
            course_map = self._data.get(course_id)
            if not isinstance(course_map, dict):
                return {}
            return {
                lec_id: [dict(n) for n in notes] for lec_id, notes in course_map.items() if isinstance(notes, list)
            }

    def add_note(self, course_id: str, lecture_id: str, timestamp: float, text: str) -> dict:
        clean = (text or "").strip()
        note = {
            "id": secrets.token_hex(6),
            "timestamp": round(max(0.0, float(timestamp)), 2),
            "text": clean,
            "created_at": int(time.time() * 1000),
        }
        with self._lock:
            course_map = self._data.setdefault(course_id, {})
            notes = list(course_map.get(lecture_id) or [])
            notes.append(note)
            notes.sort(key=lambda item: (item.get("timestamp", 0), item.get("created_at", 0)))
            course_map[lecture_id] = notes
            self._save_locked()
        return dict(note)

    def delete_note(self, course_id: str, lecture_id: str, note_id: str) -> bool:
        with self._lock:
            course_map = self._data.get(course_id)
            if not isinstance(course_map, dict) or lecture_id not in course_map:
                return False
            before = len(course_map[lecture_id])
            course_map[lecture_id] = [n for n in course_map[lecture_id] if n.get("id") != note_id]
            if len(course_map[lecture_id]) == before:
                return False
            if not course_map[lecture_id]:
                course_map.pop(lecture_id, None)
            self._save_locked()
            return True

    def export_markdown(self, course_id: str, course_title: str) -> str:
        notes_by_lecture = self.get_course_notes(course_id)
        lines = [f"# {course_title} - Study Notes", ""]
        if not notes_by_lecture:
            lines.append("_No notes yet._")
            return "\n".join(lines)
        for lecture_id in sorted(notes_by_lecture, key=_natural_key):
            lecture_name = lecture_id.rsplit("/", 1)[-1]
            lecture_name = re.sub(r"\.[^.]+$", "", lecture_name)
            lines.append(f"## {lecture_name}")
            lines.append("")
            for note in notes_by_lecture[lecture_id]:
                ts = format_timestamp(note.get("timestamp", 0))
                lines.append(f"- **[{ts}]** {note.get('text', '')}")
            lines.append("")
        return "\n".join(lines).rstrip() + "\n"


def _scan_course_folder(
    course_dir: Path,
    history_entry: dict | None,
    progress_by_course: dict[str, dict],
) -> dict | None:
    """Inspect a single course directory for chapters, videos, HTML articles/quizzes, captions, and resources."""
    if not course_dir.is_dir():
        return None

    chapters: list[dict] = []
    total_bytes = 0

    def collect_chapter(directory: Path, chapter_title: str, chapter_index: int) -> dict | None:
        nonlocal total_bytes
        try:
            entries = sorted(directory.iterdir(), key=lambda p: _natural_key(p.name))
        except OSError:
            return None
        files = [p for p in entries if p.is_file() and not p.name.startswith(".")]
        if not files:
            return None

        caption_files = [p for p in files if p.suffix.lower() in CAPTION_EXTENSIONS]
        lectures = []
        resources = []

        for item in files:
            ext = item.suffix.lower()
            if ext in CAPTION_EXTENSIONS or ext in IGNORED_EXTENSIONS:
                continue
            try:
                size = item.stat().st_size
            except OSError:
                size = 0
            if size == 0:
                continue

            if ext in VIDEO_EXTENSIONS:
                total_bytes += size
                stem = item.stem
                captions = []
                seen_langs: set[str] = set()
                # Prefer .vtt over .srt when both exist for the same language
                matching_captions = sorted(
                    (c for c in caption_files if c.stem == stem or c.stem.startswith(stem + ".")),
                    key=lambda c: (0 if c.suffix.lower() == ".vtt" else 1, c.name.lower()),
                )
                for caption in matching_captions:
                    lang = _caption_language_from_name(stem, caption)
                    if lang in seen_langs:
                        continue
                    seen_langs.add(lang)
                    captions.append(
                        {"lang": lang, "label": lang.upper() if len(lang) <= 3 else lang, "path": str(caption)}
                    )
                rel_id = str(item.relative_to(course_dir)).replace("\\", "/")
                lectures.append(
                    {
                        "id": rel_id,
                        "title": stem,
                        "kind": "video",
                        "path": str(item),
                        "size_bytes": size,
                        "captions": captions,
                    }
                )
            elif ext in ARTICLE_EXTENSIONS:
                total_bytes += size
                rel_id = str(item.relative_to(course_dir)).replace("\\", "/")
                lectures.append(
                    {
                        "id": rel_id,
                        "title": item.stem,
                        "kind": "article",
                        "path": str(item),
                        "size_bytes": size,
                        "captions": [],
                    }
                )
            else:
                total_bytes += size
                resources.append(
                    {
                        "name": item.name,
                        "path": str(item),
                        "ext": ext.lstrip(".").upper() or "FILE",
                        "size_bytes": size,
                    }
                )

        if not lectures:
            return None
        return {"index": chapter_index, "title": chapter_title, "lectures": lectures, "resources": resources}

    try:
        subdirs = sorted((p for p in course_dir.iterdir() if p.is_dir()), key=lambda p: _natural_key(p.name))
    except OSError:
        subdirs = []

    chapter_idx = 1
    root_chapter = collect_chapter(course_dir, "Lectures", chapter_idx)
    if root_chapter:
        chapters.append(root_chapter)
        chapter_idx += 1

    for subdir in subdirs:
        chapter = collect_chapter(subdir, _pretty_folder_name(subdir.name), chapter_idx)
        if chapter:
            chapters.append(chapter)
            chapter_idx += 1

    lecture_count = sum(len(ch["lectures"]) for ch in chapters)
    if lecture_count == 0:
        return None

    cid = history_entry["id"] if history_entry else course_id_for(folder=course_dir)
    progress = progress_by_course.get(cid) or {}
    watched_ids = set(progress.get("watched") or [])
    positions = progress.get("positions") or {}
    watched_count = sum(1 for ch in chapters for lec in ch["lectures"] if lec["id"] in watched_ids)
    last_watched_at = int(progress.get("last_watched_at") or 0)

    try:
        mtime = int(course_dir.stat().st_mtime * 1000)
    except OSError:
        mtime = 0

    return {
        "id": cid,
        "title": (history_entry or {}).get("title") or _pretty_folder_name(course_dir.name),
        "url": (history_entry or {}).get("url") or "",
        "image": (history_entry or {}).get("image"),
        "folder": str(course_dir),
        "chapters": chapters,
        "lecture_count": lecture_count,
        "watched_count": watched_count,
        "total_bytes": total_bytes,
        "last_lecture": progress.get("last_lecture"),
        "last_watched_at": last_watched_at,
        "watched": sorted(watched_ids),
        "positions": positions,
        "updated_at": int((history_entry or {}).get("updated_at") or mtime),
    }


def search_library_transcripts(courses: list[dict], query: str, limit: int = 40) -> list[dict]:
    """Search lecture titles and caption transcripts across all offline library courses."""
    needle = (query or "").strip().lower()
    if len(needle) < 2:
        return []
    hits: list[dict] = []
    for course in courses:
        for chapter in course.get("chapters") or []:
            for lecture in chapter.get("lectures") or []:
                if needle in (lecture.get("title") or "").lower():
                    hits.append(
                        {
                            "course_id": course["id"],
                            "course_title": course["title"],
                            "lecture_id": lecture["id"],
                            "lecture_title": lecture["title"],
                            "chapter_title": chapter["title"],
                            "timestamp": 0.0,
                            "snippet": lecture["title"],
                            "match_in": "title",
                        }
                    )
                    if len(hits) >= limit:
                        return hits
                for caption in lecture.get("captions") or []:
                    cues = parse_transcript_cues(caption["path"])
                    matched_for_lecture = 0
                    for cue in cues:
                        if needle in cue["text"].lower():
                            hits.append(
                                {
                                    "course_id": course["id"],
                                    "course_title": course["title"],
                                    "lecture_id": lecture["id"],
                                    "lecture_title": lecture["title"],
                                    "chapter_title": chapter["title"],
                                    "timestamp": cue["start"],
                                    "snippet": cue["text"],
                                    "match_in": "transcript",
                                }
                            )
                            matched_for_lecture += 1
                            if len(hits) >= limit or matched_for_lecture >= 3:
                                break
                    if len(hits) >= limit:
                        return hits
                    if matched_for_lecture > 0:
                        break  # avoid duplicate hits across multiple language tracks
    return hits


def scan_library(
    roots: list[Path],
    history: list[dict],
    progress_by_course: dict[str, dict],
) -> list[dict]:
    """Scan download roots and tracked course folders to build the offline watch library."""
    history_by_folder: dict[Path, dict] = {}
    candidate_dirs: list[Path] = []
    seen: set[Path] = set()

    for entry in history:
        folder = entry.get("folder")
        if not folder:
            continue
        path = Path(folder)
        try:
            resolved = path.resolve()
        except OSError:
            continue
        history_by_folder[resolved] = entry
        if resolved.is_dir() and resolved not in seen:
            seen.add(resolved)
            candidate_dirs.append(resolved)

    course_folders = set(history_by_folder)

    def inside_a_course(path: Path) -> bool:
        """A chapter (or deeper) folder of a known course, which must never become a course of its own."""
        return any(path != course and path.is_relative_to(course) for course in course_folders)

    for root in roots:
        if not root.is_dir():
            continue
        try:
            root = root.resolve()
        except OSError:
            continue
        if inside_a_course(root):
            continue
        # A root that is itself a course (a tracked course folder, or an added folder holding "01 - ..." chapter
        # folders) is one course; its subfolders are its chapters, not more courses.
        if root in course_folders or _looks_like_course(root):
            course_folders.add(root)
            if root not in seen:
                seen.add(root)
                candidate_dirs.append(root)
            continue
        try:
            children = sorted((p for p in root.iterdir() if p.is_dir()), key=lambda p: _natural_key(p.name))
        except OSError:
            continue
        for child in children:
            if child.name.startswith(".") or _CHAPTER_FOLDER_RE.match(child.name):
                continue
            try:
                resolved = child.resolve()
            except OSError:
                continue
            if resolved not in seen and not inside_a_course(resolved):
                seen.add(resolved)
                candidate_dirs.append(resolved)

    # an added folder found above can still sit inside another course found the same way
    candidate_dirs = [folder for folder in candidate_dirs if not inside_a_course(folder)]

    courses: list[dict] = []
    for folder in candidate_dirs:
        scanned = _scan_course_folder(folder, history_by_folder.get(folder), progress_by_course)
        if scanned:
            courses.append(scanned)

    courses.sort(key=lambda item: (item["last_watched_at"], item["updated_at"]), reverse=True)
    return courses


class MediaServer:
    """
    Local-only HTTP server with byte-range streaming and .srt -> WebVTT conversion.
    Only serves files inside registered root directories and requires a per-session token.
    """

    def __init__(self, allowed_roots: list[Path] | None = None):
        self._token = secrets.token_urlsafe(24)
        self._lock = threading.Lock()
        self._roots: list[Path] = []
        if allowed_roots:
            self.set_roots(allowed_roots)
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self.port: int = 0

    def set_roots(self, roots: list[Path]) -> None:
        resolved: list[Path] = []
        for root in roots:
            try:
                r = Path(root).resolve()
                if r not in resolved:
                    resolved.append(r)
            except OSError:
                continue
        with self._lock:
            self._roots = resolved

    def _is_allowed(self, target: Path) -> bool:
        try:
            resolved = target.resolve()
        except OSError:
            return False
        if not resolved.is_file():
            return False
        with self._lock:
            roots = list(self._roots)
        for root in roots:
            try:
                resolved.relative_to(root)
                return True
            except ValueError:
                continue
        return False

    def start(self) -> int:
        if self._server is not None:
            return self.port

        media_server = self

        class _Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format: str, *args) -> None:  # noqa: A002
                return  # keep logs quiet during video seeking

            def _send_cors(self) -> None:
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, HEAD, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Range")

            def do_OPTIONS(self) -> None:  # noqa: N802
                self.send_response(204)
                self._send_cors()
                self.send_header("Content-Length", "0")
                self.end_headers()

            def do_HEAD(self) -> None:  # noqa: N802
                self._handle(head_only=True)

            def do_GET(self) -> None:  # noqa: N802
                self._handle(head_only=False)

            def _handle(self, *, head_only: bool) -> None:
                parsed = urlparse(self.path)
                if parsed.path != "/media":
                    self.send_error(404)
                    return
                params = parse_qs(parsed.query)
                token = (params.get("token") or [""])[0]
                if not secrets.compare_digest(token, media_server._token):
                    self.send_error(403)
                    return
                encoded_path = (params.get("path") or [""])[0]
                if not encoded_path:
                    self.send_error(400)
                    return
                try:
                    padding = "=" * (-len(encoded_path) % 4)
                    raw_path = base64.urlsafe_b64decode(encoded_path + padding).decode("utf-8")
                except Exception:
                    self.send_error(400)
                    return
                target = Path(raw_path)
                if not media_server._is_allowed(target):
                    self.send_error(403)
                    return

                ext = target.suffix.lower()
                if ext == ".srt":
                    try:
                        vtt = srt_to_webvtt(target.read_text(encoding="utf-8", errors="replace")).encode("utf-8")
                    except OSError:
                        self.send_error(404)
                        return
                    self.send_response(200)
                    self._send_cors()
                    self.send_header("Content-Type", "text/vtt; charset=utf-8")
                    self.send_header("Content-Length", str(len(vtt)))
                    self.end_headers()
                    if not head_only:
                        try:
                            self.wfile.write(vtt)
                        except (BrokenPipeError, ConnectionResetError):
                            pass
                    return

                if ext == ".vtt":
                    content_type = "text/vtt; charset=utf-8"
                elif ext in ARTICLE_EXTENSIONS:
                    content_type = "text/html; charset=utf-8"
                else:
                    content_type = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
                try:
                    file_size = target.stat().st_size
                except OSError:
                    self.send_error(404)
                    return

                range_header = self.headers.get("Range")
                start, end = 0, file_size - 1
                status = 200
                if range_header and range_header.startswith("bytes="):
                    spec = range_header[6:].split(",", 1)[0].strip()
                    low, _, high = spec.partition("-")
                    try:
                        if low == "":
                            length = int(high)
                            start = max(0, file_size - length)
                            end = file_size - 1
                        else:
                            start = int(low)
                            end = int(high) if high else file_size - 1
                        if start < 0 or end >= file_size or start > end:
                            self.send_response(416)
                            self._send_cors()
                            self.send_header("Content-Range", f"bytes */{file_size}")
                            self.send_header("Content-Length", "0")
                            self.end_headers()
                            return
                        status = 206
                    except ValueError:
                        start, end, status = 0, file_size - 1, 200

                length = max(0, end - start + 1) if file_size > 0 else 0
                self.send_response(status)
                self._send_cors()
                self.send_header("Content-Type", content_type)
                self.send_header("Accept-Ranges", "bytes")
                if status == 206:
                    self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
                self.send_header("Content-Length", str(length))
                self.end_headers()
                if head_only or length == 0:
                    return
                try:
                    with target.open("rb") as handle:
                        handle.seek(start)
                        remaining = length
                        while remaining > 0:
                            chunk = handle.read(min(64 * 1024, remaining))
                            if not chunk:
                                break
                            self.wfile.write(chunk)
                            remaining -= len(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, name="youdemall-media", daemon=True)
        self._thread.start()
        return self.port

    def url_for(self, path: str | Path) -> str:
        port = self.start()
        encoded = base64.urlsafe_b64encode(str(path).encode("utf-8")).decode("ascii").rstrip("=")
        return f"http://127.0.0.1:{port}/media?token={quote(self._token)}&path={quote(encoded)}"

    def stop(self) -> None:
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None
            self._thread = None
