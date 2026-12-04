import io
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date, timedelta
from pathlib import Path

from hand_script import cli, daily, scripts


class DailyTests(unittest.TestCase):
    def test_every_copy_line_has_a_transliteration(self):
        for sid in scripts.available():
            for c in scripts.load(sid).get("copy_lines", []):
                self.assertTrue(c.get("translit"), f"{sid}: {c['source']}")

    def test_rotation_covers_every_script_with_data(self):
        rot = daily.rotation()
        ids = [s["id"] for s in rot]
        expected = [s for s in scripts.available() if scripts.load(s).get("copy_lines")]
        self.assertEqual(ids, expected)
        start = date(2026, 12, 1)
        seen = {daily.pick(start + timedelta(days=i), rot)["script"]["id"] for i in range(len(rot))}
        self.assertEqual(seen, set(ids))

    def test_pool_merges_network_passages_without_duplicates(self):
        greek = daily.passages(scripts.load("greek"))
        texts = [p["text"].casefold() for p in greek]
        self.assertEqual(len(texts), len(set(texts)))
        latin = daily.passages(scripts.load("latin"))
        self.assertIn("Ovid, Metamorphoses 1.1-2", [p["source"] for p in latin])
        self.assertTrue(all(p["translit"] and p["gloss"] for p in greek + latin))
        plain = next(p for p in greek if p["source"] == "Iliad 1.1 (plain)")
        self.assertIn("Achilles", plain["gloss"])

<<<<<<< HEAD
    def test_long_models_are_scaled_and_plain_greek_has_a_translation(self):
        rot = daily.rotation()
        long_day = next(
            date(2026, 1, 1) + timedelta(days=i)
            for i in range(400)
            if len(daily.pick(date(2026, 1, 1) + timedelta(days=i), rot)["passage"]["text"]) > 60
        )
        html = daily.day_section(long_day, rot)
        self.assertRegex(html, r'class="line model dark"[^>]*font-size:(?:1\d|20)\.\dpt')
        greek = scripts.load("greek")
        plain = next(c for c in greek["copy_lines"] if c["source"] == "Iliad 1.1 (plain)")
        self.assertIn("wrath", plain["gloss"].lower())

    def test_full_width_models_are_scaled_by_display_width(self):
        rot = daily.rotation()
        for day in (date(2026, 3, 9), date(2026, 4, 6), date(2026, 5, 4)):
            html = daily.day_section(day, rot)
            self.assertRegex(html, r'class="line model dark"[^>]*font-size:(?:1\d|2[0-5])\.\dpt')

||||||| e4eb9e1
=======
    def test_long_models_are_scaled_and_plain_greek_has_a_translation(self):
        rot = daily.rotation()
        long_day = next(
            date(2026, 1, 1) + timedelta(days=i)
            for i in range(400)
            if len(daily.pick(date(2026, 1, 1) + timedelta(days=i), rot)["passage"]["text"]) > 60
        )
        html = daily.day_section(long_day, rot)
        self.assertRegex(html, r'class="line model dark"[^>]*font-size:(?:1\d|20)\.\dpt')
        greek = scripts.load("greek")
        plain = next(c for c in greek["copy_lines"] if c["source"] == "Iliad 1.1 (plain)")
        self.assertIn("wrath", plain["gloss"].lower())

    def test_full_width_hangul_models_fit_the_printable_line(self):
        rot = daily.rotation()
        for day in (date(2026, 3, 9), date(2026, 4, 6), date(2026, 5, 4)):
            picked = daily.pick(day, rot)
            self.assertEqual(picked["script"]["id"], "hangul")
            style = daily._line_style({**picked["script"], "_text": picked["passage"]["text"]})
            size = float(style.split("font-size:", 1)[1].split("pt", 1)[0])
            # Hangul syllables are full-em in the registered Noto Serif KR.
            units = sum(not ch.isspace() for ch in picked["passage"]["text"])
            self.assertLessEqual(size * units, daily.MODEL_WIDTH_PT * 0.95 + 0.1)

    def test_georgian_and_armenian_models_fit_registered_font_measurements(self):
        # Advances measured in em from the first available registered font stack:
        # Noto Serif Georgian for Georgian and DejaVu Serif for Armenian.  These
        # are independent of _line_style's character-count estimate.
        cases = (
            (date(2026, 1, 10), 26.46),
            (date(2026, 2, 7), 25.92),
            (date(2026, 2, 27), 33.37),
        )
        for day, measured_advance_em in cases:
            picked = daily.pick(day)
            style = daily._line_style({**picked["script"], "_text": picked["passage"]["text"]})
            size = float(style.split("font-size:", 1)[1].split("pt", 1)[0])
            self.assertLessEqual(
                size * measured_advance_em,
                daily.MODEL_WIDTH_PT * 0.95,
                f"{day}: {picked['script']['id']}",
            )

>>>>>>> origin/main
    def test_passage_advances_each_time_the_script_returns(self):
        rot = daily.rotation()
        d = date(2026, 12, 1)
        first = daily.pick(d, rot)
        again = daily.pick(d + timedelta(days=len(rot)), rot)
        self.assertEqual(first["script"]["id"], again["script"]["id"])
        pool = daily.passages(first["script"])
        if len(pool) > 1:
            self.assertNotEqual(first["passage"], again["passage"])

    def test_deterministic_from_date(self):
        d = date(2027, 3, 14)
        self.assertEqual(daily.daily(d), daily.daily(d))
        self.assertNotEqual(daily.daily(d), daily.daily(d + timedelta(days=1)))

    def test_three_recall_prompts_from_earlier_days(self):
        d = date(2026, 12, 1)
        prompts = daily.recall_prompts(d)
        self.assertEqual(len(prompts), 3)
        for r, back in zip(prompts, daily.RECALL_OFFSETS, strict=True):
            self.assertEqual(r["from"], d - timedelta(days=back))
            earlier = daily.pick(r["from"])["passage"]
            self.assertIn(r["answer"], (earlier["text"], earlier["gloss"]))
            self.assertIn(r["cue"], (earlier["text"], earlier["gloss"], earlier["translit"]))
            self.assertNotEqual(r["cue"], r["answer"])

    def test_page_has_lines_answer_side_and_escapes(self):
        d = date(2026, 12, 1)
        today = daily.pick(d)
        html = daily.daily(d)
        self.assertEqual(html.count('class="daily"'), 1)
        self.assertIn("Answer side", html)
        self.assertIn("fold under", html)
        self.assertEqual(html.count('class="recall"'), 3)
        self.assertGreaterEqual(html.count('<div class="line"></div>'), daily.COPY_LINES)
        p = today["passage"]
        answer = html.split('class="fold"')[1]
        front = html.split('class="fold"')[0]
        self.assertIn(daily.escape(p["translit"]), answer)
        self.assertIn(daily.escape(p["gloss"]), answer)
        self.assertNotIn(daily.escape(p["translit"]), front)
        self.assertIn(daily.escape(p["text"]), front)
        self.assertNotIn("<script", html)
        self.assertIn(".daily .line.model{white-space:normal;overflow:visible", html)
        self.assertIn("background:repeating-linear-gradient", html)
        self.assertIn("transparent 1.25em", html)

    def test_rtl_day_sets_direction(self):
        rot = daily.rotation()
        d = date(2026, 12, 1)
        rtl = next(
            d + timedelta(days=i)
            for i in range(len(rot))
            if daily.pick(d + timedelta(days=i), rot)["script"]["direction"] == "rtl"
        )
        self.assertIn("direction:rtl", daily.day_section(rtl, rot))

    def test_week_is_seven_pages(self):
        html = daily.daily(date(2026, 12, 1), days=7)
        self.assertEqual(html.count('class="daily"'), 7)
        self.assertIn("2026-12-01 to 2026-12-07", html)
        with self.assertRaises(ValueError):
            daily.daily(date(2026, 12, 1), days=0)

    def test_cli_writes_file_and_rejects_bad_days(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "week.html"
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli.main(["daily", "--date", "2026-12-01", "--days", "7", "-o", str(out)])
            self.assertEqual(rc, 0)
            self.assertEqual(out.read_text(encoding="utf-8").count('class="daily"'), 7)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(["daily", "--days", "0"]), 2)
                self.assertEqual(cli.main(["daily", "--date", "not-a-date"]), 2)


if __name__ == "__main__":
    unittest.main()
