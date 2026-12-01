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

Block ranges are those of the Unicode Character Database, Blocks.txt (Unicode 14.0,
the version of Python 3.11's `unicodedata`); none of them has changed since.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Iterator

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
    return [supp] if isinstance(supp, dict) else list(supp)


def letter_entries(doc: dict) -> Iterator[tuple[str, dict]]:
    """Every letter of a file, main table and supplements, with the table it is in."""
    for letter in doc.get("letters", []):
        yield "letters", letter
    for table in supplements(doc):
        for letter in table.get("letters", []):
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
    has_paths = any(letter.get("stroke_paths") for _, letter in letter_entries(doc))
    if has_paths and not doc.get("stroke_source"):
        errors.append(f"{file_id}: letters carry 'stroke_paths' but no 'stroke_source' is cited")
    if not str(doc.get("translit_system", "")).strip():
        errors.append(f"{file_id}: 'translit_system' is empty")
    if not doc.get("letters"):
        errors.append(f"{file_id}: 'letters' is empty")
    for i, letter in enumerate(doc.get("letters") or []):
        errors += _validate_letter(letter, f"{file_id} letters[{i}]")
    for t, table in enumerate(supplements(doc)):
        ctx = f"{file_id} supplement[{t}]"
        errors += _check_fields(
            table, {"title": str, "letters": list}, {"translit_system": str}, ctx
        )
        for i, letter in enumerate(table.get("letters", []) if isinstance(table, dict) else []):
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
    """Letter forms (upper or lower) given to more than one letter of the file."""
    owner: dict[str, str] = {}
    problems = []
    for table, letter in letter_entries(doc):
        forms = {letter.get("upper", ""), letter.get("lower", "")} - {""}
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
