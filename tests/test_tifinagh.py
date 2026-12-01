"""The Tifinagh alphabet data file and its registries (issue #96)."""

from __future__ import annotations

import unicodedata

from hand_script import (
    alphabet_schema,
    conventions,
    coverage,
    reading,
    scripts,
    sheets,
    transliterate,
    typology_atlas,
)

IRCAM = [
    "a",
    "b",
    "g",
    "gʷ",
    "d",
    "ḍ",
    "e",
    "f",
    "k",
    "kʷ",
    "h",
    "ḥ",
    "ɛ",
    "x",
    "q",
    "i",
    "j",
    "l",
    "m",
    "n",
    "u",
    "r",
    "ṛ",
    "ɣ",
    "s",
    "ṣ",
    "c",
    "t",
    "ṭ",
    "w",
    "y",
    "z",
    "ẓ",
]


def doc() -> dict:
    return scripts.load("tifinagh")


def test_the_33_ircam_letters_in_unicode_order() -> None:
    letters = doc()["letters"]
    assert [x["translit"] for x in letters] == IRCAM
    firsts = [ord(x["lower"][0]) for x in letters]
    assert firsts == sorted(firsts)  # the Unicode block follows the IRCAM order
    for x in letters:
        assert x["upper"] == ""
        names = [unicodedata.name(c) for c in x["lower"]]
        assert x["unicode"] == ", ".join(names)
        assert all(n.startswith("TIFINAGH ") for n in names)
        assert x["name"].startswith("y") and x["formation"] and x["sound"]
    labialized = [x["lower"] for x in letters if len(x["lower"]) == 2]
    assert labialized == ["ⴳⵯ", "ⴽⵯ"]


def test_the_file_passes_the_schema_and_data_quality_checks() -> None:
    d = doc()
    assert alphabet_schema.validate(d, "tifinagh") == []
    assert alphabet_schema.passage_gaps(d) == []
    assert alphabet_schema.word_problems(d) == []
    assert alphabet_schema.codepoint_problems(d) == []
    assert alphabet_schema.duplicate_codepoints(d) == []


def test_copy_lines_cite_the_declaration() -> None:
    for line in doc()["copy_lines"]:
        assert line["source"].startswith("Universal Declaration of Human Rights, Article 1")
        assert "Azetta Amazigh" in line["edition"] and "udhr_zgh.xml" in line["edition"]
        latin = [transliterate.word_to_latin("tifinagh", w) for w in line["text"].split()]
        assert " ".join(latin) == line["translit"]
        for w, back in zip(line["text"].split(), latin, strict=True):
            assert transliterate.word_from_latin("tifinagh", back) == w


def test_numerals_are_western_digits_with_a_source() -> None:
    entry = conventions.for_script("tifinagh")
    (ns,) = entry["numerals"]
    assert ns["system"] == "Western Arabic digits" and ns["kind"] == "positional"
    assert [s["glyph"] for s in ns["signs"]] == list("0123456789")
    assert any("encodes no digits" in s for s in entry["sources"])
    assert conventions.audit() == []
    assert any(i["answer"] == "1948" for i in conventions.drill_items("tifinagh"))


def test_reading_passages_and_sheets() -> None:
    assert reading.problems("tifinagh") == []
    kinds = [k for k, _ in sheets.sheet_kinds(doc())]
    assert {"letters", "copy", "conventions", "key"} <= set(kinds)
    assert "joining" not in kinds  # Tifinagh is written apart (scripts.json)


def test_the_atlas_has_no_tifinagh_holes() -> None:
    profile = next(p for p in typology_atlas.profiles() if p.spec.id == "tifinagh")
    assert profile.files == ("tifinagh",)
    assert profile.row("Case").short == "one case"
    assert profile.row("Numerals").short == "Western Arabic digits"
    assert "not recorded" not in " ".join(r.value for r in profile.rows)
    assert set(coverage.gaps("tifinagh")) == {"stroke diagram"}
