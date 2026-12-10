"""Today's page (`hand-script today`): plan, review queue and log on one page plus a key."""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

import pytest

from hand_script import cli, log, paper, plan, report, scripts, sequencing, today

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_LOG = ROOT / "tests" / "fixtures" / "practice-log.jsonl"
START = date(2026, 12, 7)  # a Monday


def sitting(day: date, script: str = "greek", minutes: int = 15) -> dict:
    return log.make_entry(day, script, minutes, 0, 0, "", "")


def practised(script: str, first: date, days: int) -> list[dict]:
    return [sitting(first + timedelta(days=i), script) for i in range(days)]


def plan_lessons(start: date = START) -> list[today.Lesson]:
    return today.lessons(plan.build_plan(start))


# --- an empty log ---------------------------------------------------------------------


def test_empty_log_gives_the_first_lesson_and_no_review() -> None:
    t = today.build_today([], START)
    assert t.start == START  # with no log and no --start, the plan starts today
    assert (t.done, t.behind, t.gap) == (0, 0, None)
    assert t.lesson == plan_lessons()[0]
    assert t.lesson.file == "greek" and t.lesson.week == 1 and t.lesson.day == 1
    assert t.lesson.copy.startswith("Α α")
    assert t.review == () and t.more_review == 0
    assert t.line is not None and t.line.file == "greek"
    assert t.line.text == scripts.load("greek")["copy_lines"][0]["text"]
    html = today.render_today(t)
    assert "Nothing due today." in html
    assert "Α α" in html


def test_every_plan_day_with_work_is_a_lesson() -> None:
    p = plan.build_plan(START)
    les = today.lessons(p)
    assert [x.index for x in les] == list(range(len(les)))
    copy_days = [d for w in p.weeks for d in w.days if d.number != 7 and d.script]
    assert len(les) == len(copy_days) + plan.PLAN_WEEKS
    assert [x.planned for x in les] == sorted(x.planned for x in les)
    checkpoints = [x for x in les if x.day == 7]
    assert all(x.file is None and x.checkpoint for x in checkpoints)


# --- determinism ----------------------------------------------------------------------


def test_same_day_same_bytes_even_after_logging_it() -> None:
    entries = practised("greek", START, 3)
    day = START + timedelta(days=3)
    first = today.render_today(today.build_today(entries, day, start=START))
    again = today.render_today(today.build_today(list(entries), day, start=START))
    assert first == again
    logged = [*entries, sitting(day), sitting(day, "hebrew", 5)]
    assert today.render_today(today.build_today(logged, day, start=START)) == first
    # ... and the next day moves on by exactly one lesson.
    tomorrow = today.build_today(logged, day + timedelta(days=1), start=START)
    assert tomorrow.lesson.index == 4


def test_cli_twice_writes_identical_files(tmp_path: Path, capsys) -> None:
    out_a, out_b = tmp_path / "a.html", tmp_path / "b.html"
    for out in (out_a, out_b):
        argv = ["today", "--file", str(FIXTURE_LOG), "--date", "2026-12-01", "-o", str(out)]
        assert cli.main(argv) == 0
    text = capsys.readouterr().out
    assert "new letters:" in text and "review due:" in text
    assert out_a.read_bytes() == out_b.read_bytes()


# --- missed days and a long gap -------------------------------------------------------


def test_a_missed_day_rolls_forward() -> None:
    les = plan_lessons()
    entries = [sitting(START), sitting(START + timedelta(days=1))]  # day 3 missed
    t = today.build_today(entries, START + timedelta(days=3), start=START)
    assert t.done == 2 and t.behind == 1
    assert t.lesson == les[2]  # the missed lesson, not the calendar's
    assert t.lesson.planned == START + timedelta(days=2)
    assert "1 day behind the plan's calendar" in today.format_today(t)
    assert "1 day behind the plan&#x27;s calendar" in today.render_today(t)
    # Practising on a weekend day still counts: work is done in order, not by weekday.
    ahead = today.build_today(practised("greek", START, 6), START + timedelta(days=6), start=START)
    assert ahead.lesson == les[6] and ahead.lesson.day == 7 and ahead.behind == 0


def test_a_long_gap_puts_review_first_and_skips_nothing() -> None:
    entries = practised("greek", START, 5)
    day = START + timedelta(days=5 + 30)
    t = today.build_today(entries, day, start=START)
    assert t.gap == 31 and t.long_gap
    assert t.done == 5 and t.lesson == plan_lessons()[5]
    assert t.behind == 30
    greek = next(r for r in t.review if r.file == "greek")
    assert greek.overdue > 0 and len(greek.items) == today.REVIEW_LETTERS
    html = today.render_today(t)
    assert "Back after 31 days: do the review first" in html
    assert html.index("Back after") < html.index("<h2>New letters</h2>")


def test_review_letters_come_from_the_groups_met() -> None:
    entries = practised("greek", START, 2)
    day = START + timedelta(days=1 + sequencing.interval_after(2))
    t = today.build_today(entries, day, start=START)
    (greek,) = t.review
    group_1 = plan._chunk(scripts.load("greek")["letters"], plan.LETTER_WEEKS, 0)
    names = {f"{x['name']}: {x['sound']}" for x in group_1}
    assert {i.prompt for i in greek.items} <= names
    assert len({i.prompt for i in greek.items}) == today.REVIEW_LETTERS
    step = sequencing.next_step(entries, day)
    assert [r.script for r in t.review] == [r.script for r in step.review]


def test_review_is_capped_to_fit_the_page() -> None:
    old = [
        sitting(date(2026, 9, 1) + timedelta(days=i), sid)
        for i, sid in enumerate(["greek", "hebrew", "arabic", "cyrillic", "georgian", "thai"])
    ]
    t = today.build_today(old, START, start=START)
    assert len(t.review) == today.MAX_REVIEW_SCRIPTS
    assert t.more_review == 2
    assert "2 more due" in today.render_today(t)


# --- a finished script and a finished plan --------------------------------------------


def test_a_script_finished_before_the_plan_is_review_only() -> None:
    first = START - timedelta(days=60)
    entries = practised("greek", first, sequencing.STABILIZE_DAYS)
    t = today.build_today(entries, START, start=START)
    assert t.finished == ("greek",)
    les = today.lessons(plan.build_plan(START), frozenset({"greek"}))
    assert all(x.file != "greek" for x in les)
    assert t.lesson == les[0] and t.lesson.file in {"cyrillic", "hebrew"}
    assert t.lesson.week == 5  # the weeks that taught only Greek are gone
    # Due again 60 days after its 24th practice day.
    last = first + timedelta(days=sequencing.STABILIZE_DAYS - 1)
    due = today.build_today(entries, last + timedelta(days=60), start=START)
    greek = next(r for r in due.review if r.file == "greek")
    assert greek.recall == "the whole letter sheet and one passage"
    pool = {f"{x['name']}: {x['sound']}" for x in scripts.load("greek")["letters"]}
    assert {i.prompt for i in greek.items} <= pool
    assert "Finished before the plan began, review only: greek." in today.render_today(t)


def test_a_finished_plan_is_review_and_copy_only() -> None:
    n = len(plan_lessons())
    entries = practised("greek", START, n)
    day = START + timedelta(days=n)
    t = today.build_today(entries, day, start=START)
    assert t.done == n and t.lesson is None
    assert t.line is not None
    text = today.format_today(t)
    assert f"The plan is finished ({n} lessons)" in text
    html = today.render_today(t)
    assert html.count("<section") == 2 and "No new letters today." in html


def test_a_checkpoint_lesson_lists_the_checkpoint() -> None:
    t = today.build_today(practised("greek", START, 6), START + timedelta(days=6), start=START)
    assert t.lesson.file is None and t.lesson.checkpoint
    html = today.render_today(t)
    assert "Checkpoint" in html and "write this week&#x27;s letters" in html
    assert t.line is not None and t.line.file == "greek"


def test_a_day_before_the_start_previews_lesson_one() -> None:
    t = today.build_today([], START - timedelta(days=3), start=START)
    assert t.lesson == plan_lessons()[0] and t.behind == 0
    assert "The plan starts on 2026-12-07" in today.format_today(t)


def test_default_start_is_the_first_logged_day() -> None:
    entries = log.read(FIXTURE_LOG)
    t = today.build_today(entries, date(2026, 12, 1))
    assert t.start == min(date.fromisoformat(e["date"]) for e in entries)


# --- the page and its key -------------------------------------------------------------


def test_the_key_is_on_the_second_page_and_answers_every_prompt() -> None:
    entries = log.read(FIXTURE_LOG)
    t = today.build_today(entries, date(2026, 12, 1), start=date(2026, 11, 24))
    html = today.render_today(t)
    front, key = html.split('<section class="key">')
    assert html.count("<section") == 2
    assert "section.key { break-before: page; page-break-before: always; }" in html
    assert t.review and t.line is not None
    for r in t.review:
        for i in r.items:  # some letter names spell the letter (Georgian ani ანი)
            assert i.prompt in front and i.answer in key
    assert t.line.translation in key and t.line.translation not in front
    assert t.line.translit in key
    for _w, g in t.line.words:
        assert g in key
    assert t.lesson.note in key


@pytest.mark.parametrize("paper_id", list(paper.PAPERS))
def test_every_case_passes_the_print_audit(paper_id: str) -> None:
    old = [
        sitting(date(2026, 9, 1) + timedelta(days=i), s) for i, s in enumerate(scripts.available())
    ]
    cases = [
        today.build_today([], START),
        today.build_today(log.read(FIXTURE_LOG), date(2026, 12, 1)),
        today.build_today(old, START, start=START),
        today.build_today(practised("greek", START, 6), START + timedelta(days=6), start=START),
        today.build_today(practised("greek", START, 90), START + timedelta(days=90), start=START),
    ]
    for track in ("kanji-first-stack", "brahmic-branch", "typological-distance"):
        cases.append(today.build_today(old, START + timedelta(days=40), start=START, track=track))
    for t in cases:
        page = paper.apply(today.render_today(t), paper_id)
        assert paper.audit(page, paper_id) == [], t.day


# --- the command ----------------------------------------------------------------------


def test_cli_letter_paper_json_and_default_output(tmp_path: Path, capsys, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    argv = ["today", "--file", str(FIXTURE_LOG), "--date", "2026-12-01", "--paper", "letter"]
    assert cli.main([*argv, "--json"]) == 0
    out = capsys.readouterr().out
    data = json.loads(out[: out.rindex("}") + 1])
    assert data["day"] == "2026-12-01" and data["lesson"]["file"]
    page = (tmp_path / "reports" / "today-2026-12-01.html").read_text(encoding="utf-8")
    assert paper.get("letter").page_rule() in page
    assert paper.audit(page, "letter") == []


def test_cli_never_writes_the_log(tmp_path: Path, capsys) -> None:
    path = tmp_path / "log.jsonl"
    log.append(path, sitting(START))
    before = path.read_bytes()
    argv = ["today", "--file", str(path), "--date", "2026-12-09", "-o", str(path)]
    assert cli.main(argv) == 2
    assert "refusing" in capsys.readouterr().err
    assert path.read_bytes() == before
    missing = tmp_path / "none.jsonl"
    assert cli.main(["today", "--file", str(missing), "-o", str(tmp_path / "t.html")]) == 0
    assert not missing.exists()


def test_cli_rejects_a_bad_track(capsys) -> None:
    assert (
        cli.main(["today", "--file", str(FIXTURE_LOG), "--track", "nope", "-o", "/dev/null"]) == 2
    )
    assert "error" in capsys.readouterr().err


def test_stale_days_threshold_is_the_reports() -> None:
    assert today.report is report
    t = today.build_today([sitting(START)], START + timedelta(days=report.STALE_DAYS), start=START)
    assert t.gap == report.STALE_DAYS and t.long_gap
    t = today.build_today(
        [sitting(START)], START + timedelta(days=report.STALE_DAYS - 1), start=START
    )
    assert not t.long_gap
