"""Append-only JSONL practice log, summaries and streaks."""

from __future__ import annotations

import csv
import ctypes
import ctypes.util
import errno
import io
import itertools
import json
import os
import sys
import tempfile
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

DEFAULT_PATH = Path("data/practice-log.jsonl")
DAILY_MINIMUM_MINUTES = 10  # the owner's daily minimum for script copying
# Self-assessment criteria a sitting may be scored on (see `assess.py`), each 0..MAX_SCORE.
SCORE_CRITERIA = ("proportion", "slant", "spacing", "stroke-order", "joins")
MAX_SCORE = 3

# Scalar values are ordinary CSV cells.  The two nested values use compact JSON so
# that commas, Unicode, and criterion names are unambiguous and round-trip exactly.
# The order is also the key order `make_entry` writes, so an import rebuilds each
# JSON line with the same keys in the same order as `log add`.  `omitted` names the
# optional text fields (`focus`, `note`) that the entry did not have at all, since an
# empty cell alone cannot tell "absent" from "empty string".
CSV_COLUMNS = (
    "date",
    "script",
    "minutes",
    "characters",
    "lines",
    "focus",
    "note",
    "confused",
    "scores",
    "omitted",
)
_OPTIONAL_TEXT = ("focus", "note")
# csv.field_size_limit takes a C long, which is 32-bit on Windows.
_C_LONG = min(sys.maxsize, 2**31 - 1)


def make_entry(
    day: date,
    script: str,
    minutes: int,
    characters: int = 0,
    lines: int = 0,
    focus: str = "",
    note: str = "",
    confused: list[str] | tuple[str, ...] = (),
    scores: dict[str, int] | None = None,
) -> dict:
    """Build one validated log entry for a day of practice.

    Args:
        day: Practice date.
        script: Script id; stored lowercased.
        minutes: Minutes practised.
        characters: Characters written.
        lines: Lines written.
        focus: Glyphs or forms drilled.
        note: Free-form note.
        confused: Letters mixed up in the sitting, each two letters joined by
            "/" (``"シ/ツ"``); stored only when given, and read by the
            confusable-letter review pack.
        scores: Self-assessment scores of the page written, `{criterion: 0..3}`;
            stored as `scores` only when given.

    Raises:
        ValueError: If a counter is negative, all counters are zero and there are
            no scores, the script is blank, a confused pair is not two letters
            joined by "/", or a score is invalid.
    """
    if minutes < 0 or characters < 0 or lines < 0:
        raise ValueError("minutes, characters and lines must be >= 0")
    if minutes == 0 and characters == 0 and lines == 0 and not scores:
        raise ValueError("an entry needs minutes, characters, lines or scores")
    if not script.strip():
        raise ValueError("script is required")
    if scores:
        problem = _score_problem(scores)
        if problem:
            raise ValueError(problem)
    entry = {
        "date": day.isoformat(),
        "script": script.strip().lower(),
        "minutes": minutes,
        "characters": characters,
        "lines": lines,
        "focus": focus,
        "note": note,
    }
    if confused:
        entry["confused"] = [check_confused(c) for c in confused]
    if scores:
        entry["scores"] = {c: scores[c] for c in SCORE_CRITERIA if c in scores}
    return entry


def check_confused(value: str) -> str:
    """One logged confusion, two different letters joined by "/", trimmed and in NFC.

    Raises:
        ValueError: If `value` is not two different non-empty letters joined by one "/".
    """
    if not isinstance(value, str):
        raise ValueError("a confused pair must be a string such as 'シ/ツ'")
    parts = [unicodedata.normalize("NFC", p.strip()) for p in value.split("/")]
    if len(parts) != 2 or not all(parts) or parts[0] == parts[1]:
        raise ValueError(
            f"a confused pair is two different letters joined by '/', e.g. シ/ツ: {value!r}"
        )
    return "/".join(parts)


@contextmanager
def _locked(path: Path) -> Iterator[None]:
    """Hold an exclusive advisory lock on `<log>.lock` where `fcntl` exists (POSIX).

    `append` and `undo` both take it, so an undo cannot drop a sitting added while it
    works.  Elsewhere it does nothing; `undo` still re-reads the log before replacing it.
    """
    try:
        import fcntl
    except ImportError:
        yield
        return
    with path.with_name(path.name + ".lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def append(path: Path, entry: dict) -> None:
    """Append one entry as a JSON line, creating the parent directory if needed."""
    path = path.resolve()  # lock the same `<target>.lock` that `undo` takes for a symlinked log
    path.parent.mkdir(parents=True, exist_ok=True)
    with _locked(path), path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def read(path: Path) -> list[dict]:
    """Read and validate a JSONL practice log.

    Returns:
        The entries in file order, or an empty list if the file does not exist.

    Raises:
        ValueError: If a line is not valid JSON or fails entry validation.
    """
    if not path.exists():
        return []
    out = []
    for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if raw.strip():
            try:
                obj = json.loads(raw)
            except json.JSONDecodeError as e:
                raise ValueError(f"{path}:{n}: invalid JSON ({e.msg})") from e
            out.append(_validate(obj, path, n))
    return out


def _validate(obj: object, path: Path, n: int) -> dict:
    if not isinstance(obj, dict):
        raise ValueError(f"{path}:{n}: entry must be a JSON object")
    for key in ("date", "script", "minutes", "characters", "lines"):
        if key not in obj:
            raise ValueError(f"{path}:{n}: missing key {key!r}")
    try:
        date.fromisoformat(obj["date"])
    except (TypeError, ValueError) as e:
        raise ValueError(f"{path}:{n}: bad date {obj['date']!r}") from e
    for key in ("minutes", "characters", "lines"):
        if not isinstance(obj[key], int) or isinstance(obj[key], bool) or obj[key] < 0:
            raise ValueError(f"{path}:{n}: {key} must be a non-negative integer")
    if not isinstance(obj["script"], str):
        raise ValueError(f"{path}:{n}: script must be a string")
    for key in ("focus", "note"):
        if key in obj and not isinstance(obj[key], str):
            raise ValueError(f"{path}:{n}: {key} must be a string")
    if "confused" in obj:
        if not isinstance(obj["confused"], list):
            raise ValueError(f"{path}:{n}: confused must be a list of pairs such as 'シ/ツ'")
        for value in obj["confused"]:
            try:
                check_confused(value)
            except ValueError as e:
                raise ValueError(f"{path}:{n}: {e}") from e
    if "scores" in obj:
        problem = _score_problem(obj["scores"])
        if problem:
            raise ValueError(f"{path}:{n}: {problem}")
    return obj


def export_csv(path: Path) -> str:
    """Return a deterministic CSV representation of a validated practice log.

    ``confused`` and ``scores`` are compact JSON; an empty cell means that the
    optional field was absent.  ``omitted`` lists, space-separated, the optional
    text fields (``focus``, ``note``) the entry lacked.  All other cells are their
    plain scalar values.
    """
    entries = read(path)
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=CSV_COLUMNS, lineterminator="\n")
    writer.writeheader()
    for line, entry in enumerate(entries, 1):
        extra = set(entry) - set(CSV_COLUMNS[:-1])
        if extra:
            names = ", ".join(sorted(extra))
            raise ValueError(f"{path}:{line}: unsupported field(s): {names}")
        row = {key: entry.get(key, "") for key in CSV_COLUMNS}
        row["omitted"] = " ".join(key for key in _OPTIONAL_TEXT if key not in entry)
        for key in ("confused", "scores"):
            row[key] = (
                json.dumps(entry[key], ensure_ascii=False, separators=(",", ":"))
                if key in entry
                else ""
            )
        writer.writerow(row)
    return output.getvalue()


def _csv_error(row: int, column: str, message: str) -> ValueError:
    return ValueError(f"CSV row {row}, column {column!r}: {message}")


def _parse_csv_row(raw: dict[str, str | None], row_number: int) -> dict:
    omitted_cell = raw["omitted"]
    if omitted_cell is None:
        raise _csv_error(row_number, "omitted", "missing value")
    omitted = omitted_cell.split()
    for name in omitted:
        if name not in _OPTIONAL_TEXT:
            raise _csv_error(
                row_number, "omitted", f"may only name {' and '.join(_OPTIONAL_TEXT)}: {name!r}"
            )
    if len(set(omitted)) != len(omitted):
        raise _csv_error(row_number, "omitted", "names a field more than once")
    # Keys go in in CSV_COLUMNS order, which is the order `make_entry` writes.
    entry: dict = {}
    for key in ("date", "script"):
        value = raw[key]
        if value is None:
            raise _csv_error(row_number, key, "missing value")
        entry[key] = value
    for key in ("minutes", "characters", "lines"):
        value = raw[key]
        try:
            entry[key] = int(value)  # type: ignore[arg-type]
        except (TypeError, ValueError) as e:
            raise _csv_error(row_number, key, "must be a non-negative integer") from e
        if entry[key] < 0:
            raise _csv_error(row_number, key, "must be a non-negative integer")
    for key in _OPTIONAL_TEXT:
        value = raw[key]
        if value is None:
            raise _csv_error(row_number, key, "missing value")
        if key in omitted:
            if value != "":
                raise _csv_error(row_number, key, "must be empty when 'omitted' names it")
            continue
        entry[key] = value
    try:
        date.fromisoformat(entry["date"])
    except ValueError as e:
        raise _csv_error(row_number, "date", "must be an ISO date (YYYY-MM-DD)") from e
    for key, expected in (("confused", list), ("scores", dict)):
        value = raw[key]
        if value == "":
            continue
        try:
            decoded = json.loads(value)  # type: ignore[arg-type]
        except (TypeError, json.JSONDecodeError) as e:
            raise _csv_error(row_number, key, "must be valid JSON") from e
        if not isinstance(decoded, expected):
            raise _csv_error(row_number, key, f"must encode a JSON {expected.__name__}")
        if key == "confused":
            try:
                for pair in decoded:
                    check_confused(pair)
            except ValueError as e:
                raise _csv_error(row_number, key, str(e)) from e
        else:
            problem = _score_problem(decoded)
            if problem:
                raise _csv_error(row_number, key, problem)
        entry[key] = decoded
    try:
        return _validate(entry, Path("CSV"), row_number)
    except ValueError as e:
        message = str(e).split(": ", 1)[-1]
        column = next((key for key in CSV_COLUMNS if key in message), "row")
        raise _csv_error(row_number, column, message) from e


def import_csv(source: Path, destination: Path, *, overwrite: bool = False) -> int:
    """Atomically import CSV into a new JSONL log and return its row count."""
    if destination.exists() and not overwrite:
        raise FileExistsError(f"destination exists (use --overwrite): {destination}")
    if destination.is_dir():
        raise IsADirectoryError(errno.EISDIR, os.strerror(errno.EISDIR), str(destination))
    stream = source.open("r", encoding="utf-8", newline="")
    # The exporter puts no cap on note or focus length, so neither may the importer:
    # csv's default 131072-character field limit would make long notes unrestorable.
    # A field cannot hold more characters than the file has bytes.
    previous_limit = csv.field_size_limit()
    with stream:
        try:
            size = os.fstat(stream.fileno()).st_size
            csv.field_size_limit(max(previous_limit, min(size + 1, _C_LONG)))
            reader = csv.DictReader(stream, strict=True)
            if reader.fieldnames != list(CSV_COLUMNS):
                raise ValueError("CSV header must be exactly: " + ",".join(CSV_COLUMNS))
            entries = []
            for number, raw in enumerate(reader, 2):
                if None in raw:
                    raise _csv_error(number, "row", "has more fields than the header")
                entries.append(_parse_csv_row(raw, number))
        except csv.Error as e:
            raise ValueError(f"malformed CSV near row {reader.line_num}: {e}") from e
        finally:
            csv.field_size_limit(previous_limit)

    _write_jsonl(entries, destination, overwrite=overwrite)
    return len(entries)


def _write_jsonl(entries: list[dict], destination: Path, *, overwrite: bool) -> None:
    """Write `entries` as a JSONL log, atomically, never replacing a file unless asked."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{destination.name}.", dir=destination.parent)
    try:
        # Default newline policy, as in `append`, so a restored log has the same
        # bytes as one written by `log add` on every platform.
        with os.fdopen(fd, "w", encoding="utf-8") as output:
            for entry in entries:
                output.write(json.dumps(entry, ensure_ascii=False) + "\n")
            output.flush()
            os.fsync(output.fileno())
        if overwrite:
            os.replace(temporary, destination)
        else:
            _publish_no_clobber(Path(temporary), destination)
    finally:
        with suppress(FileNotFoundError):
            os.unlink(temporary)


@dataclass(frozen=True)
class MergeResult:
    """What `merge` wrote: records kept from each side and the duplicates it dropped."""

    from_first: int
    from_second: int
    duplicates: int

    @property
    def total(self) -> int:
        return self.from_first + self.from_second


def merge(first: Path, second: Path, destination: Path, *, overwrite: bool = False) -> MergeResult:
    """Join two practice logs into a new one, ordered by date.

    Both files are read with `read`, the validation every log command uses, so a
    malformed line on either side refuses the merge and is named.  A record of the
    second log that is identical in every field to a record of the first is a
    duplicate and is dropped, once per copy: two identical sittings inside one file
    are two sittings and both are kept.  The result is ordered by date, and records of
    one date keep the order of first appearance (the first log, then the second).

    Raises:
        FileExistsError: If `destination` exists and `overwrite` is false.
        FileNotFoundError: If either input does not exist.
        ValueError: If a line of either input is malformed (the message names the file
            and line).
    """
    if destination.exists() and not overwrite:
        raise FileExistsError(f"destination exists (use --overwrite): {destination}")
    if destination.is_dir():
        raise IsADirectoryError(errno.EISDIR, os.strerror(errno.EISDIR), str(destination))
    for source in (first, second):
        if not source.is_file():
            raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), str(source))
    left = read(first)
    right = read(second)
    unmatched = Counter(json.dumps(e, sort_keys=True, ensure_ascii=False) for e in left)
    kept_right = []
    duplicates = 0
    for entry in right:
        key = json.dumps(entry, sort_keys=True, ensure_ascii=False)
        if unmatched[key] > 0:
            unmatched[key] -= 1
            duplicates += 1
        else:
            kept_right.append(entry)
    merged = sorted(
        [*left, *kept_right], key=lambda e: date.fromisoformat(e["date"])
    )  # stable: first, then second
    _write_jsonl(merged, destination, overwrite=overwrite)
    return MergeResult(len(left), len(kept_right), duplicates)


@dataclass(frozen=True)
class UndoResult:
    """What `undo` removed (or would remove), the backup path and the entries left."""

    entry: dict
    backup: Path
    remaining: int
    written: bool


def undo(
    path: Path,
    known_scripts: set[str] | frozenset[str] | None = None,
    *,
    dry_run: bool = False,
    now: datetime | None = None,
) -> UndoResult:
    """Remove the last sitting from a JSONL log, after backing up the old bytes.

    The log is first checked with `check`; a damaged log is refused, so a bad line is
    never silently shifted or lost.  The old file is copied byte for byte to
    `<name>.<UTC timestamp>.bak` beside it (never replacing an existing backup), then the
    log is replaced atomically by its earlier lines, byte for byte.  With `dry_run`
    nothing is written.

    Raises:
        FileNotFoundError: If `path` does not exist.
        LookupError: If the log holds no entries.
        ValueError: If `check` reports any problem; the message lists them.
    """
    path = path.resolve()  # a symlinked log: work on its target, never replace the link
    if dry_run:  # writes nothing, not even the lock file
        return _undo_locked(path, known_scripts, dry_run, now)
    with _locked(path):
        return _undo_locked(path, known_scripts, dry_run, now)


def _undo_locked(
    path: Path, known_scripts: set[str] | frozenset[str] | None, dry_run: bool, now: datetime | None
) -> UndoResult:
    data = path.read_bytes()
    problems = check(path, known_scripts)
    if problems:
        listed = "; ".join(f"line {p.line}: {p.reason}" for p in problems)
        raise ValueError(f"{path} is damaged ({len(problems)} problem(s): {listed})")
    lines = data.splitlines(keepends=True)
    last = max((i for i, raw in enumerate(lines) if raw.strip()), default=None)
    if last is None:
        raise LookupError(f"{path} has no entries to undo")
    entry = _validate(json.loads(lines[last].decode("utf-8")), path, last + 1)
    kept = b"".join(lines[:last])
    remaining = sum(1 for raw in lines[:last] if raw.strip())
    stamp = (now or datetime.now(UTC)).astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    backup = path.with_name(f"{path.name}.{stamp}.bak")
    if dry_run:
        return UndoResult(entry, backup, remaining, False)
    backup = _write_backup(data, backup)
    if path.read_bytes() != data:  # a writer without the lock got in: change nothing
        raise ValueError(f"{path} changed while undoing; nothing was removed, try again")
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(kept)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        with suppress(FileNotFoundError):
            os.unlink(temporary)
    return UndoResult(entry, backup, remaining, True)


def _write_backup(data: bytes, wanted: Path) -> Path:
    """Write `data` to `wanted`, or to `wanted` with `-2`, `-3`... before `.bak` if taken."""
    for n in itertools.count(1):
        target = wanted if n == 1 else wanted.with_name(f"{wanted.stem}-{n}{wanted.suffix}")
        fd, temporary = tempfile.mkstemp(prefix=f".{wanted.name}.", dir=wanted.parent)
        try:
            with os.fdopen(fd, "wb") as output:
                output.write(data)
                output.flush()
                os.fsync(output.fileno())
            try:
                _publish_no_clobber(Path(temporary), target)
            except FileExistsError:
                continue
            return target
        finally:
            with suppress(FileNotFoundError):
                os.unlink(temporary)
    raise AssertionError("unreachable")


@dataclass(frozen=True)
class Problem:
    """One thing wrong with a log: the line it is on and why."""

    line: int
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {"line": self.line, "reason": self.reason}


def check(path: Path, known_scripts: set[str] | frozenset[str] | None = None) -> list[Problem]:
    """Report every problem of a JSONL log without stopping at the first; read-only.

    Covers a line that is not JSON or fails entry validation (including an impossible
    date), a script id outside `known_scripts` (when given), and a date earlier than the
    one on the last valid line before it.

    Raises:
        FileNotFoundError: If `path` does not exist.
    """
    text = path.read_text(encoding="utf-8")
    problems: list[Problem] = []
    last: tuple[int, str] | None = None
    for n, raw in enumerate(text.splitlines(), 1):
        if not raw.strip():
            continue
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError as e:
            problems.append(Problem(n, f"invalid JSON ({e.msg})"))
            continue
        try:
            entry = _validate(obj, path, n)
        except ValueError as e:
            problems.append(Problem(n, str(e).removeprefix(f"{path}:{n}: ")))
            continue
        if known_scripts is not None and entry["script"] not in known_scripts:
            problems.append(Problem(n, f"unknown script {entry['script']!r}"))
        day = date.fromisoformat(entry["date"]).isoformat()
        if last is not None and day < last[1]:
            problems.append(Problem(n, f"date {day} is earlier than {last[1]} on line {last[0]}"))
        if last is None or day >= last[1]:
            last = (n, day)
    return problems


def _publish_no_clobber(temporary: Path, destination: Path) -> None:
    """Move `temporary` to `destination` in one step that fails if it already exists.

    `temporary` is a complete, fsynced file in `destination.parent`.  A hard link is
    created atomically and raises `FileExistsError` when the name is taken, so a
    destination created after the early existence check (for example by a concurrent
    import) is never replaced.  The caller removes `temporary`.

    Where hard links are unavailable (`_NO_HARD_LINKS`), the staged file is renamed
    into place with an OS-level non-replacing rename (`_rename_noreplace`), so a
    reader sees either no file or the whole file, never a partial one.  Only where
    the platform or filesystem has no such rename is an exclusive create and copy
    used: still no-clobber, and if that write fails only the inode this call created
    is removed, so a concurrent `--overwrite` that has already replaced the path is
    left intact.
    """
    try:
        os.link(temporary, destination)
        return
    except FileExistsError:
        raise FileExistsError(f"destination exists (use --overwrite): {destination}") from None
    except OSError as e:
        if e.errno not in _NO_HARD_LINKS:
            raise
    if _rename_noreplace(temporary, destination):
        return
    data = temporary.read_bytes()
    try:
        fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise FileExistsError(f"destination exists (use --overwrite): {destination}") from None
    owned = None
    try:
        owned = os.fstat(fd)
        with os.fdopen(fd, "wb") as output:
            fd = -1
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
    except BaseException:
        if fd >= 0:
            if owned is None:
                with suppress(OSError):
                    owned = os.fstat(fd)
            with suppress(OSError):
                os.close(fd)
        _unlink_if_same_inode(destination, owned)
        raise


_RENAME_UNSUPPORTED = frozenset(
    code
    for code in (
        getattr(errno, "ENOSYS", None),
        getattr(errno, "EINVAL", None),
        getattr(errno, "ENOTSUP", None),
        getattr(errno, "EOPNOTSUPP", None),
        getattr(errno, "EPERM", None),
    )
    if code is not None
)


def _rename_noreplace(source: Path, destination: Path) -> bool:
    """Rename `source` to `destination` atomically, never replacing `destination`.

    Returns True when the rename happened and False when this platform or filesystem
    has no non-replacing rename (the caller then falls back).  Raises
    `FileExistsError` when `destination` exists, and `OSError` for any other failure.
    Windows `os.rename` already refuses to replace; Linux uses `renameat2` with
    `RENAME_NOREPLACE` and macOS `renamex_np` with `RENAME_EXCL`, both through the
    standard library's `ctypes`.
    """
    exists = FileExistsError(f"destination exists (use --overwrite): {destination}")
    if sys.platform == "win32":
        try:
            os.rename(source, destination)
        except FileExistsError:
            raise exists from None
        return True
    if sys.platform not in ("linux", "darwin"):
        return False
    try:
        libc = ctypes.CDLL(ctypes.util.find_library("c") or None, use_errno=True)
        if sys.platform == "darwin":
            call = libc.renamex_np
            call.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
            args: tuple[Any, ...] = (os.fsencode(source), os.fsencode(destination), 0x4)
        else:
            call = libc.renameat2
            call.argtypes = [
                ctypes.c_int,
                ctypes.c_char_p,
                ctypes.c_int,
                ctypes.c_char_p,
                ctypes.c_uint,
            ]
            at_fdcwd = -100
            args = (at_fdcwd, os.fsencode(source), at_fdcwd, os.fsencode(destination), 0x1)
        call.restype = ctypes.c_int
    except (AttributeError, OSError):
        return False  # no libc, or an old libc without the symbol
    ctypes.set_errno(0)
    if call(*args) == 0:
        return True
    code = ctypes.get_errno()
    if code == errno.EEXIST:
        raise exists
    if code in _RENAME_UNSUPPORTED:
        return False
    raise OSError(code, os.strerror(code), str(destination))


def _unlink_if_same_inode(path: Path, owned: os.stat_result | None) -> None:
    """Unlink `path` only when it still names the inode `owned` describes."""
    if owned is None:
        return
    try:
        current = path.stat()
    except FileNotFoundError:
        return
    if (current.st_dev, current.st_ino) == (owned.st_dev, owned.st_ino):
        with suppress(FileNotFoundError):
            path.unlink()


_NO_HARD_LINKS = frozenset(
    code
    for code in (
        getattr(errno, "EPERM", None),
        getattr(errno, "ENOTSUP", None),
        getattr(errno, "EOPNOTSUPP", None),
        getattr(errno, "EXDEV", None),
        getattr(errno, "EMLINK", None),
        getattr(errno, "ENOSYS", None),
    )
    if code is not None
)


def _score_problem(scores: object) -> str | None:
    """Why a `scores` value is invalid, or None when it is a sound criterion -> 0..3 map."""
    if not isinstance(scores, dict) or not scores:
        return "scores must be a non-empty object of criterion: score"
    for key, value in scores.items():
        if key not in SCORE_CRITERIA:
            return f"unknown score criterion {key!r} (known: {', '.join(SCORE_CRITERIA)})"
        if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= MAX_SCORE:
            return f"score {key!r} must be a whole number 0-{MAX_SCORE}"
    return None


def streaks(entries: list[dict], today: date) -> tuple[int, int]:
    """(current, longest) streak of consecutive practice days.

    Current counts back from today, or from yesterday if today is not logged yet.
    """
    days = sorted({date.fromisoformat(e["date"]) for e in entries})
    if not days:
        return 0, 0
    longest = run = 1
    for a, b in itertools.pairwise(days):
        run = run + 1 if b - a == timedelta(days=1) else 1
        longest = max(longest, run)
    have = set(days)
    cur = today if today in have else today - timedelta(days=1)
    current = 0
    while cur in have:
        current += 1
        cur -= timedelta(days=1)
    return current, longest


def summarize(entries: list[dict], today: date) -> dict:
    """Aggregate log entries into totals, daily-minimum status and streaks."""
    per: defaultdict[str, dict[str, Any]] = defaultdict(
        lambda: {"minutes": 0, "characters": 0, "lines": 0, "days": set()}
    )
    by_day: defaultdict[str, int] = defaultdict(int)
    for e in entries:
        p = per[e["script"]]
        p["minutes"] += e["minutes"]
        p["characters"] += e["characters"]
        p["lines"] += e["lines"]
        p["days"].add(e["date"])
        by_day[e["date"]] += e["minutes"]
    current, longest = streaks(entries, today)
    return {
        "sittings": len(entries),
        "days": len(by_day),
        "minutes": sum(by_day.values()),
        "characters": sum(p["characters"] for p in per.values()),
        "lines": sum(p["lines"] for p in per.values()),
        "today_minutes": by_day.get(today.isoformat(), 0),
        "daily_minimum_met": by_day.get(today.isoformat(), 0) >= DAILY_MINIMUM_MINUTES,
        "current_streak": current,
        "longest_streak": longest,
        "scripts": {s: {**v, "days": len(v["days"])} for s, v in sorted(per.items())},
    }


def format_summary(s: dict) -> str:
    """Render a `summarize` result as the multi-line text the CLI prints."""
    out = [
        f"sittings {s['sittings']} on {s['days']} days: {s['minutes']} min, "
        f"{s['characters']} characters, {s['lines']} lines",
        f"today: {s['today_minutes']}/{DAILY_MINIMUM_MINUTES} min "
        f"({'met' if s['daily_minimum_met'] else 'not yet'})",
        f"streak: current {s['current_streak']}, longest {s['longest_streak']}",
    ]
    for name, v in s["scripts"].items():
        out.append(
            f"  {name}: {v['minutes']} min, {v['characters']} chars, "
            f"{v['lines']} lines, {v['days']} days"
        )
    return "\n".join(out)


def streak_report(entries: list[dict], as_of: date) -> dict[str, Any]:
    """Current and longest streak, days practised in the last 7 and 28, and the
    gap since the last entry on or before `as_of`, with the same date rules as `summarize`: every
    entry counts, and the current streak counts back from `as_of`, or from
    yesterday when `as_of` itself is not logged."""
    summary = summarize(entries, as_of)
    days = sorted({date.fromisoformat(e["date"]) for e in entries})
    up_to = [d for d in days if d <= as_of]
    last = up_to[-1] if up_to else None
    return {
        "current_streak": summary["current_streak"],
        "longest_streak": summary["longest_streak"],
        "practised_last_7": sum(1 for d in days if as_of - timedelta(days=6) <= d <= as_of),
        "practised_last_28": sum(1 for d in days if as_of - timedelta(days=27) <= d <= as_of),
        "last_entry": last.isoformat() if last else None,
        "days_since_last_entry": (as_of - last).days if last is not None else None,
    }


def format_streak(figures: dict[str, Any], as_of: date) -> str:
    """Render `streak_report` figures as the text the CLI prints."""
    lines = [
        f"streak: current {figures['current_streak']}, longest {figures['longest_streak']}",
        (
            f"practised {figures['practised_last_7']} of the last 7 days, "
            f"{figures['practised_last_28']} of the last 28"
        ),
    ]
    last = figures["last_entry"]
    if last is None:
        lines.append("no entries yet")
    else:
        gap = figures["days_since_last_entry"]
        when = "today" if gap == 0 else f"{gap} days ago"
        lines.append(f"last entry {last} ({when})")
    return "\n".join(lines)
