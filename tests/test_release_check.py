"""The release check (tools/release_check.py): changelog rules and the whole run."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("release_check", ROOT / "tools" / "release_check.py")
rcheck = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rcheck)

GOOD = """# Changelog

## [Unreleased]

### Added

- A thing that continues
  over two lines (#12).
- Another thing (#13, #14).

### Changed

- Altered (#15).

### Fixed

- Mended (#16).

## [0.1.0] - unreleased

### Foundation

- Not checked, and cites nothing.
"""


def _write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "CHANGELOG.md"
    path.write_text(text, encoding="utf-8")
    return path


def test_good_changelog_passes(tmp_path: Path) -> None:
    assert rcheck.check_changelog(_write(tmp_path, GOOD)) == []


def test_missing_pr_number_names_the_line(tmp_path: Path) -> None:
    text = GOOD.replace("- Mended (#16).", "- Mended without a number.")
    line = text.splitlines().index("- Mended without a number.") + 1
    problems = rcheck.check_changelog(_write(tmp_path, text))
    assert problems == [f"CHANGELOG.md:{line}: item cites no pull request as `(#N)`"]


def test_bad_section_order_names_the_line(tmp_path: Path) -> None:
    text = GOOD.replace("### Changed", "### Tmp").replace("### Fixed", "### Changed")
    text = text.replace("### Tmp", "### Fixed")
    line = text.splitlines().index("### Changed") + 1
    problems = rcheck.check_changelog(_write(tmp_path, text))
    assert problems == [
        f"CHANGELOG.md:{line}: section `Changed` is after `Fixed`; "
        "the order is Added / Changed / Fixed / Removed"
    ]


def test_empty_item_and_missing_section(tmp_path: Path) -> None:
    text = GOOD.replace("- Altered (#15).", "- ")
    line = text.splitlines().index("- ") + 1
    assert rcheck.check_changelog(_write(tmp_path, text)) == [f"CHANGELOG.md:{line}: empty item"]
    assert "no `## [Unreleased]`" in rcheck.check_changelog(_write(tmp_path, "# Changelog\n"))[0]


def test_cli_exits_nonzero_and_names_the_line(tmp_path: Path, capsys) -> None:
    text = GOOD.replace("- Mended (#16).", "- Mended without a number.")
    line = text.splitlines().index("- Mended without a number.") + 1
    code = rcheck.main(["--changelog", str(_write(tmp_path, text)), "--skip-artifacts"])
    out = capsys.readouterr().out
    assert code == 1
    assert f"CHANGELOG.md:{line}" in out
    assert "Owner steps remaining" in out
    assert "choose a licence" in out


def test_owner_steps_follow_the_licence() -> None:
    assert "choose a licence" in rcheck.owner_steps("0.1.0", True)
    assert "choose a licence" not in rcheck.owner_steps("0.1.0", False)
    assert rcheck.licence_pending(ROOT / "pyproject.toml") is True


def test_repository_is_ready(capsys) -> None:
    pytest.importorskip("hatchling")
    code = rcheck.main([])
    out = capsys.readouterr().out
    assert code == 0, out
    assert "Agent work for" in out and "done" in out
    assert "tag the release commit" in out
