import tempfile
import unicodedata
import unittest
from pathlib import Path

from hand_script import alphabet_schema as A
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

    def test_italian_has_its_letters_loan_letters_and_accented_vowels(self):
        d = scripts.load("italian")
        self.assertEqual((d["direction"], d["order"]), ("ltr", 3))
        self.assertEqual("".join(x["lower"] for x in d["letters"]), "abcdefghilmnopqrstuvz")
        loans, accents = d["supplement"]
        self.assertEqual("".join(x["lower"] for x in loans["letters"]), "jkwxy")
        self.assertEqual("".join(x["lower"] for x in accents["letters"]), "àèéìòù")
        self.assertEqual("".join(x["upper"] for x in accents["letters"]), "ÀÈÉÌÒÙ")
        names = {x["lower"]: x["name"] for _, x in A.letter_entries(d)}
        self.assertEqual((names["h"], names["q"], names["z"]), ("acca", "cu", "zeta"))
        self.assertIn("acuto", names["é"])
        self.assertIn("grave", names["è"])
        for x in accents["letters"]:
            self.assertIn("accent", x["formation"])
        self.assertIn("rising", accents["letters"][2]["formation"])  # é: the acute
        forms = [f for _, x in A.letter_entries(d) for f in x["practice"]]
        self.assertEqual(len(forms), 64)
        self.assertEqual(len(forms), len(set(forms)), "italian duplicate forms")
        texts = " ".join(c["text"] for c in d["copy_lines"])
        self.assertTrue({"à", "ù"} <= set(texts))
        for item in d["copy_lines"]:
            self.assertTrue(item["source"] and item["gloss"] and item["edition"])
        html = sheets.letter_sheet(d)
        for ch in "àèéìòùjkwxy":
            self.assertIn(ch, html)
        self.assertIn("città", sheets.copy_sheet(d))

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
        by_lower = {letter["lower"]: letter for letter in d["letters"]}
        for ch, pos in (("پ", "below"), ("چ", "below"), ("ژ", "above")):
            sound = by_lower[ch]["sound"]
            self.assertNotIn("+ 3 dots", sound)
            self.assertIn(f"three dots {pos} replacing the single dot", sound)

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
        side = {r["lower"]: r["sound"] for r in sheets.supplements(d)[0]["letters"]}
        self.assertEqual(side["氵"], "side form of 水")
        self.assertEqual(side["阝"], "side form of 邑 / 阜")
        self.assertTrue(all(r["meaning"] for r in rads))

    def test_hangul_jamo_blocks_and_preface(self):
        d = scripts.load("hangul")
        self.assertEqual(d["direction"], "ltr")
        self.assertEqual(
            "".join(x["lower"] for x in d["letters"]),
            "ㄱㄴㄷㄹㅁㅂㅅㅇㅈㅊㅋㅌㅍㅎㅏㅑㅓㅕㅗㅛㅜㅠㅡㅣ",
        )
        tense, blocks, old = sheets.supplements(d)
        self.assertEqual("".join(x["lower"] for x in old["letters"]), "ㆍㆎㆁㄼㅄ")
        self.assertEqual(
            "".join(x["lower"] for x in tense["letters"]), "ㄲㄸㅃㅆㅉㅐㅒㅔㅖㅘㅙㅚㅝㅞㅟㅢ"
        )
        # Every example block is exactly the Unicode composition of its jamo:
        # U+AC00 + (initial x 21 + vowel) x 28 + final.
        initials = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
        vowels = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
        finals = ["", *"ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ"]
        self.assertEqual(len(d["blocks"]), len(blocks["letters"]))
        for b in d["blocks"]:
            jamo = b["jamo"] + [""] * (3 - len(b["jamo"]))
            code = 0xAC00 + (initials.index(jamo[0]) * 21 + vowels.index(jamo[1])) * 28
            self.assertEqual(chr(code + finals.index(jamo[2])), b["block"], b)
            self.assertTrue(b["layout"])
        self.assertIn("닭", {b["block"] for b in d["blocks"]})
        texts = [c["text"] for c in d["copy_lines"]]
        self.assertIn("나라의 말이 중국과 달라 문자와 서로 통하지 아니하므로", texts)
        # The 1459 eonhae keeps arae-a (U+119E) as conjoining jamo.
        self.assertTrue(texts[0].startswith("나랏말\u110a\u119e미 듕귁에 달아"))
        self.assertIn("\u119e", texts[1])
        html = sheets.letter_sheet(d)
        self.assertIn("Syllable blocks", html)
        self.assertIn("Building syllable blocks", html)
        self.assertEqual(html.count('class="row"'), 24 + 16 + len(d["blocks"]) + 5)
        self.assertIn("U+AC00", html)

    def test_georgian_mkhedruli_33_in_unicode_order(self):
        d = scripts.load("georgian")
        lowers = [x["lower"] for x in d["letters"]]
        self.assertEqual(lowers, [chr(c) for c in range(0x10D0, 0x10F1)])
        self.assertTrue(all(not x["upper"] for x in d["letters"]), "Mkhedruli is unicameral")
        names = [x["name"].split()[0] for x in d["letters"]]
        self.assertEqual((names[0], names[9], names[-1]), ("ani", "k'ani", "hae"))
        old = {x["lower"] for x in d["supplement"]["letters"]}
        self.assertEqual(old, set("ჱჲჳჴჵ"))
        texts = [c["text"] for c in d["copy_lines"]]
        self.assertIn("რომელმან შექმნა სამყარო ძალითა მით ძლიერითა", texts)
        self.assertIn("1712", d["copy_lines"][0]["edition"])
        self.assertIn("ძლიერითა", sheets.copy_sheet(d))

    def test_armenian_38_bicameral_letters(self):
        d = scripts.load("armenian")
        letters = d["letters"]
        self.assertEqual(len(letters), 38)
        self.assertEqual([x["lower"] for x in letters], [chr(c) for c in range(0x0561, 0x0587)])
        for x in letters:
            self.assertEqual(x["upper"], x["lower"].upper())
            self.assertTrue(unicodedata.name(x["upper"]).startswith("ARMENIAN CAPITAL LETTER"))
            self.assertEqual(x["practice"], [x["upper"], x["lower"]])
        self.assertEqual(
            (letters[0]["name"], letters[-2]["name"], letters[-1]["name"]), ("ayb", "o", "fe")
        )
        supp = {x["lower"] for x in d["supplement"]["letters"]}
        self.assertEqual(supp, {"ու", "և"})
        texts = [c["text"] for c in d["copy_lines"]]
        self.assertIn("Ճանաչել զիմաստութիւն եւ զխրատ, իմանալ զբանս հանճարոյ", texts)
        self.assertIn("Ի սկզբանէ արար Աստուած զերկինս եւ զերկիր", texts)
        self.assertEqual(sheets.letter_sheet(d).count('class="row"'), 2 * 38 + 3)

    def test_ethiopic_seven_vowel_orders(self):
        d = scripts.load("ethiopic")
        rows = d["letters"]
        self.assertEqual(len(rows), 26)
        self.assertEqual("".join(r["lower"] for r in rows[:4]) + rows[-1]["lower"], "ሀለሐመፐ")
        suffixes = ["A", "U", "I", "AA", "EE", "E", "O"]
        for r in rows + d["supplement"]["letters"]:
            self.assertEqual(r["practice"], r["orders"])
            self.assertEqual(len(r["orders"]), 7)
            first = unicodedata.name(r["orders"][0]).removeprefix("ETHIOPIC SYLLABLE ")
            stem = first[:-1]  # e.g. "B" from "BA"; "" for the glottal row "A"
            for form, suffix in zip(r["orders"], suffixes, strict=True):
                self.assertEqual(ord(form) - ord(r["orders"][0]), suffixes.index(suffix))
                name = unicodedata.name(form)
                self.assertTrue(name.endswith(" " + stem + suffix), (r["name"], name))
            self.assertEqual(len(r["sound"].split()), 7)
            self.assertEqual([lab.split()[0] for lab in r["labels"]], r["sound"].split(), r["name"])
        self.assertEqual(len({r["lower"] for r in rows}), 26)
        self.assertEqual(len(d["supplement"]["letters"]), 8)
        texts = [c["text"] for c in d["copy_lines"]]
        self.assertIn("በቀዳሚ ገብረ እግዚአብሔር ሰማየ ወምድረ", texts)
        html = sheets.letter_sheet(d)
        self.assertEqual(html.count('class="row"'), 7 * (26 + 8))
        self.assertIn("The seven vowel orders", html)
        self.assertIn("አ ቡ ጊ ዳ", html)
        self.assertIn("bu (2nd order)", html)

    def test_hanzi_first_100_link_to_kangxi_radicals(self):
        d = scripts.load("hanzi")
        hz = d["letters"]
        self.assertEqual(len(hz), 100)
        self.assertEqual([h["rank"] for h in hz], list(range(1, 101)))
        self.assertEqual(len({h["lower"] for h in hz}), 100)
        self.assertEqual("".join(h["lower"] for h in hz[:10]), "的一是不了在人有我他")
        radicals = {r["number"]: r for r in scripts.load("kangxi-radicals")["letters"]}
        for h in hz:
            rad = h["radical"]
            self.assertIn(rad["number"], radicals, h["lower"])
            self.assertEqual(rad["kangxi"], radicals[rad["number"]]["lower"], h["lower"])
            self.assertEqual(rad["meaning"], radicals[rad["number"]]["meaning"])
            if not rad["simplified"]:
                self.assertEqual(rad["form"], rad["kangxi"])
            # The stroke-order parts add up to the Unihan total stroke count, and
            # a single-stroke part is a CJK Strokes block character.
            self.assertEqual(sum(p["strokes"] for p in h["parts"]), h["strokes"], h["lower"])
            for p in h["parts"]:
                if p.get("stroke") and p["part"] != "(bent stroke)":
                    self.assertTrue(unicodedata.name(p["part"]).startswith("CJK STROKE"))
            self.assertTrue(h["reading"] and h["gloss"] and h["stroke_order"])
        by = {h["lower"]: h for h in hz}
        for ch, strokes, rad in [
            ("的", 8, 106),
            ("一", 1, 1),
            ("国", 8, 31),
            ("说", 9, 149),
            ("道", 12, 162),
            ("想", 13, 61),
            ("实", 8, 40),
        ]:
            self.assertEqual((by[ch]["strokes"], by[ch]["radical"]["number"]), (strokes, rad))
        self.assertTrue(by["说"]["radical"]["simplified"])
        self.assertEqual(by["说"]["radical"]["form"], "讠")
        self.assertIn("辶(3)", by["这"]["stroke_order"])
        self.assertIn("学而时习之 不亦说乎", [c["text"] for c in d["copy_lines"]])
        html = sheets.letter_sheet(d)
        extra = sheets.supplements(d)[0]["letters"]
        self.assertEqual("".join(x["lower"] for x in extra), "乎习亦知名常非")
        self.assertEqual(html.count('class="row"'), 100 + len(extra))
        self.assertEqual(html.count("<li>"), 100)

    def test_new_scripts_cite_editions_and_gloss_word_for_word(self):
        for sid in ("hangul", "georgian", "armenian", "ethiopic", "hanzi"):
            d = scripts.load(sid)
            self.assertIn(sid, scripts.available())
            self.assertGreaterEqual(len(d["copy_lines"]), 2, sid)
            self.assertTrue(d["notes"]["items"], sid)
            for c in d["copy_lines"]:
                self.assertTrue(c["edition"] and c["translit"] and c["words"], (sid, c))

    def test_founding_texts_have_word_glosses_and_editions(self):
        for sid in (
            "cyrillic",
            "katakana",
            "hiragana",
            "kangxi-radicals",
            "arabic",
            "devanagari",
            "hangul",
            "georgian",
            "armenian",
            "ethiopic",
            "hanzi",
        ):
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
                            "italian",
                            "old-english",
                            "persian",
                            "hangul",
                            "georgian",
                            "armenian",
                            "ethiopic",
                            "hanzi",
                            "bengali",
                            "tamil",
                            "thai",
                            "tibetan",
                            "cherokee",
                            "phoenician",
                            "elder-futhark",
                            "ogham",
                            "coptic",
                            "syriac",
                            "tifinagh",
                        ]
                        for k in ("copy", "letters", "conventions", "key")
                    ]
                    + [
                        f"{i}-forms.html"
                        for i in (
                            "arabic",
                            "devanagari",
                            "hebrew",
                            "bengali",
                            "tamil",
                            "thai",
                            "tibetan",
                        )
                    ]
                    + [
                        f"{i}-joining.html"
                        for i in (
                            "arabic",
                            "persian",
                            "syriac",
                            "devanagari",
                            "latin",
                            "italian",
                            "cyrillic",
                            "old-english",
                        )
                    ]
                    + [
                        f"{i}-marks.html"
                        for i in (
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
                    ]
                    + ["phoenician-family-tree.html"]
                ),
            )


if __name__ == "__main__":
    unittest.main()
