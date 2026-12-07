"""One checked Python support policy, and the built-archive compatibility smoke check.

``.github/python-support.json`` is the policy. The drift tests tie it to ``requires-python``,
the Ruff and Mypy targets, the README and docs statements and the CI workflow; the smoke
tests run ``tools/python_support.py`` against freshly built archives and check that each
kind of failure is labelled with its phase.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "python_support", ROOT / "tools" / "python_support.py"
)
python_support = importlib.util.module_from_spec(_spec)
sys.modules["python_support"] = python_support
_spec.loader.exec_module(python_support)

POLICY = json.loads((ROOT / ".github" / "python-support.json").read_text(encoding="utf-8"))
PYPROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
CI = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
README = (ROOT / "README.md").read_text(encoding="utf-8")


def _tuple(version: str) -> tuple[int, int]:
    major, minor = version.split(".")
    return int(major), int(minor)


def _floor() -> str:
    spec = POLICY["requires_python"]
    match = re.fullmatch(r">=(\d+\.\d+)", spec)
    assert match, f"policy requires_python must be a single >=X.Y floor, got {spec!r}"
    return match.group(1)


def _english_list(versions: list[str]) -> str:
    return f"{', '.join(versions[:-1])} and {versions[-1]}"


def test_policy_is_well_formed() -> None:
    versions = POLICY["versions"]
    assert versions == sorted(versions, key=_tuple)
    assert len(set(versions)) == len(versions)
    assert all(re.fullmatch(r"3\.\d+", v) for v in versions)
    assert versions[0] == _floor(), "the lowest tested version is the declared floor"


def test_project_metadata_follows_the_policy() -> None:
    assert PYPROJECT["project"]["requires-python"] == POLICY["requires_python"]
    classifiers = [c for c in PYPROJECT["project"].get("classifiers", []) if "Python ::" in c]
    for classifier in classifiers:
        match = re.fullmatch(r"Programming Language :: Python :: (3\.\d+)", classifier)
        if match:
            assert match.group(1) in POLICY["versions"], classifier


def test_static_analysis_targets_the_floor() -> None:
    floor = _floor()
    assert PYPROJECT["tool"]["mypy"]["python_version"] == floor
    assert PYPROJECT["tool"]["ruff"]["target-version"] == "py" + floor.replace(".", "")


def test_readme_and_docs_state_the_range() -> None:
    floor = _floor()
    assert f"Python (`>={floor}`)" in README
    assert f"Python {_english_list(POLICY['versions'])} test matrix" in README
    assert f"(Python {floor}, `strict`" in README
    assert f"Python {floor} or newer" in (ROOT / "docs" / "GETTING-STARTED.md").read_text(
        encoding="utf-8"
    )


def test_workflow_matrix_reads_the_policy_not_a_literal() -> None:
    assert "tools/python_support.py matrix" in CI
    assert "fromJSON(needs.policy.outputs.versions)" in CI
    for path in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"python-version:\s*\[", text), f"{path.name}: literal version list"
    assert re.search(r"^  compat:\n(?:.*\n)*?    needs: policy", CI, re.M)


def test_policy_matrix_output(capsys: pytest.CaptureFixture[str]) -> None:
    assert python_support.main(["matrix"]) == 0
    assert json.loads(capsys.readouterr().out) == POLICY["versions"]
    assert python_support.main(["matrix", "--lines"]) == 0
    assert capsys.readouterr().out.split() == POLICY["versions"]


@pytest.fixture(scope="module")
def dist(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("dist")
    python_support.build(out)
    return out


def test_smoke_passes_on_the_running_interpreter(
    dist: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert python_support.smoke(sys.executable, dist, keep_going=False) == 0
    out = capsys.readouterr().out
    assert "ok: wheel" in out
    assert "ok: sdist" in out


def test_missing_archives_are_a_build_failure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert python_support.smoke(sys.executable, tmp_path, keep_going=False) == 1
    assert "INCOMPATIBLE-BUILD" in capsys.readouterr().err


def test_unusable_interpreter_is_an_install_failure(
    dist: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert python_support.smoke(str(tmp_path / "no-python"), dist, keep_going=True) == 1
    err = capsys.readouterr().err
    assert err.count("INCOMPATIBLE-INSTALL") == 2


def test_corrupt_archive_is_an_install_failure(dist: Path, tmp_path: Path) -> None:
    broken = tmp_path / "broken"
    broken.mkdir()
    wheel, sdist = python_support.find_archives(dist)
    shutil.copy(sdist, broken / sdist.name)
    (broken / wheel.name).write_bytes(b"not a zip")
    with pytest.raises(python_support.Failure) as caught:
        python_support.smoke_one("wheel", broken / wheel.name, sys.executable, tmp_path)
    assert caught.value.phase == "INSTALL"


def test_metadata_disagreeing_with_the_policy_is_labelled(
    dist: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    wheel, _ = python_support.find_archives(dist)
    changed = {**POLICY, "requires_python": ">=3.12"}
    monkeypatch.setattr(python_support, "load_policy", lambda: changed)
    with pytest.raises(python_support.Failure) as caught:
        python_support.smoke_one("wheel", wheel, sys.executable, tmp_path)
    assert caught.value.phase == "METADATA"
    assert "Requires-Python" in str(caught.value)


def test_version_outside_the_policy_is_a_metadata_failure(
    dist: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    wheel, _ = python_support.find_archives(dist)
    monkeypatch.setattr(python_support, "load_policy", lambda: {**POLICY, "versions": ["2.7"]})
    with pytest.raises(python_support.Failure) as caught:
        python_support.smoke_one("wheel", wheel, sys.executable, tmp_path)
    assert caught.value.phase == "METADATA"


def test_runtime_failure_is_labelled(dist: Path, tmp_path: Path) -> None:
    """A wheel that installs but lacks a registry fails in the runtime phase."""
    import zipfile

    wheel, _ = python_support.find_archives(dist)
    hollow = tmp_path / "hollow" / wheel.name
    hollow.parent.mkdir()
    with zipfile.ZipFile(wheel) as src, zipfile.ZipFile(hollow, "w") as dst:
        for item in src.infolist():
            if item.filename.endswith("data/greek.json"):
                continue
            dst.writestr(item, src.read(item.filename))
    with pytest.raises(python_support.Failure) as caught:
        python_support.smoke_one("wheel", hollow, sys.executable, tmp_path)
    assert caught.value.phase == "RUNTIME"


def test_relative_dist_directory_is_resolved(
    dist: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CI passes ``--dist dist``; pip runs elsewhere, so the path must be made absolute."""
    monkeypatch.chdir(dist.parent)
    assert python_support.smoke(sys.executable, Path(dist.name), keep_going=False) == 0


def _job(name: str) -> str:
    match = re.search(rf"^  {name}:\n((?:    .*\n|\n)+)", CI, re.M)
    assert match, name
    return match.group(1)


def test_portable_job_runs_the_offline_subset_on_macos_and_windows() -> None:
    job = _job("portable")
    assert "needs: policy" in job
    assert "os: [macos-latest, windows-latest]" in job
    assert "python-version: ${{ needs.policy.outputs.newest }}" in job
    assert "python tools/python_support.py smoke --interpreter python --dist dist" in job
    for test_file in (
        "test_checksums",
        "test_log",
        "test_log_csv",
        "test_log_merge",
        "test_site_zip",
    ):
        assert f"tests/{test_file}.py" in job


def test_policy_job_publishes_the_newest_supported_version() -> None:
    assert (
        'echo "newest=$(python3 tools/python_support.py matrix --lines | sort -V | tail -n 1)"'
        in CI
    )
    assert "newest: ${{ steps.read.outputs.newest }}" in CI
    newest = max(POLICY["versions"], key=_tuple)
    assert newest == sorted(POLICY["versions"], key=_tuple)[-1]


@pytest.mark.skipif(not hasattr(os, "symlink") or os.name == "nt", reason="needs POSIX symlinks")
def test_smoke_accepts_a_scratch_folder_reached_through_a_symlink(
    dist: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """macOS temp folders live under /var, a link to /private/var; the check must resolve it."""
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real, target_is_directory=True)
    monkeypatch.setenv("TMPDIR", str(link))
    monkeypatch.setattr(tempfile, "tempdir", None)
    assert python_support.smoke(sys.executable, dist, keep_going=False) == 0
