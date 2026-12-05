"""How letters join, for the scripts that are written joined.

`data/joining.json` (`hand-script.joining/1`) has one entry per alphabet data file
whose script is written joined. Each entry names its joining `model`:

- ``positional`` (Arabic, Persian, Syriac): every letter's joining class, ``dual``
  (joins on both sides), ``right`` (joins only the letter before it) or ``none``.
  The isolated, initial, medial and final forms are generated from the class, with
  the tatweel (ـ) marking the joined side.
- ``headline`` (Devanagari): how each consonant joins the next in a conjunct
  (``stem``: drops its stem for a half form; ``hook``: क and फ shorten their curl;
  ``none``: no stem, so stacked or written with the virama; ``ra``: reph and rakar),
  and the letters whose headline is broken.
- ``cursive`` (the Latin, Italian and Cyrillic cursive hands): each lowercase letter's entry,
  exit, pen lift (dots and bars added after the word) and cursive shape, where known.
- ``separate`` (the insular minuscule of Old English): a set hand whose letters are
  written apart. Each letter lists the ligatures it enters (`joins_in`), the only places
  where the cited source records it written together with a neighbour.

Every entry also lists the common ligatures and word-length copy drills, each word
taken from one of the file's own copy lines. `audit` checks all of it: coverage of
the alphabet file, the joining classes against the Unicode Arabic presentation forms
and the Syriac letter table, the Latin entries against the modern cursive hand in
`hands.json`, the ligatures' Unicode names, and that every drill word occurs in its
cited passage. `joining_sheet` renders the printable `<id>-joining.html` sheet.
"""

from __future__ import annotations

import itertools
import json
import unicodedata
from functools import cache
from html import escape
from importlib import resources

EXPECTED_SCHEMA = "hand-script.joining/1"
MODELS = frozenset({"positional", "headline", "cursive", "separate"})
JOINS = frozenset({"dual", "right", "none"})
HALF_KINDS = frozenset({"stem", "hook", "none", "ra"})
ENTRIES = frozenset({"upstroke", "overcurve", "oval", "hook"})
EXITS = frozenset({"baseline", "waistline"})
# The alphabet data files that must have an entry: the scripts written joined, and Old
# English, whose insular hand is written apart but joins in its ligatures.
REQUIRED = (
    *("arabic", "persian", "syriac", "devanagari", "latin", "italian", "cyrillic"),
    "old-english",
)

TATWEEL = "ـ"
ZWJ = "‍"
ZWNJ = "‌"
VIRAMA = "्"
NUKTA = "\u093c"
ALIFS = frozenset("اأإآ")

JOIN_LABEL = {
    "dual": "joins on both sides",
    "right": "joins only the letter before it",
    "none": "joins on neither side",
}
HALF_LABEL = {
    "stem": "drops its stem: half form",
    "hook": "shortens its curl: half form",
    "none": "no stem: stacked or with virama",
    "ra": "reph above, rakar below",
}
ENTRY_LABEL = {
    "upstroke": "enters on an upstroke",
    "overcurve": "enters on an overcurve",
    "oval": "starts its oval at the waistline",
    "hook": "starts with a hook from the baseline",
}
EXIT_LABEL = {"baseline": "leaves from the baseline", "waistline": "leaves from the waistline"}


class JoiningError(ValueError):
    """Raised when `joining.json` is malformed."""


def _require(cond: bool, msg: str) -> None:
    if not cond:
        raise JoiningError(msg)


def _str(d: dict, key: str, ctx: str) -> str:
    v = d.get(key)
    if not (isinstance(v, str) and v.strip()):
        raise JoiningError(f"{ctx}: missing or empty string '{key}'")
    return v


def _strs(d: dict, key: str, ctx: str, *, empty_ok: bool = False) -> list[str]:
    v = d.get(key)
    if not (isinstance(v, list) and (empty_ok or v)):
        raise JoiningError(f"{ctx}: '{key}' must be a non-empty list")
    for i, s in enumerate(v):
        _require(isinstance(s, str) and bool(s.strip()), f"{ctx}.{key}[{i}]: empty string")
    return v


def _member(value: object, allowed: frozenset[str]) -> bool:
    return isinstance(value, str) and value in allowed


def _validate_letter(model: str, letter: dict, ctx: str) -> None:
    _str(letter, "letter", ctx)
    if model == "positional":
        _require(
            _member(letter.get("joins"), JOINS), f"{ctx}: joins must be one of {sorted(JOINS)}"
        )
    elif model == "headline":
        _require(
            _member(letter.get("half"), HALF_KINDS),
            f"{ctx}: half must be one of {sorted(HALF_KINDS)}",
        )
    elif model == "separate":
        _strs(letter, "joins_in", ctx, empty_ok=True)
    else:
        if "entry" in letter:
            _require(
                _member(letter["entry"], ENTRIES), f"{ctx}: entry must be one of {sorted(ENTRIES)}"
            )
        if "exit" in letter:
            _require(_member(letter["exit"], EXITS), f"{ctx}: exit must be one of {sorted(EXITS)}")
        for key in ("lift", "shape"):
            if key in letter:
                _str(letter, key, ctx)


def validate(data: dict) -> dict:
    """Check the shape of a `joining.json` document and return it.

    Raises:
        JoiningError: On a wrong schema, an unknown model or class, a duplicate
            script or letter, or a missing field.
    """
    _require(data.get("schema") == EXPECTED_SCHEMA, f"schema must be {EXPECTED_SCHEMA}")
    _str(data, "scope", "joining")
    entries = data.get("scripts")
    if not (isinstance(entries, list) and entries):
        raise JoiningError("joining: 'scripts' must be a list")
    seen: set[str] = set()
    for i, entry in enumerate(entries):
        ctx = f"scripts[{i}]"
        sid = _str(entry, "script", ctx)
        _require(sid not in seen, f"{ctx}: duplicate script '{sid}'")
        seen.add(sid)
        ctx = sid
        model = entry.get("model")
        _require(model in MODELS, f"{ctx}: model must be one of {sorted(MODELS)}")
        _str(entry, "hand", ctx)
        _strs(entry, "sources", ctx)
        _strs(entry, "notes", ctx)
        letters = entry.get("letters")
        _require(isinstance(letters, list) and bool(letters), f"{ctx}: 'letters' must be a list")
        chars: set[str] = set()
        for j, letter in enumerate(letters):
            _validate_letter(model, letter, f"{ctx}.letters[{j}]")
            _require(letter["letter"] not in chars, f"{ctx}: duplicate letter {letter['letter']}")
            chars.add(letter["letter"])
        for j, b in enumerate(entry.get("headline_breaks", [])):
            for key in ("letter", "contrast", "note"):
                _str(b, key, f"{ctx}.headline_breaks[{j}]")
        ligs = entry.get("ligatures")
        _require(isinstance(ligs, list), f"{ctx}: 'ligatures' must be a list")
        for j, lig in enumerate(ligs):
            lctx = f"{ctx}.ligatures[{j}]"
            for key in ("form", "name", "note"):
                _str(lig, key, lctx)
            _strs(lig, "parts", lctx)
            if "unicode" in lig:
                _str(lig, "unicode", lctx)
        if model == "separate":
            forms = {lig["form"] for lig in ligs}
            for letter in letters:
                for form in letter["joins_in"]:
                    _require(
                        form in forms,
                        f"{ctx}: {letter['letter']} joins in {form}, which is not a ligature",
                    )
                    lig = next(x for x in ligs if x["form"] == form)
                    _require(
                        letter["letter"] in lig["parts"],
                        f"{ctx}: {letter['letter']} is not a part of the ligature {form}",
                    )
        drills = entry.get("drills")
        _require(isinstance(drills, list) and bool(drills), f"{ctx}: 'drills' must be a list")
        for j, d in enumerate(drills):
            _str(d, "word", f"{ctx}.drills[{j}]")
            _str(d, "source", f"{ctx}.drills[{j}]")
    return data


@cache
def load() -> dict:
    """The validated `joining.json` document (cached)."""
    text = resources.files("hand_script.data").joinpath("joining.json").read_text("utf-8")
    return validate(json.loads(text))


def covered() -> list[str]:
    """Ids of the alphabet data files that have joining data, in file order."""
    return [e["script"] for e in load()["scripts"]]


def for_script(script_id: str) -> dict | None:
    """The joining entry for an alphabet data file, or None if it is not written joined."""
    for entry in load()["scripts"]:
        if entry["script"] == script_id:
            return entry
    return None


def _letter_table(entry: dict) -> dict[str, dict]:
    return {letter["letter"]: letter for letter in entry["letters"]}


# --- positional scripts (Arabic, Persian, Syriac) -------------------------------------


def connected_forms(letter: str, joins: str) -> list[tuple[str, str]]:
    """`(position, form)` pairs for a letter of the given joining class.

    A dual-joining letter has isolated, initial, medial and final forms; a
    right-joining letter has only isolated and final; a non-joining one only isolated.
    The tatweel (ـ) stands on each joined side.
    """
    forms = [("isolated", letter)]
    if joins == "dual":
        forms += [
            ("initial", letter + TATWEEL),
            ("medial", TATWEEL + letter + TATWEEL),
        ]
    if joins in ("dual", "right"):
        forms.append(("final", TATWEEL + letter))
    return forms


def _clusters(word: str) -> list[str]:
    """Base characters of `word` with their combining marks attached; ZWNJ kept apart."""
    out: list[str] = []
    for ch in word:
        if out and unicodedata.category(ch) == "Mn" and out[-1] != ZWNJ:
            out[-1] += ch
        else:
            out.append(ch)
    return out


def pieces(word: str, entry: dict) -> list[list[tuple[str, str]]]:
    """Split a word into its joined pieces, each a list of `(letter, position)`.

    A letter joins the next one when it joins on both sides and the next one joins
    on its right; a right-joining or non-joining letter, or a zero width
    non-joiner, ends the piece. Combining marks travel with their letter.

    Raises:
        KeyError: If the word has a letter the entry gives no joining class for.
    """
    table = _letter_table(entry)
    result: list[list[tuple[str, str]]] = []
    run: list[str] = []
    clusters = _clusters(word)
    for i, cl in enumerate(clusters):
        if cl == ZWNJ:
            if run:
                result.append(_positions(run))
                run = []
            continue
        joins = table[cl[0]]["joins"]
        run.append(cl)
        nxt = clusters[i + 1] if i + 1 < len(clusters) else None
        nxt_joins = table[nxt[0]]["joins"] if nxt and nxt != ZWNJ else "none"
        if not (joins == "dual" and nxt_joins in ("dual", "right")):
            result.append(_positions(run))
            run = []
    if run:
        result.append(_positions(run))
    return result


def _positions(run: list[str]) -> list[tuple[str, str]]:
    if len(run) == 1:
        return [(run[0], "isolated")]
    last = len(run) - 1
    names = ["initial", *["medial"] * (last - 1), "final"]
    return list(zip(run, names, strict=True))


def _shown(cl: str, position: str) -> str:
    before = TATWEEL if position in ("medial", "final") else ""
    after = TATWEEL if position in ("initial", "medial") else ""
    return before + cl + after


def positional_notes(word: str, entry: dict) -> list[str]:
    """What to notice in a word: its pieces, each letter's form, and its ligatures."""
    ps = pieces(word, entry)
    n = len(ps)
    notes = [
        f"{n} piece{'s' if n != 1 else ''}: " + " · ".join("".join(c for c, _ in p) for p in ps),
        "forms: " + " | ".join(" ".join(_shown(c, pos) for c, pos in p) for p in ps),
    ]
    bases = ["".join(c[0] for c, _ in p) for p in ps]
    if bases == ["ا", "لله"] and ZWNJ not in word:
        notes.append("written as the ligature الله")
    elif any(a == "ل" and b in ALIFS for base in bases for a, b in itertools.pairwise(base)):
        notes.append("lām-alif written as the ligature لا")
    if ZWNJ in word:
        notes.append("a zero width non-joiner keeps the prefix apart from the verb")
    return notes


# --- headline script (Devanagari) -----------------------------------------------------


def _is_consonant(ch: str) -> bool:
    """A Devanagari consonant letter (क to ह, and the nukta letters क़ to य़)."""
    return "\u0915" <= ch <= "\u0939" or "\u0958" <= ch <= "\u095f"


def half_form(letter: str, kind: str) -> str:
    """How a consonant is written before another: the half form, reph, or the virama."""
    if kind in ("stem", "hook"):
        return letter + VIRAMA + ZWJ
    return letter + VIRAMA


def conjuncts(word: str, entry: dict) -> list[tuple[str, str]]:
    """Every consonant pair joined by the virama in a word, as `(cluster, how)`.

    `how` is ``ligature`` (a listed conjunct ligature), ``reph`` (र first),
    ``rakar`` (र second), ``stacked`` (a first consonant with no stem) or
    ``half form``. A word-final consonant with the virama is ``final virama``.
    """
    table = _letter_table(entry)
    ligatures = {lig["form"] for lig in entry["ligatures"]}
    out: list[tuple[str, str]] = []
    for i, ch in enumerate(word):
        if not _is_consonant(ch):
            continue
        j = i + 1
        head = ch
        if word[j : j + 1] == NUKTA:
            head += NUKTA
            j += 1
        if word[j : j + 1] != VIRAMA:
            continue
        control = word[j + 1 : j + 2] if word[j + 1 : j + 2] in (ZWJ, ZWNJ) else ""
        k = j + 1 + len(control)
        nxt = word[k : k + 1]
        if not nxt or not _is_consonant(nxt):
            out.append((head + VIRAMA + control, "final virama"))
            continue
        if word[k + 1 : k + 2] == NUKTA:
            nxt += NUKTA
        cluster = head + VIRAMA + control + nxt
        if control:
            how = "half form (ZWJ)" if control == ZWJ else "virama shown (ZWNJ)"
            out.append((cluster, how))
            continue
        kind = table.get(unicodedata.normalize("NFD", ch)[0], {}).get("half")
        if cluster in ligatures:
            how = "ligature"
        elif ch == "र":
            how = "reph"
        elif nxt == "र":
            how = "rakar"
        elif kind == "none":
            how = "stacked"
        else:
            how = "half form"
        out.append((cluster, how))
    return out


def headline_notes(word: str, entry: dict) -> list[str]:
    """What to notice in a word: the headline, its conjuncts, and any broken headline."""
    breaks = [b for b in entry.get("headline_breaks", []) if b["letter"] in word]
    if breaks:
        notes = ["one headline over the whole word, broken only where a letter below says"]
    else:
        notes = ["one unbroken headline over the whole word"]
    cs = conjuncts(word, entry)
    if cs:
        notes.append("conjuncts: " + ", ".join(f"{c} ({how})" for c, how in cs))
    else:
        notes.append("no conjuncts; each consonant is written whole")
    for b in breaks:
        notes.append(f"headline broken over the left part of {b['letter']} (not {b['contrast']})")
    return notes


# --- cursive hands (Latin, Italian, Cyrillic) ------------------------------------------


def cursive_notes(word: str, entry: dict) -> list[str]:
    """What to notice in a word: high joins, oval and hook starts, pen lifts, shapes."""
    table = _letter_table(entry)

    def has(c: str, key: str, value: str | None = None) -> bool:
        v = table.get(c, {}).get(key)
        return v is not None and (value is None or v == value)

    pairs = list(itertools.pairwise(word))
    unique = list(dict.fromkeys(word))
    notes = []
    high = [a + b for a, b in pairs if has(a, "exit", "waistline")]
    if high:
        notes.append("waistline joins: " + ", ".join(high))
    ovals = [a + b for a, b in pairs if has(a, "exit", "baseline") and has(b, "entry", "oval")]
    if ovals:
        notes.append("up to the waistline into the oval: " + ", ".join(ovals))
    hooks = [c for c in unique if has(c, "entry", "hook")]
    if hooks:
        notes.append("hook starts: " + " ".join(hooks))
    lifts = [f"{table[c]['lift']} of {c}" for c in unique if has(c, "lift")]
    if lifts:
        notes.append("after the word: " + ", ".join(lifts))
    shapes = [c for c in unique if has(c, "shape")]
    if shapes:
        notes.append("cursive shapes: " + " ".join(shapes))
    if not notes:
        if any("exit" in x for x in entry["letters"]):
            notes.append("every join from the baseline")
        else:
            notes.append("joined throughout")
    return notes


# --- set hands written apart (Old English insular minuscule) --------------------------


def word_ligatures(word: str, entry: dict) -> list[dict]:
    """The listed ligatures a word gives occasion for, in list order.

    A ligature applies where the word has its form (æ) or its parts in a row
    (st, ti), compared in lowercase.
    """
    low = word.lower()
    return [
        lig
        for lig in entry["ligatures"]
        if lig["form"].lower() in low or "".join(lig["parts"]).lower() in low
    ]


def separate_notes(word: str, entry: dict) -> list[str]:
    """What to notice in a word of a hand written apart: the pen lifts between letters,
    except in the ligatures the word gives occasion for."""
    ligs = word_ligatures(word, entry)
    if not ligs:
        return ["every letter written apart: lift the pen after each"]
    return [
        "letters written apart, except the ligatures",
        "ligatures: " + ", ".join(f"{lig['form']} ({lig['name']})" for lig in ligs),
    ]


def drill_notes(word: str, entry: dict) -> list[str]:
    """The joining notes for a drill word under its entry's model."""
    if entry["model"] == "positional":
        return positional_notes(word, entry)
    if entry["model"] == "headline":
        return headline_notes(word, entry)
    if entry["model"] == "separate":
        return separate_notes(word, entry)
    return cursive_notes(word, entry)


def letter_label(letter: dict, model: str) -> str:
    """One-line description of how a letter joins."""
    if model == "positional":
        return JOIN_LABEL[letter["joins"]]
    if model == "headline":
        return HALF_LABEL[letter["half"]]
    if model == "separate":
        if not letter["joins_in"]:
            return "written apart"
        return "written apart, except in the ligatures " + " ".join(letter["joins_in"])
    parts = []
    if "entry" in letter:
        parts.append(ENTRY_LABEL[letter["entry"]])
    if "exit" in letter:
        parts.append(EXIT_LABEL[letter["exit"]])
    if "lift" in letter:
        parts.append(f"{letter['lift']} added after the word")
    if "shape" in letter:
        parts.append(letter["shape"])
    return "; ".join(parts) if parts else "joins on both sides"


def letter_forms(letter: dict, model: str) -> list[str]:
    """The model forms printed for a letter on the joining sheet."""
    ch = letter["letter"]
    if model == "positional":
        return [f for _, f in connected_forms(ch, letter["joins"])]
    if model == "headline":
        if letter["half"] == "ra":
            return [ch, "र्क", "क्र"]
        return [ch, half_form(ch, letter["half"])]
    return [ch]


def not_joining(entry: dict) -> list[str]:
    """Letters that do not join the letter after them (positional), or are finished
    after the word (cursive: pen lifts), or have no half form (headline)."""
    if entry["model"] == "positional":
        return [x["letter"] for x in entry["letters"] if x["joins"] != "dual"]
    if entry["model"] == "headline":
        return [x["letter"] for x in entry["letters"] if x["half"] == "none"]
    if entry["model"] == "separate":
        return [x["letter"] for x in entry["letters"] if not x["joins_in"]]
    return [x["letter"] for x in entry["letters"] if "lift" in x]


# --- audit ----------------------------------------------------------------------------


@cache
def _presentation_positions() -> dict[str, frozenset[str]]:
    """Base letter -> the positions Unicode encodes presentation forms for."""
    found: dict[str, set[str]] = {}
    for cp in [*range(0xFB50, 0xFE00), *range(0xFE70, 0xFF00)]:
        dec = unicodedata.decomposition(chr(cp)).split()
        if len(dec) == 2 and dec[0] in ("<isolated>", "<initial>", "<medial>", "<final>"):
            found.setdefault(chr(int(dec[1], 16)), set()).add(dec[0].strip("<>"))
    return {k: frozenset(v) for k, v in found.items()}


def _alphabet_letters(script: dict) -> list[str]:
    from hand_script import sheets

    out = [x["lower"] for x in script["letters"]]
    for supp in sheets.supplements(script):
        out += [x["lower"] for x in supp["letters"]]
    return out


def _consonants(script: dict) -> list[str]:
    return [x["lower"] for x in script["letters"] if _is_consonant(x["lower"])]


def _hand_entry(text: str) -> str | None:
    """The entry kind a hand's stroke description starts with, if it names one."""
    if text.startswith("overcurve"):
        return "overcurve"
    if text.startswith("upstroke"):
        return "upstroke"
    if text.startswith(("from the waistline", "anticlockwise oval")):
        return "oval"
    return None


def audit(data: dict | None = None) -> list[str]:
    """Every problem found in the joining data; an empty list means it is sound."""
    from hand_script import hands, scripts

    data = validate(data) if data is not None else load()
    problems: list[str] = []
    available = set(scripts.available())
    pres = _presentation_positions()
    present = {e["script"] for e in data["scripts"]}
    for sid in REQUIRED:
        if sid not in present:
            problems.append(f"{sid}: has no joining entry")
    for entry in data["scripts"]:
        sid, model = entry["script"], entry["model"]
        if sid not in available:
            problems.append(f"{sid}: no alphabet data file")
            continue
        script = scripts.load(sid)
        table = _letter_table(entry)
        if model == "positional":
            expected = _alphabet_letters(script)
        elif model == "headline":
            expected = _consonants(script)
        else:
            expected = [x["lower"] for x in script["letters"]]
        for ch in expected:
            if ch not in table:
                problems.append(f"{sid}: letter {ch} has no joining entry")
        if model == "positional":
            for ch, letter in table.items():
                if ch in pres:
                    want = {"dual": 4, "right": 2, "none": 1}[letter["joins"]]
                    if len(pres[ch]) != want:
                        problems.append(
                            f"{sid}: {ch} is '{letter['joins']}' but Unicode has "
                            f"{sorted(pres[ch])} presentation forms"
                        )
                if sid == "syriac":
                    row = next((x for x in script["letters"] if x["lower"] == ch), None)
                    if row is not None and row.get("joins_left") != (letter["joins"] == "dual"):
                        problems.append(f"{sid}: {ch} joining disagrees with syriac.json")
        if entry.get("hand_id"):
            try:
                hand_letters = hands.get_hand(entry["hand_id"])["letters"]
            except (KeyError, ValueError):
                problems.append(f"{sid}: no hand '{entry['hand_id']}' in hands.json")
                hand_letters = []
            for hl in hand_letters:
                hl_letter = table.get(hl["hl_letter"])
                if hl_letter is None:
                    continue
                text = " ".join(hl["strokes"])
                if (hl_letter.get("exit") == "waistline") != ("tie" in text):
                    problems.append(f"{sid}: exit of {hl['hl_letter']} disagrees with the hand")
                if hl_letter.get("entry") != _hand_entry(text):
                    problems.append(f"{sid}: entry of {hl['hl_letter']} disagrees with the hand")
                if ("lift" in hl_letter) != (len(hl["strokes"]) > 1):
                    problems.append(f"{sid}: lift of {hl['hl_letter']} disagrees with the hand")
        for lig in entry["ligatures"]:
            if "unicode" in lig:
                try:
                    ch = unicodedata.lookup(lig["unicode"])
                except KeyError:
                    problems.append(f"{sid}: no character named {lig['unicode']}")
                    continue
                if ch != lig["form"] and unicodedata.normalize("NFKC", ch) != lig["form"]:
                    problems.append(f"{sid}: {lig['unicode']} is not {lig['form']}")
            if model == "headline" and lig["form"] != VIRAMA.join(lig["parts"]):
                problems.append(f"{sid}: ligature {lig['form']} is not its parts joined")
            if model == "positional" and lig["form"] != "".join(lig["parts"]):
                problems.append(f"{sid}: ligature {lig['form']} is not its parts")
        lines = {c["source"]: c for c in script["copy_lines"]}
        for d in entry["drills"]:
            line = lines.get(d["source"])
            if line is None:
                problems.append(f"{sid}: drill source '{d['source']}' is not a copy line")
                continue
            words = {w["w"] for w in line.get("words", [])}
            if d["word"] not in words:
                problems.append(f"{sid}: drill word {d['word']} is not in {d['source']}")
            if model == "positional":
                try:
                    pieces(d["word"], entry)
                except KeyError as exc:
                    problems.append(f"{sid}: drill word {d['word']} has no class for {exc}")
    return problems


def drill_gloss(entry: dict, drill: dict) -> str:
    """The gloss of a drill word, from its copy line's word-for-word gloss."""
    from hand_script import scripts

    script = scripts.load(entry["script"])
    for line in script["copy_lines"]:
        if line["source"] == drill["source"]:
            for w in line.get("words", []):
                if w["w"] == drill["word"]:
                    return w["g"]
    return ""


# --- sheet ----------------------------------------------------------------------------

SHEET_CSS = """
.cells .cell.j { width: 17mm; font-size: 24pt; }
.cells .cell.j span { white-space: nowrap; }
.lig { display: flex; align-items: center; border-bottom: 0.2mm solid #ddd;
       page-break-inside: avoid; }
.lig .meta { width: 60mm; }
.wrow { display: flex; align-items: stretch; border-bottom: 0.2mm solid #ddd;
        page-break-inside: avoid; }
.wrow .meta { width: 48mm; padding: 1mm 0; }
.wrow .meta .n { color: #777; font-size: 7pt; }
.wrow .meta .n bdi { font-size: 10pt; color: #444; }
.wcells { display: flex; flex: 1; }
.wcells.rtl { flex-direction: row-reverse; }
.wcell { position: relative; flex: 1; height: 16mm; border-left: 0.2mm solid #ccc;
         text-align: center; font-size: 20pt; line-height: 16mm; white-space: nowrap;
         overflow: hidden; }
.wcell i { position: absolute; left: 0; right: 0; height: 0; border-top: 0.2mm solid #9bd; }
.wcell i.base { border-top: 0.35mm solid #47a; top: 11.5mm; }
.wcell i.mid { top: 7mm; border-top-style: dashed; }
.wcell i.top { top: 2.5mm; }
.wcell span { position: relative; z-index: 1; color: #bbb; }
.wcell.model span { color: #555; }
.wcell.blank span { color: transparent; }
p.lead { font-size: 9pt; margin: 1mm 0; }
"""


# Heading of the joining sheet's section on letters that do not join, by model.
NOT_JOINING_HEADINGS = {
    "positional": "Letters that do not join the next letter",
    "headline": "Consonants with no half form, and broken headlines",
    "cursive": "Pen lifts: finished after the word",
    "separate": "Letters that never join a neighbour",
}


def _wcell(text: str, kind: str, rtl: bool) -> str:
    d = ' dir="rtl"' if rtl else ""
    guides = '<i class="top"></i><i class="mid"></i><i class="base"></i>'
    return f'<div class="wcell {kind}"{d}>{guides}<span>{escape(text)}</span></div>'


def _note_html(note: str, rtl: bool) -> str:
    """A drill note as HTML: the label, then the letters isolated in their own direction."""
    label, sep, value = note.partition(": ")
    if not sep or not rtl:
        return escape(note)
    return f'{escape(label)}: <bdi dir="rtl">{escape(value)}</bdi>'


def joining_sheet(script: dict) -> str:
    """The printable joining sheet for an alphabet data file.

    Sections: how the letters join (notes), connected forms (one drill row per
    letter), the letters that do not join, ligatures, and word drills (each word
    from the file's copy lines, with its pieces or conjuncts or joins, a dark
    model, a light copy and blank word boxes).

    Raises:
        KeyError: If the script has no joining data.
    """
    from hand_script import sheets

    entry = for_script(script["id"])
    if entry is None:
        raise KeyError(script["id"])
    model = entry["model"]
    rtl = script["direction"] == "rtl"
    cdir = " rtl" if rtl else ""
    names = {x["lower"]: x["name"] for x in script["letters"]}
    for supp in sheets.supplements(script):
        names.update({x["lower"]: x["name"] for x in supp["letters"]})

    parts = [
        f"<h1>{escape(script['name'])}: how letters join</h1>",
        f'<div class="sub">{escape(entry["hand"])} &middot; trace the models, then write '
        "each form and word from memory in the blank cells.</div>",
        '<div class="copy">'
        + "".join(f'<div class="ed">{escape(s)}</div>' for s in entry["sources"])
        + "</div>",
        '<h2 class="supp">How the letters join</h2><ol class="notes">'
        + "".join(f"<li>{escape(n)}</li>" for n in entry["notes"])
        + "</ol>",
        '<h2 class="supp">Connected forms</h2>',
    ]
    for letter in entry["letters"]:
        ch = letter["letter"]
        forms = letter_forms(letter, model)
        cells = []
        for f in forms:
            cells += [sheets._cell(f, "model j"), sheets._cell(f, "blank j")]
        if model == "cursive":
            cells += [sheets._cell(ch, "ghost j"), sheets._cell(ch, "ghost j")]
            cells += [sheets._cell(ch, "blank j") for _ in range(4)]
        name = names.get(ch, ch)
        meta = f"<b>{escape(ch)} {escape(name)}</b><br>{escape(letter_label(letter, model))}"
        parts.append(
            f'<div class="row"><div class="meta" style="width:44mm">{meta}</div>'
            f'<div class="cells{cdir}">{"".join(cells)}</div></div>'
        )

    stop = not_joining(entry)
    heading = NOT_JOINING_HEADINGS[model]
    lead = {
        "positional": "After these the pen lifts; the next letter starts a new piece.",
        "headline": "These are stacked over the next consonant or written with the virama.",
        "cursive": "Write the whole word first, then go back for these marks.",
        "separate": "The source records no ligature for these: lift the pen after each.",
    }[model]
    parts.append(f'<h2 class="supp">{heading}</h2><p class="lead">{escape(lead)}</p>')
    parts.append(
        f'<div class="row"><div class="cells{cdir}">'
        + "".join(sheets._cell(c, "model") for c in stop)
        + "</div></div>"
    )
    for b in entry.get("headline_breaks", []):
        cells = [sheets._cell(b["letter"], "model"), sheets._cell(b["contrast"], "ghost")]
        cells += [sheets._cell("", "blank") for _ in range(4)]
        parts.append(
            f'<div class="row"><div class="meta" style="width:60mm">{escape(b["note"])}</div>'
            f'<div class="cells">{"".join(cells)}</div></div>'
        )

    parts.append('<h2 class="supp">Ligatures</h2>')
    if not entry["ligatures"]:
        parts.append(f'<p class="lead">No ligature is listed for {escape(entry["hand"])}.</p>')
    for lig in entry["ligatures"]:
        cells = [sheets._cell(lig["form"], "model j"), sheets._cell(lig["form"], "ghost j")]
        cells += [sheets._cell(lig["form"], "blank j") for _ in range(3)]
        meta = (
            f"<b>{escape(lig['name'])}</b> = {escape(' + '.join(lig['parts']))}"
            f"<br>{escape(lig['note'])}"
        )
        parts.append(
            f'<div class="lig"><div class="meta">{meta}</div>'
            f'<div class="cells{cdir}">{"".join(cells)}</div></div>'
        )

    how = (
        "letter by letter, lifting the pen after each letter except inside the ligatures "
        "the notes name"
        if model == "separate"
        else "joined, without lifting the pen except where the notes say"
    )
    parts.append(
        '<h2 class="supp">Word drills</h2><p class="lead">Words from the copy lines: copy the '
        f"dark model, trace the light one, then write the word twice {how}.</p>"
    )
    for drill in entry["drills"]:
        w = drill["word"]
        gloss = drill_gloss(entry, drill)
        meta = (
            f"<b>{escape(drill['source'])}</b>"
            + (f" &middot; {escape(gloss)}" if gloss else "")
            + "".join(
                f'<br><span class="n">{_note_html(n, rtl)}</span>' for n in drill_notes(w, entry)
            )
        )
        cells = [_wcell(w, "model", rtl), _wcell(w, "ghost", rtl)]
        cells += [_wcell(w, "blank", rtl) for _ in range(2)]
        parts.append(
            f'<div class="wrow"><div class="meta">{meta}</div>'
            f'<div class="wcells{cdir}">{"".join(cells)}</div></div>'
        )

    font = entry.get("font", script["font"])
    style = entry.get("font_style", "normal")
    extra = SHEET_CSS + (f"\n.cell, .wcell, .n bdi {{ font-family: {font}; font-style: {style}; }}")
    return sheets._page(
        f"{script['name']} joining sheet", "".join(parts), script["direction"], font, extra
    )


def format_entry(entry: dict) -> str:
    """Plain-text summary of one script's joining data, for the CLI."""
    model = entry["model"]
    lines = [f"{entry['script']} ({entry['hand']}): {model} joining"]
    lines += [f"  - {n}" for n in entry["notes"]]
    stop = not_joining(entry)
    label = {
        "positional": "do not join the next letter",
        "headline": "no half form",
        "cursive": "pen lifts after the word",
        "separate": "never joined",
    }[model]
    lines.append(f"  {label}: {' '.join(stop) if stop else '(none)'}")
    for b in entry.get("headline_breaks", []):
        lines.append(f"  broken headline: {b['letter']} (not {b['contrast']})")
    if entry["ligatures"]:
        lines.append("  ligatures:")
        lines += [
            f"    {lig['form']}  {' + '.join(lig['parts'])}  {lig['name']}"
            for lig in entry["ligatures"]
        ]
    else:
        lines.append("  ligatures: none listed")
    lines.append("  word drills:")
    for d in entry["drills"]:
        lines.append(
            f"    {d['word']}  ({d['source']}): " + "; ".join(drill_notes(d["word"], entry))
        )
    lines.append("  sources: " + " | ".join(entry["sources"]))
    return "\n".join(lines) + "\n"
