"""Tests for `hand-script log undo`: removes the last sitting after a byte-exact backup."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import UTC, date, datetime
from pathlib import Path

from hand_script import cli, log

NOW = datetime(2026, 12, 9, 20, 15, 30, tzinfo=UTC)


def run(args):
    buffer = io.StringIO()
    with redirect_stdout(buffer), redirect_stderr(buffer):
        code = cli.main(args)
    return code, buffer.getvalue()


def lines(*days):
    return "".join(
        json.dumps(log.make_entry(date.fromisoformat(d), "greek", m), ensure_ascii=False) + "\n"
        for d, m in days
    )


class UndoTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.path = self.dir / "practice.jsonl"

    def backups(self):
        return sorted(self.dir.glob("*.bak"))

    def test_normal_undo_removes_last_and_backs_up_old_bytes(self):
        old = lines(("2026-12-01", 10), ("2026-12-02", 15), ("2026-12-03", 150))
        self.path.write_bytes(old.encode())
        result = log.undo(self.path, now=NOW)
        self.assertTrue(result.written)
        self.assertEqual(result.entry["minutes"], 150)
        self.assertEqual(result.remaining, 2)
        self.assertEqual(
            self.path.read_bytes(), lines(("2026-12-01", 10), ("2026-12-02", 15)).encode()
        )
        self.assertEqual(self.backups(), [self.dir / "practice.jsonl.20261209T201530Z.bak"])
        self.assertEqual(self.backups()[0].read_bytes(), old.encode())

    def test_second_undo_in_same_second_keeps_both_backups(self):
        self.path.write_text(lines(("2026-12-01", 10), ("2026-12-02", 15)), encoding="utf-8")
        log.undo(self.path, now=NOW)
        log.undo(self.path, now=NOW)
        self.assertEqual(len(self.backups()), 2)
        self.assertEqual(self.path.read_bytes(), b"")

    def test_empty_and_missing_log(self):
        self.path.write_text("\n", encoding="utf-8")
        with self.assertRaises(LookupError):
            log.undo(self.path, now=NOW)
        code, out = run(["log", "--file", str(self.path), "undo"])
        self.assertEqual(code, 1)
        self.assertIn("no entries", out)
        missing = self.dir / "none.jsonl"
        code, out = run(["log", "undo", "--file", str(missing)])
        self.assertEqual(code, 1)
        self.assertIn("no entries", out)
        self.assertEqual(self.backups(), [])

    def test_damaged_log_is_refused_untouched(self):
        old = lines(("2026-12-01", 10)) + "not json\n" + lines(("2026-12-03", 5))
        self.path.write_text(old, encoding="utf-8")
        with self.assertRaises(ValueError):
            log.undo(self.path, now=NOW)
        code, out = run(["log", "undo", "--file", str(self.path)])
        self.assertEqual(code, 1)
        self.assertIn("log check", out)
        self.assertEqual(self.path.read_text(encoding="utf-8"), old)
        self.assertEqual(self.backups(), [])

    def test_dry_run_writes_nothing(self):
        old = lines(("2026-12-01", 10), ("2026-12-02", 15))
        self.path.write_text(old, encoding="utf-8")
        code, out = run(["log", "undo", "--dry-run", "--file", str(self.path)])
        self.assertEqual(code, 0)
        self.assertIn("would remove greek 15 min on 2026-12-02", out)
        self.assertEqual(self.path.read_text(encoding="utf-8"), old)
        self.assertEqual(self.backups(), [])
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["practice.jsonl"])

    def test_cli_json(self):
        self.path.write_text(lines(("2026-12-01", 10), ("2026-12-02", 15)), encoding="utf-8")
        code, out = run(["log", "undo", "--json", "--file", str(self.path)])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["removed"]["minutes"], 15)
        self.assertEqual(data["remaining"], 1)
        self.assertFalse(data["dry_run"])
        self.assertTrue(Path(data["backup"]).read_bytes().endswith(b"\n"))
        self.assertEqual(len(self.path.read_text(encoding="utf-8").splitlines()), 1)

    def test_symlinked_log_keeps_the_link_and_edits_the_target(self):
        target = self.dir / "real.jsonl"
        target.write_text(lines(("2026-12-01", 10), ("2026-12-02", 15)), encoding="utf-8")
        link = self.dir / "link.jsonl"
        try:
            link.symlink_to(target)
        except OSError:
            self.skipTest("symlinks unavailable")
        log.undo(link, now=NOW)
        self.assertTrue(link.is_symlink())
        self.assertEqual(target.read_text(encoding="utf-8"), lines(("2026-12-01", 10)))
        self.assertEqual(
            [p.name for p in self.dir.glob("*.bak")], ["real.jsonl.20261209T201530Z.bak"]
        )

    def test_append_through_symlink_locks_the_target(self):
        target = self.dir / "real.jsonl"
        target.write_text(lines(("2026-12-01", 10)), encoding="utf-8")
        link = self.dir / "link.jsonl"
        try:
            link.symlink_to(target)
        except OSError:
            self.skipTest("symlinks unavailable")
        log.append(link, log.make_entry(date(2026, 12, 2), "greek", 5))
        self.assertEqual(len(target.read_text(encoding="utf-8").splitlines()), 2)
        self.assertFalse((self.dir / "link.jsonl.lock").exists())

    def test_append_during_undo_is_not_lost(self):
        self.path.write_text(lines(("2026-12-01", 10), ("2026-12-02", 15)), encoding="utf-8")
        real = log._write_backup

        def racing(data, wanted):
            out = real(data, wanted)
            with self.path.open("a", encoding="utf-8") as f:  # writer that ignores the lock
                f.write(lines(("2026-12-03", 99)))
            return out

        log._write_backup = racing
        self.addCleanup(setattr, log, "_write_backup", real)
        with self.assertRaises(ValueError):
            log.undo(self.path, now=NOW)
        self.assertIn('"minutes": 99', self.path.read_text(encoding="utf-8"))
        self.assertEqual(len(self.path.read_text(encoding="utf-8").splitlines()), 3)

    def test_missing_final_newline_and_blank_lines(self):
        first = lines(("2026-12-01", 10))
        last = lines(("2026-12-02", 15)).rstrip("\n")
        self.path.write_text(first + "\n" + last, encoding="utf-8")
        log.undo(self.path, now=NOW)
        self.assertEqual(self.path.read_text(encoding="utf-8"), first + "\n")


if __name__ == "__main__":
    unittest.main()
