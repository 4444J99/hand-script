"""Confusable letters within a script (`hand_script.confusables`) and their drill sheets."""

from __future__ import annotations

import copy
import json
import unicodedata
from datetime import date
from pathlib import Path

import pytest

from hand_script import cli, confusables, log, paper, scripts, site, strokes, vocabulary

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "tests" / "fixtures" / "confused-log.jsonl"
DAY = date(2026, 12, 1)
ALL = scripts.available()
GAPS = {"cherokee"}


def _raw() -> dict:
    path = ROOT / "src" / "hand_script" / "data" / "confusables.json"
    return json.loads(path.read_text(encoding="utf-8"))


# --- the registry ---------------------------------------------------------------------


def test_registry_loads_and_covers_every_alphabet_file() -> None:
    reg = confusables.load()
    assert reg["schema"] == confusables.EXPECTED_SCHEMA
    assert set(reg["scripts"]) == set(ALL)
    assert {sid for sid in ALL if not reg["scripts"][sid]["sets"]} == GAPS | {"georgian"}


@pytest.mark.parametrize("sid", ALL)
def test_every_script_has_sets_or_says_why_not(sid: str) -> None:
    data = scripts.load(sid)
    found = confusables.sets(data)
    if sid in GAPS:
        assert found == []
        assert confusables.gap(data)
        return
    assert found, sid
    assert confusables.gap(data) == ""
    inv = confusables.inventory(data)
    for s in found:
        assert len(s.letters) >= 2
        assert len(set(s.glyphs)) == len(s.glyphs)
        assert all(g in inv for g in s.glyphs)
        assert s.basis in confusables.BASES
        assert s.tell and s.source


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda r: r["scripts"]["greek"]["sets"][0].update(letters=["ζ"]), "two or more"),
        (lambda r: r["scripts"]["greek"]["sets"][0].update(letters=["ζ", "z"]), "not a letter"),
        (lambda r: r["scripts"]["greek"]["sets"][0].update(letters=["ζ", "ζ"]), "repeats"),
        (lambda r: r["scripts"]["greek"]["sets"][0].update(source="nowhere"), "unknown source"),
        (lambda r: r["scripts"]["greek"]["sets"][0].update(tell=" "), "tell"),
        (lambda r: r["scripts"].pop("greek"), "no entry for: greek"),
        (lambda r: r["scripts"].update(klingon={"sets": [], "gap": "x"}), "unknown"),
        (lambda r: r["scripts"]["georgian"].update(gap=""), "gap"),
        (lambda r: r["scripts"]["greek"].update(gap="none"), "no gap"),
        (lambda r: r["sources"].update(unused="A book."), "never cited"),
        (lambda r: r.update(schema="hand-script.confusables/0"), "unsupported schema"),
        (
            lambda r: r["scripts"]["greek"]["sets"].append(r["scripts"]["greek"]["sets"][0]),
            "duplicate set",
        ),
    ],
)
def test_parse_rejects_broken_entries(mutate, message: str) -> None:
    raw = copy.deepcopy(_raw())
    mutate(raw)
    with pytest.raises(confusables.ConfusableError, match=message):
        confusables.parse(raw)


def test_formation_notes_agree_with_the_tell_notes() -> None:
    """Where the data file's own formation note names the distinguishing feature."""
    by_tell = {
        (sid, s.glyphs): s.tell
        for sid in ("hebrew", "thai", "old-english", "syriac")
        for s in confusables.sets(scripts.load(sid))
    }
    assert "gap" in by_tell[("hebrew", ("ה", "ח", "ת"))]
    assert "notch" in by_tell[("thai", ("ด", "ต"))]
    assert "triangular" in by_tell[("old-english", ("þ", "ƿ", "p"))]
    assert "dot below" in by_tell[("syriac", ("ܕ", "ܪ"))]


# --- computed sets --------------------------------------------------------------------


def test_shape_points_spread_along_the_strokes() -> None:
    pts = confusables.shape_points(["M10 50 L90 50"])
    assert len(pts) == confusables.SAMPLES
    assert pts[0] == (10.0, 50.0)
    assert pts[-1] == pytest.approx((90.0, 50.0))
    two = confusables.shape_points(["M10 10 L90 10", "M10 90 L30 90"])
    assert len(two) >= confusables.SAMPLES - 1
    assert sum(1 for _, y in two if y == 90) >= 2  # every stroke gets at least two points


def test_shape_distance_is_zero_for_the_same_letter_and_symmetric() -> None:
    data = scripts.load("katakana")
    paths = {x["lower"]: x["stroke_paths"] for x in data["letters"]}
    assert confusables.shape_distance(paths["シ"], paths["シ"]) == (0.0, "same shape")
    ab = confusables.shape_distance(paths["ソ"], paths["ン"])[0]
    ba = confusables.shape_distance(paths["ン"], paths["ソ"])[0]
    assert ab == pytest.approx(ba)
    assert confusables.shape_distance(paths["ア"], paths["ニ"])[0] > confusables.SHAPE_LIMIT


def test_stroke_pairs_find_the_textbook_pairs() -> None:
    found = {
        sid: {
            frozenset((a, b)): rel for a, b, _, rel in confusables.stroke_pairs(scripts.load(sid))
        }
        for sid in ("hiragana", "katakana", "hangul")
    }
    for a, b in (("る", "ろ"), ("ぬ", "め"), ("は", "ほ"), ("ね", "れ"), ("れ", "わ")):
        assert found["hiragana"][frozenset((a, b))] == "same shape"
    for a, b in (("ソ", "ン"), ("ク", "タ")):
        assert frozenset((a, b)) in found["katakana"]
    assert found["hangul"][frozenset(("ㅏ", "ㅓ"))] == "mirror image (left-right)"
    assert found["hangul"][frozenset(("ㅗ", "ㅜ"))] == "mirror image (top-bottom)"
    for _a, _b, d, _ in confusables.stroke_pairs(scripts.load("hangul")):
        assert d <= confusables.SHAPE_LIMIT
    # Greek is drawn, but its small letters are outside the calibrated set: no shape pairs.
    assert strokes.has_strokes(scripts.load("greek"))
    for sid in ("greek", "latin", "cyrillic", "old-english"):
        assert confusables.stroke_pairs(scripts.load(sid)) == ()
    # Hanzi fill the cell like kana, so their shape pairs stay.
    assert confusables.stroke_pairs(scripts.load("hanzi"))


def test_mark_pairs_from_unicode_decomposition() -> None:
    cyr = {(a, b) for a, b, _ in confusables.mark_pairs(scripts.load("cyrillic"))}
    assert cyr == {("е", "ё"), ("и", "й")}
    ben = {(a, b) for a, b, _ in confusables.mark_pairs(scripts.load("bengali"))}
    assert {("ড", "ড়"), ("ঢ", "ঢ়"), ("য", "য়")} <= ben
    for a, b, _ in confusables.mark_pairs(scripts.load("arabic")):
        assert unicodedata.normalize("NFD", b).startswith(unicodedata.normalize("NFD", a))
    assert confusables.mark_pairs(scripts.load("latin")) == []


def test_count_pairs_are_ogham_neighbours() -> None:
    found = confusables.count_pairs(scripts.load("ogham"))
    assert len(found) == 16  # four aicmí, four neighbouring counts each
    assert ("ᚄ", "ᚅ", "aicme beithe", 4) in found
    assert confusables.count_pairs(scripts.load("greek")) == []


def test_computed_pair_inside_a_literature_set_is_evidence_not_a_new_set() -> None:
    found = confusables.sets(scripts.load("katakana"))
    son = next(s for s in found if s.glyphs == ("ソ", "ン"))
    assert son.basis == "literature"
    assert any("stroke paths" in e for e in son.evidence)
    keys = [frozenset(s.glyphs) for s in found]
    assert keys.count(frozenset(("ソ", "ン"))) == 1
    assert any(s.basis == "strokes" for s in found)  # pairs no book names still appear


# --- minimal pairs --------------------------------------------------------------------


def test_swap_handles_hangul_blocks_and_longer_letters() -> None:
    assert confusables.swap("아", "ㅏ", "ㅓ", set()) == "어"
    assert confusables.swap("한글", "ㄴ", "ㄹ", set()) == "할글"  # the final ㄴ
    glyphs = set(confusables.inventory(scripts.load("bengali")))
    assert confusables.swap("ড়", "ড", "ঢ", glyphs) is None  # ড inside ড় is not ড
    assert confusables.swap("abc", "b", "d", set()) == "adc"
    assert confusables.swap("abc", "q", "d", set()) is None


@pytest.mark.parametrize("sid", sorted(set(ALL) - GAPS))
def test_word_pairs_differ_by_one_letter_of_the_set(sid: str) -> None:
    data = scripts.load(sid)
    forms = {vocabulary.key(w.form) for w in vocabulary.vocabulary(data)}
    for s in confusables.sets(data):
        wps = confusables.word_pairs(data, s)
        assert len(wps) <= confusables.WORDS_PER_SET
        for wp in wps:
            assert vocabulary.key(wp.word) in forms
            assert wp.partner != wp.word
            assert wp.original in s.letters and wp.swapped in s.letters
            assert wp.partner_is_word == (vocabulary.key(wp.partner) in forms)


def test_greek_minimal_pairs_swap_nu_and_upsilon() -> None:
    data = scripts.load("greek")
    nu = next(s for s in confusables.sets(data) if s.glyphs == ("ν", "υ"))
    wps = confusables.word_pairs(data, nu)
    assert wps
    assert wps[0].partner == wps[0].word.replace(wps[0].original.glyph, wps[0].swapped.glyph, 1)


# --- the log and the review pack ------------------------------------------------------------


def test_log_entry_records_confused_pairs() -> None:
    e = log.make_entry(DAY, "katakana", 5, confused=["シ / ツ"])
    assert e["confused"] == ["シ/ツ"]
    assert "confused" not in log.make_entry(DAY, "katakana", 5)
    for bad in ("シツ", "シ/シ", "/ツ", "シ/ツ/ソ"):
        with pytest.raises(ValueError, match="two different letters"):
            log.make_entry(DAY, "katakana", 5, confused=[bad])


def test_log_read_validates_confused(tmp_path: Path) -> None:
    assert len(log.read(LOG)) == 6
    bad = tmp_path / "bad.jsonl"
    bad.write_text(
        '{"date": "2026-12-01", "script": "greek", "minutes": 5, "characters": 0, '
        '"lines": 0, "confused": "ν/υ"}\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="confused must be a list"):
        log.read(bad)
    bad.write_text(
        '{"date": "2026-12-01", "script": "greek", "minutes": 5, "characters": 0, '
        '"lines": 0, "confused": ["νυ"]}\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match=r"bad\.jsonl:1"):
        log.read(bad)


def test_logged_tally_weights_recent_errors_and_skips_the_rest() -> None:
    tally = confusables.logged(scripts.load("katakana"), log.read(LOG), DAY)
    shitsu = frozenset(("シ", "ツ"))
    assert tally.counts[shitsu] == 2  # once as katakana, once under the alias kana
    assert tally.weights[shitsu] == 4  # both within RECENT_DAYS
    assert tally.weights[frozenset(("ク", "タ"))] == 1  # 91 days old
    assert frozenset(("コ", "ユ")) not in tally.counts  # dated after the review day
    assert tally.ignored == ("x/y",)
    hira = confusables.logged(scripts.load("hiragana"), log.read(LOG), DAY)
    assert hira.counts == {frozenset(("ぬ", "め")): 1}


def test_review_orders_sets_by_the_log() -> None:
    chosen, _ = confusables.review(scripts.load("katakana"), log.read(LOG), DAY, n_sets=5)
    assert [rs.cset.glyphs for rs in chosen] == [
        ("シ", "ツ"),
        ("ソ", "ン"),
        ("ヌ", "メ"),
        ("ク", "タ"),
        ("コ", "ユ"),
    ]
    assert [rs.weight for rs in chosen] == [4, 2, 2, 1, 0]
    assert chosen[2].cset.basis == "log"  # a logged pair in no set becomes a set
    assert len(chosen[0].read) > len(chosen[-1].read)  # heavier sets drill longer
    for rs in chosen:
        assert len(rs.read) == len(rs.write) == confusables.drill_length(rs.cset, rs.weight)
        assert set(rs.read) == set(rs.write) == set(rs.cset.letters)


def test_review_without_a_log_keeps_the_usual_order() -> None:
    data = scripts.load("arabic")
    chosen, tally = confusables.review(data, [], DAY)
    assert tally.counts == {}
    assert [rs.cset for rs in chosen] == confusables.sets(data)[: confusables.REVIEW_SETS]
    with pytest.raises(ValueError):
        confusables.review(data, [], DAY, n_sets=0)


def test_review_order_depends_on_the_date_only_through_the_drills() -> None:
    data = scripts.load("hangul")
    a, _ = confusables.review(data, [], DAY)
    b, _ = confusables.review(data, [], DAY)
    c, _ = confusables.review(data, [], date(2026, 12, 2))
    assert a == b
    assert [x.cset for x in a] == [x.cset for x in c]
    assert [x.read for x in a] != [x.read for x in c]


# --- the sheets ---------------------------------------------------------------------------


@pytest.mark.parametrize("sid", ALL)
def test_sheets_are_deterministic_and_show_every_set(sid: str) -> None:
    data = scripts.load(sid)
    tell = confusables.tell_apart_sheet(data)
    pairs = confusables.minimal_pairs_sheet(data)
    rev = confusables.review_sheet(data, [], DAY)
    assert tell == confusables.tell_apart_sheet(data)
    assert pairs == confusables.minimal_pairs_sheet(data)
    assert rev == confusables.review_sheet(data, [], DAY)
    if sid in GAPS:
        for page in (tell, pairs, rev):
            assert confusables.gap(data).split(":")[0] in page
        return
    for s in confusables.sets(data):
        assert all(g in tell for g in s.glyphs)
        assert s.tell.replace("'", "&#x27;") in tell
    n_pairs = sum(len(confusables.pairs(s)) for s in confusables.sets(data))
    assert pairs.count('<td class="n">set ') >= n_pairs
    assert "Answers" in pairs and "Answers" in rev


def test_review_sheet_from_the_log_passes_the_print_audit() -> None:
    page = confusables.review_sheet(scripts.load("katakana"), log.read(LOG), DAY)
    assert "5 logged confusions" in page  # シ/ツ twice, ソ/ン, ク/タ, ヌ/メ
    assert "x/y" in page
    for paper_id in paper.PAPERS:
        assert paper.audit(paper.apply(page, paper_id), paper_id) == []


def test_site_lists_three_confusable_pages_per_script() -> None:
    names = {p.filename: p for p in site.pages(DAY)}
    for sid in ALL:
        for suffix, kind in (
            ("confusables", "confusables"),
            ("minimal-pairs", "minimal-pairs"),
            ("confusables-review", "confusables-review"),
        ):
            page = names[f"{sid}-{suffix}.html"]
            assert page.kind == kind and page.groups == (sid,)


# --- the CLI --------------------------------------------------------------------------------


def test_cli_lists_and_prints_json(capsys) -> None:
    assert cli.main(["confusables", "katakana"]) == 0
    out = capsys.readouterr().out
    assert "シ shi  ツ tsu" in out
    assert cli.main(["confusables", "cherokee", "--json"]) == 0
    doc = json.loads(capsys.readouterr().out)
    assert doc["sets"] == [] and doc["gap"]


def test_cli_writes_every_sheet(tmp_path: Path, capsys) -> None:
    for sheet in ("tell-apart", "minimal-pairs"):
        out = tmp_path / f"{sheet}.html"
        assert cli.main(["confusables", "thai", "--sheet", sheet, "-o", str(out)]) == 0
        assert out.read_text(encoding="utf-8").startswith("<!doctype html>")
    out = tmp_path / "review.html"
    args = ["confusables", "katakana", "--sheet", "review", "--file", str(LOG)]
    assert cli.main([*args, "--date", "2026-12-01", "--sets", "3", "-o", str(out)]) == 0
    html = out.read_text(encoding="utf-8")
    assert "size: A4" in html and "size: letter" not in html
    assert cli.main([*args, "--date", "2026-12-01", "--paper", "letter", "-o", str(out)]) == 0
    assert "size: letter" in out.read_text(encoding="utf-8")


def test_cli_review_never_writes_over_the_log(tmp_path: Path, capsys) -> None:
    path = tmp_path / "log.jsonl"
    path.write_text(LOG.read_text(encoding="utf-8"), encoding="utf-8")
    before = path.read_bytes()
    args = ["confusables", "katakana", "--sheet", "review", "--file", str(path)]
    assert cli.main([*args, "-o", str(path)]) == 2
    assert "refusing" in capsys.readouterr().out
    assert path.read_bytes() == before


def test_cli_log_add_records_confused(tmp_path: Path, capsys) -> None:
    path = tmp_path / "log.jsonl"
    argv = ["log", "--file", str(path), "add", "katakana", "--minutes", "5"]
    assert cli.main([*argv, "--confused", "シ/ツ", "--confused", "ソ/ン"]) == 0
    assert log.read(path)[0]["confused"] == ["シ/ツ", "ソ/ン"]
    assert cli.main([*argv, "--confused", "シツ"]) == 2
    assert len(log.read(path)) == 1


def test_ethiopic_has_no_computed_shape_sets() -> None:
    # Drawn in issue #109, but its legs and arches pair off letters no learner confuses.
    assert strokes.has_strokes(scripts.load("ethiopic"))
    found = confusables.sets(scripts.load("ethiopic"))
    assert found
    assert not any(s.basis == "strokes" for s in found)
