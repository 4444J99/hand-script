import tempfile
import unittest
from datetime import date
from html import escape
from pathlib import Path

from hand_script import cli, log, packet, scripts


class PacketTests(unittest.TestCase):
    def test_levels_graded_by_minutes(self):
        self.assertEqual([packet.level_for(m) for m in (0, 59, 60, 179, 180)], [1, 1, 2, 2, 3])

    def test_week_has_seven_days_and_review_covers_week(self):
        g = scripts.load("greek")
        days = packet.week_letters(g, 0)
        self.assertEqual(len(days), 7)
        self.assertEqual(len(days[6]), 24)
        self.assertEqual(days[0][0]["name"], "alpha")

    def test_weeks_advance_and_wrap(self):
        g = scripts.load("greek")
        n = len(packet.forms(g))
        step = 24  # 6 days x 4 forms per week
        wk = next(w for w in range(1, n + 1) if (w * step) % n == 0)
        self.assertEqual(packet.week_letters(g, wk)[0][0], packet.week_letters(g, 0)[0][0])
        h = scripts.load("hebrew")
        self.assertNotEqual(packet.week_letters(h, 0)[0][0], packet.week_letters(h, 1)[0][0])

    def test_packet_content_and_level(self):
        g = scripts.load("greek")
        today = date(2026, 11, 18)
        e = [log.make_entry(date(2026, 11, 17), "greek", 200, 10)]
        html = packet.packet(g, e, today)
        self.assertIn("week of 2026-11-16", html)
        self.assertIn("Level 3", html)
        self.assertEqual(html.count('class="day"'), 7)
        self.assertIn("200 min logged", html)
        self.assertEqual(html.count("Check against:"), 7)
        low = packet.packet(g, [], today)
        self.assertIn("Level 1", low)
        self.assertNotIn("Check against:", low)

    def test_answer_key_and_translate_line_for_every_script(self):
        today = date(2026, 11, 18)
        for sid in scripts.available():
            d = scripts.load(sid)
            html = packet.packet(d, [], today)
            self.assertEqual(html.count("Answer key"), 1, sid)
            self.assertEqual(html.count("Translate:"), 7, sid)
            key = html.split("Answer key", 1)[1]
            for c in d["copy_lines"][:7]:
                self.assertIn(escape(c["gloss"]), key, sid)
            days = packet.week_letters(d, 0)
            self.assertIn(escape(days[0][0]["form"]), key, sid)
        eth = scripts.load("ethiopic")
        week = packet.week_letters(eth, 0)
        # Each fidel row contributes its seven vowel orders as separate drill forms.
        self.assertEqual([f["form"] for f in week[0]], list("ሀሁሂሃ"))
        self.assertEqual(week[0][1]["sound"], "hu (2nd order)")
        self.assertEqual(len(packet.forms(scripts.load("hanzi"))), 100)
        cyr = packet.packet(scripts.load("cyrillic"), [], today)
        self.assertIn('class="words"', cyr.split("Answer key", 1)[1])

    def test_rtl_packet(self):
        html = packet.packet(scripts.load("arabic"), [], date(2026, 11, 16))
        self.assertIn("cells rtl", html)

    def test_cli_writes_all(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(
                cli.main(
                    [
                        "packet",
                        "all",
                        "--out",
                        d,
                        "--file",
                        f"{d}/none.jsonl",
                        "--date",
                        "2026-11-18",
                    ]
                ),
                0,
            )
            names = sorted(p.name for p in Path(d).iterdir() if p.suffix == ".html")
            self.assertEqual(len(names), len(scripts.available()))
            self.assertIn("greek-week-2026-11-16.html", names)
            self.assertIn("latin-week-2026-11-16.html", names)
            self.assertIn("old-english-week-2026-11-16.html", names)
            for sid in (
                "cyrillic",
                "katakana",
                "kangxi-radicals",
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
            ):
                self.assertIn(f"{sid}-week-2026-11-16.html", names)


if __name__ == "__main__":
    unittest.main()
