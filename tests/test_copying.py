"""Tests for `copying_exercises.json`: every language has a passage or a recorded reason."""

from __future__ import annotations

import copy
import html
import json
import re
from importlib import resources

import pytest

from hand_script.copying import (
    CopyingError,
    copying_passages,
    load_copying_exercises,
    parse_copying_exercises,
)
from hand_script.curriculum import load_language_map
from hand_script.etymology import load_lexical_network
from hand_script.practice import render_practice_sheet


def _raw() -> dict:
    text = (
        resources.files("hand_script.data")
        .joinpath("copying_exercises.json")
        .read_text(encoding="utf-8")
    )
    return json.loads(text)


def test_every_language_has_a_passage_or_a_reason() -> None:
    languages = {lang.id for lang in load_language_map().languages}
    opening = {p.language for p in load_lexical_network().passages}
    entries = load_copying_exercises()
    covered = {e.language for e in entries}
    assert covered | opening == languages
    assert not covered & opening
    assert len(covered) == len(entries)
    for entry in entries:
        assert (entry.passage is None) != (entry.reason == "")


def test_passages_are_cited_public_domain_with_url_and_edition() -> None:
    entries = [e for e in load_copying_exercises() if e.passage]
    assert len(entries) >= 3
    for entry in entries:
        p = entry.passage
        assert p is not None
        assert p["url"].startswith("https://")
        assert p["edition"].strip()
        assert p["public_domain"] == "public-domain"


def test_an_entry_with_neither_passage_nor_reason_fails() -> None:
    raw = _raw()
    raw["entries"][0] = {"language": raw["entries"][0]["language"]}
    with pytest.raises(CopyingError, match="exactly one"):
        parse_copying_exercises(raw)


def test_an_uncovered_language_fails() -> None:
    raw = _raw()
    dropped = raw["entries"].pop()["language"]
    with pytest.raises(CopyingError, match=dropped):
        parse_copying_exercises(raw)


def test_a_passage_without_url_or_edition_fails() -> None:
    for key in ("url", "edition"):
        raw = copy.deepcopy(_raw())
        entry = next(e for e in raw["entries"] if "passage" in e)
        del entry["passage"][key]
        with pytest.raises(CopyingError):
            parse_copying_exercises(raw)


def test_a_non_public_domain_passage_fails() -> None:
    raw = copy.deepcopy(_raw())
    entry = next(e for e in raw["entries"] if "passage" in e)
    entry["passage"]["public_domain"] = "needs-verification"
    with pytest.raises(CopyingError, match="public-domain"):
        parse_copying_exercises(raw)


def test_a_language_with_an_opening_passage_is_rejected() -> None:
    raw = copy.deepcopy(_raw())
    raw["entries"].append({"language": "latin", "reason": "x"})
    with pytest.raises(CopyingError, match="already has an opening"):
        parse_copying_exercises(raw)


def test_practice_sheet_carries_every_recorded_passage_and_its_source() -> None:
    page = render_practice_sheet()
    for p in copying_passages():
        assert p.text in page
        assert p.ref in page
        assert p.source.split(". ")[-1] in page
    assert f"<strong>Passages:</strong> {8 + len(copying_passages())}" in page


def test_square_grid_passage_gets_a_box_for_every_character() -> None:
    page = render_practice_sheet(["KOJIKI.YUHODO.1"])
    text = next(p.text for p in copying_passages() if p.ref == "KOJIKI.YUHODO.1")
    traced = re.findall(r'fill="#cac6be">([^<]*)</text>', page)
    assert "".join(traced) == text


def test_a_long_passage_is_traced_over_several_lines_broken_between_words() -> None:
    page = render_practice_sheet()
    traced = re.findall(r'fill="#c8c4bc">([^<]*)</text>', page)
    for p in copying_passages():
        if p.script != "latin":
            continue
        assert p.text not in traced or len(p.text) <= 48
        rows = [t for t in traced if html.unescape(t) in p.text]
        assert " ".join(html.unescape(t) for t in rows).startswith(p.text.split(" ")[0])
        assert all(len(html.unescape(t)) <= 48 for t in rows)
        assert set(p.text.split()) <= set(" ".join(map(html.unescape, rows)).split())
