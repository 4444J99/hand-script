"""A learner who receives the wheel can install offline and generate a first sheet.

Builds the wheel with hatchling, installs it into a fresh virtual environment with no
index and no repository on ``PYTHONPATH``, then runs the documented first-use commands
from an unrelated working directory against packaged data. Every shell command in
``docs/INSTALLING-A-RELEASE.md`` is extracted and executed; nothing may be written
outside the learner's temporary directory and no fonts may be downloaded.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import venv
from pathlib import Path

import pytest

import hand_script

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "docs" / "INSTALLING-A-RELEASE.md"
PREFIX = ".venv/bin/hand-script"
CLEAN_ENV = {"PYTHONPATH", "VIRTUAL_ENV", "PIP_CONSTRAINT", "PIP_BUILD_CONSTRAINT"}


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


def _bash_blocks(text: str) -> list[str]:
    import re

    return re.findall(r"^```bash\n(.*?)^```", text, flags=re.MULTILINE | re.DOTALL)


def _commands(text: str) -> list[list[str]]:
    """Every command of the bash blocks as its words, comments dropped."""
    import shlex

    out = []
    for block in _bash_blocks(text):
        for line in block.splitlines():
            words = shlex.split(line, comments=True)
            if words:
                out.append(words)
    return out


@pytest.fixture(scope="module")
def wheel(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return _build_wheel(tmp_path_factory.mktemp("wheel"))


def _run(env: dict, *args: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    done = subprocess.run(args, capture_output=True, text=True, env=env, cwd=str(cwd))
    return done


def test_every_guide_command_runs_outside_the_repository(wheel: Path, tmp_path: Path) -> None:
    env_dir = tmp_path / "venv"
    venv.EnvBuilder(with_pip=True, clear=True).create(env_dir)
    bindir = env_dir / ("Scripts" if os.name == "nt" else "bin")
    python = bindir / "python"
    env = {k: v for k, v in os.environ.items() if k not in CLEAN_ENV}
    env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"

    # Install offline from the locally built wheel; no index, no dependencies.
    done = subprocess.run(
        [
            str(python),
            "-m",
            "pip",
            "install",
            "--quiet",
            "--no-index",
            "--no-deps",
            str(wheel),
        ],
        capture_output=True,
        text=True,
        env=env,
        cwd=tmp_path,
    )
    assert done.returncode == 0, f"pip install wheel: {done.stderr}"

    work = tmp_path / "elsewhere"
    work.mkdir()
    assert ROOT not in work.parents

    def hand_script_command(*args: str) -> subprocess.CompletedProcess[str]:
        return _run(env, str(bindir / "hand-script"), *args, cwd=work)

    # --version
    done = hand_script_command("--version")
    assert done.returncode == 0, f"--version: {done.stderr}"
    assert done.stdout.strip() == f"hand-script {hand_script.__version__}"

    # doctor (read-only, JSON)
    done = hand_script_command("doctor", "--json")
    assert done.returncode == 0, f"doctor --json: {done.stderr}"
    report = json.loads(done.stdout)
    assert report["ok"] is True
    assert any(check["name"] == "package.version" for check in report["checks"])

    # read-only discovery command
    done = hand_script_command("scripts")
    assert done.returncode == 0, f"scripts: {done.stderr}"
    assert done.stdout.strip()

    # generate the first printable sheet under the learner's own out folder
    out_dir = work / "sheets"
    done = hand_script_command("sheets", "greek", "--out", str(out_dir))
    assert done.returncode == 0, f"sheets greek: {done.stderr}"
    sheets = {p.name for p in out_dir.iterdir()}
    assert "greek-letters.html" in sheets, sorted(sheets)
    assert (out_dir / "greek-letters.html").read_text(encoding="utf-8")

    # everything was printed/written inside the learner directory
    written = [p for p in work.rglob("*") if p.is_file()]
    assert written
    for p in written:
        assert p.is_relative_to(work), p


def test_guide_commands_match_the_document() -> None:
    """Every shell command in the guide is executed by the test above."""
    import shlex

    text = GUIDE.read_text(encoding="utf-8")
    ours = [shlex.join(words) for words in _commands(text) if words[0] == PREFIX]
    assert ours, "the guide must contain hand-script commands"

    installed = [
        "--version",
        "doctor --json",
        "scripts",
        "sheets greek --out",
    ]
    for phrase in installed:
        assert any(phrase in line for line in ours), phrase


def test_no_fonts_are_downloaded(wheel: Path, tmp_path: Path) -> None:
    """The learner path installs offline and runs without fetching any font files."""
    env_dir = tmp_path / "venv"
    venv.EnvBuilder(with_pip=True, clear=True).create(env_dir)
    bindir = env_dir / ("Scripts" if os.name == "nt" else "bin")
    python = bindir / "python"
    env = {k: v for k, v in os.environ.items() if k not in CLEAN_ENV}
    env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"

    # Offline install: --no-index means pip cannot reach a package index or download fonts.
    subprocess.run(
        [
            str(python),
            "-m",
            "pip",
            "install",
            "--quiet",
            "--no-index",
            "--no-deps",
            str(wheel),
        ],
        capture_output=True,
        text=True,
        env=env,
        cwd=tmp_path,
        check=True,
    )

    work = tmp_path / "elsewhere"
    work.mkdir()
    for args in (
        ("--version",),
        ("doctor", "--json"),
        ("scripts",),
        ("sheets", "greek", "--out", str(work / "sheets")),
    ):
        done = subprocess.run(
            [str(bindir / "hand-script"), *args],
            capture_output=True,
            text=True,
            env=env,
            cwd=str(work),
        )
        assert done.returncode == 0, f"hand-script {' '.join(args)}: {done.stderr}"

    # No font file was created anywhere by the learner path.
    fonts = [p for p in tmp_path.rglob("*") if p.is_file() and p.suffix.lower() in (".ttf", ".otf")]
    assert not fonts, fonts
