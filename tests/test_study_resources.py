"""`hand-script resources`: pairings, alias resolution, local sheets, JSON and `--check`."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from hand_script import cli, scripts
from hand_script.study_resources import (
    GLYPH_SHEETS,
    check_resources,
    load_study_resources,
    local_sheets,
)

ROOT = Path(__file__).resolve().parent.parent
SHEETS = ROOT / "sheets"

ALIASES = {
    "persian": "arabic",
    "old-english": "latin",
    "italian": "latin",
    "hiragana": "kana",
    "katakana": "kana",
    "hanzi": "kanji",
    "kangxi-radicals": "kanji",
    "elder-futhark": "runic",
}


def test_check_passes_on_the_repository() -> None:
    assert check_resources(sheets_dir=SHEETS) == ()


@pytest.mark.parametrize("alias,target", sorted(ALIASES.items()))
def test_alias_resolves_to_its_script(alias: str, target: str) -> None:
    reg = load_study_resources()
    assert reg.for_script(alias).script == target
    kinds = {(s.file, s.kind) for s in local_sheets(alias, reg, SHEETS)}
    assert (alias, "letters") in kinds or any(f != alias for f, _ in kinds)


def test_every_alphabet_file_has_its_sheets_listed() -> None:
    reg = load_study_resources()
    seen: set[str] = set()
    for res in reg.resources:
        for sheet in local_sheets(res.script, reg, SHEETS):
            seen.add(sheet.file)
            if not sheet.generated:
                assert sheet.exists, sheet.path
                assert (ROOT / sheet.path).is_file()
    assert set(scripts.available()) <= seen


def test_workbooks_listed_as_generated_for_both_papers() -> None:
    sheets = local_sheets("greek", sheets_dir=SHEETS)
    wb = {s.kind: s for s in sheets if s.generated}
    assert set(wb) == {"workbook-a4", "workbook-letter"}
    assert wb["workbook-a4"].path == "workbooks/greek-workbook-a4.html"


def test_glyph_sheets_listed_where_they_exist() -> None:
    for sid, name in GLYPH_SHEETS.items():
        glyph = [s for s in local_sheets(sid, sheets_dir=SHEETS) if s.kind == "glyph"]
        assert [g.path for g in glyph] == [(SHEETS / name).as_posix()]
    assert not [s for s in local_sheets("hebrew", sheets_dir=SHEETS) if s.kind == "glyph"]


def test_unknown_script_raises() -> None:
    with pytest.raises(KeyError):
        local_sheets("klingon", sheets_dir=SHEETS)


def test_cli_text_output(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["resources", "persian", "--sheets-dir", str(SHEETS)]) == 0
    out = capsys.readouterr().out
    assert "[arabic]" in out
    assert "sheets/persian-letters.html" in out
    assert "sheets/arabic-key.html" in out
    assert "MISSING" not in out


def test_cli_json_output(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["resources", "hiragana", "--json", "--sheets-dir", str(SHEETS)]) == 0
    data = json.loads(capsys.readouterr().out)
    assert len(data) == 1 and data[0]["script"] == "kana"
    assert {"digital", "paper", "sheets"} <= set(data[0])
    paths = {s["path"] for s in data[0]["sheets"]}
    assert (SHEETS / "hiragana-copy.html").as_posix() in paths
    assert (SHEETS / "katakana-copy.html").as_posix() in paths


def test_cli_check_ok(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["resources", "--check", "--sheets-dir", str(SHEETS)]) == 0
    assert capsys.readouterr().out.startswith("ok:")
    assert cli.main(["resources", "--check", "--json", "--sheets-dir", str(SHEETS)]) == 0
    assert json.loads(capsys.readouterr().out) == {"ok": True, "problems": []}


def test_cli_check_fails_on_a_missing_sheet(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    copy = tmp_path / "sheets"
    shutil.copytree(SHEETS, copy)
    (copy / "greek-key.html").unlink()
    assert cli.main(["resources", "--check", "--json", "--sheets-dir", str(copy)]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["ok"] is False
    assert any("sheets/greek-key.html" in p for p in report["problems"])
    assert cli.main(["resources", "greek", "--sheets-dir", str(copy)]) == 0
    assert "(MISSING)" in capsys.readouterr().out


def test_check_reports_unmapped_file_and_script_without_files() -> None:
    reg = load_study_resources()
    problems = check_resources(reg, SHEETS, files=["greek", "mystery"])
    assert any("'mystery' maps to no catalog script" in p for p in problems)
    assert any("'latin' has no alphabet data file" in p for p in problems)


def test_check_detects_missing_optional_sheets(tmp_path: Path) -> None:
    copy = tmp_path / "sheets"
    shutil.copytree(SHEETS, copy)
    for kind in ("forms", "joining", "marks"):
        (copy / f"arabic-{kind}.html").unlink()
    problems = check_resources(sheets_dir=copy)
    for kind in ("forms", "joining", "marks"):
        assert any(f"sheets/arabic-{kind}.html" in p for p in problems), kind


def test_family_tree_sheet_listed_for_phoenician() -> None:
    kinds = {s.kind: s.path for s in local_sheets("phoenician", sheets_dir=SHEETS)}
    assert kinds["family-tree"] == (SHEETS / "phoenician-family-tree.html").as_posix()


def test_reported_path_is_the_path_checked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    copy = tmp_path / "printables"
    shutil.copytree(SHEETS, copy)
    for sheet in local_sheets("greek", sheets_dir=copy):
        if not sheet.generated:
            assert sheet.path.startswith(copy.as_posix())
            assert Path(sheet.path).is_file() == sheet.exists
    monkeypatch.chdir(ROOT)
    default = [s for s in local_sheets("greek") if s.kind == "letters"]
    assert default[0].path == "sheets/greek-letters.html"
