"""Self-assessment: the rubric sheets, scores in the log, and their use in report and next."""

from __future__ import annotations

import io
import itertools
import json
import re
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path

import pytest

from hand_script import assess, cli, joining, log, paper, report, scripts, sequencing, site, strokes

ROOT = Path(__file__).resolve().parents[1]
IDS = scripts.available()
JOINED = set(joining.REQUIRED)


def _entry(day: str, script: str, **scores: int) -> dict:
    return log.make_entry(
        date.fromisoformat(day),
        script,
        10,
        scores={k.replace("_", "-"): v for k, v in scores.items()} or None,
    )


# --- criteria and score parsing ----------------------------------------------------------


def test_criteria_include_joins_only_for_joined_scripts() -> None:
    for sid in IDS:
        crits = assess.criteria_for(sid)
        assert crits[:4] == ("proportion", "slant", "spacing", "stroke-order"), sid
        assert ("joins" in crits) == (sid in JOINED), sid


def test_parse_scores_orders_and_validates() -> None:
    got = assess.parse_scores(["spacing=1", "Proportion = 3", "stroke-order=0"])
    assert got == {"proportion": 3, "spacing": 1, "stroke-order": 0}
    assert list(got) == ["proportion", "spacing", "stroke-order"]
    assert assess.parse_scores(None) == {}
    for bad in (["slant"], ["slant="], ["neatness=2"], ["slant=4"], ["slant=-1"], ["slant=x"]):
        with pytest.raises(ValueError):
            assess.parse_scores(bad)
    with pytest.raises(ValueError, match="twice"):
        assess.parse_scores(["slant=1", "slant=2"])


def test_joins_score_refused_for_a_script_not_written_joined() -> None:
    with pytest.raises(ValueError, match="not written joined"):
        assess.check_scores("greek", {"joins": 2})
    assess.check_scores("arabic", {"joins": 2})
    assess.check_scores("kana", {"joins": 2})  # a typology id is not a data file: unchecked
    assess.check_scores("greek", {"slant": 2})


# --- the log --------------------------------------------------------------------------------


def test_log_entries_store_scores_only_when_given(tmp_path: Path) -> None:
    plain = log.make_entry(date(2026, 12, 1), "greek", 10)
    assert "scores" not in plain
    scored = log.make_entry(date(2026, 12, 1), "greek", 10, scores={"spacing": 2, "proportion": 1})
    assert list(scored["scores"].items()) == [("proportion", 1), ("spacing", 2)]
    only = log.make_entry(date(2026, 12, 1), "greek", 0, scores={"slant": 3})
    assert only["minutes"] == 0 and only["scores"] == {"slant": 3}
    with pytest.raises(ValueError):
        log.make_entry(date(2026, 12, 1), "greek", 0)
    with pytest.raises(ValueError):
        log.make_entry(date(2026, 12, 1), "greek", 10, scores={"slant": 7})
    path = tmp_path / "log.jsonl"
    log.append(path, plain)
    log.append(path, scored)
    assert log.read(path) == [plain, scored]


@pytest.mark.parametrize(
    "scores",
    [{}, [], {"neatness": 1}, {"slant": 4}, {"slant": -1}, {"slant": True}, {"slant": "2"}],
)
def test_log_read_rejects_bad_scores(tmp_path: Path, scores: object) -> None:
    path = tmp_path / "log.jsonl"
    entry = {"date": "2026-12-01", "script": "greek", "minutes": 5, "characters": 0}
    path.write_text(json.dumps({**entry, "lines": 0, "scores": scores}) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"log\.jsonl:1:"):
        log.read(path)


def test_latest_scores_per_script() -> None:
    entries = [
        _entry("2026-11-20", "greek", proportion=1, slant=1),
        _entry("2026-11-22", "greek", proportion=2, slant=3, spacing=1),
        _entry("2026-11-22", "hebrew", proportion=3),
        _entry("2026-11-22", "hebrew", proportion=0, joins=0),  # later line, same day: wins
        _entry("2026-11-23", "greek"),  # no scores: ignored
        _entry("2026-12-05", "greek", proportion=0),  # after as_of: ignored
    ]
    got = assess.latest(entries, date(2026, 11, 30))
    assert list(got) == ["greek", "hebrew"]
    g = got["greek"]
    assert g.date == date(2026, 11, 22)
    assert g.scores == {"proportion": 2, "slant": 3, "spacing": 1}
    assert g.mean == 2.0 and g.previous_mean == 1.0 and g.sittings == 2
    assert g.weak == ("spacing",)
    h = got["hebrew"]
    assert h.scores == {"proportion": 0, "joins": 0} and h.weak == ("proportion", "joins")
    assert assess.latest(entries, date(2026, 11, 30), key=lambda s: None) == {}


# --- drawing -------------------------------------------------------------------------------


def _norm(path: str) -> str:
    return " ".join(
        f"{c} {' '.join(assess._n(v) for v in nums)}" for c, nums in strokes.parse(path)
    )


def test_reversed_strokes_run_backwards_in_reverse_order() -> None:
    for sid in ("hiragana", "katakana", "hangul"):
        for letter in scripts.load(sid)["letters"]:
            paths = letter.get("stroke_paths") or []
            for p in paths:
                back = assess.reverse_path(p)
                assert strokes.start_point(back) == strokes.parse(p)[-1][1][-2:]
                assert _norm(assess.reverse_path(back)) == _norm(p)
            wrong = assess.wrong_order(paths)
            assert len(wrong) == len(paths)
            if paths:
                assert strokes.start_point(wrong[-1]) == strokes.parse(paths[0])[-1][1][-2:]


def test_clusters_keep_marks_and_conjuncts() -> None:
    assert assess.clusters("यज्ञस्य") == ["य", "ज्ञ", "स्य"]
    assert assess.clusters("अग्निमीळे") == ["अ", "ग्नि", "मी", "ळे"]
    assert assess.clusters("بسم") == ["ب", "س", "م"]
    assert assess.clusters("بِسْمِ") == ["بِ", "سْ", "مِ"]
    assert assess.clusters("virumque") == list("virumque")


# --- the sheets ----------------------------------------------------------------------------


@pytest.mark.parametrize("sid", IDS)
def test_rubric_sheet(sid: str) -> None:
    data = scripts.load(sid)
    html = assess.rubric_sheet(data)
    assert html == assess.rubric_sheet(scripts.load(sid))  # same input, same bytes
    crits = assess.criteria_for(sid)
    rows = re.findall(r'<tr><td class="crit"><b>([^<]+)</b>', html)
    assert rows == [assess.LABEL[c] for c in crits]
    assert html.count('<td class="ex good">') == len(crits)
    assert html.count('<td class="ex poor">') == len(crits)
    assert html.count('<span class="box"></span>') == len(crits)
    for c in crits:
        good, poor = assess.examples(data, c)
        assert good != poor, (sid, c)
        for level, text in enumerate(assess.descriptors(data, c)):
            assert f"<i>{level}</i> {assess.SCALE[level]}: " in html
            assert text
    # Proportion, slant and spacing are drawn: four letters, good and poor.
    for c in ("proportion", "slant", "spacing"):
        good, poor = assess.examples(data, c)
        assert good.startswith("<svg") and poor.startswith("<svg")
        assert good.count("<g transform") == poor.count("<g transform") == 4
    good, poor = assess.examples(data, "stroke-order")
    if strokes.has_strokes(data):
        assert good.startswith('<svg class="strokes"') and poor.startswith('<svg class="strokes"')
        assert "stroke data" in assess.drawn_from(data)
        assert "<path d=" in assess.examples(data, "slant")[0]
    else:
        assert strokes.NOT_DRAWN in poor
        assert "<text" in assess.examples(data, "slant")[0]
    if "joins" in crits:
        good, poor = assess.examples(data, "joins")
        assert good.count("<text") == 1 and poor.count("<text") >= 3
    assert assess.log_command(data) in html
    assert html.count('<td class="d">') == assess.TALLY_ROWS
    for paper_id in paper.PAPERS:
        assert paper.audit(paper.apply(html, paper_id), paper_id) == [], (sid, paper_id)


def test_poor_examples_distort_the_good_row() -> None:
    data = scripts.load("greek")
    good, _ = assess.examples(data, "proportion")
    assert "scale(1 1)" in good and "skewX(0)" in good
    assert "scale(1.25 0.66)" in assess.examples(data, "proportion")[1]
    assert "skewX(16)" in assess.examples(data, "slant")[1]
    xs = re.findall(r"translate\(([\d.]+) 90\)", assess.examples(data, "spacing")[1])
    gaps = {round(float(b) - float(a)) for a, b in itertools.pairwise(xs)}
    assert len(gaps) > 1  # uneven
    rtl = assess.examples(scripts.load("hebrew"), "proportion")[0]
    assert 'direction="rtl"' in rtl


def test_committed_rubrics_match_generator() -> None:
    for sid in IDS:
        path = ROOT / "sheets" / f"{sid}-rubric.html"
        assert path.is_file(), f"missing {path.name}; run hand-script rubric all"
        assert path.read_text(encoding="utf-8") == assess.rubric_sheet(scripts.load(sid))


def test_site_lists_every_rubric() -> None:
    pages = {p.filename: p for p in site.pages(date(2026, 12, 1)) if p.kind == "rubric"}
    assert set(pages) == {f"{sid}-rubric.html" for sid in IDS}
    assert ("rubric", "Self-assessment rubrics") in site.KINDS


# --- the CLI -------------------------------------------------------------------------------


def _run(argv: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    with redirect_stdout(buf), redirect_stderr(buf):
        rc = cli.main(argv)
    return rc, buf.getvalue()


def test_cli_rubric_and_scored_log(tmp_path: Path) -> None:
    rc, out = _run(["rubric", "all", "--out", str(tmp_path / "r")])
    assert rc == 0 and len(out.splitlines()) == len(IDS)
    rc, _ = _run(["rubric", "arabic", "--out", str(tmp_path / "l"), "--paper", "letter"])
    assert rc == 0
    letter = (tmp_path / "l" / "arabic-rubric.html").read_text(encoding="utf-8")
    assert "size: letter" in letter and paper.audit(letter, "letter") == []

    logf = tmp_path / "log.jsonl"
    base = ["log", "--file", str(logf), "add"]
    rc, out = _run([*base, "greek", "--minutes", "15", "--score", "slant=1", "--score",
                    "proportion=2", "--date", "2026-11-30"])  # fmt: skip
    assert rc == 0 and "scores: proportion 2, slant 1" in out
    assert log.read(logf)[0]["scores"] == {"proportion": 2, "slant": 1}
    rc, out = _run([*base, "greek", "--minutes", "5", "--score", "joins=2"])
    assert rc == 2 and "not written joined" in out
    rc, out = _run([*base, "greek", "--minutes", "5", "--score", "slant=9"])
    assert rc == 2
    assert len(log.read(logf)) == 1  # refused entries are not written

    rc, out = _run(["report", "--file", str(logf), "--date", "2026-11-30",
                    "-o", str(tmp_path / "rep.html")])  # fmt: skip
    assert rc == 0 and "self-assessment (latest scores, 0-3):" in out
    assert "work on slant" in out


# --- report and next -----------------------------------------------------------------------


def test_report_shows_scores_and_works_on_weak_criteria() -> None:
    entries = [
        _entry("2026-11-24", "greek", proportion=1, slant=2),
        _entry("2026-11-26", "greek", proportion=1, slant=3, spacing=2),
    ]
    rep = report.build_report(entries, date(2026, 11, 30), known_scripts=["greek"], focus=1)
    (a,) = rep.assessments
    assert a.script == "greek" and a.weak == ("proportion",) and a.previous_mean == 1.5
    assert all("work on proportion" in d.activity for d in rep.plan[:-1])
    text = report.format_report(rep)
    assert "greek" in text and "mean 2.00 (+0.50)" in text and "work on proportion" in text
    html = report.render_report(rep)
    assert "<h2>Self-assessment</h2>" in html and 'class="num weak"' in html
    for paper_id in paper.PAPERS:
        assert paper.audit(paper.apply(html, paper_id), paper_id) == []
    empty = report.build_report([], date(2026, 11, 30))
    assert empty.assessments == ()
    assert "no scored sittings yet" in report.format_report(empty)
    assert "No scored sittings yet" in report.render_report(empty)


def test_weak_self_assessment_brings_a_script_back_for_review() -> None:
    days = ["2026-11-24", "2026-11-25", "2026-11-26"]
    plain = [_entry(d, "greek") for d in days]
    as_of = date(2026, 11, 27)
    # Three practice days: next review 7 days after the last, so nothing due yet.
    assert sequencing.next_step(plain, as_of).review == ()

    weak = [*plain[:2], _entry(days[2], "greek", proportion=2, slant=1)]
    step = sequencing.next_step(weak, as_of)
    (r,) = step.review
    assert (r.script, r.due, r.overdue, r.weak) == ("greek", as_of, 0, ("slant",))
    greek = next(s for s in step.in_progress if s.script == "greek")
    assert greek.work_on == ("slant",)
    text = sequencing.format_next(step)
    assert "rework slant" in text and "work on slant" in text
    html = sequencing.render_next(step)
    assert "rework slant" in html
    assert paper.audit(html, "a4") == []

    better = [*weak, _entry("2026-11-27", "greek", proportion=2, slant=2)]
    step = sequencing.next_step(better, date(2026, 11, 28))
    assert step.review == ()
    assert all(s.work_on == () for s in step.in_progress)
