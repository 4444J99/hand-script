"""Forms tables: Devanagari vowel signs and conjuncts, Arabic positional forms, Hebrew niqqud."""

import unicodedata
from datetime import date

from hand_script import packet, scripts, sheets

TATWEEL = "ـ"
VIRAMA = "्"
FORMS_SCRIPTS = ["arabic", "bengali", "devanagari", "hebrew", "tamil", "thai", "tibetan"]


def _items(sid: str, section: int | None = None) -> list[dict]:
    secs = scripts.load(sid)["forms"]["sections"]
    if section is not None:
        return secs[section]["items"]
    return [i for s in secs for i in s["items"]]


def test_forms_tables_are_complete_and_cited() -> None:
    for sid in FORMS_SCRIPTS:
        table = scripts.load(sid)["forms"]
        assert table["title"] and table["edition"], sid
        assert table["sections"], sid
        items = _items(sid)
        for i in items:
            assert i["form"] and i["name"] and i["sound"], (sid, i)
        forms = [i["form"] for i in items]
        assert len(forms) == len(set(forms)), f"{sid} duplicate forms"


def test_only_these_scripts_carry_forms() -> None:
    have = [sid for sid in scripts.available() if scripts.load(sid).get("forms")]
    assert have == FORMS_SCRIPTS
    assert sheets.form_items(scripts.load("greek")) == []


def test_devanagari_vowel_signs_on_ka() -> None:
    signs = _items("devanagari", 0)
    matras = [i["form"][1:] for i in signs if i["form"][0] == "क" and len(i["form"]) == 2]
    names = {unicodedata.name(m) for m in matras}
    for v in ("AA", "I", "II", "U", "UU", "VOCALIC R", "E", "AI", "O", "AU"):
        assert f"DEVANAGARI VOWEL SIGN {v}" in names, v
    assert "DEVANAGARI SIGN ANUSVARA" in names
    assert "DEVANAGARI SIGN VISARGA" in names
    assert "DEVANAGARI SIGN VIRAMA" in names
    assert {"रु", "रू"} <= {i["form"] for i in signs}
    # every sound is "k" + the vowel, matching the sign
    by_form = {i["form"]: i["sound"] for i in signs}
    assert by_form["का"] == "kā" and by_form["कि"] == "ki" and by_form["कौ"] == "kau"


def test_devanagari_conjuncts_are_consonant_virama_consonant() -> None:
    conj = _items("devanagari", 1)
    assert len(conj) >= 30
    for i in conj:
        f = i["form"]
        assert VIRAMA in f, f
        parts = f.split(VIRAMA)
        assert len(parts) == 2 and all(len(p) == 1 for p in parts), f
        for ch in parts:
            assert unicodedata.name(ch).startswith("DEVANAGARI LETTER"), f
        assert i["sound"].endswith("a"), f
    forms = {i["form"]: i["sound"] for i in conj}
    assert forms["क्ष"] == "kṣa" and forms["ज्ञ"] == "jña" and forms["त्र"] == "tra"
    # the conjuncts of the Rigveda copy line are all drilled
    line = "अग्निमीळे पुरोहितं यज्ञस्य देवमृत्विजम्"
    for c in ("ग्न", "ज्ञ", "स्य", "त्व"):
        assert c in line and c in forms


def test_arabic_every_letter_has_its_positional_forms() -> None:
    ar = scripts.load("arabic")
    items = _items("arabic", 0)
    by_name: dict[str, dict[str, str]] = {}
    for i in items:
        letter, pos = i["name"].split(", ", 1)
        by_name.setdefault(letter, {})[pos.split(" ")[0]] = i["form"]
    non_joining = set("ادذرزو")
    assert len(by_name) == 28
    for letter in ar["letters"]:
        c, pos = letter["lower"], by_name[letter["name"]]
        assert pos["isolated"] == c
        assert pos["final"] == TATWEEL + c
        if c in non_joining:
            assert set(pos) == {"isolated", "final"}, c
        else:
            assert pos == {
                "isolated": c,
                "initial": c + TATWEEL,
                "medial": TATWEEL + c + TATWEEL,
                "final": TATWEEL + c,
            }, c
    assert len(items) == 22 * 4 + 6 * 2


def test_arabic_ligatures() -> None:
    forms = {i["form"] for i in _items("arabic", 1)}
    assert {"لا", TATWEEL + "لا", "الله", "ة", TATWEEL + "ة", "ى"} <= forms


def test_hebrew_niqqud_dagesh_and_finals() -> None:
    vowels = _items("hebrew", 0)
    assert len(vowels) == 14
    for i in vowels:
        assert i["form"][0] == "ב"
        marks = [ch for ch in i["form"] if unicodedata.combining(ch)]
        assert marks and all("HEBREW POINT" in unicodedata.name(m) for m in marks), i
    names = {unicodedata.name(i["form"][1]) for i in vowels if len(i["form"]) == 2}
    for p in ("PATAH", "QAMATS", "TSERE", "SEGOL", "HIRIQ", "HOLAM", "QUBUTS", "SHEVA"):
        assert f"HEBREW POINT {p}" in names, p
    for p in ("HATAF PATAH", "HATAF SEGOL", "HATAF QAMATS"):
        assert f"HEBREW POINT {p}" in names, p
    dagesh = {i["form"]: i["sound"] for i in _items("hebrew", 1)}
    assert dagesh["בּ"] == "b" and dagesh["ב"] == "v"
    assert dagesh["שׁ"] == "sh" and dagesh["שׂ"] == "s"
    finals = {i["form"] for i in _items("hebrew", 2)}
    letter_finals = {f for L in scripts.load("hebrew")["letters"] for f in L["practice"][1:]}
    assert finals == letter_finals == set("ךםןףץ")


def test_forms_sheet_rows_sections_and_direction() -> None:
    for sid in FORMS_SCRIPTS:
        d = scripts.load(sid)
        html = sheets.forms_sheet(d)
        assert html.count('class="row"') == len(sheets.form_items(d)), sid
        assert html.count('class="supp"') == len(d["forms"]["sections"]), sid
        assert ("cells rtl" in html) == (d["direction"] == "rtl"), sid
        assert "forms sheet" in html
    assert "Wright" in sheets.forms_sheet(scripts.load("arabic"))
    kinds = [k for k, _ in sheets.sheet_kinds(scripts.load("greek"))]
    assert kinds == ["letters", "copy", "marks", "conventions", "key"]


def test_week_forms_advance_wrap_and_review() -> None:
    d = scripts.load("hebrew")
    n = len(sheets.form_items(d))
    days = packet.week_forms(d, 0)
    assert len(days) == 7
    assert all(len(day) == packet.FORMS_PER_DAY for day in days[:6])
    assert days[6] == [f for day in days[:6] for f in day]
    step = 6 * packet.FORMS_PER_DAY
    wk = next(w for w in range(1, n + 1) if (w * step) % n == 0)
    assert packet.week_forms(d, wk)[0][0] == days[0][0]
    assert packet.week_forms(d, 1)[0][0] != days[0][0]
    assert packet.week_forms(scripts.load("greek"), 0) == []


def test_packet_has_forms_recall_and_answers() -> None:
    today = date(2026, 12, 1)
    for sid in FORMS_SCRIPTS:
        d = scripts.load(sid)
        html = packet.packet(d, [], today)
        assert html.count("Forms recall: write each") == 7, sid
        assert html.count("Forms recall: <span") == 7, sid  # answer key, one per day
        extra = packet.week_forms(d, 0)
        first = extra[0][0]
        rows = (len(extra[0]) * 6 + len(extra[6])) + sum(
            len(day) for day in packet.week_letters(d, 0)
        )
        assert html.count('class="row"') == rows, sid
        # recall rows are all blank cells: no model shown on the drill page
        key = html.index("Answer key")
        assert first["name"] in html[:key] and first["name"] in html[key:]
    greek = packet.packet(scripts.load("greek"), [], today)
    assert "Forms recall" not in greek
