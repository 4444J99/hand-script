"""Every glyph on every sheet draws: the font registry, the glyph check of every page at
both paper sizes, its report in docs/GLYPHS.md, and the check's own fault cases."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from hand_script import cli, fonts, glyphs, marks, paper, scripts

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "GLYPHS.md"
STACK = "Helvetica, " + paper.FALLBACK_FONTS + ", sans-serif"


def _page(body: str, css: str = "") -> str:
    return (
        f"<!doctype html><html><head><title>T ⴰ</title><style>{css}</style></head>"
        f"<body>{body}</body></html>"
    )


# --- the registry ---------------------------------------------------------------------


def test_registry_is_valid_open_licensed_and_pinned() -> None:
    doc = fonts.load()
    assert fonts.validate(doc) == []
    faces = doc["faces"]
    assert len(faces) == 25
    for f in faces:
        assert f["license"] == "OFL-1.1"
        assert "/LICENSE" in f["license_url"]
        assert f["file"].startswith(f["family"].replace(" ", ""))
    # every registered face is named in a stack the pages use
    named = (
        set(paper.families(paper.FALLBACK_FONTS))
        | set(paper.families(paper.MONO_FONTS))
        | {"Noto Sans"}
    )
    assert set(fonts.families()) <= named
    # the faces the marks drills are checked in come from the registry
    assert set(marks.FONT_SOURCES) == set(fonts.families())
    assert {e["font"] for e in marks.load()["scripts"]} <= set(fonts.families())


def test_coverage_lookup() -> None:
    assert fonts.covers("Noto Serif", ord("A"))
    assert fonts.covers("Noto Serif", ord("ω"))
    assert not fonts.covers("Noto Serif", ord("א"))
    assert fonts.covers("Noto Serif Hebrew", ord("א"))
    assert fonts.covers("Noto Serif KR", ord("한"))
    assert fonts.covers("Noto Sans Tifinagh", ord("ⴰ"))
    # The Glagolitic letters that Cyrillic formation notes name (Ⰶ for ж ...).
    assert fonts.covers("Noto Sans Glagolitic", ord("Ⰶ"))
    assert not fonts.covers("Noto Sans Runic", 0x10FFFF)
    with pytest.raises(KeyError):
        fonts.face("Comic Sans")


def test_ranges_round_trip() -> None:
    cps = {0x20, 0x21, 0x22, 0x41, 0x3042, 0x3043}
    text = fonts.format_ranges(cps)
    assert text == "20-22 41 3042-3043"
    expanded = {c for a, b in fonts.parse_ranges(text) for c in range(a, b + 1)}
    assert expanded == cps
    with pytest.raises(fonts.FontsError):
        fonts.parse_ranges("20-zz")


def _broken(change) -> list[str]:
    doc = copy.deepcopy(fonts.load())
    change(doc)
    return fonts.validate(doc)


def test_validate_rejects_bad_registries() -> None:
    assert _broken(lambda d: d.update(schema="x"))
    assert _broken(lambda d: d["faces"][0].update(license="proprietary"))
    assert _broken(lambda d: d["faces"][0].update(url="https://example.com/main/NotoSerif.ttf"))
    assert _broken(lambda d: d["faces"][0].update(sha256="abc"))
    assert _broken(lambda d: d["faces"][0].update(covers="41-5A 50-60"))  # overlap
    assert _broken(lambda d: d["faces"][0].update(covers="5A-41"))  # backwards
    assert _broken(lambda d: d["faces"][0].update(covers=""))
    assert _broken(lambda d: d["faces"][0].pop("license_url"))
    assert _broken(lambda d: d["faces"].append(copy.deepcopy(d["faces"][0])))


def test_recorded_coverage_matches_the_font_files() -> None:
    if len(fonts.font_files()) < len(fonts.load()["faces"]):
        pytest.skip("faces not fetched (hand-script fonts --fetch)")
    assert fonts.coverage_record() == fonts.load()


# --- every page draws --------------------------------------------------------------------


@pytest.mark.parametrize("paper_id", list(paper.PAPERS))
def test_every_page_draws_every_glyph(paper_id: str) -> None:
    result = next(r for r in glyphs.check_all() if r.paper == paper_id)
    assert result.pages > 400
    assert [(p.page, p.cluster, p.reason) for p in result.problems] == []
    # every script with an alphabet data file has pages, all drawn by registered faces
    for sid in scripts.available():
        group = result.groups[sid]
        assert group.pages and group.clusters, sid
        drawn = set().union(*group.faces.values())
        assert drawn == group.clusters, sid


def test_every_script_stack_names_a_face_for_all_its_letters() -> None:
    """A new script cannot ship without a registered face for its letters."""
    for sid in scripts.available():
        data = scripts.load(sid)
        forms = [f for letter in data["letters"] for f in letter["practice"]]
        for form in forms:
            for cl in glyphs.clusters(form):
                assert glyphs.drawing_face(data["font"], cl), (sid, cl)


def test_glyph_report_is_current() -> None:
    assert DOC.read_text(encoding="utf-8") == glyphs.render_markdown(glyphs.check_all())
    text = DOC.read_text(encoding="utf-8")
    assert "None: at A4 and US Letter" in text
    for f in fonts.load()["faces"]:
        assert f"| {f['family']} | {f['version']} | [OFL-1.1]" in text


# --- the check itself ----------------------------------------------------------------------


def test_clusters() -> None:
    assert glyphs.clusters("ἄνδρα μοι") == ["ἄ", "ν", "δ", "ρ", "α", "μ", "ο", "ι"]
    assert glyphs.clusters("בְּרֵא") == ["בְּ", "רֵ", "א"]
    assert glyphs.clusters("कि क्ष") == ["कि", "क्", "ष"]
    # a mark after a space starts its own cluster; format characters draw nothing
    assert glyphs.clusters("and ่ x") == ["a", "n", "d", "่", "x"]
    assert glyphs.clusters("می‌کند") == ["م", "ی", "ک", "ن", "د"]
    assert glyphs.clusters("a‍b") == ["a‍", "b"]


def test_text_runs_follow_the_cascade() -> None:
    html = _page(
        '<p>Alpha <span class="g">ω</span></p><code>x</code><svg><text font-family="'
        '\'Noto Sans\', sans-serif">7</text></svg><div class="s">s</div>',
        css=f"body {{ font-family: {STACK}; }} .g {{ font-family: 'Noto Serif', serif; }} "
        ".s { font: 12pt/1.2 'Noto Sans Mono', monospace; }",
    )
    runs = dict((text, stack) for stack, text in glyphs.text_runs(html))
    assert runs["Alpha "] == STACK
    assert runs["ω"] == "'Noto Serif', serif"
    assert runs["x"] == "monospace"  # the browser's own style for <code>
    assert runs["7"] == "'Noto Sans', sans-serif"
    assert runs["s"] == "'Noto Sans Mono', monospace"
    assert "T ⴰ" not in runs  # the title is not drawn
<<<<<<< HEAD
    reset = _page("<p>abc</p>", css="p { font-family:'Noto Serif'; font:12pt Arial; }")
    assert glyphs.text_runs(reset) == [("Arial", "abc")]
    specific = _page(
        '<p id="x">abc</p>', css="#x { font-family:'Noto Serif',serif; } p { font:12pt Arial; }"
    )
    assert glyphs.text_runs(specific) == [("'Noto Serif',serif", "abc")]
||||||| 209f380
=======
    reset = _page("<p>abc</p>", css="p { font-family:'Noto Serif'; font:12pt Arial; }")
    assert glyphs.text_runs(reset) == [("Arial", "abc")]
    shorthand = _page(
        '<p id="x">abc</p><div lang="ar">ا</div>',
        css="body { font-family: serif } #x { font-family: 'Noto Serif', serif } "
        "p { font: 12pt Arial, sans-serif } div { font: 12pt 'Noto Sans Arabic', serif }",
    )
    assert glyphs.text_runs(shorthand) == [
        ("'Noto Serif', serif", "abc"),
        ("'Noto Sans Arabic', serif", "ا"),
    ]
    # `font: inherit` after a sized shorthand drops the earlier family for the parent's
    inherited = _page(
        "<p>abc</p>", css="body { font-family: serif } p { font: 12pt Arial; font: inherit }"
    )
    assert glyphs.text_runs(inherited) == [("serif", "abc")]
>>>>>>> origin/main


def test_faults_are_found() -> None:
    def faults(body: str, css: str = f"body {{ font-family: {STACK}; }}") -> list:
        return [(c, f) for _s, c, f in glyphs.check_page(_page(body, css)) if f is None]

    assert faults("Alpha ⴰ ש") == []
    # a character no registered face has: Linear B
    assert faults("𐀀") == [("𐀀", None)]
    # a stack that names no registered face, as <code> has by default
    assert faults("<code>abc</code>") == [("a", None), ("b", None), ("c", None)]
    assert faults("<code>abc</code>", css=paper.page_css("")) == []
    # a cluster no one face has whole: a Thai mark on a Latin letter
    assert faults("a่") == [("a่", None)]
    assert "no one face" in glyphs._reason(STACK, "a่")
    assert "U+10000" in glyphs._reason(STACK, "𐀀")
    assert glyphs._reason("Arial, sans-serif", "a") == "its stack names no registered face"


def test_page_css_adds_the_monospace_rule() -> None:
    css = paper.page_css("body { font-family: Helvetica, FALLBACK_FONTS, sans-serif; }")
    assert "FALLBACK_FONTS" not in css
    assert paper.MONO_RULE in css
    assert "Noto Sans Mono" in paper.MONO_FONTS


def test_cli(capsys) -> None:
    assert cli.main(["fonts"]) == 0
    out = capsys.readouterr().out
    assert "Noto Serif Tibetan 2.103 (OFL-1.1)" in out
    assert cli.main(["fonts", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["family"] == "Noto Serif"
    assert cli.main(["glyphs"]) == 0
    assert "every cluster drawn by a registered face" in capsys.readouterr().out
