"""`log merge` joins two practice logs; `log check` reports damage without changing a file."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from hand_script import cli, log


def sitting(day: int, script: str = "greek", minutes: int = 10, **extra: object) -> dict:
    entry = log.make_entry(date(2026, 12, day), script, minutes)
    entry.update(extra)
    return entry


def write(path: Path, entries: list[dict]) -> Path:
    for entry in entries:
        log.append(path, entry)
    return path


def lines(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]


def test_merge_drops_duplicates_and_counts_each_side(tmp_path: Path) -> None:
    shared = sitting(2)
    a = write(tmp_path / "a.jsonl", [sitting(1), shared])
    b = write(tmp_path / "b.jsonl", [shared, sitting(3, "hebrew")])
    out = tmp_path / "out.jsonl"
    result = log.merge(a, b, out)
    assert (result.from_first, result.from_second, result.duplicates) == (2, 1, 1)
    assert result.total == 3
    assert [e["date"] for e in lines(out)] == ["2026-12-01", "2026-12-02", "2026-12-03"]


def test_merge_keeps_a_repeated_sitting_inside_one_file(tmp_path: Path) -> None:
    twice = [sitting(1), sitting(1)]
    a = write(tmp_path / "a.jsonl", twice)
    b = write(tmp_path / "b.jsonl", twice)
    result = log.merge(a, b, tmp_path / "out.jsonl")
    assert (result.from_first, result.from_second, result.duplicates) == (2, 0, 2)
    assert len(lines(tmp_path / "out.jsonl")) == 2


def test_a_record_differing_in_one_field_is_not_a_duplicate(tmp_path: Path) -> None:
    a = write(tmp_path / "a.jsonl", [sitting(1)])
    b = write(tmp_path / "b.jsonl", [sitting(1, note="evening")])
    result = log.merge(a, b, tmp_path / "out.jsonl")
    assert (result.from_second, result.duplicates) == (1, 0)


def test_interleaved_dates_sort_and_ties_keep_first_appearance(tmp_path: Path) -> None:
    a = write(
        tmp_path / "a.jsonl",
        [sitting(1, "greek", 1), sitting(5, "greek", 2), sitting(5, "ogham", 3)],
    )
    b = write(tmp_path / "b.jsonl", [sitting(3, "hebrew", 4), sitting(5, "thai", 5)])
    out = tmp_path / "out.jsonl"
    log.merge(a, b, out)
    assert [(e["date"], e["script"]) for e in lines(out)] == [
        ("2026-12-01", "greek"),
        ("2026-12-03", "hebrew"),
        ("2026-12-05", "greek"),
        ("2026-12-05", "ogham"),
        ("2026-12-05", "thai"),
    ]


def test_merged_log_passes_check_and_keeps_the_log_format(tmp_path: Path) -> None:
    a = write(tmp_path / "a.jsonl", [sitting(2)])
    b = write(tmp_path / "b.jsonl", [sitting(1, scores={"slant": 2})])
    out = tmp_path / "out.jsonl"
    log.merge(a, b, out)
    assert log.check(out) == []
    assert out.read_text(encoding="utf-8").endswith("\n")
    assert log.read(out) == lines(out)


@pytest.mark.parametrize("side", ["a", "b"])
def test_a_malformed_line_on_either_side_refuses_and_names_it(tmp_path: Path, side: str) -> None:
    (tmp_path / "b.jsonl").write_text("", encoding="utf-8")
    paths = {"a": write(tmp_path / "a.jsonl", [sitting(1)]), "b": tmp_path / "b.jsonl"}
    with paths[side].open("a", encoding="utf-8") as f:
        f.write("{not json\n")
    out = tmp_path / "out.jsonl"
    with pytest.raises(ValueError, match=rf"{side}\.jsonl:\d+: invalid JSON"):
        log.merge(paths["a"], paths["b"], out)
    assert not out.exists()
    assert list(tmp_path.glob(".out.jsonl.*")) == []


def test_a_missing_input_is_an_error(tmp_path: Path) -> None:
    a = write(tmp_path / "a.jsonl", [sitting(1)])
    with pytest.raises(FileNotFoundError):
        log.merge(a, tmp_path / "missing.jsonl", tmp_path / "out.jsonl")


def test_merge_refuses_to_overwrite_without_the_flag(tmp_path: Path) -> None:
    a = write(tmp_path / "a.jsonl", [sitting(1)])
    b = write(tmp_path / "b.jsonl", [sitting(2)])
    out = tmp_path / "out.jsonl"
    out.write_text("keep me\n", encoding="utf-8")
    with pytest.raises(FileExistsError, match="--overwrite"):
        log.merge(a, b, out)
    assert out.read_text(encoding="utf-8") == "keep me\n"
    log.merge(a, b, out, overwrite=True)
    assert len(lines(out)) == 2


def test_merge_cli_prints_the_counts_and_refuses_cleanly(tmp_path: Path, capsys) -> None:
    shared = sitting(2)
    a = write(tmp_path / "a.jsonl", [sitting(1), shared])
    b = write(tmp_path / "b.jsonl", [shared, sitting(3)])
    out = tmp_path / "out.jsonl"
    assert cli.main(["log", "merge", str(a), str(b), "-o", str(out)]) == 0
    printed = capsys.readouterr().out
    assert "merged 3 records" in printed
    assert "2 from" in printed
    assert "1 from" in printed
    assert "1 duplicates dropped" in printed
    assert cli.main(["log", "merge", str(a), str(b), "-o", str(out)]) == 2
    assert "--overwrite" in capsys.readouterr().err
    assert (
        cli.main(["log", "merge", str(a), str(tmp_path / "none"), "-o", str(tmp_path / "x")]) == 2
    )


CLEAN = [sitting(1), sitting(1, "hebrew"), sitting(2)]


def damaged(path: Path) -> Path:
    write(path, [sitting(3)])
    with path.open("a", encoding="utf-8") as f:
        f.write("{not json\n")  # line 2
        f.write(json.dumps({**sitting(4), "script": "klingon"}) + "\n")  # line 3
        f.write(json.dumps({**sitting(4), "date": "2026-02-30"}) + "\n")  # line 4
        f.write(json.dumps(sitting(2)) + "\n")  # line 5: earlier than line 3
        f.write("\n")
        f.write(json.dumps({"date": "2026-12-05"}) + "\n")  # line 7
    return path


def test_check_on_a_clean_log_reports_nothing(tmp_path: Path, capsys) -> None:
    path = write(tmp_path / "clean.jsonl", CLEAN)
    assert log.check(path, {"greek", "hebrew"}) == []
    assert cli.main(["log", "--file", str(path), "check"]) == 0
    assert "no problems" in capsys.readouterr().out


def test_check_reports_each_problem_with_line_and_reason(tmp_path: Path) -> None:
    path = damaged(tmp_path / "bad.jsonl")
    before = path.read_bytes()
    found = {(p.line, p.reason) for p in log.check(path, {"greek", "hebrew"})}
    assert path.read_bytes() == before
    assert (2, "invalid JSON (Expecting property name enclosed in double quotes)") in found
    assert (3, "unknown script 'klingon'") in found
    assert (4, "bad date '2026-02-30'") in found
    assert (5, "date 2026-12-02 is earlier than 2026-12-04 on line 3") in found
    assert (7, "missing key 'script'") in found
    assert len(found) == 5


def test_check_cli_exit_codes_text_and_json(tmp_path: Path, capsys) -> None:
    path = damaged(tmp_path / "bad.jsonl")
    assert cli.main(["log", "check", "--file", str(path)]) == 1
    text = capsys.readouterr().out
    assert f"{path}:3: unknown script 'klingon'" in text
    assert "5 problem(s)" in text

    assert cli.main(["log", "--file", str(path), "check", "--json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["ok"] is False
    assert report["schema"] == 1
    assert [p["line"] for p in report["problems"]] == [2, 3, 4, 5, 7]

    clean = write(tmp_path / "clean.jsonl", CLEAN)
    assert cli.main(["log", "check", "--file", str(clean), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["problems"] == []


def test_check_on_a_missing_file_is_a_usage_error(tmp_path: Path, capsys) -> None:
    assert cli.main(["log", "check", "--file", str(tmp_path / "none.jsonl")]) == 2
    assert "cannot read" in capsys.readouterr().err
