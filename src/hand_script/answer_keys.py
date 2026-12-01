"""Answer keys: one self-check sheet per script for every exercise the generators make.

The exercises are the sheets written by `hand-script sheets` (letters, line copying,
forms, family tree, joining, marks above and below, numerals / punctuation / dates) and
the translation practice of `hand-script translate`. `exercise_keys` walks the same
data, in the same order, as each of those renderers and returns one `Item` per exercise
row: what the row asks for (`prompt`), what the learner should have written (`answer`) and what to
check it against (`detail`: the sound, transliteration, translation, value or note
the data file records). `key_sheet` prints them as `<id>-key.html`, which `sheets`
writes beside the exercises, on the same paper (`--paper a4|letter`).

The key reads nothing the exercises do not: every string comes from the alphabet data
file, `joining.json`, `marks.json` or `writing_conventions.json`, so the two cannot
disagree, and the output is byte-deterministic.
"""

from __future__ import annotations

from dataclasses import dataclass
from html import escape

from hand_script import conventions, joining, marks, paper, sheets, translate


@dataclass(frozen=True)
class Item:
    """One exercise row and its answer.

    Attributes:
        number: 1-based position of the row within its exercise.
        prompt: The label the exercise prints for the row (name, source, value...).
        answer: What the learner writes: a form, word, line or (translation) a meaning.
        detail: What else to check: sound, transliteration, translation, value, note.
        native: True when `answer` is written in the script (set in the script's font).
    """

    number: int
    prompt: str
    answer: str
    detail: str = ""
    native: bool = True


@dataclass(frozen=True)
class ExerciseKey:
    """The key to one exercise type of one script."""

    kind: str
    title: str
    note: str
    items: tuple[Item, ...]


# Exercise types, in the order the key prints them, with their headings.
KINDS: tuple[tuple[str, str], ...] = (
    ("letters", "Letter sheet"),
    ("forms", "Forms sheet"),
    ("copy", "Line copying"),
    ("family-tree", "Family tree"),
    ("joining", "How letters join"),
    ("marks", "Marks above and below"),
    ("conventions", "Numerals, punctuation and dates"),
    ("translate", "Translation practice"),
)
KIND_TITLE = dict(KINDS)


def _numbered(rows: list[tuple[str, str, str]], native: bool = True) -> tuple[Item, ...]:
    return tuple(Item(n, p, a, d, native) for n, (p, a, d) in enumerate(rows, 1))


def _letter_detail(letter: dict, i: int) -> str:
    """Sound of the `i`-th practice form, plus the transliteration or reading if it adds one."""
    sound = sheets.form_sound(letter, i)
    translit = letter.get("translit") or letter.get("reading") or ""
    if not translit or translit == sound or letter.get("labels"):
        return sound
    return f"{sound} · {translit}"


def letter_rows(script: dict) -> list[tuple[str, str, str]]:
    """(name, form, detail) for every row of the letter sheet, in sheet order."""
    rows = []
    tables = [script["letters"], *(s["letters"] for s in sheets.supplements(script))]
    for letters in tables:
        for letter in letters:
            for i, form in enumerate(letter["practice"]):
                rows.append((letter["name"], form, _letter_detail(letter, i)))
    return rows


def forms_rows(script: dict) -> list[tuple[str, str, str]]:
    """(name, form, sound) for every row of the forms sheet."""
    return [(i["name"], i["form"], i["sound"]) for i in sheets.form_items(script)]


def copy_rows(script: dict) -> list[tuple[str, str, str]]:
    """(source, passage, transliteration · translation) for every copy line."""
    rows = []
    for line in script["copy_lines"]:
        translit = line.get("translit") or translate.NO_TRANSLIT
        rows.append((line["source"], line["text"], f"{translit} · {line['gloss']}"))
    return rows


def family_tree_rows(script: dict) -> list[tuple[str, str, str]]:
    """(name and sound, letter, descendants) for every row of the family-tree sheet."""
    cols = script["descent"]["columns"]
    rows = []
    for letter in script["letters"]:
        became = "; ".join(
            f"{c['name']} {' '.join(letter['descent'][c['id']]) or 'none'}" for c in cols
        )
        rows.append((f"{letter['name']} ({letter['sound']})", letter["lower"], became))
    return rows


def joining_rows(script: dict) -> list[tuple[str, str, str]]:
    """Every exercise row of the joining sheet, in sheet order.

    Connected forms (one row per letter, its forms in the sheet's order), the letters
    that do not join (one row), each broken headline, each ligature, each word drill.
    """
    entry = joining.for_script(script["id"])
    if entry is None:
        raise KeyError(script["id"])
    model = entry["model"]
    names = {x["lower"]: x["name"] for x in script["letters"]}
    for supp in sheets.supplements(script):
        names.update({x["lower"]: x["name"] for x in supp["letters"]})
    rows = []
    for letter in entry["letters"]:
        ch = letter["letter"]
        rows.append(
            (
                f"{ch} {names.get(ch, ch)}",
                " ".join(joining.letter_forms(letter, model)),
                joining.letter_label(letter, model),
            )
        )
    stop_label = joining.NOT_JOINING_HEADINGS[model]
    rows.append((stop_label, " ".join(joining.not_joining(entry)), ""))
    for b in entry.get("headline_breaks", []):
        rows.append((b["note"], b["letter"], f"not {b['contrast']}"))
    for lig in entry["ligatures"]:
        rows.append((lig["name"], lig["form"], f"{' + '.join(lig['parts'])} · {lig['note']}"))
    for drill in entry["drills"]:
        gloss = joining.drill_gloss(entry, drill)
        prompt = drill["source"] + (f" · {gloss}" if gloss else "")
        rows.append((prompt, drill["word"], "; ".join(joining.drill_notes(drill["word"], entry))))
    return rows


def conventions_rows(script: dict) -> list[tuple[str, str, str]]:
    """Every exercise row of the numerals, punctuation and dates sheet, in sheet order.

    Each numeral sign, each numeral mark, each worked number, each punctuation mark,
    each punctuation example and each date example.
    """
    entry = conventions.for_script(script["id"])
    if entry is None:
        raise KeyError(script["id"])
    rows = []
    for ns in entry["numerals"]:
        system = ns["system"]
        rows += [(f"{system}: {s['name']}", s["glyph"], f"{s['value']:,}") for s in ns["signs"]]
        rows += [(f"{system}: {m['name']}", m["glyph"], m["use"]) for m in ns.get("marks", [])]
        rows += [(f"{system}: {ex['value']:,}", ex["written"], ex["how"]) for ex in ns["examples"]]
    punct = entry["punctuation"]
    rows += [(", ".join(m["unicode"]), conventions.mark_label(m), m["use"]) for m in punct["marks"]]
    rows += [(ex["gloss"], ex["text"], "") for ex in punct["examples"]]
    rows += [(ex["gloss"], ex["written"], ex["reading"]) for ex in entry["dates"]["examples"]]
    return rows


def translate_items(script: dict) -> tuple[Item, ...]:
    """One item per gloss blank of `translate`, then the free translation, passage by passage.

    The answer is English, as on the translation sheet's stage 3.
    """
    lines = translate.glossed_lines(script)
    rows: list[tuple[str, str, str]] = []
    for n, line in enumerate(lines, 1):
        for k, w in enumerate(line["words"], 1):
            rows.append((f"Passage {n}, word {k}: {w['w']}", w["g"], ""))
        rows.append((f"Passage {n} ({line['source']}): translation", line["gloss"], ""))
    return _numbered(rows, native=False)


NOTES = {
    "letters": "Each row: the letter's name, then the form to write and its sound.",
    "forms": "Each row: the form's name, then the form and its sound.",
    "copy": "Each line as it should read, then its transliteration and translation.",
    "family-tree": "The letter to write from memory, and what it became in each script.",
    "joining": "Connected forms, non-joining letters, ligatures and word drills, in sheet order.",
    "marks": "Each letter with each mark, in sheet order, with the sound it gives; then each "
    "mark's copy line.",
    "conventions": "Every sign, mark and worked example, in sheet order, with its value or use.",
    "translate": "The meaning of every word, then the translation of every passage "
    "(stage 3 of the translation sheet).",
}


def exercise_keys(script: dict) -> list[ExerciseKey]:
    """The key to every exercise type the generators make for `script`, in `KINDS` order.

    Letters, copy and translation always (every file has glossed copy lines); forms,
    family tree, joining, marks and conventions exactly when `sheets.sheet_kinds` writes them.
    """
    made = {k for k, _ in sheets.sheet_kinds(script)}
    builders = {
        "letters": letter_rows,
        "forms": forms_rows,
        "copy": copy_rows,
        "family-tree": family_tree_rows,
        "joining": joining_rows,
        "marks": marks.key_rows,
        "conventions": conventions_rows,
    }
    keys = []
    for kind, title in KINDS:
        if kind == "translate":
            if translate.glossed_lines(script):
                keys.append(ExerciseKey(kind, title, NOTES[kind], translate_items(script)))
        elif kind in made:
            keys.append(ExerciseKey(kind, title, NOTES[kind], _numbered(builders[kind](script))))
    return keys


KEY_CSS = """
.ks { margin-bottom: 3mm; }
table.key { border-collapse: collapse; width: 100%; table-layout: fixed; }
table.key th { font-size: 7.5pt; font-weight: normal; color: #666; text-align: left;
               border-bottom: 0.3mm solid #47a; padding: 0.4mm 1mm; }
table.key td { border-bottom: 0.2mm solid #ddd; padding: 0.4mm 1mm; font-size: 8pt;
               vertical-align: top; overflow-wrap: anywhere; page-break-inside: avoid; }
table.key col.n { width: 9mm; }
table.key col.p { width: 52mm; }
table.key col.a { width: 58mm; }
table.key td.n { color: #888; text-align: right; }
table.key td.a { font-size: 13pt; line-height: 1.25; }
table.key td.a.en { font-size: 8.5pt; font-family: Helvetica, Arial, FALLBACK_FONTS, sans-serif; }
table.key td.d { color: #555; }
"""
KEY_CSS = KEY_CSS.replace("FALLBACK_FONTS", paper.FALLBACK_FONTS)


def _key_table(script: dict, key: ExerciseKey) -> str:
    rtl = script["direction"] == "rtl"
    rows = []
    for it in key.items:
        if it.native:
            d = ' dir="rtl"' if rtl else ""
            answer = f'<td class="a nat"{d}>{escape(it.answer)}</td>'
        else:
            answer = f'<td class="a en">{escape(it.answer)}</td>'
        rows.append(
            f'<tr data-n="{it.number}"><td class="n">{it.number}</td>'
            f'<td class="p"><bdi>{escape(it.prompt)}</bdi></td>{answer}'
            f'<td class="d"><bdi>{escape(it.detail)}</bdi></td></tr>'
        )
    return (
        f'<div class="ks" data-kind="{key.kind}">'
        f'<h2 class="supp">{escape(key.title)} ({len(key.items)})</h2>'
        f'<div class="sub">{escape(key.note)}</div>'
        '<table class="key"><colgroup><col class="n"><col class="p"><col class="a">'
        '<col class="d"></colgroup><tr><th>No.</th><th>Prompt</th><th>Answer</th>'
        "<th>Check</th></tr>" + "".join(rows) + "</table></div>"
    )


def key_sheet(script: dict) -> str:
    """The printable answer key for every exercise of `script` (`<id>-key.html`)."""
    keys = exercise_keys(script)
    contents = ", ".join(f"{k.title.lower()} ({len(k.items)})" for k in keys)
    head = (
        f"<h1>{escape(script['name'])}: answer keys</h1>"
        f'<div class="sub">Check each exercise row by row; the numbers follow the order of '
        f"the rows on each sheet. Contents: {escape(contents)}. Transliteration standard: "
        f"{escape(script.get('translit_system') or 'not recorded')}.</div>"
    )
    body = head + "".join(_key_table(script, k) for k in keys)
    return sheets._page(
        f"{script['name']} answer keys",
        body,
        script["direction"],
        script["font"],
        extra_css=KEY_CSS + f"\ntable.key td.nat {{ font-family: {script['font']}; }}",
    )
