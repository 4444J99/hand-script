"""Stroke-order diagrams (`strokes.py`) and the stroke data in the alphabet files."""

import copy
import unittest
import xml.etree.ElementTree as ET

from hand_script import alphabet_schema as A
from hand_script import scripts, sheets, strokes

# Standard stroke counts: katakana as taught in Japanese primary schools, Hangul jamo as
# taught in Korean primary schools.
KATAKANA_COUNTS = dict(
    zip(
        "アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワヲン",
        [
            *(2, 2, 3, 3, 3, 2, 3, 2, 3, 2, 3, 3, 2, 2, 2, 3, 3, 3, 3, 2, 2, 2, 2, 4, 1),
            *(2, 2, 1, 1, 4, 2, 3, 2, 2, 3, 2, 2, 3, 2, 2, 2, 1, 3, 2, 3, 2),
        ],
        strict=True,
    )
)
# Hiragana as taught in Japanese primary schools.
HIRAGANA_COUNTS = dict(
    zip(
        "あいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほまみむめもやゆよらりるれろわをん",
        [
            *(3, 2, 2, 2, 3, 3, 4, 1, 3, 2, 3, 1, 2, 3, 1, 4, 2, 1, 1, 2, 4, 3, 2, 2, 1),
            *(3, 1, 4, 1, 4, 3, 2, 3, 2, 3, 3, 2, 2, 2, 2, 1, 2, 1, 2, 3, 1),
        ],
        strict=True,
    )
)
JAMO_COUNTS = dict(
    zip(
        "ㄱㄴㄷㄹㅁㅂㅅㅇㅈㅊㅋㅌㅍㅎㅏㅑㅓㅕㅗㅛㅜㅠㅡㅣ",
        [1, 1, 2, 3, 3, 4, 2, 1, 2, 3, 2, 3, 4, 3, 2, 3, 2, 3, 2, 3, 2, 3, 1, 1],
        strict=True,
    )
)
# Double consonants, compound vowels and clusters: their parts, written in order.
JAMO_PARTS = {
    "ㄲ": "ㄱㄱ",
    "ㄸ": "ㄷㄷ",
    "ㅃ": "ㅂㅂ",
    "ㅆ": "ㅅㅅ",
    "ㅉ": "ㅈㅈ",
    "ㅐ": "ㅏㅣ",
    "ㅒ": "ㅑㅣ",
    "ㅔ": "ㅓㅣ",
    "ㅖ": "ㅕㅣ",
    "ㅘ": "ㅗㅏ",
    "ㅙ": "ㅗㅏㅣ",
    "ㅚ": "ㅗㅣ",
    "ㅝ": "ㅜㅓ",
    "ㅞ": "ㅜㅓㅣ",
    "ㅟ": "ㅜㅣ",
    "ㅢ": "ㅡㅣ",
    "ㄼ": "ㄹㅂ",
    "ㅄ": "ㅂㅅ",
}


def _letters(sid):
    doc = scripts.load(sid)
    return {letter["lower"]: letter for _, letter in A.letter_entries(doc)}


class StrokeDataTests(unittest.TestCase):
    def test_katakana_counts_follow_the_standard_order(self):
        letters = _letters("katakana")
        for ch, n in KATAKANA_COUNTS.items():
            with self.subTest(letter=ch):
                self.assertEqual(len(letters[ch]["stroke_paths"]), n)
        # Outside the modern set, drawn in the stroke order of KanjiVG (issue #87).
        self.assertEqual(len(letters["ヰ"]["stroke_paths"]), 4)
        self.assertEqual(len(letters["ヱ"]["stroke_paths"]), 3)

    def test_hiragana_counts_follow_the_standard_order(self):
        letters = _letters("hiragana")
        for ch, n in HIRAGANA_COUNTS.items():
            with self.subTest(letter=ch):
                self.assertEqual(len(letters[ch]["stroke_paths"]), n)
        # Outside the modern set, drawn in the stroke order of KanjiVG (issue #87).
        self.assertEqual(len(letters["ゐ"]["stroke_paths"]), 1)
        self.assertEqual(len(letters["ゑ"]["stroke_paths"]), 1)

    def test_hangul_counts_follow_the_standard_order(self):
        letters = _letters("hangul")
        for ch, n in JAMO_COUNTS.items():
            with self.subTest(letter=ch):
                self.assertEqual(len(letters[ch]["stroke_paths"]), n)
        counts = dict(JAMO_COUNTS, ㆍ=1)
        for ch, parts in JAMO_PARTS.items():
            with self.subTest(letter=ch):
                self.assertEqual(len(letters[ch]["stroke_paths"]), sum(counts[p] for p in parts))
        # ㆁ is ㅇ with its top stroke first; a block is its jamo in order (issue #87).
        self.assertEqual(len(letters["ㆁ"]["stroke_paths"]), 2)
        counts["ㄺ"] = counts["ㄹ"] + counts["ㄱ"]
        for block in scripts.load("hangul")["blocks"]:
            with self.subTest(block=block["block"]):
                want = sum(counts.get(j) or len(letters[j]["stroke_paths"]) for j in block["jamo"])
                self.assertEqual(len(letters[block["block"]]["stroke_paths"]), want)

    def test_stroke_directions_follow_the_basic_rules(self):
        # Straight horizontal strokes run left to right; vertical ones run top to bottom.
        # (A circle, ㅇ, starts at the top and runs anticlockwise.)
        for sid in ("katakana", "hiragana", "hangul"):
            for ch, letter in _letters(sid).items():
                for path in letter.get("stroke_paths", []):
                    segs = strokes.parse(path)
                    (x0, y0), (cmd, nums) = segs[0][1], segs[1]
                    if cmd != "L":
                        continue
                    x1, y1 = nums
                    with self.subTest(script=sid, letter=ch, path=path):
                        if y1 == y0:
                            self.assertGreater(x1, x0, "horizontal strokes run left to right")
                        if x1 == x0:
                            self.assertGreater(y1, y0, "vertical strokes run top to bottom")

    def test_only_files_citing_a_source_carry_paths(self):
        for sid in scripts.available():
            doc = scripts.load(sid)
            carries = any(x.get("stroke_paths") for _, x in A.letter_entries(doc))
            with self.subTest(file=sid):
                self.assertEqual(carries, strokes.has_strokes(doc))
        self.assertEqual(
            sorted(s for s in scripts.available() if strokes.has_strokes(scripts.load(s))),
            ["hangul", "hiragana", "katakana"],
        )


class PathTests(unittest.TestCase):
    def test_parse_accepts_lines_and_curves(self):
        segs = strokes.parse("M10 20 L30 40 Q50 60 70 80")
        self.assertEqual([c for c, _ in segs], ["M", "L", "Q"])
        self.assertEqual(strokes.start_point("M10 20 L30 40"), (10.0, 20.0))
        end, (ux, uy) = strokes.end_direction("M10 50 L90 50")
        self.assertEqual(end, (90.0, 50.0))
        self.assertEqual((ux, uy), (1.0, 0.0))
        end, (ux, uy) = strokes.end_direction("M10 10 Q90 10 90 90")
        self.assertEqual((ux, uy), (0.0, 1.0), "a curve ends along its last tangent")

    def test_parse_rejects_malformed_paths(self):
        for bad in (
            "L10 10 L20 20",  # no start point
            "M10 10",  # no stroke
            "M10 10 L20",  # missing number
            "M10 10 L120 20",  # off the grid
            "M10 10 C1 2 3 4 5 6",  # unsupported command
            "M10 10 L20 20 M30 30 L40 40",  # two strokes in one path
        ):
            with self.subTest(path=bad), self.assertRaises(strokes.StrokeError):
                strokes.parse(bad)

    def test_schema_rejects_bad_paths_and_uncited_paths(self):
        doc = copy.deepcopy(scripts.load("katakana"))
        doc["letters"][0]["stroke_paths"] = ["M10 10 L200 10"]
        self.assertTrue(any("stroke_paths[0]" in e for e in A.validate(doc, "katakana")))
        greek = copy.deepcopy(scripts.load("greek"))
        greek["letters"][0]["stroke_paths"] = ["M10 10 L20 20"]
        self.assertTrue(any("no 'stroke_source'" in e for e in A.validate(greek, "greek")))


class DiagramTests(unittest.TestCase):
    def test_diagram_numbers_marks_and_arrows_every_stroke(self):
        paths = _letters("katakana")["ネ"]["stroke_paths"]
        svg = strokes.diagram(paths, "ネ")
        root = ET.fromstring(svg)
        ns = "{http://www.w3.org/2000/svg}"
        self.assertEqual([t.text for t in root.iter(ns + "text")], ["1", "2", "3", "4"])
        self.assertEqual(len(list(root.iter(ns + "circle"))), 4)
        self.assertEqual(len(list(root.iter(ns + "polygon"))), 4)
        self.assertEqual(root.find(ns + "title").text, "ネ: 4 strokes")

    def test_diagram_is_deterministic(self):
        for sid in ("katakana", "hiragana", "hangul"):
            for letter in _letters(sid).values():
                if letter.get("stroke_paths"):
                    self.assertEqual(
                        strokes.diagram(letter["stroke_paths"]),
                        strokes.diagram(copy.deepcopy(letter["stroke_paths"])),
                    )

    def test_every_diagram_is_well_formed_svg(self):
        for sid in ("katakana", "hiragana", "hangul"):
            for ch, letter in _letters(sid).items():
                html = strokes.letter_diagram_html(letter)
                with self.subTest(letter=ch):
                    if letter.get("stroke_paths"):
                        ET.fromstring(html)
                    else:
                        self.assertIn(strokes.NOT_DRAWN, html)


class SheetTests(unittest.TestCase):
    def test_letter_sheet_puts_each_diagram_above_its_practice_rows(self):
        doc = scripts.load("katakana")
        html = sheets.letter_sheet(doc)
        self.assertEqual(html.count('<div class="diagram">'), 48)
        self.assertEqual(html.count('<div class="diagram none">'), 0)
        first = html.index('<div class="diagram">')
        self.assertLess(first, html.index('<div class="row">'))
        self.assertIn("Source: standard school stroke order for katakana", html)

    def test_every_letter_of_a_drawn_script_gets_a_diagram_or_a_mark(self):
        for sid in ("katakana", "hiragana", "hangul"):
            doc = scripts.load(sid)
            html = sheets.letter_sheet(doc)
            n = sum(1 for _ in A.letter_entries(doc))
            with self.subTest(script=sid):
                self.assertEqual(html.count('class="diagram'), n)

    def test_other_scripts_say_their_diagrams_are_not_yet_drawn(self):
        for sid in scripts.available():
            doc = scripts.load(sid)
            if strokes.has_strokes(doc):
                continue
            html = sheets.letter_sheet(doc)
            with self.subTest(script=sid):
                self.assertIn("Stroke-order diagrams: not yet drawn for this script", html)
                self.assertNotIn("<svg", html)


if __name__ == "__main__":
    unittest.main()
