"""`docs/GETTING-STARTED.md`: every command in it runs, in order, and every README link resolves.

Every fenced `bash` block of the guide is read; each `hand-script` command (the
`.venv/bin/` prefix stripped) runs through `cli.main`, in the guide's order, in a
temporary working directory with a temporary `HAND_SCRIPT_LOG`. A command fails the test
if it exits non-zero or if anything is written outside the temporary directory: the
repository tree is compared before and after, and every path a command prints must lie
inside it. Commands that need the network are listed in `NETWORK` and reported as skipped
by name. `fonts --fetch` is one; the `site --fonts` that follows it reads small stand-in
faces checked against a fixture registry instead, as in `test_site_fonts.py`.
"""

import contextlib
import io
import os
import re
import shlex
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from hand_script import cli
from test_site_fonts import fixture_fonts

ROOT = Path(__file__).resolve().parent.parent
GUIDE = ROOT / "docs" / "GETTING-STARTED.md"
README = ROOT / "README.md"
PREFIX = ".venv/bin/hand-script"
# Commands of the guide that need the network, by their arguments: not run, reported.
NETWORK = {"fonts --fetch": "downloads the Noto faces (about 30 MB) from GitHub"}
# The only commands of the guide that are not `hand-script`: the install steps.
INSTALL = (
    "git clone https://github.com/4444J99/hand-script.git",
    "cd hand-script",
    "python3 -m venv .venv",
    '.venv/bin/pip install -e ".[dev]"',
)
SKIP_DIRS = {".git", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache"}
PRINTED_PATH = re.compile(r"^\S+\.(?:html|jsonl|txt|json)$")


def bash_blocks(text: str) -> list[str]:
    """The bodies of the fenced ```bash blocks, in order."""
    return re.findall(r"^```bash\n(.*?)^```", text, flags=re.MULTILINE | re.DOTALL)


def commands(text: str) -> list[list[str]]:
    """Every command of the bash blocks as its words, continuations joined, comments dropped."""
    out = []
    for block in bash_blocks(text):
        for line in block.replace("\\\n", " ").splitlines():
            words = shlex.split(line, comments=True)
            if words:
                out.append(words)
    return out


def raw_commands(text: str) -> list[str]:
    """As `commands`, but each line as written (quotes kept), for the install steps."""
    out = []
    for block in bash_blocks(text):
        for line in block.replace("\\\n", " ").splitlines():
            line = line.split("  #", 1)[0].strip()
            if line and not line.startswith("#"):
                out.append(line)
    return out


def snapshot(root: Path) -> dict[str, tuple[int, int]]:
    """Every file under the repository (but caches and the environment): size and mtime."""
    out = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            p = Path(dirpath) / name
            st = p.stat()
            out[str(p.relative_to(root))] = (st.st_size, st.st_mtime_ns)
    return out


def github_anchors(markdown: str) -> set[str]:
    """The anchors GitHub gives the headings of a Markdown file: lower case, punctuation
    dropped (hyphens and underscores kept), each space a hyphen, `-1`, `-2` ... on repeats."""
    seen: dict[str, int] = {}
    out = set()
    in_fence = False
    for line in markdown.splitlines():
        if line.startswith("```"):
            in_fence = not in_fence
            continue
        m = re.match(r"^#{1,6}\s+(.*?)\s*#*\s*$", line)
        if in_fence or not m:
            continue
        slug = re.sub(r"[^\w\- ]", "", m.group(1).lower()).replace(" ", "-")
        n = seen.get(slug, 0)
        seen[slug] = n + 1
        out.add(slug if n == 0 else f"{slug}-{n}")
    return out


class GettingStartedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = GUIDE.read_text(encoding="utf-8")
        cls.lines = commands(cls.text)
        cls.ours = [shlex.join(w) for w in cls.lines if w[0] == PREFIX]
        cls.argv = [w[1:] for w in cls.lines if w[0] == PREFIX]
        cls._tmp = tempfile.TemporaryDirectory()
        cls.tmp = Path(cls._tmp.name).resolve()
        work = cls.tmp / "work"
        work.mkdir()
        registry = fixture_fonts(cls.tmp / "faces")
        env = {
            "HAND_SCRIPT_LOG": str(cls.tmp / "practice-log.jsonl"),
            "HAND_SCRIPT_FONTS": str(cls.tmp / "faces"),
        }
        cls.results: list[tuple[str, int, str]] = []
        cls.skipped: list[str] = []
        before = snapshot(ROOT)
        old_cwd = os.getcwd()
        os.chdir(work)
        try:
            with mock.patch.dict(os.environ, env), mock.patch("hand_script.fonts.load") as load:
                load.return_value = registry
                for line, args in zip(cls.ours, cls.argv, strict=True):
                    if " ".join(args) in NETWORK:
                        cls.skipped.append(" ".join(args))
                        continue
                    out, err = io.StringIO(), io.StringIO()
                    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                        try:
                            rc = cli.main(args)
                        except SystemExit as e:
                            rc = e.code if isinstance(e.code, int) else 1
                    cls.results.append((line, rc, out.getvalue() + err.getvalue()))
        finally:
            os.chdir(old_cwd)
        cls.after = snapshot(ROOT)
        cls.before = before
        cls.work = work

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_guide_is_short(self):
        self.assertLess(len(self.text.splitlines()), 250)

    def test_every_command_is_hand_script_or_an_install_step(self):
        others = [c for c in raw_commands(self.text) if not c.startswith(PREFIX)]
        self.assertEqual(tuple(others), INSTALL)
        self.assertGreater(len(self.ours), 20)

    def test_every_command_runs(self):
        self.assertEqual(len(self.results) + len(self.skipped), len(self.ours))
        for line, rc, output in self.results:
            with self.subTest(command=line):
                self.assertEqual(rc, 0, output)

    def test_guide_covers_the_learner_loop(self):
        run = [shlex.split(line)[1] for line, _rc, _out in self.results if line != PREFIX]
        for command in (
            "scripts",
            "check-interference",
            "sheets",
            "plan",
            "today",
            "log",
            "next",
            "report",
            "review",
            "packet",
            "site",
            "fonts",
            "rubric",
        ):
            self.assertIn(command, run)
        logged = " ".join(line for line, _rc, _out in self.results if " log add " in line)
        for option in ("--minutes", "--characters", "--lines", "--confused", "--score"):
            self.assertIn(option, logged)
        self.assertIn("--paper letter", " ".join(line for line, _rc, _out in self.results))

    def test_nothing_is_written_outside_the_temporary_directory(self):
        changed = sorted(
            k
            for k in self.before.keys() | self.after.keys()
            if self.before.get(k) != self.after.get(k)
        )
        self.assertEqual(changed, [])
        for line, _rc, output in self.results:
            for printed in output.splitlines():
                printed = printed.strip()
                if PRINTED_PATH.match(printed):
                    path = (self.work / printed).resolve()
                    with self.subTest(command=line, path=printed):
                        self.assertTrue(path.is_relative_to(self.tmp), path)
                        self.assertTrue(path.exists(), path)

    def test_the_log_is_the_temporary_one(self):
        log = self.tmp / "practice-log.jsonl"
        self.assertTrue(log.is_file())
        self.assertGreaterEqual(len(log.read_text(encoding="utf-8").splitlines()), 3)
        self.assertFalse((self.work / "data" / "practice-log.jsonl").exists())

    def test_site_carries_the_fonts(self):
        self.assertTrue((self.work / "site" / "index.html").is_file())
        self.assertTrue((self.work / "site" / "fonts" / "OFL.txt").is_file())

    def test_network_commands_are_skipped_by_name(self):
        self.assertEqual(self.skipped, list(NETWORK))
        self.skipTest(
            "needs the network, not run: "
            + "; ".join(f"hand-script {c} ({NETWORK[c]})" for c in self.skipped)
        )


class GuideLinkTests(unittest.TestCase):
    def test_every_readme_anchor_the_guide_links_to_exists(self):
        guide = GUIDE.read_text(encoding="utf-8")
        anchors = github_anchors(README.read_text(encoding="utf-8"))
        linked = re.findall(r"\]\(\.\./README\.md#([^)]+)\)", guide)
        self.assertGreater(len(linked), 8)
        for anchor in linked:
            with self.subTest(anchor=anchor):
                self.assertIn(anchor, anchors)

    def test_every_relative_link_resolves(self):
        guide = GUIDE.read_text(encoding="utf-8")
        for target in re.findall(r"\]\((?!https?:)([^)#]+)", guide):
            with self.subTest(link=target):
                self.assertTrue((GUIDE.parent / target).exists(), target)

    def test_anchor_rule_matches_known_headings(self):
        anchors = github_anchors(
            "## Practice sheets, log & weekly packet\n## Today's page\n"
            "### Bundled fonts (`--fonts`)\n## Today's page\n"
        )
        self.assertEqual(
            anchors,
            {
                "practice-sheets-log--weekly-packet",
                "todays-page",
                "bundled-fonts---fonts",
                "todays-page-1",
            },
        )

    def test_readme_points_to_the_guide_near_the_top(self):
        head = "\n".join(README.read_text(encoding="utf-8").splitlines()[:30])
        self.assertIn("(docs/GETTING-STARTED.md)", head)


if __name__ == "__main__":
    unittest.main()
