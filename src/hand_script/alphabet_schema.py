"""The schema of the alphabet data files, and the data-quality checks run over them.

Every file in `data/` with a `letters` table is an alphabet data file. They all follow
the one schema documented in `docs/alphabet-data-schema.md`; `validate` enforces it.
The other checks here go beyond the shape of the data:

- `codepoint_problems`: every code point of every letter is assigned in Unicode and
  lies in one of the blocks `scripts.json` lists for the file's writing system.
- `duplicate_codepoints`: no letter form is given to two letters of one file.
- `passage_gaps`: every character of every copy line is in the file's inventory
  (its letters, forms, marks) or listed as punctuation.
- `word_problems`: every copy line's word-for-word gloss (`words`) has one entry per
  word of the line, and the entries spell out the line in order.
- `inventory_problems`: the letter count of the main table (and of all tables, where
  the standard counts the supplements too) equals the cited standard inventory in
  `data/inventory_standards.json`.
- `stroke_problems`: every letter of a file with a cited stroke order (`stroke_source`)
  has its `stroke_paths`; every letter of every file has a formation note.
- `name_sound_problems`: every letter, form, mark and punctuation entry has a real name
  (and a letter or form a sound), not a placeholder, and no table names two letters alike.
- `punctuation_problems`: every punctuation character a file lists or its copy lines use
  is described in the file's entry of `writing_conventions.json`.
- `numeral_problems`: the signs of every numeral system in `writing_conventions.json`
  cover exactly the values of its cited standard.

Block ranges are those of the Unicode Character Database, Blocks.txt (Unicode 14.0,
the version of Python 3.11's `unicodedata`); none of them has changed since.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Iterator
from functools import cache
from importlib import resources

from hand_script import strokes
from hand_script.scripts import load_script_catalog
from hand_script.study_resources import load_study_resources

DIRECTIONS = ("ltr", "rtl")
WORD_DIVISIONS = ("space", "none")

TOP_REQUIRED = {
    "id": str,
    "name": str,
    "direction": str,
    "order": int,
    "font": str,
    "reason": str,
    "translit_system": str,
    "word_division": str,
    "letters": list,
    "copy_lines": list,
}
TOP_OPTIONAL = {
    "notes": dict,
    "supplement": (dict, list),
    "forms": dict,
    "punctuation": list,
    "marks": list,
    "descent": dict,
    "blocks": list,
    "frequency_source": str,
    "unihan_version": str,
    "stroke_source": str,
}

LETTER_REQUIRED = {"upper": str, "lower": str, "name": str, "sound": str, "practice": list}
# A letter's transliteration is `translit`, or `reading` (the pinyin of a Hanzi entry);
# its formation note is `formation`, or `stroke_order` (the stroke order of a Hanzi entry).
TRANSLIT_KEYS = ("translit", "reading")
FORMATION_KEYS = ("formation", "stroke_order")
LETTER_OPTIONAL = {
    "translit": str,
    "formation": str,
    "reading": str,
    "stroke_order": str,
    "gloss": str,
    "meaning": str,
    "unicode": str,
    "number": int,
    "strokes": int,
    "standard_strokes": int,
    "rank": int,
    "aett": int,
    "aicme": str,
    "consonant": str,
    "from_demotic": bool,
    "joins_left": bool,
    "variants": list,
    "orders": list,
    "labels": list,
    "parts": list,
    "radical": dict,
    "descent": dict,
    "stroke_paths": list,
}

COPY_REQUIRED = {"source": str, "text": str, "translit": str, "gloss": str, "words": list}
COPY_OPTIONAL = {"edition": str, "translit_note": str}

# Unicode 14.0 Blocks.txt, for the blocks named in scripts.json.
BLOCKS: dict[str, tuple[int, int]] = {
    "Basic Latin": (0x0000, 0x007F),
    "Latin-1 Supplement": (0x0080, 0x00FF),
    "Latin Extended-A": (0x0100, 0x017F),
    "Latin Extended-B": (0x0180, 0x024F),
    "Latin Extended-D": (0xA720, 0xA7FF),
    "Phonetic Extensions": (0x1D00, 0x1D7F),
    "Greek and Coptic": (0x0370, 0x03FF),
    "Greek Extended": (0x1F00, 0x1FFF),
    "Cyrillic": (0x0400, 0x04FF),
    "Cyrillic Extended-B": (0xA640, 0xA69F),
    "Hebrew": (0x0590, 0x05FF),
    "Arabic": (0x0600, 0x06FF),
    "Arabic Supplement": (0x0750, 0x077F),
    "Hangul Jamo": (0x1100, 0x11FF),
    "Hangul Compatibility Jamo": (0x3130, 0x318F),
    "Hangul Syllables": (0xAC00, 0xD7AF),
    "Devanagari": (0x0900, 0x097F),
    "Hiragana": (0x3040, 0x309F),
    "Katakana": (0x30A0, 0x30FF),
    "CJK Unified Ideographs": (0x4E00, 0x9FFF),
    "Kangxi Radicals": (0x2F00, 0x2FDF),
    "Georgian": (0x10A0, 0x10FF),
    "Armenian": (0x0530, 0x058F),
    "Ethiopic": (0x1200, 0x137F),
    "Cherokee": (0x13A0, 0x13FF),
    "Tifinagh": (0x2D30, 0x2D7F),
    "Bengali": (0x0980, 0x09FF),
    "Tamil": (0x0B80, 0x0BFF),
    "Thai": (0x0E00, 0x0E7F),
    "Tibetan": (0x0F00, 0x0FFF),
    "Phoenician": (0x10900, 0x1091F),
    "Runic": (0x16A0, 0x16FF),
    "Ogham": (0x1680, 0x169F),
    "Coptic": (0x2C80, 0x2CFF),
    "Syriac": (0x0700, 0x074F),
}


def _check_fields(obj: object, required: dict, optional: dict, ctx: str) -> list[str]:
    if not isinstance(obj, dict):
        return [f"{ctx}: must be an object"]
    errors = []
    for key, typ in required.items():
        if key not in obj:
            errors.append(f"{ctx}: missing '{key}'")
        elif not isinstance(obj[key], typ) or (isinstance(obj[key], bool) and typ is int):
            errors.append(f"{ctx}: '{key}' has the wrong type")
    for key, value in obj.items():
        if key in required:
            continue
        if key not in optional:
            errors.append(f"{ctx}: unknown key '{key}'")
        elif not isinstance(value, optional[key]):
            errors.append(f"{ctx}: '{key}' has the wrong type")
    return errors


def supplements(doc: dict) -> list[dict]:
    """The supplement tables of a file (the key holds one table or a list of them)."""
    supp = doc.get("supplement")
    if not supp:
        return []
    if isinstance(supp, dict):
        return [supp]
    return supp if isinstance(supp, list) else []


def letter_entries(doc: dict) -> Iterator[tuple[str, dict]]:
    """Every letter of a file, main table and supplements, with the table it is in."""
    letters = doc.get("letters")
    for letter in letters if isinstance(letters, list) else []:
        yield "letters", letter
    for table in supplements(doc):
        if not isinstance(table, dict):
            continue
        letters = table.get("letters")
        for letter in letters if isinstance(letters, list) else []:
            yield f"supplement '{table.get('title', '')}'", letter


def _first(letter: dict, keys: tuple[str, ...]) -> str:
    for key in keys:
        value = letter.get(key)
        if isinstance(value, str) and value.strip():
            return value
    return ""


def translit_of(letter: dict) -> str:
    """The letter's transliteration (`translit`, else `reading`), or '' if it has none."""
    return _first(letter, TRANSLIT_KEYS)


def formation_of(letter: dict) -> str:
    """The letter's formation note (`formation`, else `stroke_order`), or '' if none."""
    return _first(letter, FORMATION_KEYS)


def _validate_letter(letter: object, ctx: str) -> list[str]:
    errors = _check_fields(letter, LETTER_REQUIRED, LETTER_OPTIONAL, ctx)
    if not isinstance(letter, dict):
        return errors
    if not letter.get("lower"):
        errors.append(f"{ctx}: 'lower' is empty")
    if not str(letter.get("name", "")).strip():
        errors.append(f"{ctx}: 'name' is empty")
    if not str(letter.get("sound", "")).strip():
        errors.append(f"{ctx}: 'sound' is empty")
    if not translit_of(letter):
        errors.append(f"{ctx}: no transliteration ('translit' or 'reading')")
    if not formation_of(letter):
        errors.append(f"{ctx}: no formation note ('formation' or 'stroke_order')")
    practice = letter.get("practice")
    if not practice or not all(isinstance(p, str) and p for p in practice or []):
        errors.append(f"{ctx}: 'practice' must be a non-empty list of strings")
    for i, path in enumerate(letter.get("stroke_paths") or []):
        try:
            strokes.parse(path)
        except (strokes.StrokeError, TypeError) as e:
            errors.append(f"{ctx}: stroke_paths[{i}]: {e}")
    lower = letter.get("lower", "")
    if "unicode" in letter and len(lower) == 1 and unicodedata.name(lower, "") != letter["unicode"]:
        errors.append(f"{ctx}: 'unicode' does not name {letter['lower']!r}")
    return errors


def _validate_chars(items: object, ctx: str) -> list[str]:
    if not isinstance(items, list):
        return [f"{ctx}: must be a list"]
    errors = []
    for i, item in enumerate(items):
        c = f"{ctx}[{i}]"
        errors += _check_fields(item, {"char": str, "name": str}, {}, c)
        if isinstance(item, dict) and len(item.get("char", "")) != 1:
            errors.append(f"{c}: 'char' must be one code point")
    return errors


def validate(doc: object, file_id: str) -> list[str]:
    """Every way `doc` departs from the alphabet data schema ([] if it conforms)."""
    errors = _check_fields(doc, TOP_REQUIRED, TOP_OPTIONAL, file_id)
    if not isinstance(doc, dict):
        return errors
    if doc.get("id") != file_id:
        errors.append(f"{file_id}: 'id' must equal the file name ({file_id})")
    if doc.get("direction") not in DIRECTIONS:
        errors.append(f"{file_id}: 'direction' must be one of {DIRECTIONS}")
    if doc.get("word_division") not in WORD_DIVISIONS:
        errors.append(f"{file_id}: 'word_division' must be one of {WORD_DIVISIONS}")
<<<<<<< HEAD
    # Do not traverse the letter tables until their container and entry types have
    # been checked.  Validation must report malformed input, not crash while trying
    # to perform the later cross-field stroke-source check.
    main_letters = doc.get("letters")
    safe_letters = (
        [letter for letter in main_letters if isinstance(letter, dict)]
        if isinstance(main_letters, list)
        else []
    )
    for table in supplements(doc):
        if isinstance(table, dict) and isinstance(table.get("letters"), list):
            safe_letters.extend(letter for letter in table["letters"] if isinstance(letter, dict))
    has_paths = any(letter.get("stroke_paths") for letter in safe_letters)
||||||| 209f380
    has_paths = any(letter.get("stroke_paths") for _, letter in letter_entries(doc))
=======
    has_paths = any(
        letter.get("stroke_paths") for _, letter in letter_entries(doc) if isinstance(letter, dict)
    )
>>>>>>> origin/main
    if has_paths and not doc.get("stroke_source"):
        errors.append(f"{file_id}: letters carry 'stroke_paths' but no 'stroke_source' is cited")
    if not str(doc.get("translit_system", "")).strip():
        errors.append(f"{file_id}: 'translit_system' is empty")
    if not doc.get("letters"):
        errors.append(f"{file_id}: 'letters' is empty")
    letters = doc.get("letters")
    for i, letter in enumerate(letters if isinstance(letters, list) else []):
        errors += _validate_letter(letter, f"{file_id} letters[{i}]")
    for t, table in enumerate(supplements(doc)):
        ctx = f"{file_id} supplement[{t}]"
        errors += _check_fields(
            table, {"title": str, "letters": list}, {"translit_system": str}, ctx
        )
        table_letters = table.get("letters") if isinstance(table, dict) else None
        for i, letter in enumerate(table_letters if isinstance(table_letters, list) else []):
            errors += _validate_letter(letter, f"{ctx} letters[{i}]")
    notes = doc.get("notes")
    if notes is not None:
        errors += _check_fields(notes, {"title": str, "items": list}, {}, f"{file_id} notes")
    forms = doc.get("forms")
    if forms is not None:
        ctx = f"{file_id} forms"
        errors += _check_fields(forms, {"title": str, "edition": str, "sections": list}, {}, ctx)
        for s, sec in enumerate(forms.get("sections", []) if isinstance(forms, dict) else []):
            sctx = f"{ctx} sections[{s}]"
            errors += _check_fields(sec, {"title": str, "items": list}, {"note": str}, sctx)
            for i, item in enumerate(sec.get("items", []) if isinstance(sec, dict) else []):
                errors += _check_fields(
                    item, {"form": str, "name": str, "sound": str}, {}, f"{sctx} items[{i}]"
                )
    for key in ("punctuation", "marks"):
        if key in doc:
            errors += _validate_chars(doc[key], f"{file_id} {key}")
    if not doc.get("copy_lines"):
        errors.append(f"{file_id}: 'copy_lines' is empty")
    for i, line in enumerate(doc.get("copy_lines") or []):
        ctx = f"{file_id} copy_lines[{i}]"
        errors += _check_fields(line, COPY_REQUIRED, COPY_OPTIONAL, ctx)
        for j, word in enumerate(line.get("words", []) if isinstance(line, dict) else []):
            errors += _check_fields(word, {"w": str, "g": str}, {}, f"{ctx} words[{j}]")
    return errors


def letter_chars(letter: dict) -> list[str]:
    """The code points of a letter's forms: upper, lower, and Ethiopic vowel orders."""
    chars = list(letter.get("upper", "")) + list(letter.get("lower", ""))
    for order in letter.get("orders", []):
        chars += list(order)
    return chars


def blocks_for(file_id: str) -> tuple[str, ...]:
    """The Unicode blocks of a file's writing system, from scripts.json."""
    catalog_id = load_study_resources().aliases.get(file_id, file_id)
    return load_script_catalog().get_script(catalog_id).unicode_blocks


def codepoint_problems(doc: dict) -> list[str]:
    """Letter code points that are unassigned or outside the writing system's blocks."""
    names = blocks_for(doc["id"])
    unknown = [n for n in names if n not in BLOCKS]
    if unknown:
        return [f"{doc['id']}: no range recorded for block(s) {unknown}"]
    ranges = [BLOCKS[n] for n in names]
    problems = []
    for table, letter in letter_entries(doc):
        for ch in letter_chars(letter):
            cp = ord(ch)
            label = f"{doc['id']} {table} {letter.get('name')!r}: U+{cp:04X}"
            if unicodedata.category(ch) == "Cn":
                problems.append(f"{label} is not assigned in Unicode")
            elif not any(lo <= cp <= hi for lo, hi in ranges):
                problems.append(f"{label} is outside the blocks {list(names)}")
    return problems


def duplicate_codepoints(doc: dict) -> list[str]:
    """Letter forms given to more than one letter of the file.

    A letter's forms are its `upper`, its `lower` and its Ethiopic vowel `orders`,
    compared in Unicode NFC, so a precomposed letter and the same letter spelt as a base
    and a combining mark count as one form.
    """
    owner: dict[str, str] = {}
    problems = []
    for table, letter in letter_entries(doc):
        raw = [letter.get("upper", ""), letter.get("lower", ""), *letter.get("orders", [])]
        forms = {unicodedata.normalize("NFC", f) for f in raw} - {""}
        for form in sorted(forms):
            who = f"{table} {letter.get('name')!r}"
            if form in owner:
                problems.append(f"{doc['id']}: {form!r} is both {owner[form]} and {who}")
            else:
                owner[form] = who
    return problems


def _jamo_key(ch: str) -> str | None:
    """A Hangul jamo's identity regardless of position or compatibility encoding."""
    norm = unicodedata.normalize("NFKC", ch)
    if len(norm) != 1:
        return None
    name = unicodedata.name(norm, "")
    for prefix in ("HANGUL CHOSEONG ", "HANGUL JUNGSEONG ", "HANGUL JONGSEONG "):
        if name.startswith(prefix):
            return name[len(prefix) :]
    return None


def inventory(doc: dict) -> set[str]:
    """Every character the file teaches: letters, practice items, forms and marks."""
    chars: set[str] = set()
    for _, letter in letter_entries(doc):
        chars.update(letter_chars(letter))
        for item in letter.get("practice", []):
            chars.update(item)
    for sec in (doc.get("forms") or {}).get("sections", []):
        for item in sec["items"]:
            chars.update(item["form"])
    chars.update(m["char"] for m in doc.get("marks", []))
    return chars


def punctuation(doc: dict) -> set[str]:
    """The characters a file lists as punctuation (whitespace is always allowed)."""
    return {p["char"] for p in doc.get("punctuation", [])}


def passage_gaps(doc: dict) -> list[tuple[str, str]]:
    """(copy-line source, character) for every copy-line character not accounted for.

    A character is accounted for if it is whitespace, listed punctuation, in the
    inventory, or decomposes (NFD) entirely into such characters; a Hangul jamo also
    matches its compatibility letter in the inventory (ᄀ, ᆨ and ㄱ are one letter).
    """
    inv = inventory(doc)
    allowed = inv | punctuation(doc)
    jamo = {k for k in (_jamo_key(c) for c in inv) if k}

    def ok(ch: str) -> bool:
        if ch.isspace() or ch in allowed:
            return True
        key = _jamo_key(ch)
        if key is not None:
            return key in jamo
        parts = unicodedata.normalize("NFD", ch)
        return parts != ch and all(ok(p) for p in parts)

    gaps = []
    for line in doc.get("copy_lines", []):
        for ch in dict.fromkeys(line["text"]):
            if not ok(ch):
                gaps.append((line["source"], ch))
    return gaps


def _strip(text: str) -> str:
    """Text without whitespace, punctuation or format characters (for word alignment)."""
    return "".join(
        c for c in text if not c.isspace() and unicodedata.category(c)[0] not in "PZ" and c != "‌"
    )


def word_problems(doc: dict) -> list[str]:
    """Copy lines whose word-for-word gloss does not match the line word for word.

    The `words` entries, joined, must spell the line (ignoring spaces and punctuation).
    In a file whose `word_division` is `space`, there must also be exactly one entry per
    space-separated word of the line.
    """
    problems = []
    for line in doc.get("copy_lines", []):
        label = f"{doc['id']} {line['source']!r}"
        words = line.get("words") or []
        joined = "".join(_strip(w["w"]) for w in words)
        if joined != _strip(line["text"]):
            problems.append(f"{label}: the words do not spell the line")
        if doc.get("word_division") == "space":
            tokens = [t for t in line["text"].split() if _strip(t)]
            if len(tokens) != len(words):
                problems.append(f"{label}: {len(words)} glossed words for {len(tokens)} words")
            else:
                for token, word in zip(tokens, words, strict=True):
                    if _strip(token) != _strip(word["w"]):
                        problems.append(f"{label}: word {word['w']!r} is not {token!r}")
    return problems


# --- the cited standards: letter counts and numeral values ----------------------

STANDARDS_SCHEMA = "hand-script.inventory-standards/1"
PLACEHOLDERS = frozenset({"?", "-", "—", "–", "tbd", "todo", "unknown", "n/a", "none", "xxx"})


@cache
def load_standards() -> dict:
    """`data/inventory_standards.json`: the cited inventory of every file and numeral system."""
    text = resources.files("hand_script.data").joinpath("inventory_standards.json")
    doc = json.loads(text.read_text(encoding="utf-8"))
    if doc.get("schema") != STANDARDS_SCHEMA:
        raise ValueError(f"inventory_standards.json: schema must be '{STANDARDS_SCHEMA}'")
    return doc


def inventory_problems(doc: dict, standards: dict | None = None) -> list[str]:
    """Where a file's letter count departs from its cited standard inventory.

    The standard gives `letters`, the count of the main table, and may give `total`, the
    count of all tables when the standard counts the supplement letters too, and
    `forms_of`, main-table letters the standard counts as a form of another letter.
    """
    std = (standards or load_standards()["alphabets"]).get(doc["id"])
    if std is None:
        return [f"{doc['id']}: no standard inventory in inventory_standards.json"]
    problems = []
    for key in ("standard", "source"):
        if not str(std.get(key, "")).strip():
            problems.append(f"{doc['id']}: the standard inventory has no '{key}'")
    main = [letter.get("lower") for letter in doc.get("letters", [])]
    forms_of = std.get("forms_of", {})
    for form, base in sorted(forms_of.items()):
        if form not in main or base not in main:
            problems.append(f"{doc['id']}: forms_of {form!r} -> {base!r} is not in the main table")
    counted = len(main) - len(forms_of)
    if counted != std["letters"]:
        problems.append(
            f"{doc['id']}: {counted} letters in the main table, the standard has {std['letters']}"
        )
    if "total" in std:
        total = sum(1 for _ in letter_entries(doc)) - len(forms_of)
        if total != std["total"]:
            problems.append(
                f"{doc['id']}: {total} letters in all tables, the standard has {std['total']}"
            )
    return problems


def stroke_problems(doc: dict) -> list[str]:
    """Letters without stroke data.

    Every letter needs a formation note (how it is formed, stroke by stroke where the
    script has a stroke order). A file that cites a standard stroke order
    (`stroke_source`) or draws any letter must draw every letter (`stroke_paths`).
    """
    problems = []
    entries = list(letter_entries(doc))
    drawn = bool(doc.get("stroke_source")) or any(x.get("stroke_paths") for _, x in entries)
    for table, letter in entries:
        label = f"{doc['id']} {table} {letter.get('lower')!r}"
        if not formation_of(letter).strip():
            problems.append(f"{label}: no formation note")
        if drawn and not letter.get("stroke_paths"):
            problems.append(f"{label}: no stroke_paths although the file cites a stroke order")
    return problems


def _placeholder(value: object) -> bool:
    return not isinstance(value, str) or value.strip().lower() in PLACEHOLDERS | {""}


def name_sound_problems(doc: dict) -> list[str]:
    """Names and sounds that are missing, placeholders, or repeated within a table."""
    problems = []
    tables = [("letters", doc.get("letters", []))]
    tables += [
        (f"supplement '{t.get('title', '')}'", t.get("letters", [])) for t in supplements(doc)
    ]
    for table, letters in tables:
        seen: dict[str, str] = {}
        for letter in letters:
            label = f"{doc['id']} {table} {letter.get('lower')!r}"
            for key in ("name", "sound"):
                if _placeholder(letter.get(key)):
                    problems.append(f"{label}: no real {key}")
            name = str(letter.get("name", "")).strip()
            if name in seen:
                problems.append(f"{label}: name {name!r} is also {seen[name]!r}")
            seen.setdefault(name, letter.get("lower", ""))
    for sec in (doc.get("forms") or {}).get("sections", []):
        for item in sec.get("items", []):
            for key in ("name", "sound"):
                if _placeholder(item.get(key)):
                    problems.append(f"{doc['id']} forms {item.get('form')!r}: no real {key}")
    for kind in ("marks", "punctuation"):
        for item in doc.get(kind, []):
            if _placeholder(item.get("name")):
                problems.append(f"{doc['id']} {kind} {item.get('char')!r}: no real name")
    return problems


def punctuation_problems(doc: dict, conventions_entry: dict | None) -> list[str]:
    """Punctuation the file lists or its copy lines use that its conventions entry omits.

    A copy-line character counts as punctuation if it is not in the file's inventory and
    is listed punctuation or a Unicode punctuation, separator or format character other
    than the ordinary space.
    """
    if conventions_entry is None:
        return [f"{doc['id']}: no entry in writing_conventions.json"]
    described = {c for m in conventions_entry["punctuation"]["marks"] for c in m["mark"]}
    listed = punctuation(doc)
    inv = inventory(doc)
    used = set(listed)
    for line in doc.get("copy_lines", []):
        for ch in line["text"]:
            if ch == " " or ch in inv:
                continue
            if ch in listed or unicodedata.category(ch)[0] in "PZC":
                used.add(ch)
    where = f"writing_conventions.json ({conventions_entry['id']})"
    problems = []
    for ch in sorted(used - described):
        name = unicodedata.name(ch, f"U+{ord(ch):04X}")
        problems.append(f"{doc['id']}: {ch!r} ({name}) is not described in {where}")
    return problems


def standard_values(spec: str) -> set[int]:
    """The values of a spec such as '1-9, 10-90, 100-400' or '1, 5, 10'.

    A range `a-b` steps by the place value of `a` (1-9 by ones, 10-90 by tens, 1-19 by
    ones), so a ciphered system's units, tens and hundreds are written as three ranges.
    """
    values: set[int] = set()
    for part in (p.strip() for p in spec.split(",")):
        m = re.fullmatch(r"(\d+)(?:-(\d+))?", part)
        if not m:
            raise ValueError(f"bad value spec {part!r} in {spec!r}")
        lo = int(m.group(1))
        hi = int(m.group(2) or lo)
        step = 10 ** (len(str(lo)) - 1) if lo else 1
        if hi < lo or (hi - lo) % step:
            raise ValueError(f"bad range {part!r} in {spec!r}")
        values.update(range(lo, hi + 1, step))
    return values


def numeral_problems(conventions: dict, standards: dict | None = None) -> list[str]:
    """Numeral systems whose signs do not cover exactly the values of their standard."""
    std = standards if standards is not None else load_standards()["numerals"]
    problems = []
    for entry in conventions["systems"]:
        sid = entry["id"]
        if sid not in std:
            problems.append(f"{sid}: no numeral standard in inventory_standards.json")
            continue
        expected = {s["system"]: s for s in std[sid]}
        actual = {ns["system"]: ns for ns in entry["numerals"]}
        for name in sorted(set(expected) ^ set(actual)):
            where = "the standards" if name in actual else "writing_conventions.json"
            problems.append(f"{sid}: numeral system {name!r} is missing from {where}")
        for name in sorted(set(expected) & set(actual)):
            if not str(expected[name].get("source", "")).strip():
                problems.append(f"{sid} {name!r}: the standard cites no source")
            want = standard_values(expected[name]["values"])
            have = {s["value"] for s in actual[name]["signs"]}
            for v in sorted(want - have):
                problems.append(f"{sid} {name!r}: no sign for {v}")
            for v in sorted(have - want):
                problems.append(f"{sid} {name!r}: sign for {v} is outside the standard")
    for sid in sorted(set(std) - {e["id"] for e in conventions["systems"]}):
        problems.append(f"{sid}: numeral standard for a system with no conventions entry")
    return problems
