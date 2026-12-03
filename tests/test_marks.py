"""Marks above and below: the data, the combinations and their sounds, the sheet and its
key, the font check's committed record, and the OpenType reader behind it."""

from __future__ import annotations

import copy
import re
import struct
import unicodedata
from html import unescape
from pathlib import Path

import pytest

from hand_script import answer_keys, cli, fontcheck, marks, paper, scripts, sheets, site, site_fonts

ROOT = Path(__file__).resolve().parents[1]
COVERED = (
    "hebrew",
    "arabic",
    "persian",
    "syriac",
    "devanagari",
    "bengali",
    "tamil",
    "thai",
    "tibetan",
    "greek",
    "cyrillic",
    "coptic",
    "latin",
    "old-english",
    "hiragana",
    "katakana",
)
# Alphabet files whose scripts write no combining marks. Italian's accented vowels are
# precomposed letters of its own inventory (à è é ì ò ù), taught on its letter sheet.
UNMARKED = (
    "italian",
    "tifinagh",
    "armenian",
    "cherokee",
    "elder-futhark",
    "ethiopic",
    "georgian",
    "hangul",
    "hanzi",
    "kangxi-radicals",
    "ogham",
    "phoenician",
)


def _sound(sid: str, text: str) -> str:
    for c in marks.combinations(scripts.load(sid)):
        if c.text == unicodedata.normalize("NFC", text):
            return c.sound
    raise AssertionError(f"{text!r} not drilled for {sid}")


# --- the data -------------------------------------------------------------------------


def test_data_validates_and_covers_every_script_with_marks() -> None:
    assert marks.validate(marks.load()) == []
    assert tuple(marks.covered()) == COVERED
    assert set(COVERED) | set(UNMARKED) == set(scripts.available())
    for sid in UNMARKED:
        assert marks.for_script(sid) is None
        assert "marks" not in [k for k, _ in sheets.sheet_kinds(scripts.load(sid))]


@pytest.mark.parametrize("sid", COVERED)
def test_every_combination_is_a_mark_on_a_letter(sid: str) -> None:
    data = scripts.load(sid)
    entry = marks.for_script(sid)
    combos = marks.combinations(data)
    assert len(combos) == sum(len(m["bases"]) for m in entry["marks"])
    assert len({(c.base, c.mark) for c in combos}) == len(combos)
    for c in combos:
        assert unicodedata.category(c.mark) in ("Mn", "Mc"), c
        assert c.text == unicodedata.normalize("NFC", c.base + c.mark)
        assert (
            unicodedata.normalize("NFD", c.text).count(unicodedata.normalize("NFD", c.mark)) >= 1
        ), c
        assert c.sound and "{" not in c.sound, c
        assert c.base_name and c.mark_name


def test_combination_counts() -> None:
    counts = {sid: len(marks.combinations(scripts.load(sid))) for sid in COVERED}
    # Thai: 9 vowel marks and mai ek / mai tho on 44 consonants plus 7 stacks each,
    # mai tri / mai chattawa on the 9 mid-class consonants plus 7 stacks each.
    assert counts["thai"] == 9 * 44 + 2 * (44 + 7) + 2 * (9 + 7)
    # Devanagari: 14 signs on 33 consonants (ṛ not on ra) and nukta on 7.
    assert counts["devanagari"] == 14 * 33 - 1 + 7
    # Hebrew: 11 vowels (ḥaṭef on the 4 gutturals only), shewa and qameṣ also on final kaf.
    assert counts["hebrew"] == 8 * 22 + 2 + 3 * 4 + 19 + 2
    assert counts["hiragana"] == 21 + 5
    assert counts["katakana"] == 25 + 5
    assert sum(counts.values()) == 2809


def test_sounds_follow_the_letter_tables() -> None:
    assert _sound("hebrew", "בָ") == "bā"
    assert _sound("hebrew", "בּ") == "b (not v), or bb"
    assert _sound("hebrew", "שׂ") == "ś"
    assert _sound("arabic", "ثُ") == "ṯu"
    assert _sound("arabic", "وَ") == "wa"  # first alternative of 'w / ū'
    assert _sound("persian", "کِ") == "ki"
    assert _sound("devanagari", "कि") == "ki"
    assert _sound("devanagari", "क्") == "k"
    assert _sound("devanagari", "कं") == "kaṃ"
    assert _sound("bengali", "কৃ") == "kr̥"
    assert _sound("tamil", "கொ") == "ko"
    assert _sound("tibetan", "ཀྱ") == "kya"
    assert _sound("tibetan", "ཨི") == "i"
    assert _sound("syriac", "ܒ݂") == "ḇ (v)"
    assert _sound("greek", "ἁ") == "ha"
    assert _sound("greek", "Ἁ") == "Ha"
    assert _sound("greek", "ῥ") == "rh"
    assert _sound("greek", "ἄ") == "a (high pitch)"
    assert _sound("greek", "ἅ") == "ha (high pitch)"
    assert _sound("cyrillic", "й") == "j (й: i kratkoye)"
    assert _sound("coptic", "ⲛ̄") == "en"
    assert _sound("old-english", "ġ") == "ġ, said y (ġear)"
    assert _sound("hiragana", "ぱ") == "pa"
    assert _sound("katakana", "ヴ") == "vu"


def test_thai_tones_follow_the_consonant_class() -> None:
    assert _sound("thai", "ก่") == "k-, low tone"  # mid class
    assert _sound("thai", "ข่") == "kh-, low tone"  # high class
    assert _sound("thai", "ค่") == "kh-, falling tone"  # low class
    assert _sound("thai", "ค้") == "kh-, high tone"
    assert _sound("thai", "ก๊") == "k-, high tone"
    assert _sound("thai", "กิ่") == "ki-, low tone"  # tone over an upper vowel
    tri = next(m for m in marks.for_script("thai")["marks"] if m["name"] == "mai tri")
    classes = {
        marks._thai_class(marks._letters(scripts.load("thai"), {})[b[0]][0]) for b in tri["bases"]
    }
    assert classes == {"mid"}


def _broken(sid: str, change) -> list[str]:
    doc = copy.deepcopy(marks.load())
    entry = next(e for e in doc["scripts"] if e["script"] == sid)
    change(entry)
    return marks.validate(doc)


def test_validate_rejects_bad_data() -> None:
    assert _broken("hebrew", lambda e: e["marks"][0].update(mark="a"))
    assert _broken("hebrew", lambda e: e["marks"][0].update(gives="{x}a"))
    assert _broken("hebrew", lambda e: e["marks"][0]["bases"].append("Z"))
    assert _broken("hebrew", lambda e: e["marks"][0]["bases"].append("א"))  # twice
    assert _broken("hebrew", lambda e: e["marks"][0].update(kind="squiggle"))
    assert _broken("hebrew", lambda e: e["marks"][0].update(strokes=[]))
    assert _broken("hebrew", lambda e: e["marks"][0].update(sounds={"Z": "z"}))
    assert _broken("hebrew", lambda e: e.update(font="Noto Serif"))  # no Hebrew in it
    assert _broken("hebrew", lambda e: e.update(font="Comic Sans"))
    assert _broken("hebrew", lambda e: e["vocalized"][0].update(text="בָּרָא"))
    assert _broken("thai", lambda e: e["marks"][-1]["bases"].append("ข"))  # high class
    # a stack whose lower mark is not drilled on that letter
    assert _broken("greek", lambda e: e["marks"][2]["bases"].append("ὐ"))
    assert _broken("greek", lambda e: e.update(extra=1))
    doc = copy.deepcopy(marks.load())
    doc["scripts"].append(copy.deepcopy(doc["scripts"][0]))
    assert any("twice" in p for p in marks.validate(doc))


def test_vocalised_passages_and_copy_lines() -> None:
    for sid in COVERED:
        entry = marks.for_script(sid)
        data = scripts.load(sid)
        copy_texts = {line["text"] for line in data["copy_lines"]}
        for line in entry["vocalized"]:
            assert marks.strip_marks(line["text"]) in copy_texts
        for mark in entry["marks"]:
            text, where = marks.copy_line(data, entry, mark)
            assert text and where
            if where.startswith("words from"):
                for word in text.split(marks.separator(data)):
                    target = unicodedata.normalize("NFD", mark["mark"])
                    assert target in unicodedata.normalize("NFD", word), (sid, word)
                assert len(text.split()) <= marks.COPY_WORDS
            else:
                assert text.split()[0] == unicodedata.normalize(
                    "NFC", mark["bases"][0] + mark["mark"]
                )
    # Bengali o-kar is encoded as a precomposed mark, while its source words
    # decompose it.  It must use those words rather than silently falling back.
    bengali = marks.for_script("bengali")
    o_kar = next(mark for mark in bengali["marks"] if mark["name"] == "o-kar")
    assert marks.copy_line(scripts.load("bengali"), bengali, o_kar)[1].startswith("words from")
    heb = marks.for_script("hebrew")
    dagesh = next(m for m in heb["marks"] if m["name"] == "dagesh")
    assert marks.copy_line(scripts.load("hebrew"), heb, dagesh)[0].startswith("בְּרֵאשִׁית")
    tib = marks.for_script("tibetan")
    line, where = marks.copy_line(scripts.load("tibetan"), tib, tib["marks"][0])
    assert where.startswith("words from") and marks.TSHEG in line and " " not in line
    syr = marks.for_script("syriac")
    assert "drill" in marks.copy_line(scripts.load("syriac"), syr, syr["marks"][0])[1]
    lat = marks.for_script("latin")
    assert marks.copy_line(scripts.load("latin"), lat, lat["marks"][0])[0] == (
        "canō, Trōiae quī prīmus"
    ).replace(",", "")


# --- the sheet and its key -----------------------------------------------------------

TILE = re.compile(
    r'<div class="tile"><div class="cells"[^>]*><div class="cell model[^"]*">'
    + re.escape(sheets.GUIDES)
    + r"<span>(.*?)</span>.*?<div class=\"cap\"><b>(.*?)</b> · (.*?)(?: <span|</div>)"
)
COPY = re.compile(
    r'<div class="copy"><div class="src">Copy line: (.*?)</div>'
    r'<div class="line model dark"[^>]*>(.*?)</div>'
)


@pytest.mark.parametrize("sid", COVERED)
def test_sheet_has_a_tile_per_combination_and_matches_its_key(sid: str) -> None:
    data = scripts.load(sid)
    entry = marks.for_script(sid)
    html = marks.marks_sheet(data)
    combos = marks.combinations(data)
    tiles = [(unescape(t), unescape(b), unescape(s)) for t, b, s in TILE.findall(html)]
    assert tiles == [(c.text, c.base_name, c.sound) for c in combos]
    copies = [(unescape(w), unescape(t)) for w, t in COPY.findall(html)]
    assert len(copies) == len(entry["marks"])
    for mark in entry["marks"]:
        assert f"U+{ord(mark['mark']):04X} {unicodedata.name(mark['mark'])}" in html
        assert all(escape_free in html for escape_free in ("<ol>", "Sound:"))
    rows = marks.key_rows(data)
    sheet_rows = []
    i = 0
    for k, mark in enumerate(entry["marks"]):
        n = len(mark["bases"])
        sheet_rows += [(f"{b} + {mark['name']}", t, s) for t, b, s in tiles[i : i + n]]
        i += n
        where, text = copies[k]
        sheet_rows.append((f"Copy line: {mark['name']}", text, where))
    assert rows == sheet_rows
    keys = {k.kind: k for k in answer_keys.exercise_keys(data)}
    assert [(it.prompt, it.answer, it.detail) for it in keys["marks"].items] == rows
    assert "marks" in [k for k, _ in sheets.sheet_kinds(data)]
    # the face the combinations were checked in is first in every stack that prints them
    assert f".cell, .line.model {{ font-family: '{entry['font']}', " in html
    assert f"font-size: {entry['size_pt']:g}pt" in html
    assert ('<div class="tiles" dir="rtl">' in html) == (data["direction"] == "rtl")
    assert "The font draws every combination." in html


@pytest.mark.parametrize("paper_id", list(paper.PAPERS))
def test_marks_sheets_pass_the_print_audit(paper_id: str) -> None:
    for sid in COVERED:
        html = paper.apply(marks.marks_sheet(scripts.load(sid)), paper_id)
        assert paper.audit(html, paper_id) == [], sid


def test_committed_sheets_site_and_cli(tmp_path: Path, capsys) -> None:
    for sid in COVERED:
        data = scripts.load(sid)
        committed = (ROOT / "sheets" / f"{sid}-marks.html").read_text(encoding="utf-8")
        assert committed == marks.marks_sheet(data), sid
    assert ("marks", "Marks above and below") in site.KINDS
    assert cli.main(["sheets", "thai", "--out", str(tmp_path), "--paper", "letter"]) == 0
    html = (tmp_path / "thai-marks.html").read_text(encoding="utf-8")
    assert "size: letter" in html
    capsys.readouterr()
    assert cli.main(["marks", "coptic"]) == 0
    out = capsys.readouterr().out
    assert "ⲛ̄" in out and "superlinear stroke" in out
    assert cli.main(["marks", "coptic", "--json"]) == 0
    assert '"sound": "en"' in capsys.readouterr().out
    assert cli.main(["marks", "hangul"]) == 2


# --- the font check record -----------------------------------------------------------


def test_committed_rendering_record_is_current() -> None:
    record = marks.rendering()
    assert record["schema"] == marks.RENDERING_SCHEMA
    assert marks.stale(record) == []
    assert set(record["scripts"]) == set(COVERED)
    for face, info in record["fonts"].items():
        assert info["sha256"] == marks.FONT_SOURCES[face][2]
        assert info["file"] == marks.FONT_SOURCES[face][0]
    for sid, rec in record["scripts"].items():
        entry = marks.for_script(sid)
        assert rec["font"] == entry["font"] and rec["size_pt"] == entry["size_pt"]
        assert sum(rec["methods"].values()) == rec["combinations"]
        assert rec["problems"] == [], sid  # every combination drawn and inside its cell
        assert rec["highest_mm"] < 0 and rec["lowest_mm"] < 0
    # a change to the data that is not re-checked is caught
    changed = copy.deepcopy(record)
    changed["scripts"]["thai"]["digest"] = "0" * 64
    assert marks.stale(changed) == ["thai"]


def test_rendering_record_reproduces_with_the_pinned_faces() -> None:
    required = {entry["font"] for entry in marks.load()["scripts"]}
    if not required <= set(marks.font_files()):
        pytest.skip("Noto faces not fetched (hand-script marks --fetch-fonts)")
    assert marks.check_fonts() == marks.rendering()


def test_site_fonts_loads_the_checked_face_on_every_marks_page() -> None:
    """Codex on #76: the check must apply to the face actually printed. `site --fonts`
    gives each marks page an @font-face rule whose source is the checked file."""
    record = marks.rendering()
    for entry in marks.load()["scripts"]:
        face = entry["font"]
        html = marks.marks_sheet(scripts.load(entry["script"]))
        assert face in site_fonts.named_families(html), entry["script"]
        file, _, sha = marks.FONT_SOURCES[face]
        assert record["fonts"][face]["sha256"] == sha
        bundled = site_fonts.add_font_faces(html)
        rule = f"@font-face{{font-family:'{face}';src:url(fonts/{file})"
        assert rule in bundled, entry["script"]
        if entry["script"] not in marks.stale():
            assert "hand-script site --fonts</code> loads this very file" in html
            assert f"({file}, the same SHA-256)" in html


def test_stale_record_is_reported_on_the_sheet(monkeypatch) -> None:
    monkeypatch.setattr(marks, "stale", lambda record=None: ["coptic"])
    html = marks.marks_sheet(scripts.load("coptic"))
    assert "Not checked for the current data" in html


def test_problems_are_marked_on_the_sheet(monkeypatch) -> None:
    record = copy.deepcopy(marks.rendering())
    record["scripts"]["coptic"]["problems"] = [
        {"text": "ⲛ̄", "base": "ni", "mark": "superlinear stroke", "problem": "no glyph for X"}
    ]
    monkeypatch.setattr(marks, "rendering", lambda: record)
    html = marks.marks_sheet(scripts.load("coptic"))
    assert "Combinations the font cannot draw (1)" in html
    assert '<div class="cell model nodraw">' in html
    assert "font: no glyph for X" in html


# --- the OpenType reader, on a font built here ----------------------------------------


def _tables_font(tables: dict[str, bytes]) -> bytes:
    tags = sorted(tables)
    head = struct.pack(">IHHHH", 0x00010000, len(tags), 0, 0, 0)
    offset = 12 + 16 * len(tags)
    records, body = b"", b""
    for tag in tags:
        data = tables[tag] + b"\0" * (-len(tables[tag]) % 4)
        records += struct.pack(">4sIII", tag.encode(), 0, offset + len(body), len(tables[tag]))
        body += data
    return head + records + body


def _coverage(glyphs: list[int]) -> bytes:
    return struct.pack(">HH", 1, len(glyphs)) + b"".join(struct.pack(">H", g) for g in glyphs)


def _layout(feature: str, lookups: list[bytes], feature_lookups: list[int]) -> bytes:
    """A GSUB/GPOS table: one DFLT script, one feature, the given lookups."""
    langsys = struct.pack(">HHHH", 0, 0xFFFF, 1, 0)
    script = struct.pack(">HH", 4, 0) + langsys
    script_list = struct.pack(">H4sH", 1, b"DFLT", 8) + script
    feat = struct.pack(">HH", 0, len(feature_lookups)) + b"".join(
        struct.pack(">H", i) for i in feature_lookups
    )
    feature_list = struct.pack(">H4sH", 1, feature.encode(), 8) + feat
    offs, blobs = [], b""
    base = 2 + 2 * len(lookups)
    for lk in lookups:
        offs.append(base + len(blobs))
        blobs += lk
    lookup_list = struct.pack(">H", len(lookups)) + b"".join(struct.pack(">H", o) for o in offs)
    lookup_list += blobs
    sl = 10
    fl = sl + len(script_list)
    ll = fl + len(feature_list)
    return struct.pack(">IHHH", 0x00010000, sl, fl, ll) + script_list + feature_list + lookup_list


def _lookup(ltype: int, subtable: bytes) -> bytes:
    return struct.pack(">HHHH", ltype, 0, 1, 8) + subtable


A, ACUTE, B, AACUTE, C, C_ACUTE, D, GRAVE, D_ALT = range(1, 10)


def _test_font(tmp_path: Path) -> Path:
    """A ten-glyph font: A takes an acute by anchor, B has no anchor, Á is precomposed,
    C + acute is a ligature, and D + grave attaches only to D.alt, which a chained
    contextual substitution puts in place of D when a grave follows."""
    n = 10
    boxes = {
        A: (0, 0, 500, 700),
        ACUTE: (-200, 0, 0, 100),
        B: (0, 0, 500, 700),
        AACUTE: (0, 0, 500, 900),
        C: (0, 0, 500, 700),
        C_ACUTE: (0, 0, 500, 950),
        D: (0, 0, 500, 700),
        GRAVE: (-200, 0, 0, 100),
        D_ALT: (0, 0, 500, 700),
    }
    glyf, loca = b"", [0]
    for g in range(n):
        if g in boxes:
            glyf += struct.pack(">hhhhh", 0, *boxes[g])
        loca.append(len(glyf))
    advances = [0 if g in (ACUTE, GRAVE) else 600 for g in range(n)]
    hmtx = b"".join(struct.pack(">Hh", a, 0) for a in advances)
    head = bytearray(54)
    struct.pack_into(">I", head, 4, 0x00010000)
    struct.pack_into(">H", head, 18, 1000)
    struct.pack_into(">h", head, 50, 1)
    hhea = bytearray(36)
    struct.pack_into(">hh", hhea, 4, 800, -200)
    struct.pack_into(">H", hhea, 34, n)
    maxp = struct.pack(">IH", 0x00005000, n)
    cmap_pairs = [
        (0x41, A),
        (0x42, B),
        (0x43, C),
        (0x44, D),
        (0xC1, AACUTE),
        (0x300, GRAVE),
        (0x301, ACUTE),
    ]
    seg = len(cmap_pairs) + 1
    ends = [c for c, _ in cmap_pairs] + [0xFFFF]
    starts = [c for c, _ in cmap_pairs] + [0xFFFF]
    deltas = [(g - c) & 0xFFFF for c, g in cmap_pairs] + [1]
    sub = struct.pack(">HHHHHHH", 4, 0, 0, 2 * seg, 0, 0, 0)
    sub += b"".join(struct.pack(">H", e) for e in ends) + b"\0\0"
    sub += b"".join(struct.pack(">H", s) for s in starts)
    sub += b"".join(struct.pack(">H", d) for d in deltas) + b"\0\0" * seg
    cmap = struct.pack(">HHHHI", 0, 1, 3, 1, 12) + sub
    classes = [0, 1, 3, 1, 1, 1, 2, 1, 3, 1]
    gdef = (
        struct.pack(">IHHHH", 0x00010000, 12, 0, 0, 0)
        + struct.pack(">HHH", 1, 0, n)
        + b"".join(struct.pack(">H", c) for c in classes)
    )
    # GSUB: 0 ligature C + acute; 1 chained context D (grave) -> lookup 2; 2 single D -> D.alt
    lig = struct.pack(">HHH", C_ACUTE, 2, ACUTE)
    ligset = struct.pack(">HH", 1, 4) + lig
    lig_sub = struct.pack(">HHHH", 1, 8 + len(ligset), 1, 8) + ligset + _coverage([C])
    cov_d, cov_grave = _coverage([D]), _coverage([GRAVE])
    chain = struct.pack(">HH", 3, 0) + struct.pack(">HH", 1, 0) + struct.pack(">HH", 1, 0)
    chain += struct.pack(">HHH", 1, 0, 2)  # substCount, then (seqIndex 0, lookup 2)
    start = len(chain)
    chain = bytearray(chain)
    struct.pack_into(">H", chain, 6, start)
    struct.pack_into(">H", chain, 10, start + len(cov_d))
    chain = bytes(chain) + cov_d + cov_grave
    single = struct.pack(">HHHH", 2, 8, 1, D_ALT) + cov_d
    gsub = _layout("ccmp", [_lookup(4, lig_sub), _lookup(6, chain), _lookup(1, single)], [0, 1])
    # GPOS: mark-to-base, acute and grave on A and D.alt, anchors (250, 720) on the base
    # and (-100, 0) on the mark.
    anchor_base = struct.pack(">Hhh", 1, 250, 720)
    anchor_mark = struct.pack(">Hhh", 1, -100, 0)
    mark_array = struct.pack(">HHHHH", 2, 0, 10, 0, 16) + anchor_mark + anchor_mark
    base_array = struct.pack(">HHH", 2, 6, 12) + anchor_base + anchor_base
    mcov, bcov = _coverage([ACUTE, GRAVE]), _coverage([A, D_ALT])
    o_m = 12
    o_b = o_m + len(mcov)
    o_ma = o_b + len(bcov)
    o_ba = o_ma + len(mark_array)
    markbase = struct.pack(">HHHHHH", 1, o_m, o_b, 1, o_ma, o_ba) + mcov + bcov
    markbase += mark_array + base_array
    gpos = _layout("mark", [_lookup(4, markbase)], [0])
    font = _tables_font(
        {
            "head": bytes(head),
            "hhea": bytes(hhea),
            "maxp": maxp,
            "hmtx": hmtx,
            "cmap": cmap,
            "loca": b"".join(struct.pack(">I", o) for o in loca),
            "glyf": glyf,
            "GDEF": gdef,
            "GSUB": gsub,
            "GPOS": gpos,
        }
    )
    path = tmp_path / "test.ttf"
    path.write_bytes(font)
    return path


def test_fontcheck_methods_and_faults(tmp_path: Path) -> None:
    font = fontcheck.Font(_test_font(tmp_path))
    assert font.cmap[0x41] == A and font.cmap[0x301] == ACUTE
    v = fontcheck.check(font, "Á", 30, 14)
    assert (v.method, v.ok) == ("precomposed", True)  # NFC Á is in the cmap
    v = fontcheck.check(font, "B̀", 30, 14)
    assert (v.method, v.ok) == ("unanchored", False)
    assert "COMBINING GRAVE ACCENT" in v.problem
    v = fontcheck.check(font, "Ć", 30, 14)
    assert (v.method, v.ok) == ("ligature", True)
    v = fontcheck.check(font, "D̀", 30, 14)  # only through the contextual D.alt
    assert (v.method, v.ok) == ("anchored", True)
    v = fontcheck.check(font, "É", 30, 14)
    assert (v.method, v.ok) == ("missing", False)
    assert "U+0045" in v.problem


def test_fontcheck_print_size_fit(tmp_path: Path) -> None:
    font = fontcheck.Font(_test_font(tmp_path))
    # 30 pt in a 14 mm cell: em 10.58 mm, half-leading 1.71 mm, baseline 10.18 mm down.
    scale = 30 * fontcheck.PT_MM / 1000
    baseline = (14 - 1000 * scale) / 2 + 800 * scale
    v = fontcheck.check(font, "D̀", 30, 14)  # mark ink 720..820 on the base
    assert v.top_mm == pytest.approx(820 * scale - baseline, abs=0.01)
    assert v.bottom_mm == pytest.approx(baseline - 14, abs=0.01)
    v = fontcheck.check(font, "D̀", 60, 14)
    assert not v.ok and v.method == "anchored"
    assert "above the 14 mm cell at 60 pt" in v.problem
