"""tools/release_notes.py: the release body built from CHANGELOG.md."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "release_notes.py"
_spec = importlib.util.spec_from_file_location("release_notes", TOOL)
rn = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rn)

CHANGELOG = """# Changelog

## [Unreleased]

### Added

- Newest thing (#3).

## [0.2.0] - 2027-01-05

### Fixed

- A dated fix (#2).

## [0.1.0] - unreleased

The first version.

### Added

- Early thing (#1).

## [0.0.9] - 2026-01-01
"""


def run(tmp_path: Path, *args: str, text: str = CHANGELOG) -> subprocess.CompletedProcess:
    log = tmp_path / "CHANGELOG.md"
    log.write_bytes(text.encode("utf-8"))
    return subprocess.run(
        [sys.executable, str(TOOL), *args, "--changelog", str(log)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_dated_section_with_header(tmp_path: Path) -> None:
    r = run(tmp_path, "0.2.0")
    assert r.returncode == 0, r.stderr
    assert r.stdout.startswith("hand-script 0.2.0\n")
    for name in (
        "hand_script-0.2.0-py3-none-any.whl",
        "hand_script-0.2.0.tar.gz",
        "hand-script-site.zip",
        "SHA256SUMS",
    ):
        assert f"`{name}`" in r.stdout
    assert r.stdout.endswith("## Changes\n\n### Fixed\n\n- A dated fix (#2).\n")
    assert "Newest thing" not in r.stdout


def test_undated_version_takes_the_unreleased_section(tmp_path: Path) -> None:
    r = run(tmp_path, "0.1.0")
    assert r.returncode == 0, r.stderr
    assert r.stdout.startswith("hand-script 0.1.0\n")
    assert r.stdout.endswith("## Changes\n\n### Added\n\n- Newest thing (#3).\n")
    assert "Early thing" not in r.stdout


def test_missing_version(tmp_path: Path) -> None:
    r = run(tmp_path, "9.9.9")
    assert r.returncode == 1
    assert r.stdout == ""
    assert "no `## [9.9.9]` section" in r.stderr


def test_empty_section(tmp_path: Path) -> None:
    r = run(tmp_path, "0.0.9")
    assert r.returncode == 1 and r.stdout == ""
    assert "## [0.0.9]" in r.stderr and "empty" in r.stderr
    r = run(tmp_path, "0.1.0", text="## [Unreleased]\n\n\n## [0.1.0] - unreleased\n\ntext\n")
    assert r.returncode == 1 and "## [Unreleased]" in r.stderr and "empty" in r.stderr


def test_undated_without_unreleased_section(tmp_path: Path) -> None:
    r = run(tmp_path, "0.1.0", text="## [0.1.0] - unreleased\n\nx\n")
    assert r.returncode == 1 and "no `## [Unreleased]`" in r.stderr


def test_missing_file(tmp_path: Path) -> None:
    r = subprocess.run(
        [sys.executable, str(TOOL), "0.1.0", "--changelog", str(tmp_path / "nope.md")],
        capture_output=True,
        text=True,
    )
    assert r.returncode == 1 and "cannot read" in r.stderr


def test_deterministic_utf8_lf_even_for_crlf_input(tmp_path: Path) -> None:
    text = CHANGELOG.replace("\n", "\r\n").replace("A dated fix", "A fix — ünï")
    first = subprocess.run(
        [sys.executable, str(TOOL), "0.2.0", "--changelog", str(_write(tmp_path, text))],
        capture_output=True,
    )
    second = subprocess.run(
        [sys.executable, str(TOOL), "0.2.0", "--changelog", str(tmp_path / "CHANGELOG.md")],
        capture_output=True,
    )
    assert first.returncode == 0 and first.stdout == second.stdout
    assert b"\r" not in first.stdout
    assert "A fix — ünï".encode() in first.stdout
    assert first.stdout.endswith(b"\n") and not first.stdout.endswith(b"\n\n")


def _write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "CHANGELOG.md"
    path.write_bytes(text.encode("utf-8"))
    return path


def test_the_real_changelog_gives_notes_for_the_current_version() -> None:
    sys.path.insert(0, str(ROOT / "src"))
    from hand_script import __version__

    out = rn.notes((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), __version__)
    assert out.startswith(f"hand-script {__version__}\n")
    assert out.count("(#") > 5


@pytest.mark.parametrize("bad", ["", "v0.1.0"])
def test_version_must_match_a_heading_exactly(tmp_path: Path, bad: str) -> None:
    assert run(tmp_path, bad or "").returncode == 1
