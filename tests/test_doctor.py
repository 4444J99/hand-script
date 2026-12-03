"""Installation doctor checks and CLI contract."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from hand_script import cli, doctor

DATA = Path(__file__).parents[1] / "src" / "hand_script" / "data"


def test_success_has_stable_required_checks(tmp_path: Path) -> None:
    checks = doctor.run(output_dir=tmp_path)
    assert [c.name for c in checks[:2]] == ["python.version", "package.version"]
    assert [c.name for c in checks[2:-2]] == [
        f"registry.{name}" for name in doctor.EXPECTED_REGISTRIES
    ]
    assert all(c.status == "OK" for c in checks if c.required)
    shipped = sorted(path.stem for path in DATA.glob("*.json"))
    assert list(doctor.EXPECTED_REGISTRIES) == shipped
    assert "greek" in doctor.EXPECTED_REGISTRIES


def test_missing_shipped_registry_is_required_failure(tmp_path: Path) -> None:
    data = tmp_path / "data"
    shutil.copytree(DATA, data)
    (data / "greek.json").unlink()
    checks = doctor.run(data_dir=data)
    greek = {c.name: c for c in checks}["registry.greek"]
    assert greek.status == "FAIL"
    assert doctor.as_json(checks)["ok"] is False


def test_absent_registry_and_unwritable_location_are_named(tmp_path: Path) -> None:
    blocker = tmp_path / "not-a-directory"
    blocker.write_text("x", encoding="utf-8")
    checks = doctor.run(data_dir=tmp_path, output_dir=blocker)
    by_name = {c.name: c for c in checks}
    missing = by_name["registry.scripts"]
    assert missing.status == "FAIL"
    assert "FileNotFoundError" in missing.detail
    output = by_name["output.temporary-directory"]
    assert output.status == "FAIL"
    assert "NotADirectoryError" in output.detail
    assert output.repair


def test_corrupt_registry_reports_specific_exception(tmp_path: Path) -> None:
    (tmp_path / "scripts.json").write_text("{broken", encoding="utf-8")
    check = {c.name: c for c in doctor.run(data_dir=tmp_path)}["registry.scripts"]
    assert check.status == "FAIL"
    assert "JSONDecodeError" in check.detail
    assert "Reinstall" in check.repair


def test_structurally_invalid_registries_fail_their_real_validators(tmp_path: Path) -> None:
    data = tmp_path / "data"
    shutil.copytree(DATA, data)
    (data / "scripts.json").write_text('{"schema": "hand-script.scripts/1"}', encoding="utf-8")
    (data / "fonts.json").write_text('{"schema": "hand-script.whatever/1"}', encoding="utf-8")
    checks = {c.name: c for c in doctor.run(data_dir=data)}
    assert checks["registry.scripts"].status == "FAIL"
    assert "typology_authority" in checks["registry.scripts"].detail
    assert checks["registry.fonts"].status == "FAIL"
    assert "not hand-script.fonts/1" in checks["registry.fonts"].detail


def test_missing_fonts_are_warning_only_with_fetch_command(tmp_path: Path) -> None:
    checks = doctor.run(font_dir=tmp_path)
    font = checks[-1]
    assert (font.name, font.status, font.required, font.warning) == (
        "fonts.bundled-readiness",
        "OK",
        False,
        True,
    )
    assert font.repair == f"Run: hand-script fonts --fetch --font-dir {tmp_path}"
    assert doctor.as_json(checks)["ok"] is True


def test_json_cli_exposes_same_checks(capsys) -> None:
    assert cli.main(["doctor", "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["ok"] is True
    assert [item["name"] for item in report["checks"]] == [c.name for c in doctor.run()]


def test_cli_exits_nonzero_for_required_failure(monkeypatch, capsys) -> None:
    failed = doctor.Check("registry.scripts", "FAIL", True, "JSONDecodeError: broken", "fix")
    monkeypatch.setattr(doctor, "run", lambda **_kwargs: [failed])
    assert cli.main(["doctor"]) == 1
    assert "registry.scripts: FAIL" in capsys.readouterr().out


def _package_copy(tmp_path: Path) -> Path:
    """Copy the importable package so its registries can be broken in isolation."""
    root = tmp_path / "site"
    shutil.copytree(DATA.parent, root / "hand_script", ignore=shutil.ignore_patterns("__pycache__"))
    return root


def _run_entry_point(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONPATH": str(root)}
    return subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; from hand_script.launcher import main; sys.exit(main())",
            *args,
        ],
        capture_output=True,
        text=True,
        env=env,
        cwd=root,
        check=False,
    )


@pytest.mark.parametrize("registry", doctor.EXPECTED_REGISTRIES)
def test_entry_point_diagnoses_any_corrupt_registry(tmp_path: Path, registry: str) -> None:
    """A registry the CLI loads at import time must not crash `hand-script doctor`."""
    root = _package_copy(tmp_path)
    (root / "hand_script" / "data" / f"{registry}.json").write_text("{broken", encoding="utf-8")
    result = _run_entry_point(root, "doctor", "--json", "--output-dir", str(tmp_path))
    assert result.returncode == 1, result.stderr
    assert "Traceback" not in result.stderr
    report = json.loads(result.stdout)
    assert report["ok"] is False
    check = {c["name"]: c for c in report["checks"]}[f"registry.{registry}"]
    assert check["status"] == "FAIL"
    assert "JSONDecodeError" in check["detail"]


def test_entry_point_still_runs_other_commands(capsys) -> None:
    from hand_script import launcher

    assert launcher.main(["doctor", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    with pytest.raises(SystemExit) as exc:
        launcher.main(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.strip().startswith("hand-script ")


def test_registry_classification_matches_shipped_data() -> None:
    """Every shipped registry is either a named non-alphabet registry or an alphabet."""
    for path in sorted(DATA.glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        if path.stem in doctor.REGISTRY_SCHEMAS:
            assert doc["schema"] == doctor.REGISTRY_SCHEMAS[path.stem], path.name
        else:
            assert "letters" in doc and "schema" not in doc, path.name


@pytest.mark.parametrize("registry", ["greek", "scripts", "confusables"])
def test_emptied_registry_is_required_failure(tmp_path: Path, registry: str) -> None:
    """A registry gutted to `{}` must fail, whatever kind of registry it is."""
    data = tmp_path / "data"
    shutil.copytree(DATA, data)
    (data / f"{registry}.json").write_text("{}", encoding="utf-8")
    checks = doctor.run(data_dir=data)
    assert {c.name: c for c in checks}[f"registry.{registry}"].status == "FAIL"
    assert doctor.as_json(checks)["ok"] is False


def test_schema_only_confusables_is_required_failure(tmp_path: Path) -> None:
    """A confusables registry that only declares its schema must not pass."""
    data = tmp_path / "data"
    shutil.copytree(DATA, data)
    (data / "confusables.json").write_text(
        '{"schema": "hand-script.confusables/1"}', encoding="utf-8"
    )
    checks = {c.name: c for c in doctor.run(data_dir=data)}
    assert checks["registry.confusables"].status == "FAIL"
    assert doctor.as_json(list(checks.values()))["ok"] is False


def test_empty_fonts_env_uses_default_font_dir(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """An empty HAND_SCRIPT_FONTS is unset, so doctor must use fonts.font_dir()."""
    from hand_script import fonts

    monkeypatch.setenv("HAND_SCRIPT_FONTS", "")
    monkeypatch.chdir(tmp_path)
    font = {c.name: c for c in doctor.run()}["fonts.bundled-readiness"]
    expected = str(fonts.font_dir())
    assert expected in font.detail
    assert font.detail.rstrip().endswith(expected)


def test_entry_point_reports_registry_missing_from_installed_package(tmp_path: Path) -> None:
    """A deleted installed registry is still a required failure, even at import."""
    root = _package_copy(tmp_path)
    (root / "hand_script" / "data" / "fonts.json").unlink()
    result = _run_entry_point(root, "doctor", "--json", "--output-dir", str(tmp_path))
    assert result.returncode == 1, result.stderr
    assert "Traceback" not in result.stderr
    report = json.loads(result.stdout)
    assert report["ok"] is False
    check = {c["name"]: c for c in report["checks"]}["registry.fonts"]
    assert check["status"] == "FAIL"
    assert "FileNotFoundError" in check["detail"]


def test_entry_point_reports_missing_data_directory(tmp_path: Path) -> None:
    """Doctor must import and report required failures if the data directory is gone."""
    root = _package_copy(tmp_path)
    shutil.rmtree(root / "hand_script" / "data")
    result = _run_entry_point(root, "doctor", "--json", "--output-dir", str(tmp_path))
    assert result.returncode == 1, result.stderr
    assert "Traceback" not in result.stderr
    report = json.loads(result.stdout)
    assert report["ok"] is False
    names = [c["name"] for c in report["checks"] if c["name"].startswith("registry.")]
    assert names == [f"registry.{name}" for name in doctor.EXPECTED_REGISTRIES]
    assert all(c["status"] == "FAIL" for c in report["checks"] if c["name"].startswith("registry."))
