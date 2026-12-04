"""Typology atlas: every registry script, seven properties, worked examples from the data."""

from __future__ import annotations

from datetime import date
from html import escape
from pathlib import Path

import pytest

from hand_script import cli, conventions, joining, paper, scripts, site, typology_atlas
from hand_script.atlas import render_atlas
from hand_script.scripts import load_script_catalog

ROOT = Path(__file__).resolve().parents[1]
CATALOG = load_script_catalog()
PROFILES = {p.spec.id: p for p in typology_atlas.profiles()}


def test_every_registry_script_appears_in_matrix_and_has_a_page() -> None:
    html = typology_atlas.render()
    matrix, *pages = html.split('<section class="page">')
    assert len(pages) == len(CATALOG.scripts)
    assert [p.spec.id for p in typology_atlas.profiles()] == [s.id for s in CATALOG.scripts]
    for spec, page in zip(CATALOG.scripts, pages, strict=True):
        assert f'<td class="s">{escape(spec.name)}</td>' in matrix
        assert page.startswith(f"<h2>{escape(spec.name)}</h2>")
        for prop in typology_atlas.PROPERTIES:
            assert f'<td class="p">{prop}</td>' in page, (spec.id, prop)
    assert matrix.count('<td class="s">') == len(CATALOG.scripts)


def test_every_alphabet_data_file_belongs_to_one_registry_script() -> None:
    seen = [f for p in PROFILES.values() for f in p.files]
    assert sorted(seen) == sorted(scripts.available())
    assert PROFILES["kana"].files == ("hiragana", "katakana")
    assert PROFILES["latin"].files[0] == "latin"
    assert PROFILES["tifinagh"].files == ("tifinagh",)


def test_the_typology_fields_validate() -> None:
    assert typology_atlas.validate() == []


def test_type_and_direction_come_from_the_registry() -> None:
    for spec in CATALOG.scripts:
        p = PROFILES[spec.id]
        assert p.row("Type").short == spec.typology
        assert spec.encoded_unit in p.row("Type").value
        assert p.row("Type").example.startswith(spec.exemplars[0].glyph)
        assert p.row("Direction").short == spec.direction
        if p.files:
            data = scripts.load(p.files[0])
            assert data["direction"] == spec.direction
            assert p.row("Direction").example.startswith(data["copy_lines"][0]["words"][0]["w"])


def test_case_is_computed_from_the_letter_tables() -> None:
    for sid, p in PROFILES.items():
        if not p.files:
            assert p.row("Case").short == "-"
            continue
        data = scripts.load(p.files[0])
        bicameral = any(letter["upper"] for letter in data["letters"])
        assert p.row("Case").short == ("two cases" if bicameral else "one case"), sid
    assert {s for s, p in PROFILES.items() if p.row("Case").short == "two cases"} == {
        "latin",
        "greek",
        "cyrillic",
        "armenian",
        "coptic",
    }
    assert PROFILES["greek"].row("Case").example == "Α α (alpha)"


def test_vowel_examples() -> None:
    assert PROFILES["hebrew"].row("Vowels").example == "בַ = bet + pataḥ: a"
    assert PROFILES["devanagari"].row("Vowels").example == "का = ka + ā-sign: kā"
    assert PROFILES["phoenician"].row("Vowels").short == "not written"
    assert PROFILES["phoenician"].row("Vowels").example.startswith("𐤀𐤓𐤍 = ʾrn")
    assert PROFILES["ethiopic"].row("Vowels").example.startswith("ሀ ሁ ሂ ሃ ሄ ህ ሆ = hä")
    assert PROFILES["kana"].row("Vowels").example.startswith("か = ka")
    assert PROFILES["greek"].row("Vowels").example.startswith("Α α = a")


def test_joining_uses_joining_json_where_it_covers_the_script() -> None:
    for sid, p in PROFILES.items():
        entry = joining.for_script(p.files[0]) if p.files else None
        row = p.row("Joining")
        if entry is not None:
            assert row.short == typology_atlas.JOINING_KINDS[entry["model"]]
            assert row.example.startswith(entry["drills"][0]["word"])
        else:
            assert row.short in typology_atlas.JOINING_KINDS.values(), sid
    assert PROFILES["arabic"].row("Joining").example == "بسم (Quran 1:1): 1 piece: بسم"
    assert PROFILES["hangul"].row("Joining").example.startswith("아 = ㅇ + ㅏ")


def test_numeral_examples_are_recomputed() -> None:
    for sid, p in PROFILES.items():
        entry = conventions.for_script(p.files[0]) if p.files else None
        row = p.row("Numerals")
        if entry is None or not entry["numerals"]:
            assert row.example == "-", sid
            continue
        ns = entry["numerals"][0]
        ex = ns["examples"][0]
        assert row.example == f"{ex['written']} = {ex['value']} ({ex['how']})"
        assert conventions.number_value(ns, ex["written"]) == ex["value"]
    assert PROFILES["latin"].row("Numerals").example == "XIV = 14 (X 10 + IV 4)"
    assert PROFILES["ogham"].row("Numerals").short == "none"


def test_descent_follows_the_family_tree_or_a_cited_route() -> None:
    assert (
        PROFILES["latin"]
        .row("Descent")
        .value.startswith("Phoenician → Greek → Etruscan and the Old Italic alphabets → Latin")
    )
    assert PROFILES["arabic"].row("Descent").short == "from Nabataean"
    assert PROFILES["phoenician"].row("Descent").short == "root of the tree"
    assert PROFILES["greek"].row("Descent").example == "𐤀 ʾālep (ox) → Α"
    assert PROFILES["cyrillic"].row("Descent").example == "а: From Greek Α"
    assert PROFILES["devanagari"].row("Descent").value.startswith("Brahmi → Gupta → Devanagari")
    assert "ক ka" in PROFILES["devanagari"].row("Descent").example
    assert PROFILES["armenian"].row("Descent").short == "Devised by Mesrop Mashtots"
    # every page cites its sources: the typology authority and the descent source
    for p in PROFILES.values():
        assert p.sources[0] == f"Typology: {CATALOG.typology_authority}"
        assert any(s.startswith("Descent: ") for s in p.sources)
    assert any("Naveh" in s for s in PROFILES["greek"].sources)
    assert any("McManus" in s for s in PROFILES["ogham"].sources)


def test_descent_examples_from_notes_and_copy_lines() -> None:
    cherokee = PROFILES["cherokee"].row("Descent").example
    assert cherokee.startswith("Read the shape, never the Latin look-alike: Ꭰ is a")
    ogham = PROFILES["ogham"].row("Descent").example
    assert "the Latin on the stone reads AVITORIA FILIA CUNIGNI" in ogham
    # only where the data holds no evidence at all is the cell left without an example
    none = {sid for sid, p in PROFILES.items() if p.row("Descent").example == "-"}
    assert none == {"kanji", "ethiopic", "tifinagh", "runic"}
    html = typology_atlas.render()
    assert html.count(typology_atlas.NO_EXAMPLE) == sum(
        r.example == "-" for p in PROFILES.values() for r in p.rows
    )


def test_unicameral_case_quotes_the_files_note() -> None:
    row = PROFILES["cherokee"].row("Case")
    assert row.short == "one case"
    assert "traditionally unicameral" in row.value
    assert "no capital" not in row.example
    assert "There are no capitals" in PROFILES["georgian"].row("Case").value
    assert (
        PROFILES["ogham"]
        .row("Vowels")
        .value.startswith("Vowels are letters of their own: the fourth group")
    )


def test_descent_examples_are_never_shape_notes() -> None:
    # "hangs from the headline" or "descends below the baseline" are not lineage
    for sid in ("thai", "runic", "cherokee"):
        ex = PROFILES[sid].row("Descent").example
        assert "below the baseline" not in ex and "rising" not in ex, sid


def test_validate_reports_missing_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = typology_atlas._raw_entries()
    broken = {k: dict(v) for k, v in raw.items()}
    del broken["greek"]["vowels"]
    broken["arabic"]["joining"] = {"kind": "separate", "note": "x"}
    broken["latin"]["descent"] = {"route": ["a", "b"], "note": "x", "source": "y"}
    del broken["thai"]["descent"]
    monkeypatch.setattr(typology_atlas, "_raw_entries", lambda: broken)
    problems = typology_atlas.validate()
    assert any(p.startswith("greek: vowels") for p in problems)
    assert any(p.startswith("arabic: joining is given by joining.json") for p in problems)
    assert any(p.startswith("latin: descent is given by the family tree") for p in problems)
    assert any(p.startswith("thai: descent needs") for p in problems)
    with pytest.raises(ValueError):
        typology_atlas.profiles()


def test_rtl_runs_are_isolated() -> None:
    assert typology_atlas.isolate_rtl("بسم = bismi") == '<bdi dir="rtl">بسم</bdi> = bismi'
    assert typology_atlas.isolate_rtl("a <b>") == "a &lt;b&gt;"
    html = typology_atlas.render()
    assert '<bdi dir="rtl">בראשית</bdi>' in html


@pytest.mark.parametrize("paper_id", list(paper.PAPERS))
def test_print_audit(paper_id: str) -> None:
    html = paper.apply(typology_atlas.render(), paper_id)
    assert paper.audit(html, paper_id) == []


def test_committed_sheet_site_atlas_link_and_cli(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    html = typology_atlas.render()
    assert (ROOT / "sheets" / "typology-atlas.html").read_text(encoding="utf-8") == html
    assert 'href="typology-atlas.html"' in render_atlas()
    pages = {p.filename: p for p in site.pages(date(2026, 12, 1))}
    assert pages["typology-atlas.html"].kind == "reference"
    out = tmp_path / "t.html"
    assert cli.main(["typology-atlas", "--paper", "letter", "-o", str(out)]) == 0
    assert str(out) in capsys.readouterr().out
    assert out.read_text(encoding="utf-8") == paper.apply(html, "letter")
