"""Transliteration both ways (`transliterate.py`, `hand-script transliterate`)."""

from __future__ import annotations

import unicodedata

import pytest

from hand_script import cli, paper, plan, scripts
from hand_script import transliterate as T

ALL = T.scripts_with_word_lists()


def _nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def test_every_script_with_a_word_list_has_one_cited_standard() -> None:
    assert scripts.available() == ALL
    for sid in ALL:
        std = T.standard(sid)
        assert std.engine in ("table", "abugida", "hangul", "lexical"), sid
        assert len(std.citation) > 20, sid
        assert T.drills(sid), f"{sid}: no drills"


@pytest.mark.parametrize("sid", ALL)
def test_drilled_passages_round_trip(sid: str) -> None:
    for line, latin, grade in T.passage_drills(sid):
        assert T.passage_from_latin(sid, latin, line) == _nfc(line["text"])
        assert grade == T.PASSAGES_GRADE


@pytest.mark.parametrize("sid", ALL)
def test_reverse_drills_round_trip(sid: str) -> None:
    for d in T.drills(sid):
        assert T.word_to_latin(sid, d.word) == d.latin
        if d.reverse:
            assert T.word_from_latin(sid, d.latin, d.gloss) == d.word, (sid, d)
    assert any(d.reverse for d in T.drills(sid)), sid


def test_passages_round_trip_wherever_the_standard_decides() -> None:
    # Every copy line of these files comes back exactly from its Latin letters.
    whole = [
        "bengali",
        "cherokee",
        "coptic",
        "cyrillic",
        "devanagari",
        "elder-futhark",
        "ethiopic",
        "georgian",
        "hanzi",
        "hebrew",
        "kangxi-radicals",
        "latin",
        "ogham",
        "old-english",
        "phoenician",
        "syriac",
        "tamil",
        "tibetan",
    ]
    for sid in whole:
        lines = scripts.load(sid)["copy_lines"]
        assert len(T.passage_drills(sid)) == len(lines), sid
    # ... and these at least in part; the rest is what the standard writes alike.
    for sid in ("arabic", "greek", "hangul", "hiragana", "katakana", "persian", "thai"):
        assert T.passage_drills(sid), sid


@pytest.mark.parametrize(
    "sid",
    ["devanagari", "tamil", "georgian", "coptic", "elder-futhark", "phoenician", "cherokee"],
)
def test_output_matches_the_copy_lines_own_transliteration(sid: str) -> None:
    # Independent check: the files' editors transliterated these lines under the same
    # standard (IAST, ISO 15919, the Georgian national system ...).
    def norm(s: str) -> str:
        return _nfc(s).replace(" ", "").lower()

    for line in scripts.load(sid)["copy_lines"]:
        assert norm(T.passage_to_latin(sid, line)) == norm(line["translit"]), line["source"]


@pytest.mark.parametrize(
    ("sid", "word", "latin"),
    [
        # Revised Romanization, art. 8 (transliteration): its own examples
        ("hangul", "굳이", "gud-i"),
        ("hangul", "없었습니다", "eobs-eoss-seubnida"),
        ("hangul", "붓꽃", "buskkoch"),
        ("hangul", "조랑말", "jolangmal"),
        # ISO 15919 colon where letters would merge
        ("devanagari", "कइ", "ka:i"),
        ("devanagari", "क्ह", "k:ha"),
        ("devanagari", "कै", "kai"),
        ("devanagari", "धर्मक्षेत्रे", "dharmakṣetre"),
        # Hepburn apostrophe after n
        ("hiragana", "かんい", "kan'i"),
        ("hiragana", "かに", "kani"),
        # ALA-LC Greek context rules
        ("greek", "αγγελος", "angelos"),
        ("greek", "ρημα", "rhēma"),
        ("greek", "ευ", "eu"),
        ("greek", "Αχιληος", "Achilēos"),
        # final forms, prefixes, case
        ("hebrew", "מלך", "mlk"),
        ("persian", "می‌کند", "my-knd"),
        ("cyrillic", "Слово", "Slovo"),
        ("cyrillic", "Въ", "Vʺ"),
        ("old-english", "Hƿæt", "Hwæt"),
        ("italian", "città", "città"),
        ("italian", "Perché", "Perché"),
    ],
)
def test_standard_values_both_ways(sid: str, word: str, latin: str) -> None:
    assert T.word_to_latin(sid, word) == latin
    assert T.word_from_latin(sid, latin) == _nfc(word)


def test_what_the_standard_writes_alike_is_not_drilled_back() -> None:
    # Hamza seats are all ʾ in DIN 31635; を and お are both o in Modified Hepburn.
    arabic = {d.word: d for d in T.drills("arabic")}
    assert not arabic["إياك"].reverse
    assert arabic["بسم"].reverse
    kana = {d.word: d for d in T.drills("hiragana")}
    assert not kana["ちりぬるを"].reverse
    assert T.reversible("hiragana", "いろは")
    # pinyin alone does not decide the character; with its meaning it does
    assert T.word_from_latin("hanzi", "zhī") is None
    hanzi = {d.word: d for d in T.drills("hanzi")}
    assert T.word_from_latin("hanzi", "zhī", hanzi["知"].gloss) == "知"
    assert T.word_from_latin("hanzi", "zhī", hanzi["之"].gloss) == "之"


def test_grades_follow_the_plan_letter_groups() -> None:
    for sid in ALL:
        doc = scripts.load(sid)
        grades = T.letter_grades(sid)
        for g in range(plan.LETTER_WEEKS):
            for letter in plan._chunk(list(doc["letters"]), plan.LETTER_WEEKS, g):
                assert grades[_nfc(letter["lower"])] == g + 1, (sid, letter["lower"])
        for d in T.drills(sid):
            assert d.grade in T.GRADES
    assert T.grade_of("hiragana", "あい") == 1  # the first letter group
    assert T.grade_of("hiragana", "ゐ") == T.PASSAGES_GRADE  # a supplement letter
    assert T.grade_of("devanagari", "कि") == max(
        T.letter_grades("devanagari")["क"], T.letter_grades("devanagari")["इ"]
    ), "a vowel sign counts as its vowel letter"


def test_sheet_is_graded_and_deterministic() -> None:
    for sid in ("hiragana", "devanagari", "hanzi"):
        assert T.sheet(sid) == T.sheet(sid)
        low = T.sheet(sid, 1)
        for d in T.drills(sid):
            if d.grade > 1:
                assert f">{d.latin}<" not in low, (sid, d)
    assert "C. Whole passages" in T.sheet("devanagari")
    assert "C. Whole passages" not in T.sheet("devanagari", 3)
    with pytest.raises(ValueError):
        T.sheet("greek", 0)


def test_answer_key_follows_on_its_own_pages() -> None:
    html = T.sheet("cyrillic")
    key = html.index('<section class="key">')
    assert key > html.rindex('<section class="part">')
    assert "section.key, section.part { break-before: page" in html
    part_a = html[: html.index("B. Latin letters back")]
    for d in T.drills("cyrillic"):
        assert f">{d.latin}<" not in part_a
        assert f">{d.latin}<" in html[key:]
    assert '<section class="part passage-back">' in T.sheet("cherokee")


@pytest.mark.parametrize("paper_id", list(paper.PAPERS))
def test_every_sheet_passes_the_print_audit(paper_id: str) -> None:
    failures = []
    for sid in ALL:
        html = paper.apply(T.sheet(sid), paper_id)
        failures += [f"{sid}: {p}" for p in paper.audit(html, paper_id)]
    assert failures == []


def test_cli(tmp_path) -> None:
    out = tmp_path / "dev.html"
    assert cli.main(["transliterate", "devanagari", "--grade", "3", "-o", str(out)]) == 0
    assert out.read_text(encoding="utf-8") == T.sheet("devanagari", 3)
    letter = tmp_path / "greek.html"
    assert cli.main(["transliterate", "greek", "--paper", "letter", "-o", str(letter)]) == 0
    assert "size: letter" in letter.read_text(encoding="utf-8")
    assert cli.main(["transliterate", "all", "--out", str(tmp_path / "all")]) == 0
    assert len(list((tmp_path / "all").glob("*-transliteration.html"))) == len(ALL)
    assert cli.main(["transliterate", "klingon", "-o", str(out)]) == 2
    assert cli.main(["transliterate", "greek", "--grade", "5", "-o", str(out)]) == 2
