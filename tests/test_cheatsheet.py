"""`hand-script cheatsheet`: one page per script, from existing data, on both papers."""

from __future__ import annotations

import html
import re
from datetime import date
from pathlib import Path

import pytest

from hand_script import (
    cheatsheet,
    cli,
    confusables,
    conventions,
    joining,
    paper,
    scripts,
    site,
    site_verify,
)

IDS = scripts.available()


def _cells(page: str) -> list[str]:
    return re.findall(r'<div class="cs-cell">', page)


def test_28_alphabet_files_render() -> None:
    assert len(IDS) == 28


@pytest.mark.parametrize("paper_id", list(paper.PAPERS))
@pytest.mark.parametrize("script_id", IDS)
def test_every_file_renders_without_overflow(script_id: str, paper_id: str) -> None:
    page = paper.apply(cheatsheet.render_cheatsheet(script_id), paper_id)
    assert paper.audit(page, paper_id) == []


@pytest.mark.parametrize("script_id", IDS)
def test_letters_shown_and_omitted_are_counted(script_id: str) -> None:
    data = scripts.load(script_id)
    letters = data["letters"]
    page = cheatsheet.render_cheatsheet(script_id)
    assert len(_cells(page)) == min(len(letters), cheatsheet.MAX_LETTERS)
    left_out = len(letters) - cheatsheet.MAX_LETTERS
    if left_out > 0:
        assert f"{left_out} omitted" in page
        assert f"hand-script cards {script_id}" in page
    else:
        assert "omitted" not in page


def test_the_three_long_inventories_are_the_ones_cut() -> None:
    cut = {s for s in IDS if len(scripts.load(s)["letters"]) > cheatsheet.MAX_LETTERS}
    assert cut == {"cherokee", "hanzi", "kangxi-radicals"}


def test_fields_come_from_the_data() -> None:
    data = scripts.load("greek")
    page = cheatsheet.render_cheatsheet("greek")
    first = data["letters"][0]
    assert html.escape(first["name"]) in page and html.escape(first["translit"]) in page
    assert f"{len(first['stroke_paths'])} str." in page
    assert data["translit_system"] in page
    entry = conventions.for_script("greek")
    assert entry is not None
    system = entry["numerals"][0]
    assert system["system"] in page
    assert f"{system['signs'][0]['glyph']} = {system['signs'][0]['value']}" in page
    cset = confusables.sets(data)[0]
    assert html.escape(cset.tell) in page
    assert cset.source in page


def test_hanzi_uses_the_files_stroke_count() -> None:
    letter = scripts.load("hanzi")["letters"][0]
    assert cheatsheet.stroke_count(letter) == letter["strokes"]
    assert f"{letter['strokes']} str." in cheatsheet.render_cheatsheet("hanzi")


def test_a_script_without_stroke_data_says_so() -> None:
    assert not any(cheatsheet.stroke_count(x) for x in scripts.load("tifinagh")["letters"])
    page = cheatsheet.render_cheatsheet("tifinagh")
    assert "no stroke data" in page and " str." not in page


def test_joining_summary_matches_joining_json() -> None:
    entry = joining.for_script("arabic")
    assert entry is not None
    page = cheatsheet.render_cheatsheet("arabic")
    both = sum(1 for x in entry["letters"] if x["joins"] == "dual")
    assert f"{both} join on both sides" in page
    assert f"{len(entry['ligatures'])} common ligature" in page
    assert "No joining entry" in cheatsheet.render_cheatsheet("greek")


def test_a_script_with_no_numerals_prints_the_files_note() -> None:
    entry = conventions.for_script("ogham")
    assert entry is not None and not entry["numerals"]
    assert html.escape(entry["numerals_note"]) in cheatsheet.render_cheatsheet("ogham")


def test_right_to_left_fills_rows_from_the_right() -> None:
    rtl = cheatsheet.render_cheatsheet("hebrew")
    names = [m for m in re.findall(r'class="cs-name">([^<]*)<', rtl)]
    letters = scripts.load("hebrew")["letters"]
    assert names[: cheatsheet.COLUMNS] == [x["name"] for x in letters[: cheatsheet.COLUMNS]][::-1]
    ltr = cheatsheet.render_cheatsheet("greek")
    first = re.findall(r'class="cs-name">([^<]*)<', ltr)[0]
    assert first == scripts.load("greek")["letters"][0]["name"]


def test_deterministic_bytes() -> None:
    assert cheatsheet.render_cheatsheet("coptic") == cheatsheet.render_cheatsheet("coptic")


def test_unknown_script_raises() -> None:
    with pytest.raises(KeyError):
        cheatsheet.render_cheatsheet("klingon")


def test_cli_writes_the_page_and_rejects_an_unknown_script(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "c.html"
    assert cli.main(["cheatsheet", "greek", "--paper", "letter", "-o", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert "Cheat sheet: Greek" in text
    assert paper.audit(text, "letter") == []
    assert cli.main(["cheatsheet", "nope"]) == 2
    assert "nope" in capsys.readouterr().err


def test_site_includes_every_cheatsheet_and_the_manifest_lists_them(tmp_path: Path) -> None:
    written = site.build_site(tmp_path / "site", date(2026, 1, 5))
    names = {p.name for p in written}
    for sid in IDS:
        assert f"{sid}-cheatsheet.html" in names
    out = tmp_path / "site"
    assert "greek-cheatsheet.html" in (out / site_verify.MANIFEST_NAME).read_text(encoding="utf-8")
    report = site_verify.verify(out)
    assert report.ok, report.problems
    index = (out / "index.html").read_text(encoding="utf-8")
    assert "greek-cheatsheet.html" in index
    contents = (out / "contents-greek.html").read_text(encoding="utf-8")
    assert "greek-cheatsheet.html" in contents
