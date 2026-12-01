"""Append-only JSONL practice log, summaries and streaks."""

from __future__ import annotations

import itertools
import json
import unicodedata
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

DEFAULT_PATH = Path("data/practice-log.jsonl")
DAILY_MINIMUM_MINUTES = 10  # the owner's daily minimum for script copying
# Self-assessment criteria a sitting may be scored on (see `assess.py`), each 0..MAX_SCORE.
SCORE_CRITERIA = ("proportion", "slant", "spacing", "stroke-order", "joins")
MAX_SCORE = 3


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


def append(path: Path, entry: dict) -> None:
    """Append one entry as a JSON line, creating the parent directory if needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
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
    per = defaultdict(lambda: {"minutes": 0, "characters": 0, "lines": 0, "days": set()})
    by_day = defaultdict(int)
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
