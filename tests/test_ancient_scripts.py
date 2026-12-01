"""Phoenician, Elder Futhark, Ogham, Coptic and Syriac data files and the alphabet family tree."""

from __future__ import annotations

import unicodedata
from datetime import date
from html import escape

import pytest

from hand_script import packet, scripts, sheets
from hand_script.lookalikes import load_lookalikes
from hand_script.scripts import check_interference, load_script_catalog
from hand_script.study_resources import load_study_resources

ANCIENT = ("phoenician", "elder-futhark", "ogham", "coptic", "syriac")
UNICODE_PREFIX = {
    "phoenician": "PHOENICIAN LETTER ",
    "elder-futhark": "RUNIC LETTER ",
    "ogham": "OGHAM LETTER ",
    "coptic": "COPTIC SMALL LETTER ",
    "syriac": "SYRIAC LETTER ",
}


def _all_letters(d: dict) -> list[dict]:
    return d["letters"] + [x for s in sheets.supplements(d) for x in s["letters"]]


@pytest.mark.parametrize("sid", ANCIENT)
def test_letters_carry_their_unicode_names(sid: str) -> None:
    d = scripts.load(sid)
    assert sid in scripts.available()
    lowers = [x["lower"] for x in _all_letters(d)]
    assert len(lowers) == len(set(lowers)), sid
    for x in _all_letters(d):
        assert unicodedata.name(x["lower"]) == x["unicode"], x
        assert x["unicode"].startswith(UNICODE_PREFIX[sid]), x
        assert x["practice"] == ([x["upper"], x["lower"]] if x["upper"] else [x["lower"]])
        assert x["name"] and x["sound"]
    assert d["notes"]["items"]


@pytest.mark.parametrize("sid", ANCIENT)
def test_copy_lines_cited_and_glossed_word_for_word(sid: str) -> None:
    d = scripts.load(sid)
    letters = {x["lower"] for x in _all_letters(d)}
    assert len(d["copy_lines"]) >= 2
    for c in d["copy_lines"]:
        assert c["source"] and c["edition"] and c["translit"] and c["gloss"], c
        # Every character of a passage is a letter of this sheet (or a space / mark).
        marks = {"᚛", "᚜"}  # Ogham feather marks
        assert {ch for ch in c["text"] if not ch.isspace()} <= letters | marks, c["text"]
        pos = 0
        for w in c["words"]:
            assert w["g"], w
            i = c["text"].find(w["w"], pos)
            assert i >= 0, f"{sid}: {w['w']!r} not in order"
            pos = i + len(w["w"])
        assert len(c["words"]) == len(c["text"].strip("᚛᚜").split())


def test_phoenician_22_letters_named_acrophonically() -> None:
    d = scripts.load("phoenician")
    assert d["direction"] == "rtl"
    assert [x["lower"] for x in d["letters"]] == [chr(c) for c in range(0x10900, 0x10916)]
    # Each name begins with the letter's own sound, and that sound is its transliteration.
    to_tr = {x["lower"]: x["name"][0] for x in d["letters"]}
    assert "".join(to_tr.values()) == "ʾbgdhwzḥṭyklmnsʿpṣqršt"
    for c in d["copy_lines"]:
        assert " ".join("".join(to_tr[ch] for ch in w) for w in c["text"].split()) == c["translit"]
    texts = [c["translit"] for c in d["copy_lines"]]
    assert texts[0] == "ʾrn z pʿl ʾtbʿl bn ʾḥrm mlk gbl"
    assert texts[1] == "lʾḥrm ʾbh kšth bʿlm"


def test_phoenician_descent_matches_the_daughter_alphabets() -> None:
    d = scripts.load("phoenician")
    desc = [x["descent"] for x in d["letters"]]
    cols = [c["id"] for c in d["descent"]["columns"]]
    assert cols == ["greek", "latin", "hebrew", "syriac", "arabic"]
    assert all(set(x) == set(cols) for x in desc)

    def letters(sid: str) -> list[str]:
        return [x["upper"] or x["lower"] for x in scripts.load(sid)["letters"]]

    # Hebrew and Syriac keep all 22 letters in the same order, one for one.
    assert [x["hebrew"] for x in desc] == [[h] for h in letters("hebrew")]
    assert [x["syriac"] for x in desc] == [[s] for s in letters("syriac")]
    # Arabic: every one of the 28 letters descends from exactly one Phoenician letter;
    # sāmek alone has no Arabic descendant.
    arabic = [a for x in desc for a in x["arabic"]]
    assert sorted(arabic) == sorted(letters("arabic"))
    assert [x["name"] for x in d["letters"] if not x["descent"]["arabic"]] == ["sāmek"]
    # Latin: every letter except X (from the Greek additions); ṭēt, sāmek and ṣādē
    # left no Latin letter.
    latin = [a for x in desc for a in x["latin"]]
    assert len(latin) == len(set(latin))
    assert set(latin) == set(letters("latin")) - {"X"}
    assert {x["name"].split()[0] for x in d["letters"] if not x["descent"]["latin"]} == {
        "ṭēt",
        "sāmek",
        "ṣādē",
    }
    # Greek: all but the later additions Φ Χ Ψ Ω, plus the archaic Ϝ Ϙ Ϻ.
    greek = [g for x in desc for g in x["greek"]]
    assert set(letters("greek")) - set(greek) == set("ΦΧΨΩ")
    assert set(greek) - set(letters("greek")) == {"Ϝ", "Ϙ", "Ϻ"}
    for g in greek:
        assert unicodedata.name(g).startswith("GREEK"), g
    by = {x["name"].split()[0]: x["descent"] for x in d["letters"]}
    assert by["ʾālep"] == {
        "greek": ["Α"],
        "latin": ["A"],
        "hebrew": ["א"],
        "syriac": ["ܐ"],
        "arabic": ["ا"],
    }
    assert by["wāw"]["greek"] == ["Ϝ", "Υ"]
    assert by["gīml"]["latin"] == ["C", "G"]
    assert by["ʿayin"]["arabic"] == ["ع", "غ"]


def _tree_nodes(node: dict) -> list[dict]:
    return [node] + [n for c in node["children"] for n in _tree_nodes(c)]


def test_family_tree_sheet_is_generated_from_the_descent_data() -> None:
    d = scripts.load("phoenician")
    tree = d["descent"]["tree"]
    nodes = _tree_nodes(tree)
    named = sheets.tree_scripts(tree) + [o["script"] for o in d["descent"]["outside"]]
    assert set(named) <= set(scripts.available())
    assert {"phoenician", "greek", "latin", "hebrew", "syriac", "arabic", "coptic"} <= set(named)
    assert {"elder-futhark", "cyrillic", "persian", "old-english"} <= set(named)
    assert all(n["date"] and n["note"] for n in nodes)

    html = sheets.family_tree_sheet(d)
    assert ("family-tree", sheets.family_tree_sheet) in sheets.sheet_kinds(d)
    assert "Family tree of the alphabet" in html
    for n in nodes:
        assert escape(n["name"]) in html
        if n["script"]:
            assert f'href="{n["script"]}-letters.html"' in html
    assert html.count("<tr>") == 1 + 22
    empty = sum(1 for x in d["letters"] for v in x["descent"].values() if not v)
    assert html.count('<td class="none">none</td>') == empty
    assert html.count('<td class="write"></td>') == 22
    assert '<td class="d-syriac">ܬ</td>' in html
    assert '<td class="d-latin">F V U W Y</td>' in html
    assert "Naveh" in html
    for sid in ("greek", "hebrew", "arabic", "syriac", "latin"):
        assert f"td.d-{sid} {{ font-family: {scripts.load(sid)['font']}; }}" in html
    # No other data file has a descent table, so no other family-tree sheet.
    assert [s for s in scripts.available() if scripts.load(s).get("descent")] == ["phoenician"]


def test_elder_futhark_three_aettir() -> None:
    d = scripts.load("elder-futhark")
    runes = d["letters"]
    assert len(runes) == 24
    assert [x["aett"] for x in runes] == [1] * 8 + [2] * 8 + [3] * 8
    sounds = "".join(x["sound"][0] for x in runes)
    assert sounds == "fuþarkgwhnijïpzstbemlŋdo"
    to_rune = {x["sound"][0]: x["lower"] for x in runes}
    for c in d["copy_lines"]:
        assert (
            " ".join("".join(to_rune[ch] for ch in w) for w in c["translit"].split()) == (c["text"])
        )
    assert d["copy_lines"][0]["text"] == "ᛖᚲ ᚺᛚᛖᚹᚨᚷᚨᛊᛏᛁᛉ ᚺᛟᛚᛏᛁᛃᚨᛉ ᚺᛟᚱᚾᚨ ᛏᚨᚹᛁᛞᛟ"
    assert "Gallehus" in d["copy_lines"][0]["source"]


def test_ogham_four_aicmi_of_five() -> None:
    d = scripts.load("ogham")
    letters = d["letters"]
    assert [x["lower"] for x in letters] == [chr(c) for c in range(0x1681, 0x1695)]
    assert [x["strokes"] for x in letters] == [1, 2, 3, 4, 5] * 4
    assert [x["aicme"] for x in letters[::5]] == [
        "aicme beithe",
        "aicme húatha",
        "aicme muine",
        "aicme ailme",
    ]
    assert [x["lower"] for x in d["supplement"]["letters"]] == list("ᚕᚖᚗᚘᚙᚚ")
    for c in d["copy_lines"]:
        # Feather marks open and close the line; the Ogham space mark joins words.
        assert c["text"][0] == "᚛" and c["text"][-1] == "᚜"
        assert " " not in c["text"]
        assert c["text"][1:-1].split(" ") == [w["w"] for w in c["words"]]
    assert d["copy_lines"][0]["translit"] == "AVITTORIGES INIGENA CUNIGNI"


def test_coptic_greek_letters_plus_six_from_demotic() -> None:
    d = scripts.load("coptic")
    letters = d["letters"]
    assert len(letters) == 30
    for x in letters:
        assert x["upper"] == x["lower"].upper()
        assert unicodedata.name(x["upper"]).startswith("COPTIC CAPITAL LETTER")
    assert "".join(x["lower"] for x in letters if x["from_demotic"]) == "ϣϥϩϫϭϯ"
    assert [x["lower"] for x in d["supplement"]["letters"]] == ["ϧ"]
    texts = [c["text"] for c in d["copy_lines"]]
    assert texts[0] == "ϩⲛ ⲧⲉϩⲟⲩⲉⲓⲧⲉ ⲛⲉϥϣⲟⲟⲡ ⲛϭⲓ ⲡϣⲁϫⲉ"
    assert texts[2] == "ⲁⲩⲱ ⲛⲉⲩⲛⲟⲩⲧⲉ ⲡⲉ ⲡϣⲁϫⲉ"
    assert d["copy_lines"][0]["translit"] == "hn tehoueite nefšoop nči pšaje"
    html = sheets.letter_sheet(d)
    assert html.count('class="row"') == 2 * 31
    assert "Bohairic letter" in html


def test_syriac_estrangela_22_letters() -> None:
    d = scripts.load("syriac")
    assert d["direction"] == "rtl"
    letters = d["letters"]
    assert len(letters) == 22
    assert "".join(x["name"][0] for x in letters) == "ʾbgdhwzḥṭyklmnsʿpṣqršt"
    assert "".join(x["lower"] for x in letters if not x["joins_left"]) == "ܐܕܗܘܙܨܪܬ"
    texts = [c["text"] for c in d["copy_lines"]]
    assert "ܒܪܫܝܬ ܒܪܐ ܐܠܗܐ ܝܬ ܫܡܝܐ ܘܝܬ ܐܪܥܐ" in texts
    assert "ܐܒܘܢ ܕܒܫܡܝܐ ܢܬܩܕܫ ܫܡܟ" in texts
    assert "cells rtl" in sheets.letter_sheet(d)
    assert "direction:rtl" in sheets.copy_sheet(d)


def test_weekly_packets_cover_the_ancient_scripts() -> None:
    today = date(2026, 12, 1)
    for sid in ANCIENT:
        d = scripts.load(sid)
        html = packet.packet(d, [], today)
        key = html.split("Answer key", 1)[1]
        assert html.count("Translate:") == 7, sid
        for c in d["copy_lines"]:
            assert escape(c["gloss"]) in key, sid
        assert escape(packet.week_letters(d, 0)[0][0]["form"]) in key, sid
    assert "cells rtl" in packet.packet(scripts.load("phoenician"), [], today)


def test_catalog_resources_and_lookalikes_cover_the_new_scripts() -> None:
    cat = load_script_catalog()
    new = {"phoenician", "runic", "ogham", "coptic", "syriac"}
    assert new <= set(cat.by_id())
    reg = load_study_resources()
    for sid in ANCIENT:
        res = reg.for_script(sid)
        assert res.paper.title and res.digital.url.startswith("https://www.unicode.org/charts/")
    assert reg.for_script("elder-futhark").script == "runic"
    looks = load_lookalikes()
    assert looks.coverage_gaps(cat) == ()
    assert looks.pair_status("phoenician", "greek") == "lookalikes"
    assert looks.pair_status("ogham", "syriac") == "clear"
    # Phoenician and Syriac share Hebrew's letter names and order: flagged together.
    report = check_interference(["phoenician", "hebrew"])
    assert report.group_collisions["west-semitic-rtl-abjad"] == ("phoenician", "hebrew")
    assert report.warnings
    assert check_interference(["coptic", "greek"]).group_collisions
