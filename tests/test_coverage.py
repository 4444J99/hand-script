"""Per-script coverage (`coverage.py`) and the generated list in docs/COVERAGE.md."""

import unittest
from pathlib import Path
from unittest.mock import patch

from hand_script import coverage, scripts

DOC = Path(__file__).resolve().parents[1] / "docs" / "COVERAGE.md"


class CoverageTests(unittest.TestCase):
    def test_doc_matches_the_data(self):
        text = DOC.read_text(encoding="utf-8")
        start, end = text.index(coverage.START), text.index(coverage.END) + len(coverage.END)
        self.assertEqual(text[start:end], coverage.render_block())

    def test_every_incomplete_script_is_named_in_left_open(self):
        text = DOC.read_text(encoding="utf-8")
        block = text[text.index(coverage.START) : text.index(coverage.END)]
        tail = text[text.index("## Left open, and why") :]
        for line in block.splitlines():
            if not line.startswith("- **") or line.endswith(": complete"):
                continue
            sid = line[4 : line.index("**", 4)]
            with self.subTest(script=sid):
                self.assertIn(f"  - {sid.capitalize()} (issue #", tail)

    def test_one_line_per_script(self):
        lines = coverage.lines()
        self.assertEqual(len(lines), len(scripts.available()) + len(coverage.unfiled_systems()))
        for sid in scripts.available():
            self.assertEqual(sum(1 for x in lines if x.startswith(f"- **{sid}**:")), 1, sid)

    def test_gaps_name_only_known_categories(self):
        for sid in scripts.available():
            with self.subTest(file=sid):
                self.assertLessEqual(set(coverage.gaps(sid)), set(coverage.CATEGORIES))

    def test_filled_gaps_stay_filled(self):
        # Formation notes, glosses, numerals and packet drills are complete for every file.
        for sid in scripts.available():
            g = coverage.gaps(sid)
            with self.subTest(file=sid):
                for cat in ("formation notes", "gloss", "numerals", "weekly-packet entry"):
                    self.assertNotIn(cat, g)
        for sid in ("greek", "hebrew", "latin", "old-english"):
            self.assertNotIn("founding passage", coverage.gaps(sid), sid)
        # Every letter of the scripts with a cited stroke order is drawn (issue #87).
        for sid in ("hiragana", "katakana", "hangul"):
            self.assertNotIn("stroke diagram", coverage.gaps(sid), sid)
        # Every Hanzi is drawn in the PRC standard order (issue #94).
        self.assertNotIn("stroke diagram", coverage.gaps("hanzi"))
        # ... and of the right-to-left scripts (issue #92).
        for sid in ("hebrew", "arabic", "persian", "syriac"):
            self.assertNotIn("stroke diagram", coverage.gaps(sid), sid)
        # Armenian, Georgian and Ethiopic are complete (issue #109).
        for sid in ("armenian", "georgian", "ethiopic"):
            self.assertEqual(coverage.gaps(sid), {}, sid)

    def test_non_stroke_gaps_closed_by_issue_96(self):
        # Old English joining, the Masnavi edition and the Tifinagh file: only stroke
        # diagrams are left for these three.
        for sid in ("old-english", "persian", "tifinagh"):
            self.assertLessEqual(set(coverage.gaps(sid)), {"stroke diagram"}, sid)
        masnavi = next(
            c for c in scripts.load("persian")["copy_lines"] if c["source"].startswith("Masnavi")
        )
        self.assertIn("Nicholson", masnavi["edition"])
        self.assertIn("tifinagh", scripts.available())

    def test_unfiled_systems(self):
        self.assertEqual(coverage.unfiled_systems(), [])

    def test_unfiled_system_keeps_catalog_joining_coverage(self):
        entry = {"id": "unfiled", "joining": {"kind": "separate"}}
        with (
            patch.object(coverage, "_catalog", return_value=[entry]),
            patch.object(coverage.alphabet_data, "available", return_value=[]),
        ):
            self.assertEqual(coverage.unfiled_systems(), ["unfiled"])
            line = coverage.lines()[0]

        self.assertIn("missing formation notes", line)
        self.assertNotIn("joining data", line)

    def test_unfiled_system_reports_joining_when_catalog_omits_it(self):
        entry = {"id": "unfiled"}
        with (
            patch.object(coverage, "_catalog", return_value=[entry]),
            patch.object(coverage.alphabet_data, "available", return_value=[]),
        ):
            line = coverage.lines()[0]

        self.assertIn("joining data", line)


if __name__ == "__main__":
    unittest.main()
