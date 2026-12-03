"""The wheel carries everything the installed commands need, and its version is the package's.

The wheel is built from the working tree with the project's own build backend
(hatchling, installed by the ``dev`` extra), in-process and offline. The second
test installs that wheel into a fresh virtual environment with ``--no-deps
--no-index`` and runs the console script from a folder outside the repository,
so a data file missing from the wheel fails here rather than for a learner.
"""

from __future__ import annotations

import configparser
import json
import os
import subprocess
import sys
import tomllib
import venv
import zipfile
from email.parser import HeaderParser
from pathlib import Path

import pytest

import hand_script
from hand_script import reading

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "src" / "hand_script"
DATA = PACKAGE / "data"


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


@pytest.fixture(scope="module")
def wheel(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return _build_wheel(tmp_path_factory.mktemp("wheel"))


def _dist_info(names: list[str], leaf: str) -> str:
    found = [n for n in names if n.endswith(f".dist-info/{leaf}") and n.count("/") == 1]
    assert len(found) == 1, f"expected one {leaf} in the wheel, found {found}"
    return found[0]


def test_version_has_one_source() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert "version" not in project["project"], "pyproject.toml must not state the version"
    assert "version" in project["project"]["dynamic"]
    assert project["tool"]["hatch"]["version"]["path"] == "src/hand_script/__init__.py"
    assert "hatchling" in " ".join(project["project"]["optional-dependencies"]["dev"])


def test_wheel_contents_entry_point_and_version(wheel: Path) -> None:
    with zipfile.ZipFile(wheel) as zf:
        names = zf.namelist()
        metadata = HeaderParser().parsestr(zf.read(_dist_info(names, "METADATA")).decode())
        entry_points = configparser.ConfigParser()
        entry_points.read_string(zf.read(_dist_info(names, "entry_points.txt")).decode())

    data_files = sorted(
        p.relative_to(PACKAGE.parent).as_posix() for p in DATA.rglob("*") if p.is_file()
    )
    assert any(f.startswith("hand_script/data/licenses/") for f in data_files)
    missing = [f for f in data_files if f not in names]
    assert not missing, f"data files missing from the wheel: {missing}"

    modules = sorted(p.relative_to(PACKAGE.parent).as_posix() for p in PACKAGE.glob("*.py"))
    assert not [m for m in modules if m not in names]

    assert entry_points["console_scripts"]["hand-script"] == "hand_script.cli:main"
    assert metadata["Name"] == "hand-script"
    assert metadata["Version"] == hand_script.__version__
    assert wheel.name == f"hand_script-{hand_script.__version__}-py3-none-any.whl"

    cli = subprocess.run(
        [sys.executable, "-m", "hand_script", "--version"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert cli.stdout.strip() == f"hand-script {metadata['Version']}"


def test_wheel_builds_byte_identical(wheel: Path, tmp_path: Path) -> None:
    again = _build_wheel(tmp_path)
    assert again.read_bytes() == wheel.read_bytes()


def test_installed_wheel_runs_outside_the_repository(wheel: Path, tmp_path: Path) -> None:
    env_dir = tmp_path / "venv"
    venv.EnvBuilder(with_pip=True, clear=True).create(env_dir)
    bindir = env_dir / ("Scripts" if os.name == "nt" else "bin")
    python = bindir / "python"
    env = {k: v for k, v in os.environ.items() if k not in {"PYTHONPATH", "VIRTUAL_ENV"}}
    env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
    subprocess.run(
        [str(python), "-m", "pip", "install", "--quiet", "--no-deps", "--no-index", str(wheel)],
        check=True,
        env=env,
        cwd=tmp_path,
    )

    work = tmp_path / "elsewhere"
    work.mkdir()
    assert ROOT not in work.parents

    def run(*args: str) -> subprocess.CompletedProcess[str]:
        done = subprocess.run(
            [str(bindir / "hand-script"), *args],
            capture_output=True,
            text=True,
            env=env,
            cwd=work,
        )
        assert done.returncode == 0, f"hand-script {' '.join(args)}: {done.stderr}"
        return done

    origin = subprocess.run(
        [str(python), "-c", "import hand_script; print(hand_script.__file__)"],
        capture_output=True,
        text=True,
        check=True,
        env=env,
        cwd=work,
    ).stdout.strip()
    assert Path(origin).is_relative_to(env_dir), origin

    assert run("--version").stdout.strip() == f"hand-script {hand_script.__version__}"

    doctor_report = json.loads(run("doctor", "--json", "--output-dir", str(work)).stdout)
    assert doctor_report["ok"] is True
    assert "registry.greek" in {check["name"] for check in doctor_report["checks"]}

    run("sheets", "greek", "--out", str(work / "sheets"))
    sheets = {p.name for p in (work / "sheets").iterdir()}
    expected = {f"greek-{kind}.html" for kind in ("letters", "copy", "conventions", "key")}
    assert expected <= sheets, sorted(expected - sheets)

    run("reading", "all", "--out", str(work / "reading"))
    pages = {p.name for p in (work / "reading").iterdir()}
    assert pages == {f"{sid}-reading.html" for sid in reading.scripts_with_word_lists()}
    assert all((work / "reading" / name).stat().st_size > 0 for name in pages)
