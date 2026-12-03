"""Release artifacts carry everything installed commands need, and nothing generated.

The wheel and sdist are built from the working tree with the project's own build
backend (hatchling, installed by the ``dev`` extra), in-process and offline. Each
is installed into a fresh virtual environment with no index and exercised from a
folder outside the repository, so missing packaged data fails here rather than for
a learner.
"""

from __future__ import annotations

import configparser
import json
import os
import subprocess
import sys
import tarfile
import tomllib
import venv
import zipfile
from email.parser import HeaderParser
from pathlib import Path

import hatchling
import pytest

import hand_script
from hand_script import completion, reading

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


def _build_sdist(out: Path) -> Path:
    """Build the sdist with hatchling's PEP 517 hook, run in the project root."""
    code = "import sys, hatchling.build; print(hatchling.build.build_sdist(sys.argv[1]))"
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


@pytest.fixture(scope="module")
def sdist(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return _build_sdist(tmp_path_factory.mktemp("sdist"))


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

    assert entry_points["console_scripts"]["hand-script"] == "hand_script.launcher:main"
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


def test_sdist_contents_and_reproducibility(sdist: Path, tmp_path: Path) -> None:
    """The reproducible source archive is an allowlist of redistributable inputs."""
    prefix = f"hand_script-{hand_script.__version__}/"
    expected = {
        "CHANGELOG.md",
        ".gitignore",
        "README.md",
        "pyproject.toml",
        "PKG-INFO",
        *(p.relative_to(ROOT).as_posix() for p in PACKAGE.glob("*.py")),
        *(p.relative_to(ROOT).as_posix() for p in DATA.rglob("*") if p.is_file()),
    }
    with tarfile.open(sdist, "r:gz") as archive:
        members = archive.getmembers()
        assert all(member.name.startswith(prefix) for member in members)
        files = {member.name.removeprefix(prefix) for member in members if member.isfile()}

    assert files == expected, f"unexpected sdist contents: {sorted(files ^ expected)}"
    assert "README.md" in files
    assert any(name.startswith("src/hand_script/data/licenses/") for name in files)
    assert {p.relative_to(ROOT).as_posix() for p in PACKAGE.glob("*.py")} <= files
    forbidden_parts = {"__pycache__", ".pytest_cache", ".ruff_cache", "fonts", "sheets"}
    assert not [name for name in files if forbidden_parts & set(Path(name).parts)]
    assert not [name for name in files if name.endswith((".log", ".jsonl", ".pyc"))]

    again = _build_sdist(tmp_path)
    assert again.read_bytes() == sdist.read_bytes()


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

    # Completion scripts come from the installed parser and registries, to stdout only.
    for shell in completion.SHELLS:
        assert run("completion", shell).stdout == completion.script(shell)
    assert list(work.iterdir()) == []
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


def test_installed_sdist_runs_outside_the_repository(sdist: Path, tmp_path: Path) -> None:
    """Install the sdist offline, then exercise its entry point and packaged data."""
    env_dir = tmp_path / "venv"
    # The already-installed build requirements remain visible, while hand_script itself
    # is installed afresh. --no-build-isolation guarantees pip cannot contact an index.
    venv.EnvBuilder(with_pip=True, clear=True).create(env_dir)
    bindir = env_dir / ("Scripts" if os.name == "nt" else "bin")
    python = bindir / "python"
    env = {k: v for k, v in os.environ.items() if k not in {"PYTHONPATH", "VIRTUAL_ENV"}}
    env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
    site_packages = subprocess.run(
        [str(python), "-c", "import site; print(site.getsitepackages()[0])"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    # Make the gate's already-installed build requirements available without asking
    # pip to resolve or download them. The installed hand_script package still lives
    # in, and takes precedence from, this new environment's site-packages directory.
    (Path(site_packages) / "build-requirements.pth").write_text(
        str(Path(hatchling.__file__).resolve().parents[1]) + "\n", encoding="utf-8"
    )
    subprocess.run(
        [
            str(python),
            "-m",
            "pip",
            "install",
            "--quiet",
            "--no-build-isolation",
            "--no-deps",
            "--no-index",
            str(sdist),
        ],
        check=True,
        env=env,
        cwd=tmp_path,
    )

    work = tmp_path / "elsewhere"
    work.mkdir()
    command = bindir / "hand-script"
    for args in (("--help",), ("conventions", "greek", "--json")):
        done = subprocess.run(
            [str(command), *args], capture_output=True, text=True, env=env, cwd=work
        )
        assert done.returncode == 0, f"hand-script {' '.join(args)}: {done.stderr}"
        assert done.stdout.strip()

    origin = subprocess.run(
        [str(python), "-c", "import hand_script; print(hand_script.__file__)"],
        capture_output=True,
        text=True,
        check=True,
        env=env,
        cwd=work,
    ).stdout.strip()
    assert Path(origin).is_relative_to(env_dir), origin
