"""Tests for the founding-text audit and the `hand-script founding` command."""

from __future__ import annotations

import json

import pytest

from hand_script.cli import main
from hand_script.curriculum import load_language_map
from hand_script.founding import audit, format_audit, load_founding_texts


def test_audit_covers_every_pathway() -> None:
    report = audit()
    lmap = load_language_map()
    total = sum(len(lang.pathways) for lang in lmap.languages)
    assert report["summary"]["pathways"] == total == 21
    assert report["summary"]["entries"] == total
    assert report["coverage_gaps"] == []
    keys = {
        "language",
        "pathway",
        "work",
        "edition",
        "edition_status",
        "public_domain",
        "verification",
        "verification_note",
        "has_passage",
        "word_count",
    }
    assert all(set(e) == keys for e in report["entries"])


def test_audit_counts_match_registry() -> None:
    reg = load_founding_texts()
    report = audit(reg)
    s = report["summary"]
    assert s["needs_verification"] == len(reg.needing_verification())
    assert s["certain"] + s["needs_verification"] == s["entries"]
    assert s["without_passage"] == sum(1 for t in reg.texts if t.passage is None)
    for e in report["entries"]:
        if e["verification"] == "needs-verification":
            assert e["verification_note"]


def test_every_unverified_note_names_the_witness() -> None:
    for t in load_founding_texts().needing_verification():
        assert t.verification_note and "not consulted" in t.verification_note, t.pathway


def test_format_audit_lists_notes() -> None:
    text = format_audit(audit())
    assert "21 of 21 pathways" in text
    assert "check:" in text


def test_audit_reports_gaps_and_strict_exit(monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    reg = load_founding_texts()
    short = type(reg)(schema=reg.schema, scope=reg.scope, texts=reg.texts[1:])
    report = audit(short)
    assert len(report["coverage_gaps"]) == 1
    assert "GAP" in format_audit(report)
    monkeypatch.setattr("hand_script.cli.load_founding_texts", lambda: short)
    assert main(["founding", "--audit", "--json"]) == 1
    capsys.readouterr()
    full = load_founding_texts()
    monkeypatch.setattr("hand_script.cli.load_founding_texts", lambda: full)
    assert main(["founding", "--audit", "--json"]) == 0
    assert main(["founding", "--audit", "--json", "--strict"]) == 1  # unverified entries
    capsys.readouterr()


def test_cli_audit_json_is_deterministic(capsys) -> None:
    assert main(["founding", "--audit", "--json"]) == 0
    first = capsys.readouterr().out
    assert main(["founding", "--audit", "--json", "--strict"]) == 1
    second = capsys.readouterr().out
    assert first == second
    assert json.loads(first)["summary"]["entries"] == 21


def test_cli_language_inspection(capsys) -> None:
    assert main(["founding", "--language", "latin"]) == 0
    assert "latin / classical-augustan" in capsys.readouterr().out
    assert main(["founding", "--audit", "--language", "latin", "--json"]) == 0
    entries = json.loads(capsys.readouterr().out)["entries"]
    assert {e["language"] for e in entries} == {"latin"}


def test_language_scoped_audit_recomputes_summary_and_strict(monkeypatch, capsys) -> None:
    report = audit(language="latin")
    assert report["summary"]["pathways"] == report["summary"]["entries"] == 2
    assert report["summary"]["needs_verification"] == 0
    assert report["summary"]["without_passage"] == 0
    reg = load_founding_texts()
    short = type(reg)(
        schema=reg.schema,
        scope=reg.scope,
        texts=tuple(t for t in reg.texts if t.language != "geez"),
    )
    assert audit(short, language="latin")["coverage_gaps"] == []
    monkeypatch.setattr("hand_script.cli.load_founding_texts", lambda: short)
    assert main(["founding", "--audit", "--language", "latin", "--strict"]) == 0
    capsys.readouterr()
    assert main(["founding", "--audit", "--language", "geez", "--json"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["coverage_gaps"] == [{"language": "geez", "pathway": "axumite-liturgical"}]
    capsys.readouterr()


def test_founding_language_completes() -> None:
    from hand_script import completion

    assert completion.REGISTRY_ARGUMENTS[(("founding",), "language")][0] == "founding-languages"
