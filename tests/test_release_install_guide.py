"""A learner who receives the wheel can install offline and generate a first sheet.

Builds the wheel with hatchling, then extracts every ``bash`` command from
``docs/INSTALLING-A-RELEASE.md`` and executes it, in order, in an empty learner folder
outside the repository (the wheel's file name substituted for ``<version>``). Any command
the test does not know how to run is rejected. Every ``hand-script`` process runs under
a guard (a ``sitecustomize`` audit hook) that fails on any network use and records any
write, file creation or removal outside the learner folder, even for a file deleted
before the process exits. The home, cache and temporary directories are isolated too, so
pip's own writes are observed. The ``powershell`` blocks must be the same commands with
Windows program paths.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

import hand_script

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "docs" / "INSTALLING-A-RELEASE.md"
CLEAN_ENV = {"PYTHONPATH", "VIRTUAL_ENV", "PIP_CONSTRAINT", "PIP_BUILD_CONSTRAINT"}

GUARD = '''\
"""Test guard: block the network, log writes outside the learner folder."""
import os
import sys

_LOG = os.open(os.environ["HS_GUARD_LOG"], os.O_WRONLY | os.O_APPEND | os.O_CREAT)
_ALLOWED = os.path.realpath(os.environ["HS_GUARD_ALLOW"])
_WRITE_FLAGS = (
    os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
)


def _outside(path):
    try:
        path = os.path.realpath(os.fsdecode(path))
    except (TypeError, ValueError):
        return False
    if path == os.devnull:
        return False
    return path != _ALLOWED and not path.startswith(_ALLOWED + os.sep)


def _note(kind, detail):
    os.write(_LOG, (kind + " " + str(detail) + "\\n").encode())


def _hook(event, args):
    if event.startswith("socket.") and event in (
        "socket.connect",
        "socket.getaddrinfo",
        "socket.gethostbyname",
        "socket.bind",
    ):
        _note("network", event)
        raise OSError("network is blocked in this test")
    if event == "open":
        path, mode, flags = args
        writes = bool(flags & _WRITE_FLAGS) if isinstance(flags, int) else False
        if isinstance(mode, str) and any(c in mode for c in "wax+"):
            writes = True
        if writes and _outside(path):
            _note("write", path)
    elif event in ("os.mkdir", "os.remove", "os.rmdir", "os.rename"):
        if _outside(args[0]):
            _note(event, args[0])


sys.addaudithook(_hook)
'''


@dataclass
class Session:
    work: Path
    outputs: dict[str, subprocess.CompletedProcess[str]]
    violations: list[str]
    commands: list[list[str]]


def _build_wheel(out: Path) -> Path:
    """Build the wheel with hatchling's PEP 517 hook, run in the project root."""
    code = "import sys, hatchling.build; print(hatchling.build.build_wheel(sys.argv[1]))"
    done = subprocess.run(
        [sys.executable, "-c", code, str(out)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return out / done.stdout.strip().splitlines()[-1]


def _blocks(text: str, lang: str) -> list[str]:
    pattern = r"^```" + lang + r"\n(.*?)^```"
    return re.findall(pattern, text, flags=re.MULTILINE | re.DOTALL)


def _commands(text: str, lang: str) -> list[list[str]]:
    """Every command of the fenced blocks of one language, as words, comments dropped."""
    out = []
    for block in _blocks(text, lang):
        for line in block.splitlines():
            words = shlex.split(line, comments=True, posix=(lang == "bash"))
            if words:
                out.append(words)
    return out


def _as_posix(words: list[str]) -> list[str]:
    """A PowerShell command written as its bash equivalent, for comparison."""
    mapped = [w.replace("\\Scripts\\", "/bin/") for w in words]
    if mapped[:2] == ["py", "-3"]:
        mapped = ["python3", *mapped[2:]]
    return mapped


def _snapshot(*roots: Path) -> dict[str, tuple[int, int]]:
    seen = {}
    for root in roots:
        for p in root.rglob("*"):
            if p.is_file():
                st = p.stat()
                seen[str(p)] = (st.st_size, st.st_mtime_ns)
    return seen


@pytest.fixture(scope="module")
def wheel(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return _build_wheel(tmp_path_factory.mktemp("wheel"))


@pytest.fixture(scope="module")
def session(wheel: Path, tmp_path_factory: pytest.TempPathFactory) -> Session:
    base = tmp_path_factory.mktemp("learner")
    work = base / "elsewhere"
    home = base / "home"
    tmp = base / "tmp"
    guard = base / "guard"
    for d in (work, home, tmp, guard):
        d.mkdir()
    assert ROOT not in work.parents
    (guard / "sitecustomize.py").write_text(GUARD, encoding="utf-8")
    log = base / "guard.log"
    log.write_text("", encoding="utf-8")

    env = {k: v for k, v in os.environ.items() if k not in CLEAN_ENV}
    env.update(
        HOME=str(home),
        USERPROFILE=str(home),
        TMPDIR=str(tmp),
        TEMP=str(tmp),
        TMP=str(tmp),
        XDG_CACHE_HOME=str(home / ".cache"),
        PIP_DISABLE_PIP_VERSION_CHECK="1",
        PIP_NO_INPUT="1",
        PYTHONDONTWRITEBYTECODE="1",
    )
    guarded = {
        **env,
        "PYTHONPATH": str(guard),
        "HS_GUARD_LOG": str(log),
        "HS_GUARD_ALLOW": str(work),
    }

    # The learner holds the wheel in their own folder, under its real file name.
    placed = work / wheel.name
    shutil.copy2(wheel, placed)
    version = hand_script.__version__
    assert f"-{version}-" in wheel.name, wheel.name

    commands = _commands(GUIDE.read_text(encoding="utf-8"), "bash")
    assert commands, "the guide must contain bash commands"
    bindir = "Scripts" if os.name == "nt" else "bin"
    before = _snapshot(home, tmp)
    outputs: dict[str, subprocess.CompletedProcess[str]] = {}
    for words in commands:
        words = [w.replace("<version>", version) for w in words]
        head = words[0]
        if words[:3] == ["python3", "-m", "venv"]:
            argv, run_env = [sys.executable, *words[1:]], env
        elif head in (".venv/bin/pip", ".venv/bin/hand-script"):
            argv = [str(work / ".venv" / bindir / Path(head).name), *words[1:]]
            run_env = guarded if head.endswith("hand-script") else env
        else:
            pytest.fail(f"the guide has a command this test does not execute: {words}")
        done = subprocess.run(argv, capture_output=True, text=True, env=run_env, cwd=work)
        assert done.returncode == 0, f"{shlex.join(words)}: {done.stderr}"
        outputs[shlex.join(words)] = done

    changed = {k for k, v in _snapshot(home, tmp).items() if before.get(k) != v}
    # pip may cache under the isolated home; nothing may land in the temporary directory.
    violations = [ln for ln in log.read_text(encoding="utf-8").splitlines() if ln]
    violations += [f"tmp {p}" for p in sorted(changed) if Path(p).is_relative_to(tmp)]
    return Session(work, outputs, violations, commands)


def _output(session: Session, startswith: str) -> subprocess.CompletedProcess[str]:
    for command, done in session.outputs.items():
        if command.split(" ", 1)[1:] and command.split(" ", 1)[1].startswith(startswith):
            return done
    raise AssertionError(f"guide ran no `{startswith}` command")


def test_every_guide_command_runs_outside_the_repository(session: Session) -> None:
    assert _output(session, "--version").stdout.strip() == f"hand-script {hand_script.__version__}"

    report = json.loads(_output(session, "doctor --json").stdout)
    assert report["ok"] is True
    assert any(check["name"] == "package.version" for check in report["checks"])

    assert _output(session, "scripts").stdout.strip()

    sheets = session.work / "sheets"
    assert (sheets / "greek-letters.html").read_text(encoding="utf-8")
    for name in ("greek-copy", "greek-conventions", "greek-key"):
        assert (sheets / f"{name}.html").is_file(), name


def test_nothing_is_written_outside_the_learner_folder_or_downloaded(session: Session) -> None:
    """The guard saw no network use and no write outside the folder, even transient."""
    assert session.violations == []
    fonts = [
        p
        for p in session.work.parent.rglob("*")
        if p.is_file() and p.suffix.lower() in (".ttf", ".otf")
    ]
    assert not fonts, fonts


def test_the_guard_catches_outside_writes_and_network(tmp_path: Path) -> None:
    """The guard is not vacuous: a transient outside file and a connection are caught."""
    guard, work, outside = tmp_path / "guard", tmp_path / "work", tmp_path / "outside"
    for d in (guard, work, outside):
        d.mkdir()
    (guard / "sitecustomize.py").write_text(GUARD, encoding="utf-8")
    log = tmp_path / "log"
    log.write_text("", encoding="utf-8")
    code = (
        "import os, socket, sys\n"
        f"p = {str(outside / 'transient')!r}\n"
        "open(p, 'w').close(); os.remove(p)\n"
        "try:\n"
        "    socket.create_connection(('127.0.0.1', 9))\n"
        "except OSError:\n"
        "    pass\n"
        f"open({str(work / 'inside')!r}, 'w').close()\n"
    )
    env = {
        **os.environ,
        "PYTHONPATH": str(guard),
        "HS_GUARD_LOG": str(log),
        "HS_GUARD_ALLOW": str(work),
    }
    subprocess.run([sys.executable, "-c", code], env=env, check=True)
    lines = log.read_text(encoding="utf-8").splitlines()
    assert any(ln.startswith("write") and "transient" in ln for ln in lines), lines
    assert any(ln.startswith("network") for ln in lines), lines
    assert not any("inside" in ln for ln in lines), lines


def test_windows_commands_are_the_same_commands() -> None:
    """Each PowerShell block is the bash block with Windows program paths."""
    text = GUIDE.read_text(encoding="utf-8")
    posix = _commands(text, "bash")
    windows = [_as_posix(words) for words in _commands(text, "powershell")]
    assert posix and windows == posix
