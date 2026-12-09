"""The desktop app's copy (docs/gui/copy.md) and error catalogue (docs/gui/errors.md) follow the copy rules."""

import re
from pathlib import Path

import pytest

GUI = Path(__file__).resolve().parent.parent / "docs" / "gui"

# Words a non-technical user shouldn't have to know. "cookies" is allowed only where the cookies file option is
# offered, which is for people who already know what one is.
JARGON = re.compile(r"\b(DRM|HLS|m3u8|mpd|token|ffmpeg|aria2c?|yt-dlp|cookies?|API|bearer|widevine)\b", re.I)
COOKIE_ALLOWED = {
    "sign_in.cookies_file_label",
    "sign_in.cookies_file_help",
    "browser_unreadable.next",
    "cookies_file_unreadable.what",
}
PLACEHOLDER = re.compile(r"\{\{(\w):([^}|]+)(?:\|[^}]*)?\}\}")


def _table_rows(path: Path) -> list[list[str]]:
    """Every body row of every Markdown table in the file, split into cells."""
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|") or re.match(r"^\|\s*-", line):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if cells[0] in {"Key", "Id", "Case", "Exception", "Theme"}:
            continue
        rows.append(cells)
    return rows


def copy_strings() -> dict[str, tuple[str, bool]]:
    """key -> (text, is a button)"""
    return {row[0]: (row[1], row[2] == "B") for row in _table_rows(GUI / "copy.md") if len(row) == 4}


def error_strings() -> dict[str, tuple[str, bool]]:
    """Keys "<id>.what", "<id>.next" and "<id>.button" for errors that stop a step, "<id>" for lecture reasons."""
    strings = {}
    for row in _table_rows(GUI / "errors.md"):
        if len(row) == 6:
            error_id, _where, what, next_step, button, _source = row
            strings[f"{error_id}.what"] = (what, False)
            strings[f"{error_id}.next"] = (next_step, False)
            if button:
                strings[f"{error_id}.button"] = (button, True)
        elif len(row) == 3 and not row[0].startswith("`") and "`" not in row[1]:
            strings[row[0]] = (row[1], False)
    return strings


ALL = {**copy_strings(), **error_strings()}


def test_documents_were_parsed():
    assert len(copy_strings()) > 50
    assert {"signed_out.what", "signed_out.next", "signed_out.button", "protected", "unexpected.what"} <= set(
        error_strings()
    )


@pytest.mark.parametrize("key", sorted(ALL))
def test_no_em_or_en_dashes(key):
    assert not re.search("[–—]", ALL[key][0])


@pytest.mark.parametrize("key", sorted(k for k, (_text, button) in ALL.items() if button))
def test_button_labels_are_one_to_three_words(key):
    words = ALL[key][0].split()
    assert 1 <= len(words) <= 3, ALL[key][0]


@pytest.mark.parametrize("key", sorted(ALL))
def test_no_jargon(key):
    text = ALL[key][0]
    found = {match.lower() for match in JARGON.findall(text)}
    if key in COOKIE_ALLOWED:
        found -= {"cookie", "cookies"}
    assert not found, f"{key}: {text}"


def test_every_error_that_stops_a_step_says_what_to_do_next():
    for key, (text, _button) in error_strings().items():
        if key.endswith(".next"):
            assert text, key


def test_wireframes_only_use_strings_that_exist():
    source = (GUI / "wireframes" / "source.html").read_text(encoding="utf-8")
    source = re.sub(r"<!--.*?-->", "", source, flags=re.S)
    used = [(kind, key) for kind, key in PLACEHOLDER.findall(source) if kind in "te"]
    assert used
    copy, errors = copy_strings(), error_strings()
    for kind, key in used:
        if kind == "t":
            assert key in copy, key
        else:
            assert key in errors or f"{key}.what" in errors, key
