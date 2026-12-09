"""`hand-script paper`: blank ruled paper for every writing system and ruling geometry."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from hand_script import blank_paper, cli, paper
from hand_script.scripts import load_script_catalog

CATALOG = load_script_catalog()
SCRIPT_IDS = [s.id for s in CATALOG.scripts]
RULINGS = ("four-line", "abjad-rtl", "head-line", "square-grid")
FIRST_OF = {r: next(s.id for s in CATALOG.scripts if s.ruling == r) for r in RULINGS}
# Guide lines each geometry draws (y positions in `practice.render_ruling_svg`).
GUIDE_Y = {
    "four-line": ["14", "25", "40", "51"],
    "abjad-rtl": ["14", "24", "39", "51"],
    "head-line": ["11", "20", "40", "51"],
}


def _svgs(html: str) -> list[str]:
    return re.findall(r"<svg .*?</svg>", html, flags=re.S)


def test_the_catalog_has_the_23_writing_systems_and_all_four_rulings() -> None:
    assert len(SCRIPT_IDS) == 23
    assert {s.ruling for s in CATALOG.scripts} == set(RULINGS)


@pytest.mark.parametrize("paper_id", list(paper.PAPERS))
@pytest.mark.parametrize("script_id", SCRIPT_IDS)
def test_every_script_gets_a_page_that_passes_the_audit(script_id: str, paper_id: str) -> None:
    page = paper.apply(blank_paper.render_paper(script_id, paper_id=paper_id), paper_id)
    assert paper.audit(page, paper_id) == []
    spec = blank_paper.resolve(script_id)
    svgs = _svgs(page)
    assert len(svgs) == blank_paper.capacity(spec.ruling, paper_id) > 0
    assert all(f"ruling-{spec.ruling}" in s for s in svgs)


@pytest.mark.parametrize("ruling", ["four-line", "abjad-rtl", "head-line"])
def test_line_geometries_draw_their_guide_lines_and_no_model_text(ruling: str) -> None:
    page = blank_paper.render_paper(FIRST_OF[ruling], lines=3)
    svgs = _svgs(page)
    assert len(svgs) == 3
    for svg in svgs:
        ys = re.findall(r'<line x1="0" y1="(\d+)" x2="680" y2="\1"', svg)
        assert ys == GUIDE_Y[ruling]
        # a ruled line carries no trace text (only the direction cue of abjad-rtl)
        texts = re.findall(r"<text[^>]*>(.*?)</text>", svg)
        assert texts == (["RTL &#9665;"] if ruling == "abjad-rtl" else [])
    body = page.split("<main>", 1)[1]
    assert not re.search(r"[^\x00-\x7f]", body)


def test_square_grid_draws_boxes_with_dashed_centre_guides() -> None:
    page = blank_paper.render_paper(FIRST_OF["square-grid"], lines=2)
    svgs = _svgs(page)
    assert len(svgs) == 2
    for svg in svgs:
        assert svg.count("<rect ") == blank_paper.BOXES_PER_ROW
        assert svg.count('stroke-dasharray="3,3"') == 2 * blank_paper.BOXES_PER_ROW
        assert "<text" not in svg


def test_right_to_left_scripts_get_a_right_to_left_page() -> None:
    rtl = {s.id for s in CATALOG.scripts if s.direction == "rtl"}
    assert rtl == {s.id for s in CATALOG.scripts if s.ruling == "abjad-rtl"} != set()
    for sid in SCRIPT_IDS:
        page = blank_paper.render_paper(sid, lines=1)
        want = "rtl" if sid in rtl else "ltr"
        assert f'<html lang="en" dir="{want}">' in page
    svg = _svgs(blank_paper.render_paper(FIRST_OF["abjad-rtl"], lines=1))[0]
    assert 'text-anchor="end"' in svg and "RTL" in svg  # the cue sits at the right edge


def test_page_direction_does_not_flip_the_ruling_cue() -> None:
    page = blank_paper.render_paper(FIRST_OF["abjad-rtl"], lines=1)
    assert 'dir="rtl"' in page
    assert re.search(r"svg\.ruling\s*\{\s*direction:\s*ltr;", page)


def test_lines_option_and_capacity() -> None:
    sid = FIRST_OF["four-line"]
    assert len(_svgs(blank_paper.render_paper(sid, lines=5))) == 5
    full = blank_paper.capacity("four-line")
    assert len(_svgs(blank_paper.render_paper(sid))) == full
    assert blank_paper.capacity("four-line", "letter") < full
    with pytest.raises(ValueError, match="at least 1"):
        blank_paper.render_paper(sid, lines=0)
    with pytest.raises(ValueError, match="do not fit"):
        blank_paper.render_paper(sid, lines=full + 1)
    with pytest.raises(KeyError):
        blank_paper.render_paper("klingon")


def test_aliases_resolve_and_output_is_deterministic() -> None:
    assert blank_paper.resolve("Persian").id == "arabic"
    assert blank_paper.resolve("hiragana").id == "kana"
    a = blank_paper.render_paper("greek", lines=4)
    assert a == blank_paper.render_paper("greek", lines=4)
    assert a != blank_paper.render_paper("greek", lines=5)


@pytest.mark.parametrize("paper_id", list(paper.PAPERS))
def test_command_writes_the_page_for_the_paper(paper_id: str, tmp_path: Path, capsys) -> None:
    out = tmp_path / "p.html"
    assert cli.main(["paper", "hebrew", "--paper", paper_id, "-o", str(out)]) == 0
    assert str(out) in capsys.readouterr().out
    html = out.read_text(encoding="utf-8")
    assert paper.get(paper_id).page_rule() in html
    assert paper.audit(html, paper_id) == []
    first = html
    assert cli.main(["paper", "hebrew", "--paper", paper_id, "-o", str(out)]) == 0
    capsys.readouterr()
    assert out.read_text(encoding="utf-8") == first


def test_command_default_file_name(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.chdir(tmp_path)
    assert cli.main(["paper", "latin", "--lines", "3"]) == 0
    assert capsys.readouterr().out.strip() == "paper-latin-a4.html"
    assert len(_svgs((tmp_path / "paper-latin-a4.html").read_text(encoding="utf-8"))) == 3


@pytest.mark.parametrize(
    "argv",
    [["paper", "klingon"], ["paper", "latin", "--lines", "0"], ["paper", "latin", "--lines", "99"]],
)
def test_bad_input_exits_2_with_a_message(argv: list[str], capsys) -> None:
    assert cli.main(argv) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("hand-script paper: ")
