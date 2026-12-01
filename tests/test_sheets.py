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

    def test_cyrillic_russian_letters_and_church_slavonic_supplement(self):
        d = scripts.load("cyrillic")
        self.assertEqual(d["direction"], "ltr")
        self.assertEqual(len(d["letters"]), 33)
        self.assertEqual(
            "".join(letter["lower"] for letter in d["letters"]),
            "абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
        )
        self.assertTrue(all(letter["upper"] == letter["lower"].upper() for letter in d["letters"]))
        slavonic = {letter["lower"] for letter in d["supplement"]["letters"]}
        self.assertTrue({"ѣ", "і", "ѳ", "ѵ"} <= slavonic)
        self.assertFalse(slavonic & {letter["lower"] for letter in d["letters"]})
        texts = [c["text"] for c in d["copy_lines"]]
        self.assertIn("В начале было Слово, и Слово было у Бога, и Слово было Бог.", texts)
        self.assertIn("Въ началѣ бѣ Слово, и Слово бѣ къ Богу, и Богъ бѣ Слово.", texts)
        html = sheets.letter_sheet(d)
        self.assertIn("Church Slavonic letters", html)
        self.assertEqual(html.count('class="row"'), 2 * (33 + len(slavonic)))
        self.assertIn("началѣ", sheets.copy_sheet(d))

    def test_katakana_parallels_hiragana(self):
        k, h = scripts.load("katakana"), scripts.load("hiragana")
        self.assertEqual(len(k["letters"]), 46)
        self.assertEqual(
            [letter["name"] for letter in k["letters"]], [letter["name"] for letter in h["letters"]]
        )
        for kl, hl in zip(k["letters"], h["letters"], strict=True):
            # Katakana sits exactly 0x60 above hiragana in Unicode.
            self.assertEqual(ord(kl["lower"]) - ord(hl["lower"]), 0x60, kl["name"])
        self.assertIn("イロハニホヘト チリヌルヲ", [c["text"] for c in k["copy_lines"]])
        self.assertIn("ヰ", sheets.letter_sheet(k))

    def test_hiragana_full_iroha(self):
        h = scripts.load("hiragana")
        poem = "".join(c["text"] for c in h["copy_lines"]).replace(" ", "")
        self.assertEqual(len(poem), 47)
        self.assertEqual(len(set(poem)), 47, "the Iroha uses every kana exactly once")
        basic = {letter["lower"] for letter in h["letters"]} - {"ん"}
        archaic = {letter["lower"] for letter in h["supplement"]["letters"]}
        self.assertEqual(set(poem), basic | archaic)

    def test_kangxi_radicals_214_with_meaning_and_strokes(self):
        d = scripts.load("kangxi-radicals")
        rads = d["letters"]
        self.assertEqual(len(rads), 214)
        self.assertEqual([r["number"] for r in rads], list(range(1, 215)))
        self.assertEqual(len({r["lower"] for r in rads}), 214)
        strokes = [r["strokes"] for r in rads]
        self.assertEqual(strokes, sorted(strokes))
        self.assertEqual((strokes[0], strokes[-1]), (1, 17))
        by_n = {r["number"]: r for r in rads}
        for n, ch, meaning, k in [
            (1, "一", "one", 1),
            (9, "人", "man", 2),
            (30, "口", "mouth", 3),
            (61, "心", "heart", 4),
            (85, "水", "water", 4),
            (96, "玉", "jade", 5),
            (120, "糸", "silk", 6),
            (149, "言", "speech", 7),
            (167, "金", "gold", 8),
            (184, "食", "eat", 9),
            (196, "鳥", "bird", 11),
            (212, "龍", "dragon", 16),
            (214, "龠", "flute", 17),
        ]:
            self.assertEqual(
                (by_n[n]["lower"], by_n[n]["meaning"], by_n[n]["strokes"]), (ch, meaning, k)
            )
        self.assertEqual(by_n[85]["variants"], ["氵"])
        side = {r["lower"]: r["sound"] for r in d["supplement"]["letters"]}
        self.assertEqual(side["氵"], "side form of 水")
        self.assertEqual(side["阝"], "side form of 邑 / 阜")
        self.assertTrue(all(r["meaning"] for r in rads))

    def test_founding_texts_have_word_glosses_and_editions(self):
        for sid in ("cyrillic", "katakana", "hiragana", "kangxi-radicals", "arabic", "devanagari"):
            for c in scripts.load(sid)["copy_lines"]:
                self.assertTrue(c["source"] and c["text"] and c["gloss"] and c["edition"], sid)
                pos = 0
                for w in c["words"]:
                    self.assertTrue(w["g"], (sid, w))
                    i = c["text"].find(w["w"], pos)
                    self.assertGreaterEqual(i, 0, f"{sid}: {w['w']!r} not in order")
                    pos = i + len(w["w"])
        ar = [c["text"] for c in scripts.load("arabic")["copy_lines"]]
        self.assertIn("مالك يوم الدين", ar)
        self.assertEqual(len(ar), 8)
        dv = [c["text"] for c in scripts.load("devanagari")["copy_lines"]]
        self.assertIn("होतारं रत्नधातमम्", dv)
        self.assertIn("धर्मक्षेत्रे कुरुक्षेत्रे समवेता युयुत्सवः", dv)
        html = sheets.copy_sheet(scripts.load("arabic"))
        self.assertIn('class="words"', html)
        self.assertIn("Cairo 1924", html)

    def test_every_script_has_glossed_copy_lines(self):
        for sid in scripts.available():
            d = scripts.load(sid)
            self.assertTrue(d["copy_lines"], sid)
            for c in d["copy_lines"]:
                self.assertTrue(c["source"] and c["text"] and c["gloss"], sid)

    def test_committed_sheets_match_generator(self):
        root = Path(__file__).resolve().parents[1] / "sheets"
        for sid in scripts.available():
            data = scripts.load(sid)
            for kind, fn in sheets.sheet_kinds(data):
                path = root / f"{sid}-{kind}.html"
                self.assertTrue(path.is_file(), f"missing {path.name}; run hand-script sheets all")
                self.assertEqual(path.read_text(encoding="utf-8"), fn(data), path.name)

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
                    [
                        f"{i}-{k}.html"
                        for i in [
                            "arabic",
                            "devanagari",
                            "greek",
                            "hebrew",
                            "hiragana",
                            "cyrillic",
                            "kangxi-radicals",
                            "katakana",
                            "latin",
                            "old-english",
                            "persian",
                        ]
                        for k in ("copy", "letters")
                    ]
                    + [f"{i}-forms.html" for i in ("arabic", "devanagari", "hebrew")]
                ),
            )


if __name__ == "__main__":
    unittest.main()
