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

# The right-to-left scripts (issue #92). Hebrew square script: strokes per letter in the
# hand the file's `stroke_source` describes (a roof turning into the right upright is one
# stroke; a projecting roof, a base, a leg or an arm that meets the main stroke is another).
HEBREW_COUNTS = dict(
    zip(
        "אבגדהוזחטיכלמנסעפצקרשת",
        [3, 2, 2, 2, 2, 1, 2, 2, 1, 1, 1, 1, 2, 1, 1, 2, 2, 2, 2, 1, 3, 2],
        strict=True,
    )
)
# Naskh (Sakkal's chart): strokes of the letter's body, then one stroke per dot, then one
# per mark written after the body (the hamza-like mark of ك, hamza, madda, the slanting
# stroke of ک / گ).
NASKH_BODY = {
    **dict.fromkeys("اأإآبتثپجحخچدذرزژسشصضعغفقكکگلمنهوؤيیئ", 1),
    "ط": 2,  # the loop and base, then the upright (the formation note: written last)
    "ظ": 2,
    "ء": 1,
}
NASKH_DOTS = {
    **dict.fromkeys("بجخذزضظغفن", 1),
    **dict.fromkeys("تقي", 2),
    **dict.fromkeys("ثشپچژ", 3),
}
NASKH_MARKS = {**dict.fromkeys("كأإآؤئک", 1), "گ": 2}
# Estrangela: strokes per letter in the right-to-left ductus the file cites.
SYRIAC_COUNTS = dict(
    zip(
        "ܐܒܓܕܗܘܙܚܛܝܟܠܡܢܣܥܦܨܩܪܫܬ",
        [2, 1, 2, 2, 2, 1, 1, 2, 1, 1, 1, 1, 2, 1, 1, 2, 1, 1, 2, 2, 3, 1],
        strict=True,
    )
)
RTL_FILES = ("hebrew", "arabic", "persian", "syriac")
<<<<<<< HEAD


def test_reviewed_stroke_geometry_regressions() -> None:
    hira = next(x for x in scripts.load("hiragana")["letters"] if x["lower"] == "を")
    assert hira["stroke_paths"][1].endswith("Q63 49 57 59")
    for glyph in "इई":
        letter = next(x for x in scripts.load("devanagari")["letters"] if x["lower"] == glyph)
        assert letter["stroke_paths"][0].startswith("M30 27")
    hanzi = {x["lower"]: x for x in scripts.load("hanzi")["letters"]}
    assert hanzi["所"]["stroke_paths"][:2] == ["M44 4 L8 10", "M42 18 Q24 24 12 30"]
    assert hanzi["着"]["stroke_paths"][0] == "M35 2 L43 15"
    assert hanzi["前"]["stroke_paths"][0] == "M33 2 L42 17"


||||||| 209f380
=======


def test_reviewed_stroke_geometry_regressions() -> None:
    hira = next(x for x in scripts.load("hiragana")["letters"] if x["lower"] == "を")
    assert hira["stroke_paths"][1].endswith("Q63 49 57 59")
    for glyph in "इई":
        letter = next(x for x in scripts.load("devanagari")["letters"] if x["lower"] == glyph)
        assert letter["stroke_paths"][0].startswith("M30 27")
    hanzi = {x["lower"]: x for x in scripts.load("hanzi")["letters"]}
    # 户 in 所, GB 13000.1 order 撇 横折 横 撇: the short top stroke, the turning
    # stroke, the lower horizontal, and the long left-falling stroke last, as 戶 in
    # kangxi-radicals.json draws it under the same standard.
    assert hanzi["所"]["stroke_paths"][:4] == [
        "M44 4 L8 10",
        "M12 20 L42 20 L42 46",
        "M12 46 L42 46",
        "M12 20 Q12 74 2 96",
    ]
    hu = next(x for x in scripts.load("kangxi-radicals")["letters"] if x["lower"] == "戶")
    assert hu["stroke_paths"][3].startswith("M24 24 Q")  # its long 撇 is fourth too
    assert hanzi["着"]["stroke_paths"][0] == "M35 2 L43 15"
    assert hanzi["前"]["stroke_paths"][0] == "M33 2 L42 17"


>>>>>>> origin/main
# The y below which a straight stroke runs along the base of the letter.
RTL_BASE = {"hebrew": 70, "arabic": 58, "persian": 58, "syriac": 55}


def _length(path):
    """The length of a stroke, its curves measured along 20 chords."""
    segs = strokes.parse(path)
    total, (x, y) = 0.0, segs[0][1]
    for cmd, nums in segs[1:]:
        if cmd == "L":
            total += math.hypot(nums[0] - x, nums[1] - y)
        else:
            cx, cy, ex, ey = nums
            px, py = x, y
            for i in range(1, 21):
                t = i / 20
                qx = (1 - t) ** 2 * x + 2 * (1 - t) * t * cx + t * t * ex
                qy = (1 - t) ** 2 * y + 2 * (1 - t) * t * cy + t * t * ey
                total += math.hypot(qx - px, qy - py)
                px, py = qx, qy
        x, y = nums[-2:]
    return total


def _letters(sid):
    doc = scripts.load(sid)
    return {letter["lower"]: letter for _, letter in A.letter_entries(doc)}


# Written left to right, top to bottom; the right-to-left files have their own rules.
EAST_ASIAN = ("katakana", "hiragana", "hangul", "hanzi")
HEAD_FILES = ("thai", "tibetan")
DRAWN = (*EAST_ASIAN, *RTL_FILES, *HEAD_FILES)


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

    def test_hebrew_counts_follow_the_cited_hand(self):
        letters = _letters("hebrew")
        self.assertEqual(set(letters), set(HEBREW_COUNTS))
        for ch, n in HEBREW_COUNTS.items():
            with self.subTest(letter=ch):
                self.assertEqual(len(letters[ch]["stroke_paths"]), n)

    def test_naskh_counts_are_body_then_dots_then_marks(self):
        for sid in ("arabic", "persian"):
            letters = _letters(sid)
            for ch, letter in letters.items():
                body = NASKH_BODY[ch]
                dots = NASKH_DOTS.get(ch, 0)
                marks = NASKH_MARKS.get(ch, 0)
                paths = letter["stroke_paths"]
                with self.subTest(script=sid, letter=ch):
                    self.assertEqual(len(paths), body + dots + marks)
                    # A dot is one short pen-press after the body, never part of it.
                    for path in paths[body : body + dots]:
                        self.assertLess(_length(path), 10)
                    for path in paths[:body]:
                        self.assertGreater(_length(path), 20)

    def test_letters_shared_by_arabic_and_persian_are_drawn_alike(self):
        arabic, persian = _letters("arabic"), _letters("persian")
        shared = set(arabic) & set(persian)
        self.assertEqual(len(shared), 31)
        for ch in shared:
            with self.subTest(letter=ch):
                self.assertEqual(arabic[ch]["stroke_paths"], persian[ch]["stroke_paths"])
        # The Persian letters are built on the Arabic ones: the same body, other dots.
        for new, base in (("پ", "ب"), ("چ", "ج"), ("ژ", "ر")):
            with self.subTest(letter=new):
                self.assertEqual(persian[new]["stroke_paths"][0], arabic[base]["stroke_paths"][0])
        self.assertEqual(persian["گ"]["stroke_paths"][:2], persian["ک"]["stroke_paths"])

    def test_looped_naskh_heads_close_before_the_tail(self):
        for sid in ("arabic", "persian"):
            for ch in "فقوؤ":
                path = _letters(sid)[ch]["stroke_paths"][0]
                segs = strokes.parse(path)
                start = segs[0][1]
                with self.subTest(script=sid, letter=ch):
                    self.assertIn(start, [nums[-2:] for _, nums in segs[1:-1]])

    def test_syriac_counts_follow_the_cited_ductus(self):
        letters = _letters("syriac")
        self.assertEqual(set(letters), set(SYRIAC_COUNTS))
        for ch, n in SYRIAC_COUNTS.items():
            with self.subTest(letter=ch):
                self.assertEqual(len(letters[ch]["stroke_paths"]), n)
        # ܕ and ܪ share one shape; the dot, below or above, is written last.
        dalat, rish = letters["ܕ"]["stroke_paths"], letters["ܪ"]["stroke_paths"]
        self.assertEqual(dalat[0], rish[0])
        self.assertGreater(strokes.start_point(dalat[1])[1], strokes.start_point(rish[1])[1])

    def test_right_to_left_strokes_run_the_way_of_the_script(self):
        # Every drawn letter, supplements included; an upright runs top to bottom, and a
        # straight stroke along the base runs right to left, the direction of writing.
        for sid in RTL_FILES:
            doc = scripts.load(sid)
            self.assertEqual(doc["direction"], "rtl")
            for _, letter in A.letter_entries(doc):
                paths = letter.get("stroke_paths")
                with self.subTest(script=sid, letter=letter["lower"]):
                    self.assertTrue(paths)
                for path in paths:
                    segs = strokes.parse(path)
                    (x0, y0), (cmd, nums) = segs[0][1], segs[1]
                    if cmd != "L":
                        continue
                    x1, y1 = nums
                    with self.subTest(script=sid, letter=letter["lower"], path=path):
                        if abs(x1 - x0) <= 2 and abs(y1 - y0) >= 5:
                            self.assertGreater(y1, y0, "uprights run top to bottom")
                        if abs(y1 - y0) <= 2 and min(y0, y1) >= RTL_BASE[sid]:
                            self.assertLess(x1, x0, "a base runs right to left")

    def test_naskh_bodies_start_and_end_where_the_chart_shows(self):
        # Sakkal's arrows: the tooth of ب and the top of ر, ن, ل begin at the right and the
        # stroke ends at the tail on the left; the head of ج and ع begins on the left and
        # the bowl ends on the right, below the baseline.
        right_to_left = "اإآبتثپدذرزژسشنلكیيئ"
        left_head = "جحخچعغ"
        for sid in ("arabic", "persian"):
            for ch, letter in _letters(sid).items():
                body = letter["stroke_paths"][0]
                (sx, sy), ((ex, ey), _) = strokes.start_point(body), strokes.end_direction(body)
                with self.subTest(script=sid, letter=ch):
                    if ch in right_to_left:
                        self.assertGreaterEqual(sx, ex)
                    if ch in left_head:
                        self.assertLess(sx, ex)
                        self.assertGreater(ey, sy + 20)

    def test_stroke_directions_follow_the_basic_rules(self):
        # Straight horizontal strokes run left to right; vertical ones run top to bottom.
        # (A circle, ㅇ, starts at the top and runs anticlockwise.)
        for sid in EAST_ASIAN:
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
                *("arabic", "armenian", "bengali", "coptic", "cyrillic", "devanagari"),
                *("elder-futhark", "ethiopic", "georgian", "greek", "hangul", "hanzi"),
                *("hebrew", "hiragana", "italian", "kangxi-radicals", "katakana", "latin"),
                *("ogham", "old-english"),
                *("persian", "syriac", "tamil", "thai", "tibetan"),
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
    """Greek, Latin, Cyrillic and Old English (issue #91), and Italian (issue #114)."""

    SCRIPTS = ("greek", "latin", "italian", "cyrillic", "old-english")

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
        self.assertEqual(strokes.LINED, frozenset((*self.SCRIPTS, *CAUCASIAN)))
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

# Issue #114: Italian in the school cursive (corsivo) of the Venturelli model. Each letter
# is one stroke from its entry to its exit; the dots of i and j, the bar of t and the
# second stroke of x are written after the word. An accented vowel is its base letter's
# strokes and then the accent, which on ì takes the place of the dot.
ITALIAN_LIFTS = {"i": 2, "j": 2, "t": 2, "x": 2}
ITALIAN_ACCENTS = {
    "à": ("a", "grave"),
    "è": ("e", "grave"),
    "é": ("e", "acute"),
    "ì": ("i", "grave"),
    "ò": ("o", "grave"),
    "ù": ("u", "grave"),
}


class ItalianStrokeTests(unittest.TestCase):
    """Italian corsivo (issue #114)."""

    def setUp(self):
        self.doc = scripts.load("italian")
        self.letters = _letters("italian")

    def test_every_letter_is_drawn_from_the_cited_model(self):
        self.assertEqual(len(self.letters), 32)
        for ch, letter in self.letters.items():
            with self.subTest(letter=ch):
                self.assertTrue(letter.get("stroke_paths"))
        source = self.doc["stroke_source"]
        self.assertIn("Venturelli", source)
        self.assertIn("corsivo", source)
        self.assertIn("not taken from a font", source)

    def test_stroke_counts(self):
        for ch, letter in self.letters.items():
            if ch in ITALIAN_ACCENTS:
                continue
            with self.subTest(letter=ch):
                self.assertEqual(len(letter["stroke_paths"]), ITALIAN_LIFTS.get(ch, 1))

    def test_accented_vowels_are_the_base_letter_then_the_accent(self):
        for ch, (base, kind) in ITALIAN_ACCENTS.items():
            paths = self.letters[ch]["stroke_paths"]
            base_paths = self.letters[base]["stroke_paths"]
            with self.subTest(letter=ch):
                if base == "i":
                    # The accent replaces the dot: the body of i, then the accent.
                    self.assertTrue(_is_dot(base_paths[1]))
                    self.assertEqual(paths, [base_paths[0], paths[-1]])
                else:
                    self.assertEqual(paths[:-1], base_paths)
                    self.assertEqual(len(paths), len(base_paths) + 1)
                accent = strokes.parse(paths[-1])
                self.assertEqual([c for c, _ in accent], ["M", "L"])
                (x0, y0), (x1, y1) = accent[0][1], accent[1][1]
                self.assertGreater(x1, x0, "written left to right")
                self.assertLess(max(y0, y1), 40, "above the waistline")
                if kind == "grave":
                    self.assertGreater(y1, y0, "the grave runs down to the right")
                else:
                    self.assertLess(y1, y0, "the acute rises to the right")
                self.assertIn(f"the {kind} accent", self.letters[ch]["formation"])
                self.assertIn("after the whole word", self.letters[ch]["formation"])

    def test_starts_and_exits_agree_with_the_joining_data(self):
        # Oval letters start under the waistline; the others start from the baseline.
        # High exits (b o v w) end on the waistline; the others leave low.
        from hand_script import joining

        table = {x["letter"]: x for x in joining.for_script("italian")["letters"]}
        for ch, letter in self.letters.items():
            body = letter["stroke_paths"][0]
            _, sy = strokes.start_point(body)
            (_, ey), _ = strokes.end_direction(body)
            with self.subTest(letter=ch):
                if table[ch]["entry"] == "oval":
                    self.assertLessEqual(sy, 46)
                else:
                    self.assertGreaterEqual(sy, 68)
                if table[ch]["exit"] == "waistline":
                    self.assertLessEqual(ey, 42)
                else:
                    self.assertGreaterEqual(ey, 60)
                n = len(letter["stroke_paths"])
                self.assertEqual("lift" in table[ch], n > 1)

    def test_formation_notes_count_the_strokes_and_name_the_italic_difference(self):
        italic = _ductus("italic")
        for ch, letter in self.letters.items():
            if ch in ITALIAN_ACCENTS:
                continue
            n, k = len(letter["stroke_paths"]), italic[ch]
            note = letter["formation"]
            with self.subTest(letter=ch):
                self.assertTrue(note.startswith("School cursive (corsivo, Venturelli's model)"))
                self.assertIn(f"; {n} stroke{'s' if n > 1 else ''}, as drawn.", note)
                self.assertIn("The italic hand of latin.json", note)
                self.assertTrue(note.endswith(f"; {k} stroke{'s' if k > 1 else ''}."))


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


# Thai: the head groups of the Ministry of Education model, as the file's stroke_source lists
# them, and the letters whose line from the head is a slanting curve.
THAI_HEADS = {
    "inward loop (หัวเข้า)": "งฌญฒณดตถผฝยลวสอฮ",
    "outward loop (หัวออก)": "คฅจฉฎฏฐทนบปพฟภมรศษหฬ",
    "two-tiered loop (หัวสองชั้น)": "ขช",
    "loop with a notched top (หัวหยัก)": "ฃซฆฑ",
}
THAI_SLANTING = "คฅจฐฒดตลศส"
# Tibetan: the letters the Tibetan Language Institute chart draws, with its stroke counts.
TLI_COUNTS = {"ཀ": 4, "ཁ": 4, "ག": 4, "ང": 3, "ཅ": 3, "ཆ": 3, "ཇ": 4, "ཉ": 4}
TIBETAN_HEAD_Y = 24.0
COUNT_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}


def _region(x, y):
    """The place on the grid a formation note names: upper / middle / lower, left / right."""
    v = "upper" if y < 46 else "lower" if y > 58 else "middle"
    h = "left" if x < 46 else "right" if x > 54 else "centre"
    if h == "centre":
        return "centre" if v == "middle" else f"{v} centre"
    return f"{v} {h}"


def _pairs(nums):
    return list(zip(nums[0::2], nums[1::2], strict=True))


def _samples(path, n=12):
    """Points along a path: its segment ends and n points on each curve."""
    segs = strokes.parse(path)
    out, (x, y) = [segs[0][1]], segs[0][1]
    for cmd, nums in segs[1:]:
        if cmd == "Q":
            cx, cy, ex, ey = nums
            for i in range(1, n + 1):
                t = i / n
                out.append(
                    (
                        (1 - t) ** 2 * x + 2 * (1 - t) * t * cx + t * t * ex,
                        (1 - t) ** 2 * y + 2 * (1 - t) * t * cy + t * t * ey,
                    )
                )
        else:
            steps = max(1, int(math.hypot(nums[0] - x, nums[1] - y) // 2))
            for i in range(1, steps + 1):
                out.append((x + (nums[0] - x) * i / steps, y + (nums[1] - y) * i / steps))
        x, y = nums[-2:]
    return out


class ThaiTibetanStrokeTests(unittest.TestCase):
    """Thai begun at the head loop; Tibetan U-chen hung from the head line (issue #110)."""

    def test_every_letter_is_drawn_on_the_grid_and_cites_its_model(self):
        cited = {"thai": "กระทรวงศึกษาธิการ", "tibetan": "Tibetan Language Institute"}
        for sid in HEAD_FILES:
            doc = scripts.load(sid)
            self.assertIn(cited[sid], doc["stroke_source"])
            entries = [x for _, x in A.letter_entries(doc)]
            self.assertEqual(len(entries), {"thai": 44, "tibetan": 30}[sid])
            for letter in entries:
                with self.subTest(script=sid, letter=letter["lower"]):
                    self.assertTrue(letter.get("stroke_paths"))
                    for path in letter["stroke_paths"]:
                        strokes.parse(path)  # raises on a path off the 100 x 100 grid

    def test_thai_head_groups_agree_with_the_source(self):
        source = scripts.load("thai")["stroke_source"]
        for kind, chars in THAI_HEADS.items():
            self.assertIn(" ".join(chars), source, kind)
        self.assertIn(" ".join(THAI_SLANTING), source)
        self.assertIn("except ก and ธ", source)
        letters = _letters("thai")
        grouped = "".join(THAI_HEADS.values())
        self.assertEqual(sorted(grouped + "กธ"), sorted(letters))
        for kind, chars in THAI_HEADS.items():
            for ch in chars:
                self.assertIn(f"the head, a {kind}", letters[ch]["formation"].replace("an ", "a "))

    def test_thai_first_path_starts_at_the_head_loop_the_note_places(self):
        place = re.compile(
            r"Begin at the head, an? .+? at the (upper|middle|lower)?\s?(left|right|centre)"
        )
        for ch, letter in _letters("thai").items():
            note, first = letter["formation"], letter["stroke_paths"][0]
            with self.subTest(letter=ch):
                if ch in "กธ":
                    self.assertIn("No head", note)
                    self.assertNotIn("Begin at the head", note)
                    continue
                m = place.search(note)
                self.assertIsNotNone(m, "the note places the head")
                named = " ".join(p for p in m.groups() if p)
                self.assertEqual(_region(*strokes.start_point(first)), named)
                # The head is a small closed loop: the pen comes back to where it started
                # within the first few segments, and the loop is small.
                segs = strokes.parse(first)
                start = segs[0][1]
                back = [i for i, (_, nums) in enumerate(segs[1:7], 1) if nums[-2:] == start]
                self.assertTrue(back, "the first path closes a loop at its start")
                loop = [p for _, nums in segs[: back[0] + 1] for p in _pairs(nums)]
                xs, ys = zip(*loop, strict=True)
                self.assertLessEqual(max(xs) - min(xs), 12)
                self.assertLessEqual(max(ys) - min(ys), 12)

    def test_thai_outward_and_inward_heads_are_distinct(self):
        letters = _letters("thai")
        inward = letters["ถ"]["stroke_paths"][0]
        outward = letters["ภ"]["stroke_paths"][0]
        self.assertNotEqual(inward, outward)
        # Their heads traverse the loop in opposite directions.
        self.assertGreater(strokes.parse(inward)[1][1][1], strokes.start_point(inward)[1])
        self.assertLess(strokes.parse(outward)[1][1][1], strokes.start_point(outward)[1])

    def test_thai_line_from_the_head_runs_as_the_note_says(self):
        for ch, letter in _letters("thai").items():
            if ch in "กธ":
                continue
            segs = strokes.parse(letter["stroke_paths"][0])
            start = segs[0][1]
            i = next(i for i, (_, nums) in enumerate(segs[1:], 1) if nums[-2:] == start)
            dx = segs[i + 1][1][-2] - start[0]
            dy = segs[i + 1][1][-1] - start[1]
            with self.subTest(letter=ch):
                slanting = "the line from the head is a slanting curve" in letter["formation"]
                self.assertEqual(slanting, ch in THAI_SLANTING)
                if slanting:
                    self.assertGreater(abs(dx), 0.3 * abs(dy))
                    self.assertEqual(segs[i + 1][0], "Q", "a curve")
                else:
                    self.assertIn("the line from the head is upright", letter["formation"])
                    self.assertLessEqual(abs(dx), 0.3 * abs(dy))

    def test_thai_stroke_count_is_the_noted_count(self):
        for ch, letter in _letters("thai").items():
            m = re.search(r"(one|two) strokes?", letter["formation"])
            with self.subTest(letter=ch):
                self.assertIsNotNone(m)
                self.assertEqual(len(letter["stroke_paths"]), COUNT_WORDS[m.group(1)])
        source = scripts.load("thai")["stroke_source"]
        lifted = {ch for ch, x in _letters("thai").items() if len(x["stroke_paths"]) > 1}
        self.assertEqual(lifted, set("ญฐษ"))
        self.assertIn("the foot (เชิง) of ญ and ฐ and the inner stroke (ไส้) of ษ", source)

    def test_thai_tails_of_po_fo_rise_straight(self):
        letters = _letters("thai")
        for ch in "ปฝฟ":
            cmd, nums = strokes.parse(letters[ch]["stroke_paths"][0])[-1]
            with self.subTest(letter=ch):
                self.assertEqual(cmd, "L", "the tail is straight")
                self.assertLess(nums[1], 30, "and rises above the body")

    def test_tibetan_head_line_first_and_counts(self):
        for ch, letter in _letters("tibetan").items():
            paths = letter["stroke_paths"]
            segs = strokes.parse(paths[0])
            (x0, y0), (cmd, (x1, y1)) = segs[0][1], segs[1]
            m = re.search(r"Written in (\w+) strokes?", letter["formation"])
            with self.subTest(letter=ch):
                self.assertEqual((len(segs), cmd), (2, "L"), "the head line is one straight stroke")
                self.assertEqual((y0, y1), (TIBETAN_HEAD_Y, TIBETAN_HEAD_Y))
                self.assertGreater(x1, x0, "drawn left to right")
                self.assertIsNotNone(m, "the note gives the count")
                self.assertEqual(len(paths), COUNT_WORDS[m.group(1)])
                if ch in TLI_COUNTS:
                    self.assertEqual(len(paths), TLI_COUNTS[ch], "the chart's count")
                    self.assertIn("Tibetan Language Institute chart", letter["formation"])
                for path in paths:
                    top = min(y for _, y in _points(path))
                    self.assertGreaterEqual(top, TIBETAN_HEAD_Y - 12, "hangs from the line")

    def test_tibetan_each_stroke_grows_out_of_one_already_drawn(self):
        for ch, letter in _letters("tibetan").items():
            paths = letter["stroke_paths"]
            for k in range(1, len(paths)):
                sx, sy = strokes.start_point(paths[k])
                drawn = [p for path in paths[:k] for p in _samples(path)]
                near = min(math.hypot(sx - x, sy - y) for x, y in drawn)
                with self.subTest(letter=ch, stroke=k + 1):
                    self.assertTrue(sy <= TIBETAN_HEAD_Y + 2 or near <= 3, (sx, sy, near))

    def test_tibetan_flagged_letters_are_their_base_plus_the_flag(self):
        letters = _letters("tibetan")
        for base, flagged in (("ཅ", "ཙ"), ("ཆ", "ཚ"), ("ཇ", "ཛ")):
            with self.subTest(letter=flagged):
                paths = letters[flagged]["stroke_paths"]
                self.assertEqual(paths[:-1], letters[base]["stroke_paths"])
                (_, ey), _ = strokes.end_direction(paths[-1])
                self.assertLess(ey, TIBETAN_HEAD_Y, "the flag rises above the head line")

    def test_sheets_show_the_diagrams(self):
        for sid in HEAD_FILES:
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

    def test_right_to_left_sheets_draw_every_letter(self):
        for sid in RTL_FILES:
            doc = scripts.load(sid)
            html = sheets.letter_sheet(doc)
            n = sum(1 for _ in A.letter_entries(doc))
            with self.subTest(script=sid):
                self.assertEqual(html.count('<div class="diagram">'), n)
                self.assertNotIn(strokes.NOT_DRAWN, html)
                self.assertNotIn("not yet drawn for this script", html)
                self.assertIn("Source: " + doc["stroke_source"].split(",")[0], html)

    def test_other_scripts_say_their_diagrams_are_not_yet_drawn(self):
        for sid in scripts.available():
            doc = scripts.load(sid)
            if strokes.has_strokes(doc):
                continue
            html = sheets.letter_sheet(doc)
            with self.subTest(script=sid):
                self.assertIn("Stroke-order diagrams: not yet drawn for this script", html)
                self.assertNotIn("<svg", html)


# --- Armenian, Georgian and Ethiopic (issue #109) ---------------------------------------

# Armenian small letters by the Aybbenaran rules the file cites: a stem first, an arch or
# bowl springing from it a second stroke, a u-shape one stroke, crossbars and ticks last.
ARMENIAN_COUNTS = {
    **dict(
        zip(
            "աբգդեզէըթժիլխծկհձղճմյնշոչպջռսվտրցւփքօֆև",
            [
                *(1, 2, 2, 3, 2, 2, 2, 2, 2, 3, 2, 1, 2, 1, 1, 2, 2, 2, 1, 1),
                *(1, 1, 1, 2, 1, 1, 2, 2, 1, 2, 1, 2, 1, 1, 2, 3, 1, 2, 1),
            ],
            strict=True,
        )
    ),
    "ու": 3,
}
# An Armenian letter whose first stroke is its stem: one straight stroke, top to bottom.
ARMENIAN_STEM_FIRST = (*"բդեթիխղոռրք", "ու")
# Georgian (Deda Ena): one continuous stroke, except the separate crossing strokes the
# file's stroke_source names, written last.
GEORGIAN_TWO_STROKES = {"ჭ", "ჯ", "ჵ"}
# Ethiopic first-order forms by the Ministry of Education primer the file cites.
ETHIOPIC_COUNTS = dict(
    zip(
        "ሀለሐመሠረሰቀበተኀነአከወዐዘየደገጠጰጸፀፈፐ",
        [1, 2, 2, 3, 1, 1, 2, 3, 1, 2, 1, 2, 2, 3, 2, 1, 3, 2, 2, 1, 1, 4, 3, 2, 2, 2],
        strict=True,
    )
)
# Each Amharic letter is its base letter's strokes, then the bar that marks it.
AMHARIC_BASES = {
    "ሸ": "ሰ",
    "ቸ": "ተ",
    "ኘ": "ነ",
    "ኸ": "ከ",
    "ዠ": "ዘ",
    "ጀ": "ደ",
    "ጨ": "ጠ",
    "ቨ": "በ",
}
CAUCASIAN = ("armenian", "georgian")
PRIMERS = {"armenian": "Aybbenaran", "georgian": "Deda Ena", "ethiopic": "Ministry of Education"}


class ArmenianGeorgianEthiopicStrokeTests(unittest.TestCase):
    """Armenian, Georgian and Ethiopic (issue #109)."""

    SCRIPTS = (*CAUCASIAN, "ethiopic")

    def test_every_letter_has_paths_on_the_grid_and_the_primer_is_cited(self):
        for sid in self.SCRIPTS:
            doc = scripts.load(sid)
            with self.subTest(script=sid):
                self.assertTrue(strokes.has_strokes(doc))
                self.assertIn(PRIMERS[sid], doc["stroke_source"])
                self.assertEqual(A.validate(doc, sid), [])
            entries = list(A.letter_entries(doc))
            self.assertTrue(any(table != "letters" for table, _ in entries), sid)
            for table, letter in entries:
                with self.subTest(script=sid, table=table, letter=letter["lower"]):
                    self.assertTrue(letter.get("stroke_paths"))
                    for path in letter["stroke_paths"]:
                        for _, nums in strokes.parse(path):
                            self.assertTrue(all(0 <= v <= strokes.GRID for v in nums))

    def test_armenian_counts_follow_the_primer_rules(self):
        letters = _letters("armenian")
        self.assertEqual(set(letters), set(ARMENIAN_COUNTS))
        for ch, n in ARMENIAN_COUNTS.items():
            with self.subTest(letter=ch):
                self.assertEqual(len(letters[ch]["stroke_paths"]), n)
        for ch in ARMENIAN_STEM_FIRST:
            first = letters[ch]["stroke_paths"][0]
            (x0, y0), (x1, y1) = (nums[-2:] for _, nums in strokes.parse(first)[:2])
            with self.subTest(letter=ch):
                self.assertEqual(len(strokes.parse(first)), 2)
                self.assertEqual(x0, x1)
                self.assertGreater(y1, y0)
        # The digraph ու is ո and then ւ, each in its own strokes.
        self.assertEqual(len(letters["ու"]["stroke_paths"]), 3)

    def test_armenian_gim_descender_runs_down_from_the_bowl(self):
        path = _letters("armenian")["գ"]["stroke_paths"][0]
        commands = strokes.parse(path)
        points = [nums[-2:] for _, nums in commands]
        # The bowl closes up its right edge to its starting point; the final
        # segment then retains the straight right-hand descender.
        self.assertEqual(points[0], (60.0, 52.0))
        self.assertEqual(points[-3], (60.0, 72.0))
        self.assertEqual(points[-2:], [(60.0, 52.0), (60.0, 90.0)])

    def test_armenian_gim_foot_touches_the_descender(self):
        letter = _letters("armenian")["գ"]
        foot = strokes.parse(letter["stroke_paths"][1])
        # The foot stroke starts on the descender at (60, 84).
        self.assertEqual(foot[0][1][-2:], (60.0, 84.0))

    def test_georgian_gani_descends_below_the_baseline(self):
        path = _letters("georgian")["გ"]["stroke_paths"][0]
        ys = [y for _, nums in strokes.parse(path) for _, y in _pairs(nums)]
        self.assertGreater(max(ys), strokes.LINED_BASELINE)
        self.assertGreater(min(ys), 40)

    def test_georgian_letters_are_one_stroke_unless_a_stroke_crosses(self):
        letters = _letters("georgian")
        self.assertEqual(len(letters), 38)
        for ch, letter in letters.items():
            with self.subTest(letter=ch):
                want = 2 if ch in GEORGIAN_TWO_STROKES else 1
                self.assertEqual(len(letter["stroke_paths"]), want)
        for ch in GEORGIAN_TWO_STROKES:
            self.assertIn(ch, scripts.load("georgian")["stroke_source"])

    def test_ethiopic_counts_and_amharic_letters_are_base_then_bar(self):
        letters = _letters("ethiopic")
        self.assertEqual(set(letters), set(ETHIOPIC_COUNTS) | set(AMHARIC_BASES))
        for ch, n in ETHIOPIC_COUNTS.items():
            with self.subTest(letter=ch):
                self.assertEqual(len(letters[ch]["stroke_paths"]), n)
        source = scripts.load("ethiopic")["stroke_source"]
        for ch, base in AMHARIC_BASES.items():
            paths, base_paths = letters[ch]["stroke_paths"], letters[base]["stroke_paths"]
            with self.subTest(letter=ch):
                self.assertIn(f"{ch} from {base}", source)
                self.assertEqual(paths[:-1], base_paths)
                bar = strokes.parse(paths[-1])
                self.assertEqual(len(bar), 2)
                self.assertEqual(bar[0][1][1], bar[1][1][1])  # level
                self.assertGreater(bar[1][1][0], bar[0][1][0])  # drawn left to right

    def test_straight_strokes_run_left_to_right_and_down(self):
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

    def test_lined_letters_keep_to_the_guide_lines(self):
        # Armenian and Georgian small letters sit on the writing lines (waistline 40,
        # baseline 72): every letter reaches the baseline band, nothing above 10 or below 94.
        for sid in CAUCASIAN:
            self.assertIn(sid, strokes.LINED)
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
                    self.assertGreaterEqual(max(ys), 66)
        self.assertNotIn("ethiopic", strokes.LINED)

    def test_letter_and_rubric_sheets_draw_every_letter(self):
        from hand_script import assess

        for sid in self.SCRIPTS:
            doc = scripts.load(sid)
            html = sheets.letter_sheet(doc)
            n = sum(1 for _ in A.letter_entries(doc))
            with self.subTest(script=sid):
                self.assertEqual(html.count('<div class="diagram">'), n)
                self.assertNotIn(strokes.NOT_DRAWN, html)
                self.assertNotIn("not yet drawn for this script", html)
                self.assertIn("Source: " + escape(doc["stroke_source"].split(",")[0]), html)
                self.assertIn("Examples drawn from the stroke data", assess.rubric_sheet(doc))

    def test_diagrams_are_deterministic(self):
        for sid in self.SCRIPTS:
            doc = scripts.load(sid)
            with self.subTest(script=sid):
                self.assertEqual(sheets.letter_sheet(doc), sheets.letter_sheet(copy.deepcopy(doc)))


# --- Elder Futhark, Ogham and Coptic (issue #111) -----------------------------------------

# Runes: the staves and twigs each rune's formation note names. A bowl, flag or angle is one
# cut; the zigzag of ᛊ is three.
RUNE_COUNTS = dict(
    zip(
        "ᚠᚢᚦᚨᚱᚲᚷᚹᚺᚾᛁᛃᛇᛈᛉᛊᛏᛒᛖᛗᛚᛜᛞᛟ",
        [3, 2, 2, 3, 2, 1, 2, 2, 3, 2, 1, 2, 3, 3, 3, 3, 3, 3, 3, 4, 2, 2, 4, 2],
        strict=True,
    )
)
# The staves a rune's formation note names ("A stave", "Two staves", "A single stave").
RUNE_STAVES = {"A single stave": 1, "A stave": 1, "Two staves": 2}
# The forfeda are drawn as the Unicode Ogham chart shapes them: the stemline, then the sign.
FORFEDA_COUNTS = {"ᚕ": 3, "ᚖ": 2, "ᚗ": 2, "ᚘ": 5, "ᚙ": 8, "ᚚ": 2}
OGHAM_STEM = "M10 50 L90 50"
# Coptic letters whose shape is a letter of the uncial hand in hands.json: they take its
# count of strokes (Johnston's ductus).
COPTIC_AS_UNCIAL = {
    "ⲃ": "b",
    "ⲉ": "e",
    "ⲓ": "i",
    "ⲕ": "k",
    "ⲛ": "n",
    "ⲟ": "o",
    "ⲣ": "p",
    "ⲥ": "c",
    "ⲧ": "t",
    "ⲭ": "x",
    "ⲍ": "z",
}
COPTIC_COUNTS = dict(
    zip(
        "ⲁⲃⲅⲇⲉⲍⲏⲑⲓⲕⲗⲙⲛⲝⲟⲡⲣⲥⲧⲩⲫⲭⲯⲱϣϥϩϫϭϯϧ",
        [
            2,
            2,
            2,
            3,
            3,
            3,
            3,
            3,
            1,
            3,
            2,
            3,
            3,
            2,
            2,
            3,
            2,
            2,
            2,
            2,
            3,
            2,
            2,
            2,
            2,
            2,
            1,
            3,
            1,
            3,
            1,
        ],
        strict=True,
    )
)


def _straight(path):
    """The start and end of a stroke that is one straight line, else None."""
    segs = strokes.parse(path)
    if len(segs) != 2 or segs[1][0] != "L":
        return None
    return segs[0][1], segs[1][1]


class AncientStrokeTests(unittest.TestCase):
    """Elder Futhark, Ogham and Coptic drawn; Phoenician left without a cited order."""

    SCRIPTS = ("elder-futhark", "ogham", "coptic")

    def test_every_letter_is_drawn_and_the_source_is_cited(self):
        for sid in self.SCRIPTS:
            doc = scripts.load(sid)
            with self.subTest(script=sid):
                self.assertTrue(strokes.has_strokes(doc))
                self.assertEqual(A.validate(doc, sid), [])
                self.assertEqual(A.stroke_problems(doc), [])
            for table, letter in A.letter_entries(doc):
                with self.subTest(script=sid, table=table, letter=letter["lower"]):
                    self.assertTrue(letter.get("stroke_paths"))
                    for path in letter["stroke_paths"]:
                        strokes.parse(path)
        self.assertIn("Meijer", scripts.load("elder-futhark")["stroke_source"])
        self.assertIn("McManus", scripts.load("ogham")["stroke_source"])
        self.assertIn("Johnston", scripts.load("coptic")["stroke_source"])

    def test_supplements_are_drawn(self):
        self.assertEqual(set(_letters("ogham")) & set(FORFEDA_COUNTS), set(FORFEDA_COUNTS))
        self.assertTrue(_letters("coptic")["ϧ"]["stroke_paths"])

    def test_phoenician_has_no_cited_order_and_stays_undrawn(self):
        doc = scripts.load("phoenician")
        self.assertFalse(strokes.has_strokes(doc))
        self.assertFalse(any(x.get("stroke_paths") for _, x in A.letter_entries(doc)))
        html = sheets.letter_sheet(doc)
        self.assertIn("Stroke-order diagrams: not yet drawn for this script", html)

    def test_rune_counts_are_the_staves_and_twigs(self):
        letters = _letters("elder-futhark")
        self.assertEqual(set(letters), set(RUNE_COUNTS))
        for ch, n in RUNE_COUNTS.items():
            with self.subTest(letter=ch):
                self.assertEqual(len(letters[ch]["stroke_paths"]), n)

    def test_staves_are_cut_first_top_to_bottom(self):
        for ch, letter in _letters("elder-futhark").items():
            note = letter["formation"]
            staves = next((k for lead, k in RUNE_STAVES.items() if note.startswith(lead)), 0)
            paths = letter["stroke_paths"]
            with self.subTest(letter=ch):
                for path in paths[:staves]:
                    (x0, y0), (x1, y1) = _straight(path)
                    self.assertEqual(x0, x1)
                    self.assertEqual((y0, y1), (15, 85))
                # No later stroke is a full-height stave, and a rune without one has none.
                for path in paths[staves:]:
                    line = _straight(path)
                    self.assertFalse(line and line[0][0] == line[1][0] and line[0][1] == 15)
                if staves == 2:  # left before right
                    self.assertLess(
                        strokes.start_point(paths[0])[0], strokes.start_point(paths[1])[0]
                    )
                # The twigs follow from the top of the rune down.
                starts = [strokes.start_point(p)[1] for p in paths[staves:]]
                self.assertEqual(starts, sorted(starts))

    def test_ogham_has_its_stemline_then_one_stroke_per_score(self):
        for ch, letter in _letters("ogham").items():
            paths = letter["stroke_paths"]
            want = FORFEDA_COUNTS.get(ch, letter.get("strokes", 0) + 1)
            with self.subTest(letter=ch):
                self.assertEqual(paths[0], OGHAM_STEM)
                self.assertEqual(len(paths), want)
                if "strokes" in letter:
                    n = letter["strokes"]
                    self.assertTrue(letter["formation"].startswith(f"{n} "))

    def test_ogham_scores_sit_where_their_group_puts_them(self):
        for ch, letter in _letters("ogham").items():
            group = letter.get("aicme")
            if not group:
                continue
            scores = [_straight(p) for p in letter["stroke_paths"][1:]]
            with self.subTest(letter=ch, group=group):
                for (x0, y0), (x1, y1) in scores:
                    self.assertLess(y0, y1)  # each score is drawn downward
                    if group == "aicme beithe":
                        self.assertEqual((x0, y0), (x1, 50))  # below the line
                    elif group == "aicme húatha":
                        self.assertEqual((x0, y1), (x1, 50))  # above the line
                    elif group == "aicme muine":
                        self.assertTrue(y0 < 50 < y1 and x0 > x1)  # slanting across
                    else:
                        self.assertTrue(y0 < 50 < y1 and x0 == x1)  # bisected by the line
                # Read from the root of the line: scores run left to right.
                xs = [s[0][0] for s in scores]
                self.assertEqual(xs, sorted(xs))

    def test_coptic_counts_follow_the_uncial_ductus(self):
        letters = _letters("coptic")
        self.assertEqual(set(letters), set(COPTIC_COUNTS))
        for ch, n in COPTIC_COUNTS.items():
            with self.subTest(letter=ch):
                self.assertEqual(len(letters[ch]["stroke_paths"]), n)
        uncial = _ductus("uncial")
        for ch, latin in COPTIC_AS_UNCIAL.items():
            with self.subTest(letter=ch, uncial=latin):
                self.assertEqual(len(letters[ch]["stroke_paths"]), uncial[latin])

    def test_coptic_round_letters_are_two_halves_from_the_top(self):
        letters = _letters("coptic")
        for ch in "ⲟⲑⲫⲱ":
            left, right = letters[ch]["stroke_paths"][:2]
            with self.subTest(letter=ch):
                self.assertEqual(strokes.start_point(left)[1], strokes.start_point(right)[1])
                self.assertLess(_centre([left])[0], _centre([right])[0])

    def test_straight_strokes_run_left_to_right_and_down(self):
        for sid in self.SCRIPTS:
            for ch, letter in _letters(sid).items():
                for path in letter["stroke_paths"]:
                    line = _straight(path)
                    if not line:
                        continue
                    (x0, y0), (x1, y1) = line
                    with self.subTest(script=sid, letter=ch, path=path):
                        if y1 == y0:
                            self.assertGreater(x1, x0)
                        if x1 == x0:
                            self.assertGreater(y1, y0)

    def test_letter_sheets_draw_every_letter(self):
        for sid in self.SCRIPTS:
            doc = scripts.load(sid)
            html = sheets.letter_sheet(doc)
            n = sum(1 for _ in A.letter_entries(doc))
            with self.subTest(script=sid):
                self.assertEqual(html.count('<div class="diagram">'), n)
                self.assertNotIn(strokes.NOT_DRAWN, html)
                self.assertIn("Stroke-order diagrams above each letter", html)
                self.assertNotIn(sid, strokes.LINED)
                self.assertEqual(html, sheets.letter_sheet(scripts.load(sid)))


# --- Kangxi radicals (issue #112) ---------------------------------------------------------


def _kangxi_count(letter):
    """The modern standard count, falling back to historical metadata when equal."""
    if "standard_strokes" in letter:
        return letter["standard_strokes"]
    if "strokes" in letter:
        return letter["strokes"]
    return int(re.search(r"(\d+) strokes?", letter["formation"]).group(1))


class KangxiStrokeTests(unittest.TestCase):
    """The 214 radicals, their side forms and the copy-line characters (issue #112)."""

    def test_every_entry_is_drawn_and_cites_the_hanzi_standard(self):
        doc = scripts.load("kangxi-radicals")
        self.assertEqual(doc["stroke_source"], scripts.load("hanzi")["stroke_source"])
        self.assertEqual(A.validate(doc, "kangxi-radicals"), [])
        self.assertEqual(A.stroke_problems(doc), [])
        entries = list(A.letter_entries(doc))
        self.assertEqual(len(entries), 245)
        for table, letter in entries:
            with self.subTest(table=table, letter=letter["lower"]):
                self.assertTrue(letter.get("stroke_paths"))
                for path in letter["stroke_paths"]:
                    strokes.parse(path)

    def test_path_count_is_the_recorded_stroke_count(self):
        for table, letter in A.letter_entries(scripts.load("kangxi-radicals")):
            with self.subTest(table=table, letter=letter["lower"]):
                self.assertEqual(len(letter["stroke_paths"]), _kangxi_count(letter))

    def test_corrected_radicals_follow_standard_geometry_and_order(self):
        letters = _letters("kangxi-radicals")
        for ch, historical, standard in (
            ("廴", 3, 2),
            ("骨", 10, 9),
            ("鼎", 13, 12),
        ):
            with self.subTest(letter=ch):
                self.assertEqual(
                    (letters[ch]["strokes"], letters[ch]["standard_strokes"]),
                    (historical, standard),
                )
                self.assertEqual(len(letters[ch]["stroke_paths"]), standard)
        self.assertEqual(
            letters["廴"]["stroke_paths"][0],
            "M18 14 L48 14 L26 46 L48 54 Q42 78 10 92",
        )
        self.assertEqual(letters["骨"]["stroke_paths"][0], "M22 4 L22 34")
        self.assertEqual(letters["骨"]["stroke_paths"][1], "M22 4 L78 4 L78 34")
        self.assertEqual(letters["骨"]["stroke_paths"][2], "M22 20 L50 20 L50 34")
        self.assertEqual(letters["鼎"]["stroke_paths"][-1], "M70 80 L92 80 L92 98")
        self.assertEqual((letters["瓦"]["strokes"], letters["瓦"]["standard_strokes"]), (5, 4))
        self.assertEqual((letters["鬼"]["strokes"], letters["鬼"]["standard_strokes"]), (10, 9))
        self.assertEqual((letters["禸"]["strokes"], letters["禸"]["standard_strokes"]), (5, 4))
        track = letters["禸"]["stroke_paths"]
        self.assertEqual(track[0], "M14 28 L14 94")
        self.assertNotIn("M50 6 L48 28", track)
        minister = letters["臣"]["stroke_paths"]
        self.assertEqual(minister[3], "M24 66 L76 66")
        self.assertIn("M50 8 L50 30", minister)
        self.assertIn("M50 66 L50 92", minister)
        self.assertEqual(minister[-1], "M24 8 L24 92 L76 92")
        ghost = letters["鬼"]["stroke_paths"]
        self.assertEqual(ghost[5], "M48 16.4 Q44 82 8 96")
        for ch in ("臼", "鼠"):
            self.assertTrue(letters[ch]["stroke_paths"][5].endswith("L80 88") or ch == "鼠")
        self.assertEqual(letters["臼"]["stroke_paths"][-1], "M20 88 L80 88")
        self.assertEqual(letters["鼠"]["stroke_paths"][5], "M20 38.7 L80 38.7")

    def test_entries_that_are_hanzi_are_written_as_the_hanzi(self):
        hanzi = _letters("hanzi")
        shared = 0
        for ch, letter in _letters("kangxi-radicals").items():
            if ch not in hanzi:
                continue
            shared += 1
            paths, model = letter["stroke_paths"], hanzi[ch]
            with self.subTest(letter=ch):
                self.assertEqual(len(paths), len(model["stroke_paths"]))
                i = 0
                for part in model.get("parts", []):
                    if "stroke" in part:
                        self.assertTrue(_runs_as(part["stroke"], paths[i]), paths[i])
                    i += part["strokes"]
                # Each stroke starts and ends where the Hanzi stroke does, so it runs the same way.
                for mine, theirs in zip(paths, model["stroke_paths"], strict=True):
                    self.assertEqual(strokes.start_point(mine), strokes.start_point(theirs))
                    self.assertEqual(strokes.end_direction(mine), strokes.end_direction(theirs))
        self.assertGreaterEqual(shared, 24)

    def test_straight_strokes_run_left_to_right_and_down(self):
        for ch, letter in _letters("kangxi-radicals").items():
            for path in letter["stroke_paths"]:
                segs = strokes.parse(path)
                if len(segs) != 2 or segs[1][0] != "L":
                    continue
                (x0, y0), (x1, y1) = segs[0][1], segs[1][1]
                with self.subTest(letter=ch, path=path):
                    if y1 == y0:
                        self.assertGreater(x1, x0)
                    if x1 == x0:
                        self.assertGreater(y1, y0)

    def test_letter_sheet_draws_every_entry(self):
        doc = scripts.load("kangxi-radicals")
        html = sheets.letter_sheet(doc)
        self.assertEqual(html.count('<div class="diagram">'), 245)
        self.assertNotIn(strokes.NOT_DRAWN, html)
        self.assertIn("Source: PRC standard stroke order", html)
        self.assertEqual(html, sheets.letter_sheet(scripts.load("kangxi-radicals")))


# --- Cherokee (issue #113) -------------------------------------------------------

# No cited source gives a numbered stroke order for the 86 Cherokee signs: the
# Cherokee Nation's syllabary chart and the Language Department's materials show the
# letter shapes only (Sequoyah's signs are single shapes, not built from parts), so no
# per-sign stroke order can be taken from them. The file keeps no stroke_source and is
# left open, as Phoenician was (issue #111), until a cited standard exists.


class CherokeeStrokeTests(unittest.TestCase):
    """Cherokee left open: no cited stroke order (issue #113)."""

    def test_cherokee_has_no_cited_order_and_stays_undrawn(self):
        doc = scripts.load("cherokee")
        self.assertFalse(strokes.has_strokes(doc))
        self.assertFalse(any(x.get("stroke_paths") for _, x in A.letter_entries(doc)))
        html = sheets.letter_sheet(doc)
        self.assertIn("Stroke-order diagrams: not yet drawn for this script", html)
        self.assertNotIn("<svg", html)


if __name__ == "__main__":
    unittest.main()
