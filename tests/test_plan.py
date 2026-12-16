import io
import json
import re
import sys
from contextlib import redirect_stdout
from datetime import date, timedelta
from pathlib import Path

import pytest

from hand_script import cli, coverage, plan, scripts
from hand_script.atlas import PRACTICE_TO_CATALOG
from hand_script.curriculum import load_linguistics_canon
from hand_script.scripts import check_interference, load_script_catalog

START = date(2027, 1, 4)
TRACKS = [t.id for t in load_script_catalog().tracks]


@pytest.fixture(scope="module")
def plans():
    return {t: plan.build_plan(START, track=t) for t in TRACKS}


def test_twelve_dated_weeks_of_seven_days(plans):
    for p in plans.values():
        assert len(p.weeks) == plan.PLAN_WEEKS
        days = [d for wk in p.weeks for d in wk.days]
        assert [d.date for d in days] == [START + timedelta(days=i) for i in range(84)]
        for wk in p.weeks:
            assert [d.number for d in wk.days] == list(range(1, 8))
            assert wk.days[-1].script is None and wk.days[-1].note == "checkpoint"
            assert wk.checkpoint


def test_same_start_same_plan_and_dates_follow_the_start():
    a = plan.render_plan(plan.build_plan(START))
    assert a == plan.render_plan(plan.build_plan(START))
    later = plan.build_plan(START + timedelta(days=3))
    assert later.weeks[0].start == START + timedelta(days=3)
    assert later.weeks[-1].end == START + timedelta(days=3 + 83)


def _active_scripts(p: plan.Plan) -> set[str]:
    return {sid for week in p.weeks for sid, _ in week.active}


def test_complete_scripts_in_active_weeks(plans):
    complete = {PRACTICE_TO_CATALOG.get(s, s) for s in scripts.available() if not coverage.gaps(s)}
    active = set().union(*(_active_scripts(p) for p in plans.values()))
    # Thai and Bengali follow the first twelve Brahmic weeks (#281). Latin is
    # the established baseline. Equality flags both new gaps and stale exceptions.
    assert complete - active == {"latin", "thai", "bengali"}


def test_after_only_complete_script_is_missing_from_active_weeks(plans):
    greek_first = plans["greek-first-protocol"]
    assert not coverage.gaps(greek_first.files["kanji"])
    assert "kanji" in greek_first.after
    assert "kanji" not in _active_scripts(greek_first)


def test_default_tracks_give_each_active_script_four_teaching_weeks(plans):
    for p in plans.values():
        stages = {}
        assert [week.number for week in p.weeks] == list(range(1, 13))
        for week in p.weeks:
            for sid, stage in week.active:
                assert any(d.script == p.files[sid] and d.minutes == 15 for d in week.days)
                stages.setdefault(sid, []).append((week.number, stage))
        for sid, weeks in stages.items():
            first = weeks[0][0]
            assert weeks == [(first + i, i + 1) for i in range(4)], (p.track, sid)


def test_every_week_respects_the_interference_rules(plans):
    catalog = load_script_catalog()
    for p in plans.values():
        for wk in p.weeks:
            active = [s for s, _ in wk.active]
            assert len(active) <= p.cap <= 2
            if active:
                report = check_interference(active, catalog, recommended_active_cap=p.cap)
                assert not report.group_collisions, (p.track, wk.number, active)
                assert not report.warnings, (p.track, wk.number, active, report.warnings)
                assert not report.exceeds_recommended_cap


def test_greek_and_cyrillic_never_overlap_and_cyrillic_waits(plans):
    p = plans["greek-first-protocol"]
    assert [s for s, _ in p.weeks[0].active] == ["greek"]
    assert any("greco-roman-cyrillic-bicameral" in h for h in p.weeks[0].held)
    for wk in p.weeks:
        assert not {"greek", "cyrillic"} <= {s for s, _ in wk.active}
    assert p.weeks[4].introduced == ("cyrillic", "hebrew")
    assert p.weeks[8].introduced == ("arabic", "kana")
    assert p.after == ("kanji",)


def test_track_order_is_kept_and_unscheduled_scripts_are_listed(plans):
    catalog = load_script_catalog()
    for tid, p in plans.items():
        track = catalog.get_track(tid).scripts
        started = [s for wk in p.weeks for s in wk.introduced]
        expected = [s for s in track if s not in plan.BASELINE and s in p.files]
        assert started + list(p.after) == expected
        assert set(p.no_data) | set(p.baseline) | set(expected) == set(track)
    assert plans["kanji-first-stack"].baseline == ("latin",)
    assert plans["typological-distance"].no_data == ()
    assert "tifinagh" in plans["typological-distance"].files


def test_brahmic_branch_takes_one_script_at_a_time(plans):
    p = plans["brahmic-branch"]
    assert p.cap == 1
    order = ("devanagari", "tamil", "tibetan", "thai", "bengali")
    assert [tuple(sid for sid, _ in wk.active) for wk in p.weeks] == [
        (sid,) for sid in order[:3] for _ in range(4)
    ]
    assert p.after == order[3:]


def test_supplemental_tracks_introduce_distinct_scripts(plans):
    supplemental = ("additional-scripts-a", "additional-scripts-b")
    seen = set().union(*(_active_scripts(p) for tid, p in plans.items() if tid not in supplemental))
    for tid in supplemental:
        introduced = [sid for week in plans[tid].weeks for sid in week.introduced]
        for sid in introduced:
            assert sid not in seen, (tid, sid)
            seen.add(sid)


def test_letter_weeks_copy_every_letter_once_then_passages(plans):
    p = plans["greek-first-protocol"]
    greek = scripts.load("greek")
    names = []
    for wk in p.weeks[:3]:
        for d in wk.days[:6]:
            assert d.script == "greek" and d.minutes == plan.ACTIVE_MINUTES
            assert d.note.startswith("letters: ")
            names += d.note.removeprefix("letters: ").split(", ")
    assert names == [letter["name"] for letter in greek["letters"]]
    sources = {c["source"] for c in greek["copy_lines"]}
    for d in p.weeks[3].days[:6]:
        assert d.note.split(":")[0] in sources
        assert d.copy in {c["text"] for c in greek["copy_lines"]}


def test_active_scripts_alternate_and_review_lines_appear(plans):
    wk = plans["greek-first-protocol"].weeks[4]
    assert [d.script for d in wk.days[:6]] == ["cyrillic", "hebrew"] * 3
    assert all(d.review_script == "greek" and d.review_copy for d in wk.days[:6])
    review_only = plans["kanji-first-stack"].weeks[8]
    assert not review_only.active
    assert {d.script for d in review_only.days[:6]} == {"cyrillic", "arabic", "kangxi-radicals"}


def test_readings_cover_the_stage_and_every_week():
    canon = load_linguistics_canon()
    for stage in (*canon.stages, "all"):
        rs = plan.reading_list(stage)
        expected = canon.works if stage == "all" else canon.filter_works(stage=stage)
        assert {r.work.id for r in rs} == {w.id for w in expected}
        covered = {w for r in rs for w in range(r.first_week, r.last_week + 1)}
        assert covered == set(range(1, plan.PLAN_WEEKS + 1))
        assert rs[0].work.subfield == "writing_systems"
        assert all(r.work.edition and r.work.edition in r.citation() for r in rs)
    with pytest.raises(plan.PlanError):
        plan.reading_list("postdoc")


def test_canon_editions_and_corrected_attribution():
    canon = load_linguistics_canon()
    assert all(w.edition for w in canon.works)
    by_id = {w.id: w for w in canon.works}
    assert "pimentel-2021" not in by_id
    assert by_id["sproat-gutkin-2021"].authors == "Richard Sproat & Alexander Gutkin"
    assert "Computational Linguistics" in by_id["sproat-gutkin-2021"].edition


def test_checkpoints_gate_the_next_script_and_report_weeks(plans):
    p = plans["greek-first-protocol"]
    assert any("check-interference cyrillic hebrew --cap 2" in c for c in p.weeks[3].checkpoint)
    assert any("stabilization" in c for c in p.weeks[3].checkpoint)
    for n in plan.REPORT_WEEKS:
        assert any("hand-script report" in c for c in p.weeks[n - 1].checkpoint)
    assert not any("hand-script report" in c for c in p.weeks[0].checkpoint)


def test_copy_day_capacity_limits_admissions():
    p = plan.build_plan(date(2026, 1, 1), track="typological-distance", cap=10)
    assert p.cap == plan.COPY_DAYS
    assert len(p.weeks[8].active) == plan.COPY_DAYS
    assert p.after == ("ethiopic", "cherokee", "tifinagh", "kanji")


def test_every_admitted_script_gets_all_letter_groups_and_a_passage():
    p = plan.build_plan(date(2026, 1, 1), track="typological-distance", cap=10)
    names = {script.id: script.name for script in load_script_catalog().scripts}
    for script_id, _ in p.weeks[8].active:
        file_id = p.files[script_id]
        actual = [d for week in p.weeks[8:12] for d in week.days[:6] if d.script == file_id]
        assert [d.copy for d in actual[:3]] == [
            plan._letters_copy(file_id, k, 0, 1)[0] for k in range(1, 4)
        ]
        sources = tuple(line["source"] for line in scripts.load(file_id)["copy_lines"])
        assert actual[3].note.startswith(sources)
        assert any(
            item.startswith(f"{names[script_id]} stabilization:") for item in p.weeks[11].checkpoint
        )


def test_large_cap_rotates_copy_days_across_every_active_script():
    p = plan.build_plan(START, track="typological-distance", cap=10)
    active = {p.files[sid] for week in p.weeks for sid, _ in week.active}
    copied = {day.script for week in p.weeks for day in week.days if day.script}
    assert active <= copied


@pytest.mark.parametrize("track", TRACKS)
@pytest.mark.parametrize("cap", [1, 2, 3, 6, 10])
def test_copy_rotation_reaches_every_active_script(track, cap):
    """A capped rotation must not strand an introduced script without copy work."""
    p = plan.build_plan(START, track=track, cap=cap)

    active = {p.files[sid] for week in p.weeks for sid, _ in week.active}
    copied = {day.script for week in p.weeks for day in week.days if day.script}
    assert active <= copied


@pytest.mark.parametrize("track", TRACKS)
@pytest.mark.parametrize("cap", [1, 2, 3, 6, 10])
def test_copy_rotation_covers_every_letter_group_before_passages(track, cap):
    """Rotation may delay a script, but it may not skip its untaught groups."""
    p = plan.build_plan(START, track=track, cap=cap)
    for sid in {sid for week in p.weeks for sid, _ in week.active}:
        file_id = p.files[sid]
        expected = {letter["name"] for letter in scripts.load(file_id)["letters"]}
        letter_notes = [
            day.note
            for week in p.weeks
            for day in week.days
            if day.script == file_id and day.note.startswith("letters: ")
        ]
        passage_seen = any(
            day.script == file_id and not day.note.startswith("letters: ")
            for week in p.weeks
            for day in week.days
        )
        if passage_seen:
            # Some letter names themselves contain commas, so do not parse the
            # human-readable list by splitting on its separator.
            assert all(any(name in note for note in letter_notes) for name in expected), sid


def test_render_has_wall_chart_then_one_page_per_week(plans):
    html = plan.render_plan(plans["greek-first-protocol"])
    assert html.count('<section class="plan') == 13
    assert html.index('class="plan wall"') < html.index('class="plan week"')
    for n in range(1, 13):
        assert f"<h2>Week {n} - " in html
    assert "<script" not in html.lower()
    assert "Unicode code chart" in html  # exemplars are cited
    assert "Passage editions." in html or "edition" in html


def test_cli_plan_writes_html_and_json(tmp_path: Path):
    out = tmp_path / "plan.html"
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert cli.main(["plan", "--start", "2027-01-04", "-o", str(out)]) == 0
    assert out.read_text(encoding="utf-8") == plan.render_plan(plan.build_plan(START))
    assert "W12 2027-03-22" in buf.getvalue()
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert cli.main(["plan", "--start", "2027-01-04", "--stage", "all", "--json"]) == 0
    data = json.loads(buf.getvalue())
    assert len(data["weeks"]) == 12 and len(data["readings"]) == 28
    with redirect_stdout(io.StringIO()):
        assert cli.main(["plan", "--track", "nope"]) == 2
        assert cli.main(["plan", "--stage", "nope"]) == 2
        assert cli.main(["plan", "--cap", "0"]) == 2


def _unfold_calendar(value: str) -> list[str]:
    assert value.endswith("\r\n")
    assert "\n" not in value.replace("\r\n", "")
    physical = value.removesuffix("\r\n").split("\r\n")
    assert all(len(line.encode("utf-8")) <= 75 for line in physical)
    logical: list[str] = []
    for line in physical:
        if line.startswith(" "):
            logical[-1] += line[1:]
        else:
            logical.append(line)
    return logical


def test_calendar_has_all_days_stable_uids_required_dtstamp_and_no_alarms():
    built = plan.build_plan(START)
    first = plan.render_calendar(built)
    assert first == plan.render_calendar(built)
    lines = _unfold_calendar(first)
    assert lines[0] == "BEGIN:VCALENDAR" and lines[-1] == "END:VCALENDAR"
    assert lines.count("BEGIN:VEVENT") == lines.count("END:VEVENT") == 84
    starts = [line for line in lines if line.startswith("DTSTART;VALUE=DATE:")]
    assert starts == [f"DTSTART;VALUE=DATE:{START + timedelta(days=n):%Y%m%d}" for n in range(84)]
    assert len({line for line in lines if line.startswith("UID:")}) == 84
    stamps = [line for line in lines if line.startswith("DTSTAMP:")]
    assert stamps == [f"DTSTAMP:{START:%Y%m%d}T000000Z"] * 84
    assert (
        sum(
            line == "DESCRIPTION:Script: weekly checkpoint\\nActivity: Complete the "
            "weekly checkpoint\\nCheckpoint: yes\\nCommand: hand-script report"
            for line in lines
        )
        == 12
    )
    assert "VALARM" not in first


def test_calendar_escapes_non_ascii_name_folds_and_omits_copy_text():
    built = plan.build_plan(START)
    calendar = plan.render_calendar(built, "日本語, अभ्यास; \\ " + "長" * 80)
    lines = _unfold_calendar(calendar)
    name = next(line for line in lines if line.startswith("X-WR-CALNAME:"))
    assert name == "X-WR-CALNAME:日本語\\, अभ्यास\\; \\\\ " + "長" * 80
    assert not any(day.copy and day.copy in calendar for week in built.weeks for day in week.days)


def test_cli_plan_writes_ical_by_suffix_and_explicit_format(tmp_path: Path):
    expected = plan.render_calendar(plan.build_plan(START), "Étude, écriture")
    out = tmp_path / "study.ics"
    with redirect_stdout(io.StringIO()):
        assert (
            cli.main(
                [
                    "plan",
                    "--start",
                    "2027-01-04",
                    "--calendar-name",
                    "Étude, écriture",
                    "-o",
                    str(out),
                ]
            )
            == 0
        )
    assert out.read_bytes() == expected.encode("utf-8")
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert cli.main(["plan", "--start", "2027-01-04", "--format", "ical"]) == 0
    assert buf.getvalue().startswith("BEGIN:VCALENDAR\r\n")


def test_cli_plan_preserves_ical_crlf_when_text_writes_translate(tmp_path: Path, monkeypatch):
    """Windows text mode turns each \\n into \\r\\n; .ics output must stay CRLF."""
    expected = plan.render_calendar(plan.build_plan(START))
    out = tmp_path / "study.ics"
    original = Path.write_text

    def windows_write_text(self, data, encoding=None, errors=None, newline=None):
        if newline is None:
            data = data.replace("\n", "\r\n")
        return original(self, data, encoding=encoding, errors=errors, newline="\n")

    monkeypatch.setattr(Path, "write_text", windows_write_text)
    with redirect_stdout(io.StringIO()):
        assert cli.main(["plan", "--start", "2027-01-04", "-o", str(out)]) == 0
    raw = out.read_bytes()
    assert raw == expected.encode("utf-8")
    assert b"\r\r\n" not in raw


def test_cli_plan_stdout_preserves_crlf_and_utf8_under_windows_textio(monkeypatch):
    """Redirected Windows stdout must not translate CRLF or recode UTF-8."""
    expected = plan.render_calendar(plan.build_plan(START), "日本語 — étude")
    raw = io.BytesIO()
    wrapper = io.TextIOWrapper(raw, encoding="cp1252", newline="\r\n", write_through=True)
    monkeypatch.setattr(sys, "stdout", wrapper)
    assert (
        cli.main(
            [
                "plan",
                "--start",
                "2027-01-04",
                "--format",
                "ical",
                "--calendar-name",
                "日本語 — étude",
            ]
        )
        == 0
    )
    wrapper.flush()
    data = raw.getvalue()
    assert data == expected.encode("utf-8")
    assert b"\r\r\n" not in data
    assert "日本語".encode() in data


# The plan file must not claim a script lacks something that `coverage` reports as present.
PLAN_FILE = (
    Path(__file__).resolve().parents[1]
    / ".claude"
    / "plans"
    / "2026-11-16-handwriting-practice-and-tracker.md"
)
LACK_WORDS = re.compile(
    r"\b(?:still\s+)?lacks?\b|\bnot yet\b|\bmissing\b|\bnot drawn\b|\bundrawn\b"
)
# coverage category -> words in a sentence that name that feature
COVERAGE_TERMS = {
    "gloss": re.compile(r"gloss", re.I),
    "stroke diagram": re.compile(r"stroke", re.I),
    "joining data": re.compile(r"joining", re.I),
    "numerals": re.compile(r"numerals?", re.I),
    "formation notes": re.compile(r"formation", re.I),
    "founding passage": re.compile(r"copy lines?|founding passage", re.I),
}


def _script_names(sid: str) -> re.Pattern[str]:
    names = {sid, sid.replace("-", " ")}
    return re.compile(r"\b(?:" + "|".join(re.escape(n) for n in names) + r")\b", re.I)


def stale_plan_claims(text: str) -> list[str]:
    """Sentences claiming a script lacks a feature that `coverage.gaps` says it has."""
    from hand_script import coverage

    found: list[str] = []
    # Soft line breaks inside a paragraph do not end a sentence.
    paragraphs = [" ".join(p.split()) for p in re.split(r"\n\s*\n", text)]
    sentences = [
        x for para in paragraphs for x in re.split(r"(?<=[.;:])\s+", para) if LACK_WORDS.search(x)
    ]
    for sid in scripts.available():
        gaps = coverage.gaps(sid)
        name = _script_names(sid)
        for sentence in sentences:
            if not name.search(sentence):
                continue
            for category, term in COVERAGE_TERMS.items():
                if category not in gaps and term.search(sentence):
                    found.append(f"{sid}: {category}: {sentence.strip()}")
    return found


def test_plan_does_not_claim_a_complete_feature_is_missing():
    assert stale_plan_claims(PLAN_FILE.read_text(encoding="utf-8")) == []


def test_stale_gloss_claim_is_detected():
    stale = (
        "Next slice (open): Greek, Hebrew, Latin, Old English and Persian copy lines "
        "still lack word-for-word glosses."
    )
    claims = stale_plan_claims(stale)
    assert any(c.startswith("greek: gloss") for c in claims)
    assert any(c.startswith("old-english: gloss") for c in claims)


def test_open_stroke_claim_for_an_incomplete_script_is_allowed():
    assert stale_plan_claims("Phoenician has no stroke diagram; stroke order is not drawn.") == []
    assert stale_plan_claims("Tifinagh stroke diagrams are not drawn.") == []


OPEN_HEADING = "## What is still open"


def open_section(text: str) -> str:
    """The body of the plan's open-work section ('' when the heading is missing)."""
    if OPEN_HEADING not in text:
        return ""
    body = text.split(OPEN_HEADING, 1)[1]
    return body.split("\n## ", 1)[0].lower()


def unnamed_incomplete_scripts(text: str) -> list[str]:
    """Incomplete scripts (per `coverage.lines`) not named in the open-work section."""
    from hand_script import coverage

    section = open_section(text)
    out = []
    for line in coverage.lines():
        if ": complete" not in line:
            sid = line[4 : line.index("**", 4)]
            if sid not in section:
                out.append(sid)
    return out


def test_plan_names_every_incomplete_script_as_open():
    assert unnamed_incomplete_scripts(PLAN_FILE.read_text(encoding="utf-8")) == []


def test_open_section_check_fails_when_a_script_is_dropped_or_the_section_removed():
    text = PLAN_FILE.read_text(encoding="utf-8")
    assert "cherokee" in open_section(text)
    head, body = text.split(OPEN_HEADING, 1)
    without_section = (
        head + "\n## Elsewhere" + body[body.index("\n## ") :] if "\n## " in body else head
    )
    assert "cherokee" in head.lower()  # still named in the shipped slices
    assert set(unnamed_incomplete_scripts(head)) >= {"cherokee", "phoenician", "tifinagh"}
    assert unnamed_incomplete_scripts(without_section)
    dropped = text.replace("Phoenician, Cherokee and Tifinagh", "Phoenician and Tifinagh")
    assert unnamed_incomplete_scripts(dropped) == ["cherokee"]


def test_wrapped_stale_claim_is_detected():
    claims = stale_plan_claims("Greek copy lines\nstill lack word-for-word glosses.")
    assert any(c.startswith("greek: gloss") for c in claims)
