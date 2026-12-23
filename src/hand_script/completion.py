"""Shell completion scripts (bash, zsh, fish) derived from the CLI's own parser.

``hand-script completion SHELL`` prints a script to stdout; nothing is installed and no
shell configuration is touched. The script is generated on every call from two
authoritative places, so it cannot drift from the program:

- the ``argparse`` parser of :func:`hand_script.cli.build_parser`: every public
  subcommand (at every level), every option and whether it takes a value, and every
  ``choices`` list (paper sizes, output formats, sheet kinds, risk levels, shells);
- the packaged registries, for arguments whose valid values are registry IDs rather
  than parser choices (:data:`REGISTRY_ARGUMENTS`): script IDs from the script catalog,
  sequencing tracks, canon stages and subfields, alphabet data IDs, hands, script
  families, concept clusters, and the languages with a founding text.

Hidden parser details are left out: arguments and subcommands whose help is
``argparse.SUPPRESS``, subcommand aliases, and subcommands or options marked
deprecated. Everything else (paths, dates, numbers, free text) is left to the shell's
own file completion. The output is a pure function of the parser and the registries,
so two runs produce the same bytes.
"""

from __future__ import annotations

import argparse
import re
from collections.abc import Callable
from dataclasses import dataclass

SHELLS = ("bash", "zsh", "fish")
PROG = "hand-script"

# A completion value is written into shell source unquoted inside word lists, so it is
# restricted to characters no shell treats specially.
_SAFE_VALUE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+:/-]*$")


class CompletionError(ValueError):
    """The parser or a registry holds something no completion script can carry safely."""


# --- registry sources -----------------------------------------------------------------


def _catalog_scripts() -> list[str]:
    from hand_script.scripts import load_script_catalog

    return [s.id for s in load_script_catalog().scripts]


def _tracks() -> list[str]:
    from hand_script.scripts import load_script_catalog

    return [t.id for t in load_script_catalog().tracks]


def _stages() -> list[str]:
    from hand_script.curriculum import load_linguistics_canon

    return list(load_linguistics_canon().stages)


def _subfields() -> list[str]:
    from hand_script.curriculum import load_linguistics_canon

    return list(load_linguistics_canon().subfields)


def _language_families() -> list[str]:
    from hand_script.curriculum import load_language_map

    return [f.id for f in load_language_map().families]


def _alphabets() -> list[str]:
    from hand_script import scripts

    return list(scripts.available())


def _transliteration_standards() -> list[str]:
    from hand_script import transliterate

    return sorted(transliterate.STANDARDS)


def _reading_scripts() -> list[str]:
    from hand_script import reading

    return list(reading.scripts_with_word_lists())


def _convention_scripts() -> list[str]:
    from hand_script import conventions, scripts

    return [s for s in scripts.available() if conventions.for_script(s) is not None]


def _joined_scripts() -> list[str]:
    from hand_script import joining

    return list(joining.covered())


def _marked_scripts() -> list[str]:
    from hand_script import marks

    return [entry["script"] for entry in marks.load()["scripts"]]


def _hands() -> list[str]:
    from hand_script import hands

    return [h["id"] for h in hands.load_hands()["hands"]]


def _script_families() -> list[str]:
    from hand_script import family_history

    return [f.id for f in family_history.families()]


def _concepts() -> list[str]:
    from hand_script.etymology import load_lexical_network

    return [c.id for c in load_lexical_network().clusters]


def _concept_scripts() -> list[str]:
    from hand_script.concepts import scripts_with_concepts

    return list(scripts_with_concepts())


def _founding_languages() -> list[str]:
    from hand_script.founding import load_founding_texts

    seen: dict[str, None] = {}
    for t in load_founding_texts().texts:
        seen.setdefault(t.language, None)
    return list(seen)


SOURCES: dict[str, Callable[[], list[str]]] = {
    "catalog-scripts": _catalog_scripts,
    "tracks": _tracks,
    "stages": _stages,
    "subfields": _subfields,
    "language-families": _language_families,
    "alphabets": _alphabets,
    "transliteration-standards": _transliteration_standards,
    "reading-scripts": _reading_scripts,
    "convention-scripts": _convention_scripts,
    "joined-scripts": _joined_scripts,
    "marked-scripts": _marked_scripts,
    "hands": _hands,
    "script-families": _script_families,
    "concepts": _concepts,
    "concept-scripts": _concept_scripts,
    "founding-languages": _founding_languages,
}

# (subcommand path, argparse dest) -> (registry source, literal extras the command also
# accepts). Each entry must name an existing argument (tests/test_completion.py checks
# it), so renaming an argument without updating this table fails the test suite.
REGISTRY_ARGUMENTS: dict[tuple[tuple[str, ...], str], tuple[str, tuple[str, ...]]] = {
    (("scripts",), "track"): ("tracks", ()),
    (("check-interference",), "script_ids"): ("catalog-scripts", ()),
    (("languages",), "family"): ("language-families", ()),
    (("languages",), "script"): ("catalog-scripts", ()),
    (("canon",), "stage"): ("stages", ()),
    (("canon",), "subfield"): ("subfields", ()),
    (("network",), "cluster"): ("concepts", ()),
    (("plan-session",), "script_id"): ("catalog-scripts", ()),
    (("glyph-sheet",), "script_id"): ("catalog-scripts", ()),
    (("hands",), "hand"): ("hands", ()),
    (("hand-sheet",), "hand"): ("hands", ("all",)),
    (("sheets",), "script"): ("alphabets", ("all",)),
    (("rubric",), "script"): ("alphabets", ("all",)),
    (("workbook",), "script"): ("alphabets", ()),
    (("packet",), "script"): ("alphabets", ("all",)),
    (("transliterate",), "script"): ("transliteration-standards", ("all",)),
    (("translate",), "script"): ("alphabets", ()),
    (("vocab",), "script"): ("alphabets", ()),
    (("reading",), "script"): ("reading-scripts", ("all",)),
    (("confusables",), "script"): ("alphabets", ()),
    (("family-history",), "family"): ("script-families", ("all",)),
    (("plan",), "track"): ("tracks", ()),
    (("plan",), "stage"): ("stages", ("all",)),
    (("next",), "track"): ("tracks", ()),
    (("today",), "track"): ("tracks", ()),
    (("today",), "stage"): ("stages", ("all",)),
    (("concept",), "concept"): ("concepts", ()),
    (("concept-sheet",), "concept"): ("concepts", ()),
    (("concept-sheet",), "script"): ("concept-scripts", ()),
    (("founding-texts",), "language"): ("founding-languages", ()),
    (("founding",), "language"): ("founding-languages", ()),
    (("resources",), "script"): ("catalog-scripts", ()),
    (("conventions",), "script"): ("convention-scripts", ()),
    (("joining",), "script"): ("joined-scripts", ()),
    (("marks",), "script"): ("marked-scripts", ()),
    (("lookalikes",), "script_ids"): ("catalog-scripts", ()),
    (("do-not-confuse",), "script_ids"): ("catalog-scripts", ()),
    (("compare",), "script_ids"): ("catalog-scripts", ()),
    (("paper",), "script"): ("catalog-scripts", ()),
    (("cards",), "script"): ("alphabets", ()),
    (("cheatsheet",), "script"): ("alphabets", ()),
    (("stills",), "script"): ("alphabets", ()),
}


# --- the parser as data -----------------------------------------------------------------


@dataclass(frozen=True)
class Option:
    flags: tuple[str, ...]
    help: str
    takes_value: bool
    values: tuple[str, ...]


@dataclass(frozen=True)
class Positional:
    dest: str
    variadic: bool
    values: tuple[str, ...]


@dataclass(frozen=True)
class Command:
    path: tuple[str, ...]
    subcommands: tuple[tuple[str, str], ...]  # (name, help)
    options: tuple[Option, ...]
    positionals: tuple[Positional, ...]

    @property
    def key(self) -> str:
        return " ".join(self.path)


def _hidden(action: argparse.Action) -> bool:
    return action.help == argparse.SUPPRESS or bool(getattr(action, "deprecated", False))


def _help(text: str | None) -> str:
    if not text or text == argparse.SUPPRESS:
        return ""
    return " ".join(text.replace("%%", "%").split())


def _checked(values: list[str] | tuple[str, ...], where: str) -> tuple[str, ...]:
    out: list[str] = []
    for v in values:
        v = str(v)
        if not _SAFE_VALUE.match(v):
            raise CompletionError(f"{where}: value {v!r} cannot be written into a shell script")
        if v not in out:
            out.append(v)
    return tuple(out)


def _values(
    path: tuple[str, ...], action: argparse.Action, cache: dict[str, list[str]]
) -> tuple[str, ...]:
    where = f"{PROG} {' '.join(path)} {action.dest}".replace("  ", " ")
    if action.choices is not None and not isinstance(action.choices, dict):
        return _checked(list(action.choices), where)
    entry = REGISTRY_ARGUMENTS.get((path, action.dest))
    if entry is None:
        return ()
    source, extras = entry
    if source not in cache:
        cache[source] = SOURCES[source]()
    return _checked([*cache[source], *extras], where)


def commands(parser: argparse.ArgumentParser) -> list[Command]:
    """Every public command of ``parser`` (the root first, path ``()``), depth first."""
    cache: dict[str, list[str]] = {}
    found: list[Command] = []

    def walk(p: argparse.ArgumentParser, path: tuple[str, ...]) -> None:
        options: list[Option] = []
        positionals: list[Positional] = []
        subs: list[tuple[str, str]] = []
        children: list[tuple[str, argparse.ArgumentParser]] = []
        for action in p._actions:
            if isinstance(action, argparse._SubParsersAction):
                deprecated: set[str] = getattr(action, "_deprecated", set())
                for pseudo in action._choices_actions:
                    name = pseudo.dest
                    if pseudo.help == argparse.SUPPRESS or name in deprecated:
                        continue
                    subs.append((name, _help(pseudo.help)))
                    children.append((name, action.choices[name]))
                continue
            if _hidden(action):
                continue
            if action.option_strings:
                options.append(
                    Option(
                        flags=tuple(action.option_strings),
                        help=_help(action.help),
                        takes_value=action.nargs != 0,
                        values=_values(path, action, cache),
                    )
                )
            else:
                positionals.append(
                    Positional(
                        dest=action.dest,
                        variadic=action.nargs in ("*", "+", argparse.REMAINDER),
                        values=_values(path, action, cache),
                    )
                )
        found.append(Command(path, tuple(subs), tuple(options), tuple(positionals)))
        for name, child in children:
            walk(child, (*path, name))

    walk(parser, ())
    for (path, dest), (source, _) in REGISTRY_ARGUMENTS.items():
        if source not in SOURCES:
            raise CompletionError(f"unknown registry source {source!r} for {path} {dest}")
    return found


# --- shell quoting ----------------------------------------------------------------------


def _sq(text: str) -> str:
    """Single-quote for bash and zsh."""
    return "'" + text.replace("'", "'\\''") + "'"


def _fish_q(text: str) -> str:
    return "'" + text.replace("\\", "\\\\").replace("'", "\\'") + "'"


def _words(values: tuple[str, ...] | list[str]) -> str:
    return " ".join(values)


def _positional_tests(cmd: Command, shell: str) -> list[tuple[str, tuple[str, ...]]]:
    """(numeric test on the positional index, values) for each positional with values."""
    tests = []
    for i, pos in enumerate(cmd.positionals):
        if not pos.values:
            continue
        if shell == "fish":
            test = f"test $argv[2] -ge {i}" if pos.variadic else f"test $argv[2] -eq {i}"
        else:
            test = f'[ "$2" -ge {i} ]' if pos.variadic else f'[ "$2" -eq {i} ]'
        tests.append((test, pos.values))
    return tests


HEADER = (
    "# {shell} completion for {prog}, generated by `{prog} completion {shell}`.\n"
    '# Regenerate it after upgrading {prog}; see README, "Shell completion".\n'
)


# --- bash ---------------------------------------------------------------------------------


def _bash(cmds: list[Command]) -> str:
    out = [HEADER.format(shell="bash", prog=PROG)]
    out.append('_hand_script_subcommands() {\n    case "$1" in\n')
    for c in cmds:
        if c.subcommands:
            out.append(
                f"        {_sq(c.key)}) echo {_sq(_words([n for n, _ in c.subcommands]))} ;;\n"
            )
    out.append("    esac\n}\n\n")

    out.append('_hand_script_options() {\n    case "$1" in\n')
    for c in cmds:
        flags = [f for o in c.options for f in o.flags]
        if flags:
            out.append(f"        {_sq(c.key)}) echo {_sq(_words(flags))} ;;\n")
    out.append("    esac\n}\n\n")

    value_flags = [
        f"{c.key}|{f}" for c in cmds for o in c.options if o.takes_value for f in o.flags
    ]
    out.append('_hand_script_takes_value() {\n    case "$1|$2" in\n')
    if value_flags:
        out.append("        " + "|".join(_sq(v) for v in value_flags) + ") return 0 ;;\n")
    out.append("    esac\n    return 1\n}\n\n")

    out.append('_hand_script_option_values() {\n    case "$1|$2" in\n')
    for c in cmds:
        for o in c.options:
            if o.values:
                labels = "|".join(_sq(f"{c.key}|{f}") for f in o.flags)
                out.append(f"        {labels}) echo {_sq(_words(o.values))} ;;\n")
    out.append("    esac\n}\n\n")

    out.append('_hand_script_positional_values() {\n    case "$1" in\n')
    for c in cmds:
        tests = _positional_tests(c, "bash")
        if tests:
            chain = "; el".join(f"if {t}; then echo {_sq(_words(v))}" for t, v in tests)
            out.append(f"        {_sq(c.key)}) {chain}; fi ;;\n")
    out.append("    esac\n}\n\n")

    out.append(
        r"""_hand_script() {
    local cur="${COMP_WORDS[COMP_CWORD]}" key="" opt="" npos=0 i=1 w subs vals
    while [ "$i" -lt "$COMP_CWORD" ]; do
        w="${COMP_WORDS[i]}"
        case "$w" in
            -*=*) ;;
            -*)
                if _hand_script_takes_value "$key" "$w"; then
                    if [ "${COMP_WORDS[i+1]}" = "=" ]; then
                        # COMP_WORDBREAKS split --opt=value into --opt, =, value.
                        if [ $((i + 2)) -ge "$COMP_CWORD" ]; then
                            opt="$w"
                        fi
                        i=$((i + 1))
                    elif [ $((i + 1)) -eq "$COMP_CWORD" ]; then
                        opt="$w"
                    fi
                    i=$((i + 1))
                fi
                ;;
            *)
                subs=" $(_hand_script_subcommands "$key") "
                if [ "$npos" -eq 0 ] && [[ "$subs" == *" $w "* ]]; then
                    key="${key:+$key }$w"
                else
                    npos=$((npos + 1))
                fi
                ;;
        esac
        i=$((i + 1))
    done
    [ "$cur" = "=" ] && cur=""
    COMPREPLY=()
    if [ -n "$opt" ]; then
        vals="$(_hand_script_option_values "$key" "$opt")"
        if [ -n "$vals" ]; then
            compopt +o default 2>/dev/null
            COMPREPLY=($(compgen -W "$vals" -- "$cur"))
        fi
        return 0
    fi
    if [[ "$cur" == -* ]]; then
        compopt +o default 2>/dev/null
        COMPREPLY=($(compgen -W "$(_hand_script_options "$key")" -- "$cur"))
        return 0
    fi
    subs="$(_hand_script_subcommands "$key")"
    if [ -n "$subs" ] && [ "$npos" -eq 0 ]; then
        compopt +o default 2>/dev/null
        COMPREPLY=($(compgen -W "$subs" -- "$cur"))
        return 0
    fi
    vals="$(_hand_script_positional_values "$key" "$npos")"
    if [ -n "$vals" ]; then
        compopt +o default 2>/dev/null
        COMPREPLY=($(compgen -W "$vals" -- "$cur"))
    fi
    return 0
}

complete -o default -F _hand_script hand-script
"""
    )
    return "".join(out)


# --- zsh ------------------------------------------------------------------------------------


def _zsh(cmds: list[Command]) -> str:
    out = ["#compdef hand-script\n", HEADER.format(shell="zsh", prog=PROG), "\n"]
    out.append('_hand_script_subcommands() {\n    case "$1" in\n')
    for c in cmds:
        if c.subcommands:
            items = " ".join(_sq(f"{n}:{h}" if h else n) for n, h in c.subcommands)
            out.append(f"        {_sq(c.key)}) reply=({items}) ;;\n")
    out.append("        *) reply=() ;;\n    esac\n}\n\n")

    out.append('_hand_script_options() {\n    case "$1" in\n')
    for c in cmds:
        items = " ".join(_sq(f"{f}:{o.help}" if o.help else f) for o in c.options for f in o.flags)
        if items:
            out.append(f"        {_sq(c.key)}) reply=({items}) ;;\n")
    out.append("        *) reply=() ;;\n    esac\n}\n\n")

    value_flags = [
        f"{c.key}|{f}" for c in cmds for o in c.options if o.takes_value for f in o.flags
    ]
    out.append('_hand_script_takes_value() {\n    case "$1|$2" in\n')
    if value_flags:
        out.append("        " + "|".join(_sq(v) for v in value_flags) + ") return 0 ;;\n")
    out.append("    esac\n    return 1\n}\n\n")

    out.append('_hand_script_option_values() {\n    case "$1|$2" in\n')
    for c in cmds:
        for o in c.options:
            if o.values:
                labels = "|".join(_sq(f"{c.key}|{f}") for f in o.flags)
                out.append(f"        {labels}) reply=({_words(o.values)}) ;;\n")
    out.append("        *) reply=() ;;\n    esac\n}\n\n")

    out.append('_hand_script_positional_values() {\n    reply=()\n    case "$1" in\n')
    for c in cmds:
        tests = _positional_tests(c, "zsh")
        if tests:
            chain = "; el".join(f"if {t}; then reply=({_words(v)})" for t, v in tests)
            out.append(f"        {_sq(c.key)}) {chain}; fi ;;\n")
    out.append("    esac\n}\n\n")

    out.append(
        r"""_hand-script() {
    local key="" opt="" cur="${words[CURRENT]}" w
    local -i npos=0 i=2
    local -a reply
    while (( i < CURRENT )); do
        w="${words[i]}"
        case "$w" in
            -*=*) ;;
            -*)
                if _hand_script_takes_value "$key" "$w"; then
                    (( i + 1 == CURRENT )) && opt="$w"
                    (( i++ ))
                fi
                ;;
            *)
                _hand_script_subcommands "$key"
                reply=(${reply%%:*})
                if (( npos == 0 && ${reply[(Ie)$w]} )); then
                    key="${key:+$key }$w"
                else
                    (( npos++ ))
                fi
                ;;
        esac
        (( i++ ))
    done
    if [[ -z "$opt" && "$cur" == -*=* ]]; then
        opt="${cur%%=*}"
        compset -P '*='
    fi
    if [[ -n "$opt" ]]; then
        _hand_script_option_values "$key" "$opt"
        if (( ${#reply} )); then
            compadd -a reply
        else
            _files
        fi
        return
    fi
    if [[ "$cur" == -* ]]; then
        _hand_script_options "$key"
        _describe -t options 'option' reply
        return
    fi
    _hand_script_subcommands "$key"
    if (( npos == 0 && ${#reply} )); then
        _describe -t commands 'hand-script command' reply
        return
    fi
    _hand_script_positional_values "$key" "$npos"
    if (( ${#reply} )); then
        compadd -a reply
    else
        _files
    fi
}

# Autoloaded from $fpath (file _hand-script), the definition above replaces this file's
# body and completes now; sourced, it registers itself instead.
if [[ "${funcstack[1]}" == _hand-script ]]; then
    _hand-script "$@"
else
    compdef _hand-script hand-script
fi
"""
    )
    return "".join(out)


# --- fish ----------------------------------------------------------------------------------


def _fish(cmds: list[Command]) -> str:
    out = [HEADER.format(shell="fish", prog=PROG), "\n"]
    out.append('function __hand_script_subcommands\n    switch "$argv[1]"\n')
    for c in cmds:
        if c.subcommands:
            items = " ".join(_fish_q(f"{n}\t{h}" if h else n) for n, h in c.subcommands)
            out.append(f"        case {_fish_q(c.key)}\n            printf '%s\\n' {items}\n")
    out.append("    end\nend\n\n")

    out.append('function __hand_script_options\n    switch "$argv[1]"\n')
    for c in cmds:
        items = " ".join(
            _fish_q(f"{f}\t{o.help}" if o.help else f) for o in c.options for f in o.flags
        )
        if items:
            out.append(f"        case {_fish_q(c.key)}\n            printf '%s\\n' {items}\n")
    out.append("    end\nend\n\n")

    value_flags = [
        f"{c.key}|{f}" for c in cmds for o in c.options if o.takes_value for f in o.flags
    ]
    out.append('function __hand_script_takes_value\n    switch "$argv[1]|$argv[2]"\n')
    if value_flags:
        out.append("        case " + " ".join(_fish_q(v) for v in value_flags) + "\n")
        out.append("            return 0\n")
    out.append("    end\n    return 1\nend\n\n")

    out.append('function __hand_script_option_values\n    switch "$argv[1]|$argv[2]"\n')
    for c in cmds:
        for o in c.options:
            if o.values:
                labels = " ".join(_fish_q(f"{c.key}|{f}") for f in o.flags)
                out.append(
                    f"        case {labels}\n            printf '%s\\n' {_words(o.values)}\n"
                )
    out.append("    end\nend\n\n")

    out.append('function __hand_script_positional_values\n    switch "$argv[1]"\n')
    for c in cmds:
        tests = _positional_tests(c, "fish")
        if tests:
            out.append(f"        case {_fish_q(c.key)}\n")
            for n, (t, v) in enumerate(tests):
                kw = "if" if n == 0 else "else if"
                out.append(f"            {kw} {t}\n                printf '%s\\n' {_words(v)}\n")
            out.append("            end\n")
    out.append("    end\nend\n\n")

    out.append(
        r"""function __hand_script_complete
    set -l tokens (commandline -opc)
    set -l cur (commandline -ct)
    set -l key ''
    set -l opt ''
    set -l npos 0
    set -l n (count $tokens)
    set -l i 2
    while test $i -le $n
        set -l w $tokens[$i]
        switch $w
            case '-*=*'
            case '-*'
                if __hand_script_takes_value "$key" $w
                    if test $i -eq $n
                        set opt $w
                    end
                    set i (math $i + 1)
                end
            case '*'
                set -l subs (__hand_script_subcommands "$key" | string replace -r '\t.*' '')
                if test $npos -eq 0; and contains -- $w $subs
                    set key (string trim -- "$key $w")
                else
                    set npos (math $npos + 1)
                end
        end
        set i (math $i + 1)
    end
    if test -z "$opt"; and string match -q -- '-*=*' $cur
        set -l flag (string split -m 1 = -- $cur)[1]
        set -l vals (__hand_script_option_values "$key" $flag)
        if count $vals >/dev/null
            printf '%s\n' $flag=$vals
        else
            __fish_complete_path $cur
        end
        return
    end
    if test -n "$opt"
        set -l vals (__hand_script_option_values "$key" $opt)
        if count $vals >/dev/null
            printf '%s\n' $vals
        else
            __fish_complete_path $cur
        end
        return
    end
    if string match -q -- '-*' $cur
        __hand_script_options "$key"
        return
    end
    set -l subs (__hand_script_subcommands "$key")
    if test $npos -eq 0; and count $subs >/dev/null
        printf '%s\n' $subs
        return
    end
    set -l vals (__hand_script_positional_values "$key" $npos)
    if count $vals >/dev/null
        printf '%s\n' $vals
    else
        __fish_complete_path $cur
    end
end

complete -c hand-script -e
complete -c hand-script -f -a '(__hand_script_complete)'
"""
    )
    return "".join(out)


_RENDER = {"bash": _bash, "zsh": _zsh, "fish": _fish}


def script(shell: str, parser: argparse.ArgumentParser | None = None) -> str:
    """The completion script for ``shell`` (one of :data:`SHELLS`)."""
    if shell not in _RENDER:
        raise CompletionError(f"unknown shell {shell!r} (expected one of {', '.join(SHELLS)})")
    if parser is None:
        from hand_script.cli import build_parser

        parser = build_parser()
    return _RENDER[shell](commands(parser))
