import html
import json
import logging
from pathlib import Path

from pathvalidate import sanitize_filename

from udemy_downloader.constants import LOGGER_NAME

TEMPLATES_DIR = Path(__file__).parent / "templates"


def json_for_script(data) -> str:
    # escape "</" so a value containing "</script>" can't end the script tag early
    return json.dumps(data).replace("</", "<\\/")


def write_template(template_name: str, data, output_path: Path) -> None:
    page = (TEMPLATES_DIR / template_name).read_text(encoding="utf8")
    page = page.replace("__data_placeholder__", json_for_script(data))
    output_path.write_text(page, encoding="utf8")


def write_article(output_path: Path, title: str, body: str) -> None:
    page = (TEMPLATES_DIR / "article_template.html").read_text(encoding="utf8")
    page = page.replace("__title_placeholder__", html.escape(title))
    page = page.replace("__data_placeholder__", body)
    output_path.write_text(page, encoding="utf8")


def write_normal_quiz(quiz: dict, lecture: dict, chapter_dir: Path, logger: logging.Logger | None = None) -> Path:
    log = logger or logging.getLogger(LOGGER_NAME)
    lecture_title = lecture.get("lecture_title")
    lecture_index = lecture.get("lecture_index")
    lecture_path = chapter_dir / sanitize_filename(f"{lecture_title}.html")

    log.info(f"  > Processing quiz {lecture_index}")
    page = (TEMPLATES_DIR / "quiz_template.html").read_text(encoding="utf8")
    quiz_data = {
        "id": lecture["data"].get("id"),
        "title": lecture["data"].get("title"),
        "description": lecture["data"].get("description"),
        "pass_score": lecture["data"].get("pass_percent"),
        "assessments": quiz["contents"],
    }
    page = page.replace("%%TITLE%%", html.escape(lecture["data"].get("title") or ""))
    page = page.replace("%%QUIZ_JSON%%", json_for_script(quiz_data))
    lecture_path.write_text(page, encoding="utf8")
    return lecture_path


def write_coding_assignment(
    quiz: dict, lecture: dict, chapter_dir: Path, logger: logging.Logger | None = None
) -> Path:
    log = logger or logging.getLogger(LOGGER_NAME)
    lecture_title = lecture.get("lecture_title")
    lecture_index = lecture.get("lecture_index")
    lecture_path = chapter_dir / sanitize_filename(f"{lecture_title}.html")

    log.info(f"  > Processing quiz {lecture_index} (coding assignment)")
    write_template(
        "coding_assignment_template.html",
        {
            "title": lecture_title,
            "hasInstructions": quiz["hasInstructions"],
            "hasTests": quiz["hasTests"],
            "hasSolutions": quiz["hasSolutions"],
            "instructions": quiz["contents"]["instructions"],
            "tests": quiz["contents"]["tests"],
            "solutions": quiz["contents"]["solutions"],
        },
        lecture_path,
    )
    return lecture_path


def write_practice(practice: dict, lecture: dict, chapter_dir: Path) -> Path:
    lecture_title = lecture.get("lecture_title")
    lecture_path = chapter_dir / sanitize_filename(f"{lecture_title}.html")
    write_template(
        "assignment_template.html",
        {
            "title": lecture_title,
            "description": practice.get("description"),
            "estimated_duration": practice.get("estimated_duration"),
            "instructions": practice.get("instructions"),
            "solutions": practice.get("solutions"),
            "questions": practice.get("questions"),
        },
        lecture_path,
    )
    return lecture_path


def write_role_play(role_play: dict, lecture: dict, chapter_dir: Path) -> Path:
    lecture_title = lecture.get("lecture_title")
    lecture_path = chapter_dir / sanitize_filename(f"{lecture_title}.html")
    meeting = role_play.get("meeting") or {}
    character = role_play.get("aiCharacter") or {}
    write_template(
        "role_play_template.html",
        {
            "title": lecture_title,
            "scenario": role_play.get("scenario", ""),
            "learnerRole": role_play.get("learnerRole", ""),
            "meeting": {
                "title": meeting.get("title", ""),
                "goalsList": meeting.get("goalsList", []),
            },
            "aiCharacter": {
                "name": character.get("name", ""),
                "role": character.get("role", ""),
                "details": character.get("details", ""),
            },
        },
        lecture_path,
    )
    return lecture_path


def write_external_link(chapter_dir: Path, filename: str, download_url: str) -> None:
    safe_name = filename or "link"
    shortcut_name = f"{safe_name}.url"
    with (chapter_dir / shortcut_name).open(mode="w", encoding="utf8") as f:
        f.write("[InternetShortcut]\n")
        f.write(f"URL={download_url}")

    links_path = chapter_dir / "external-links.txt"
    existing: list[str] = []
    if links_path.is_file():
        with links_path.open(encoding="utf8", errors="ignore") as f:
            existing = [line.strip().lower() for line in f if line]
    if shortcut_name.lower() not in existing:
        with links_path.open(mode="a", encoding="utf8", errors="ignore") as f:
            f.write(f"\n{shortcut_name}\n{download_url}\n")
