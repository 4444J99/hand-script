"""Answer keys: every exercise type of every script has one, matching item for item.

The exercise rows are read back from the rendered exercise HTML (not from
`answer_keys`), so a key that drifts from its sheet fails here.
"""

from __future__ import annotations

import re
from datetime import date
from html import unescape
from pathlib import Path

import pytest

from hand_script import (
    answer_keys,
    cli,
    conventions,
    joining,
    packet,
    paper,
    review,
    scripts,
    sheets,
    translate,
    workbook,
)

ROOT = Path(__file__).resolve().parents[1]
IDS = scripts.available()
GUIDES = re.escape(sheets.GUIDES)


def _u(s: str) -> str:
    return unescape(s)


def letter_like_rows(html: str) -> list[tuple[str, str, str]]:
    """(name, sound, model form) of every practice row of a letter or forms sheet."""
    pat = re.compile(
        r'<div class="row"><div class="meta"><b>(.*?)</b><br>(.*?)</div>'
        r'<div class="cells(?: rtl)?"><div class="cell model">' + GUIDES + r"<span>(.*?)</span>"
    )
    return [(_u(a), _u(b), _u(c)) for a, b, c in pat.findall(html)]


def copy_sheet_rows(html: str) -> list[tuple[str, str, str]]:
    """(source, passage, translation) of every block of a copy sheet."""
    pat = re.compile(
        r'<div class="copy"><div class="src">(.*?)</div>'
        r'<div class="line model dark"[^>]*>(.*?)</div>.*?<div class="gloss">(.*?)</div>'
    )
    return [(_u(a), _u(b), _u(c)) for a, b, c in pat.findall(html)]


def family_tree_rows(html: str) -> list[tuple[str, str]]:
    pat = re.compile(
        r'<td class="meta"><b>(.*?)</b><br>(.*?)</td><td class="cell-model">(.*?)</td>'
    )
    return [(f"{_u(a)} ({_u(b)})", _u(c)) for a, b, c in pat.findall(html)]


def _models(chunk: str, cls: str = "cell model j") -> list[str]:
    return [
        _u(m)
        for m in re.findall(
            r'<div class="' + cls + r'"[^>]*>' + GUIDES + r"<span>(.*?)</span>", chunk
        )
    ]


def joining_sheet_rows(html: str) -> list[tuple[str, str]]:
    """(prompt, answer) of every exercise row of a joining sheet, in sheet order."""
    sections = re.split(r'<h2 class="supp">', html)
    by_title = {s.split("</h2>", 1)[0]: s for s in sections[1:]}
    rows: list[tuple[str, str]] = []
    for chunk in by_title["Connected forms"].split('<div class="row">')[1:]:
        name = re.search(r"<b>(.*?)</b>", chunk).group(1)
        rows.append((_u(name), " ".join(_models(chunk))))
    stop_title = next(
        t for t in by_title if t.startswith(("Letters that", "Consonants with", "Pen lifts"))
    )
    stop_chunks = by_title[stop_title].split('<div class="row">')[1:]
    rows.append((stop_title, " ".join(_models(stop_chunks[0], "cell model"))))
    for chunk in stop_chunks[1:]:
        note = re.search(r'<div class="meta" style="width:60mm">(.*?)</div>', chunk).group(1)
        rows.append((_u(note), _models(chunk, "cell model")[0]))
    for chunk in by_title["Ligatures"].split('<div class="lig">')[1:]:
        name = re.search(r"<b>(.*?)</b>", chunk).group(1)
        rows.append((_u(name), _models(chunk)[0]))
    for chunk in by_title["Word drills"].split('<div class="wrow">')[1:]:
        meta = re.search(r'<div class="meta"><b>(.*?)</b>(?: &middot; ([^<]*))?', chunk)
        prompt = _u(meta.group(1)) + (f" · {_u(meta.group(2))}" if meta.group(2) else "")
        word = re.search(r'<div class="wcell model"[^>]*>' + GUIDES + r"<span>(.*?)</span>", chunk)
        rows.append((prompt, _u(word.group(1))))
    return rows


CONV_ITEM = re.compile(
    r'<div class="sign"><div class="g"><span[^>]*>(?P<sign>.*?)</span>'
    r'|<tr><td class="g">(?:<span[^>]*>(?P<mark>.*?)</span>|(?P<nmark>[^<]*))</td>'
    r'|<div class="line model dark"[^>]*>(?P<line>.*?)</div>'
)


def conventions_sheet_answers(html: str) -> list[str]:
    """Every sign, mark and worked example of a conventions sheet, in document order."""
    out = []
    for m in CONV_ITEM.finditer(html):
        val = next(v for v in m.groupdict().values() if v is not None)
        out.append(_u(val))
    return out


def translate_rows(html: str) -> list[tuple[str, str]]:
    """(word, meaning) of every gloss blank, then (passage, translation) per passage.

    Words come from stage 1 (the blanks); meanings from stage 3 (the sheet's own key).
    """
    rows: list[tuple[str, str]] = []
    sections = re.findall(r'<section class="tl">(.*?)</section>', html)
    assert len(sections) % 3 == 0
    for n in range(len(sections) // 3):
        s1, s3 = sections[3 * n], sections[3 * n + 2]
        blanks = re.findall(r'<div class="w"[^>]*>(.*?)</div><div class="g blank">', s1)
        pairs = re.findall(r'<div class="w"[^>]*>(.*?)</div><div class="g">(.*?)</div>', s3)
        assert [w for w, _ in pairs] == blanks
        rows += [(_u(w), _u(g)) for w, g in pairs]
        rows.append(("translation", _u(re.search(r"<b>Translation:</b> (.*?)</div>", s3)[1])))
    return rows


KEY_ROW = re.compile(
    r'<tr data-n="(\d+)"><td class="n">\d+</td><td class="p"><bdi>(.*?)</bdi></td>'
    r'<td class="a[^"]*"[^>]*>(.*?)</td><td class="d"><bdi>(.*?)</bdi></td></tr>'
)


def key_html_items(html: str) -> dict[str, list[tuple[int, str, str, str]]]:
    """Kind -> [(number, prompt, answer, detail)] as printed on the key sheet."""
    out = {}
    for kind, body in re.findall(r'<div class="ks" data-kind="([^"]+)">(.*?)</table></div>', html):
        out[kind] = [(int(n), _u(p), _u(a), _u(d)) for n, p, a, d in KEY_ROW.findall(body)]
    return out


def _keys(sid: str) -> dict[str, answer_keys.ExerciseKey]:
    return {k.kind: k for k in answer_keys.exercise_keys(scripts.load(sid))}


@pytest.mark.parametrize("sid", IDS)
def test_every_exercise_type_has_a_key(sid: str) -> None:
    data = scripts.load(sid)
    keys = _keys(sid)
    made = [k for k, _ in sheets.sheet_kinds(data) if k != "key"]
    assert set(made) <= set(keys), sid
    assert "translate" in keys  # every file has glossed copy lines
    assert [k for k in keys] == [k for k, _ in answer_keys.KINDS if k in keys]
    for key in keys.values():
        assert key.items, (sid, key.kind)
        assert [i.number for i in key.items] == list(range(1, len(key.items) + 1))
        assert all(i.answer for i in key.items), (sid, key.kind)


@pytest.mark.parametrize("sid", IDS)
def test_letter_and_forms_keys_match_their_sheets(sid: str) -> None:
    data = scripts.load(sid)
    keys = _keys(sid)
    rows = letter_like_rows(sheets.letter_sheet(data))
    items = keys["letters"].items
    assert len(rows) == len(items), sid
    for (name, sound, form), it in zip(rows, items, strict=True):
        assert (it.prompt, it.answer) == (name, form)
        assert it.detail.startswith(sound)
    if "forms" in keys:
        rows = letter_like_rows(sheets.forms_sheet(data))
        got = [(i.prompt, i.detail, i.answer) for i in keys["forms"].items]
        assert rows == got, sid
    else:
        assert not data.get("forms")


@pytest.mark.parametrize("sid", IDS)
def test_copy_and_translate_keys_match_their_sheets(sid: str) -> None:
    data = scripts.load(sid)
    keys = _keys(sid)
    rows = copy_sheet_rows(sheets.copy_sheet(data))
    items = keys["copy"].items
    assert len(rows) == len(items) == len(data["copy_lines"])
    for (src, text, gloss), it in zip(rows, items, strict=True):
        assert (it.prompt, it.answer) == (src, text)
        assert it.detail.endswith(gloss)
    rows = translate_rows(translate.translate_sheet(data))
    items = keys["translate"].items
    assert len(rows) == len(items), sid
    for (word, meaning), it in zip(rows, items, strict=True):
        assert it.answer == meaning
        assert it.prompt.endswith(f": {word}") or word == "translation"
        assert not it.native


@pytest.mark.parametrize("sid", IDS)
def test_joining_conventions_and_tree_keys_match_their_sheets(sid: str) -> None:
    data = scripts.load(sid)
    keys = _keys(sid)
    if joining.for_script(sid) is not None:
        rows = joining_sheet_rows(joining.joining_sheet(data))
        assert rows == [(i.prompt, i.answer) for i in keys["joining"].items], sid
    else:
        assert "joining" not in keys
    if conventions.for_script(sid) is not None:
        answers = conventions_sheet_answers(conventions.conventions_sheet(data))
        assert answers == [i.answer for i in keys["conventions"].items], sid
    else:
        assert "conventions" not in keys
    if data.get("descent"):
        rows = family_tree_rows(sheets.family_tree_sheet(data))
        assert rows == [(i.prompt, i.answer) for i in keys["family-tree"].items]
    else:
        assert "family-tree" not in keys


@pytest.mark.parametrize("sid", IDS)
def test_key_sheet_prints_every_item(sid: str) -> None:
    data = scripts.load(sid)
    html = answer_keys.key_sheet(data)
    assert html == answer_keys.key_sheet(data)  # same input, same bytes
    printed = key_html_items(html)
    keys = _keys(sid)
    assert list(printed) == list(keys)
    for kind, key in keys.items():
        want = [(i.number, i.prompt, i.answer, i.detail) for i in key.items]
        assert printed[kind] == want, (sid, kind)
    assert ROOT.joinpath("sheets", f"{sid}-key.html").read_text(encoding="utf-8") == html


@pytest.mark.parametrize("paper_id", list(paper.PAPERS))
def test_keys_print_at_a4_and_letter(paper_id: str) -> None:
    for sid in IDS:
        html = paper.apply(answer_keys.key_sheet(scripts.load(sid)), paper_id)
        assert paper.audit(html, paper_id) == [], (sid, paper_id)


def test_sheets_command_writes_key_beside_the_exercises(tmp_path: Path, capsys) -> None:
    for paper_id in paper.PAPERS:
        out = tmp_path / paper_id
        assert cli.main(["sheets", "hebrew", "--out", str(out), "--paper", paper_id]) == 0
        capsys.readouterr()
        names = sorted(p.name for p in out.iterdir())
        assert "hebrew-key.html" in names
        assert "hebrew-letters.html" in names
        key = (out / "hebrew-key.html").read_text(encoding="utf-8")
        assert key == paper.apply(answer_keys.key_sheet(scripts.load("hebrew")), paper_id)
        assert f"size: {paper.get(paper_id).css}" in key


def test_rtl_answers_and_details() -> None:
    html = answer_keys.key_sheet(scripts.load("arabic"))
    assert '<td class="a nat" dir="rtl">' in html
    assert '<td class="a en">' in html
    eth = _keys("ethiopic")["letters"].items
    assert eth[0].detail == "hä (1st order)"
    assert eth[1].answer == "ሁ"
    hz = _keys("hanzi")["letters"].items[0]
    assert (hz.answer, hz.detail) == (
        "的",
        "of; possessive particle; 8 strokes; radical 106 白 · de",
    )


def test_generators_with_built_in_keys_still_carry_them() -> None:
    """The packet, workbook and translation sheets print their own key pages."""
    data = scripts.load("greek")
    assert "Answer key" in packet.packet(data, [], date(2026, 12, 1))
    assert "answer key" in workbook.workbook(data, "a4")
    assert translate.STAGE_TITLES[3] in translate.translate_sheet(data)


@pytest.mark.parametrize("paper_id", list(paper.PAPERS))
def test_spaced_review_key_matches_its_days_item_for_item(paper_id: str) -> None:
    """`hand-script review` prints its key after the days; it must answer every prompt."""
    start, n = date(2026, 12, 1), 7
    html = paper.apply(review.review(start, n), paper_id)
    assert paper.audit(html, paper_id) == []
    days_html, key_html = html.split('<section class="key">', 1)
    day_sections = days_html.split('<section class="day">')[1:]
    key_days = key_html.split("<h2>")[2:]  # [1] is the key title
    built = review.build(start, n)
    assert len(day_sections) == len(key_days) == len(built) == n
    for d, page, key in zip(built, day_sections, key_days, strict=True):
        # A joining prompt nests the quoted word's own <bdi> inside the English one.
        prompts = [
            (n, re.sub(r"<[^>]+>", "", p))
            for n, p in re.findall(
                r'<div class="item"><div class="n">(\d+)</div><div class="p">'
                r'<div class="k">.*?</div>(.*?)</div><div class="w">',
                page,
            )
        ]
        answers = re.findall(
            r'<div class="a"><div class="n">(\d+)</div><div class="g"><bdi[^>]*>(.*?)</bdi>', key
        )
        numbers = [str(i) for i in range(1, len(d.items) + 1)]
        assert [k for k, _ in prompts] == [k for k, _ in answers] == numbers
        assert [_u(p) for _, p in prompts] == [it.prompt for it in d.items]
        assert [_u(a) for _, a in answers] == [it.answer for it in d.items]
