"""The Georgian and Cherokee confusables audit: computed Georgian pairs, Cherokee's gap."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hand_script import cli, confusables, paper, scripts

ROOT = Path(__file__).resolve().parents[1]
GEORGIAN_PAIRS = {frozenset("დღ"), frozenset("თო"), frozenset("მძ")}


def test_georgian_pairs_are_the_computed_closest_ones() -> None:
    data = scripts.load("georgian")
    found = confusables.stroke_pairs(data)
    assert {frozenset((a, b)) for a, b, _, _ in found} == GEORGIAN_PAIRS
    limit = confusables.LINED_LIMITS["georgian"]
    assert all(d <= limit and rel == "same shape" for _, _, d, rel in found)


def test_georgian_limit_is_tighter_than_the_cell_filling_one() -> None:
    assert confusables.LINED_LIMITS["georgian"] < confusables.SHAPE_LIMIT
    # the other lined scripts still have no computed shape pairs
    for sid in ("greek", "latin", "cyrillic", "armenian", "old-english", "italian"):
        assert sid not in confusables.LINED_LIMITS
        assert confusables.stroke_pairs(scripts.load(sid)) == ()


def test_georgian_sets_are_computed_and_name_the_limit() -> None:
    data = scripts.load("georgian")
    found = confusables.sets(data)
    assert {frozenset(s.glyphs) for s in found} == GEORGIAN_PAIRS
    for s in found:
        assert s.basis == "strokes"
        assert "limit 2 " in s.source and "Deda Ena" in s.source
    assert confusables.gap(data) == ""


def test_georgian_audit_note_says_no_taught_set_is_cited() -> None:
    note = confusables.audit(scripts.load("georgian"))
    assert "no consultable teaching table" in note
    assert "none is cited" in note
    raw = json.loads((ROOT / "src/hand_script/data/confusables.json").read_text("utf-8"))
    assert raw["scripts"]["georgian"]["sets"] == []
    assert raw["scripts"]["georgian"]["source"] == ""


def test_cherokee_reports_its_audit_status_not_an_empty_page() -> None:
    data = scripts.load("cherokee")
    assert confusables.sets(data) == []
    gap = confusables.gap(data)
    assert "0 of 86 signs drawn" in gap and "none is cited" in gap
    assert gap == confusables.audit(data)
    assert gap.split(":")[0] in confusables.tell_apart_sheet(data)
    assert gap in confusables.format_sets(data)


@pytest.mark.parametrize("sid", ["georgian", "cherokee"])
@pytest.mark.parametrize("fmt", ["a4", "letter"])
def test_sheets_are_deterministic_and_pass_the_paper_audit(sid: str, fmt: str) -> None:
    data = scripts.load(sid)
    for build in (
        confusables.tell_apart_sheet,
        confusables.minimal_pairs_sheet,
    ):
        page = build(data)
        assert page == build(data)
        assert paper.audit(paper.apply(page, fmt), fmt) == []


def test_cli_json_carries_the_audit(capsys) -> None:
    for sid, n in (("georgian", 3), ("cherokee", 0)):
        assert cli.main(["confusables", sid, "--json"]) == 0
        doc = json.loads(capsys.readouterr().out)
        assert len(doc["sets"]) == n and doc["audit"]
