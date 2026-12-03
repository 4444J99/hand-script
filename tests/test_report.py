"""Tests for the read-only practice report (`hand-script report`)."""

from __future__ import annotations

import json
import shutil
from datetime import date
from pathlib import Path

import pytest

from hand_script import cli, log, report

FIXTURE = Path(__file__).parent / "fixtures" / "practice-log.jsonl"
AS_OF = date(2026, 11, 30)  # a Monday, so "next week" starts 2026-12-07
KNOWN = ["arabic", "devanagari", "greek", "hebrew", "latin"]


def _report(**kw):
    return report.build_report(log.read(FIXTURE), AS_OF, known_scripts=KNOWN, **kw)


def test_totals_streaks_and_pages_from_fixture() -> None:
    r = _report()
    # The 2026-12-02 entry is after the report date and is ignored.
    assert (r.sittings, r.practice_days, r.minutes) == (11, 9, 152)
    assert (r.current_streak, r.longest_streak) == (7, 7)
    assert r.today_minutes == 15 and r.daily_minimum_met
    by = {p.script: p for p in r.scripts}
    assert set(by) == {"arabic", "devanagari", "georgian", "greek", "hebrew", "latin"}
    assert by["greek"].minutes == 105 and by["greek"].days == 7
    assert by["latin"].pages == 1.0  # 17 ruled lines = one A4 copy page
    assert by["greek"].pages == report.pages_for(280, 21) == 2.7
    assert by["devanagari"].last_practised is None and by["devanagari"].pages == 0
    assert by["hebrew"].days_since == 20


def test_stale_scripts_and_suggested_week() -> None:
    r = _report()
    assert r.stale == ("devanagari", "georgian", "hebrew")
    # Least practised: devanagari (0 min), then georgian (5 min).
    assert [d.script for d in r.plan[:6]] == ["devanagari", "georgian"] * 3
    assert r.plan[6].script == "devanagari + georgian"
    assert r.plan[0].day == date(2026, 12, 7) and r.plan[6].day == date(2026, 12, 13)
    # Recent average 127 min over 7 days -> 18.1 -> rounded up to 20 min a day.
    assert {d.minutes for d in r.plan} == {20}
    assert r.plan_minutes == 140
    assert len({d.script for d in _report(focus=3).plan[:6]}) == 3
    with pytest.raises(ValueError):
        _report(focus=0)


def test_empty_log() -> None:
    r = report.build_report([], AS_OF, known_scripts=KNOWN)
    assert (r.sittings, r.minutes, r.pages, r.current_streak) == (0, 0, 0, 0)
    assert r.stale == tuple(KNOWN)
    assert len(r.plan) == 7 and {d.minutes for d in r.plan} == {log.DAILY_MINIMUM_MINUTES}
    html = report.render_report(r)
    assert "never" in html and "<script" not in html
    assert "Practice report as of 2026-11-30" in report.format_report(r)


def test_page_is_deterministic_and_complete() -> None:
    html = report.render_report(_report())
    assert html == report.render_report(_report())
    for text in (
        "Practice report - 2026-11-30",
        "Not practised in the last 14 days",
        "devanagari, georgian, hebrew",
        "Suggested next week (140 min)",
        "Mon 07 Dec",
    ):
        assert text in html


def test_cli_reads_but_never_writes_the_log(tmp_path: Path, capsys, monkeypatch) -> None:
    log_file = tmp_path / "practice-log.jsonl"
    shutil.copy(FIXTURE, log_file)
    before = (log_file.read_bytes(), log_file.stat().st_mtime_ns)

    def no_append(*_a, **_k):
        raise AssertionError("report must not append to the log")

    monkeypatch.setattr(log, "append", no_append)
    out = tmp_path / "out" / "report.html"
    args = ["report", "--file", str(log_file), "--date", "2026-11-30", "-o", str(out)]
    assert cli.main(args) == 0
    printed = capsys.readouterr().out
    assert "not practised in the last 14 days" in printed and str(out) in printed
    assert "Suggested next week" in out.read_text(encoding="utf-8")
    assert (log_file.read_bytes(), log_file.stat().st_mtime_ns) == before

    # Refuses to write the page over the log itself.
    assert cli.main(["report", "--file", str(log_file), "-o", str(log_file)]) == 2
    capsys.readouterr()
    assert log_file.read_bytes() == before[0]

    hard_link = tmp_path / "linked-log"
    hard_link.hardlink_to(log_file)
    assert cli.main(["report", "--file", str(log_file), "-o", str(hard_link)]) == 2
    capsys.readouterr()
    assert log_file.read_bytes() == before[0]

    assert cli.main([*args, "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["current_streak"] == 7

    # A distinct pathname can still be the same inode.
    alias = tmp_path / "hard-link.html"
    alias.hardlink_to(log_file)
    assert cli.main(["report", "--file", str(log_file), "-o", str(alias)]) == 2
    capsys.readouterr()
    assert log_file.read_bytes() == before[0]


def test_cli_on_missing_log_does_not_create_it(tmp_path: Path, capsys, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    missing = tmp_path / "nope" / "practice-log.jsonl"
    assert cli.main(["report", "--file", str(missing), "--date", "2026-11-30"]) == 0
    assert not missing.exists() and not missing.parent.exists()
    assert (tmp_path / "reports" / "practice-report-2026-11-30.html").is_file()
    assert "0 sittings on 0 days" in capsys.readouterr().out
