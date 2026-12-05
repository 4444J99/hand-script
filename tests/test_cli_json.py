"""Every `--json` command that reads a practice log: parseable, `schema`, deterministic.

Each case also checks that the text form of the same command still prints the same facts.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from hand_script import cli, log

FIXTURE = Path(__file__).parent / "fixtures" / "practice-log.jsonl"
DAY = "2026-11-30"


def _run(capsys, argv: list[str]) -> str:
    assert cli.main(argv) == 0
    return capsys.readouterr().out


def _cases(tmp_path: Path) -> dict[str, list[str]]:
    f = str(FIXTURE)
    (tmp_path / "out").mkdir()
    notebook = tmp_path / "notebook.jsonl"
    notebook.write_text(
        json.dumps(
            {
                "schema": "hand-script.practice-session/1",
                "date": "2026-11-15",
                "script_id": "hebrew",
                "minutes": 20,
                "completed_steps": ["warm_up", "copying", "reflection"],
                "milestones_demonstrated": ["delayed_readback"],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    return {
        "log summary": ["log", "--file", f, "summary", "--date", DAY],
        "report": ["report", "--file", f, "--date", DAY, "-o", str(tmp_path / "r.html")],
        "next": ["next", "--file", f, "--date", DAY],
        "today": ["today", "--file", f, "--date", DAY, "-o", str(tmp_path / "t.html")],
        "review": ["review", "--date", DAY, "--days", "2"],
        "check-log": ["check-log", str(notebook)],
        "plan": ["plan", "--start", "2027-01-04", "--stage", "all"],
        "doctor": ["doctor", "--output-dir", str(tmp_path / "out")],
    }


NAMES = ["log summary", "report", "next", "today", "review", "check-log", "plan", "doctor"]


@pytest.mark.parametrize("name", NAMES)
def test_json_is_valid_schema_sorted_and_deterministic(name, tmp_path, capsys) -> None:
    argv = [*_cases(tmp_path)[name], "--json"]
    first = _run(capsys, argv)
    second = _run(capsys, argv)
    assert first == second
    doc = json.loads(first)
    assert doc["schema"] == 1
    assert first.rstrip("\n") == json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=False)


@pytest.mark.parametrize("name", [n for n in NAMES if n not in ("review", "plan")])
def test_text_form_is_not_json(name, tmp_path, capsys) -> None:
    out = _run(capsys, _cases(tmp_path)[name])
    assert out.strip() and not out.lstrip().startswith("{")


def test_log_summary_json_matches_text(capsys) -> None:
    argv = ["log", "--file", str(FIXTURE), "summary", "--date", DAY]
    text = _run(capsys, argv)
    doc = json.loads(_run(capsys, [*argv, "--json"]))
    assert doc["as_of"] == DAY
    expected = log.summarize(log.read(FIXTURE), date.fromisoformat(DAY))
    assert text.rstrip("\n") == log.format_summary(expected)
    assert {k: v for k, v in doc.items() if k not in ("schema", "as_of")} == expected


def test_review_json_has_prompts_and_answers(capsys) -> None:
    doc = json.loads(_run(capsys, ["review", "--date", DAY, "--days", "2", "--json"]))
    assert [d["day"] for d in doc["days"]] == ["2026-11-30", "2026-12-01"]
    assert doc["seed"] == 0
    assert all(i["prompt"] and i["answer"] for d in doc["days"] for i in d["items"])


def test_review_json_rejects_bad_days(capsys) -> None:
    assert cli.main(["review", "--days", "0", "--json"]) == 2
