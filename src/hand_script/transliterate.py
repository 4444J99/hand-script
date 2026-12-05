"""Transliteration both ways: graded drills from the founding-text word lists.

`hand-script transliterate SCRIPT` prints, for one alphabet data file, drills from its
copy lines' word lists (`words`) in both directions: script to Latin letters, and Latin
letters (with the word's meaning) back to the script. One named romanisation standard
is used per script (`STANDARDS`, each cited), and every drill is graded by the letters
the study plan has introduced so far.

Engines
-------
There are four, chosen by how the standard works:

- ``table``: one value per letter, applied letter by letter, plus the rules the
  standard states for context. Used for the alphabets, the abjads, the syllabaries and
  the Ethiopic vowel orders. The rules:
  - Greek (ALA-LC): γ is *n* before γ κ ξ χ; υ is *u* after α ε η ο; initial ρ is *rh*;
    final ς.
  - Hebrew: the five final letters at the end of a word.
  - Persian (ALA-LC): the zero width non-joiner after a prefix is a hyphen.
  - Hepburn: an apostrophe after *n* (ん) where the next sound would join it.
- ``abugida``: Devanagari (IAST) and Bengali and Tamil (ISO 15919). A consonant carries
  the inherent *a*, a vowel sign replaces it, and the virama removes it. ISO 15919's
  colon separates letters wherever the Latin would otherwise read as one letter
  (*ka:i* for क + इ, against *kai* for कै).
- ``hangul``: the Revised Romanization's letter-by-letter transliteration (Ministry of
  Culture and Tourism, 2000, art. 8):
  - every jamo is romanised as spelt, and ㄱ ㄷ ㅂ ㄹ are always *g d b l*;
  - a silent ㅇ inside a word is a hyphen;
  - a hyphen also separates syllables that would otherwise be misread.
- ``lexical``: for the transcription standards that cannot be read back letter by letter
  (pinyin for Hanzi and the Kangxi radicals, RTGS for Thai, Wylie for the Tibetan
  syllables). The romanisation of each unit (character, word or syllable) comes from
  the copy line's own `translit`, aligned unit for unit, so it follows the cited
  edition. The way back is keyed by romanisation and meaning together.

Reversibility
-------------
`to_latin` and `from_latin` are inverses on every word and passage the standard
determines. `reversible` checks that by the round trip itself. A word the standard
cannot write back is still drilled from script to Latin, but it is left out of the
reverse drill, and the sheet says why. Examples:

- Arabic hamza seats, which DIN 31635 writes alike as *ʾ*;
- Coptic ⲑ against ⲧϩ, both *th*;
- を against お, both *o* in Modified Hepburn.

Grading
-------
`plan.py` introduces a script's main letters in `plan.LETTER_WEEKS` (3) near-equal groups
in data-file order, then moves on to the passages. A word's grade is the latest group of
any letter in it: 1-3, or 4 when it needs a supplement letter (taught with the passages).
A vowel sign counts as its vowel letter. Marks with no letter of their own (virama,
nukta, separators) and punctuation do not count.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from functools import cache
from html import escape

from . import alphabet_schema, paper, plan
from . import scripts as alphabet_data

PASSAGES_GRADE = plan.LETTER_WEEKS + 1  # 4: supplement letters, taught with the passages
GRADES = tuple(range(1, PASSAGES_GRADE + 1))
ZWNJ = "‌"


@dataclass(frozen=True)
class Standard:
    """The romanisation standard of one alphabet data file."""

    engine: str  # table, abugida, hangul or lexical
    citation: str
    separator: str = ""  # the standard's own separator, where it has one
    note: str = ""


_ISO15919 = "ISO 15919:2001, Transliteration of Devanagari and related Indic scripts into Latin"
STANDARDS: dict[str, Standard] = {
    "arabic": Standard(
        "table",
        "DIN 31635 (1982), Umschrift des arabischen Alphabets",
        note="Letter values applied letter by letter to the unvowelled text: alif ā, wāw w, "
        "yāʾ y; unwritten short vowels are not transliterated, and every hamza seat is ʾ.",
    ),
    "armenian": Standard(
        "table",
        "Hübschmann-Meillet-Benveniste transliteration (R. Schmitt, Grammatik des "
        "Klassisch-Armenischen, Innsbruck, 1981)",
        note="ու is u; և is ew.",
    ),
    "bengali": Standard("abugida", _ISO15919, ":", "Colon (ISO 15919) where letters would merge."),
    "cherokee": Standard(
        "table",
        "Romanization of the Cherokee syllabary as in the Unicode character names (Unicode 14.0)",
    ),
    "coptic": Standard(
        "table",
        "Egyptological convention for Coptic (Greek letters by their Greek values; ϣ š, ϥ f, "
        "ϧ x, ϩ h, ϫ j, ϭ č, ϯ ti)",
    ),
    "cyrillic": Standard(
        "table",
        "ISO 9:1995, Transliteration of Cyrillic characters into Latin characters",
        note="One Latin letter for each Cyrillic letter; the Church Slavonic letters follow "
        "the file's supplement.",
    ),
    "devanagari": Standard(
        "abugida",
        "IAST (International Alphabet of Sanskrit Transliteration, Geneva 1894)",
        ":",
        "Colon from ISO 15919 where letters would merge; IAST itself has no separator.",
    ),
    "elder-futhark": Standard(
        "table", "Standard runological transliteration (M. P. Barnes, Runes: A Handbook, 2012)"
    ),
    "ethiopic": Standard(
        "table",
        "Encyclopaedia Aethiopica transliteration (S. Uhlig, ed., 2003-2014): first order ä, "
        "sixth order ə",
        note="The sixth order is written ə throughout, also where it is not pronounced, so "
        "that every syllable sign can be read back.",
    ),
    "georgian": Standard(
        "table", "National system for the romanization of Georgian (Georgia, 2002)"
    ),
    "greek": Standard(
        "table",
        "ALA-LC Romanization Tables: Greek (ancient and medieval), Library of Congress",
        note="γ is n before γ κ ξ χ; υ is u after α ε η ο; initial ρ is rh. Words with "
        "breathings and accents are drilled from their unaccented copy line only.",
    ),
    "hangul": Standard(
        "hangul",
        "Revised Romanization of Korean (Ministry of Culture and Tourism, 2000), art. 8: "
        "transliteration letter by letter",
        "-",
        "ㄱ ㄷ ㅂ ㄹ always g d b l; a silent ㅇ inside a word is a hyphen. Middle Korean "
        "letters (ㆍ and the old initials) have no value in the standard and are not drilled.",
    ),
    "hanzi": Standard(
        "lexical",
        "Hanyu Pinyin (ISO 7098:2015), as in each copy line's reading",
        note="Pinyin cannot be read back to a character on its own: the way back is keyed "
        "by the reading and the meaning.",
    ),
    "hebrew": Standard(
        "table",
        "SBL Handbook of Style, 2nd ed. (2014): Hebrew, academic style",
        note="Consonants of the unpointed text letter by letter; ש is š, and the final forms "
        "stand at the end of a word.",
    ),
    "hiragana": Standard(
        "table",
        "Modified Hepburn romanization (Kenkyusha's New Japanese-English Dictionary, 3rd ed., "
        "1954)",
        "'",
        "n' (apostrophe) where ん would join the next sound.",
    ),
    "kangxi-radicals": Standard(
        "lexical",
        "Hanyu Pinyin (ISO 7098:2015), as in each copy line's reading",
        note="Pinyin cannot be read back to a character on its own: the way back is keyed "
        "by the reading and the meaning.",
    ),
    "katakana": Standard(
        "table",
        "Modified Hepburn romanization (Kenkyusha's New Japanese-English Dictionary, 3rd ed., "
        "1954)",
        "'",
        "n' (apostrophe) where ン would join the next sound.",
    ),
    "italian": Standard(
        "table",
        "Italian letters stand for themselves; accented vowels keep their accent (L. Serianni, "
        "Grammatica italiana, 1988)",
    ),
    "latin": Standard("table", "Latin letters stand for themselves"),
    "ogham": Standard(
        "table",
        "Letter values of the Auraicept na nÉces, as tabulated in D. McManus, A Guide to "
        "Ogam (Maynooth, 1991)",
    ),
    "old-english": Standard(
        "table",
        "Editorial practice of modern editions (Mitchell and Robinson, A Guide to Old English, "
        "8th ed., 2012): wynn printed w, insular g printed g",
    ),
    "persian": Standard(
        "table",
        "ALA-LC Romanization Tables: Persian (Library of Congress, 2012)",
        note="Letter values applied letter by letter to the unvowelled text (alif ā, vāv v, "
        "yā y); a zero width non-joiner after a prefix is a hyphen (mī-).",
    ),
    "phoenician": Standard(
        "table",
        "Standard Semitist transliteration (Daniels and Bright, The World's Writing Systems, 1996)",
    ),
    "syriac": Standard("table", "SBL Handbook of Style, 2nd ed. (2014): Syriac, academic style"),
    "tamil": Standard("abugida", _ISO15919, ":", "Colon (ISO 15919) where letters would merge."),
    "thai": Standard(
        "lexical",
        "Royal Thai General System of Transcription (RTGS), Royal Institute of Thailand, 1999, "
        "as in each copy line's transcription",
        note="RTGS writes neither tones nor every spelling difference, so it cannot be read "
        "back letter by letter; a line whose transcription does not divide word for word "
        "is not drilled.",
    ),
    "tibetan": Standard(
        "lexical",
        "Extended Wylie transliteration (after T. Wylie, Harvard Journal of Asiatic Studies 22, "
        "1959), as in each copy line's transliteration",
        note="Syllable by syllable, as the copy line gives it.",
    ),
    "tifinagh": Standard(
        "table",
        "IRCAM Latin transcription (M. Ameur, A. Bouhjar, F. Boukhris et al., Initiation à la "
        "langue amazighe, Rabat: IRCAM, 2004)",
        note="One Latin letter for each Tifinagh letter; ⴳⵯ and ⴽⵯ, written with the "
        "labialization mark, are gʷ and kʷ.",
    ),
}

# --- per-script tables ------------------------------------------------------------------

# Values that replace a data file's descriptive transliteration (one value per letter).
_OVERRIDES: dict[str, dict[str, str]] = {
    "arabic": {"ا": "ā", "و": "w", "ي": "y"},
    "persian": {"ا": "ā", "و": "v", "ی": "y", ZWNJ: "-"},
    "hebrew": {"ש": "š", "ך": "k", "ם": "m", "ן": "n", "ף": "p", "ץ": "ṣ"},
    "greek": {"ρ": "r", "υ": "y", "ς": "s"},
    "hangul": {},
}
_HEBREW_FINALS = {"כ": "ך", "מ": "ם", "נ": "ן", "פ": "ף", "צ": "ץ"}

# Vowel signs and other marks of the abugidas, under their standard.
_SIGNS: dict[str, dict[str, str]] = {
    "devanagari": {
        "ा": "ā",
        "ि": "i",
        "ी": "ī",
        "ु": "u",
        "ू": "ū",
        "ृ": "ṛ",
        "े": "e",
        "ै": "ai",
        "ो": "o",
        "ौ": "au",
    },
    "bengali": {
        "া": "ā",
        "ি": "i",
        "ী": "ī",
        "ু": "u",
        "ূ": "ū",
        "ৃ": "r̥",
        "ে": "e",
        "ৈ": "ai",
        "ো": "o",
        "ৌ": "au",
    },
    "tamil": {
        "ா": "ā",
        "ி": "i",
        "ீ": "ī",
        "ு": "u",
        "ூ": "ū",
        "ெ": "e",
        "ே": "ē",
        "ை": "ai",
        "ொ": "o",
        "ோ": "ō",
        "ௌ": "au",
    },
}
_VIRAMA = {"devanagari": "्", "bengali": "্", "tamil": "்"}
_ABUGIDA_MARKS = {
    "devanagari": {"ं": "ṃ", "ः": "ḥ", "ँ": "m̐"},
    "bengali": {},  # ং ঃ ঁ are letters of bengali.json
    "tamil": {},  # ஃ is a letter of tamil.json
}

# Revised Romanization, transliteration: initial, medial and final jamo (Unicode order).
_RR_INITIAL = [
    "g",
    "kk",
    "n",
    "d",
    "tt",
    "l",
    "m",
    "b",
    "pp",
    "s",
    "ss",
    "_",
    "j",
    "jj",
    "ch",
    "k",
    "t",
    "p",
    "h",
]
_RR_VOWEL = [
    "a",
    "ae",
    "ya",
    "yae",
    "eo",
    "e",
    "yeo",
    "ye",
    "o",
    "wa",
    "wae",
    "oe",
    "yo",
    "u",
    "wo",
    "we",
    "wi",
    "yu",
    "eu",
    "ui",
    "i",
]
_RR_FINAL = [
    "",
    *[
        "g",
        "kk",
        "gs",
        "n",
        "nj",
        "nh",
        "d",
        "l",
        "lg",
        "lm",
        "lb",
        "ls",
        "lt",
        "lp",
        "lh",
        "m",
        "b",
        "bs",
        "s",
        "ss",
        "ng",
        "j",
        "ch",
        "k",
        "t",
        "p",
        "h",
    ],
]


def standard(sid: str) -> Standard:
    """The romanisation standard of an alphabet data file."""
    return STANDARDS[sid]


@cache
def _doc(sid: str) -> dict:
    return alphabet_data.load(sid)


def _nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


@cache
def letter_grades(sid: str) -> dict[str, int]:
    """Each letter (every written form, NFC) and the grade at which the plan introduces it."""
    doc = _doc(sid)
    grades: dict[str, int] = {}
    main = list(doc["letters"])
    for g in range(plan.LETTER_WEEKS):
        for letter in plan._chunk(main, plan.LETTER_WEEKS, g):
            for f in _forms(letter):
                grades.setdefault(f, g + 1)
    for _, letter in alphabet_schema.letter_entries(doc):
        for f in _forms(letter):
            grades.setdefault(f, PASSAGES_GRADE)
    return grades


def _forms(letter: dict) -> list[str]:
    out = [letter["lower"], letter["upper"], *letter["practice"], *letter.get("orders", [])]
    return [_nfc(f) for f in out if f]


# --- the table engine ---------------------------------------------------------------------


def _first_value(letter: dict) -> str:
    return letter.get("translit") or letter.get("reading") or ""


@cache
def _table(sid: str) -> tuple[dict[str, tuple[str, str]], int]:
    """Source unit -> (Latin value, letter key), and the longest source unit.

    The letter key is the form whose grade counts (the letter's lower form, or the
    first-order form of an Ethiopic consonant).
    """
    doc = _doc(sid)
    over = _OVERRIDES.get(sid, {})
    table: dict[str, tuple[str, str]] = {}
    for _, letter in alphabet_schema.letter_entries(doc):
        key = _nfc(letter["lower"])
        if "orders" in letter:
            for form, label in zip(letter["orders"], letter["labels"], strict=True):
                table.setdefault(_nfc(form), (label.split(" (")[0], _nfc(form)))
            continue
        value = over.get(letter["lower"], _first_value(letter))
        if not value or "/" in value or "(" in value:
            continue
        table.setdefault(key, (value, key))
        if letter["upper"]:
            table.setdefault(_nfc(letter["upper"]), (value[:1].upper() + value[1:], key))
    for src, value in over.items():
        base = next((k for k, v in _HEBREW_FINALS.items() if v == src), src)
        table.setdefault(src, (value, base))
    return table, max(len(k) for k in table)


def _table_units(sid: str, word: str) -> list[tuple[str, str, str | None]] | None:
    """`(source, latin, letter key)` per unit of a word, or None if a character has no value."""
    table, longest = _table(sid)
    out: list[tuple[str, str, str | None]] = []
    i = 0
    while i < len(word):
        for n in range(min(longest, len(word) - i), 0, -1):
            src = word[i : i + n]
            if src in table:
                value, key = table[src]
                out.append((src, value, key))
                i += n
                break
        else:
            return None
    if sid == "greek":
        out = _greek_context(out)
    return out


_GREEK_VELARS = {"γ", "κ", "ξ", "χ"}
_GREEK_U_AFTER = {"α", "ε", "η", "ο"}
_VELARS = ("g", "k", "x", "ch")  # γ κ ξ χ in Latin letters


def _greek_context(units: list[tuple[str, str, str | None]]) -> list[tuple[str, str, str | None]]:
    out = []
    for i, (src, value, key) in enumerate(units):
        nxt = units[i + 1][2] if i + 1 < len(units) else None
        prev = units[i - 1][2] if i else None
        if key == "γ" and nxt in _GREEK_VELARS:
            value = "N" if src.isupper() else "n"
        elif key == "υ" and prev in _GREEK_U_AFTER:
            value = "U" if src.isupper() else "u"
        elif key == "ρ" and i == 0:
            value = "Rh" if src.isupper() else "rh"
        out.append((src, value, key))
    return out


@cache
def _reverse_table(sid: str) -> tuple[dict[str, str], int]:
    """Latin value (lower case) -> source letter: the first letter of the file with it."""
    table, _ = _table(sid)
    rev: dict[str, str] = {}
    for src, (value, key) in table.items():
        if src != key and src.lower() != src:
            continue  # capitals come back by case
        rev.setdefault(value.lower(), key if sid != "hebrew" else src)
    if sid == "hebrew":
        for base in _HEBREW_FINALS:
            rev[table[base][0]] = base
    if sid == "greek":
        rev["rh"] = "ρ"
        rev["u"] = "υ"
        rev["s"] = "σ"
    return rev, max(len(k) for k in rev)


def _upper_of(sid: str, letter: str) -> str | None:
    for _, x in alphabet_schema.letter_entries(_doc(sid)):
        if _nfc(x["lower"]) == letter and x["upper"]:
            return _nfc(x["upper"])
    return None


def _table_back(sid: str, latin: str) -> str | None:
    rev, longest = _reverse_table(sid)
    sep = STANDARDS[sid].separator
    out: list[str] = []
    i = 0
    while i < len(latin):
        if sep and latin[i] == sep:
            i += 1
            continue
        for n in range(min(longest, len(latin) - i), 0, -1):
            chunk = latin[i : i + n]
            low = chunk.lower()
            if low in rev:
                letter = rev[low]
                if sid == "greek" and low == "n" and latin[i + 1 :].lower().startswith(_VELARS):
                    letter = "γ"  # ALA-LC: γ before γ κ ξ χ is n
                if chunk != low:
                    letter = _upper_of(sid, letter) or letter
                out.append(letter)
                i += n
                break
        else:
            return None
    if sid == "hebrew" and out and out[-1] in _HEBREW_FINALS:
        out[-1] = _HEBREW_FINALS[out[-1]]
    if sid == "greek" and out and out[-1] == "σ":
        out[-1] = "ς"
    return "".join(out)


# --- the abugida engine -------------------------------------------------------------------


_INDEPENDENT_VOWELS = frozenset(
    [
        "A",
        "AA",
        "I",
        "II",
        "U",
        "UU",
        "E",
        "EE",
        "AI",
        "O",
        "OO",
        "AU",
        "VOCALIC R",
        "VOCALIC RR",
        "VOCALIC L",
    ]
)


@cache
def _abugida(sid: str) -> tuple[dict[str, str], dict[str, str], dict[str, str], dict[str, str]]:
    """Consonants (letter -> value without the inherent a), independent vowels, vowel
    signs and other marks (-> value), from the file's letters and `_SIGNS`."""
    consonants: dict[str, str] = {}
    vowels: dict[str, str] = {}
    marks = dict(_ABUGIDA_MARKS[sid])
    for _, letter in alphabet_schema.letter_entries(_doc(sid)):
        ch, value = _nfc(letter["lower"]), _first_value(letter)
        if _VIRAMA[sid] in ch:
            continue  # conjuncts (க்ஷ, ஸ்ரீ) are written as their letters
        name = unicodedata.name(ch[0])
        if " LETTER " not in name:
            marks[ch] = value  # anusvara, visarga, candrabindu, āytam
        elif name.split(" LETTER ", 1)[1] in _INDEPENDENT_VOWELS:
            vowels[ch] = value
        elif value.endswith("a") and len(value) > 1:
            consonants[ch] = value[:-1]
        else:
            consonants[ch] = value  # khanda ta: a consonant with no inherent a
    return consonants, vowels, dict(_SIGNS[sid]), marks


def _abugida_units(sid: str, word: str) -> list[tuple[str, str, str | None]] | None:
    consonants, vowels, signs, marks = _abugida(sid)
    virama = _VIRAMA[sid]
    sign_letter = {v: k for k, v in vowels.items()}
    out: list[tuple[str, str, str | None]] = []
    i = 0
    while i < len(word):
        two = word[i : i + 2]
        if len(two) == 2 and two in consonants:
            ch, i = two, i + 2
        else:
            ch, i = word[i], i + 1
        if ch in consonants:
            base = consonants[ch]
            nxt = word[i : i + 1]
            inherent = "" if ch in _dead(sid) else "a"
            if nxt in signs:
                out.append((ch + nxt, base + signs[nxt], ch))
                out.append(("", "", sign_letter.get(signs[nxt])))
                i += 1
            elif nxt == virama:
                out.append((ch + nxt, base, ch))
                i += 1
            else:
                out.append((ch, base + inherent, ch))
        elif ch in vowels:
            out.append((ch, vowels[ch], ch))
        elif ch in marks:
            out.append((ch, marks[ch], ch if ch in letter_grades(sid) else None))
        else:
            return None
    return [u for u in out if u[0] or u[2]]


@cache
def _dead(sid: str) -> frozenset[str]:
    """Consonant letters with no inherent vowel (Bengali khanda ta ৎ)."""
    consonants = _abugida(sid)[0]
    return frozenset(
        _nfc(x["lower"])
        for _, x in alphabet_schema.letter_entries(_doc(sid))
        if _nfc(x["lower"]) in consonants and not _first_value(x).endswith("a")
    )


def _abugida_back(sid: str, latin: str) -> str | None:
    consonants, vowels, signs, marks = _abugida(sid)
    virama = _VIRAMA[sid]
    full = {c: b for c, b in consonants.items() if c not in _dead(sid)}
    dead = {c: b for c, b in consonants.items() if c in _dead(sid)}
    # Latin read greedily: the longest value first; at equal length a consonant, then a vowel.
    cands = (
        [("c", b, c) for c, b in full.items()]
        + [("d", b, c) for c, b in dead.items()]
        + [("v", v, c) for c, v in vowels.items()]
        + [("m", v, c) for c, v in marks.items()]
    )
    i = 0
    sep = STANDARDS[sid].separator
    tokens: list[tuple[str, str, str]] = []
    while i < len(latin):
        if latin[i] == sep:
            tokens.append(("sep", sep, ""))
            i += 1
            continue
        best = None
        for kind, val, ch in cands:
            if val and latin.startswith(val, i):
                rank = (len(val), kind == "c", kind == "v")
                if best is None or rank > best[0]:
                    best = (rank, kind, val, ch)
        if best is None:
            return None
        _, kind, val, ch = best
        tokens.append((kind, val, ch))
        i += len(val)
    sign_of = {v: s for s, v in signs.items()}
    out: list[str] = []
    k = 0
    while k < len(tokens):
        kind, val, ch = tokens[k]
        nxt = tokens[k + 1] if k + 1 < len(tokens) else None
        if kind == "c":
            if nxt and nxt[0] == "v" and nxt[1] == "a":
                out.append(ch)
                k += 2
                continue
            if nxt and nxt[0] == "v" and nxt[1] in sign_of:
                out.append(ch + sign_of[nxt[1]])
                k += 2
                continue
            out.append(ch + virama)
        elif kind in ("v", "d", "m"):
            out.append(ch)
        k += 1
    return "".join(out)


# --- the hangul engine --------------------------------------------------------------------


def _jamo(syllable: str) -> tuple[int, int, int] | None:
    code = ord(syllable) - 0xAC00
    if not 0 <= code < 11172:
        return None
    return code // 588, (code % 588) // 28, code % 28


def _compat(jamo_char: str) -> str:
    name = unicodedata.name(jamo_char).split(" ", 2)[2]
    try:
        return unicodedata.lookup("HANGUL LETTER " + name)
    except KeyError:
        return jamo_char


def _hangul_units(sid: str, word: str) -> list[tuple[str, str, str | None]] | None:
    out: list[tuple[str, str, str | None]] = []
    for i, syl in enumerate(word):
        parts = _jamo(syl)
        if parts is None:
            return None
        lead, vowel, tail = parts
        initial = _RR_INITIAL[lead]
        value = ("" if i == 0 else "-") if initial == "_" else initial
        value += _RR_VOWEL[vowel] + _RR_FINAL[tail]
        out.append((syl, value, None))
        for j in unicodedata.normalize("NFD", syl):
            if j != "ᄋ":
                out.append(("", "", _compat(j)))
    return out


@cache
def _syllable_parts() -> tuple[dict[str, int], dict[str, int], dict[str, int]]:
    ini = {v: i for i, v in enumerate(_RR_INITIAL) if v != "_"}
    vow = {v: i for i, v in enumerate(_RR_VOWEL)}
    fin = {v: i for i, v in enumerate(_RR_FINAL) if v}
    return ini, vow, fin


def _hangul_parses(seg: str, allow_empty_initial: bool, limit: int = 2) -> list[str]:
    """Every way `seg` reads as syllables (up to `limit`); an empty initial only first."""
    ini, vow, fin = _syllable_parts()
    results: list[str] = []

    def walk(pos: int, acc: str, first: bool) -> None:
        if len(results) >= limit:
            return
        if pos == len(seg):
            if acc:
                results.append(acc)
            return
        leads = [(v, i) for v, i in ini.items() if seg.startswith(v, pos)]
        if first and allow_empty_initial:
            leads.append(("", 11))
        for lv, li in leads:
            p1 = pos + len(lv)
            for vv, vi in vow.items():
                if not seg.startswith(vv, p1):
                    continue
                p2 = p1 + len(vv)
                tails = [("", 0)] + [(t, i) for t, i in fin.items() if seg.startswith(t, p2)]
                for tv, ti in tails:
                    walk(p2 + len(tv), acc + chr(0xAC00 + li * 588 + vi * 28 + ti), False)

    walk(0, "", True)
    return results


def _hangul_back(sid: str, latin: str) -> str | None:
    out = []
    for seg in latin.split("-"):
        parses = _hangul_parses(seg, allow_empty_initial=True)
        if len(parses) != 1:
            return None  # no reading, or more than one
        out.append(parses[0])
    return "".join(out)


# --- the lexical engine -------------------------------------------------------------------

_TIBETAN_SEP = re.compile("[་། ]+")


def _lexical_tokens(translit: str) -> list[str]:
    return [t for t in re.split(r"[\s,;.:!?/]+", translit) if t]


def _units_of_line(sid: str, text: str) -> list[str]:
    if sid in ("hanzi", "kangxi-radicals"):
        return [c for c in text if unicodedata.category(c) == "Lo"]
    if sid == "tibetan":
        return [s for s in _TIBETAN_SEP.split(text) if s]
    return []


@cache
def lexical_lines(sid: str) -> tuple[tuple[int, tuple[tuple[str, str, str], ...]], ...]:
    """Per drillable copy line: its index and `(unit, romanisation, gloss)` per unit.

    Units are characters (Hanzi, Kangxi), syllables (Tibetan) or the word-list words
    (Thai). A line whose transliteration does not divide unit for unit is left out.
    """
    out = []
    for n, line in enumerate(_doc(sid)["copy_lines"]):
        toks = _lexical_tokens(line["translit"])
        words = line["words"]
        if sid == "thai":
            units = [w["w"] for w in words]
            glosses = [w["g"] for w in words]
        else:
            units = _units_of_line(sid, line["text"])
            glosses = []
            for w in words:
                pieces = _units_of_line(sid, w["w"])
                glosses += [w["g"]] * len(pieces)
        if len(units) != len(toks) or len(glosses) != len(units):
            continue
        out.append((n, tuple(zip(units, toks, glosses, strict=True))))
    return tuple(out)


def _lexical_word(sid: str, word: str) -> tuple[str, ...] | None:
    """The romanisation of each unit of a word-list word, from the first line that has it."""
    pieces = [word] if sid == "thai" else _units_of_line(sid, word)
    for _, units in lexical_lines(sid):
        seq = [u for u, _, _ in units]
        for i in range(len(seq) - len(pieces) + 1):
            if seq[i : i + len(pieces)] == pieces:
                return tuple(units[i + j][1] for j in range(len(pieces)))
    return None


# --- the two directions -------------------------------------------------------------------


def units(sid: str, word: str) -> list[tuple[str, str, str | None]] | None:
    """`(source, latin, letter key)` for each unit of one word; None if not transliterable."""
    word = _nfc(word)
    engine = STANDARDS[sid].engine
    if engine == "table":
        return _table_units(sid, word)
    if engine == "abugida":
        return _abugida_units(sid, word)
    if engine == "hangul":
        return _hangul_units(sid, word)
    roms = _lexical_word(sid, word)
    if roms is None:
        return None
    pieces = [word] if sid == "thai" else _units_of_line(sid, word)
    out: list[tuple[str, str, str | None]] = [
        (p, r, p if sid in ("hanzi", "kangxi-radicals") else None)
        for p, r in zip(pieces, roms, strict=True)
    ]
    if sid in ("thai", "tibetan"):
        grades = letter_grades(sid)
        for ch in word:
            base = _tibetan_base(ch) if sid == "tibetan" else ch
            if base in grades:
                out.append(("", "", base))
    return out


def _tibetan_base(ch: str) -> str:
    """A subjoined Tibetan letter's ordinary form (U+0F90-0FBC are U+0F40-0F6C + 0x50)."""
    if "\u0f90" <= ch <= "\u0fbc":
        return chr(ord(ch) - 0x50)
    return ch


def word_to_latin(sid: str, word: str) -> str | None:
    """A word in Latin letters, with the standard's separator only where it is needed."""
    us = units(sid, word)
    if us is None:
        return None
    pieces = [u for u in us if u[0]]
    engine = STANDARDS[sid].engine
    if engine == "lexical":
        return " ".join(p[1] for p in pieces)
    sep = STANDARDS[sid].separator
    out = ""
    done = ""
    for src, latin, _ in pieces:
        done += src
        if (
            out
            and sep
            and not latin.startswith(sep)
            and word_from_latin(sid, out + latin) != done
            and word_from_latin(sid, out + sep + latin) == done
        ):
            out += sep  # only where the separator decides the reading
        out += latin
    return out


def word_from_latin(sid: str, latin: str, gloss: str = "") -> str | None:
    """A Latin word back in the script; for lexical scripts `gloss` picks the word."""
    engine = STANDARDS[sid].engine
    if engine == "table":
        return _table_back(sid, latin)
    if engine == "abugida":
        return _abugida_back(sid, latin)
    if engine == "hangul":
        return _hangul_back(sid, latin)
    return _lexical_back(sid, latin, gloss)


def _lexical_back(sid: str, latin: str, gloss: str) -> str | None:
    toks = latin.split(" ")
    found = []
    for tok in toks:
        hits = {
            u
            for _, units in lexical_lines(sid)
            for u, r, g in units
            if r == tok and (not gloss or g == gloss)
        }
        if len(hits) != 1:
            return None
        found.append(hits.pop())
    joiner = "་" if sid == "tibetan" else ""
    return joiner.join(found)


def reversible(sid: str, word: str, gloss: str = "") -> bool:
    """Whether the standard writes the word back exactly from its Latin letters."""
    latin = word_to_latin(sid, word)
    return latin is not None and word_from_latin(sid, latin, gloss) == _nfc(word)


_SPLIT = re.compile(r"(\s+)")


def _passage_pieces(sid: str, text: str) -> list[str]:
    if sid == "tibetan":
        return re.split("([་། ]+)", text)
    return _SPLIT.split(text)


def _is_punct(sid: str, ch: str) -> bool:
    listed = {p["char"] for p in _doc(sid).get("punctuation", [])}
    return ch != ZWNJ and (ch in listed or unicodedata.category(ch).startswith("P"))


def _strip_punct(sid: str, piece: str) -> tuple[str, str, str]:
    """`(leading punctuation, word, trailing punctuation)` of one space-separated piece."""
    lead = ""
    while piece and _is_punct(sid, piece[0]):
        lead, piece = lead + piece[0], piece[1:]
    trail = ""
    while piece and _is_punct(sid, piece[-1]):
        trail, piece = piece[-1] + trail, piece[:-1]
    return lead, piece, trail


def passage_to_latin(sid: str, line: dict) -> str | None:
    """A whole copy line in Latin letters (punctuation and spacing kept); None if any
    word has no transliteration."""
    if STANDARDS[sid].engine == "lexical":
        for n, units in lexical_lines(sid):
            if _doc(sid)["copy_lines"][n] == line:
                return " ".join(r for _, r, _ in units)
        return None
    out = []
    for piece in _passage_pieces(sid, _nfc(line["text"])):
        if not piece or piece.isspace():
            out.append(piece)
            continue
        lead, word, trail = _strip_punct(sid, piece)
        latin = word_to_latin(sid, word) if word else ""
        if latin is None:
            return None
        out.append(lead + latin + trail)
    return "".join(out)


def passage_from_latin(sid: str, latin: str, line: dict | None = None) -> str | None:
    """A Latin passage back in the script (for lexical scripts, `line` gives the glosses)."""
    if STANDARDS[sid].engine == "lexical":
        if line is None:
            return None
        for n, units in lexical_lines(sid):
            if _doc(sid)["copy_lines"][n] == line:
                toks = latin.split(" ")
                back = [_lexical_back(sid, t, g) for t, (_, _, g) in zip(toks, units, strict=True)]
                back_words = [w for w in back if w is not None]
                if len(back_words) != len(back):
                    return None
                return _rejoin(sid, line["text"], back_words)
        return None
    out = []
    for piece in _SPLIT.split(latin):
        if not piece or piece.isspace():
            out.append(piece)
            continue
        lead, word, trail = _strip_latin_punct(sid, piece)
        word_back = word_from_latin(sid, word) if word else ""
        if word_back is None:
            return None
        out.append(lead + word_back + trail)
    return "".join(out)


def _strip_latin_punct(sid: str, piece: str) -> tuple[str, str, str]:
    punct = {p["char"] for p in _doc(sid).get("punctuation", []) if p["char"] != ZWNJ}
    lead = ""
    while piece and piece[0] in punct:
        lead, piece = lead + piece[0], piece[1:]
    trail = ""
    while piece and piece[-1] in punct:
        trail, piece = piece[-1] + trail, piece[:-1]
    return lead, piece, trail


def _rejoin(sid: str, original: str, units_back: list[str]) -> str:
    """Put units back in the original line's spacing and punctuation."""
    out = []
    k = 0
    pieces = units_back
    i = 0
    text = original
    while i < len(text):
        if k < len(pieces) and text.startswith(pieces[k], i):
            out.append(pieces[k])
            i += len(pieces[k])
            k += 1
        else:
            out.append(text[i])
            i += 1
    return "".join(out) if k == len(pieces) else ""


def passage_round_trips(sid: str, line: dict) -> bool:
    """Whether a copy line comes back exactly from its Latin letters."""
    latin = passage_to_latin(sid, line)
    return latin is not None and passage_from_latin(sid, latin, line) == _nfc(line["text"])


# --- drills -------------------------------------------------------------------------------


@dataclass(frozen=True)
class Drill:
    """One word to transliterate, both ways where the standard allows."""

    word: str
    latin: str
    gloss: str
    source: str
    grade: int
    reverse: bool  # whether the standard writes it back exactly


def grade_of(sid: str, word: str) -> int | None:
    """The grade at which every letter of `word` has been introduced; None if untransliterable."""
    us = units(sid, word)
    if us is None:
        return None
    grades = letter_grades(sid)
    keys = [k for _, _, k in us if k]
    return max((grades.get(_nfc(k), PASSAGES_GRADE) for k in keys), default=1)


@cache
def drills(sid: str) -> tuple[Drill, ...]:
    """Every distinct word of the file's word lists that the standard transliterates,
    in passage order."""
    seen: set[str] = set()
    out = []
    for line in _doc(sid)["copy_lines"]:
        for w in line["words"]:
            word = _nfc(w["w"])
            if word in seen:
                continue
            latin = word_to_latin(sid, word)
            grade = grade_of(sid, word)
            if latin is None or grade is None:
                continue
            seen.add(word)
            gloss = w["g"]
            out.append(
                Drill(word, latin, gloss, line["source"], grade, reversible(sid, word, gloss))
            )
    return tuple(out)


def skipped_words(sid: str) -> tuple[str, ...]:
    """Word-list words the standard has no value for (left out of every drill)."""
    have = {d.word for d in drills(sid)}
    out = []
    for line in _doc(sid)["copy_lines"]:
        for w in line["words"]:
            word = _nfc(w["w"])
            if word not in have and word not in out:
                out.append(word)
    return tuple(out)


def passage_drills(sid: str) -> list[tuple[dict, str, int]]:
    """Copy lines drilled whole: `(line, latin, grade)` for each that round-trips."""
    out = []
    for line in _doc(sid)["copy_lines"]:
        if not passage_round_trips(sid, line):
            continue
        latin = passage_to_latin(sid, line)
        if latin is None:
            continue
        grades = [grade_of(sid, _nfc(w["w"])) for w in line["words"]]
        grade = max((g for g in grades if g is not None), default=PASSAGES_GRADE)
        out.append((line, latin, max(grade, PASSAGES_GRADE)))
    return out


def scripts_with_word_lists() -> list[str]:
    """Every alphabet data file with a founding-text word list."""
    return [
        s for s in alphabet_data.available() if any(c.get("words") for c in _doc(s)["copy_lines"])
    ]


# --- the sheet ----------------------------------------------------------------------------

_CSS = """
@page { size: A4; margin: 12mm; }
* { box-sizing: border-box; }
body { font-family: Helvetica, Arial, FALLBACK_FONTS, sans-serif;
       color: #222; margin: 0; font-size: 10pt; }
h1 { font-size: 15pt; margin: 0 0 1mm; }
h2 { font-size: 12pt; margin: 4mm 0 1mm; }
h3 { font-size: 10pt; margin: 3mm 0 1mm; color: #444; }
.sub { font-size: 8.5pt; color: #666; margin-bottom: 1.5mm; }
.d { display: flex; align-items: flex-end; border-bottom: 0.2mm solid #ccc;
     break-inside: avoid; page-break-inside: avoid; min-height: 11mm; }
.d .n { width: 7mm; color: #777; font-size: 8pt; }
.d .q { width: 75mm; font-size: 15pt; padding: 1mm 2mm 1mm 0; }
.d .q small { font-size: 8pt; color: #666; display: block; }
.d .l { flex: 1; height: 10mm; border-bottom: 0.3mm solid #47a; }
.p { break-inside: avoid; page-break-inside: avoid; margin: 1mm 0 3mm; }
.p .q { font-size: 15pt; }
.p .q small { font-size: 8pt; color: #666; }
.p .l { height: 10mm; border-bottom: 0.3mm solid #47a; }
section.key, section.part { break-before: page; page-break-before: always; }
section.part:first-of-type { break-before: auto; page-break-before: auto; }
.key .a { display: flex; border-bottom: 0.2mm solid #ddd; padding: 0.6mm 0;
          break-inside: avoid; page-break-inside: avoid; }
.key .a .n { width: 9mm; color: #777; font-size: 8pt; }
.key .a .t { flex: 1; font-size: 11pt; }
"""
_CSS = paper.page_css(_CSS)


def _s(text: str, font: str, rtl: bool) -> str:
    d = ' dir="rtl"' if rtl else ""
    return f'<bdi{d} style="font-family:{escape(font)}">{escape(text)}</bdi>'


def _row(n: int, prompt: str) -> str:
    return (
        f'<div class="d"><div class="n">{n}</div><div class="q">{prompt}</div>'
        '<div class="l"></div></div>'
    )


def sheet(sid: str, grade: int = PASSAGES_GRADE) -> str:
    """The graded drill sheet for one file, up to `grade`, with its answer key at the back.

    Part A (script to Latin letters) and part B (Latin letters back to the script) each
    start on a new page, grade by grade, so neither shows the other's answers on the
    same page; part C, the whole passages, comes with grade 4; the answer key follows on
    pages of its own.

    Raises:
        ValueError: If `grade` is not 1-4.
    """
    if grade not in GRADES:
        raise ValueError(f"--grade must be one of {', '.join(map(str, GRADES))}, not {grade}")
    doc = _doc(sid)
    std = STANDARDS[sid]
    font, rtl = doc["font"], doc["direction"] == "rtl"
    ds = [d for d in drills(sid) if d.grade <= grade]
    head = [
        f"<h1>{escape(doc['name'])}: transliteration both ways</h1>",
        f'<div class="sub">Standard: {escape(std.citation)}.'
        + (f" {escape(std.note)}" if std.note else "")
        + "</div>",
        '<div class="sub">Graded by the letters the study plan has introduced: grades '
        f"1-{plan.LETTER_WEEKS} are its letter groups, grade {PASSAGES_GRADE} adds the "
        f"supplement letters and the whole passages. This sheet: grades 1-{grade}. Write on "
        "the line, then check the answer key at the back.</div>",
    ]
    key: list[tuple[int, str]] = []
    n = 0
    part_a = ['<section class="part"><h2>A. Script to Latin letters</h2>']
    part_b = ['<section class="part"><h2>B. Latin letters back to the script</h2>']
    for g in range(1, grade + 1):
        here = [d for d in ds if d.grade == g]
        if here:
            part_a.append(f"<h3>Grade {g}</h3>")
        for d in here:
            n += 1
            part_a.append(_row(n, f"{_s(d.word, font, rtl)}<small>{escape(d.gloss)}</small>"))
            key.append((n, escape(d.latin)))
    for g in range(1, grade + 1):
        back = [d for d in ds if d.grade == g and d.reverse]
        if back:
            part_b.append(f"<h3>Grade {g}</h3>")
        for d in back:
            n += 1
            part_b.append(_row(n, f"{escape(d.latin)}<small>{escape(d.gloss)}</small>"))
            key.append((n, _s(d.word, font, rtl)))
    held = [d for d in ds if not d.reverse]
    if held:
        part_b.append(
            '<div class="sub">Not drilled back (the standard writes them alike, so the Latin '
            f"does not decide the letters): {escape(', '.join(d.latin for d in held))}</div>"
        )
    parts = [*head, *part_a, "</section>", *part_b, "</section>"]
    whole = passage_drills(sid) if grade == PASSAGES_GRADE else []
    if whole:
        parts.append(f'<section class="part"><h2>C. Whole passages (grade {PASSAGES_GRADE})</h2>')
        for line, latin, _ in whole:
            n += 1
            parts.append(
                f'<div class="p"><div class="q"><span class="n">{n}.</span> '
                f"{_s(line['text'], font, rtl)} <small>({escape(line['source'])})</small></div>"
                '<div class="l"></div><div class="l"></div></div>'
            )
            key.append((n, escape(latin)))
        parts.append("</section>")
        parts.append(
            '<section class="part passage-back"><h2>C2. Latin letters back to the script</h2>'
        )
        for line, latin, _ in whole:
            n += 1
            parts.append(
                f'<div class="p"><div class="q"><span class="n">{n}.</span> {escape(latin)} '
                f"<small>({escape(line['source'])}: {escape(line['gloss'])})</small></div>"
                '<div class="l"></div><div class="l"></div></div>'
            )
            key.append((n, _s(line["text"], font, rtl)))
        parts.append("</section>")
    skipped = skipped_words(sid)
    if skipped:
        parts.append(
            '<div class="sub">Not drilled (the standard, or the line\'s own transcription, '
            f"gives no value for them): {_s(' '.join(skipped), font, rtl)}</div>"
        )
    rows = "".join(
        f'<div class="a"><div class="n">{k}</div><div class="t">{v}</div></div>' for k, v in key
    )
    parts.append(
        f'<section class="key"><h1>Answer key</h1><div class="sub">{escape(std.citation)}'
        f"</div>{rows}</section>"
    )
    return (
        "<!doctype html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{escape(doc['name'])} transliteration drills</title>"
        f"<style>{_CSS}</style></head><body>{''.join(parts)}</body></html>\n"
    )
