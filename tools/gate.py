"""Run the repository gate with one command.

Run from anywhere inside a checkout with the project installed
(``pip install -e ".[dev]"``)::

    .venv/bin/python tools/gate.py
    .venv/bin/python tools/gate.py --glyphs --browser

The four gate commands of ``AGENTS.md`` run in order from the repository root, each as
``python -m <tool>`` with the interpreter that runs this script (so the venv you started it
from supplies ruff, mypy and pytest): ``ruff check .``, ``ruff format --check .``,
``mypy src/hand_script tools`` and ``pytest``. The run stops at the first failure, prints
that step's output and exits with its exit status; a pass exits 0.

``--glyphs`` adds ``hand-script glyphs`` (it needs the open-licence faces in ``fonts/``;
without them the step is skipped with a message naming ``hand-script fonts --fetch``).
``--browser`` adds ``pytest -n 0 tests/test_site_browser.py`` (skipped with a message when
playwright or Chromium cannot start). Nothing is downloaded and nothing is written.
The tool is stdlib-only.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: The command words after the interpreter for each gate step, in AGENTS.md order.
GATE: tuple[tuple[str, ...], ...] = (
    ("ruff", "check", "."),
    ("ruff", "format", "--check", "."),
    ("mypy", "src/hand_script", "tools"),
    ("pytest",),
)
GLYPHS: tuple[str, ...] = ("hand_script", "glyphs")
BROWSER: tuple[str, ...] = ("pytest", "-n", "0", "tests/test_site_browser.py")

_PROBE = (
    "import os\n"
    "from playwright.sync_api import sync_playwright\n"
    "with sync_playwright() as pw:\n"
    "    exe = os.environ.get('HAND_SCRIPT_CHROMIUM') or None\n"
    "    pw.chromium.launch(executable_path=exe).close()\n"
)

Runner = Callable[[Sequence[str]], int]


@dataclass(frozen=True)
class Step:
    """One command of the run: its label and the full argument vector."""

    label: str
    argv: tuple[str, ...]


def _module(words: Sequence[str]) -> tuple[str, ...]:
    """The argument vector that runs ``words`` as ``python -m`` with this interpreter."""
    return (sys.executable, "-m", *words)


def default_runner(argv: Sequence[str]) -> int:
    """Run one command from the repository root, output going straight to the terminal."""
    return subprocess.run(list(argv), cwd=ROOT, check=False).returncode


def fonts_ready(root: Path = ROOT) -> bool:
    """True when ``fonts/`` holds at least one font file (``hand-script fonts --fetch``)."""
    folder = root / "fonts"
    if not folder.is_dir():
        return False
    return any(p.suffix.lower() in {".ttf", ".otf", ".ttc"} for p in folder.rglob("*"))


def browser_ready(runner: Runner = default_runner) -> bool:
    """True when playwright imports and Chromium starts (one throwaway launch)."""
    return runner((sys.executable, "-c", _PROBE)) == 0


def plan(
    glyphs: bool,
    browser: bool,
    *,
    fonts_check: Callable[[], bool] = fonts_ready,
    browser_check: Callable[[], bool] = browser_ready,
    out: Callable[[str], None] = print,
) -> list[Step]:
    """The steps to run, in order; an optional step whose prerequisite is missing is
    skipped with a message instead of being listed."""
    steps = [Step(" ".join(words), _module(words)) for words in GATE]
    if glyphs:
        if fonts_check():
            steps.append(Step("hand-script glyphs", _module(GLYPHS)))
        else:
            out("gate: skipping glyphs: no fonts in fonts/ (run hand-script fonts --fetch)")
    if browser:
        if browser_check():
            steps.append(Step(" ".join(BROWSER), _module(BROWSER)))
        else:
            out(
                "gate: skipping browser: playwright or Chromium cannot start "
                "(run playwright install chromium, or set HAND_SCRIPT_CHROMIUM)"
            )
    return steps


def run(
    steps: Sequence[Step],
    runner: Runner = default_runner,
    out: Callable[[str], None] = print,
) -> int:
    """Run the steps in order; return 0, or the exit status of the first failing step."""
    for number, step in enumerate(steps, start=1):
        out(f"gate [{number}/{len(steps)}]: {step.label}")
        code = runner(step.argv)
        if code != 0:
            out(f"gate: FAILED at step {number} ({step.label}), exit {code}")
            return code
    out(f"gate: passed ({len(steps)} steps)")
    return 0


def main(argv: Sequence[str] | None = None, runner: Runner = default_runner) -> int:
    parser = argparse.ArgumentParser(description="Run the repository gate (see AGENTS.md).")
    parser.add_argument("--glyphs", action="store_true", help="also run hand-script glyphs")
    parser.add_argument("--browser", action="store_true", help="also run the Chromium smoke test")
    args = parser.parse_args(argv)
    return run(plan(args.glyphs, args.browser, browser_check=lambda: browser_ready(runner)), runner)


if __name__ == "__main__":
    sys.exit(main())
