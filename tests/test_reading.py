"""Reading passages (`hand_script.reading`): data, word-list flags, grades, sheet, CLI, site."""

from __future__ import annotations

import contextlib
import copy
import io
import json
import unicodedata
from datetime import date
from html import escape
from pathlib import Path

import pytest

from hand_script import alphabet_schema, cli, paper, reading, scripts, site, vocabulary

WITH_LISTS = reading.scripts_with_word_lists()


def _word_list(sid: str) -> set[str]:
    return {vocabulary.key(w.form) for w in vocabulary.vocabulary(scripts.load(sid))}


def test_the_registry_is_sound() -> None:
    assert reading.load()["schema"] == reading.SCHEMA
    assert reading.audit() == []


def test_every_script_with_a_word_list_has_two_or_three_passages() -> None:
    assert len(WITH_LISTS) >= 26
    assert set(reading.load()["scripts"]) == set(WITH_LISTS)
    for sid in WITH_LISTS:
        assert reading.MIN_PASSAGES <= len(reading.entries(sid)) <= reading.MAX_PASSAGES, sid


@pytest.mark.parametrize("sid", WITH_LISTS)
def test_every_passage_records_source_edition_and_public_domain(sid: str) -> None:
    for e in reading.entries(sid):
        for field in ("source", "edition", "public_domain_note", "translit", "translation"):
            assert e[field].strip(), (sid, field)
        assert e["public_domain"] == "public-domain"


@pytest.mark.parametrize("sid", WITH_LISTS)
def test_every_word_is_in_the_word_list_or_flagged(sid: str) -> None:
    known = _word_list(sid)
    for e in reading.entries(sid):
        for w in e["words"]:
            in_list = vocabulary.key(w["w"]) in known
            # in the word list, or flagged; and never flagged when it is in the list
            assert in_list or w.get("new") is True, (sid, w["w"])
            assert not (in_list and w.get("new")), (sid, w["w"])


@pytest.mark.parametrize("sid", WITH_LISTS)
def test_the_words_spell_the_passage(sid: str) -> None:
    script = scripts.load(sid)
    for e in reading.entries(sid):
        assert alphabet_schema.word_problems({**script, "copy_lines": [e]}) == []


@pytest.mark.parametrize("sid", WITH_LISTS)
def test_characters_beyond_the_inventory_occur_only_in_new_words(sid: str) -> None:
    script = scripts.load(sid)
    for e in reading.entries(sid):
        new_text = "".join(w["w"] for w in e["words"] if w.get("new"))
        for ch in reading.outside_inventory(script, e["text"]):
            assert ch in new_text, (sid, ch)


def test_no_passage_repeats_a_copy_line() -> None:
    for sid in WITH_LISTS:
        lines = {unicodedata.normalize("NFC", c["text"]) for c in scripts.load(sid)["copy_lines"]}
        for e in reading.entries(sid):
            assert unicodedata.normalize("NFC", e["text"]) not in lines, sid


@pytest.mark.parametrize("sid", WITH_LISTS)
def test_grades_follow_the_plan_stages_by_share_of_new_words(sid: str) -> None:
    ps = reading.passages(sid)
    assert [p.grade for p in ps] == list(range(1, len(ps) + 1))
    assert ps[0].stage == reading.PASSAGES
    assert all(p.stage == reading.REVIEW for p in ps[1:])
    shares = [p.new_words / len(p.words) for p in ps]
    assert shares == sorted(shares)
    assert sorted(p.number for p in ps) == list(range(1, len(ps) + 1))


def test_examples() -> None:
    # Coptic John 1:2 reads almost wholly with the word list of John 1:1.
    coptic = reading.passages("coptic")[0]
    assert coptic.source.startswith("John 1:2")
    assert [w.form for w in coptic.words if w.new] == ["ⲡⲁⲓ"]
    # Hebrew Genesis 1:3: God is known from Genesis 1:1, light is new.
    gen = next(p for p in reading.passages("hebrew") if p.source == "Genesis 1:3")
    flags = {w.form: w.new for w in gen.words}
    assert flags["אלהים"] is False and flags["אור"] is True
    # Case folding: Russian Твое in the list does not make Твоя known; на is known.
    cyr = {w.form: w.new for p in reading.passages("cyrillic") for w in p.words}
    assert cyr["Твоя"] is True and cyr["на"] is False
    # A kanji past the hundred of the letter sheet stands only in a new word.
    hanzi = scripts.load("hanzi")
    first = reading.passages("hanzi")[0]
    assert "愠" in reading.outside_inventory(hanzi, first.text)


# --- the checks catch faults ----------------------------------------------------------


def _with(monkeypatch, sid: str, edit) -> list[str]:
    data = copy.deepcopy(reading.entries(sid))
    edit(data)
    monkeypatch.setattr(reading, "entries", lambda s: data if s == sid else [])
    return reading.problems(sid)


def test_an_unflagged_new_word_is_caught(monkeypatch) -> None:
    def edit(d):
        d[0]["words"][-1].pop("new")

    assert any(
        "not in the word list and not flagged" in p for p in _with(monkeypatch, "greek", edit)
    )


def test_a_flagged_known_word_is_caught(monkeypatch) -> None:
    def edit(d):
        for w in d[0]["words"]:
            w["new"] = True

    found = _with(monkeypatch, "coptic", edit)
    assert any("in the word list but flagged new" in p for p in found)


def test_other_faults_are_caught(monkeypatch) -> None:
    greek = scripts.load("greek")

    def repeat(d):
        d[0].update(greek["copy_lines"][0])

    assert any("repeats a copy line" in p for p in _with(monkeypatch, "greek", repeat))

    def misspell(d):
        d[0]["words"][0]["w"] += "ς"

    assert any("do not spell" in p for p in _with(monkeypatch, "greek", misspell))

    def not_pd(d):
        d[0]["public_domain"] = "needs-verification"

    assert any("public_domain" in p for p in _with(monkeypatch, "greek", not_pd))

    def too_many(d):
        d.extend(copy.deepcopy(d) * 2)

    assert any("want 2-3" in p for p in _with(monkeypatch, "greek", too_many))

    def no_edition(d):
        d[0]["edition"] = " "

    assert any("empty edition" in p for p in _with(monkeypatch, "greek", no_edition))


def test_a_character_beyond_the_inventory_outside_new_words_is_caught(monkeypatch) -> None:
    def edit(d):
        # 鑫 is not on the Hanzi letter sheet; put it in an unflagged word.
        d[0]["text"] = d[0]["text"].replace("不", "鑫", 1)
        d[0]["words"][1]["w"] = "鑫"

    found = _with(monkeypatch, "hanzi", edit)
    assert any("'鑫' is outside the inventory and not in a new word" in p for p in found)


# --- the sheet ------------------------------------------------------------------------


@pytest.mark.parametrize("sid", WITH_LISTS)
def test_sheet_shows_every_line_of_every_passage_in_grade_order(sid: str) -> None:
    html = reading.sheet(sid)
    ps = reading.passages(sid)
    positions = [html.index(escape(p.text)) for p in ps]
    assert positions == sorted(positions)
    for p in ps:
        for part in (p.text, p.translit, p.translation, p.source, p.edition):
            assert escape(part) in html, (sid, part)
        for w in p.words:
            assert escape(w.gloss) in html
        assert f"{p.new_words} new</div>" in html
    assert html.count('<div class="iw new">') == sum(p.new_words for p in ps)
    assert html.count('<div class="tag">new word</div>') == sum(p.new_words for p in ps)
    assert html.count('<section class="rp">') == len(ps)
    assert escape(reading.STAGE_LABEL[reading.PASSAGES]) in html
    assert escape(reading.STAGE_LABEL[reading.REVIEW]) in html


def test_rtl_passages_run_right_to_left() -> None:
    html = reading.sheet("arabic")
    assert '<div class="il" dir="rtl">' in html
    assert '<div class="il">' in reading.sheet("greek")


def test_sheet_is_deterministic() -> None:
    for sid in WITH_LISTS:
        assert reading.sheet(sid) == reading.sheet(sid)


@pytest.mark.parametrize("paper_id", list(paper.PAPERS))
def test_every_sheet_passes_the_print_audit(paper_id: str) -> None:
    failures = []
    for sid in WITH_LISTS:
        page = paper.apply(reading.sheet(sid), paper_id)
        failures += [f"{sid}: {p}" for p in paper.audit(page, paper_id)]
    assert failures == []


# --- the command ----------------------------------------------------------------------


def _run(argv: list[str]) -> tuple[int, str]:
    with contextlib.redirect_stdout(io.StringIO()) as buf:
        rc = cli.main(argv)
    return rc, buf.getvalue()


def test_cli_writes_one_sheet_and_all_sheets(tmp_path: Path) -> None:
    out = tmp_path / "greek-reading.html"
    rc, _ = _run(["reading", "greek", "-o", str(out), "--paper", "letter"])
    assert rc == 0
    assert out.read_text(encoding="utf-8") == paper.apply(reading.sheet("greek"), "letter")
    rc, printed = _run(["reading", "all", "--out", str(tmp_path / "all")])
    assert rc == 0
    written = sorted(p.name for p in (tmp_path / "all").iterdir())
    assert written == sorted(f"{sid}-reading.html" for sid in WITH_LISTS)
    assert (tmp_path / "all" / "arabic-reading.html").read_text(encoding="utf-8") == (
        reading.sheet("arabic")
    )
    assert printed.count("-reading.html") == len(WITH_LISTS)


def test_cli_json_and_check() -> None:
    rc, printed = _run(["reading", "syriac", "--json"])
    assert rc == 0
    data = json.loads(printed)
    assert data == reading.to_dict("syriac")
    assert data["passages"][0]["stage"] == "passages"
    assert all(isinstance(w["new"], bool) for p in data["passages"] for w in p["words"])
    rc, printed = _run(["reading", "--check"])
    assert rc == 0
    assert "every word in its word list or flagged new" in printed
    with contextlib.redirect_stderr(io.StringIO()):
        assert _run(["reading", "no-such-script"])[0] == 2
        assert _run(["reading"])[0] == 2


# --- the site -------------------------------------------------------------------------


def test_every_reading_sheet_is_on_the_site_and_tagged() -> None:
    pages = {p.filename: p for p in site.pages(date(2026, 12, 1))}
    for sid in WITH_LISTS:
        page = pages[f"{sid}-reading.html"]
        assert page.html == reading.sheet(sid)
        assert page.kind == "reading" and page.groups == (sid,)
        tags = site.tags(page)
        assert tags.exercise == "reading"
        assert tags.stages == ("passages", "review")
        text = unicodedata.normalize("NFC", "\n".join(e["text"] for e in reading.entries(sid)))
        forms = dict(site.inventory(sid))
        for letter in tags.letters:
            direct = any(f in text for f in forms[letter])
            composed_hangul = sid == "hangul" and any(
                unicodedata.normalize("NFKD", f) in unicodedata.normalize("NFD", text)
                for f in forms[letter]
            )
            assert direct or composed_hangul, (sid, letter.glyph)
    # Compatibility jamo are matched inside the syllable blocks used by the passages.
    assert site.tags(pages["greek-reading.html"]).letters
    assert any(x.glyph == "ㄴ" for x in site.tags(pages["hangul-reading.html"]).letters)
