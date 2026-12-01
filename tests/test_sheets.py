import tempfile
import unittest
from pathlib import Path

from hand_script import cli, scripts, sheets


class SheetTests(unittest.TestCase):
    def test_greek_has_24_letters_with_both_cases(self):
        g = scripts.load("greek")
        self.assertEqual(len(g["letters"]), 24)
        self.assertTrue(all(letter["upper"] and letter["lower"] for letter in g["letters"]))

    def test_hebrew_has_22_letters_and_5_finals(self):
        h = scripts.load("hebrew")
        self.assertEqual(len(h["letters"]), 22)
        forms = [f for letter in h["letters"] for f in letter["practice"]]
        self.assertEqual(len(forms), 27)

    def test_letter_sheet_rows_and_direction(self):
        h = scripts.load("hebrew")
        html = sheets.letter_sheet(h)
        self.assertEqual(html.count('class="row"'), 27)
        self.assertIn("cells rtl", html)
        self.assertNotIn("cells rtl", sheets.letter_sheet(scripts.load("greek")))

    def test_copy_sheet_contains_text_and_escapes(self):
        g = scripts.load("greek")
        g["copy_lines"] = [{"source": "<x>", "text": "α&β", "gloss": "g"}]
        html = sheets.copy_sheet(g)
        self.assertIn("&lt;x&gt;", html)
        self.assertIn("α&amp;β", html)

    def test_copy_lines_exact(self):
        g = scripts.load("greek")
        texts = [c["text"] for c in g["copy_lines"]]
        self.assertIn("μηνιν αειδε θεα Πηληιαδεω Αχιληος", texts)
        self.assertIn("ἄνδρα μοι ἔννεπε Μοῦσα πολύτροπον ὃς μάλα πολλὰ", texts)
        h = scripts.load("hebrew")
        finals = {f for letter in h["letters"] for f in letter["practice"][1:]}
        self.assertEqual(finals, set("ךםןףץ"))

    def test_new_scripts_complete(self):
        counts = {"hiragana": 46, "devanagari": 44, "arabic": 28, "latin": 26}
        for sid, n in counts.items():
            d = scripts.load(sid)
            self.assertEqual(len(d["letters"]), n, sid)
            self.assertTrue(d["copy_lines"], sid)
            chars = [letter["lower"] for letter in d["letters"]]
            self.assertEqual(len(set(chars)), n, f"{sid} duplicates")
        self.assertEqual(scripts.load("arabic")["direction"], "rtl")
        self.assertEqual(scripts.load("latin")["direction"], "ltr")

    def test_new_script_copy_lines_exact(self):
        def texts(i):
            return [c["text"] for c in scripts.load(i)["copy_lines"]]

        self.assertIn("بسم الله الرحمن الرحيم", texts("arabic"))
        self.assertIn("अग्निमीळे पुरोहितं यज्ञस्य देवमृत्विजम्", texts("devanagari"))
        self.assertIn("いろはにほへと ちりぬるを", texts("hiragana"))
        self.assertIn("Arma virumque cano, Troiae qui primus ab oris", texts("latin"))
        self.assertIn("Gallia est omnis divisa in partes tres", texts("latin"))

    def test_latin_has_26_bicameral_letters_and_founding_copy_lines(self):
        d = scripts.load("latin")
        self.assertEqual(len(d["letters"]), 26)
        self.assertTrue(all(letter["upper"] and letter["lower"] for letter in d["letters"]))
        forms = [f for letter in d["letters"] for f in letter["practice"]]
        self.assertEqual(len(forms), 52)
        self.assertEqual(len(set(forms)), 52, "latin duplicate practice forms")
        self.assertEqual(d["direction"], "ltr")

    def test_old_english_has_insular_letters_and_copy_lines(self):
        d = scripts.load("old-english")
        self.assertEqual(d["direction"], "ltr")
        self.assertEqual(len(d["letters"]), 25)
        lowers = {letter["lower"] for letter in d["letters"]}
        self.assertTrue({"æ", "ð", "þ", "ƿ", "ᵹ"} <= lowers)
        forms = [f for letter in d["letters"] for f in letter["practice"]]
        self.assertEqual(len(forms), len(set(forms)), "old-english duplicate forms")
        texts = [c["text"] for c in d["copy_lines"]]
        self.assertIn("Nu sculon herigean heofonrices ƿeard", texts)
        for item in d["copy_lines"]:
            self.assertTrue(item["source"] and item["gloss"])
        html = sheets.letter_sheet(d)
        for ch in "æðþƿ":
            self.assertIn(ch, html)
        self.assertIn("Hƿæt", sheets.copy_sheet(d))

    def test_persian_adds_four_letters_and_persian_forms(self):
        d = scripts.load("persian")
        self.assertEqual(d["direction"], "rtl")
        self.assertEqual(len(d["letters"]), 32)
        lowers = [letter["lower"] for letter in d["letters"]]
        self.assertEqual(len(lowers), len(set(lowers)))
        self.assertTrue({"پ", "چ", "ژ", "گ", "ک", "ی"} <= set(lowers))
        # Persian kaf and ye are distinct codepoints from the Arabic ك and ي.
        self.assertFalse({"ك", "ي"} & set(lowers))
        arabic = {letter["lower"] for letter in scripts.load("arabic")["letters"]}
        self.assertEqual(len(set(lowers) - arabic), 6)
        for item in d["copy_lines"]:
            self.assertTrue(item["source"] and item["text"] and item["gloss"])
        self.assertIn("به نام خداوند جان و خرد", [c["text"] for c in d["copy_lines"]])
        self.assertIn("پ", sheets.letter_sheet(d))
        self.assertIn("بشنو", sheets.copy_sheet(d))

    def test_arabic_names_distinct(self):
        names = [letter["name"] for letter in scripts.load("arabic")["letters"]]
        self.assertEqual(len(set(names)), 28)

    def test_unknown_script(self):
        with self.assertRaises(KeyError):
            scripts.load("nope")

    def test_cli_writes_files(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(cli.main(["sheets", "all", "--out", d]), 0)
            names = sorted(p.name for p in Path(d).iterdir())
            self.assertEqual(
                names,
                sorted(
                    f"{i}-{k}.html"
                    for i in [
                        "arabic",
                        "devanagari",
                        "greek",
                        "hebrew",
                        "hiragana",
                        "latin",
                        "old-english",
                        "persian",
                    ]
                    for k in ("copy", "letters")
                ),
            )


if __name__ == "__main__":
    unittest.main()
