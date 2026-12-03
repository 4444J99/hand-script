"""Data quality of the alphabet data files (`src/hand_script/data/*.json` with a `letters` table).

Every file is checked against the schema in `docs/alphabet-data-schema.md`
(`A.validate`), and then for: a name, a transliteration and a formation
note on every letter; no code point given to two letters; every code point assigned
and inside the writing system's Unicode blocks; every copy-line character in the
file's inventory or listed as punctuation; and one glossed word per word of each line.

Then against the cited standards of `data/inventory_standards.json`: every file's letter
count, and the values of every numeral system; and for completeness: stroke data for
every letter, real names and sounds, and every punctuation mark described in the
file's writing conventions.
"""

import copy
import re
import unittest
from pathlib import Path

import pytest

from hand_script import alphabet_schema as A
from hand_script import conventions, scripts

DOC = Path(__file__).resolve().parents[1] / "docs" / "alphabet-data-schema.md"
FILES = {sid: scripts.load(sid) for sid in scripts.available()}


class EveryFileTests(unittest.TestCase):
    def test_there_are_alphabet_files(self):
        self.assertGreaterEqual(len(FILES), 26)

    def test_every_file_validates_against_the_schema(self):
        for sid, doc in FILES.items():
            with self.subTest(file=sid):
                self.assertEqual(A.validate(doc, sid), [])

    def test_every_letter_has_a_name_transliteration_and_formation_note(self):
        for sid, doc in FILES.items():
            for table, letter in A.letter_entries(doc):
                with self.subTest(file=sid, table=table, letter=letter.get("lower")):
                    self.assertTrue(letter["name"].strip())
                    self.assertTrue(A.translit_of(letter).strip())
                    self.assertTrue(A.formation_of(letter).strip())

    def test_no_duplicate_code_points(self):
        for sid, doc in FILES.items():
            with self.subTest(file=sid):
                self.assertEqual(A.duplicate_codepoints(doc), [])

    def test_code_points_are_assigned_and_in_the_scripts_blocks(self):
        for sid, doc in FILES.items():
            with self.subTest(file=sid):
                self.assertEqual(A.codepoint_problems(doc), [])

    def test_copy_line_characters_are_in_the_inventory_or_punctuation(self):
        for sid, doc in FILES.items():
            with self.subTest(file=sid):
                self.assertEqual(A.passage_gaps(doc), [])

    def test_every_gloss_has_one_entry_per_word_of_its_line(self):
        for sid, doc in FILES.items():
            with self.subTest(file=sid):
                self.assertEqual(A.word_problems(doc), [])

    def test_punctuation_and_marks_are_not_letters(self):
        for sid, doc in FILES.items():
            letters = {c for _, letter in A.letter_entries(doc) for c in A.letter_chars(letter)}
            for item in doc.get("punctuation", []) + doc.get("marks", []):
                with self.subTest(file=sid, char=item["char"]):
                    self.assertNotIn(item["char"], letters)
                    self.assertTrue(item["name"].strip())

    def test_letter_counts_match_the_cited_standard_inventory(self):
        for sid, doc in FILES.items():
            with self.subTest(file=sid):
                self.assertEqual(A.inventory_problems(doc), [])

    def test_every_letter_has_stroke_data(self):
        for sid, doc in FILES.items():
            with self.subTest(file=sid):
                self.assertEqual(A.stroke_problems(doc), [])

    def test_names_and_sounds_are_present(self):
        for sid, doc in FILES.items():
            with self.subTest(file=sid):
                self.assertEqual(A.name_sound_problems(doc), [])

    def test_every_punctuation_mark_is_described_in_the_conventions(self):
        for sid, doc in FILES.items():
            with self.subTest(file=sid):
                self.assertEqual(A.punctuation_problems(doc, conventions.for_script(sid)), [])

    def test_numeral_systems_cover_their_standard_values(self):
        self.assertEqual(A.numeral_problems(conventions.load()), [])


class StandardsTests(unittest.TestCase):
    """The cited standards themselves."""

    def test_every_file_and_no_other_has_a_standard(self):
        self.assertEqual(sorted(A.load_standards()["alphabets"]), sorted(FILES))

    def test_every_standard_cites_a_source(self):
        std = A.load_standards()
        for sid, entry in std["alphabets"].items():
            with self.subTest(file=sid):
                self.assertGreater(len(entry["source"]), 10)
                self.assertGreater(len(entry["standard"]), 10)
                self.assertIsInstance(entry["letters"], int)
        for sid, systems in std["numerals"].items():
            for ns in systems:
                with self.subTest(system=sid, numerals=ns["system"]):
                    self.assertGreater(len(ns["source"]), 10)

    def test_value_specs(self):
        self.assertEqual(A.standard_values("0-9"), set(range(10)))
        self.assertEqual(A.standard_values("1-19"), set(range(1, 20)))
        self.assertEqual(
            A.standard_values("1-9, 10-90, 100-400"),
            set(range(1, 10)) | set(range(10, 100, 10)) | {100, 200, 300, 400},
        )
        self.assertEqual(A.standard_values("1, 5, 10"), {1, 5, 10})
        for bad in ("1-", "a", "10-95", "9-1"):
            with self.subTest(spec=bad), self.assertRaises(ValueError):
                A.standard_values(bad)

    def test_hangul_blocks_are_drawn_as_their_jamo_in_order(self):
        doc = FILES["hangul"]
        paths = {x["lower"]: x.get("stroke_paths", []) for _, x in A.letter_entries(doc)}
        for block in doc["blocks"]:
            parts = [p for j in block["jamo"] for p in (["ㄹ", "ㄱ"] if j == "ㄺ" else [j])]
            with self.subTest(block=block["block"]):
                self.assertEqual(len(paths[block["block"]]), sum(len(paths[j]) for j in parts))

    def test_ciphered_numerals_are_complete(self):
        # Coptic 900 is sampi; the golden numbers 1-16 are the younger futhark runes.
        coptic = {
            s["value"]: s["glyph"] for s in conventions.for_script("coptic")["numerals"][0]["signs"]
        }
        self.assertEqual(coptic[900], "ⳁ")
        golden = conventions.for_script("elder-futhark")["numerals"][0]["signs"]
        self.assertEqual([s["value"] for s in golden], list(range(1, 20)))


class TransliterationTests(unittest.TestCase):
    def test_every_file_names_its_transliteration_standard(self):
        for sid, doc in FILES.items():
            with self.subTest(file=sid):
                self.assertGreater(len(doc["translit_system"]), 10)

    def test_iso_9_russian(self):
        tr = {x["lower"]: x["translit"] for x in FILES["cyrillic"]["letters"]}
        self.assertEqual(
            "".join(tr[c] for c in "жцчшщюя"), "žcčšŝûâ", "ISO 9:1995 single-letter values"
        )

    def test_cherokee_follows_the_unicode_names(self):
        import unicodedata

        for _, letter in A.letter_entries(FILES["cherokee"]):
            name = unicodedata.name(letter["lower"])
            self.assertTrue(name.endswith(" " + letter["translit"].upper()), name)

    def test_semitic_consonants_agree_across_files(self):
        # Hebrew, Syriac and Phoenician share the 22 consonant values letter for letter.
        he = [A.translit_of(x).split(" / ")[0] for x in FILES["hebrew"]["letters"]]
        sy = [A.translit_of(x) for x in FILES["syriac"]["letters"]]
        ph = [A.translit_of(x) for x in FILES["phoenician"]["letters"]]
        self.assertEqual(he, sy)
        self.assertEqual(sy, ph)

    def test_hanzi_readings_are_pinyin_with_tones(self):
        for _, letter in A.letter_entries(FILES["hanzi"]):
            syllable = r"[a-zāáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜü]+"
            self.assertRegex(A.translit_of(letter), rf"^{syllable}(, {syllable})*$")


class ValidatorTests(unittest.TestCase):
    """The checks reject the faults they exist to catch."""

    def setUp(self):
        self.greek = copy.deepcopy(FILES["greek"])

    def test_rejects_a_letter_without_transliteration_or_formation(self):
        del self.greek["letters"][0]["translit"]
        self.greek["letters"][1]["formation"] = " "
        errors = A.validate(self.greek, "greek")
        self.assertTrue(any("letters[0]: no transliteration" in e for e in errors))
        self.assertTrue(any("letters[1]: no formation note" in e for e in errors))

    def test_rejects_unknown_keys_and_wrong_id(self):
        self.greek["letters"][0]["sond"] = "a"
        errors = A.validate(self.greek, "latin")
        self.assertTrue(any("unknown key 'sond'" in e for e in errors))
        self.assertTrue(any("'id' must equal the file name" in e for e in errors))

    def test_rejects_a_latin_letter_in_the_greek_file(self):
        self.greek["letters"][0]["upper"] = "A"  # U+0041, not U+0391
        problems = A.codepoint_problems(self.greek)
        self.assertEqual(len(problems), 1)
        self.assertIn("U+0041 is outside the blocks", problems[0])

    def test_rejects_a_duplicate_letter(self):
        self.greek["letters"][1]["lower"] = "α"
        self.assertEqual(len(A.duplicate_codepoints(self.greek)), 1)

    def test_rejects_a_stray_character_in_a_copy_line(self):
        self.greek["copy_lines"][1]["text"] += ";"
        self.assertEqual(A.passage_gaps(self.greek), [("Iliad 1.1 (plain)", ";")])

    def test_rejects_a_gloss_with_a_word_missing(self):
        del self.greek["copy_lines"][0]["words"][2]
        problems = A.word_problems(self.greek)
        self.assertTrue(any("do not spell the line" in p for p in problems))
        self.assertTrue(any("4 glossed words for 5 words" in p for p in problems))

    def test_rejects_a_misaligned_gloss(self):
        words = self.greek["copy_lines"][0]["words"]
        words[0], words[1] = words[1], words[0]
        self.assertTrue(A.word_problems(self.greek))

    def test_polytonic_letters_decompose_into_inventory_and_marks(self):
        self.assertNotIn("ἄ", A.inventory(self.greek))
        self.assertEqual(A.passage_gaps(self.greek), [])
        self.greek["marks"] = [m for m in self.greek["marks"] if m["char"] != "̓"]
        self.assertIn(("Iliad 1.1", "ἄ"), A.passage_gaps(self.greek))

    def test_rejects_a_letter_count_off_the_standard(self):
        del self.greek["letters"][-1]
        problems = A.inventory_problems(self.greek)
        self.assertEqual(problems, ["greek: 23 letters in the main table, the standard has 24"])

    def test_rejects_a_total_off_the_standard_and_a_bad_form(self):
        std = {
            "greek": {"letters": 23, "total": 30, "forms_of": {"ω": "ο", "ϝ": "ε"}},
        }
        problems = A.inventory_problems(self.greek, std)
        self.assertIn("greek: the standard inventory has no 'source'", problems)
        self.assertIn("greek: forms_of 'ϝ' -> 'ε' is not in the main table", problems)
        self.assertIn("greek: 22 letters in the main table, the standard has 23", problems)
        self.assertIn("greek: 22 letters in all tables, the standard has 30", problems)
        self.assertEqual(
            A.inventory_problems({"id": "x", "letters": []}, {}),
            ["x: no standard inventory in inventory_standards.json"],
        )

    def test_rejects_a_duplicate_order_and_a_decomposed_duplicate(self):
        ethiopic = copy.deepcopy(FILES["ethiopic"])
        ethiopic["letters"][1]["orders"][0] = ethiopic["letters"][0]["orders"][0]
        self.assertEqual(len(A.duplicate_codepoints(ethiopic)), 1)
        self.greek["letters"].append(dict(self.greek["letters"][0], upper="", lower="ά"))
        self.greek["letters"].append(dict(self.greek["letters"][0], upper="", lower="ά"))
        self.assertEqual(len(A.duplicate_codepoints(self.greek)), 1)

    def test_rejects_an_undrawn_letter_in_a_drawn_file(self):
        hiragana = copy.deepcopy(FILES["hiragana"])
        del hiragana["letters"][0]["stroke_paths"]
        self.assertEqual(len(A.stroke_problems(hiragana)), 1)
        # Greek with its stroke data removed, then one letter drawn: the other 23 are flagged.
        del self.greek["stroke_source"]
        for letter in self.greek["letters"]:
            letter.pop("stroke_paths", None)
        self.greek["letters"][0]["stroke_paths"] = ["M10 10 L90 90"]
        self.assertEqual(len(A.stroke_problems(self.greek)), 23)
        del self.greek["letters"][0]["stroke_paths"]
        self.greek["letters"][0]["formation"] = ""
        self.assertEqual(len(A.stroke_problems(self.greek)), 1)

    def test_rejects_placeholder_and_repeated_names(self):
        self.greek["letters"][0]["sound"] = "?"
        self.greek["letters"][1]["name"] = self.greek["letters"][2]["name"]
        self.greek["marks"][0]["name"] = "TODO"
        problems = A.name_sound_problems(self.greek)
        self.assertEqual(len(problems), 3)
        self.assertTrue(any("no real sound" in p for p in problems))
        self.assertTrue(any("is also" in p for p in problems))
        self.assertTrue(any("marks" in p and "no real name" in p for p in problems))

    def test_rejects_punctuation_the_conventions_omit(self):
        entry = copy.deepcopy(conventions.for_script("cyrillic"))
        cyrillic = FILES["cyrillic"]
        self.assertEqual(A.punctuation_problems(cyrillic, entry), [])
        entry["punctuation"]["marks"] = [
            m for m in entry["punctuation"]["marks"] if m["mark"] != "!"
        ]
        self.assertEqual(
            A.punctuation_problems(cyrillic, entry),
            [
                "cyrillic: '!' (EXCLAMATION MARK) is not described in writing_conventions.json"
                " (cyrillic)"
            ],
        )
        self.assertEqual(
            A.punctuation_problems(cyrillic, None),
            ["cyrillic: no entry in writing_conventions.json"],
        )

    def test_rejects_a_missing_or_extra_numeral_sign(self):
        conv = copy.deepcopy(conventions.load())
        coptic = next(e for e in conv["systems"] if e["id"] == "coptic")
        signs = coptic["numerals"][0]["signs"]
        signs[:] = [s for s in signs if s["value"] != 900] + [{"glyph": "x", "value": 1000}]
        self.assertEqual(
            A.numeral_problems(conv),
            [
                "coptic 'Coptic alphabetic numerals': no sign for 900",
                "coptic 'Coptic alphabetic numerals': sign for 1000 is outside the standard",
            ],
        )
        coptic["numerals"][0]["system"] = "Coptic numerals"
        problems = A.numeral_problems(conv)
        self.assertIn(
            "coptic: numeral system 'Coptic numerals' is missing from the standards", problems
        )
        self.assertIn(
            "coptic: numeral system 'Coptic alphabetic numerals' is missing from"
            " writing_conventions.json",
            problems,
        )

    def test_hangul_syllables_match_compatibility_jamo(self):
        hangul = copy.deepcopy(FILES["hangul"])
        self.assertEqual(A.passage_gaps(hangul), [])
        for table in A.supplements(hangul):
            table["letters"] = [x for x in table["letters"] if x["lower"] != "ㅄ"]
        self.assertIn("엾", {ch for _, ch in A.passage_gaps(hangul)})


class SchemaDocumentTests(unittest.TestCase):
    def test_schema_document_names_every_key_the_validator_knows(self):
        text = DOC.read_text(encoding="utf-8")
        keys = (
            set(A.TOP_REQUIRED)
            | set(A.TOP_OPTIONAL)
            | set(A.LETTER_REQUIRED)
            | set(A.LETTER_OPTIONAL)
            | set(A.COPY_REQUIRED)
            | set(A.COPY_OPTIONAL)
        )
        documented = set(re.findall(r"`([a-z_]+)`", text))
        self.assertEqual(sorted(keys - documented), [])

    def test_schema_document_lists_every_block_range(self):
        text = DOC.read_text(encoding="utf-8")
        for name, (lo, hi) in A.BLOCKS.items():
            with self.subTest(block=name):
                self.assertIn(f"{name} | U+{lo:04X}..U+{hi:04X}", text)


if __name__ == "__main__":
    unittest.main()
<<<<<<< HEAD


@pytest.mark.parametrize(
    ("document", "expected_error"),
    (
        ({"letters": 5}, "x: 'letters' has the wrong type"),
        ({"letters": None}, "x: 'letters' has the wrong type"),
        ({"letters": "abc"}, "x: 'letters' has the wrong type"),
        ({"letters": [None]}, "x letters[0]: must be an object"),
        ({"letters": [], "supplement": [None]}, "x supplement[0]: must be an object"),
        (
            {"letters": [], "supplement": [{"letters": None}]},
            "x supplement[0]: 'letters' has the wrong type",
        ),
        ({"letters": [], "supplement": "abc"}, "x: 'supplement' has the wrong type"),
        ({"letters": [], "supplement": 5}, "x: 'supplement' has the wrong type"),
    ),
)
def test_schema_reports_malformed_letter_tables_without_raising(document, expected_error):
    assert expected_error in A.validate(document, "x")
||||||| 209f380
=======


def test_schema_reports_malformed_letter_collections_without_crashing():
    for letters in (None, 42, "abc", [None]):
        doc = {"letters": letters}
        problems = A.validate(doc, "broken")
        assert problems


def test_schema_reports_malformed_supplements_without_crashing():
    for supplement in ([None], {"title": "bad", "letters": None}):
        doc = {"letters": [], "supplement": supplement}
        problems = A.validate(doc, "broken")
        assert any("supplement[0]" in problem for problem in problems)
        assert list(A.letter_entries(doc)) == []
>>>>>>> origin/main
