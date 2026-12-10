import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from html import escape
from pathlib import Path

from hand_script import cli, scripts, translate


class TranslateTests(unittest.TestCase):
    def test_first_letter_hint_keeps_first_letters_and_punctuation(self):
        self.assertEqual(translate.first_letter_hint("wrath (accusative)"), "w____ (a_________)")
        self.assertEqual(translate.first_letter_hint("in (the) name (of)"), "i_ (t__) n___ (o_)")
        self.assertEqual(translate.first_letter_hint("Peleus' son"), "P_____' s__")

    def test_vocabulary_is_sorted_and_deduplicated(self):
        words = [{"w": "a", "g": "the"}, {"w": "b", "g": "God"}, {"w": "c", "g": "The"}]
        self.assertEqual(translate.vocabulary(words), ["God", "the"])

    def test_every_script_with_glossed_lines_renders_all_three_stages(self):
        for sid in scripts.available():
            data = scripts.load(sid)
            lines = translate.glossed_lines(data)
            if not lines:
                continue
            html = translate.translate_sheet(data)
            self.assertEqual(html.count('<section class="tl">'), 3 * len(lines), sid)
            for stage in translate.STAGE_TITLES.values():
                self.assertEqual(html.count(escape(stage)), len(lines), sid)
            for line in lines:
                self.assertIn(escape(line["text"]), html, sid)
                self.assertIn(escape(line["gloss"]), html, sid)
                for w in line["words"]:
                    self.assertIn(escape(w["g"]), html, sid)
                    self.assertIn(escape(translate.first_letter_hint(w["g"])), html, sid)

    def test_every_alphabet_file_has_a_glossed_passage(self):
        for sid in scripts.available():
            if scripts.load(sid).get("copy_lines"):
                self.assertTrue(translate.glossed_lines(scripts.load(sid)), sid)

    def test_stage_one_hides_the_gloss_and_stage_three_cites_sources(self):
        greek = scripts.load("greek")
        line = translate.glossed_lines(greek)[0]
        html = translate.translate_sheet(greek, passage=1)
        stage1, stage2, stage3 = html.split('<section class="tl">')[1:]
        for w in line["words"]:
            self.assertNotIn(escape(w["g"]), stage1)
        self.assertNotIn(escape(line["translit"]), stage1)
        self.assertIn('class="g blank"', stage1)
        self.assertIn("Vocabulary", stage2)
        self.assertIn(escape(line["translit"]), stage2)
        self.assertIn(escape(greek["translit_system"]), stage3)
        self.assertIn(escape(line["edition"]), stage3)
        bare = {
            **greek,
            "copy_lines": [
                {k: v for k, v in c.items() if k != "edition"} for c in greek["copy_lines"]
            ],
        }
        self.assertIn(translate.NO_EDITION, translate.translate_sheet(bare, passage=1))
        arabic = scripts.load("arabic")
        a_html = translate.translate_sheet(arabic, passage=1)
        self.assertIn(escape(translate.glossed_lines(arabic)[0]["edition"]), a_html)
        self.assertIn('class="il" dir="rtl"', a_html)

    def test_passage_selection_and_errors(self):
        greek = scripts.load("greek")
        n = len(translate.glossed_lines(greek))
        one = translate.translate_sheet(greek, passage=n)
        self.assertEqual(one.count('<section class="tl">'), 3)
        self.assertIn(f"Passage {n} of {n}", one)
        for bad in (0, n + 1):
            with self.assertRaises(ValueError):
                translate.translate_sheet(greek, passage=bad)
        with self.assertRaises(ValueError):
            translate.translate_sheet({**greek, "copy_lines": []})

    def test_output_is_deterministic(self):
        hebrew = scripts.load("hebrew")
        self.assertEqual(translate.translate_sheet(hebrew), translate.translate_sheet(hebrew))

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "t.html"
            with redirect_stdout(io.StringIO()):
                self.assertEqual(
                    cli.main(["translate", "greek", "--passage", "2", "-o", str(out)]), 0
                )
            self.assertEqual(
                out.read_text(encoding="utf-8"),
                translate.translate_sheet(scripts.load("greek"), passage=2),
            )
        buf = io.StringIO()
        with redirect_stderr(buf):
            self.assertEqual(cli.main(["translate", "greek", "--passage", "99"]), 2)
            self.assertEqual(cli.main(["translate", "no-such-script"]), 2)
        self.assertIn("--passage must be between 1 and", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
