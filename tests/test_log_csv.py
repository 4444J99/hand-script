"""Lossless, atomic CSV backups of the append-only practice log."""

from __future__ import annotations

import csv
import io
import json
import os
import sys
import types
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
        ("omitted", "focus colour", "column 'omitted'"),
        ("omitted", "note note", "column 'omitted'"),
    ],
)
def test_import_reports_precise_row_and_column(
    tmp_path: Path, column: str, value: str | None, message: str
) -> None:
    row = dict(
        zip(
            log.CSV_COLUMNS,
            ["2026-12-01", "greek", "5", "0", "0", "", "", "", "", ""],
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


def test_round_trip_is_byte_identical_to_log_add(tmp_path: Path) -> None:
    source = tmp_path / "source.jsonl"
    write_log(source, entries())
    backup = tmp_path / "backup.csv"
    backup.write_text(log.export_csv(source), encoding="utf-8")
    restored = tmp_path / "restored.jsonl"
    log.import_csv(backup, restored)
    assert restored.read_bytes() == source.read_bytes()


def test_absent_focus_and_note_stay_absent(tmp_path: Path) -> None:
    source = tmp_path / "source.jsonl"
    lines = [
        {"date": "2026-12-01", "script": "greek", "minutes": 5, "characters": 0, "lines": 0},
        {
            "date": "2026-12-02",
            "script": "greek",
            "minutes": 5,
            "characters": 0,
            "lines": 0,
            "note": "",
        },
        {
            "date": "2026-12-03",
            "script": "greek",
            "minutes": 5,
            "characters": 0,
            "lines": 0,
            "focus": "",
        },
    ]
    source.write_text(
        "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines), encoding="utf-8"
    )
    exported = log.export_csv(source)
    rows = list(csv.DictReader(io.StringIO(exported)))
    assert [row["omitted"] for row in rows] == ["focus note", "focus", "note"]
    backup = tmp_path / "backup.csv"
    backup.write_text(exported, encoding="utf-8")
    restored = tmp_path / "restored.jsonl"
    log.import_csv(backup, restored)
    assert log.read(restored) == lines
    assert restored.read_bytes() == source.read_bytes()


def test_omitted_field_must_have_an_empty_cell(tmp_path: Path) -> None:
    source = tmp_path / "bad.csv"
    source.write_text(
        ",".join(log.CSV_COLUMNS) + "\n2026-12-01,greek,5,0,0,,a note,,,note\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="CSV row 2, column 'note'"):
        log.import_csv(source, tmp_path / "never.jsonl")


def test_notes_longer_than_the_csv_default_field_limit_round_trip(tmp_path: Path) -> None:
    limit = csv.field_size_limit()
    note = "long note, " * 14_000
    assert len(note) > limit
    source = tmp_path / "source.jsonl"
    log.append(source, log.make_entry(date(2026, 12, 1), "greek", 5, note=note))
    backup = tmp_path / "backup.csv"
    backup.write_text(log.export_csv(source), encoding="utf-8")
    restored = tmp_path / "restored.jsonl"
    assert log.import_csv(backup, restored) == 1
    assert log.read(restored)[0]["note"] == note
    assert csv.field_size_limit() == limit


def test_cli_export_file_keeps_line_breaks_in_notes(tmp_path: Path) -> None:
    source = tmp_path / "log.jsonl"
    log.append(source, log.make_entry(date(2026, 12, 1), "greek", 5, note="first\nsecond"))
    backup = tmp_path / "backup.csv"
    assert cli.main(["log", "--file", str(source), "export", "-o", str(backup)]) == 0
    assert b"first\nsecond" in backup.read_bytes()
    assert b"\r" not in backup.read_bytes()
    restored = tmp_path / "restored.jsonl"
    assert cli.main(["log", "import", str(backup), "-o", str(restored)]) == 0
    assert log.read(restored)[0]["note"] == "first\nsecond"


def test_cli_reports_missing_source_and_directory_destination(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = tmp_path / "nope.csv"
    assert cli.main(["log", "import", str(missing), "-o", str(tmp_path / "x.jsonl")]) == 2
    out = capsys.readouterr().err
    assert out.startswith("error: ") and "nope.csv" in out
    assert not (tmp_path / "x.jsonl").exists()

    good = tmp_path / "ok.csv"
    good.write_text(",".join(log.CSV_COLUMNS) + "\n", encoding="utf-8")
    folder = tmp_path / "some_dir"
    folder.mkdir()
    assert cli.main(["log", "import", str(good), "-o", str(folder), "--overwrite"]) == 2
    out = capsys.readouterr().err
    assert out.startswith("error: ") and "some_dir" in out
    assert folder.is_dir() and list(folder.iterdir()) == []
    assert [p.name for p in tmp_path.iterdir() if p.name.startswith(".")] == []


def test_import_never_replaces_a_destination_created_during_the_import(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "backup.csv"
    source.write_text(log.export_csv(_logged(tmp_path)), encoding="utf-8")
    destination = tmp_path / "restored.jsonl"
    real_fsync = log.os.fsync

    def create_destination_then_fsync(fd: int) -> None:
        # Another process creates the destination after the early existence check.
        real_fsync(fd)
        if not destination.exists():
            destination.write_text("someone else's log\n", encoding="utf-8")

    monkeypatch.setattr(log.os, "fsync", create_destination_then_fsync)
    with pytest.raises(FileExistsError, match="--overwrite"):
        log.import_csv(source, destination)
    assert destination.read_text(encoding="utf-8") == "someone else's log\n"
    assert sorted(p.name for p in tmp_path.iterdir() if p.suffix != ".lock") == sorted(
        ["backup.csv", "log.jsonl", "restored.jsonl"]
    )


def test_import_falls_back_to_exclusive_create_without_hard_links(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "backup.csv"
    source.write_text(log.export_csv(_logged(tmp_path)), encoding="utf-8")
    destination = tmp_path / "restored.jsonl"

    def no_links(*_args: object) -> None:
        raise PermissionError(log.errno.EPERM, "hard links not supported")

    monkeypatch.setattr(log.os, "link", no_links)
    assert log.import_csv(source, destination) == 2
    assert log.read(destination) == entries()
    assert sorted(p.name for p in tmp_path.iterdir() if p.suffix != ".lock") == sorted(
        ["backup.csv", "log.jsonl", "restored.jsonl"]
    )


def test_cli_export_reports_an_unreadable_log(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "not-a-log"
    folder.mkdir()
    assert cli.main(["log", "--file", str(folder), "export"]) == 2
    out = capsys.readouterr().err
    assert out.startswith("error: cannot read ")
    assert str(folder) in out


def test_cli_export_to_stdout_writes_bytes_without_newline_translation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "log.jsonl"
    log.append(source, log.make_entry(date(2026, 12, 3), "greek", 4, note="first\nsecond"))
    raw = io.BytesIO()
    # A Windows-style text stdout: every "\n" written through it becomes "\r\n".
    stdout = io.TextIOWrapper(raw, encoding="utf-8", newline="\r\n", write_through=True)
    monkeypatch.setattr(cli.sys, "stdout", stdout)
    assert cli.main(["log", "--file", str(source), "export"]) == 0
    exported = raw.getvalue()
    assert b"\r" not in exported
    assert exported == log.export_csv(source).encode("utf-8")
    backup = tmp_path / "backup.csv"
    backup.write_bytes(exported)
    restored = tmp_path / "restored.jsonl"
    log.import_csv(backup, restored)
    assert log.read(restored)[0]["note"] == "first\nsecond"


def test_standalone_carriage_return_in_a_note_is_quoted_and_round_trips(
    tmp_path: Path,
) -> None:
    source = tmp_path / "log.jsonl"
    log.append(source, log.make_entry(date(2026, 12, 3), "greek", 4, note="first\rsecond"))
    exported = log.export_csv(source)
    assert '"first\rsecond"' in exported
    backup = tmp_path / "backup.csv"
    backup.write_text(exported, encoding="utf-8", newline="")
    restored = tmp_path / "restored.jsonl"
    log.import_csv(backup, restored)
    assert log.read(restored)[0]["note"] == "first\rsecond"


def _logged(tmp_path: Path) -> Path:
    source = tmp_path / "log.jsonl"
    write_log(source, entries())
    return source


def test_cli_export_reports_stdout_write_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "log.jsonl"
    log.append(source, log.make_entry(date(2026, 12, 3), "greek", 4, note="ok"))

    class BrokenBuffer:
        def write(self, _data: bytes) -> int:
            raise OSError(5, "broken pipe")

        def flush(self) -> None:
            return None

    stdout = types.SimpleNamespace(buffer=BrokenBuffer(), flush=lambda: None)
    monkeypatch.setattr(cli.sys, "stdout", stdout)
    assert cli.main(["log", "--file", str(source), "export"]) == 2
    err = capsys.readouterr()
    assert "error:" in err.err
    assert "broken pipe" in err.err or "Input/output error" in err.err


def test_cli_export_refuses_output_that_aliases_the_source(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "practice.jsonl"
    log.append(source, log.make_entry(date(2026, 12, 3), "greek", 4, note="keep me"))
    original = source.read_bytes()

    assert cli.main(["log", "--file", str(source), "export", "-o", str(source)]) == 2
    assert "error:" in capsys.readouterr().err
    assert source.read_bytes() == original
    assert log.read(source)[0]["note"] == "keep me"

    alias = tmp_path / "alias.jsonl"
    alias.symlink_to(source)
    assert cli.main(["log", "--file", str(source), "export", "-o", str(alias)]) == 2
    assert "error:" in capsys.readouterr().err
    assert source.read_bytes() == original

    hard = tmp_path / "hard.jsonl"
    os.link(source, hard)
    assert cli.main(["log", "--file", str(source), "export", "-o", str(hard)]) == 2
    assert "error:" in capsys.readouterr().err
    assert source.read_bytes() == original
    assert log.read(source)[0]["note"] == "keep me"


@pytest.mark.skipif(
    sys.platform == "win32",
    reason="Windows refuses to replace a file that is open, so this race cannot occur there",
)
def test_failed_fallback_does_not_unlink_a_replaced_destination(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed exclusive-create import must not delete a file published by another import."""
    source = tmp_path / "backup.csv"
    source.write_text(log.export_csv(_logged(tmp_path)), encoding="utf-8")
    destination = tmp_path / "restored.jsonl"
    committed = tmp_path / "committed.jsonl"
    committed.write_text("overwrite won\n", encoding="utf-8")

    def no_links(*_args: object, **_kwargs: object) -> None:
        raise PermissionError(log.errno.EPERM, "hard links not supported")

    monkeypatch.setattr(log.os, "link", no_links)
    monkeypatch.setattr(log, "_rename_noreplace", lambda *_a: False)

    dest_fd: int | None = None
    real_open = os.open

    def open_and_replace(path: str | os.PathLike[str], flags: int, *args: int) -> int:
        nonlocal dest_fd
        fd = real_open(path, flags, *args) if args else real_open(path, flags)
        if Path(path).resolve() == destination.resolve() and flags & os.O_EXCL:
            os.replace(committed, destination)
            dest_fd = fd
        return fd

    real_fsync = log.os.fsync

    def fsync_maybe_fail(fd: int) -> None:
        if dest_fd is not None and fd == dest_fd:
            raise OSError("disk full")
        real_fsync(fd)

    monkeypatch.setattr(log.os, "open", open_and_replace)
    monkeypatch.setattr(log.os, "fsync", fsync_maybe_fail)

    with pytest.raises(OSError, match="disk full"):
        log.import_csv(source, destination)
    assert destination.read_text(encoding="utf-8") == "overwrite won\n"


def _no_links(monkeypatch: pytest.MonkeyPatch, code: int | None = None) -> None:
    code = log.errno.EPERM if code is None else code

    def refuse(*_args: object, **_kwargs: object) -> None:
        raise OSError(code, "hard links not supported")

    monkeypatch.setattr(log.os, "link", refuse)


def _leftovers(directory: Path) -> list[str]:
    return sorted(p.name for p in directory.iterdir() if p.name.startswith("."))


@pytest.mark.parametrize("code", [log.errno.EPERM, log.errno.EXDEV, log.errno.ENOSYS])
def test_import_without_hard_links_publishes_whole_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    """With os.link refused, the import still lands byte-identical and leaves no temp file."""
    source = tmp_path / "backup.csv"
    logged = _logged(tmp_path)
    source.write_text(log.export_csv(logged), encoding="utf-8")
    expected = logged.read_bytes()
    destination = tmp_path / "restored.jsonl"
    _no_links(monkeypatch, code)

    assert log.import_csv(source, destination) == 2
    assert destination.read_bytes() == expected
    assert _leftovers(tmp_path) == []


def test_import_without_hard_links_never_clobbers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "backup.csv"
    source.write_text(log.export_csv(_logged(tmp_path)), encoding="utf-8")
    destination = tmp_path / "restored.jsonl"
    destination.write_text("keep me\n", encoding="utf-8")
    _no_links(monkeypatch)

    # Past the early existence check, as a concurrent import would be.
    staged = tmp_path / "staged"
    staged.write_text("new\n", encoding="utf-8")
    with pytest.raises(FileExistsError, match="destination exists"):
        log._publish_no_clobber(staged, destination)
    assert destination.read_text(encoding="utf-8") == "keep me\n"


def test_rename_noreplace_is_atomic_and_refuses_existing(tmp_path: Path) -> None:
    staged = tmp_path / "staged"
    staged.write_bytes(b"whole\n")
    destination = tmp_path / "dest"
    if not log._rename_noreplace(staged, destination):
        pytest.skip("no non-replacing rename on this platform or filesystem")
    assert destination.read_bytes() == b"whole\n"
    assert not staged.exists()

    other = tmp_path / "other"
    other.write_bytes(b"other\n")
    with pytest.raises(FileExistsError):
        log._rename_noreplace(other, destination)
    assert destination.read_bytes() == b"whole\n"
    assert other.read_bytes() == b"other\n"


def test_destination_is_never_partial_while_staged_file_is_published(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """At the moment the destination name appears, it already holds the full content."""
    source = tmp_path / "backup.csv"
    logged = _logged(tmp_path)
    source.write_text(log.export_csv(logged), encoding="utf-8")
    expected = logged.read_bytes()
    destination = tmp_path / "restored.jsonl"
    _no_links(monkeypatch)
    seen: list[bytes | None] = []
    real = log._rename_noreplace

    def observe(src: Path, dst: Path) -> bool:
        seen.append(dst.read_bytes() if dst.exists() else None)
        done = real(src, dst)
        if done:
            seen.append(dst.read_bytes())
        return done

    monkeypatch.setattr(log, "_rename_noreplace", observe)
    log.import_csv(source, destination)
    assert seen[0] is None
    assert all(item in (None, expected) for item in seen)
    assert destination.read_bytes() == expected


def test_write_error_before_publish_leaves_no_destination(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "backup.csv"
    source.write_text(log.export_csv(_logged(tmp_path)), encoding="utf-8")
    destination = tmp_path / "restored.jsonl"
    _no_links(monkeypatch)

    def disk_full(_fd: int) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(log.os, "fsync", disk_full)
    with pytest.raises(OSError, match="disk full"):
        log.import_csv(source, destination)
    assert not destination.exists()
    assert _leftovers(tmp_path) == []


def test_unsupported_rename_falls_back_to_exclusive_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "backup.csv"
    logged = _logged(tmp_path)
    source.write_text(log.export_csv(logged), encoding="utf-8")
    expected = logged.read_bytes()
    destination = tmp_path / "restored.jsonl"
    _no_links(monkeypatch)
    monkeypatch.setattr(log, "_rename_noreplace", lambda *_a: False)

    assert log.import_csv(source, destination) == 2
    assert destination.read_bytes() == expected
    assert _leftovers(tmp_path) == []
