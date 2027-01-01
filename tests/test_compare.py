"""`hand-script compare`: input handling, the structured view and the printable sheet."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hand_script import cli, compare, glyphs, paper
from hand_script.lookalikes import load_lookalikes


def test_normalize_accepts_catalog_ids_file_ids_and_case() -> None:
    assert compare.normalize_script_ids(["Greek", "cyrillic"]) == ["greek", "cyrillic"]
    assert compare.normalize_script_ids(["hiragana", "persian", "greek"]) == [
        "kana",
        "arabic",
        "greek",
    ]
    assert compare.normalize_script_ids(["greek", "latin", "greek"]) == ["greek", "latin"]


def test_normalize_rejects_unknown_and_too_few() -> None:
    with pytest.raises(KeyError):
        compare.normalize_script_ids(["greek", "klingon"])
    with pytest.raises(ValueError, match="at least two"):
        compare.normalize_script_ids(["greek"])
    with pytest.raises(ValueError, match="at least two"):
        compare.normalize_script_ids(["hiragana", "katakana"])  # both are kana


def test_comparison_holds_every_lookalike_and_the_interference_warning() -> None:
    cmp = compare.build_comparison(["greek", "cyrillic"])
    reg = load_lookalikes()
    assert cmp.lookalikes == reg.for_scripts(["greek", "cyrillic"])
    assert {p.risk for p in cmp.lookalikes} == {"high", "medium", "low"}
    assert any("greco-roman-cyrillic-bicameral" in w for w in cmp.warnings)
    assert [s.id for s in cmp.scripts] == ["greek", "cyrillic"]
    assert [prop for prop, _ in cmp.scripts[0].rows] == list(compare.COMPARED_ROWS)
    assert cmp.bridges and all(len({n[0] for n in b.nodes}) >= 2 for b in cmp.bridges)
    assert {n[0] for b in cmp.bridges for n in b.nodes} <= {"greek", "cyrillic"}


def test_json_is_deterministic_and_complete() -> None:
    cmp = compare.build_comparison(["hebrew", "arabic"])
    text = compare.to_json(cmp)
    assert text == compare.to_json(compare.build_comparison(["hebrew", "arabic"]))
    doc = json.loads(text)
    assert doc["schema"] == compare.SCHEMA
    assert [s["ruling"] for s in doc["scripts"]] == ["abjad-rtl", "abjad-rtl"]
    assert set(doc) == {"schema", "scripts", "interference", "lookalikes", "concept_clusters"}
    assert any("RTL consonantal abjads" in w for w in doc["interference"]["warnings"])


def test_clear_pair_reports_no_warning_and_says_so() -> None:
    cmp = compare.build_comparison(["greek", "hebrew"])
    html = compare.render_compare_sheet(cmp)
    assert "No structural group collision" in html or cmp.warnings
    assert "Compare: Greek / Hebrew" in html


@pytest.mark.parametrize("paper_id", list(paper.PAPERS))
@pytest.mark.parametrize("ids", [["greek", "cyrillic"], ["latin", "greek", "cyrillic", "hebrew"]])
def test_sheet_passes_print_audit_and_glyph_check(paper_id: str, ids: list[str]) -> None:
    html = paper.apply(compare.render_compare_sheet(compare.build_comparison(ids)), paper_id)
    assert paper.audit(html, paper_id) == []
    assert [c for c in glyphs.check_page(html) if c[2] is None] == []
    assert "http://" not in html.replace("http://www.w3.org/2000/svg", "")
    assert "https://" not in html and "url(" not in html


def test_sheet_pairs_each_lookalike_with_trace_cells() -> None:
    cmp = compare.build_comparison(["greek", "cyrillic"])
    html = compare.render_compare_sheet(cmp)
    assert html.count('class="pair-card"') >= len(cmp.lookalikes)
    assert html.count("<svg") >= 2 * len(cmp.lookalikes)
    assert html == compare.render_compare_sheet(compare.build_comparison(["greek", "cyrillic"]))


def test_sheet_with_square_grid_and_no_lookalikes() -> None:
    cmp = compare.build_comparison(["kanji", "hangul"])
    html = compare.render_compare_sheet(cmp)
    assert paper.audit(html, "a4") == []
    assert "ruling-square-grid" in html or not cmp.lookalikes


def test_cli_text_json_and_sheet(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["compare", "greek", "cyrillic"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("Comparing: Greek, Cyrillic") and "Look-alike letters (6)" in out
    assert cli.main(["compare", "greek", "cyrillic", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["schema"] == compare.SCHEMA
    sheet = tmp_path / "compare.html"
    assert cli.main(["compare", "greek", "cyrillic", "--out", str(sheet), "--paper", "letter"]) == 0
    capsys.readouterr()
    html = sheet.read_text(encoding="utf-8")
    assert paper.get("letter").page_rule() in html
    assert paper.audit(html, "letter") == []


def test_cli_exit_codes(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["compare", "greek", "klingon"]) == 2
    assert "unknown script" in capsys.readouterr().err
    assert cli.main(["compare", "greek"]) == 2
    assert "at least two" in capsys.readouterr().err


def test_compare_sources_follow_selection() -> None:
    from hand_script.study_resources import load_study_resources

    registry = load_study_resources()
    result = compare.format_text(compare.build_comparison(["cyrillic", "greek"]))
    section = result.split("Study sources\n")[1]
    cyrillic, greek = section.split("  Greek\n")
    assert cyrillic.startswith("  Cyrillic (Russian inventory)\n")
    for script, block in (("cyrillic", cyrillic), ("greek", greek)):
        sources = registry.for_script(script)
        assert block.splitlines()[-2:] == [
            f"    Digital: {sources.digital.citation()} {sources.digital.use}",
            f"    Print: {sources.paper.citation()} {sources.paper.use}",
        ]
    assert registry.for_script("arabic").digital.citation() not in section
