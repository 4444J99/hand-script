"""Per-script vocabulary from the founding-text passages (`hand_script.vocabulary`)."""

from __future__ import annotations

import json
import unicodedata
from datetime import date
from html import escape
from pathlib import Path

import pytest

from hand_script import cli, packet, paper, scripts, site, vocabulary
from hand_script.etymology import load_lexical_network

ALL = scripts.available()


def _glossed(sid: str) -> list[tuple[int, dict]]:
    data = scripts.load(sid)
    return [(n, w) for n, c in enumerate(data["copy_lines"], 1) for w in c.get("words") or []]


def test_key_is_nfc_and_case_folded() -> None:
    nfd = unicodedata.normalize("NFD", "Μῆνιν")
    assert vocabulary.key(nfd) == vocabulary.key("μῆνιν")
    assert vocabulary.key("μῆνιν") != vocabulary.key("μηνιν")  # accents are kept


@pytest.mark.parametrize("sid", ALL)
def test_every_glossed_word_is_in_the_vocabulary_exactly_once(sid: str) -> None:
    data = scripts.load(sid)
    words = vocabulary.vocabulary(data)
    keys = [vocabulary.key(w.form) for w in words]
    assert len(keys) == len(set(keys))
    glossed = _glossed(sid)
    assert words, sid
    by_key = {vocabulary.key(w.form): w for w in words}
    for n, w in glossed:
        entry = by_key[vocabulary.key(w["w"])]
        assert w["g"] in entry.glosses
        assert n in {o.line for o in entry.occurrences}
    # every occurrence is accounted for, and nothing is invented
    assert sum(o.count for w in words for o in w.occurrences) == len(glossed)
    sources = {n: c["source"] for n, c in enumerate(data["copy_lines"], 1)}
    for w in words:
        assert set(w.glosses) <= {g["g"] for _, g in glossed}
        assert w.form in {g["w"] for _, g in glossed}
        for o in w.occurrences:
            assert o.source == sources[o.line]


def test_greek_order_glosses_and_counts() -> None:
    words = vocabulary.vocabulary(scripts.load("greek"))
    assert words[0].form == "μῆνιν"
    assert words[0].glosses == ("wrath (accusative)",)
    assert [o.line for o in words[0].occurrences] == [1]
    plain = next(w for w in words if w.form == "μηνιν")
    assert plain.occurrences[0].source == "Iliad 1.1 (plain)"
    slovo = next(w for w in vocabulary.vocabulary(scripts.load("cyrillic")) if w.form == "Слово")
    assert [(o.line, o.count) for o in slovo.occurrences] == [(1, 3), (2, 3)]
    assert "(x3)" in slovo.lines()


def test_roots_come_only_from_cognate_or_word_formation_edges() -> None:
    cyr = {w.form: w for w in vocabulary.vocabulary(scripts.load("cyrillic"))}
    (root,) = cyr["имя"].roots
    assert (root.form, root.language, root.relation, root.via) == (
        "*h₁nómn̥",
        "proto-indo-european",
        "cognate",
        "ru-name",
    )
    oe = {w.form: w for w in vocabulary.vocabulary(scripts.load("old-english"))}
    assert [r.form for r in oe["Fæder"].roots] == ["*ph₂tḗr"]
    # 知 is in the map, but linked to *ǵneh₃- only by `comparison`: no root.
    hanzi = {w.form: w for w in vocabulary.vocabulary(scripts.load("hanzi"))}
    assert "知" in hanzi and hanzi["知"].roots == ()
    assert vocabulary.roots_for("ogham", "anything") == ()

    net = load_lexical_network()
    nodes = net.nodes_by_id()
    linked = {(e.source, e.target, e.relation) for e in net.edges}
    for sid in ALL:
        for w in vocabulary.vocabulary(scripts.load(sid)):
            for r in w.roots:
                via = nodes[r.via]
                assert (via.script, via.language) == vocabulary.LEXICAL_SOURCES[sid]
                assert vocabulary.key(via.form) == vocabulary.key(w.form)
                root_id = next(
                    n.id for n in net.nodes if n.form == r.form and n.language == r.language
                )
                if r.relation == "cognate":
                    assert nodes[root_id].kind == "root"
                    assert (root_id, r.via, "cognate") in linked or (
                        r.via,
                        root_id,
                        "cognate",
                    ) in linked
                else:
                    assert (root_id, r.via, "word_formation") in linked


def test_word_formation_bases_are_reported() -> None:
    net = load_lexical_network()
    roots = vocabulary.roots_for("hanzi", "林", net)
    assert [(r.form, r.relation) for r in roots] == [("木", "word_formation")]
    assert roots[0].label().startswith("from 木")


def test_lexical_sources_name_real_scripts_and_languages() -> None:
    net = load_lexical_network()
    pairs = {(n.script, n.language) for n in net.nodes}
    for sid, pair in vocabulary.LEXICAL_SOURCES.items():
        assert sid in ALL
        assert pair in pairs


@pytest.mark.parametrize("sid", ALL)
def test_word_list_and_self_test_sheets(sid: str) -> None:
    data = scripts.load(sid)
    words = vocabulary.vocabulary(data)
    wl = vocabulary.word_list_sheet(data)
    st = vocabulary.self_test_sheet(data)
    assert wl.count('<td class="w"') == len(words)
    for w in words:
        assert escape(w.form) in wl and escape(w.gloss) in wl and escape(w.lines()) in wl
        assert escape(vocabulary.prompt(w)) in st
    for c in data["copy_lines"]:
        assert escape(c["source"]) in wl
    assert escape(data.get("translit_system") or "not recorded in the data file") in wl
    assert escape(vocabulary.NORMALIZATION) in wl
    # two parts, every word in each, the answers in the fold-under column
    assert st.count('<table class="fold">') == 2
    assert st.count('<td class="blank">') == 2 * len(words)
    assert st.count('<td class="a') == 2 * len(words)
    part_a, part_b = st.split("B. Meaning to word")
    for w in words:
        assert escape(w.gloss) in part_a
        assert escape(w.form) in part_b
    for p in paper.PAPERS:
        assert paper.audit(paper.apply(wl, p), p) == [], (sid, p)
        assert paper.audit(paper.apply(st, p), p) == [], (sid, p)


def test_sheets_cite_editions() -> None:
    arabic = scripts.load("arabic")
    wl = vocabulary.word_list_sheet(arabic)
    assert escape(arabic["copy_lines"][0]["edition"]) in wl
    assert vocabulary.edition({"text": "no such line"}) == ""


def test_empty_script_raises() -> None:
    empty = {**scripts.load("greek"), "copy_lines": []}
    assert vocabulary.vocabulary(empty) == []
    with pytest.raises(ValueError):
        vocabulary.word_list_sheet(empty)
    with pytest.raises(ValueError):
        vocabulary.self_test_sheet(empty)
    assert vocabulary.met_lines(empty, 3, 2) == set()


def test_met_lines() -> None:
    greek = scripts.load("greek")  # three copy lines
    assert vocabulary.met_lines(greek, 0, 0) == set()
    assert vocabulary.met_lines(greek, 0, 1) == {0}
    assert vocabulary.met_lines(greek, 0, 2) == {0, 1}
    assert vocabulary.met_lines(greek, 0, 6) == {0, 1, 2}
    assert vocabulary.met_lines(greek, 1, 0) == {0, 1, 2}


@pytest.mark.parametrize("sid", ALL)
def test_week_words_draw_only_from_lines_already_met(sid: str) -> None:
    data = scripts.load(sid)
    for wi in (0, 1, 5):
        days = vocabulary.week_words(data, wi)
        assert len(days) == 7
        assert days == vocabulary.week_words(data, wi)  # deterministic
        for d, items in enumerate(days):
            met = vocabulary.met_lines(data, wi, d)
            if not met:
                assert items == []
                continue
            assert 1 <= len(items) <= vocabulary.VOCAB_PER_DAY
            assert len({w.form for w in items}) == len(items)
            for w in items:
                assert any(o.line - 1 in met for o in w.occurrences)
    assert vocabulary.week_words(data, 0)[0] == []


def test_week_words_advance() -> None:
    greek = scripts.load("greek")
    assert vocabulary.week_words(greek, 1) != vocabulary.week_words(greek, 2)


def test_packet_has_word_recall_and_answers() -> None:
    greek = scripts.load("greek")
    first = packet.packet(greek, [], date(2026, 12, 1))
    assert first.count("Words already met") == 6  # nothing is met before day 1
    vocab = vocabulary.week_words(greek, 0)
    key = first.split("<h2>Answer key</h2>", 1)[1]
    for items in vocab:
        for w in items:
            assert escape(vocabulary.prompt(w)) in first
            assert escape(w.form) in key
    entries = [
        {
            "date": "2026-11-24",
            "script": "greek",
            "minutes": 10,
            "characters": 0,
            "lines": 0,
            "focus": "",
            "note": "",
        }
    ]
    later = packet.packet(greek, entries, date(2026, 12, 1))
    assert later.count("Words already met") == 7
    assert later.count("<section") == 8
    for p in paper.PAPERS:
        assert paper.audit(paper.apply(later, p), p) == []


def test_site_lists_vocabulary_pages() -> None:
    names = {(p.filename, p.kind) for p in site.pages(date(2026, 12, 1))}
    for sid in ALL:
        assert (f"{sid}-vocabulary.html", "vocabulary") in names
        assert (f"{sid}-vocab-test.html", "vocab-test") in names
    assert site.KIND_LABEL["vocabulary"] == "Vocabulary lists"


def test_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "v.html"
    assert cli.main(["vocab", "greek", "-o", str(out)]) == 0
    assert out.read_text(encoding="utf-8") == vocabulary.word_list_sheet(scripts.load("greek"))
    assert str(out) in capsys.readouterr().out
    test = tmp_path / "t.html"
    assert cli.main(["vocab", "arabic", "--test", "--paper", "letter", "-o", str(test)]) == 0
    html = test.read_text(encoding="utf-8")
    assert "vocabulary self-test" in html and "size: letter" in html.lower()
    capsys.readouterr()
    assert cli.main(["vocab", "cyrillic", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["script"] == "cyrillic"
    imya = next(w for w in data["words"] if w["form"] == "имя")
    assert imya["roots"][0]["form"] == "*h₁nómn̥"
    assert imya["lines"] == [{"line": 3, "source": "Matthew 6:9 (Russian Synodal)", "count": 1}]
