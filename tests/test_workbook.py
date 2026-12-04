"""Page structure of the printable workbook (`hand-script workbook`)."""

import re
import tempfile
import unicodedata
import unittest
from html import escape
from pathlib import Path
from types import SimpleNamespace

from hand_script import cli, scripts, sheets, workbook

PAPERS = tuple(workbook.PAPERS)


def _built(sid, paper):
    return workbook.build(scripts.load(sid), workbook.PAPERS[paper])


class GeometryTests(unittest.TestCase):
<<<<<<< HEAD
    def test_square_grid_clusters_jamo_and_draws_tianzige_cross(self):
        html = workbook.ruled_lines("square-grid", 1, False, workbook.PAPERS["a4"], ["ᄍᆞᆼ"])
        self.assertIn(">ᄍᆞᆼ</span>", html)
        self.assertEqual(html.count('class="cell model"'), 1)
        self.assertIn(
            ".grid .cell::after", workbook.css(scripts.load("hanzi"), workbook.PAPERS["a4"])
        )

||||||| e4eb9e1
=======
    def test_square_grid_clusters_jamo_and_draws_tianzige_cross(self):
        html = workbook.ruled_lines("square-grid", 1, False, workbook.PAPERS["a4"], ["ᄍᆞᆼ"])
        self.assertIn(">ᄍᆞᆼ</span>", html)
        self.assertEqual(html.count('class="cell model"'), 1)
        self.assertIn(
            ".grid .cell::after", workbook.css(scripts.load("hanzi"), workbook.PAPERS["a4"])
        )

    def test_conjoining_jamo_start_a_new_cell_at_each_leading_consonant(self):
        self.assertEqual(workbook._graphemes("ᄉᆞᄆᆞᆺ"), ["ᄉᆞ", "ᄆᆞᆺ"])
        self.assertEqual(workbook._graphemes("ᄍᆞᆼᄅᆞᆯ"), ["ᄍᆞᆼ", "ᄅᆞᆯ"])

        narrow = workbook.Paper("test", "test", "test", 40, 100, 1, 1, 6, 6)
        item = {"text": "ᄉᆞᄆᆞᆺᄒᆞᆯ", "source": "test"}
        page = workbook.copy_page(
            scripts.load("hangul"), item, {"spec": SimpleNamespace(ruling="square-grid")}, narrow
        )
        dark = page.body.split('<div class="grid"><div class="cell ghost"', 1)[0]
        self.assertEqual(dark.count('class="grid"'), 2)
        self.assertIn("<span>ᄉᆞ</span>", dark)
        self.assertIn("<span>ᄆᆞᆺ</span>", dark)
        self.assertIn("<span>ᄒᆞᆯ</span>", dark)

>>>>>>> origin/main
    def test_paper_sizes_follow_the_standards(self):
        a4, letter = workbook.PAPERS["a4"], workbook.PAPERS["letter"]
        self.assertEqual((a4.width, a4.height), (210, 297))
        self.assertAlmostEqual(letter.width, 8.5 * 25.4)
        self.assertAlmostEqual(letter.height, 11 * 25.4)
        for p in (a4, letter):
            self.assertGreater(p.inner, p.outer, "gutter must be wider than the outer margin")
            self.assertGreaterEqual(min(p.top, p.bottom, p.outer), 12)

    def test_print_stylesheet_sets_size_and_mirrored_margins(self):
        html = workbook.workbook(scripts.load("greek"), "letter")
        self.assertIn(
            "@page { size: 215.9mm 279.4mm; margin: 12.7mm 12.7mm 12.7mm 19.05mm; }", html
        )
        self.assertIn("@page :left { margin: 12.7mm 19.05mm 12.7mm 12.7mm; }", html)
        self.assertIn("break-after: page", html)
        a4 = workbook.workbook(scripts.load("greek"), "a4")
        self.assertIn("@page { size: 210mm 297mm;", a4)

    def test_square_grid_vertical_guide_overrides_shared_zero_height(self):
        html = workbook.workbook(scripts.load("hanzi"), "a4")
        self.assertIn("bottom: 0; left: 50%; right: auto; border-top: 0;\n  height: auto;", html)

    def test_unknown_paper_rejected(self):
        with self.assertRaises(KeyError):
            workbook.workbook(scripts.load("greek"), "legal")

    def test_paginate_rejects_oversize_block(self):
        with self.assertRaises(ValueError):
            workbook.paginate([(300.0, "<div></div>")], 250.0)
        pages = workbook.paginate([(100.0, "a"), (100.0, "b"), (100.0, "c")], 250.0)
        self.assertEqual(pages, ["ab", "c"])


class WrapTests(unittest.TestCase):
    def test_wrap_fits_and_keeps_text(self):
        for sid in scripts.available():
            for item in scripts.load(sid)["copy_lines"]:
                for units in (12, 30):
                    lines = workbook.wrap_text(item["text"], units)
                    for line in lines:
                        self.assertLessEqual(workbook._units(line), units, (sid, line))
                    joined = "".join(lines).replace(" ", "")
                    self.assertEqual(joined, item["text"].replace(" ", ""), sid)

    def test_wrap_never_strands_a_combining_mark(self):
        text = "अग्निमीळे पुरोहितं यज्ञस्य देवमृत्विजम्"
        for units in range(3, 12):
            for line in workbook.wrap_text(text, units):
                self.assertFalse(unicodedata.combining(line[0]), line)
                self.assertNotEqual(unicodedata.category(line[0]), "Mc", line)

    def test_wrap_breaks_tibetan_after_tsheg(self):
        lines = workbook.wrap_text("ཀཀཀ་ཁཁཁ་གགག", 8)
        self.assertEqual(lines, ["ཀཀཀ་ཁཁཁ་", "གགག"])


class StructureTests(unittest.TestCase):
    """Every script on both papers."""

    def test_sections_in_order_and_numbered(self):
        order = ("Cover", *workbook.SECTIONS)
        for sid in scripts.available():
            for paper in PAPERS:
                pages = _built(sid, paper)
                self.assertEqual([p.number for p in pages], list(range(1, len(pages) + 1)))
                self.assertEqual(pages[0].kind, "cover")
                idx = [order.index(p.section) for p in pages]
                self.assertEqual(idx, sorted(idx), (sid, paper))
                self.assertEqual(set(idx), set(range(len(order))), (sid, paper))
                self.assertEqual(pages[-1].section, "Answer key")

    def test_gloss_faces_copy(self):
        for sid in scripts.available():
            data = scripts.load(sid)
            for paper in PAPERS:
                pages = _built(sid, paper)
                gloss = [p for p in pages if p.kind == "gloss"]
                copies = [p for p in pages if p.kind == "copy"]
                self.assertEqual(len(gloss), len(data["copy_lines"]), sid)
                self.assertEqual(len(copies), len(data["copy_lines"]), sid)
                for g in gloss:
                    self.assertEqual(g.number % 2, 0, f"{sid}: gloss on a recto")
                    self.assertEqual(pages[g.number].kind, "copy", sid)
                    self.assertEqual(pages[g.number].title, g.title.replace("gloss", "copy"))

    def test_contents_match_pages(self):
        for sid in ("greek", "arabic", "hanzi"):
            for paper in PAPERS:
                pages = _built(sid, paper)
                html = pages[0].body
                for name in workbook.SECTIONS:
                    first = next(p.number for p in pages if p.section == name)
                    self.assertIn(f'<td>{name}</td><td class="pn">{first}</td>', html)

    def test_page_bodies_fit(self):
        """Fixed-height blocks in a page body never exceed the body height."""
        for sid in scripts.available():
            for paper in PAPERS:
                avail = workbook.body_height(workbook.PAPERS[paper])
                for p in _built(sid, paper):
                    if p.kind in ("cover", "gloss"):
                        continue
                    used = sum(float(h) for h in re.findall(r'style="height:([\d.]+)mm"', p.body))
                    if p.kind in ("ruled", "notes", "copy"):
                        used += p.body.count('<div class="rl ') * workbook.RULE_H
                        used += p.body.count('<div class="grid">') * workbook.CELL
                    self.assertGreater(used, 0, (sid, p.kind))
                    self.assertLessEqual(used, avail + 0.01, (sid, paper, p.number))

    def test_drill_rows_cover_every_form(self):
        for sid in scripts.available():
            data = scripts.load(sid)
            want = sum(
                len(lt["practice"]) for _, ls in workbook.all_letter_groups(data) for lt in ls
            )
            want += len(sheets.form_items(data))
            pages = _built(sid, "a4")
            rows = sum(p.body.count('<div class="row"') for p in pages if p.kind == "drill")
            self.assertEqual(rows, want, sid)

    def test_recall_and_key_match(self):
        for sid in scripts.available():
            data = scripts.load(sid)
            n = sum(len(ls) for _, ls in workbook.all_letter_groups(data))
            pages = _built(sid, "letter")
            recall = "".join(p.body for p in pages if p.kind == "recall")
            key = "".join(p.body for p in pages if p.kind == "key")
            self.assertEqual(recall.count('class="tile recall"'), n, sid)
            self.assertEqual(key.count('class="tile key"'), n, sid)
            self.assertIn(f"<b>{n}.</b>", key)
            for item in data["copy_lines"]:
                self.assertIn(escape(item["text"]), key, sid)

    def test_decomposed_hangul_uses_one_grid_cell_per_syllable(self):
        assert workbook._graphemes("ᄉᆞᄆᆞᆺ") == ["ᄉᆞ", "ᄆᆞᆺ"]
        assert workbook._graphemes("ᄍᆞᆼᄅᆞᆯ") == ["ᄍᆞᆼ", "ᄅᆞᆯ"]
        assert workbook._graphemes("듀ᇰ") == ["듀ᇰ"]
        assert workbook._graphemes("ᇰ듀") == ["ᇰ", "듀"]
        data = scripts.load("hangul")
        item = next(line for line in data["copy_lines"] if "ᄉᆞᄆᆞᆺ" in line["text"])
        page = workbook.copy_page(data, item, workbook.context(data), workbook.PAPERS["a4"])
        assert "<span>ᄉᆞ</span>" in page.body
        assert "<span>ᄆᆞᆺ</span>" in page.body

    def test_rendered_document(self):
        for paper in PAPERS:
            html = workbook.workbook(scripts.load("hebrew"), paper)
            pages = _built("hebrew", paper)
            self.assertEqual(html.count('<section class="page '), len(pages))
            nums = [int(n) for n in re.findall(r'data-page="(\d+)"', html)]
            self.assertEqual(nums, list(range(1, len(pages) + 1)))
            self.assertEqual(html.count('<div class="folio">'), len(pages))
            self.assertIn('class="page cover recto"', html)
            self.assertIn('class="cells rtl"', html)
            self.assertIn('class="rl abjad-rtl dark" dir="rtl"', html)

    def test_deterministic(self):
        for sid in ("greek", "tibetan"):
            data = scripts.load(sid)
            self.assertEqual(workbook.workbook(data, "a4"), workbook.workbook(data, "a4"))

    def test_rulings_and_stroke_data(self):
        self.assertIn('class="grid"', workbook.workbook(scripts.load("hanzi"), "a4"))
        self.assertIn('class="rl head-line', workbook.workbook(scripts.load("devanagari"), "a4"))
        latin = workbook.workbook(scripts.load("latin"), "a4")
        self.assertIn("Ductus of the italic (chancery cursive) hand", latin)
        self.assertIn("La Operina", latin)
        hanzi = workbook.workbook(scripts.load("hanzi"), "a4")
        self.assertIn("白(5) 勺(3): left before right.", hanzi)
        ogham = workbook.workbook(scripts.load("ogham"), "a4")
        self.assertIn("5 strokes against the stem line", ogham)
        greek = workbook.workbook(scripts.load("greek"), "a4")
        self.assertIn("records no per-letter stroke order for Greek", greek)

    def test_editions_cited(self):
        html = workbook.workbook(scripts.load("arabic"), "a4")
        for item in scripts.load("arabic")["copy_lines"]:
            self.assertIn(escape(f"Edition: {item['edition']}"), html)
        doc = scripts.load("greek")
        greek = workbook.workbook(doc, "a4")
        for item in doc["copy_lines"]:
            self.assertIn(escape(f"Edition: {item['edition']}"), greek)
        bare = {
            **doc,
            "copy_lines": [
                {k: v for k, v in c.items() if k != "edition"} for c in doc["copy_lines"]
            ],
        }
        self.assertIn("Edition: not recorded in this data file.", workbook.workbook(bare, "a4"))
        self.assertIn("ISO 216", greek)
        self.assertIn("ANSI/ASME Y14.1", greek)


class CliTests(unittest.TestCase):
    def test_workbook_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(cli.main(["workbook", "greek", "--paper", "a4", "--out", tmp]), 0)
            self.assertEqual([p.name for p in Path(tmp).iterdir()], ["greek-workbook-a4.html"])
            self.assertEqual(cli.main(["workbook", "--all", "--out", tmp]), 0)
            self.assertEqual(len(list(Path(tmp).iterdir())), 2 * len(scripts.available()))
            self.assertEqual(cli.main(["workbook", "--out", tmp]), 2)
            self.assertEqual(cli.main(["workbook", "greek", "--all", "--out", tmp]), 2)
            self.assertEqual(cli.main(["workbook", "nope", "--out", tmp]), 2)


if __name__ == "__main__":
    unittest.main()


def test_square_grid_keeps_jamo_clusters_and_draws_tianzige():
    assert workbook._square_clusters("문ᄍᆞᆼ와") == ["문", "ᄍᆞᆼ", "와"]
    html = workbook.workbook(scripts.load("hangul"), "a4")
    assert "linear-gradient(45deg" in html
    assert "<span>ᄍᆞᆼ</span>" in html
