"""Print quality: every generated sheet checked at US Letter and A4 (`hand_script.paper`)."""

from __future__ import annotations

import json
import re
from datetime import date
from functools import cache
from pathlib import Path

import pytest

from hand_script import (
    cli,
    log,
    packet,
    paper,
    report,
    review,
    scripts,
    sequencing,
    sheets,
    site,
    today,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_LOG = ROOT / "tests" / "fixtures" / "practice-log.jsonl"
START = date(2026, 12, 1)


@cache
def all_pages() -> tuple[tuple[str, str, str], ...]:
    """(file name, kind, html) of every page the commands make, at their defaults."""
    out = [(p.filename, p.kind, p.html) for p in site.pages(START)]
    entries = log.read(FIXTURE_LOG)
    for sid in ("greek", "arabic", "hanzi"):
        out.append((f"packet-{sid}", "packet", packet.packet(scripts.load(sid), entries, START)))
    rep = report.build_report(entries, START)
    out.append(("report", "report", report.render_report(rep)))
    step = sequencing.next_step(entries, START)
    out.append(("next", "next", sequencing.render_next(step)))
    out.append(("review", "review", review.review(START, 7)))
    out.append(("today", "today", today.render_today(today.build_today(entries, START))))
    return tuple(out)


def _is_workbook(kind: str) -> bool:
    return kind.startswith("workbook")


@pytest.mark.parametrize("paper_id", list(paper.PAPERS))
def test_every_sheet_passes_the_print_audit(paper_id: str) -> None:
    failures = []
    for name, kind, html in all_pages():
        if _is_workbook(kind):
            if not name.endswith(f"-{paper_id}.html"):
                continue  # each workbook file is made for one paper
            page = html
        else:
            page = paper.apply(html, paper_id)
        failures += [f"{name}: {p}" for p in paper.audit(page, paper_id)]
    assert failures == []


def test_every_default_sheet_declares_its_a4_page() -> None:
    for name, kind, html in all_pages():
        if _is_workbook(kind):
            continue
        assert paper.apply(html, "a4") == html, name
        assert html.count("@page") == 1, name


def test_pages_cover_every_kind_of_sheet() -> None:
    kinds = {kind for _, kind, _ in all_pages()}
    assert {k for k, _ in site.KINDS} <= kinds
    assert {"packet", "report", "next", "review", "today"} <= kinds


# --- the paper sizes ------------------------------------------------------------------


def test_paper_sizes_and_capacity() -> None:
    a4, letter = paper.get("a4"), paper.get("letter")
    assert (a4.width, a4.height, a4.margin) == (210.0, 297.0, 12.0)
    assert (letter.width, letter.height, letter.margin) == (215.9, 279.4, 12.7)
    assert a4.content_height == 273.0
    assert letter.content_height == pytest.approx(254.0)
    assert letter.content_width == pytest.approx(190.5)
    assert (paper.lines_per_page("a4"), paper.cells_per_page("a4")) == (17, 190)
    assert (paper.lines_per_page("letter"), paper.cells_per_page("letter")) == (15, 180)
    assert (report.LINES_PER_PAGE, report.CHARACTERS_PER_PAGE) == (17, 190)
    with pytest.raises(KeyError):
        paper.get("legal")


def test_apply_sets_inserts_and_leaves_workbooks() -> None:
    page = "<html><head><style>@page { size: A4; margin: 12mm; } body{}</style></head></html>"
    letter = paper.apply(page, "letter")
    assert "@page { size: letter; margin: 12.7mm; }" in letter
    assert paper.apply(letter, "a4") == page
    bare = "<html><head><style>body{}</style></head></html>"
    assert paper.apply(bare, "a4").count("@page { size: A4; margin: 12mm; }") == 1
    wb = "<style>@page { size: 210mm 297mm; } @page :left { margin: 1mm; }</style>"
    assert paper.apply(wb, "letter") == wb


def test_report_estimates_pages_per_paper() -> None:
    entries = log.read(FIXTURE_LOG)
    a4 = report.build_report(entries, START)
    letter = report.build_report(entries, START, paper_id="letter")
    assert a4.paper == "a4" and letter.paper == "letter"
    assert letter.pages >= a4.pages  # fewer lines fit on a Letter page
    assert report.pages_for(0, 30, "letter") == 2.0
    assert report.pages_for(0, 34) == 2.0
    html = report.render_report(letter)
    assert "15 ruled lines or 180 letter cells per US Letter page" in html
    assert "size: letter" in html
    assert "17 ruled lines or 190 letter cells per A4 page" in report.render_report(a4)
    with pytest.raises(KeyError):
        report.build_report(entries, START, paper_id="b5")


# --- the audit catches each kind of fault ---------------------------------------------


def _page(css: str, body: str, page_rule: str = "@page { size: A4; margin: 12mm; }") -> str:
    return (
        f"<!doctype html><html><head><style>{page_rule}\n"
        f"body {{ font-family: Helvetica, sans-serif; }}\n{css}</style></head>"
        f"<body>{body}</body></html>"
    )


def test_audit_accepts_a_sound_page() -> None:
    html = _page(
        ".row { display: flex; break-inside: avoid; } .c { width: 14mm; height: 14mm; }"
        " .s { font-family: 'Noto Naskh Arabic', serif; }",
        '<div class="row">' + '<div class="c"></div>' * 13 + '</div><p class="s">بسم</p>',
    )
    assert paper.audit(html, "a4") == []
    assert paper.audit(paper.apply(html, "letter"), "letter") == []


def test_audit_page_rule_faults() -> None:
    assert any("is not US Letter" in p for p in paper.audit(_page("", ""), "letter"))
    small = _page("", "", "@page { size: A4; margin: 5mm; }")
    assert any("under 10.0mm" in p for p in paper.audit(small, "a4"))
    assert any("found 0" in p for p in paper.audit(_page("", "", ""), "a4"))
    two = _page("", "", "@page { size: A4; margin: 12mm; } @page { size: A4; margin: 12mm; }")
    assert any("found 2" in p for p in paper.audit(two, "a4"))


def test_audit_width_faults() -> None:
    row = _page(
        ".row { display: flex; } .c { width: 14mm; }",
        '<div class="row">' + '<div class="c"></div>' * 14 + "</div>",
    )
    # 14 x 14 = 196 mm: over A4's 186 mm and Letter's 190.5 mm
    assert any("196.0mm wide" in p for p in paper.audit(row, "a4"))
    assert any("196.0mm wide" in p for p in paper.audit(paper.apply(row, "letter"), "letter"))
    wrapping = row.replace("display: flex;", "display: flex; flex-wrap: wrap;")
    assert paper.audit(wrapping, "a4") == []
    # 188 mm fits Letter (190.5) but not A4 (186)
    wide = _page(".w { width: 188mm; }", '<div class="w"></div>')
    assert any("over the 186.0mm" in p for p in paper.audit(wide, "a4"))
    assert paper.audit(paper.apply(wide, "letter"), "letter") == []
    svg = _page("", '<svg width="200mm" height="10mm"></svg>')
    assert any("svg: 200.0mm wide" in p for p in paper.audit(svg, "a4"))


def test_audit_height_and_break_faults() -> None:
    # 260 mm fits A4 (273) but not Letter (254)
    tall = _page(".t { height: 260mm; break-inside: avoid; }", '<div class="t"></div>')
    assert paper.audit(tall, "a4") == []
    assert any("254.0mm printable height" in p for p in paper.audit(tall, "letter"))
    loose = _page(".line { height: 16mm; }", '<div class="line"></div>')
    assert any("cut at a page break" in p for p in paper.audit(loose, "a4"))
    kept = _page(
        ".copy { break-inside: avoid; } .line { height: 16mm; }",
        '<div class="copy"><div class="line"></div></div>',
    )
    assert paper.audit(kept, "a4") == []
    page_box = _page(
        ".page { height: 270mm; break-after: page; } .x { height: 5mm; }",
        '<section class="page"><div class="x"></div></section>',
    )
    assert paper.audit(page_box, "a4") == []


def test_audit_font_faults() -> None:
    no_generic = _page(".s { font-family: 'Noto Naskh Arabic'; }", '<p class="s">x</p>')
    assert any("without a generic family" in p for p in paper.audit(no_generic, "a4"))
    uncovered = _page("", "<p>ܒܪܫܝܬ and 漢字</p>")
    found = paper.audit(uncovered, "a4")
    assert any("syriac text" in p for p in found)
    assert any("han text" in p for p in found)
    covered = _page(f"body {{ font-family: Helvetica, {paper.FALLBACK_FONTS}, sans-serif; }}", "")
    assert (
        paper.audit(covered.replace("<body></body>", "<body><p>ܒܪܫܝܬ 漢字</p></body>"), "a4") == []
    )
    svg_text = _page("", '<svg><text font-family="Noto Sans Runic, serif">ᚠᚢᚦ</text></svg>')
    assert paper.audit(svg_text, "a4") == []
    assert paper.script_of("ـ") is None  # tatweel joins Syriac too
    assert paper.script_of("।") is None  # the danda ends Bengali sentences too
    assert paper.script_of("ᚠ") == "runic"
    assert paper.script_of("a") is None and paper.script_of("α") is None


@pytest.mark.parametrize("paper_id", ["a4", "letter"])
def test_audit_resolves_inherited_font_in_site_bar(paper_id: str) -> None:
    page = sheets.letter_sheet(scripts.load("latin"))
    assert paper.audit(site.add_bar(paper.apply(page, paper_id)), paper_id) == []


def test_every_script_font_names_a_noto_face_and_a_generic() -> None:
    for sid in scripts.available():
        data = scripts.load(sid)
        fams = paper.families(data["font"])
        assert fams[-1] in paper.GENERIC, sid
        needed = {
            k for letter in data["letters"] for k in map(paper.script_of, letter["lower"]) if k
        }
        for key in needed:
            noto = [f for f in paper.SCRIPT_FONTS[key] if f.startswith("Noto")]
            assert set(fams) & set(noto), (sid, key)


def test_fallback_fonts_cover_every_script() -> None:
    fams = set(paper.families(paper.FALLBACK_FONTS))
    for key, faces in paper.SCRIPT_FONTS.items():
        assert fams & set(faces), key


# --- --paper on every sheet command ---------------------------------------------------

COMMANDS = [
    (["sheets", "greek", "--out", "{d}"], "greek-letters.html"),
    (["hand-sheet", "italic", "--out", "{d}"], "hand-italic.html"),
    (["glyph-sheet", "greek", "-o", "{d}/out.html"], "out.html"),
    (["practice-sheet", "-o", "{d}/out.html"], "out.html"),
    (["render-atlas", "-o", "{d}/out.html"], "out.html"),
    (["daily", "--date", "2026-12-01", "-o", "{d}/out.html"], "out.html"),
    (["translate", "greek", "-o", "{d}/out.html"], "out.html"),
    (["plan", "--start", "2026-12-07", "-o", "{d}/out.html"], "out.html"),
    (["concept-sheet", "water", "-o", "{d}/out.html"], "out.html"),
    (["concept-sheet", "--script", "arabic", "-o", "{d}/out.html"], "out.html"),
    (["do-not-confuse", "greek", "latin", "-o", "{d}/out.html"], "out.html"),
    (
        ["packet", "greek", "--out", "{d}", "--file", str(FIXTURE_LOG), "--date", "2026-12-01"],
        "greek-week-2026-11-30.html",
    ),
    (
        ["report", "--file", str(FIXTURE_LOG), "--date", "2026-12-01", "-o", "{d}/out.html"],
        "out.html",
    ),
    (
        ["next", "--file", str(FIXTURE_LOG), "--date", "2026-12-01", "-o", "{d}/out.html"],
        "out.html",
    ),
    (
        ["today", "--file", str(FIXTURE_LOG), "--date", "2026-12-01", "-o", "{d}/out.html"],
        "out.html",
    ),
]


@pytest.mark.parametrize(("argv", "written"), COMMANDS, ids=[c[0][0] for c in COMMANDS])
@pytest.mark.parametrize("paper_id", list(paper.PAPERS))
def test_sheet_commands_take_paper(
    argv: list[str], written: str, paper_id: str, tmp_path: Path, capsys
) -> None:
    args = [a.replace("{d}", str(tmp_path)) for a in argv]
    assert cli.main([*args, "--paper", paper_id]) == 0
    capsys.readouterr()
    html = (tmp_path / written).read_text(encoding="utf-8")
    p = paper.get(paper_id)
    assert p.page_rule() in html
    assert paper.audit(html, paper_id) == []


def test_sheet_command_rejects_unknown_paper(capsys) -> None:
    with pytest.raises(SystemExit):
        cli.main(["sheets", "greek", "--paper", "legal"])
    capsys.readouterr()


def test_site_paper(tmp_path: Path, capsys) -> None:
    argv = ["site", "--out", str(tmp_path), "--date", "2026-12-01", "--paper", "letter"]
    assert cli.main(argv) == 0
    capsys.readouterr()
    assert "size: letter" in (tmp_path / "greek-letters.html").read_text(encoding="utf-8")
    assert "size: letter" in (tmp_path / "atlas.html").read_text(encoding="utf-8")
    a4_book = (tmp_path / "greek-workbook-a4.html").read_text(encoding="utf-8")
    assert re.search(r"@page \{ size: 210(\.0)?mm 297(\.0)?mm", a4_book)


def test_workbook_keeps_its_own_papers() -> None:
    parser = cli.build_parser()
    action = next(
        a
        for a in parser._subparsers._group_actions[0].choices["workbook"]._actions  # type: ignore[union-attr]
        if a.dest == "paper"
    )
    assert set(action.choices) == {"a4", "letter", "both"}
    assert json.dumps(sorted(paper.PAPERS)) == '["a4", "letter"]'


def test_audit_review_fixes() -> None:
    # gaps between flex items count toward the row's width: 12 x 14 + 11 x 3 = 201 mm
    gapped = _page(
        ".row { display: flex; gap: 3mm; } .c { width: 14mm; }",
        '<div class="row">' + '<div class="c"></div>' * 12 + "</div>",
    )
    assert any("201.0mm wide" in p for p in paper.audit(gapped, "a4"))
    assert paper.audit(gapped.replace("gap: 3mm", "gap: 1mm"), "a4") == []
    # a font scoped to one section does not cover text elsewhere
    scoped = _page(
        ".example p { font-family: 'Noto Sans Syriac', serif; }",
        '<div class="example"><p>ܒܪܫܝܬ</p></div><p>ܒܪܫܝܬ</p>',
    )
    found = paper.audit(scoped, "a4")
    assert found == ["p: syriac text in a font stack with no syriac font"]
    child = _page(
        ".example > p { font-family: 'Noto Sans Syriac', serif; }",
        '<div class="example"><div><p>ܒܪܫܝܬ</p></div></div>',
    )
    assert any("syriac text" in p for p in paper.audit(child, "a4"))
    # the declared margins set the printable area: 30 mm leaves 150 x 237 mm of A4
    wide_margins = _page(
        ".b { width: 180mm; height: 260mm; break-inside: avoid; }",
        '<div class="b"></div>',
        "@page { size: A4; margin: 30mm; }",
    )
    found = paper.audit(wide_margins, "a4")
    assert any("over the 150.0mm printable width" in p for p in found)
    assert any("over the 237.0mm printable height" in p for p in found)
    sides = _page("", "", "@page { size: A4; margin: 12mm 12mm; margin-left: 4mm; }")
    assert any("under 10.0mm" in p for p in paper.audit(sides, "a4"))
    specific = _page(
        ".uncovered { font-family: Helvetica, sans-serif; } "
        "p { font-family: 'Noto Sans Syriac', serif; }",
        '<p class="uncovered">ܒܪܫܝܬ</p>',
    )
    assert any("syriac text" in p for p in paper.audit(specific, "a4"))
    minimum = _page(".b { width: 100mm; min-width: 200mm; }", '<div class="b"></div>')
    assert any("200.0mm wide" in p for p in paper.audit(minimum, "a4"))
    landscape = _page(
        ".b { height: 260mm; break-inside: avoid; }",
        '<div class="b"></div>',
        "@page { size: A4 landscape; margin: 12mm; }",
    )
    assert any("size a4 landscape is not A4" in p for p in paper.audit(landscape, "a4"))
