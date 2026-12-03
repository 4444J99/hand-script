"""Mixed-script review pages (`review.py`, `hand-script review`)."""

from __future__ import annotations

import math
import re
from collections import Counter
from datetime import date, timedelta
from html import escape

import pytest

from hand_script import alphabet_schema as A
from hand_script import cli, joining, paper, review, scripts
from hand_script.lookalikes import load_lookalikes

START = date(2026, 12, 1)


def test_each_day_has_the_weighted_mix() -> None:
    for d in review.build(START, 7):
        kinds = Counter(it.kind for it in d.items)
        assert kinds == {
            "lookalike": review.LOOKALIKE_ITEMS,
            "joining": review.JOINING_ITEMS,
            "letter": review.LETTER_ITEMS,
        }
        assert len(d.items) == review.ITEMS_PER_DAY
        # weighted toward look-alikes and joining: more than half the page
        assert kinds["lookalike"] + kinds["joining"] > review.ITEMS_PER_DAY / 2
        looks = [it.prompt for it in d.items if it.kind == "lookalike"]
        assert len(set(looks)) == len(looks), "no pair twice in a day"
        joined = [it.script for it in d.items if it.kind == "joining"]
        assert len(set(joined)) == len(joined), "each joining prompt from another script"


def test_deterministic_from_seed_and_date() -> None:
    assert review.review(START, 3, seed=5) == review.review(START, 3, seed=5)
    assert review.review(START, 3, seed=5) != review.review(START, 3, seed=6)
    # a date's page does not depend on where the pack starts or how long it is
    long = review.build(START, 5, seed=2)
    short = review.build(START + timedelta(days=2), 2, seed=2)
    assert long[2:4] == short


def test_every_script_with_data_comes_up_within_a_week() -> None:
    n = math.ceil(len(scripts.available()) / review.LETTER_ITEMS)
    for start in (START, START + timedelta(days=3)):
        names = {it.script for d in review.build(start, n) for it in d.items if it.kind == "letter"}
        assert names == {scripts.load(s)["name"] for s in scripts.available()}


def test_lookalikes_are_risk_weighted() -> None:
    pool = review.lookalike_pool()
    drawn = [it for d in review.build(START, 31) for it in d.items if it.kind == "lookalike"]
    w = review.RISK_WEIGHTS
    pool_mean = sum(w[it.risk] for it in pool) / len(pool)
    drawn_mean = sum(w[it.risk] for it in drawn) / len(drawn)
    assert drawn_mean > pool_mean


def test_lookalike_answers_come_from_the_registry() -> None:
    pairs = {(p.a.glyph, p.b.glyph): p for p in load_lookalikes().pairs}
    pool = review.lookalike_pool()
    assert pool, "pairs among scripts with data"
    for it in pool:
        a, b = it.answer.split("  ")
        p = pairs[(a, b)]
        assert it.risk == p.risk and p.note in it.note
    kata = next(it for it in pool if "コ" in it.answer)
    assert "Katakana" in kata.prompt and "Hiragana" not in kata.prompt
    rho = next(it for it in pool if it.answer == "P  Ρ")
    assert rho.prompt.startswith("Latin capital /p/, then Greek capital rho")


def test_joining_answers_follow_the_joining_data() -> None:
    for sid in joining.covered():
        entry = joining.for_script(sid)
        pool = review.joining_pool(sid)
        assert pool, sid
        table = {x["letter"]: x for x in entry["letters"]}
        for it in pool:
            m = re.match(r"the (initial|medial|final) form of ", it.prompt)
            if m:
                base = it.answer.replace(joining.TATWEEL, "")
                assert (m.group(1), it.answer) in joining.connected_forms(
                    base, table[base]["joins"]
                )
    arabic = review.joining_pool("arabic")
    assert any(it.answer == "ـبـ" and it.prompt.startswith("the medial form of") for it in arabic)
    # a right-joining letter has no initial or medial form
    dal = [it for it in arabic if it.answer.replace(joining.TATWEEL, "") == "د"]
    assert [it.prompt.split(" form")[0] for it in dal] == ["the final"]
    deva = review.joining_pool("devanagari")
    assert any(it.answer == "क्ष" for it in deva)
    assert next(it for it in deva if it.answer == "र्क").prompt.endswith("ka after it")
    cyrillic = review.joining_pool("cyrillic")
    assert all(it.font and it.font_style == "italic" for it in cyrillic)
    assert "font-style:italic" in review.render([review.Day(START, (cyrillic[-1],))])
    assert review.joining_pool("greek") == ()


def test_letter_answers_are_letters_of_the_file() -> None:
    for sid in scripts.available():
        doc = scripts.load(sid)
        forms = {" ".join(x["practice"]) for _, x in A.letter_entries(doc)}
        for it in review.letter_pool(sid):
            assert it.answer in forms
            assert it.script == doc["name"]
<<<<<<< HEAD
    latin = {it.answer: it.prompt for it in review.letter_pool("latin")}
    assert latin["A a"] == "a: /a/"
    assert "cat" in latin["C c"]
||||||| 209f380
=======
        for letter, item in zip(doc["letters"], review.letter_pool(sid), strict=True):
            assert item.prompt == review.recall_description(
                letter["name"], letter["sound"], item.answer
            )
            # A write-from-memory prompt never shows its answer in the answer's script.
            leaked = [ch for ch in item.answer if not review._latin(ch) and ch in item.prompt]
            assert not leaked, (sid, item.prompt, item.answer)
            if sid in ("latin", "italian", "old-english"):
                # Latin-script prompts lose nothing: names and IPA stay whole.
                assert item.prompt == f"{letter['name']}: {letter['sound']}"

    latin = review.letter_pool("latin")
    assert latin[0].prompt == "a: /a/"
    assert latin[1].prompt == "b: /b/"
    assert latin[2].prompt.endswith("as in cat)")
    old_english = {it.answer: it.prompt for it in review.letter_pool("old-english")}
    assert old_english["Æ æ"] == "æsc (ash): /æ/ as in cat"
    # The #62 leaks: Georgian names, Hanzi radicals, Armenian and Greek notes.
    assert review.letter_pool("georgian")[0].prompt == "ani …: a"
    hanzi = {it.answer: it.prompt for it in review.letter_pool("hanzi")}
    assert hanzi["一"] == "2 yī: one; 1 strokes; radical 1 …"
    armenian = {it.answer: it.prompt for it in review.letter_pool("armenian")}
    assert armenian["Ւ ւ"] == "hiwn: w (in … = u)"
    greek = {it.answer: it.prompt for it in review.letter_pool("greek")}
    assert greek["Σ σ ς"] == "sigma: s (… at word end)"


def test_joining_prompts_style_only_the_quoted_word() -> None:
    arabic = review.joining_pool("arabic")
    forms = [it for it in arabic if " form of " in it.prompt]
    assert forms
    for form in forms:
        html = review._prompt_html(form)
        # A form prompt is all English: no RTL run, no Arabic face. Check every form,
        # including the final-alif example from the review, rather than one sampled item.
        assert html == f'<bdi dir="ltr">{escape(form.prompt)}</bdi>'
        assert 'dir="rtl"' not in html
        assert "font-family" not in html
    form = next(it for it in forms if "final form of alif" in it.prompt)
    drill = next(it for it in arabic if it.prompt.startswith("copy it joined: "))
    html = review._prompt_html(drill)
    assert html.startswith('<bdi dir="ltr">copy it joined: <bdi dir="rtl" style="font-family:')
    word = html.index(drill.answer)
    tail = html[word + len(drill.answer) :]
    assert tail.startswith("</bdi> ") and tail.endswith("</bdi>")
    assert escape(drill.prompt.split(drill.answer, 1)[1]) in tail
    page = review.render([review.Day(START, (form, drill))])
    assert f'<bdi dir="ltr">{escape(form.prompt)}</bdi>' in page
>>>>>>> origin/main


def test_answer_key_is_on_its_own_pages_after_the_days() -> None:
    html = review.review(START, 2)
    assert html.count('<section class="day">') == 2
    key = html.index('<section class="key">')
    assert key > html.rindex('<section class="day">')
    assert "section.day, section.key { break-before: page" in html
    days = html[:key]
    for d in review.build(START, 2):
        for it in d.items:
            if it.kind == "joining" and it.prompt.startswith("copy it joined"):
                continue  # the word to copy is shown by design
            assert f">{it.answer}<" not in days, it
            assert it.answer.replace("&", "&amp;") in html[key:]


@pytest.mark.parametrize("paper_id", list(paper.PAPERS))
def test_pages_pass_the_print_audit(paper_id: str) -> None:
    html = paper.apply(review.review(START, 7), paper_id)
    assert paper.audit(html, paper_id) == []


def test_days_are_bounded() -> None:
    for bad in (0, review.MAX_DAYS + 1):
        with pytest.raises(ValueError):
            review.build(START, bad)


def test_cli_writes_the_pack(tmp_path) -> None:
    out = tmp_path / "review.html"
    args = ["review", "--days", "3", "--date", "2026-12-01", "--seed", "4", "-o", str(out)]
    assert cli.main([*args, "--paper", "letter"]) == 0
    html = out.read_text(encoding="utf-8")
    assert "size: letter" in html
    assert html == paper.apply(review.review(START, 3, seed=4), "letter")
    assert cli.main(["review", "--days", "0", "-o", str(out)]) == 2
