import json

from udemy_downloader.utils import extract_role_play


def test_extract_role_play_from_nextjs_fixture(load_fixture):
    html = load_fixture("role_play_page.html")

    result = extract_role_play(html)

    assert result == {
        "scenario": "Walk through the Q3 roadmap — Café\nwith your client.",
        "learnerRole": "Project Lead",
        "meeting": {
            "title": "Quarterly Roadmap Review",
            "goalsList": ["Align on scope", "Confirm launch date"],
        },
        "aiCharacter": {
            "name": "Alex",
            "role": "Stakeholder",
            "details": "Prefers brief, clear answers.",
        },
    }


def test_extract_role_play_leaves_unmatched_dollar_strings_unchanged():
    chunk = '1:{"scenario":"Negotiate a $500 budget","learnerRole":"Manager","note":"$missing"}\n'
    html = f"<script>self.__next_f.push([1,{json.dumps(chunk)}])</script>"

    result = extract_role_play(html)

    assert result == {
        "scenario": "Negotiate a $500 budget",
        "learnerRole": "Manager",
        "note": "$missing",
    }


def test_extract_role_play_accepts_raw_flight_payload_without_push_wrapper():
    raw_payload = 'a:"Kickoff meeting"\n1:{"scenario":"Lead the kickoff","meeting":{"title":"$a"}}\n'

    result = extract_role_play(raw_payload)

    assert result == {
        "scenario": "Lead the kickoff",
        "meeting": {"title": "Kickoff meeting"},
    }


def test_extract_role_play_requires_companion_key_with_scenario():
    chunk = '1:{"scenario":"Only a scenario field"}\n'
    html = f"<script>self.__next_f.push([1,{json.dumps(chunk)}])</script>"

    assert extract_role_play(html) is None


def test_extract_role_play_returns_none_when_absent():
    assert extract_role_play("") is None
    assert extract_role_play("<html><body><p>No flight data</p></body></html>") is None
    assert extract_role_play('<script>self.__next_f.push([1,"0:not json\\n"])</script>') is None
