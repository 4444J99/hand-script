"""Lossless, atomic CSV backups of the append-only practice log."""

from __future__ import annotations

import csv
import io
import json
from datetime import date
from pathlib import Path

import pytest

from hand_script import cli, log


def entries() -> list[dict]:
    return [
        log.make_entry(
            date(2026, 12, 1),
            "hiragana",
            17,
            characters=42,
            lines=3,
            focus="あいうえお",
            note="Keep シ and ツ distinct — café, comma: yes",
            confused=["シ/ツ", "は/ほ"],
            scores={"proportion": 2, "stroke-order": 3},
        ),
        log.make_entry(date(2026, 12, 2), "greek", 5, note=""),
    ]


def write_log(path: Path, values: list[dict]) -> None:
    for value in values:
        log.append(path, value)


def test_csv_round_trip_is_lossless_ordered_and_deterministic(tmp_path: Path) -> None:
    source = tmp_path / "source.jsonl"
    destination = tmp_path / "restored.jsonl"
    expected = entries()
    write_log(source, expected)

    first = log.export_csv(source)
    assert first == log.export_csv(source)
    assert first.startswith(",".join(log.CSV_COLUMNS) + "\n")
    csv_path = tmp_path / "backup.csv"
    csv_path.write_text(first, encoding="utf-8")
    assert log.import_csv(csv_path, destination) == 2
    assert log.read(destination) == expected


def test_empty_log_round_trip(tmp_path: Path) -> None:
    csv_path = tmp_path / "empty.csv"
    csv_path.write_text(log.export_csv(tmp_path / "missing.jsonl"), encoding="utf-8")
    output = tmp_path / "empty.jsonl"
    assert log.import_csv(csv_path, output) == 0
    assert output.read_bytes() == b""


@pytest.mark.parametrize(
    ("column", "value", "message"),
    [
        ("date", "yesterday", "column 'date'"),
        ("minutes", "1.5", "column 'minutes'"),
        ("confused", '["same/same"]', "column 'confused'"),
        ("scores", '{"slant":9}', "column 'scores'"),
    ],
)
def test_import_reports_precise_row_and_column(
    tmp_path: Path, column: str, value: str | None, message: str
) -> None:
    row = dict(
        zip(
            log.CSV_COLUMNS,
            ["2026-12-01", "greek", "5", "0", "0", "", "", "", ""],
            strict=True,
        )
    )
    row[column] = value
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=log.CSV_COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerow(row)
    source = tmp_path / "bad.csv"
    source.write_text(stream.getvalue(), encoding="utf-8")
    destination = tmp_path / "never.jsonl"
    with pytest.raises(ValueError, match=f"CSV row 2, {message}"):
        log.import_csv(source, destination)
    assert not destination.exists()


def test_malformed_csv_and_header_leave_no_partial_file(tmp_path: Path) -> None:
    for text in ("wrong,header\n1,2\n", ",".join(log.CSV_COLUMNS) + '\n"unterminated'):
        source = tmp_path / "bad.csv"
        source.write_text(text, encoding="utf-8")
        destination = tmp_path / "output.jsonl"
        with pytest.raises(ValueError):
            log.import_csv(source, destination)
        assert not destination.exists()


def test_existing_destination_requires_overwrite(tmp_path: Path) -> None:
    source = tmp_path / "empty.csv"
    source.write_text(",".join(log.CSV_COLUMNS) + "\n", encoding="utf-8")
    destination = tmp_path / "log.jsonl"
    destination.write_text("keep me\n", encoding="utf-8")
    with pytest.raises(FileExistsError, match="--overwrite"):
        log.import_csv(source, destination)
    assert destination.read_text(encoding="utf-8") == "keep me\n"
    log.import_csv(source, destination, overwrite=True)
    assert destination.read_bytes() == b""


def test_cli_exports_to_stdout_and_import_requires_explicit_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "log.jsonl"
    write_log(source, entries())
    assert cli.main(["log", "--file", str(source), "export"]) == 0
    exported = capsys.readouterr().out
    backup = tmp_path / "backup.csv"
    backup.write_text(exported, encoding="utf-8")
    restored = tmp_path / "restored.jsonl"
    assert cli.main(["log", "import", str(backup), "-o", str(restored)]) == 0
    assert log.read(restored) == entries()
    assert json.loads(restored.read_text(encoding="utf-8").splitlines()[0])["note"].startswith(
        "Keep"
    )
