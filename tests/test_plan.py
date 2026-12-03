import io
import json
from contextlib import redirect_stdout
from datetime import date, timedelta
from pathlib import Path

import pytest

from hand_script import cli, plan, scripts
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


def test_every_week_respects_the_interference_rules(plans):
    catalog = load_script_catalog()
    for p in plans.values():
        for wk in p.weeks:
            active = [s for s, _ in wk.active]
            assert len(active) <= p.cap
            if active:
                report = check_interference(active, catalog, recommended_active_cap=p.cap)
                assert not report.group_collisions, (p.track, wk.number, active)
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
    assert all(len(wk.active) <= 1 for wk in p.weeks)
    assert [s for wk in p.weeks for s in wk.introduced] == ["devanagari", "tamil", "tibetan"]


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


def test_render_has_wall_chart_then_one_page_per_week(plans):
    html = plan.render_plan(plans["greek-first-protocol"])
    assert html.count('<section class="plan') == 13
    assert html.index('class="plan wall"') < html.index('class="plan week"')
    for n in range(1, 13):
        assert f"<h1>Week {n} - " in html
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
