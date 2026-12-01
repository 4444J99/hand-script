"""Every glyph on every sheet draws (`glyphs.py`) in a font the repo ships (`fonts.py`)."""

from __future__ import annotations

import hashlib
import struct
from functools import cache
from pathlib import Path

import pytest

from hand_script import cli, fonts, glyphs, paper, scripts
from test_print_quality import all_pages

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "GLYPHS.md"
SHEETS = ROOT / "sheets"


@cache
def default_pages() -> tuple[tuple[str, str, str], ...]:
    return tuple(glyphs.default_pages())


def page(body: str, css: str = "") -> str:
    return (
        f"<!doctype html><html><head><title>t</title><style>{paper.FONT_FACES}"
        f"@page {{ size: A4; margin: 12mm; }}{css}</style></head><body>{body}</body></html>"
    )


# --- the gate: every page, every paper ------------------------------------------------


@pytest.mark.parametrize("paper_id", list(paper.PAPERS))
def test_every_page_draws_every_glyph(paper_id: str) -> None:
    failures = []
    for name, kind, html in default_pages() + all_pages():
        if kind.startswith("workbook"):
            if not name.endswith(f"-{paper_id}.html"):
                continue
            sheet = html
        else:
            sheet = paper.apply(html, paper_id)
        failures += [str(p) for p in glyphs.check(sheet, name, paper_id)]
    assert failures == []


def test_check_pages_covers_both_papers() -> None:
    pages = [("x.html", "letters", page("<p>ⴰ</p>", "p{font-family:serif}"))]
    found = glyphs.check_pages(pages)
    assert sorted(p.paper for p in found) == sorted(paper.PAPERS)
    wb = [("x-workbook-a4.html", "workbook-a4", page("<p>ⴰ</p>", "p{font-family:serif}"))]
    assert [p.paper for p in glyphs.check_pages(wb)] == ["a4"]


@pytest.mark.parametrize("sid", scripts.available())
def test_each_script_draws_its_letters_and_lines_in_its_own_font(sid: str) -> None:
    """A new data file cannot ship with letters its `font` stack does not draw."""
    data = scripts.load(sid)
    texts = []
    for letter in data["letters"]:
        texts += [letter.get("upper", ""), letter.get("lower", "")]
        texts += [str(x) for x in letter.get("practice", [])]
        texts += [str(x) for x in letter.get("variants", [])]
    texts += [line["text"] for line in data.get("copy_lines", [])]
    faults = set()
    for text in texts:
        for cl in glyphs.clusters(text):
            _face, fault = glyphs.judge(cl, data["font"])
            if fault:
                faults.add(f"{cl!r}: {fault[0]}: {fault[1]}")
    assert sorted(faults) == []


def test_every_script_has_a_shipped_face() -> None:
    shipped = {f.family.lower() for f in fonts.load()}
    for key, families in paper.SCRIPT_FONTS.items():
        assert shipped & {f.lower() for f in families}, key
    for f in fonts.load():
        assert f"'{f.family}'" in paper.FALLBACK_FONTS, f.family


# --- what counts as a fault -----------------------------------------------------------


def kinds(html: str) -> set[tuple[str, str]]:
    return {(p.cluster, p.kind) for p in glyphs.check(html)}


def test_missing_glyph_in_a_stack_without_the_script() -> None:
    html = page('<p class="t">ⴰⵣ</p>', ".t{font-family:'Palatino Linotype',serif}")
    assert kinds(html) == {("ⴰ", "missing"), ("ⵣ", "missing")}


def test_a_new_cjk_character_names_the_font_build() -> None:
    rare = "\u9fa5"  # a CJK ideograph on no page, so not in the subsets
    assert rare not in fonts.coverage("Noto Serif CJK SC")
    found = glyphs.check(page(f"<p>{rare}</p>", "p{font-family:'Noto Serif CJK SC',serif}"))
    assert [p.kind for p in found] == ["missing"]
    assert "tools/build_fonts.py" in found[0].detail


def test_system_face_alone_guarantees_nothing() -> None:
    html = page('<p class="t">ܐ</p>', ".t{font-family:'Estrangelo Edessa',serif}")
    assert kinds(html) == {("ܐ", "missing")}
    fixed = page(
        '<p class="t">ܐ</p>', ".t{font-family:'Estrangelo Edessa','Noto Sans Syriac',serif}"
    )
    assert kinds(fixed) == set()


def test_generic_family_draws_only_ascii_and_latin_1() -> None:
    assert kinds(page("<p>abc é</p>", "p{font-family:serif}")) == set()
    assert kinds(page("<p>ā</p>", "p{font-family:serif}")) == {("ā", "missing")}
    assert kinds(page("<p>ā</p>", "p{font-family:'Noto Serif',serif}")) == set()


def test_wrong_font_for_the_script() -> None:
    # Noto Sans Math has the Persian digits, but it is not an Arabic-script face.
    html = page("<p>۴</p>", "p{font-family:'Noto Sans Math',serif}")
    assert kinds(html) == {("۴", "wrong-font")}
    assert kinds(page("<p>۴</p>", "p{font-family:'Noto Naskh Arabic',serif}")) == set()


def test_punctuation_may_take_the_face_of_its_sentence() -> None:
    # The Georgian paragraph separator in Noto Serif, not a Georgian face.
    assert kinds(page("<p>End ჻ here</p>", "p{font-family:'Noto Serif',serif}")) == set()
    assert kinds(page("<p>ა</p>", "p{font-family:'Noto Serif',serif}")) == {("ა", "missing")}


def test_mark_split_from_its_base() -> None:
    css = "p{font-family:'Noto Serif Devanagari','Noto Serif Thai',serif}"
    assert kinds(page("<p>क่</p>", css)) == {("क่", "split")}
    assert kinds(page("<p>कि</p>", css)) == set()


def test_svg_text_uses_its_font_family_attribute() -> None:
    svg = '<svg width="10mm" height="10mm"><text font-family="serif">ⴰ</text></svg>'
    assert kinds(page(svg)) == {("ⴰ", "missing")}


def test_text_that_is_not_drawn_is_not_checked() -> None:
    html = page("<script>var x = 'ⴰ';</script><p>a</p>", "p{font-family:serif}")
    assert kinds(html.replace("<title>t</title>", "<title>ⴰ</title>")) == set()


def test_clusters() -> None:
    assert glyphs.clusters("ab") == ["a", "b"]
    assert glyphs.clusters("éx") == ["é", "x"]
    assert glyphs.clusters("a ́") == ["a", "́"]  # a mark shown on its own
    assert glyphs.clusters("(ि)") == ["(", "ि", ")"]
    assert glyphs.clusters("क्‍ष") == ["क्", "ष"]  # joiners draw nothing
    assert glyphs.clusters(" \t\n") == []


def test_script_key() -> None:
    assert glyphs.script_key("a") == "latin"
    assert glyphs.script_key("α") == "greek"
    assert glyphs.script_key("ж") == "cyrillic"
    assert glyphs.script_key("ⴰ") == "tifinagh"
    assert glyphs.script_key("۴") == "arabic"
    assert glyphs.script_key("→") == "common"


# --- the shipped fonts ----------------------------------------------------------------


def test_fonts_are_present_licensed_and_unchanged() -> None:
    assert fonts.validate() == []
    for f in fonts.load():
        assert f.licence == "OFL-1.1"
        text = (fonts.FONT_DIR / f.licence_file).read_text(encoding="utf-8")
        assert "SIL Open Font License" in text and "Version 1.1" in text
        assert f.source.startswith("https://")
        assert len(f.source_sha256) == 64


def test_subsets_are_marked_and_cjk_only() -> None:
    for f in fonts.load():
        assert (f.subset is not None) == f.file.endswith("-Subset.otf"), f.family
    jp = fonts.coverage("Noto Serif CJK JP")
    assert ord("あ") in jp and ord("한") not in jp  # Hangul only in the Korean face
    assert ord("한") in fonts.coverage("Noto Serif CJK KR")


def test_committed_sheets_carry_the_fonts() -> None:
    for name in [f.file for f in fonts.load()] + list(fonts.licence_files()):
        assert (SHEETS / "fonts" / name).read_bytes() == (fonts.FONT_DIR / name).read_bytes()


def test_font_faces_name_every_shipped_font_beside_the_page() -> None:
    css = paper.FONT_FACES
    assert css == fonts.font_faces_css()
    for f in fonts.load():
        assert f"font-family: '{f.family}'; src: url('fonts/{f.file}')" in css
    for name, _kind, html in default_pages():
        assert css in html, name


def test_install_copies_fonts_and_licences_once(tmp_path: Path) -> None:
    written = fonts.install(tmp_path)
    names = sorted(p.name for p in (tmp_path / "fonts").iterdir())
    assert names == sorted([f.file for f in fonts.load()] + list(fonts.licence_files()))
    stamps = [p.stat().st_mtime_ns for p in written]
    assert fonts.install(tmp_path) == written
    assert [p.stat().st_mtime_ns for p in written] == stamps


def test_sheet_commands_write_the_fonts_beside_their_pages(tmp_path: Path) -> None:
    assert cli.main(["sheets", "greek", "--out", str(tmp_path / "s")]) == 0
    assert (tmp_path / "s" / "fonts" / "NotoSerif-Regular.ttf").is_file()
    assert cli.main(["review", "--date", "2026-12-01", "-o", str(tmp_path / "r" / "x.html")]) == 0
    assert (tmp_path / "r" / "fonts" / "OFL.txt").is_file()


# --- the character map reader ---------------------------------------------------------


def _font(subtables: list[tuple[int, int, bytes]]) -> bytes:
    """A minimal sfnt with only a cmap table of the given (platform, encoding, body)."""
    header = struct.pack(">HH", 0, len(subtables))
    offset = 4 + 8 * len(subtables)
    records, bodies = b"", b""
    for platform, encoding, body in subtables:
        records += struct.pack(">HHL", platform, encoding, offset + len(bodies))
        bodies += body
    cmap = header + records + bodies
    directory = struct.pack(">LHHHH", 0x00010000, 1, 16, 0, 0)
    directory += struct.pack(">4sLLL", b"cmap", 0, 12 + 16, len(cmap))
    return directory + cmap


def _format4(segments: list[tuple[int, int, int]]) -> bytes:
    """Format 4 with idDelta segments (start, end, delta) and the closing 0xFFFF."""
    segments = [*segments, (0xFFFF, 0xFFFF, 1)]
    n = len(segments)
    ends = struct.pack(f">{n}H", *(e for _s, e, _d in segments))
    starts = struct.pack(f">{n}H", *(s for s, _e, _d in segments))
    deltas = struct.pack(f">{n}h", *(d for _s, _e, d in segments))
    ranges = struct.pack(f">{n}H", *([0] * n))
    body = struct.pack(">HHHH", 2 * n, 0, 0, 0) + ends + b"\0\0" + starts + deltas + ranges
    return struct.pack(">HHH", 4, 6 + len(body), 0) + body


def _format12(groups: list[tuple[int, int, int]]) -> bytes:
    body = b"".join(struct.pack(">LLL", *g) for g in groups)
    return struct.pack(">HHLLL", 12, 0, 16 + len(body), 0, len(groups)) + body


def test_cmap_format_4() -> None:
    # 'A'..'C' -> glyphs 1..3; U+0100 sent to glyph 0 (.notdef) does not count.
    data = _font([(3, 1, _format4([(0x41, 0x43, -0x40), (0x100, 0x100, -0x100)]))])
    assert fonts.cmap_bytes(data) == {0x41, 0x42, 0x43}


def test_cmap_format_12_and_union_of_unicode_maps() -> None:
    data = _font(
        [
            (3, 1, _format4([(0x61, 0x61, 1)])),
            (3, 10, _format12([(0x1F600, 0x1F602, 5), (0x2D30, 0x2D30, 0)])),
            (1, 0, _format4([(0x7A, 0x7A, 1)])),  # a Macintosh map: not Unicode
        ]
    )
    assert fonts.cmap_bytes(data) == {0x61, 0x1F600, 0x1F601, 0x1F602}


def test_cmap_rejects_what_is_not_a_font() -> None:
    with pytest.raises(ValueError):
        fonts.cmap_bytes(b"GIF89a" + bytes(20))


def test_cmap_agrees_with_recorded_counts() -> None:
    for f in fonts.load():
        assert len(fonts.cmap(f.path)) == f.codepoints, f.family
        assert hashlib.sha256(f.path.read_bytes()).hexdigest() == f.sha256


# --- the account in docs/GLYPHS.md ----------------------------------------------------


def test_doc_matches_the_check() -> None:
    assert DOC.read_text(encoding="utf-8") == glyphs.report(default_pages())


def test_report_is_deterministic_and_lists_nothing_undrawable() -> None:
    text = glyphs.report(default_pages())
    assert text == glyphs.report(default_pages())
    assert "None: every cluster on every page draws" in text
    for f in fonts.load():
        assert f"| {f.family} | `{f.file}` |" in text
    for key in paper.SCRIPT_FONTS:
        assert f"| {key} |" in text, key


def test_report_lists_what_is_undrawable() -> None:
    pages = [("bad.html", "letters", page("<p>ⴰ</p>", "p{font-family:serif}"))]
    text = glyphs.report(pages)
    assert "| tifinagh | ⴰ | U+2D30 | missing" in text
    assert "None:" not in text
