import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date, timedelta
from pathlib import Path

from hand_script import cli, log, plan, scripts, sequencing

FIXTURE = Path(__file__).parent / "fixtures" / "next-log.jsonl"
DAY = date(2026, 12, 1)


def entries(script: str, first: date, days: int) -> list[dict]:
    return [log.make_entry(first + timedelta(days=i), script, 10) for i in range(days)]


class SequencingRuleTests(unittest.TestCase):
    def test_intervals_expand_and_cap(self):
        got = [sequencing.interval_after(k) for k in range(1, 9)]
        self.assertEqual(got, [1, 3, 7, 14, 30, 60, 60, 60])

    def test_stage_follows_the_plan_weeks(self):
        self.assertEqual(sequencing.stage_for(0), 1)
        self.assertEqual(sequencing.stage_for(plan.COPY_DAYS - 1), 1)
        self.assertEqual(sequencing.stage_for(plan.COPY_DAYS), 2)
        self.assertEqual(sequencing.stage_for(3 * plan.COPY_DAYS), 4)
        self.assertEqual(sequencing.STABILIZE_DAYS, 24)

    def test_typology_ids_from_data_files_and_aliases(self):
        self.assertEqual(sequencing.typology_id("greek"), "greek")
        self.assertEqual(sequencing.typology_id("hiragana"), "kana")
        self.assertEqual(sequencing.typology_id("persian"), "arabic")
        self.assertEqual(sequencing.typology_id("old-english"), "latin")
        self.assertIsNone(sequencing.typology_id("klingon"))


class NextStepTests(unittest.TestCase):
    def test_empty_log_starts_the_head_of_the_track(self):
        n = sequencing.next_step([], DAY)
        self.assertEqual(n.action, "start")
        self.assertEqual(n.start.script, "greek")
        self.assertEqual(n.start.label, "letter group 1 of 3")
        first = plan._chunk(list(scripts.load("greek")["letters"]), plan.LETTER_WEEKS, 0)
        self.assertEqual(n.start.note, "letters: " + ", ".join(x["name"] for x in first))
        self.assertEqual(n.review, ())
        self.assertTrue(n.pairs)
        self.assertTrue(all({p.a_script, p.b_script} == {"latin", "greek"} for p in n.pairs))
        self.assertIn("review today: nothing due", sequencing.format_next(n))

    def test_fixture_log(self):
        n = sequencing.next_step(log.read(FIXTURE), DAY)
        # Cyrillic is next on the track but shares Greek's look-alike group and the cap is full.
        self.assertEqual(n.action, "continue")
        self.assertEqual(n.held[0], "cyrillic waits.")
        self.assertEqual((n.start.script, n.start.file, n.start.stage), ("kana", "hiragana", 1))
        self.assertEqual([(s.script, s.days, s.stage) for s in n.in_progress],
                         [("greek", 8, 2), ("kana", 1, 1)])  # fmt: skip
        self.assertEqual(n.paused, ("hebrew",))
        self.assertEqual(
            [(r.script, r.due, r.overdue) for r in n.review],
            [("hebrew", date(2026, 11, 13), 18), ("kana", date(2026, 11, 30), 1)],
        )
        self.assertEqual(n.unknown, ("klingon",))
        self.assertLessEqual(len(n.pairs), sequencing.MAX_PAIRS)
        risks = [p.risk for p in n.pairs]
        self.assertEqual(risks, sorted(risks, key=lambda r: r != "high"))
        self.assertTrue(set(risks) <= {"high", "medium"})
        in_play = {"latin", "greek", "kana", "hebrew"}
        self.assertTrue(all({p.a_script, p.b_script} <= in_play for p in n.pairs))

    def test_entries_after_the_day_are_ignored(self):
        n = sequencing.next_step(log.read(FIXTURE), date(2026, 11, 22))
        self.assertNotIn("greek", [s.script for s in n.in_progress])
        self.assertEqual(n.action, "start")
        self.assertEqual(n.start.script, "greek")

    def test_stabilized_script_moves_to_review_and_the_next_one_starts(self):
        log_entries = entries("greek", DAY - timedelta(days=30), 24)
        n = sequencing.next_step(log_entries, DAY)
        self.assertEqual(n.in_progress, ())
        self.assertEqual((n.action, n.start.script), ("start", "cyrillic"))
        self.assertEqual([r.script for r in n.review], [])  # due 60 days after the 24th day
        later = sequencing.next_step(log_entries, DAY + timedelta(days=60))
        self.assertEqual(
            [r.recall for r in later.review], ["the whole letter sheet and one passage"]
        )

    def test_track_done_is_review_only(self):
        log_entries = []
        for sid in ("devanagari", "tamil", "tibetan", "thai", "bengali"):
            log_entries += entries(sid, date(2026, 1, 1), 24)
        n = sequencing.next_step(log_entries, DAY, track="brahmic-branch")
        self.assertEqual((n.action, n.start), ("review-only", None))
        self.assertEqual(len(n.review), 5)
        self.assertIn("review only", sequencing.format_next(n))

<<<<<<< HEAD
    def test_brahmic_track_applies_its_one_at_a_time_cap(self):
        log_entries = entries("devanagari", DAY - timedelta(days=3), 2)
        n = sequencing.next_step(log_entries, DAY, track="brahmic-branch")
        self.assertEqual(n.action, "continue")
        self.assertEqual(n.start.script, "devanagari")
        self.assertTrue(any("tamil waits" in reason for reason in n.held))

    def test_cap_never_exceeds_the_weekly_copy_days(self):
        six = ("arabic", "hangul", "devanagari", "kana", "georgian", "armenian")
        log_entries = []
        for sid in six:
            log_entries += entries(sid, DAY - timedelta(days=3), 2)
        n = sequencing.next_step(log_entries, DAY, track="typological-distance", cap=10)
        self.assertEqual(n.cap, plan.COPY_DAYS)
        self.assertNotEqual(n.action, "start")
        self.assertEqual(len(n.in_progress), plan.COPY_DAYS)

||||||| e4eb9e1
=======
    def test_brahmic_track_applies_its_one_at_a_time_cap(self):
        log_entries = entries("devanagari", DAY - timedelta(days=3), 2)
        n = sequencing.next_step(log_entries, DAY, track="brahmic-branch")
        self.assertEqual(n.action, "continue")
        self.assertEqual(n.start.script, "devanagari")
        self.assertTrue(any("tamil waits" in reason for reason in n.held))

>>>>>>> origin/main
    def test_cap_and_track_errors(self):
        with self.assertRaises(ValueError):
            sequencing.next_step([], DAY, cap=0)
        with self.assertRaises(KeyError):
            sequencing.next_step([], DAY, track="no-such-track")

    def test_brahmic_track_clamps_requested_cap_to_one(self):
        log_entries = entries("devanagari", DAY - timedelta(days=1), 1)
        n = sequencing.next_step(log_entries, DAY, track="brahmic-branch", cap=9)
        self.assertEqual(n.action, "continue")
        self.assertEqual(n.start.script, "devanagari")
        self.assertTrue(any("tamil waits" in reason.lower() for reason in n.held))

    def test_page_is_one_document_with_the_three_sections(self):
        n = sequencing.next_step(log.read(FIXTURE), DAY)
        html = sequencing.render_next(n)
        self.assertEqual(html.count("<html"), 1)
        for heading in ("<h2>Start</h2>", "<h2>Review today</h2>", "<h2>Look-alike pairs"):
            self.assertIn(heading, html)
        self.assertEqual(html, sequencing.render_next(sequencing.next_step(log.read(FIXTURE), DAY)))


class NextCliTests(unittest.TestCase):
    def test_cli_is_read_only_and_writes_the_page(self):
        before = FIXTURE.read_bytes()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "next.html"
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = cli.main(
                    ["next", "--file", str(FIXTURE), "--date", "2026-12-01", "-o", str(out)]
                )
            self.assertEqual(code, 0)
            self.assertIn("Continue Hiragana (kana)", buf.getvalue())
            self.assertIn("<h2>Review today</h2>", out.read_text(encoding="utf-8"))
            buf = io.StringIO()
            with redirect_stdout(buf):
                cli.main(["next", "--file", str(FIXTURE), "--date", "2026-12-01", "--json"])
            data = json.loads(buf.getvalue())
            self.assertEqual(data["action"], "continue")
            with redirect_stdout(io.StringIO()):
                code = cli.main(["next", "--file", str(FIXTURE), "-o", str(FIXTURE)])
            self.assertEqual(code, 2)
        self.assertEqual(FIXTURE.read_bytes(), before)

    def test_cli_on_a_missing_log_is_an_empty_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = cli.main(["next", "--file", str(Path(tmp) / "none.jsonl")])
            self.assertEqual(code, 0)
            self.assertIn("Start Greek (greek)", buf.getvalue())
            self.assertFalse((Path(tmp) / "none.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
