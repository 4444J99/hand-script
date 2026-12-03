"""Mixed-script review pages (`hand-script review --days N`).

One page per day of recall prompts drawn from every script with an alphabet data
file. The pages lean toward the two things that go wrong most when scripts are
learned side by side: look-alike letters across scripts and the joined forms of
the scripts written joined. The answer key is printed apart, from a new page, so
it can be torn off or folded away.

Each day has `ITEMS_PER_DAY` prompts:

- `LOOKALIKE_ITEMS` look-alike pairs from `lookalikes.json`, both of whose scripts
  have data. They are drawn at random, weighted by risk (`RISK_WEIGHTS`: high 3,
  medium 2, low 1), with no pair twice in a day. The prompt gives each letter's
  script and value; the answer is the two glyphs and the registry's note on how
  to tell them apart.
- `JOINING_ITEMS` joining prompts, each from a different script of `joining.json`:
  a letter's joined form (Arabic, Persian, Syriac: initial, medial or final form,
  from its joining class; Devanagari: the form a consonant takes before another,
  half form or reph), a listed ligature from its parts, or a drill word to write
  joined, answered with `joining.drill_notes`.
- `LETTER_ITEMS` letters to write from their name and sound. The alphabet data
  files are taken in a seeded order, `LETTER_ITEMS` a day, advancing with the
  calendar, so every file comes up in any ``ceil(files / LETTER_ITEMS)``
  consecutive days (seven days for the 28 files).

Everything is deterministic from the seed and the date: a day draws from
``random.Random(f"{seed}:{date}")`` and its letter files from the date's ordinal,
so the same date gets the same page in any pack that contains it. Only data already in
the registries is used: the joined forms are those `joining.audit` checks against
the Unicode Arabic presentation forms and Syriac `joins_left`, and the look-alike
glyphs are those whose Unicode names `lookalikes.py` checks against their scripts.
"""

from __future__ import annotations

import random
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, timedelta
from functools import cache
from html import escape

from . import alphabet_schema, joining, paper
from . import scripts as alphabet_data
from .atlas import PRACTICE_TO_CATALOG
from .lookalikes import load_lookalikes
from .scripts import load_script_catalog

ITEMS_PER_DAY = 15
LOOKALIKE_ITEMS = 6
JOINING_ITEMS = 5
LETTER_ITEMS = ITEMS_PER_DAY - LOOKALIKE_ITEMS - JOINING_ITEMS  # 4
RISK_WEIGHTS = {"high": 3, "medium": 2, "low": 1}
DEFAULT_SEED = 0
MAX_DAYS = 31
POSITIONS = ("initial", "medial", "final")


@dataclass(frozen=True)
class Item:
    """One review prompt and its answer."""

    kind: str  # "lookalike", "joining" or "letter"
    script: str  # display name of the script (both, for a look-alike pair)
    prompt: str
    answer: str  # what to write, in the script
    note: str  # how to check it
    rtl: bool = False
    risk: str = ""  # look-alike pairs only: high, medium or low
    font: str = ""
    font_style: str = "normal"


@dataclass(frozen=True)
class Day:
    """One day's review page."""

    day: date
    items: tuple[Item, ...]


# --- the pools ------------------------------------------------------------------------


def _names() -> dict[str, str]:
    return {s.id: s.name for s in load_script_catalog().scripts}


def files_with_data() -> list[str]:
    """Every alphabet data file: the scripts with data."""
    return alphabet_data.available()


def _catalog_ids_with_data() -> set[str]:
    return {PRACTICE_TO_CATALOG.get(sid, sid) for sid in files_with_data()}


@cache
def _forms_of(sid: str) -> frozenset[str]:
    doc = alphabet_data.load(sid)
    out: set[str] = set()
    for _, letter in alphabet_schema.letter_entries(doc):
        out.update(f for f in (letter["upper"], letter["lower"], *letter["practice"]) if f)
    return frozenset(out)


def glyph_script_name(glyph: str, catalog_id: str) -> str:
    """The name of the data file of `catalog_id` whose letters include `glyph`.

    Falls back to the first such file (or the registry name) when none lists it, so a
    katakana glyph is named Katakana rather than Hiragana.
    """
    files = [s for s in files_with_data() if PRACTICE_TO_CATALOG.get(s, s) == catalog_id]
    files.sort(key=lambda s: (s != catalog_id, s))
    for sid in files:
        if glyph in _forms_of(sid):
            return alphabet_data.load(sid)["name"]
    return alphabet_data.load(files[0])["name"] if files else _names()[catalog_id]


def _case(glyph: str) -> str:
    """' capital' or ' small' for a cased letter, else nothing."""
    if glyph.upper() == glyph.lower():
        return ""
    return " capital" if glyph == glyph.upper() else " small"


@cache
def lookalike_pool() -> tuple[Item, ...]:
    """One prompt per look-alike pair whose two scripts both have data, in registry order."""
    with_data = _catalog_ids_with_data()
    out = []
    for p in load_lookalikes().pairs:
        if p.a.script not in with_data or p.b.script not in with_data:
            continue
        a = glyph_script_name(p.a.glyph, p.a.script)
        b = glyph_script_name(p.b.glyph, p.b.script)
        out.append(
            Item(
                kind="lookalike",
                script=f"{a} / {b}",
                prompt=(
                    f"{a}{_case(p.a.glyph)} {p.a.value}, then {b}{_case(p.b.glyph)} "
                    f"{p.b.value}: write both, side by side"
                ),
                answer=f"{p.a.glyph}  {p.b.glyph}",
                note=f"{p.risk} risk. {p.note}",
                risk=p.risk,
            )
        )
    return tuple(out)


def _letter_names(sid: str) -> dict[str, dict]:
    doc = alphabet_data.load(sid)
    return {x["lower"]: x for _, x in alphabet_schema.letter_entries(doc)}


def _named(letter: dict | None, ch: str) -> str:
    if letter is None:
        return ch
    tr = letter.get("translit") or letter.get("reading")
    return f"{letter['name']} ({tr})" if tr and tr != letter["name"] else letter["name"]


@cache
def joining_pool(sid: str) -> tuple[Item, ...]:
    """Joining prompts for one alphabet data file written joined; empty for the rest."""
    entry = joining.for_script(sid)
    if entry is None:
        return ()
    doc = alphabet_data.load(sid)
    name, rtl, model = doc["name"], doc["direction"] == "rtl", entry["model"]
    font = entry.get("font", doc["font"])
    font_style = entry.get("font_style", "normal")
    letters = _letter_names(sid)
    out: list[Item] = []
    for jl in entry["letters"]:
        ch = jl["letter"]
        label = _named(letters.get(ch), ch)
        if model == "positional":
            for pos, form in joining.connected_forms(ch, jl["joins"]):
                if pos in POSITIONS:
                    out.append(
                        Item(
                            "joining",
                            name,
                            f"the {pos} form of {label}",
                            form,
                            joining.letter_label(jl, model),
                            rtl,
                            font=font,
                            font_style=font_style,
                        )
                    )
        elif model == "headline" and jl["half"] != "none":
            forms = joining.letter_forms(jl, model)
            out.append(
                Item(
                    "joining",
                    name,
                    (
                        f"{label} joined to ka after it"
                        if ch == "र"
                        else f"{label} joined to the consonant after it"
                    ),
                    forms[1],
                    joining.letter_label(jl, model),
                    rtl,
                    font=font,
                    font_style=font_style,
                )
            )
    for lig in entry["ligatures"]:
        out.append(
            Item(
                "joining",
                name,
                f"{' + '.join(lig['parts'])} written as one: {lig['name']}",
                lig["form"],
                lig["note"],
                rtl,
                font=font,
                font_style=font_style,
            )
        )
    verb = "copy it in the hand" if model == "separate" else "copy it joined"
    for drill in entry["drills"]:
        gloss = joining.drill_gloss(entry, drill)
        meaning = f" '{gloss}'" if gloss else ""
        out.append(
            Item(
                "joining",
                name,
                f"{verb}: {drill['word']}{meaning} ({drill['source']})",
                drill["word"],
                "; ".join(joining.drill_notes(drill["word"], entry)),
                rtl,
                font=font,
                font_style=font_style,
            )
        )
    return tuple(out)


def _latin(ch: str) -> bool:
    """True for ASCII and Latin-script letters (including IPA), which prompts are written in."""
    return ord(ch) < 128 or unicodedata.name(ch, "").startswith("LATIN")


def recall_description(name: str, sound: str, answer: str) -> str:
    """``name: sound`` with every word that writes the answer in its own script elided.

    A write-from-memory prompt must not show its answer: Georgian names carry the
    letter (``ani ანი``), some Hanzi sounds end in the character itself, and some notes
    quote the letter in a digraph (Armenian ``ու``) or a variant (Greek ``ς``). Any
    whitespace-separated word holding a non-Latin character of the answer becomes
    ``…`` (its brackets and punctuation kept). Prompts are English, so Latin letters are
    never removed: the Latin, Italian and Old English prompts keep their names and IPA.
    """
    hidden = {ch for ch in answer if not ch.isspace() and not _latin(ch)}
    text = f"{name}: {sound}"
    if not hidden:
        return text

    def scrub(match: re.Match[str]) -> str:
        word = match.group(0)
        if not hidden.intersection(word):
            return word
        core = re.match(r"^([(\[\"'“‘]*)(.*?)([)\]\"'”’.,;:!?]*)$", word, re.DOTALL)
        assert core is not None
        return f"{core.group(1)}…{core.group(3)}"

    return re.sub(r"\S+", scrub, text)


@cache
def letter_pool(sid: str) -> tuple[Item, ...]:
    """One write-from-name prompt per main-table letter of a file (answer glyphs elided)."""
    doc = alphabet_data.load(sid)
    rtl = doc["direction"] == "rtl"
    out = []
    for letter in doc["letters"]:
<<<<<<< HEAD
        answer = " ".join(letter["practice"])
        description = f"{letter['name']}: {letter['sound']}"
||||||| 209f380
        sound = letter["sound"]
=======
        answer = " ".join(letter["practice"])
        description = recall_description(letter["name"], letter["sound"], answer)
>>>>>>> origin/main
        out.append(
            Item(
                "letter",
                doc["name"],
                description,
                answer,
                letter.get("formation") or letter.get("stroke_order") or "",
                rtl,
            )
        )
    return tuple(out)


# --- the draw -------------------------------------------------------------------------


def _weighted_sample(rng: random.Random, items: tuple[Item, ...], k: int) -> list[Item]:
    """`k` distinct items, weighted by risk (Efraimidis-Spirakis keys), in draw order."""
    keyed = [(rng.random() ** (1.0 / RISK_WEIGHTS[it.risk]), i) for i, it in enumerate(items)]
    keyed.sort(reverse=True)
    return [items[i] for _, i in keyed[:k]]


def file_order(seed: int) -> list[str]:
    """The seeded order in which the alphabet data files give their letter prompts."""
    files = files_with_data()
    random.Random(f"{seed}:files").shuffle(files)
    return files


def build_day(day: date, seed: int = DEFAULT_SEED) -> Day:
    """The prompts for one day, drawn from `seed` and `day` alone."""
    rng = random.Random(f"{seed}:{day.isoformat()}")
    items: list[Item] = _weighted_sample(rng, lookalike_pool(), LOOKALIKE_ITEMS)
    joined = [sid for sid in files_with_data() if joining.for_script(sid) is not None]
    for sid in rng.sample(joined, min(JOINING_ITEMS, len(joined))):
        items.append(rng.choice(joining_pool(sid)))
    order = file_order(seed)
    for j in range(LETTER_ITEMS):
        sid = order[(day.toordinal() * LETTER_ITEMS + j) % len(order)]
        items.append(rng.choice(letter_pool(sid)))
    return Day(day, tuple(items))


def build(start: date, days: int, seed: int = DEFAULT_SEED) -> list[Day]:
    """`days` consecutive review days from `start`.

    Raises:
        ValueError: If `days` is not between 1 and `MAX_DAYS`.
    """
    if not 1 <= days <= MAX_DAYS:
        raise ValueError(f"--days must be between 1 and {MAX_DAYS}, not {days}")
    return [build_day(start + timedelta(days=i), seed) for i in range(days)]


# --- the pages ------------------------------------------------------------------------

_CSS = """
@page { size: A4; margin: 12mm; }
* { box-sizing: border-box; }
body { font-family: Helvetica, Arial, FALLBACK_FONTS, sans-serif;
       color: #222; margin: 0; font-size: 10pt; }
h1 { font-size: 15pt; margin: 0 0 1mm; }
.sub { font-size: 8.5pt; color: #666; margin-bottom: 2mm; }
section.day, section.key { break-before: page; page-break-before: always; }
section.day:first-of-type { break-before: auto; page-break-before: auto; }
.item { display: flex; align-items: stretch; border-bottom: 0.2mm solid #ccc;
        break-inside: avoid; page-break-inside: avoid; }
.item .n { width: 7mm; color: #777; padding-top: 1mm; }
.item .p { width: 92mm; padding: 1mm 2mm 1mm 0; }
.item .p .k { font-size: 7.5pt; color: #777; text-transform: uppercase; }
.item .w { flex: 1; height: 14mm; border-left: 0.2mm solid #ccc; }
.key .a { display: flex; border-bottom: 0.2mm solid #ddd; padding: 0.8mm 0;
          break-inside: avoid; page-break-inside: avoid; }
.key .a .n { width: 7mm; color: #777; }
.key .a .g { width: 40mm; font-size: 15pt; }
.key .a .t { flex: 1; font-size: 8.5pt; }
.key h2 { font-size: 11pt; margin: 3mm 0 1mm; }
"""
_CSS = paper.page_css(_CSS)
_KINDS = {"lookalike": "look-alike pair", "joining": "joining", "letter": "letter"}


def _glyph(text: str, item: Item) -> str:
    style = ""
    if item.font:
        style = f' style="font-family:{escape(item.font)};font-style:{escape(item.font_style)}"'
    return f'<bdi dir="{"rtl" if item.rtl else "auto"}"{style}>{escape(text)}</bdi>'


def _prompt_html(item: Item) -> str:
    """The prompt as English text; only the script word it quotes takes the script's
    direction and face (a joining drill quotes the word to copy, a form prompt quotes
    nothing), so English punctuation never reorders inside an RTL run."""
    if item.kind == "joining" and item.answer:
        before, found, after = item.prompt.partition(item.answer)
        if found:
            return (
                f'<bdi dir="ltr">{escape(before)}{_glyph(item.answer, item)}{escape(after)}</bdi>'
            )
    return f'<bdi dir="ltr">{escape(item.prompt)}</bdi>'


def _glyph(text: str, item: Item) -> str:
    style = ""
    if item.font:
        style = f' style="font-family:{escape(item.font)};font-style:{escape(item.font_style)}"'
    return f'<bdi dir="{"rtl" if item.rtl else "auto"}"{style}>{escape(text)}</bdi>'


def _day_html(d: Day, seed: int) -> str:
    rows = "".join(
        f'<div class="item"><div class="n">{i}</div><div class="p">'
        f'<div class="k">{escape(_KINDS[it.kind])} &middot; {escape(it.script)}</div>'
<<<<<<< HEAD
        f"{_glyph(it.prompt, it) if it.kind == 'joining' else _bdi(it.prompt, False)}</div>"
||||||| 209f380
        f"{_bdi(it.prompt, False)}</div>"
=======
        f"{_prompt_html(it)}</div>"
>>>>>>> origin/main
        '<div class="w"></div></div>'
        for i, it in enumerate(d.items, 1)
    )
    return (
        f'<section class="day"><h1>Review - {escape(d.day.strftime("%a %d %b %Y"))}</h1>'
        f'<div class="sub">Write each in its box from memory (the words marked "copy it '
        'joined" are copied), then check the answer key at the back. Look-alike pairs first, '
        f"then joining, then letters. Seed {seed}.</div>{rows}</section>"
    )


def _key_html(days: list[Day], seed: int) -> str:
    parts = [
        '<section class="key"><h1>Answer key</h1>'
        f'<div class="sub">Seed {seed}. Look-alike notes from lookalikes.json; joined forms '
        "from joining.json; letters from the alphabet data files.</div>"
    ]
    for d in days:
        parts.append(f"<h2>{escape(d.day.strftime('%a %d %b %Y'))}</h2>")
        parts += [
            f'<div class="a"><div class="n">{i}</div><div class="g">{_glyph(it.answer, it)}'
            f'</div><div class="t">{escape(it.note)}</div></div>'
            for i, it in enumerate(d.items, 1)
        ]
    parts.append("</section>")
    return "".join(parts)


def render(days: list[Day], seed: int = DEFAULT_SEED) -> str:
    """The review pack as one printable A4 HTML document: the days, then the key."""
    first, last = days[0].day.isoformat(), days[-1].day.isoformat()
    title = f"Review {first}" if first == last else f"Review {first} to {last}"
    body = "".join(_day_html(d, seed) for d in days) + _key_html(days, seed)
    return (
        "<!doctype html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        f"<title>{escape(title)}</title><style>{_CSS}</style></head>"
        f"<body>{body}</body></html>\n"
    )


def review(start: date, days: int = 7, seed: int = DEFAULT_SEED) -> str:
    """Build and render a review pack of `days` days from `start`."""
    return render(build(start, days, seed), seed)
