"""The README and docs/ against the real parser.

Two checks keep the manual and the program from drifting apart:

1. every public subcommand of ``hand_script.cli.build_parser`` (at every level; hidden,
   deprecated and alias entries left out, as ``completion.py`` leaves them out) is named
   in README.md or docs/*.md;
2. every ``hand-script ...`` command line in a fenced code block of those files parses
   with the real parser (parsed only, never run): subcommand, options and ``choices``
   values must all be valid.

A failure names the file, the line and the command.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import re
import shlex
from pathlib import Path

from hand_script.cli import build_parser

ROOT = Path(__file__).resolve().parent.parent
DOC_FILES = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]
FENCE = re.compile(r"^\s*(```|~~~)")
PROGRAM = re.compile(r"^(?:\S*/)?hand-script$")
# A fence's language tag; only shell blocks hold commands to run.
SHELL_TAGS = {"", "bash", "sh", "shell", "console"}


def _rel(path: Path) -> str:
    return str(path.relative_to(ROOT))


def _public_commands(parser: argparse.ArgumentParser, path: tuple[str, ...] = ()):
    """(path) of every public subcommand, depth first."""
    for action in parser._actions:
        if not isinstance(action, argparse._SubParsersAction):
            continue
        for pseudo in action._choices_actions:
            if pseudo.help == argparse.SUPPRESS or getattr(pseudo, "deprecated", False):
                continue
            name = pseudo.dest
            sub = action.choices[name]
            yield (*path, name)
            yield from _public_commands(sub, (*path, name))


def _doc_text() -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in DOC_FILES)


def _command_lines() -> list[tuple[Path, int, list[str]]]:
    """(file, line number, argv after ``hand-script``) for each command in a bash fence."""
    found: list[tuple[Path, int, list[str]]] = []
    for path in DOC_FILES:
        in_fence = False
        shell = False
        pending: list[str] = []
        start = 0
        for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            m = FENCE.match(raw)
            if m:
                in_fence = not in_fence
                shell = in_fence and raw.strip()[3:].strip().lower() in SHELL_TAGS
                pending = []
                continue
            if not (in_fence and shell):
                continue
            line = raw.strip()
            if pending:
                pending.append(line)
            elif not line.startswith("#") and re.match(r"^(?:\S*/)?hand-script(\s|$)", line):
                pending = [line]
                start = number
            else:
                continue
            if pending[-1].endswith("\\"):
                pending[-1] = pending[-1][:-1].rstrip()
                continue
            text = " ".join(pending)
            pending = []
            found.append((path, start, text))
    out: list[tuple[Path, int, list[str]]] = []
    for path, number, text in found:
        # Cut a trailing shell comment, then split on the first pipe or &&/; chain.
        lexer = shlex.shlex(text, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        lexer.commenters = "#"
        argv: list[str] = []
        for token in lexer:
            if token in {"|", "||", "&&", ";", ">", ">>", "<", "&", "2>", "2>&1"}:
                break
            argv.append(token)
        if argv and PROGRAM.match(argv[0]):
            out.append((path, number, argv[1:]))
    return out


def test_every_public_subcommand_is_documented():
    text = _doc_text()
    missing = []
    for path in _public_commands(build_parser()):
        phrase = " ".join(path)
        if not re.search(r"(?<![\w-])" + re.escape(phrase) + r"(?![\w-])", text):
            missing.append("hand-script " + phrase)
    assert not missing, "public subcommands that README.md and docs/*.md never name: " + ", ".join(
        missing
    )


def test_documented_commands_were_found():
    # Guards the extractor: a regression that finds no commands would pass vacuously.
    lines = _command_lines()
    assert len(lines) > 40
    assert {_rel(p) for p, _, _ in lines} >= {"README.md", "docs/GETTING-STARTED.md"}


def _parse(argv: list[str]) -> str | None:
    parser = build_parser()
    err = io.StringIO()
    try:
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            parser.parse_args(argv)
    except SystemExit as exc:
        if exc.code in (0, None):  # --help, --version
            return None
        return err.getvalue().strip().splitlines()[-1] if err.getvalue().strip() else "exit"
    return None


def test_every_documented_command_parses():
    bad = []
    for path, number, argv in _command_lines():
        problem = _parse(argv)
        if problem:
            bad.append(f"{_rel(path)}:{number}: hand-script {shlex.join(argv)}\n    {problem}")
    assert not bad, "documented commands the parser rejects:\n" + "\n".join(bad)


def test_the_parse_check_rejects_a_bad_command():
    assert _parse(["no-such-command"])
    assert _parse(["sheets", "greek", "--no-such-option"])
    assert _parse(["sheets", "greek", "--out", "x"]) is None
