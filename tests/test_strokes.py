"""Stroke-order diagrams (`strokes.py`) and the stroke data in the alphabet files."""

import copy
import itertools
import math
import re
import unittest
import xml.etree.ElementTree as ET
from html import escape

from hand_script import alphabet_schema as A
from hand_script import hands, scripts, sheets, strokes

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


DRAWN = ("katakana", "hiragana", "hangul", "hanzi")


def _hanzi_count(letter):
    """The recorded stroke count: `strokes` for the top 100, the formation note otherwise."""
    if "strokes" in letter:
        return letter["strokes"]
    return int(re.match(r"(\d+) strokes?:", letter["formation"]).group(1))


def _moves(path):
    points = [nums[-2:] for _, nums in strokes.parse(path)]
    return points, [(b[0] - a[0], b[1] - a[1]) for a, b in itertools.pairwise(points)]


def _flat(dx, dy):
    return dx > 0 and abs(dy) <= 0.3 * dx


def _upright(dx, dy):
    return dy > 0 and abs(dx) <= 0.3 * dy


def _runs_as(kind, path):
    """Whether a stroke path runs the way the named basic stroke (`parts[].stroke`) runs."""
    points, moves = _moves(path)
    (x0, y0), (x1, y1) = points[0], points[-1]
    dx, dy = x1 - x0, y1 - y0
    first, last = moves[0], moves[-1]
    _, (ux, uy) = strokes.end_direction(path)
    checks = {
        "horizontal": lambda: _flat(dx, dy),
        "vertical": lambda: _upright(dx, dy),
        "left-falling": lambda: dx < 0 and dy > 0,
        "right-falling": lambda: dx > 0 and dy > 0 and len(moves) == 1,
        "dot": lambda: dy > 0 and len(moves) == 1 and math.hypot(dx, dy) <= 32,
        "rising": lambda: dx > 0 and dy < 0,
        "vertical-hook": lambda: _upright(*first) and ux < 0,
        "horizontal-turn": lambda: _flat(*first) and _upright(*last),
        "horizontal-turn-hook": lambda: (
            _flat(*first) and any(_upright(*m) for m in moves[1:]) and ux < 0
        ),
        "horizontal-left-falling": lambda: _flat(*first) and ux < 0 and uy > 0,
        "slanting hook": lambda: first[1] > 0 and first[0] >= 0 and dx > 0 and uy < 0,
        "vertical-turn": lambda: _upright(*first) and _flat(*last),
        "vertical-rising": lambda: _upright(*first) and ux > 0 and uy < 0,
        "vertical-bend-hook": lambda: _upright(*first) and any(m[0] > 0 for m in moves) and uy < 0,
        "reclining hook": lambda: first[1] > 0 and dx > 0 and uy < 0,
        "bent stroke": lambda: len(moves) >= 2,
    }
    return checks[kind]()


def _centre(paths):
    points = [p for path in paths for p in _moves(path)[0]]
    return (
        sum(x for x, _ in points) / len(points),
        sum(y for _, y in points) / len(points),
    )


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
        for sid in DRAWN:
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
            [
                "bengali",
                "cyrillic",
                "devanagari",
                "greek",
                "hangul",
                "hanzi",
                "hiragana",
                "katakana",
                "latin",
                "old-english",
                "tamil",
            ],
        )


class HanziStrokeTests(unittest.TestCase):
    """The Hanzi paths: PRC standard order, one path per recorded stroke (issue #94)."""

    def test_every_character_is_drawn_and_cites_the_standard(self):
        doc = scripts.load("hanzi")
        self.assertIn("GB 13000.1", doc["stroke_source"])
        self.assertIn("现代汉语通用字笔顺规范", doc["stroke_source"])
        entries = [x for _, x in A.letter_entries(doc)]
        self.assertEqual(len(entries), 107)
        for letter in entries:
            with self.subTest(letter=letter["lower"]):
                self.assertTrue(letter.get("stroke_paths"))
                for path in letter["stroke_paths"]:
                    for _, nums in strokes.parse(path):
                        self.assertTrue(all(0 <= v <= strokes.GRID for v in nums))

    def test_path_count_is_the_recorded_stroke_count(self):
        for ch, letter in _letters("hanzi").items():
            with self.subTest(letter=ch):
                self.assertEqual(len(letter["stroke_paths"]), _hanzi_count(letter))
        # A few counts from Unihan kTotalStrokes, spelt out.
        letters = _letters("hanzi")
        for ch, n in {"一": 1, "人": 2, "中": 4, "我": 7, "道": 12, "想": 13, "乎": 5}.items():
            self.assertEqual(len(letters[ch]["stroke_paths"]), n, ch)

    def test_paths_follow_the_stroke_order_note(self):
        # Each part of the note takes its count of strokes, in order, and each single
        # stroke it names runs the way that stroke runs.
        for ch, letter in _letters("hanzi").items():
            if "parts" not in letter:
                continue
            paths, i = letter["stroke_paths"], 0
            for part in letter["parts"]:
                if part["strokes"] == 1 and "stroke" in part:
                    with self.subTest(letter=ch, stroke=i + 1, kind=part["stroke"]):
                        self.assertTrue(_runs_as(part["stroke"], paths[i]), paths[i])
                i += part["strokes"]
            with self.subTest(letter=ch):
                self.assertEqual(i, len(paths), "the note's parts account for every path")

    def test_two_part_characters_are_written_in_the_noted_direction(self):
        rules = {"left before right": 0, "top before bottom": 1}
        checked = 0
        for ch, letter in _letters("hanzi").items():
            parts = letter.get("parts", [])
            note = letter.get("stroke_order", "")
            rule = next((r for r in rules if note.endswith(r + ".")), None)
            if rule is None or len(parts) != 2:
                continue
            n = parts[0]["strokes"]
            first, second = letter["stroke_paths"][:n], letter["stroke_paths"][n:]
            with self.subTest(letter=ch, rule=rule):
                self.assertLess(_centre(first)[rules[rule]], _centre(second)[rules[rule]])
            checked += 1
        self.assertGreater(checked, 30)

    def test_后_note_puts_both_left_falling_strokes_first(self):
        letter = _letters("hanzi")["后"]
        self.assertEqual([p["part"] for p in letter["parts"]], ["㇒", "㇒", "㇐", "口"])
        self.assertTrue(letter["stroke_order"].startswith("㇒ ㇒ ㇐ 口(3)"))

    def test_diagrams_stay_legible_up_to_the_most_strokes(self):
        letters = _letters("hanzi")
        most = max(len(x["stroke_paths"]) for x in letters.values())
        self.assertEqual(most, 13)
        root = ET.fromstring(strokes.diagram(letters["想"]["stroke_paths"], "想"))
        ns = "{http://www.w3.org/2000/svg}"
        self.assertEqual([t.text for t in root.iter(ns + "text")], [str(i) for i in range(1, 14)])


# Issue #91: Greek, Latin, Cyrillic and Old English. Latin follows the italic ductus of
# hands.json; Old English the Carolingian ductus of hands.json for the letters it shares
# with it, and the insular forms below. Greek and Cyrillic follow the rules their
# `stroke_source` states; these are the counts those rules give.
GREEK_COUNTS = dict(
    zip(
        "αβγδεζηθικλμνξοπρστυφχψω",
        [1, 2, 1, 1, 1, 1, 2, 2, 1, 2, 2, 2, 1, 1, 1, 2, 2, 1, 2, 1, 2, 2, 2, 1],
        strict=True,
    )
)
CYRILLIC_COUNTS = dict(
    zip(
        "абвгдеёжзийклмнопрстуфхцчшщъыьэюяѣіѳѵѡѯѱѕꙋѧ",
        [
            *(2, 1, 2, 2, 3, 1, 3, 3, 1, 3, 4, 2, 2, 3, 3, 1, 2, 2, 1, 2, 2, 2),
            *(2, 2, 2, 3, 3, 2, 2, 1, 2, 3, 3, 2, 2, 2, 1, 1, 2, 2, 1, 3, 4),
        ],
        strict=True,
    )
)
# Insular forms with no Carolingian counterpart in hands.json, or a different shape:
# round a, æ, round-backed d and ð, insular f, ᵹ, r, s and t, þ and ƿ.
OLD_ENGLISH_INSULAR_COUNTS = {
    "a": 2,
    "æ": 3,
    "d": 2,
    "ð": 3,
    "f": 3,
    "ᵹ": 2,
    "r": 2,
    "s": 2,
    "t": 2,
    "þ": 2,
    "ƿ": 2,
}
# A letter with a mark is its base letter's strokes, then the marks.
WITH_MARKS = {"cyrillic": {"ё": ("е", 2), "й": ("и", 1)}}


def _ductus(hand_id):
    hand = hands.get_hand(hand_id)
    return {x["letter"]: len(x["strokes"]) for x in hand["letters"]}


class EuropeanStrokeTests(unittest.TestCase):
    """Greek, Latin, Cyrillic and Old English (issue #91)."""

    SCRIPTS = ("greek", "latin", "cyrillic", "old-english")

    def test_every_letter_is_drawn_and_the_source_is_cited(self):
        for sid in self.SCRIPTS:
            doc = scripts.load(sid)
            with self.subTest(script=sid):
                self.assertTrue(strokes.has_strokes(doc))
                self.assertEqual(A.validate(doc, sid), [])
            for table, letter in A.letter_entries(doc):
                with self.subTest(script=sid, table=table, letter=letter["lower"]):
                    self.assertTrue(letter.get("stroke_paths"))
                    for path in letter["stroke_paths"]:
                        strokes.parse(path)

    def test_latin_follows_the_italic_ductus(self):
        ductus = _ductus("italic")
        for ch, letter in _letters("latin").items():
            with self.subTest(letter=ch):
                self.assertEqual(len(letter["stroke_paths"]), ductus[ch])
                # The formation note already numbers the italic strokes.
                n = ductus[ch]
                self.assertIn(f"{n} stroke{'s' if n > 1 else ''}, as numbered", letter["formation"])

    def test_old_english_follows_the_broad_pen_ductus(self):
        carolingian = _ductus("carolingian")
        letters = _letters("old-english")
        for ch, letter in letters.items():
            want = OLD_ENGLISH_INSULAR_COUNTS.get(ch, carolingian.get(ch))
            with self.subTest(letter=ch):
                self.assertIsNotNone(want, "every letter is insular or in the Carolingian ductus")
                self.assertEqual(len(letter["stroke_paths"]), want)
        # ð is the round-backed d with a stroke through its ascender, written last.
        self.assertEqual(letters["ð"]["stroke_paths"][:2], letters["d"]["stroke_paths"])
        self.assertIn("Johnston", scripts.load("old-english")["stroke_source"])

    def test_greek_and_cyrillic_counts(self):
        for sid, counts in (("greek", GREEK_COUNTS), ("cyrillic", CYRILLIC_COUNTS)):
            letters = _letters(sid)
            self.assertEqual(set(letters), set(counts))
            for ch, n in counts.items():
                with self.subTest(script=sid, letter=ch):
                    self.assertEqual(len(letters[ch]["stroke_paths"]), n)

    def test_marked_letters_are_their_base_then_the_marks(self):
        for sid, table in WITH_MARKS.items():
            letters = _letters(sid)
            for ch, (base, marks) in table.items():
                with self.subTest(script=sid, letter=ch):
                    paths, base_paths = letters[ch]["stroke_paths"], letters[base]["stroke_paths"]
                    self.assertEqual(paths[: len(base_paths)], base_paths)
                    self.assertEqual(len(paths), len(base_paths) + marks)
                    # The marks sit above the waistline.
                    for path in paths[len(base_paths) :]:
                        self.assertLess(strokes.start_point(path)[1], 40)

    def test_straight_strokes_run_left_to_right_and_down(self):
        # A stroke that is a single straight line runs left to right when level and
        # top to bottom when upright: crossbars, stems, the bars of τ and т.
        for sid in self.SCRIPTS:
            for ch, letter in _letters(sid).items():
                for path in letter["stroke_paths"]:
                    segs = strokes.parse(path)
                    if len(segs) != 2 or segs[1][0] != "L":
                        continue
                    (x0, y0), (x1, y1) = segs[0][1], segs[1][1]
                    with self.subTest(script=sid, letter=ch, path=path):
                        if y1 == y0:
                            self.assertGreater(x1, x0)
                        if x1 == x0:
                            self.assertGreater(y1, y0)

    def test_letters_keep_to_the_guide_lines(self):
        # Ascender 12, waistline 40, baseline 72, descender 92 on the 100 x 100 grid:
        # nothing is drawn above 10 or below 94.
        for sid in self.SCRIPTS:
            for ch, letter in _letters(sid).items():
                ys = [
                    v
                    for path in letter["stroke_paths"]
                    for _, nums in strokes.parse(path)
                    for v in nums[1::2]
                ]
                with self.subTest(script=sid, letter=ch):
                    self.assertGreaterEqual(min(ys), 10)
                    self.assertLessEqual(max(ys), 94)

    def test_rubric_examples_sit_on_the_rubric_baseline(self):
        # The paths' baseline (72) is moved onto the rubric cell's baseline (90).
        from hand_script import assess

        for sid in self.SCRIPTS:
            html = assess.rubric_sheet(scripts.load(sid))
            with self.subTest(script=sid):
                self.assertIn("translate(50 90) scale(0.7) translate(-50 -72)", html)
        self.assertEqual(strokes.LINED, frozenset(self.SCRIPTS))
        # Files that fill the cell (kana, Brahmic letters) are drawn as before.
        for sid in ("katakana", "devanagari"):
            self.assertNotIn("translate(-50 -72)", assess.rubric_sheet(scripts.load(sid)))
        # The drawing leaves room under the baseline for the deepest descender (92),
        # stretched by the tallest proportion distortion, plus half a stroke.
        deepest = assess._BASE + (92 - assess._LINED_BASE) * assess._LINED_SCALE * 1.2 + 3
        for sid in self.SCRIPTS:
            for crit in ("proportion", "slant", "spacing"):
                for svg in assess.examples(scripts.load(sid), crit):
                    height = float(svg.split('viewBox="')[1].split('"')[0].split()[3])
                    with self.subTest(script=sid, criterion=crit):
                        self.assertGreater(height - 4, deepest)

    def test_letter_sheets_draw_every_letter(self):
        for sid in self.SCRIPTS:
            doc = scripts.load(sid)
            html = sheets.letter_sheet(doc)
            n = sum(1 for _ in A.letter_entries(doc))
            with self.subTest(script=sid):
                self.assertEqual(html.count('<div class="diagram">'), n)
                self.assertNotIn(strokes.NOT_DRAWN, html)
                self.assertIn("Stroke-order diagrams above each letter", html)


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
        del greek["stroke_source"]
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

    def test_no_stroke_number_covers_another(self):
        for sid in DRAWN:
            for ch, letter in _letters(sid).items():
                paths = letter.get("stroke_paths")
                if not paths:
                    continue
                spots = strokes.label_positions(paths)
                boxes = [strokes.label_box(x, y, i) for i, (x, y) in enumerate(spots, start=1)]
                with self.subTest(script=sid, letter=ch):
                    for i, a in enumerate(boxes):
                        for b in boxes[i + 1 :]:
                            apart = a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]
                            self.assertTrue(apart, f"numbers overlap: {a} {b}")

    def test_a_taken_spot_moves_the_number_beside_the_start(self):
        # Two strokes from one point: the second number cannot sit on the first.
        paths = ["M20 20 L80 20", "M20 20 L80 30"]
        (x1, y1), (x2, y2) = strokes.label_positions(paths)
        self.assertEqual((x1, y1), strokes._label(paths[0], 1))
        self.assertNotEqual((x2, y2), strokes._label(paths[1], 2))
        a, b = strokes.label_box(x1, y1, 1), strokes.label_box(x2, y2, 2)
        self.assertTrue(a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])

    def test_diagram_is_deterministic(self):
        for sid in DRAWN:
            for letter in _letters(sid).values():
                if letter.get("stroke_paths"):
                    self.assertEqual(
                        strokes.diagram(letter["stroke_paths"]),
                        strokes.diagram(copy.deepcopy(letter["stroke_paths"])),
                    )

    def test_every_diagram_is_well_formed_svg(self):
        for sid in DRAWN:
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
        for sid in DRAWN:
            doc = scripts.load(sid)
            html = sheets.letter_sheet(doc)
            n = sum(1 for _ in A.letter_entries(doc))
            with self.subTest(script=sid):
                self.assertEqual(html.count('class="diagram'), n)

    def test_hanzi_sheet_draws_every_character(self):
        html = sheets.letter_sheet(scripts.load("hanzi"))
        self.assertEqual(html.count('<div class="diagram">'), 107)
        self.assertNotIn(strokes.NOT_DRAWN, html)
        self.assertIn("Source: PRC standard stroke order", html)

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
