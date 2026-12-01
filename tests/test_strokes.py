"""Stroke-order diagrams (`strokes.py`) and the stroke data in the alphabet files."""

import copy
import unittest
import xml.etree.ElementTree as ET
from html import escape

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
            ["bengali", "devanagari", "hangul", "hiragana", "katakana", "tamil"],
        )


# --- Devanagari, Bengali and Tamil (issue #93) --------------------------------------------

HEADLINE_Y = {"devanagari": 27.0, "bengali": 25.0}
# Tamil letters drawn in more than one stroke: the pen lifts the file's stroke_source names
# (the dot of ஈ, the dots of ஃ, the vertical of அ ஆ க, the second letter of ஊ ஔ, the tail
# of ச ஜ, the slanting stroke of ஷ, the parts of ஹ க்ஷ ஸ்ரீ). Every other letter is one stroke.
TAMIL_COUNTS = {
    "அ": 2,
    "ஆ": 2,
    "ஈ": 2,
    "ஊ": 2,
    "ஔ": 2,
    "க": 2,
    "ச": 2,
    "ஃ": 3,
    "ஜ": 2,
    "ஷ": 2,
    "ஹ": 2,
    "க்ஷ": 4,
    "ஸ்ரீ": 4,
}


def _points(path):
    """Every coordinate pair of a path (start, control and end points)."""
    out = []
    for _, nums in strokes.parse(path):
        out += list(zip(nums[0::2], nums[1::2], strict=True))
    return out


def _headline(path, y):
    """The length of a path if it is a straight headline on y drawn left to right, else 0."""
    segs = strokes.parse(path)
    if len(segs) != 2 or segs[1][0] != "L":
        return 0.0
    (x0, y0), (x1, y1) = segs[0][1], segs[1][1]
    return x1 - x0 if y0 == y1 == y and x1 > x0 else 0.0


def _is_dot(path):
    xs, ys = zip(*_points(path), strict=True)
    return max(xs) - min(xs) <= 4 and max(ys) - min(ys) <= 4


def _vertical(path, y):
    """Whether a path is a straight full-height vertical hanging from the headline on y."""
    segs = strokes.parse(path)
    if len(segs) != 2 or segs[1][0] != "L":
        return False
    (x0, y0), (x1, y1) = segs[0][1], segs[1][1]
    return x0 == x1 and y0 == y and y1 - y0 >= 35


class BrahmicStrokeTests(unittest.TestCase):
    def test_every_letter_is_drawn_on_the_grid(self):
        for sid in ("devanagari", "bengali", "tamil"):
            doc = scripts.load(sid)
            self.assertTrue(strokes.has_strokes(doc), sid)
            for _, letter in A.letter_entries(doc):
                with self.subTest(script=sid, letter=letter["lower"]):
                    self.assertTrue(letter.get("stroke_paths"))
                    for path in letter["stroke_paths"]:
                        strokes.parse(path)  # raises on a path off the 100 x 100 grid

    def _check_headline(self, sid, ch, paths, kind):
        """One headline, drawn after the body; only marks above it or dots follow it."""
        y = HEADLINE_Y[sid]
        lines = [i for i, p in enumerate(paths) if _headline(p, y)]
        if kind == "none":
            self.assertEqual(lines, [], f"{ch} is written without the headline")
            return
        self.assertEqual(len(lines), 1, f"{ch} has one headline stroke")
        i = lines[0]
        self.assertGreater(i, 0, "the body comes before the headline")
        length = _headline(paths[i], y)
        if kind == "full":
            self.assertGreaterEqual(length, 36, f"{ch}: full headline")
        else:
            self.assertLessEqual(length, 34, f"{ch}: half headline")
        for later in paths[i + 1 :]:
            above = max(py for _, py in _points(later)) <= y
            self.assertTrue(above or _is_dot(later), f"{ch}: only a mark or dot after the headline")

    def test_devanagari_headstroke_last_and_vertical_before_it(self):
        broken = {"ध", "भ"}  # joining.json: the broken headline over the right part only
        for _, letter in A.letter_entries(scripts.load("devanagari")):
            ch, paths, note = letter["lower"], letter["stroke_paths"], letter["formation"]
            with self.subTest(letter=ch):
                self._check_headline("devanagari", ch, paths, "half" if ch in broken else "full")
                hangs = [p for p in paths if _vertical(p, HEADLINE_Y["devanagari"])]
                if "no vertical stroke" in note:
                    self.assertEqual(hangs, [], "the body hangs from the headline")
                if "then the full-height vertical stroke on the right" in note:
                    self.assertTrue(_vertical(paths[-2], HEADLINE_Y["devanagari"]))
                    self.assertTrue(all(_vertical(p, 27) is False for p in paths[:-2]))
                if "vertical stroke through the middle" in note:
                    self.assertTrue(_vertical(paths[-2], HEADLINE_Y["devanagari"]))
                    x = strokes.start_point(paths[-2])[0]
                    self.assertTrue(30 <= x <= 70, "the vertical runs through the middle")

    def test_bengali_matra_follows_the_formation_note(self):
        kinds = {
            "with a full headline": "full",
            "with a half headline": "half",
            "without the headline": "none",
        }
        for _, letter in A.letter_entries(scripts.load("bengali")):
            ch, note = letter["lower"], letter["formation"]
            found = [k for phrase, k in kinds.items() if phrase in note]
            with self.subTest(letter=ch):
                self.assertEqual(len(found), 1, "the formation note gives the headline")
                self._check_headline("bengali", ch, letter["stroke_paths"], found[0])

    def test_bengali_nukta_letters_are_their_base_plus_the_dot(self):
        letters = _letters("bengali")
        for base, nukta in (("ড", "ড়"), ("ঢ", "ঢ়"), ("য", "য়")):
            with self.subTest(letter=nukta):
                self.assertEqual(letters[nukta]["stroke_paths"][:-1], letters[base]["stroke_paths"])
                self.assertTrue(_is_dot(letters[nukta]["stroke_paths"][-1]))

    def test_tamil_one_stroke_unless_the_pen_lifts(self):
        letters = _letters("tamil")
        self.assertLessEqual(set(TAMIL_COUNTS), set(letters))
        for ch, letter in letters.items():
            with self.subTest(letter=ch):
                self.assertEqual(len(letter["stroke_paths"]), TAMIL_COUNTS.get(ch, 1))
                for path in letter["stroke_paths"]:
                    self.assertFalse(_headline(path, 25.0) > 50, "Tamil has no headline")
        # The āytam is three dots in a triangle, as its formation note says.
        self.assertIn("three dots", letters["ஃ"]["formation"])
        self.assertTrue(all(_is_dot(p) for p in letters["ஃ"]["stroke_paths"]))
        for ch in TAMIL_COUNTS:
            self.assertIn(ch, scripts.load("tamil")["stroke_source"])

    def test_sheets_show_the_diagrams(self):
        for sid in ("devanagari", "bengali", "tamil"):
            doc = scripts.load(sid)
            html = sheets.letter_sheet(doc)
            with self.subTest(script=sid):
                self.assertNotIn(strokes.NOT_DRAWN, html)
                n = sum(1 for _ in A.letter_entries(doc))
                self.assertEqual(html.count('<svg class="strokes"'), n)
                self.assertIn(escape(doc["stroke_source"]), html)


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
