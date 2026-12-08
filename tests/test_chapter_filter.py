import pytest

from udemy_downloader.utils import parse_chapter_filter


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1", {1}),
        ("1,3,5", {1, 3, 5}),
        ("3-5", {3, 4, 5}),
        ("4-4", {4}),
        ("1,3-5,7,9-11", {1, 3, 4, 5, 7, 9, 10, 11}),
        (" 1 , 3 - 5 , 7 ", {1, 3, 4, 5, 7}),
        ("1,2-4,3-5,4", {1, 2, 3, 4, 5}),
    ],
)
def test_parse_chapter_filter_valid(raw, expected):
    assert parse_chapter_filter(raw) == expected


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        ("5-3", "start is after the end"),
        ("1,10-2,3", "start is after the end"),
        ("3-5-7", "invalid chapter range"),
        ("3-", "invalid chapter range"),
        ("-5", "invalid chapter range"),
        ("a-b", "invalid chapter range"),
        ("abc", "invalid chapter number"),
        ("", "invalid chapter number"),
        ("1,,3", "invalid chapter number"),
        ("1.5", "invalid chapter number"),
    ],
)
def test_parse_chapter_filter_invalid(raw, message):
    with pytest.raises(ValueError, match=message):
        parse_chapter_filter(raw)
