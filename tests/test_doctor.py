"""Installation doctor checks and CLI contract."""

from __future__ import annotations

import json
from pathlib import Path

from hand_script import cli, doctor


def test_success_has_stable_required_checks(tmp_path: Path) -> None:
    checks = doctor.run(output_dir=tmp_path)
    assert [c.name for c in checks[:2]] == ["python.version", "package.version"]
    assert [c.name for c in checks[2:-2]] == [
        f"registry.{name}" for name in doctor.EXPECTED_REGISTRIES
    ]
    assert all(c.status == "OK" for c in checks if c.required)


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


def test_missing_fonts_are_warning_only_with_fetch_command(tmp_path: Path) -> None:
    checks = doctor.run(font_dir=tmp_path)
    font = checks[-1]
    assert (font.name, font.status, font.required, font.warning) == (
        "fonts.bundled-readiness",
        "OK",
        False,
        True,
    )
    assert font.repair == "Run: hand-script fonts --fetch"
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
