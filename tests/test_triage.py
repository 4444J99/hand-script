"""Counterfactual corpus triage: ranking, determinism, CLI, and edge cases."""

from __future__ import annotations

import json
from pathlib import Path

try:
    from hand_script import corpus, triage
    from hand_script.cli import main
except ImportError:  # pragma: no cover - module absent on some bases
    import pytest

    pytest.skip("triage module not available", allow_module_level=True)

ROOT = Path(__file__).parent.parent
CORPUS = ROOT / "corpus" / "chaucer_gp_skeat.txt"
TRIAGE = ROOT / "corpus" / "chaucer_gp_skeat.triage.json"
REPORT = ROOT / "corpus" / "chaucer_gp_skeat.report.json"

# "were" counted with a pronounced final -e makes this line 11 syllables ending on "See"
WERE_LINE = b"G.1\tWhan they were wonne; and in the Grete See\n"


class TriageTests:
    pass


def test_no_final_e_for_were_fixes_the_line_and_breaks_nothing():
    result = triage.triage(WERE_LINE, "x.txt", "x")
    were = next(c for c in result["candidates"] if c["word"] == "were")
    assert (were["variant"], were["fixed"], were["broken"], were["gain"]) == ("no_final_e", 1, 0, 1)
    assert were["fixed_refs"] == ["G.1"]
    assert result["baseline"] == {"total": 1, "passed": 0, "failed": 1}


def test_a_passing_corpus_has_no_candidates():
    data = b"A.1\tWhan that Aprille with his shoures soote\n"
    result = triage.triage(data, "x.txt", "x")
    assert result["baseline"]["failed"] == 0
    assert result["candidates"] == []


def test_empty_corpus_raises():
    import pytest

    with pytest.raises(corpus.CorpusError):
        triage.triage(b"", "x.txt", "x")
    with pytest.raises(corpus.CorpusError):
        triage.triage(b"# nothing\n", "x.txt", "x")


def test_gain_counts_lines_broken_as_well_as_fixed():
    data = b"A.1\tAnd he hadde seyn the world so wyde\nA.2\tHe hadde a berd as brood as any spade\n"
    result = triage.triage(data, "x.txt", "x")
    for cand in result["candidates"]:
        assert cand["gain"] == cand["fixed"] - cand["broken"]


def test_output_is_deterministic_and_respects_top():
    one = triage.triage(CORPUS.read_bytes(), CORPUS.name, CORPUS.stem, top=5)
    two = triage.triage(CORPUS.read_bytes(), CORPUS.name, CORPUS.stem, top=5)
    assert corpus.dumps(one) == corpus.dumps(two)
    assert len(one["candidates"]) == 5
    assert one["candidates_considered"] > 5


def test_candidates_are_sorted_by_gain_descending():
    result = json.loads(TRIAGE.read_text("utf-8"))
    gains = [c["gain"] for c in result["candidates"]]
    assert gains == sorted(gains, reverse=True)


def test_ties_are_broken_deterministically():
    result = triage.triage(CORPUS.read_bytes(), CORPUS.name, CORPUS.stem, top=10000)
    keys = [
        (-c["gain"], -c["in_failing_lines"], c["word"], c["variant"]) for c in result["candidates"]
    ]
    assert keys == sorted(keys)


def test_a_candidate_can_fix_nothing():
    result = triage.triage(CORPUS.read_bytes(), CORPUS.name, CORPUS.stem, top=10000)
    zeros = [c for c in result["candidates"] if c["fixed"] == 0]
    assert zeros, "expected at least one candidate that fixes no lines"
    for c in zeros:
        assert c["gain"] == c["fixed"] - c["broken"]
        assert len(c["fixed_refs"]) == 0


def test_committed_triage_reproduces_and_agrees_with_the_report():
    expected = corpus.dumps(triage.triage(CORPUS.read_bytes(), CORPUS.name, CORPUS.stem))
    assert TRIAGE.read_text("utf-8") == expected
    summary = json.loads(REPORT.read_text("utf-8"))["summary"]
    base = json.loads(TRIAGE.read_text("utf-8"))["baseline"]
    assert (base["total"], base["passed"], base["failed"]) == (
        summary["total"],
        summary["passed"],
        summary["failed"],
    )


def test_cli_writes_triage_and_reports_counts(tmp_path, capsys):
    src = tmp_path / "v.txt"
    src.write_bytes(WERE_LINE)
    out = tmp_path / "t.json"
    assert main(["triage-corpus", str(src), "-o", str(out), "--top", "3"]) == 0
    assert "1 failing lines" in capsys.readouterr().err
    assert json.loads(out.read_text("utf-8"))["schema"] == triage.SCHEMA


def test_cli_reports_unreadable_and_empty_input(tmp_path, capsys):
    assert main(["triage-corpus", str(tmp_path / "missing.txt")]) == 2
    empty = tmp_path / "empty.txt"
    empty.write_text("# nothing\n", "utf-8")
    assert main(["triage-corpus", str(empty)]) == 2
    assert capsys.readouterr().err.count("triage-corpus:") == 2


def test_variant_keeps_the_existing_entry_ipa():
    from hand_script.middle_english.lexicon import DEFAULT_LEXICON

    entry = triage._variant_entry("every", DEFAULT_LEXICON, "syncope")
    assert entry is not None and entry.ipa == DEFAULT_LEXICON["every"].ipa


def test_variant_entry_returns_none_for_non_final_e():
    from hand_script.middle_english.lexicon import merge

    base = merge(None)
    # "the" has no final -e; no_final_e variant should be None
    # find a word without final_e
    from hand_script.middle_english.phonology import analyze

    for word in ["the", "and", "of"]:
        a = analyze(word, base)
        if not a.final_e:
            assert triage._variant_entry(word, base, "no_final_e") is None
            break


def test_variant_entry_returns_none_for_one_syllable_core():
    from hand_script.middle_english.lexicon import merge

    base = merge(None)
    assert triage._variant_entry("were", base, "syncope") is None


def test_cli_rejects_non_positive_top(tmp_path, capsys):
    src = tmp_path / "v.txt"
    src.write_bytes(WERE_LINE)
    assert main(["triage-corpus", str(src), "--top", "0"]) == 2
    assert "--top" in capsys.readouterr().err


def test_fixed_refs_capped_at_five():
    result = triage.triage(CORPUS.read_bytes(), CORPUS.name, CORPUS.stem, top=10000)
    for c in result["candidates"]:
        assert len(c["fixed_refs"]) <= 5


def test_candidate_structure():
    result = triage.triage(WERE_LINE, "x.txt", "x")
    assert result["schema"] == triage.SCHEMA
    expected_keys = {"schema", "source", "baseline", "candidates", "candidates_considered"}
    assert set(result.keys()) == expected_keys
    assert set(result["source"].keys()) == {"file"}
    cand = result["candidates"][0]
    assert set(cand.keys()) == {
        "word",
        "variant",
        "in_failing_lines",
        "fixed",
        "broken",
        "gain",
        "fixed_refs",
    }
    assert cand["variant"] in triage.VARIANTS
