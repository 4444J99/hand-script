"""Joining data and sheets for the scripts written joined (`joining.json`)."""

from __future__ import annotations

import copy
import json
import unicodedata
from html.parser import HTMLParser
from pathlib import Path

import pytest

from hand_script import cli, joining, scripts, sheets, site

JOINED = [
    *("arabic", "persian", "syriac", "devanagari", "latin", "italian", "cyrillic"),
    "old-english",
]
ROOT = Path(__file__).resolve().parents[1]


def entry(sid: str) -> dict:
    e = joining.for_script(sid)
    assert e is not None, sid
    return e


def test_covers_exactly_the_joined_scripts() -> None:
    assert joining.covered() == JOINED
    assert joining.for_script("greek") is None
    assert joining.for_script("hebrew") is None  # Hebrew print is not joined


def test_audit_is_clean() -> None:
    assert joining.audit() == []


def test_models() -> None:
    models = {sid: entry(sid)["model"] for sid in JOINED}
    assert models == {
        "arabic": "positional",
        "persian": "positional",
        "syriac": "positional",
        "devanagari": "headline",
        "latin": "cursive",
        "italian": "cursive",
        "cyrillic": "cursive",
        "old-english": "separate",
    }


@pytest.mark.parametrize(
    ("sid", "right"),
    [("arabic", "اأإآؤدذرزوة"), ("persian", "اآأؤدذرزژو"), ("syriac", "ܐܕܗܘܙܨܪܬ")],
)
def test_non_joining_letters(sid: str, right: str) -> None:
    e = entry(sid)
    assert sorted(joining.not_joining(e)) == sorted([*right, *(["ء"] if sid != "syriac" else [])])
    for ch in right:
        forms = dict(joining.connected_forms(ch, "right"))
        assert set(forms) == {"isolated", "final"}


def test_dual_joining_letters_have_four_forms() -> None:
    forms = dict(joining.connected_forms("ب", "dual"))
    assert forms == {"isolated": "ب", "initial": "بـ", "medial": "ـبـ", "final": "ـب"}
    assert joining.connected_forms("ء", "none") == [("isolated", "ء")]


def test_classes_agree_with_unicode_presentation_forms() -> None:
    pres = joining._presentation_positions()
    for sid in ("arabic", "persian"):
        for letter in entry(sid)["letters"]:
            want = {"dual": 4, "right": 2, "none": 1}[letter["joins"]]
            assert len(pres[letter["letter"]]) == want, (sid, letter)


def test_syriac_classes_agree_with_letter_table() -> None:
    table = {x["letter"]: x["joins"] for x in entry("syriac")["letters"]}
    for row in scripts.load("syriac")["letters"]:
        assert (table[row["lower"]] == "dual") == row["joins_left"], row["lower"]


def test_every_letter_of_each_file_is_covered() -> None:
    for sid in JOINED:
        script = scripts.load(sid)
        table = {x["letter"] for x in entry(sid)["letters"]}
        if sid == "devanagari":
            want = [x["lower"] for x in script["letters"] if joining._is_consonant(x["lower"])]
            assert len(want) == 33
        else:
            want = [x["lower"] for x in script["letters"]]
        assert set(want) <= table, sid


@pytest.mark.parametrize(
    ("word", "pieces", "forms"),
    [
        ("بسم", ["بسم"], "بـ ـسـ ـم"),
        ("الرحمن", ["ا", "لر", "حمن"], "ا | لـ ـر | حـ ـمـ ـن"),
        ("وإياك", ["و", "إ", "يا", "ك"], "و | إ | يـ ـا | ك"),
        ("نستعين", ["نستعين"], "نـ ـسـ ـتـ ـعـ ـيـ ـن"),
    ],
)
def test_arabic_pieces(word: str, pieces: list[str], forms: str) -> None:
    e = entry("arabic")
    ps = joining.pieces(word, e)
    assert ["".join(c for c, _ in p) for p in ps] == pieces
    notes = joining.positional_notes(word, e)
    assert notes[1] == "forms: " + forms


def test_persian_zwnj_breaks_the_join() -> None:
    e = entry("persian")
    ps = joining.pieces("می‌کند", e)
    assert [[c for c, _ in p] for p in ps] == [["م", "ی"], ["ک", "ن", "د"]]
    assert [pos for _, pos in ps[0]] == ["initial", "final"]
    notes = joining.positional_notes("می‌کند", e)
    assert any("non-joiner" in n for n in notes)


def test_combining_marks_stay_with_their_letter() -> None:
    e = entry("arabic")
    ps = joining.pieces("بِسْمِ", e)
    assert len(ps) == 1 and [c for c, _ in ps[0]] == ["بِ", "سْ", "مِ"]


def test_unknown_letter_raises() -> None:
    with pytest.raises(KeyError):
        joining.pieces("abc", entry("arabic"))


def test_ligature_notes() -> None:
    e = entry("arabic")
    assert "written as the ligature الله" in joining.positional_notes("الله", e)
    assert "lām-alif written as the ligature لا" in joining.positional_notes("ولا", e)
    assert not any("ligature" in n for n in joining.positional_notes("بسم", e))


def test_syriac_pieces() -> None:
    e = entry("syriac")
    ps = joining.pieces("ܒܪܫܝܬ", e)
    assert ["".join(c for c, _ in p) for p in ps] == ["ܒܪ", "ܫܝܬ"]


def test_devanagari_conjuncts() -> None:
    e = entry("devanagari")
    assert joining.conjuncts("यज्ञस्य", e) == [("ज्ञ", "ligature"), ("स्य", "half form")]
    assert joining.conjuncts("धर्मक्षेत्रे", e) == [
        ("र्म", "reph"),
        ("क्ष", "ligature"),
        ("त्र", "ligature"),
    ]
    assert joining.conjuncts("देवमृत्विजम्", e) == [("त्व", "half form"), ("म्", "final virama")]
    assert joining.conjuncts("प्र", e) == [("प्र", "rakar")]
    assert joining.conjuncts("द्ध", e) == [("द्ध", "stacked")]
    assert joining.conjuncts("पुरोहितं", e) == []
    notes = joining.headline_notes("रत्नधातमम्", e)
    assert "headline broken over the left part of ध (not घ)" in notes


def test_devanagari_half_forms() -> None:
    table = {x["letter"]: x["half"] for x in entry("devanagari")["letters"]}
    assert {c for c, k in table.items() if k == "none"} == set("ङछटठडढदह")
    assert {c for c, k in table.items() if k == "hook"} == {"क", "फ"}
    assert table["र"] == "ra"
    assert joining.half_form("स", "stem") == "स्‍"
    assert joining.half_form("ट", "none") == "ट्"


def test_ligature_forms_and_unicode_names() -> None:
    for sid in JOINED:
        e = entry(sid)
        for lig in e["ligatures"]:
            if "unicode" in lig:
                ch = unicodedata.lookup(lig["unicode"])
                assert lig["form"] in (ch, unicodedata.normalize("NFKC", ch)), lig
    dev = {lig["form"] for lig in entry("devanagari")["ligatures"]}
    assert dev == {"क्ष", "ज्ञ", "त्र", "श्र"}
    assert entry("syriac")["ligatures"] == []


def test_latin_cursive_agrees_with_modern_cursive_hand() -> None:
    table = {x["letter"]: x for x in entry("latin")["letters"]}
    assert {c for c, x in table.items() if x["exit"] == "waistline"} == set("bovw")
    assert {c for c, x in table.items() if "lift" in x} == set("ijtx")
    e = entry("latin")
    assert joining.cursive_notes("oris", e)[0] == "waistline joins: or"
    assert "after the word: dot of i" in joining.cursive_notes("divisa", e)
    assert joining.cursive_notes("cano", e) == ["up to the waistline into the oval: ca, no"]
    assert joining.cursive_notes("est", e) == ["after the word: crossbar of t"]


def test_italian_corsivo() -> None:
    # Issue #114: the Italian school cursive, from Villa's joins and Venturelli's model.
    e = entry("italian")
    table = {x["letter"]: x for x in e["letters"]}
    script = scripts.load("italian")
    letters = [x["lower"] for x in script["letters"]]
    for supp in script["supplement"]:
        letters += [x["lower"] for x in supp["letters"]]
    assert set(table) == set(letters)
    # Only b, o, v and w leave high (Villa: "bOovw alta in uscita").
    assert {c for c, x in table.items() if x["exit"] == "waistline"} == set("bovw") | {"ò"}
    assert {c for c, x in table.items() if x["entry"] == "oval"} == set("acdgoq") | set("àò")
    assert {c for c, x in table.items() if x["entry"] == "overcurve"} == set("mnvxz")
    assert {c for c, x in table.items() if "lift" in x} == set("ijtx") | set("àèéìòù")
    # An accented vowel joins as its base letter does, and its accent waits for the word.
    for ch, base in zip("àèéìòù", "aeeiou", strict=True):
        assert (table[ch]["entry"], table[ch]["exit"]) == (
            table[base]["entry"],
            table[base]["exit"],
        )
        kind = "acute" if ch == "é" else "grave"
        assert table[ch]["lift"] == f"{kind} accent"
    assert joining.cursive_notes("città", e) == [
        "up to the waistline into the oval: tà",
        "after the word: dot of i, crossbar of t, grave accent of à",
    ]
    assert joining.cursive_notes("altrove", e)[0] == "waistline joins: ov, ve"
    assert "cursive shapes: p" in joining.cursive_notes("più", e)
    assert any("Villa" in s for s in e["sources"])
    assert any("Venturelli" in s for s in e["sources"])
    # The differences from the Latin (Palmer) entry are stated, not silent.
    latin = {x["letter"]: x for x in entry("latin")["letters"]}
    differ = sorted(c for c in latin if latin[c] != table[c])
    assert differ == ["c", "p", "q", "y"]
    note = next(n for n in e["notes"] if "differs from the Latin entry" in n)
    for c in differ:
        assert f"; {c} " in note or f": {c} " in note
    html = joining.joining_sheet(script)
    assert "Corsivo" in html and "No ligature is listed" in html


def test_cyrillic_cursive() -> None:
    e = entry("cyrillic")
    table = {x["letter"]: x for x in e["letters"]}
    assert {c for c, x in table.items() if x.get("entry") == "hook"} == set("лмя")
    assert {c for c, x in table.items() if "lift" in x} == set("йё")
    assert set("типд") <= {c for c, x in table.items() if "shape" in x}
    notes = joining.cursive_notes("имя", e)
    assert "hook starts: м я" in notes
    assert joining.cursive_notes("небесах", e) == ["joined throughout"]


def test_drills_come_from_the_copy_lines() -> None:
    for sid in JOINED:
        script = scripts.load(sid)
        lines = {c["source"]: c for c in script["copy_lines"]}
        e = entry(sid)
        assert len(e["drills"]) >= 10, sid
        for d in e["drills"]:
            assert d["word"] in lines[d["source"]]["text"], d
            assert joining.drill_gloss(e, d), d


def test_audit_catches_bad_data() -> None:
    good = json.loads((ROOT / "src/hand_script/data/joining.json").read_text(encoding="utf-8"))

    def problems(mutate) -> list[str]:
        doc = copy.deepcopy(good)
        mutate({e["script"]: e for e in doc["scripts"]})
        return joining.audit(doc)

    def wrong_class(es):
        next(x for x in es["arabic"]["letters"] if x["letter"] == "د")["joins"] = "dual"

    assert any("presentation forms" in p for p in problems(wrong_class))

    def wrong_syriac(es):
        next(x for x in es["syriac"]["letters"] if x["letter"] == "ܒ")["joins"] = "right"

    assert any("syriac.json" in p for p in problems(wrong_syriac))

    def missing_letter(es):
        es["persian"]["letters"] = [x for x in es["persian"]["letters"] if x["letter"] != "گ"]

    assert any("گ has no joining entry" in p for p in problems(missing_letter))

    def foreign_word(es):
        es["latin"]["drills"].append({"word": "amicus", "source": "Aeneid 1.1"})

    assert any("amicus" in p for p in problems(foreign_word))

    def wrong_exit(es):
        next(x for x in es["latin"]["letters"] if x["letter"] == "a")["exit"] = "waistline"

    assert any("exit of a" in p for p in problems(wrong_exit))

    def wrong_lig(es):
        es["devanagari"]["ligatures"][0]["parts"] = ["क", "स"]

    assert any("not its parts" in p for p in problems(wrong_lig))

    def wrong_name(es):
        es["arabic"]["ligatures"][0]["unicode"] = "ARABIC LIGATURE ALLAH ISOLATED FORM"

    assert any("is not لا" in p for p in problems(wrong_name))


def test_validate_rejects_malformed() -> None:
    good = joining.load()
    bad = copy.deepcopy(good)
    bad["schema"] = "x"
    with pytest.raises(joining.JoiningError):
        joining.validate(bad)
    bad = copy.deepcopy(good)
    bad["scripts"][0]["letters"][0]["joins"] = "left"
    with pytest.raises(joining.JoiningError, match="joins"):
        joining.validate(bad)
    bad = copy.deepcopy(good)
    bad["scripts"].append(copy.deepcopy(bad["scripts"][0]))
    with pytest.raises(joining.JoiningError, match="duplicate script"):
        joining.validate(bad)
    bad = copy.deepcopy(good)
    bad["scripts"][3]["model"] = "stacked"
    with pytest.raises(joining.JoiningError, match="model"):
        joining.validate(bad)


class _Counter(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.classes: list[str] = []

    def handle_starttag(self, tag, attrs) -> None:
        self.classes.append(dict(attrs).get("class") or "")


def test_sheet_structure() -> None:
    for sid in JOINED:
        script = scripts.load(sid)
        e = entry(sid)
        html = joining.joining_sheet(script)
        p = _Counter()
        p.feed(html)
        assert p.classes.count("row") >= len(e["letters"]), sid
        assert p.classes.count("wrow") == len(e["drills"]), sid
        assert p.classes.count("lig") == len(e["ligatures"]), sid
        assert ("wcells rtl" in p.classes) == (script["direction"] == "rtl"), sid
        for d in e["drills"]:
            assert d["word"] in html or d["word"].replace("‌", "&zwnj;") in html
        for s in e["sources"]:
            assert s.split(",")[0] in html
        assert html == joining.joining_sheet(script)  # deterministic
    assert "No ligature is listed" in joining.joining_sheet(scripts.load("syriac"))
    assert "font-style: italic" in joining.joining_sheet(scripts.load("cyrillic"))
    with pytest.raises(KeyError):
        joining.joining_sheet(scripts.load("greek"))


def test_sheet_kinds_site_and_committed_sheets() -> None:
    for sid in JOINED:
        kinds = [k for k, _ in sheets.sheet_kinds(scripts.load(sid))]
        assert "joining" in kinds
        path = ROOT / "sheets" / f"{sid}-joining.html"
        assert path.read_text(encoding="utf-8") == joining.joining_sheet(scripts.load(sid))
    assert "joining" not in [k for k, _ in sheets.sheet_kinds(scripts.load("greek"))]
    assert site.KIND_LABEL["joining"] == "Joining sheets"


def test_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["joining", "--audit"]) == 0
    assert "joining data: ok" in capsys.readouterr().out
    assert cli.main(["joining", "arabic"]) == 0
    out = capsys.readouterr().out
    assert "do not join the next letter: ا د ذ ر ز و ء أ إ آ ؤ ة" in out
    assert "الرحمن  (Quran 1:1): 3 pieces" in out
    assert cli.main(["joining", "--json"]) == 0
    assert [e["script"] for e in json.loads(capsys.readouterr().out)] == JOINED
    assert cli.main(["joining", "hebrew"]) == 2
    assert "no joining data" in capsys.readouterr().out


def test_review_fixes() -> None:
    dev = entry("devanagari")
    # decomposed nukta spellings are read like the precomposed letters
    assert joining.conjuncts("ड़्य", dev) == [("ड़्य", "stacked")]
    assert joining.conjuncts("ज्ज़", dev) == [("ज्ज़", "half form")]
    assert joining.conjuncts("क़्", dev) == [("क़्", "final virama")]
    # a word with a broken-headline letter is not called unbroken
    notes = joining.headline_notes("धर्मक्षेत्रे", dev)
    assert "one unbroken headline over the whole word" not in notes
    assert joining.headline_notes("समवेता", dev)[0] == "one unbroken headline over the whole word"
    # lām-alif is found through vowel marks, never across a piece boundary
    ar = entry("arabic")
    assert "lām-alif written as the ligature لا" in joining.positional_notes("وَلَا", ar)
    assert not any("لا" in n for n in joining.positional_notes("بسم", ar)[2:])


def test_audit_review_fixes() -> None:
    good = joining.load()
    doc = copy.deepcopy(good)
    latin = next(e for e in doc["scripts"] if e["script"] == "latin")
    next(x for x in latin["letters"] if x["letter"] == "a")["entry"] = "upstroke"
    assert any("entry of a" in p for p in joining.audit(doc))
    doc = copy.deepcopy(good)
    latin = next(e for e in doc["scripts"] if e["script"] == "latin")
    latin["hand_id"] = "nonesuch"
    latin["drills"].append({"word": "amicus", "source": "Aeneid 1.1"})
    found = joining.audit(doc)
    assert any("no hand 'nonesuch'" in p for p in found)
    assert any("amicus" in p for p in found)  # the rest of the entry is still audited
    doc = copy.deepcopy(good)
    doc["scripts"][0]["letters"][0]["joins"] = ["dual"]
    with pytest.raises(joining.JoiningError, match="joins"):
        joining.validate(doc)


def test_audit_reports_missing_required_script() -> None:
    doc = copy.deepcopy(joining.load())
    doc["scripts"] = [e for e in doc["scripts"] if e["script"] != "latin"]
    assert "latin: has no joining entry" in joining.audit(doc)


def test_precomposed_nukta_uses_base_letter_class() -> None:
    dev = entry("devanagari")
    assert joining.conjuncts("ड़्य", dev) == [("ड़्य", "stacked")]
    assert joining.conjuncts("ढ़्य", dev) == [("ढ़्य", "stacked")]


def test_zwnj_blocks_the_allah_ligature_note() -> None:
    ar = entry("arabic")
    assert "written as the ligature الله" in joining.positional_notes("الله", ar)
    assert not any("الله" in n for n in joining.positional_notes("ا‌لله", ar)[2:])


def test_join_controls_after_virama() -> None:
    dev = entry("devanagari")
    assert joining.conjuncts("क्‍ष", dev) == [("क्‍ष", "half form (ZWJ)")]
    assert joining.conjuncts("क्‌ष", dev) == [("क्‌ष", "virama shown (ZWNJ)")]
    assert joining.conjuncts("क्ष", dev) == [("क्ष", "ligature")]


# --- Old English: the insular hand, written apart (issue #96) ---------------------------


def test_old_english_is_written_apart_with_cited_ligatures() -> None:
    oe = entry("old-english")
    assert oe["model"] == "separate"
    assert any("Keller" in s and "Palaeographie" in s for s in oe["sources"])
    letters = {x["letter"]: x for x in oe["letters"]}
    assert set(letters) == {x["lower"] for x in scripts.load("old-english")["letters"]}
    assert joining.letter_label(letters["b"], "separate") == "written apart"
    assert letters["a"]["joins_in"] == ["æ", "ę"]
    assert joining.letter_label(letters["s"], "separate").endswith("ſt ſƿ ſp ſc")
    forms = [lig["form"] for lig in oe["ligatures"]]
    assert forms[:2] == ["æ", "ę"] and "oe" not in forms  # oe is written without a ligature
    assert "ð" in joining.not_joining(oe) and "a" not in joining.not_joining(oe)


def test_old_english_drill_notes_name_the_ligatures() -> None:
    oe = entry("old-english")
    assert joining.drill_notes("Hƿæt", oe)[1] == "ligatures: æ (ash (ae))"
    assert joining.drill_notes("sculon", oe)[1] == "ligatures: ſc (long s + c)"
    assert joining.drill_notes("þu", oe) == ["every letter written apart: lift the pen after each"]


def test_separate_model_rejects_an_unlisted_ligature() -> None:
    doc = copy.deepcopy(joining.load())
    oe = next(e for e in doc["scripts"] if e["script"] == "old-english")
    oe["letters"][0]["joins_in"] = ["zz"]
    with pytest.raises(joining.JoiningError, match="not a ligature"):
        joining.validate(doc)
    oe["letters"][0]["joins_in"] = ["ſt"]  # a is not a part of ſt
    with pytest.raises(joining.JoiningError, match="not a part"):
        joining.validate(doc)


def test_old_english_joining_sheet() -> None:
    html = joining.joining_sheet(scripts.load("old-english"))
    assert "Letters that never join a neighbour" in html
    assert "letter by letter, lifting the pen after each letter" in html
    assert (ROOT / "sheets" / "old-english-joining.html").read_text(encoding="utf-8") == html
