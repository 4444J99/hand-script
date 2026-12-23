"""`hand-script completion bash|zsh|fish`: scripts derived from the parser and registries.

Shape and coverage are checked on the generated text for every shell. Where the shell
is installed, the script is also parsed by it (``bash -n``, ``zsh -n``,
``fish --no-execute``) and its completion function is run on real command lines:
bash through ``COMP_WORDS``, fish through ``complete -C``, and zsh with the
completion-system builtins replaced by stubs that print what would be offered.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from hand_script import completion, paper
from hand_script.cli import build_parser, main

SHELLS = completion.SHELLS


@pytest.fixture(scope="module")
def scripts() -> dict[str, str]:
    return {shell: completion.script(shell) for shell in SHELLS}


@pytest.fixture(scope="module")
def cmds() -> list[completion.Command]:
    return completion.commands(build_parser())


def _public_subcommands(parser: argparse.ArgumentParser, path=()):
    """(path, name) for every subcommand, walked independently of completion.py."""
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for pseudo in action._choices_actions:
                yield path, pseudo.dest
                yield from _public_subcommands(action.choices[pseudo.dest], (*path, pseudo.dest))


def _choice_actions(parser: argparse.ArgumentParser, path=()):
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for name, child in action.choices.items():
                yield from _choice_actions(child, (*path, name))
        elif action.choices is not None:
            yield path, action


def _find_action(path: tuple[str, ...], dest: str) -> argparse.Action | None:
    p = build_parser()
    for name in path:
        sub = next(a for a in p._actions if isinstance(a, argparse._SubParsersAction))
        p = sub.choices[name]
    return next((a for a in p._actions if a.dest == dest), None)


# --- shape, determinism, coverage ----------------------------------------------------------


def test_scripts_are_deterministic(scripts: dict[str, str]) -> None:
    for shell in SHELLS:
        assert completion.script(shell) == scripts[shell]
        assert completion.script(shell, build_parser()) == scripts[shell]


@pytest.mark.parametrize("shell", SHELLS)
def test_shape(shell: str, scripts: dict[str, str]) -> None:
    text = scripts[shell]
    assert text.endswith("\n") and "\r" not in text
    assert f"`hand-script completion {shell}`" in text.splitlines()[0 if shell != "zsh" else 1]
    if shell == "bash":
        assert "_hand_script() {" in text
        assert text.rstrip().endswith("complete -o default -F _hand_script hand-script")
    elif shell == "zsh":
        assert text.startswith("#compdef hand-script\n")
        assert "_hand-script() {" in text
        assert "compdef _hand-script hand-script" in text
        assert '_hand-script "$@"' in text
    else:
        assert "function __hand_script_complete" in text
        assert "complete -c hand-script -f -a '(__hand_script_complete)'" in text
    # Installation stays opt-in: the script never writes files or shell configuration.
    for word in (".bashrc", ".zshrc", "config.fish", ">>", "mkdir", "rm -"):
        assert word not in text, word


def test_every_public_subcommand_is_offered(scripts: dict[str, str], cmds) -> None:
    expected = list(_public_subcommands(build_parser()))
    assert ((), "completion") in expected
    offered = {(c.path, name) for c in cmds for name, _ in c.subcommands}
    assert offered == set(expected)
    root = next(c for c in cmds if c.path == ())
    top = " ".join(name for name, _ in root.subcommands)
    log_subs = "add summary export import merge check undo streak"
    assert f"'') echo '{top}' ;;" in scripts["bash"]
    assert f"'log') echo '{log_subs}' ;;" in scripts["bash"]
    for shell in ("zsh", "fish"):
        for _path, name in expected:
            assert f"'{name}" in scripts[shell], (shell, name)


def test_every_option_is_offered(scripts: dict[str, str], cmds) -> None:
    for c in cmds:
        flags = " ".join(f for o in c.options for f in o.flags)
        assert f"'{c.key}') echo '{flags}' ;;" in scripts["bash"]
        for o in c.options:
            for f in o.flags:
                assert f"'{f}" in scripts["zsh"] and f"'{f}" in scripts["fish"]


def test_every_parser_choice_is_offered(scripts: dict[str, str]) -> None:
    found = list(_choice_actions(build_parser()))
    assert len(found) >= 25  # paper on most sheets, plan --format, confusables --sheet, ...
    for path, action in found:
        if action.help == argparse.SUPPRESS:
            continue
        words = " ".join(action.choices)
        key = " ".join(path)
        if action.option_strings:
            assert f"'{key}|{action.option_strings[-1]}'" in scripts["bash"]
        for shell in SHELLS:
            assert words in scripts[shell], (shell, key, action.dest)


def test_paper_choices_follow_the_parser(cmds) -> None:
    sheet = next(c for c in cmds if c.path == ("glyph-sheet",))
    opt = next(o for o in sheet.options if "--paper" in o.flags)
    assert opt.values == tuple(paper.PAPERS)
    plan = next(c for c in cmds if c.path == ("plan",))
    fmt = next(o for o in plan.options if "--format" in o.flags)
    assert fmt.values == ("auto", "html", "ical")


def test_registry_table_names_real_arguments(cmds) -> None:
    by_path = {c.path: c for c in cmds}
    for (path, dest), (source, extras) in completion.REGISTRY_ARGUMENTS.items():
        action = _find_action(path, dest)
        assert action is not None, (path, dest)
        assert action.choices is None, f"{path} {dest}: parser choices take precedence"
        assert source in completion.SOURCES
        values = completion.SOURCES[source]()
        assert values, source
        cmd = by_path[path]
        offered = [o.values for o in cmd.options if action.option_strings == list(o.flags)]
        offered += [p.values for p in cmd.positionals if p.dest == dest]
        assert offered == [tuple(dict.fromkeys([*values, *extras]))], (path, dest)


def test_registry_values_are_the_registries() -> None:
    from hand_script import hands, scripts
    from hand_script.curriculum import load_linguistics_canon
    from hand_script.scripts import load_script_catalog

    cat = load_script_catalog()
    assert completion.SOURCES["catalog-scripts"]() == [s.id for s in cat.scripts]
    assert completion.SOURCES["tracks"]() == [t.id for t in cat.tracks]
    assert completion.SOURCES["stages"]() == list(load_linguistics_canon().stages)
    assert completion.SOURCES["alphabets"]() == list(scripts.available())
    assert completion.SOURCES["hands"]() == [h["id"] for h in hands.load_hands()["hands"]]


def test_choices_stay_in_sync_with_the_parser() -> None:
    def parser(papers: list[str]) -> argparse.ArgumentParser:
        p = argparse.ArgumentParser(prog="hand-script")
        sub = p.add_subparsers(dest="command")
        s = sub.add_parser("sheet", help="a sheet")
        s.add_argument("--paper", choices=papers)
        return p

    before = completion.script("bash", parser(["a4", "letter"]))
    after = completion.script("bash", parser(["a4", "letter", "a5"]))
    assert "echo 'a4 letter' ;;" in before
    assert "echo 'a4 letter a5' ;;" in after


def test_hidden_aliases_and_deprecated_are_not_offered() -> None:
    p = argparse.ArgumentParser(prog="hand-script")
    p.add_argument("--debug-internal", action="store_true", help=argparse.SUPPRESS)
    sub = p.add_subparsers(dest="command")
    shown = sub.add_parser("shown", aliases=["old-shown"], help="a public command")
    shown.add_argument("--secret", help=argparse.SUPPRESS, choices=["x"])
    shown.add_argument("--kind", choices=["one", "two"])
    sub.add_parser("internal", help=argparse.SUPPRESS)
    if sys.version_info >= (3, 13):
        sub.add_parser("retired", help="gone soon", deprecated=True)
        shown.add_argument("--legacy", deprecated=True, help="old flag")
    for shell in SHELLS:
        text = completion.script(shell, p)
        assert "shown" in text and "--kind" in text
        for hidden in ("--debug-internal", "old-shown", "--secret", "internal", "retired"):
            assert hidden not in text, (shell, hidden)
        assert "--legacy" not in text


def test_unsafe_values_are_refused() -> None:
    p = argparse.ArgumentParser(prog="hand-script")
    p.add_argument("--mode", choices=["fine", "not fine"])
    with pytest.raises(completion.CompletionError, match="not fine"):
        completion.script("bash", p)
    with pytest.raises(completion.CompletionError, match="unknown shell"):
        completion.script("tcsh")


# --- the CLI ------------------------------------------------------------------------------


@pytest.mark.parametrize("shell", SHELLS)
def test_cli_prints_the_script_to_stdout_only(
    shell: str, scripts: dict[str, str], tmp_path: Path, monkeypatch, capsys
) -> None:
    monkeypatch.chdir(tmp_path)
    assert main(["completion", shell]) == 0
    out, err = capsys.readouterr()
    assert out == scripts[shell] and err == ""
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["completion"], "the following arguments are required: shell"),
        (["completion", "tcsh"], "invalid choice: 'tcsh'"),
        (["completion", "bash", "zsh"], "unrecognized arguments: zsh"),
    ],
)
def test_cli_errors(argv: list[str], message: str, capsys) -> None:
    with pytest.raises(SystemExit) as e:
        main(argv)
    assert e.value.code == 2
    out, err = capsys.readouterr()
    assert out == "" and message in err


# --- the shells themselves --------------------------------------------------------------


def _need(shell: str) -> str:
    exe = shutil.which(shell)
    if exe is None:
        pytest.skip(f"{shell} is not installed")
    return exe


def _write(tmp_path: Path, shell: str, text: str) -> Path:
    path = tmp_path / f"hand-script.{shell}"
    path.write_text(text, encoding="utf-8")
    return path


@pytest.mark.parametrize(
    ("shell", "check"),
    [("bash", ["-n"]), ("zsh", ["-n"]), ("fish", ["--no-execute"])],
)
def test_the_shell_parses_the_script(shell, check, scripts, tmp_path) -> None:
    exe = _need(shell)
    path = _write(tmp_path, shell, scripts[shell])
    done = subprocess.run([exe, *check, str(path)], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


def _cases(cmds) -> list[tuple[list[str], list[str] | None]]:
    """(words with the current word last, expected offers or None for file completion)."""
    root = next(c for c in cmds if c.path == ())
    top = [n for n, _ in root.subcommands]
    from hand_script.scripts import load_script_catalog

    tracks = [t.id for t in load_script_catalog().tracks]
    catalog = [s.id for s in load_script_catalog().scripts]
    return [
        (["gly"], [n for n in top if n.startswith("gly")]),
        ([""], top),
        (["glyph-sheet", "--paper", ""], list(paper.PAPERS)),
        (["glyph-sheet", "--pa"], ["--paper"]),
        (["plan", "--format", ""], ["auto", "html", "ical"]),
        (["plan", "--track", ""], tracks),
        (["plan", "--stage", "a"], ["all"]),
        (["log", ""], ["add", "summary", "export", "import", "merge", "check", "undo", "streak"]),
        (["log", "--file", "x.jsonl", "su"], ["summary"]),
        (["check-interference", "latin", "g"], [s for s in catalog if s.startswith("g")]),
        (["hand-sheet", "a"], ["all"]),
        (["completion", ""], list(SHELLS)),
        (["confusables", "--sheet", "m"], ["minimal-pairs"]),
        (["check-log", ""], None),
        (["glyph-sheet", "--output", ""], None),
    ]


def test_bash_completes(scripts, cmds, tmp_path) -> None:
    exe = _need("bash")
    path = _write(tmp_path, "bash", scripts["bash"])
    for words, expected in _cases(cmds):
        line = ["hand-script", *words]
        code = (
            f'source "{path}"; COMP_WORDS=("$@"); COMP_CWORD=$(( $# - 1 )); _hand_script; '
            'printf "%s\\n" "${COMPREPLY[@]}"'
        )
        done = subprocess.run(
            [exe, "-c", code, "_", *line], capture_output=True, text=True, check=True
        )
        got = [w for w in done.stdout.splitlines() if w]
        assert got == (expected or []), (words, got)
    # COMP_WORDBREAKS splits --paper=let into --paper, =, let.
    code = (
        f'source "{path}"; COMP_WORDS=(hand-script sheets --paper = let); COMP_CWORD=4; '
        '_hand_script; printf "%s\\n" "${COMPREPLY[@]}"'
    )
    done = subprocess.run([exe, "-c", code], capture_output=True, text=True, check=True)
    assert done.stdout.split() == ["letter"]


def test_fish_completes(scripts, cmds, tmp_path) -> None:
    exe = _need("fish")
    path = _write(tmp_path, "fish", scripts["fish"])
    for words, expected in _cases(cmds):
        line = " ".join(["hand-script", *words])
        done = subprocess.run(
            [exe, "--no-config", "-c", f"source '{path}'; complete -C '{line}'"],
            capture_output=True,
            text=True,
            cwd=tmp_path,
            check=True,
        )
        got = [w.split("\t")[0] for w in done.stdout.splitlines()]
        if expected is None:
            assert got == [path.name], (words, got)  # the folder's one file
        else:
            assert sorted(got) == sorted(expected), (words, got)
    done = subprocess.run(
        [exe, "--no-config", "-c", f"source '{path}'; complete -C 'hand-script sheets --paper='"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert sorted(done.stdout.split()) == ["--paper=a4", "--paper=letter"]


ZSH_STUBS = r"""
compdef() { :; }
compset() { :; }
compadd() { [[ $1 == -a ]] && print -rl -- "${(@P)2}"; }
_describe() {
    local name=${@[-1]}; local -a items; items=("${(@P)name}")
    print -rl -- "${items[@]%%:*}"
}
_files() { print -r -- FILES; }
"""


def test_zsh_completes(scripts, cmds, tmp_path) -> None:
    exe = _need("zsh")
    path = _write(tmp_path, "zsh", scripts["zsh"])
    for words, expected in _cases(cmds):
        line = ["hand-script", *words]
        code = f'{ZSH_STUBS}\nsource "{path}"; words=("$@"); CURRENT=$#; _hand-script'
        done = subprocess.run(
            [exe, "-f", "-c", code, "_", *line], capture_output=True, text=True, check=True
        )
        got = [w for w in done.stdout.splitlines() if w]
        if expected is None:
            assert got == ["FILES"], (words, got)
        else:
            # compadd/_describe receive every candidate; zsh filters by the prefix itself.
            prefix = words[-1]
            assert [w for w in got if w.startswith(prefix)] == expected, (words, got)


def test_zsh_autoload_completes_every_time_and_source_registers(scripts, tmp_path) -> None:
    exe = _need("zsh")
    fpath = tmp_path / "zfunc"
    fpath.mkdir()
    (fpath / "_hand-script").write_text(scripts["zsh"], encoding="utf-8")
    code = (
        f"{ZSH_STUBS}\ncompdef() {{ print -r -- COMPDEF $@; }}\n"
        f"fpath=({fpath} $fpath); autoload -Uz _hand-script\n"
        'words=(hand-script plan --stage ""); CURRENT=4; _hand-script\n'
        'words=(hand-script completion ""); CURRENT=3; _hand-script\n'
    )
    done = subprocess.run([exe, "-f", "-c", code], capture_output=True, text=True, check=True)
    stages = load_stages()
    assert done.stdout.split() == [*stages, "all", *SHELLS]

    sourced = _write(tmp_path, "zsh", scripts["zsh"])
    code = f'{ZSH_STUBS}\ncompdef() {{ print -r -- COMPDEF $@; }}\nsource "{sourced}"'
    done = subprocess.run([exe, "-f", "-c", code], capture_output=True, text=True, check=True)
    assert done.stdout.split() == ["COMPDEF", "_hand-script", "hand-script"]


def load_stages() -> list[str]:
    from hand_script.curriculum import load_linguistics_canon

    return list(load_linguistics_canon().stages)


def test_concept_sheet_script_offers_the_scripts_that_have_concepts() -> None:
    from hand_script.concepts import scripts_with_concepts

    out = completion.script("bash")
    assert completion.REGISTRY_ARGUMENTS[(("concept-sheet",), "script")][0] == "concept-scripts"
    assert " ".join(scripts_with_concepts()) in out
