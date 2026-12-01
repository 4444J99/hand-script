"""Reading passages: short founding-text excerpts with a line-by-line gloss, per script.

`reading_passages.json` (`hand-script.reading-passages/1`) holds two or three short
public-domain excerpts for every alphabet data file that has a founding-text word list
(`vocabulary.vocabulary`). Each excerpt continues or sits beside the file's own copy
lines (Genesis 1:3 after Genesis 1:1, Odyssey 1.2 after Odyssey 1.1, the rest of
Analects 1.1 ...) and records its source, cited edition and public-domain status, the
passage, its transliteration (in the style of the file's copy lines), a word-for-word
gloss and a plain translation.

Every glossed word is either in the script's word list (compared as `vocabulary.key`
compares them: NFC and full case folding) or flagged ``"new": true``; `problems` checks
that the flags agree with the word list exactly. A passage may use a character outside
the file's inventory (a kanji past the hundred on the letter sheet, a kana with a
voicing mark, the Devanagari candrabindu) only inside a word flagged new; the sheet
lists such characters. Otherwise the checks of the copy lines apply: every character is
in the inventory or listed punctuation (`alphabet_schema.passage_gaps`), and the words
spell the passage, one per space-separated word where the script divides words
(`alphabet_schema.word_problems`).

**Grades.** A script's passages are graded by the study plan's stages (`plan.py`):
ordered by the share of their words that are new (then by length, then file order),
the first is read in week `plan.STABILIZE_WEEKS`, the passages week, beside the word
list; the others are read in spaced review after it, as the share of new words grows.

The reading sheet (`<id>-reading.html`) prints each passage in grade order: the
passage in the script, a transliteration line, the word-by-word gloss with new words
marked, and the plain translation, with its source, edition and public-domain note.
Everything is a pure function of the data, so the output is byte-deterministic.
"""

from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass
from fractions import Fraction
from functools import cache
from html import escape
from importlib import resources

from . import alphabet_schema, plan, scripts, sheets, vocabulary

SCHEMA = "hand-script.reading-passages/1"
MIN_PASSAGES = 2
MAX_PASSAGES = 3
PUBLIC_DOMAIN = "public-domain"

PASSAGES = "passages"
REVIEW = "review"
STAGE_LABEL = {
    PASSAGES: f"Week {plan.STABILIZE_WEEKS}: passages",
    REVIEW: f"After week {plan.STABILIZE_WEEKS}: spaced review",
}

_PASSAGE_FIELDS = (
    "source",
    "edition",
    "public_domain",
    "public_domain_note",
    "text",
    "translit",
    "translation",
    "words",
)


@dataclass(frozen=True)
class ReadWord:
    """One glossed word of a passage; `new` when it is not in the script's word list."""

    form: str
    gloss: str
    new: bool


@dataclass(frozen=True)
class Passage:
    """One reading passage, with its grade and plan stage."""

    script: str
    number: int  # 1-based position in the data file
    source: str
    edition: str
    public_domain_note: str
    text: str
    translit: str
    translation: str
    words: tuple[ReadWord, ...]
    grade: int  # 1-based: 1 is read first
    stage: str  # PASSAGES or REVIEW

    @property
    def new_words(self) -> int:
        return sum(1 for w in self.words if w.new)


@cache
def load() -> dict:
    """The decoded `reading_passages.json`."""
    path = resources.files("hand_script") / "data" / "reading_passages.json"
    return json.loads(path.read_text(encoding="utf-8"))


def entries(script_id: str) -> list[dict]:
    """The raw passages of a script, in file order ([] if it has none)."""
    return list(load()["scripts"].get(script_id, []))


def scripts_with_word_lists() -> list[str]:
    """Every alphabet data file with a founding-text word list."""
    return [sid for sid in scripts.available() if vocabulary.vocabulary(scripts.load(sid))]


def _known(script: dict) -> set[str]:
    return {vocabulary.key(w.form) for w in vocabulary.vocabulary(script)}


def _order_key(entry: dict, number: int) -> tuple[Fraction, int, int]:
    words = entry["words"]
    new = sum(1 for w in words if w.get("new"))
    return (Fraction(new, len(words)), len(words), number)


def passages(script_id: str) -> list[Passage]:
    """A script's passages in grade order: the first for the passages week, then review."""
    numbered = list(enumerate(entries(script_id), 1))
    numbered.sort(key=lambda item: _order_key(item[1], item[0]))
    out = []
    for grade, (number, e) in enumerate(numbered, 1):
        out.append(
            Passage(
                script_id,
                number,
                e["source"],
                e["edition"],
                e["public_domain_note"],
                e["text"],
                e["translit"],
                e["translation"],
                tuple(ReadWord(w["w"], w["g"], bool(w.get("new"))) for w in e["words"]),
                grade,
                PASSAGES if grade == 1 else REVIEW,
            )
        )
    return out


def outside_inventory(script: dict, text: str) -> list[str]:
    """Characters of `text` not accounted for by the file's inventory or punctuation, in
    order of first use (the test of `alphabet_schema.passage_gaps`)."""
    doc = {**script, "copy_lines": [{"source": "", "text": text}]}
    return [ch for _, ch in alphabet_schema.passage_gaps(doc)]


def problems(script_id: str) -> list[str]:
    """Everything wrong with one script's reading passages ([] when they are sound)."""
    script = scripts.load(script_id)
    label = f"{script_id} reading passages"
    raw = entries(script_id)
    out: list[str] = []
    if not (MIN_PASSAGES <= len(raw) <= MAX_PASSAGES):
        out.append(f"{label}: {len(raw)} passages, want {MIN_PASSAGES}-{MAX_PASSAGES}")
    known = _known(script)
    copy_texts = {unicodedata.normalize("NFC", c["text"]) for c in script.get("copy_lines", [])}
    for i, e in enumerate(raw, 1):
        ctx = f"{label} [{i}]"
        missing = [k for k in _PASSAGE_FIELDS if k not in e]
        if missing:
            out.append(f"{ctx}: missing {', '.join(missing)}")
            continue
        for k in _PASSAGE_FIELDS:
            if k != "words" and not (isinstance(e[k], str) and e[k].strip()):
                out.append(f"{ctx}: empty {k}")
        if e["public_domain"] != PUBLIC_DOMAIN:
            out.append(f"{ctx}: public_domain is {e['public_domain']!r}, want {PUBLIC_DOMAIN!r}")
        if not e["words"]:
            out.append(f"{ctx}: no glossed words")
            continue
        if unicodedata.normalize("NFC", e["text"]) in copy_texts:
            out.append(f"{ctx}: repeats a copy line of the data file")
        doc = {**script, "copy_lines": [e]}
        out += [f"{ctx}: {p}" for p in alphabet_schema.word_problems(doc)]
        for w in e["words"]:
            if not (w.get("w", "").strip() and w.get("g", "").strip()):
                out.append(f"{ctx}: a word or its gloss is empty")
                continue
            in_list = vocabulary.key(w["w"]) in known
            if in_list and w.get("new"):
                out.append(f"{ctx}: {w['w']!r} is in the word list but flagged new")
            elif not in_list and not w.get("new"):
                out.append(f"{ctx}: {w['w']!r} is not in the word list and not flagged new")
        new_text = "".join(w["w"] for w in e["words"] if w.get("new"))
        for ch in outside_inventory(script, e["text"]):
            if ch not in new_text:
                out.append(f"{ctx}: {ch!r} is outside the inventory and not in a new word")
    return out


def audit() -> list[str]:
    """`problems` for every script, plus scripts with a word list but no passages (and
    passages for a script with none)."""
    out: list[str] = []
    if load().get("schema") != SCHEMA:
        out.append(f"reading_passages.json: schema is not {SCHEMA}")
    with_lists = scripts_with_word_lists()
    for sid in sorted(set(load()["scripts"]) - set(with_lists)):
        out.append(f"{sid}: reading passages for a script with no word list")
    for sid in with_lists:
        out += problems(sid)
    return out


def to_dict(script_id: str) -> dict:
    """A script's passages in grade order, as JSON-ready data."""
    return {
        "script": script_id,
        "passages": [
            {
                "grade": p.grade,
                "stage": p.stage,
                "stage_label": STAGE_LABEL[p.stage],
                "number": p.number,
                "source": p.source,
                "edition": p.edition,
                "public_domain_note": p.public_domain_note,
                "text": p.text,
                "translit": p.translit,
                "translation": p.translation,
                "words": [{"w": w.form, "g": w.gloss, "new": w.new} for w in p.words],
                "new_words": p.new_words,
            }
            for p in passages(script_id)
        ],
    }


# --- the sheet --------------------------------------------------------------------------

CSS_EXTRA = (
    ".rp{margin:0 0 6mm;page-break-inside:avoid;break-inside:avoid}"
    ".rp h2{font-size:11.5pt;margin:0 0 1mm}"
    ".rp .rmeta{font-size:8.5pt;color:#666;margin-bottom:2mm}"
    ".rp .passage{font-size:20pt;line-height:1.45;margin:0 0 1mm}"
    ".rp .tl{font-size:10pt;font-style:italic;color:#333;margin:0 0 2.5mm}"
    ".rp .il{display:flex;flex-wrap:wrap;gap:2.5mm 5mm;margin:0 0 2.5mm}"
    ".rp .iw{min-width:16mm;max-width:60mm;page-break-inside:avoid;break-inside:avoid}"
    ".rp .iw .w{font-size:16pt;line-height:1.35;border-bottom:0.3mm solid #bbb}"
    ".rp .iw.new .w{border-bottom:0.5mm dashed #c60}"
    ".rp .iw .g{font-size:8.5pt;color:#333;padding-top:0.8mm;direction:ltr;text-align:left}"
    ".rp .iw .tag{font-size:7pt;color:#c60;letter-spacing:0.3pt;direction:ltr;text-align:left}"
    ".rp .tr{font-size:10.5pt;margin:0 0 1.5mm}"
    ".rp .beyond{font-size:8.5pt;color:#555;margin:0 0 1mm}"
    ".rp .ed{font-size:7.5pt;color:#888;line-height:1.35}"
    ".key-note{font-size:9pt;color:#444;border:0.3mm solid #ccc;padding:2mm 3mm;"
    "margin:0 0 5mm}"
    ".cite{font-size:7.5pt;color:#777;margin-top:3mm;line-height:1.4}"
)


def _section(script: dict, p: Passage, total: int) -> str:
    font = escape(script["font"])
    rtl = script["direction"] == "rtl"
    d = ' dir="rtl"' if rtl else ""
    align = ";text-align:right" if rtl else ""
    cells = []
    for w in p.words:
        cls = "iw new" if w.new else "iw"
        tag = '<div class="tag">new word</div>' if w.new else ""
        cells.append(
            f'<div class="{cls}"><div class="w" style="font-family:{font}">{escape(w.form)}'
            f'</div><div class="g">{escape(w.gloss)}</div>{tag}</div>'
        )
    beyond = outside_inventory(script, p.text)
    beyond_html = (
        '<div class="beyond">Beyond the letter sheet (in new words): '
        f'<span style="font-family:{font}">{escape(" ".join(beyond))}</span></div>'
        if beyond
        else ""
    )
    known = len(p.words) - p.new_words
    return (
        '<section class="rp">'
        f"<h2>Passage {p.grade} of {total}: {escape(p.source)}</h2>"
        f'<div class="rmeta">{escape(STAGE_LABEL[p.stage])} &middot; {len(p.words)} words, '
        f"{known} in the word list, {p.new_words} new</div>"
        f'<div class="passage"{d} style="font-family:{font}{align}">{escape(p.text)}</div>'
        f'<div class="tl"><b>Transliteration:</b> {escape(p.translit)}</div>'
        f'<div class="il"{d}>{"".join(cells)}</div>'
        f'<div class="tr"><b>Translation:</b> {escape(p.translation)}</div>'
        f"{beyond_html}"
        f'<div class="ed">Edition: {escape(p.edition)}<br>'
        f"Public domain: {escape(p.public_domain_note)}</div>"
        "</section>"
    )


def sheet(script_id: str) -> str:
    """The reading sheet of one script as an HTML page (A4; `paper.apply` for Letter).

    Raises:
        ValueError: If the script has no reading passages.
    """
    script = scripts.load(script_id)
    ps = passages(script_id)
    if not ps:
        raise ValueError(f"{script_id} has no reading passages")
    name = script["name"]
    intro = (
        f"<h1>{escape(name)} reading passages</h1>"
        f'<div class="sub">{len(ps)} short passages from the founding texts, easiest first. '
        "Read each one aloud: the passage, the transliteration, then word by word with the "
        "gloss, then the translation. Cover the gloss and read again.</div>"
        '<div class="key-note">Words with a dashed underline, marked <i>new word</i>, are '
        f"not in the {escape(name)} word list "
        f'(<a href="{escape(script_id)}-vocabulary.html">{escape(script_id)}-vocabulary.html'
        "</a>); learn them from the gloss. The first passage is read in the passages week of "
        f"the study plan (week {plan.STABILIZE_WEEKS}), beside the word list; the others in "
        "spaced review after it.</div>"
    )
    body = "".join(_section(script, p, len(ps)) for p in ps)
    standard = script.get("translit_system") or "not recorded in the data file"
    cite = (
        '<div class="cite">'
        f"<div>Transliteration standard of the data file: {escape(standard)}.</div>"
        f"<div>Words are compared with the word list after {escape(vocabulary.NORMALIZATION)}."
        "</div>"
        "<div>Passages: <code>reading_passages.json</code> (hand-script.reading-passages/1).</div>"
        "</div>"
    )
    return sheets._page(
        f"{name} reading passages",
        intro + body + cite,
        script["direction"],
        script["font"],
        CSS_EXTRA,
    )
