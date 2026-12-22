"""Every CLI subcommand fails cleanly on bad input.

The cases are built from the parser, so a new subcommand or option is covered the moment it
is added. Each case runs `hand-script` in a child process with a bad script name, a missing
input file, an output path that cannot be created, or an out-of-range number, and asserts a
non-zero exit, one `error:` line on stderr that names the bad value (and the valid choices
for a name or a range), and no Python traceback. With `--json` the error is also printed on
stdout in the same shape results use: one JSON document with `schema` and `error`.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import pytest

from hand_script import family_history, hands, scripts
from hand_script.cli import _INT_ANY, _INT_DEFAULT_RANGE, _INT_RANGES, build_parser

# Dests that hold a name the registries define, and a valid example of each.
SCRIPT = scripts.available()[0]
NAME_DESTS = {
    "script": SCRIPT,
    "script_id": SCRIPT,
    "script_ids": SCRIPT,
    "hand": hands.load_hands()["hands"][0]["id"],
    "family": family_history.families()[0].id,  # family-history; `languages` has its own ids
    "concept": "water",
    "language": None,
    "cluster": None,
    "relation": None,
    "track": None,
    "stage": None,
    "subfield": None,
    "status": None,
}
INPUT_DESTS = {
    "log_path",
    "renderings_path",
    "sources_json",
    "csv",
    "first",
    "second",
    "repo_root",
    "sheets_dir",
}
OUTPUT_DESTS = {"output", "out", "zip"}
# Valid values for required positionals that are not names.
OTHER_POSITIONALS = {"text": "abc", "ref": "greek", "shell": "bash", "dir": "."}
# Extra arguments that make an option take effect (it is ignored without them).
POSITIONAL_FOR = {
    ("transliterate", "out"): "all",
    ("reading", "out"): "all",
    ("family-history", "out"): "all",
}
EXTRA = {
    ("log", "script"): ["--minutes", "5"],
    ("log", "file"): [],
    ("confusables", "output"): ["--sheet", "review"],
    ("confusables", "file"): ["--sheet", "review"],
    ("reading", "output"): ["greek"],
    ("workbook", "out"): ["--all"],
    ("concept-sheet", "output"): ["water"],
}
# An option read only with another one gets a name that is valid, so only it is bad.
SLOW = 120


def _leaves(parser: argparse.ArgumentParser, path: tuple[str, ...] = ()):
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for name, sub in action.choices.items():
                yield from _leaves(sub, (*path, name))
            return
    yield path, parser


def _all_actions(path: tuple[str, ...]) -> list[tuple[int, argparse.Action]]:
    """The actions of every parser on the way to `path`, each with the depth of its parser."""
    parser = build_parser()
    actions: list[tuple[int, argparse.Action]] = []
    for depth, name in enumerate(path):
        for action in parser._actions:
            if isinstance(action, argparse._SubParsersAction) and name in action.choices:
                parser = action.choices[name]
                actions.extend(
                    (depth, a)
                    for a in parser._actions
                    if a.dest != "help" and not isinstance(a, argparse._SubParsersAction)
                )
                break
    return actions


def _valid(action: argparse.Action, tmp_path: Path) -> list[str]:
    if NAME_DESTS.get(action.dest):
        return [NAME_DESTS[action.dest]]
    if action.dest in OTHER_POSITIONALS:
        return [OTHER_POSITIONALS[action.dest]]
    if action.dest in INPUT_DESTS or action.dest in {"first", "second", "csv"}:
        existing = tmp_path / "input.txt"
        if action.dest in {"first", "second"}:
            existing.write_text("", encoding="utf-8")
            return [str(existing)]
        existing.write_text(
            "date,script,minutes,characters,lines,focus,note,confused,scores,omitted\n",
            encoding="utf-8",
        )
        return [str(existing)]
    return ["x"]


def _cases():
    for path, _ in _leaves(build_parser()):
        actions = _all_actions(path)
        for _, action in actions:
            if action.nargs == 0 or isinstance(action, argparse._SubParsersAction):
                continue
            if action.dest in NAME_DESTS:
                yield pytest.param(
                    path, action.dest, "name", id=f"{'-'.join(path)}:{action.dest}:name"
                )
            if action.dest in INPUT_DESTS or (
                action.dest == "file" and path in {("log", "check"), ("log", "undo")}
            ):  # a missing practice log is otherwise an empty one
                yield pytest.param(
                    path, action.dest, "missing", id=f"{'-'.join(path)}:{action.dest}:missing"
                )
            if action.dest in OUTPUT_DESTS:
                yield pytest.param(
                    path, action.dest, "unwritable", id=f"{'-'.join(path)}:{action.dest}:unwritable"
                )
            if action.type is int and action.dest not in _INT_ANY:
                for kind in ("low", "high"):
                    yield pytest.param(
                        path, action.dest, kind, id=f"{'-'.join(path)}:{action.dest}:{kind}"
                    )


def _command_line(path, dest, kind, tmp_path):
    actions = _all_actions(path)
    target = next(a for _, a in actions if a.dest == dest)
    if kind == "name":
        bad = "nosuchthing"
    elif kind == "missing":
        bad = str(tmp_path / "no" / "such.file")
    elif kind == "unwritable":
        blocker = tmp_path / "blocker"
        blocker.write_text("", encoding="utf-8")
        bad = str(blocker / "sub" / "out")
    else:
        low, high = _INT_RANGES.get((path[0], dest), _INT_RANGES.get(dest, _INT_DEFAULT_RANGE))
        bad = str(low - 1 if kind == "low" else high + 1)
    override = POSITIONAL_FOR.get((path[0], dest))
    # Options that sit on a parent parser (`log --file F add ...`) go right after that name.
    after: dict[int, list[str]] = {}
    positionals: list[str] = []
    for depth, action in actions:
        if action is target:
            if target.option_strings:
                after.setdefault(depth, []).extend([target.option_strings[-1], bad])
            else:
                positionals += [bad]
        elif not action.option_strings and action.nargs not in ("?", "*"):
            value = _valid(action, tmp_path)
            if override and action.dest in {"script", "family"}:
                value = [override]
            positionals += value
            if action.nargs == "+":
                positionals.append(scripts.available()[1])
        elif override and action.dest in {"script", "family"}:
            positionals.append(override)
        elif action.option_strings and action.required:
            after.setdefault(depth, []).extend(
                [action.option_strings[-1], str(tmp_path / "ok.out")]
            )
    argv: list[str] = []
    for depth, name in enumerate(path):
        argv.append(name)
        argv += after.get(depth, []) if depth < len(path) - 1 else []
    argv += positionals + EXTRA.get((path[0], dest), []) + after.get(len(path) - 1, [])
    return argv, bad


def _run(argv: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    code = "import sys; from hand_script.cli import main; sys.exit(main(sys.argv[1:]))"
    return subprocess.run(
        [sys.executable, "-W", "ignore", "-c", code, *argv],
        capture_output=True,
        text=True,
        timeout=SLOW,
        cwd=cwd,
        check=False,
    )


@pytest.mark.parametrize(("path", "dest", "kind"), list(_cases()))
def test_bad_input_fails_cleanly(path, dest, kind, tmp_path):
    argv, bad = _command_line(path, dest, kind, tmp_path)
    result = _run(argv, tmp_path)
    where = f"hand-script {' '.join(argv)}"
    assert result.returncode != 0, where
    assert "Traceback" not in result.stderr, f"{where}\n{result.stderr}"
    lines = [ln for ln in result.stderr.splitlines() if ln.strip()]
    errors = [ln for ln in lines if "error:" in ln]
    assert len(errors) == 1, f"{where}\n{result.stderr}"
    message = errors[0]
    if kind in ("name", "missing"):
        assert bad in message, f"{where}\n{message}"
    if kind == "unwritable":
        assert str(tmp_path / "blocker") in message, f"{where}\n{message}"
    if kind == "name":
        valid = NAME_DESTS[dest] if dest in {"script", "script_id", "script_ids", "hand"} else None
        if valid:
            assert valid in message, f"names no valid choice: {message}"
        else:
            assert "(" in message and "," in message, f"names no valid choice: {message}"
    if kind in ("low", "high"):
        assert bad in message and "between" in message, f"{where}\n{message}"
    json_flag = "--json" in {o for _, a in _all_actions(path) for o in a.option_strings}
    # `--json` prints to stdout, so an unwritable output path is not used with it.
    if json_flag and kind != "unwritable":
        again = _run([*argv, "--json"], tmp_path)
        assert again.returncode != 0
        assert "Traceback" not in again.stderr
        body = json.loads(again.stdout)
        assert body["schema"] == 1
        assert " ".join(body["error"].split()) in " ".join(again.stderr.split()), where


def test_cases_cover_every_command_with_an_argument_to_get_wrong():
    covered = {p.values[0][0] for p in _cases()}
    commands = {path[0] for path, _ in _leaves(build_parser())}
    # No script, file, output or number argument: nothing on them can be wrong.
    assert commands - covered <= {
        "completion",
        "doctor",
        "fonts",
        "glyphs",
        "inspect-text",
        "verify-site",
    }, commands - covered


def test_require_writable_checks_an_existing_folder_itself(tmp_path, monkeypatch):
    from hand_script import cli

    site_dir = tmp_path / "site"
    site_dir.mkdir()
    real_access = cli.os.access

    def access(path, mode):
        # The parent is read-only; the existing folder itself is writable.
        return False if Path(path) == tmp_path else real_access(path, mode)

    monkeypatch.setattr(cli.os, "access", access)
    cli._require_writable(site_dir)  # does not raise
    with pytest.raises(PermissionError):
        cli._require_writable(tmp_path / "new" / "site")


def test_parser_errors_with_json_also_print_a_json_error(tmp_path):
    result = _run(["languages", "--tier", "abc", "--json"], tmp_path)
    assert result.returncode == 2
    assert "Traceback" not in result.stderr
    body = json.loads(result.stdout)
    assert body["schema"] == 1 and "abc" in body["error"]
    assert "--help" not in result.stdout
    helped = _run(["languages", "--help", "--json"], tmp_path)
    assert helped.returncode == 0 and helped.stdout.startswith("usage:")


def test_ranges_match_what_the_commands_accept():
    assert _INT_RANGES[("plan-session", "minutes")] == (6, 120)
    assert _INT_RANGES[("practice-sheet", "rows")] == (1, 5)
    assert _INT_RANGES[("transliterate", "grade")] == (1, 4)
