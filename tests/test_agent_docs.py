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
        ".venv/bin/mypy src/hand_script",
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


def test_the_type_check_is_wired_into_ci_and_the_docs():
    import tomllib

    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert config["tool"]["mypy"]["strict"] is True
    assert config["tool"]["mypy"]["warn_unused_ignores"] is True
    assert config["tool"]["mypy"]["check_untyped_defs"] is True
    assert any(dep.startswith("mypy") for dep in config["project"]["optional-dependencies"]["dev"])
    assert config["project"]["dependencies"] == []
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "run: mypy src/hand_script" in ci
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert readme.count(".venv/bin/mypy src/hand_script") >= 2


def test_agents_md_and_ci_name_the_same_mypy_targets():
    import re

    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")

    def mypy_gate_args(text: str) -> str | None:
        # Capture the mypy arguments on that one line only (stop at the newline).
        match = re.search(r"\bmypy\s+([^\n]+)", text)
        return match.group(1).strip() if match else None

    agents_args = mypy_gate_args(agents)
    ci_args = mypy_gate_args(ci)
    assert agents_args is not None, "AGENTS.md names no mypy gate target"
    assert ci_args is not None, "ci.yml names no mypy gate target"
    assert agents_args == ci_args
