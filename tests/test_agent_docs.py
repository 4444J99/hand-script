"""AGENTS.md and CLAUDE.md: the worker rules exist and their commands are real."""

from __future__ import annotations

import argparse
import re
import shlex
from pathlib import Path

from hand_script import cli

ROOT = Path(__file__).resolve().parent.parent
FENCE = re.compile(r"```[a-z]*\n(.*?)```", re.DOTALL)


def _subcommands() -> set[str]:
    parser = cli.build_parser()
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            return set(action.choices)
    raise AssertionError("the parser has no subcommands")


def _commands(text: str) -> list[list[str]]:
    found = []
    for block in FENCE.findall(text):
        for line in block.splitlines():
            words = shlex.split(line.split("#", 1)[0])
            if "hand-script" in "".join(words[:1]) or words[:1] == [".venv/bin/hand-script"]:
                found.append(words)
    return found


def test_claude_md_points_to_agents_md():
    text = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    assert "AGENTS.md" in text
    assert len(text.strip().splitlines()) == 1


def test_agents_md_names_the_gate_and_the_rules():
    text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    for needle in (
        '.venv/bin/pip install -e ".[dev]"',
        ".venv/bin/ruff check .",
        ".venv/bin/ruff format --check .",
        ".venv/bin/pytest",
        "alphabet-data-schema.md",
        "CHANGELOG.md",
        "owner's steps",
    ):
        assert needle in text, needle


def test_agents_md_commands_are_real_subcommands():
    commands = _commands((ROOT / "AGENTS.md").read_text(encoding="utf-8"))
    assert commands, "AGENTS.md shows no hand-script command"
    known = _subcommands()
    for words in commands:
        assert words[1] in known, f"unknown hand-script subcommand in AGENTS.md: {words[1]}"


def test_the_checker_rejects_an_unknown_subcommand():
    fake = "```bash\n.venv/bin/hand-script frobnicate --now\n```"
    (words,) = _commands(fake)
    assert words[1] not in _subcommands()
