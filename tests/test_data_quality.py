"""Data quality of the alphabet data files (`src/hand_script/data/*.json` with a `letters` table).

Every file is checked against the schema in `docs/alphabet-data-schema.md`
(`alphabet_schema.validate`), and then for: a name, a transliteration and a formation
note on every letter; no code point given to two letters; every code point assigned
and inside the writing system's Unicode blocks; every copy-line character in the
file's inventory or listed as punctuation; and one glossed word per word of each line.
"""

import copy
import re
import unittest
from pathlib import Path

from hand_script import alphabet_schema as A
from hand_script import scripts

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
