"""Tests for `hand-script log streak` and the practice card on `hand-script report`.

Covers an empty log, one day, a gap, a run across a month boundary, a run across
a DST boundary, duplicate same-day entries, the `--json` schema, and
byte-determinism of the card.
"""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path

from hand_script import cli, log, report

D = date


def e(day, script="greek", minutes=10):
    return log.make_entry(day, script, minutes)


def write_log(entries, path):
    with path.open("w", encoding="utf-8") as fh:
        for entry in entries:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return path


def run(args):
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        code = cli.main(args)
    return code, buffer.getvalue()


class StreakTests(unittest.TestCase):
    def test_empty_log(self):
        figures = log.streak_report([], D(2026, 11, 15))
        self.assertEqual(
            figures,
            {
                "current_streak": 0,
                "longest_streak": 0,
                "practised_last_7": 0,
                "practised_last_28": 0,
                "last_entry": None,
                "days_since_last_entry": None,
            },
        )
        self.assertEqual(
            log.format_streak(figures, D(2026, 11, 15)),
            "streak: current 0, longest 0\n"
            "practised 0 of the last 7 days, 0 of the last 28\n"
            "no entries yet",
        )
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "does-not-exist.jsonl"
            code, out = run(["log", "streak", "--log", str(missing)])
            self.assertEqual(code, 0)
            self.assertIn("streak: current 0, longest 0", out)
            code, out = run(["log", "streak", "--log", str(missing), "--json"])
            self.assertEqual(code, 0)
            data = json.loads(out)
            self.assertEqual(data["schema"], 1)
            self.assertEqual(data["as_of"], D.today().isoformat())
            self.assertEqual(data["current_streak"], 0)
            self.assertIsNone(data["last_entry"])

    def test_one_day(self):
        entries = [e(D(2026, 11, 15))]
        figures = log.streak_report(entries, D(2026, 11, 15))
        self.assertEqual((figures["current_streak"], figures["longest_streak"]), (1, 1))
        self.assertEqual((figures["practised_last_7"], figures["practised_last_28"]), (1, 1))
        self.assertEqual(figures["last_entry"], "2026-11-15")
        self.assertEqual(figures["days_since_last_entry"], 0)

    def test_gap_breaks_current_streak(self):
        entries = [e(D(2026, 11, d)) for d in (10, 11, 12)]
        figures = log.streak_report(entries, D(2026, 11, 15))
        self.assertEqual((figures["current_streak"], figures["longest_streak"]), (0, 3))
        self.assertEqual(figures["practised_last_7"], 3)
        self.assertEqual(figures["days_since_last_entry"], 3)

    def test_run_across_month_boundary(self):
        entries = [e(D(2026, 11, 30)), e(D(2026, 12, 1)), e(D(2026, 12, 2))]
        figures = log.streak_report(entries, D(2026, 12, 2))
        self.assertEqual((figures["current_streak"], figures["longest_streak"]), (3, 3))
        self.assertEqual(figures["practised_last_7"], 3)

    def test_run_ignores_dst(self):
        # US daylight saving began on 2026-03-08; date arithmetic still counts
        # consecutive calendar days, not twenty-four-hour periods.
        entries = [e(D(2026, 3, d)) for d in (6, 7, 8, 9)]
        figures = log.streak_report(entries, D(2026, 3, 9))
        self.assertEqual((figures["current_streak"], figures["longest_streak"]), (4, 4))
        self.assertEqual(figures["practised_last_7"], 4)

    def test_duplicate_same_day_entries_count_once(self):
        entries = [e(D(2026, 11, 15)), e(D(2026, 11, 15), minutes=5), e(D(2026, 11, 14))]
        figures = log.streak_report(entries, D(2026, 11, 15))
        self.assertEqual((figures["current_streak"], figures["longest_streak"]), (2, 2))
        self.assertEqual(figures["practised_last_7"], 2)

    def test_json_schema(self):
        entries = [e(D(2026, 11, 14)), e(D(2026, 11, 15), "hebrew", 20)]
        with tempfile.TemporaryDirectory() as tmp:
            path = write_log(entries, Path(tmp) / "log.jsonl")
            code, out = run(["log", "streak", "--log", str(path), "--date", "2026-11-15", "--json"])
            self.assertEqual(code, 0)
            data = json.loads(out)
            self.assertEqual(data["schema"], 1)
            self.assertEqual(data["as_of"], "2026-11-15")
            self.assertEqual(data["log"], str(path))
            self.assertEqual(data["current_streak"], 2)
            self.assertEqual(data["longest_streak"], 2)
            self.assertEqual(data["practised_last_7"], 2)
            self.assertEqual(data["practised_last_28"], 2)
            self.assertEqual(data["last_entry"], "2026-11-15")
            self.assertEqual(data["days_since_last_entry"], 0)
            # Keys are sorted and nothing else is added.
            self.assertEqual(
                list(data),
                [
                    "as_of",
                    "current_streak",
                    "days_since_last_entry",
                    "last_entry",
                    "log",
                    "longest_streak",
                    "practised_last_28",
                    "practised_last_7",
                    "schema",
                ],
            )

    def test_cli_text_output(self):
        entries = [e(D(2026, 11, 12)), e(D(2026, 11, 13)), e(D(2026, 11, 15))]
        with tempfile.TemporaryDirectory() as tmp:
            path = write_log(entries, Path(tmp) / "log.jsonl")
            code, out = run(["log", "streak", "--log", str(path), "--date", "2026-11-15"])
            self.assertEqual(code, 0)
            self.assertEqual(
                out,
                "streak: current 1, longest 2\n"
                "practised 3 of the last 7 days, 3 of the last 28\n"
                "last entry 2026-11-15 (today)\n",
            )

    def test_malformed_log_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "log.jsonl"
            path.write_text("{bad\n", encoding="utf-8")
            code, _out = run(["log", "streak", "--log", str(path)])
            self.assertEqual(code, 2)

    def test_invalid_date_refused(self):
        code, _out = run(["log", "streak", "--date", "not-a-date"])
        self.assertEqual(code, 2)

    def test_card_is_byte_deterministic(self):
        entries = [e(D(2026, 11, d)) for d in (10, 11, 12, 14, 15)]
        as_of = D(2026, 11, 15)
        first = report.render_report(report.build_report(entries, as_of))
        second = report.render_report(report.build_report(entries, as_of))
        self.assertEqual(first, second)

    def test_card_cli_output_is_byte_deterministic(self):
        entries = [e(D(2026, 11, d)) for d in (10, 11, 12, 14, 15)]
        with tempfile.TemporaryDirectory() as tmp:
            path = write_log(entries, Path(tmp) / "log.jsonl")
            out1 = Path(tmp) / "card-1.html"
            out2 = Path(tmp) / "card-2.html"
            self.assertEqual(
                cli.main(["report", "--file", str(path), "--date", "2026-11-15", "-o", str(out1)]),
                0,
            )
            self.assertEqual(
                cli.main(["report", "--file", str(path), "--date", "2026-11-15", "-o", str(out2)]),
                0,
            )
            self.assertEqual(out1.read_bytes(), out2.read_bytes())

    def test_card_contains_streak_figures_and_review_items(self):
        entries = [e(D(2026, 11, 15))]
        html = report.render_report(report.build_report(entries, D(2026, 11, 15)))
        self.assertIn("Practice card", html)
        self.assertIn("current 1 d, longest 1 d", html)
        self.assertIn("1 of the last 7 days", html)
        self.assertIn("2026-11-15 (today)", html)
        self.assertIn("Next review", html)
        self.assertIn("lookalike", html)
        text = report.format_report(report.build_report(entries, D(2026, 11, 15)))
        self.assertIn("practice card:", text)
        self.assertIn("streak: current 1, longest 1", text)

    def test_parent_file_option_selects_the_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_log([e(D(2026, 11, 14)), e(D(2026, 11, 15))], Path(tmp) / "log.jsonl")
            code, out = run(["log", "--file", str(path), "streak", "--date", "2026-11-15"])
            self.assertEqual(code, 0)
            self.assertIn("current 2, longest 2", out)

    def test_card_keeps_cursive_italic_for_joining_drill(self):
        html = report.render_report(report.build_report([e(D(2026, 11, 1))], D(2026, 11, 1)))
        self.assertIn("font-style:italic", html)
        self.assertIn("<bdi", html)

    def test_last_entry_ignores_entries_after_as_of(self):
        entries = [e(D(2026, 11, 10)), e(D(2026, 12, 2))]
        figures = log.streak_report(entries, D(2026, 11, 30))
        self.assertEqual(figures["last_entry"], "2026-11-10")
        self.assertEqual(figures["days_since_last_entry"], 20)
        none = log.streak_report([e(D(2026, 12, 2))], D(2026, 11, 30))
        self.assertIsNone(none["last_entry"])
        self.assertIsNone(none["days_since_last_entry"])


if __name__ == "__main__":
    unittest.main()
