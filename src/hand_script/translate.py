"""Gloss-it-yourself translation sheets: three graded stages per glossed passage.

For each founding-text copy line of an alphabet data file that carries a
word-for-word gloss (`words`), the sheet prints three pages:

1. **Gloss it yourself** - the passage word by word, each word over a blank
   gloss line, then ruled lines for a free translation.
2. **With hints** - the same, each blank replaced by a first-letter hint for its
   gloss, plus a small vocabulary box (the word meanings in alphabetical order)
   and the transliteration.
3. **Answer key** - the full interlinear gloss, transliteration, translation,
   source, cited edition, and the transliteration standard of the data file.

Everything is a pure function of the data file, so output is byte-deterministic.
No forms or readings are added here; every string comes from the data files.
"""

from __future__ import annotations

import re
from html import escape

from . import sheets

NO_EDITION = "no edition recorded in the data file"
NO_TRANSLIT = "(no transliteration recorded for this line)"
TRANSLATION_LINES = 3

_WORD = re.compile(r"\w+")


def glossed_lines(script: dict) -> list[dict]:
    """The script's `copy_lines` that carry a word-for-word gloss, in file order."""
    return [c for c in script.get("copy_lines", []) if c.get("words")]


def first_letter_hint(gloss: str) -> str:
    """Keep the first character of every word in `gloss`; blank the rest with underscores.

    Spacing and punctuation are kept so the shape of the answer shows:
    ``"wrath (accusative)"`` becomes ``"w____ (a_________)"``.
    """
    return _WORD.sub(lambda m: m.group(0)[0] + "_" * (len(m.group(0)) - 1), gloss)


def vocabulary(words: list[dict]) -> list[str]:
    """Distinct word meanings exactly as glossed, sorted case-insensitively.

    Alphabetical order keeps the box from giving away which meaning goes with which word.
    """
    seen: dict[str, str] = {}
    for w in words:
        seen.setdefault(w["g"].casefold(), w["g"])
    return [seen[k] for k in sorted(seen)]


def _interlinear(script: dict, words: list[dict], stage: int) -> str:
    font = escape(script["font"])
    cells = []
    for w in words:
        if stage == 1:
            slot = '<div class="g blank"></div>'
        elif stage == 2:
            slot = f'<div class="g hint">{escape(first_letter_hint(w["g"]))}</div>'
        else:
            slot = f'<div class="g">{escape(w["g"])}</div>'
        cells.append(
            f'<div class="iw"><div class="w" style="font-family:{font}">{escape(w["w"])}</div>'
            f"{slot}</div>"
        )
    return f'<div class="il" dir="{script["direction"]}">{"".join(cells)}</div>'


STAGE_TITLES = {
    1: "Stage 1 - gloss it yourself",
    2: "Stage 2 - with hints",
    3: "Stage 3 - answer key",
}
STAGE_NOTES = {
    1: "Write the English meaning of each word on the line under it, then a free "
    "translation of the whole line below. Use no help.",
    2: "Each line shows the first letter of every word of its gloss. The box lists the "
    "meanings in alphabetical order. Correct stage 1 in another colour.",
    3: "Check stages 1 and 2 against this key. Mark what you missed and redo the passage "
    "from stage 1 tomorrow.",
}


def stage_section(script: dict, line: dict, number: int, total: int, stage: int) -> str:
    """One printable page (an HTML ``<section>``) for `stage` of passage `number` of `total`."""
    words = line["words"]
    rtl = ";direction:rtl;text-align:right" if script["direction"] == "rtl" else ""
    parts = [
        f"<h1>{escape(script['name'])} - {escape(STAGE_TITLES[stage])}</h1>",
        f'<div class="sub">Passage {number} of {total} &middot; {escape(line["source"])} '
        f"&middot; {escape(STAGE_NOTES[stage])}</div>",
        f'<div class="passage" style="font-family:{escape(script["font"])}{rtl}">'
        f"{escape(line['text'])}</div>",
        _interlinear(script, words, stage),
    ]
    translit = line.get("translit") or NO_TRANSLIT
    if stage == 2:
        items = "".join(f"<li>{escape(v)}</li>" for v in vocabulary(words))
        parts.append(
            f'<div class="vocab"><b>Vocabulary</b><ul>{items}</ul></div>'
            f'<div class="tr-line"><b>Transliteration:</b> <i>{escape(translit)}</i></div>'
        )
    if stage < 3:
        parts.append(
            '<h2>Translation</h2><div class="line"></div>'
            + '<div class="line"></div>' * (TRANSLATION_LINES - 1)
        )
    else:
        edition = line.get("edition") or NO_EDITION
        parts.append(
            '<div class="key">'
            f"<div><b>Transliteration:</b> <i>{escape(translit)}</i></div>"
            f"<div><b>Translation:</b> {escape(line['gloss'])}</div>"
            f"<div><b>Source:</b> {escape(line['source'])}</div>"
            f"<div><b>Edition:</b> {escape(edition)}</div>"
            f"<div><b>Transliteration standard:</b> "
            f"{escape(script.get('translit_system') or 'not recorded')}</div>"
            "</div>"
        )
    return f'<section class="tl">{"".join(parts)}</section>'


CSS_EXTRA = (
    ".tl{page-break-after:always}.tl:last-child{page-break-after:auto}"
    "h2{font-size:12pt;margin:5mm 0 1mm}"
    ".passage{font-size:20pt;margin:2mm 0 4mm}"
    ".il{display:flex;flex-wrap:wrap;gap:4mm 6mm}"
    ".iw{min-width:28mm;page-break-inside:avoid}"
    ".iw .w{font-size:18pt;line-height:1.4}"
    ".iw .g{font-size:9pt;color:#333;min-height:9mm;padding-top:1mm;direction:ltr;"
    "text-align:left}"
    ".iw .g.blank{border-bottom:0.35mm solid #47a}"
    ".iw .g.hint{font-family:Courier,'Noto Sans Mono',monospace;letter-spacing:0.5pt;"
    "border-bottom:0.35mm solid #47a}"
    ".vocab{margin-top:5mm;border:0.3mm solid #999;padding:2mm 3mm;font-size:9pt;"
    "display:inline-block;max-width:100%}"
    ".vocab ul{margin:1mm 0 0;padding:0;list-style:none;columns:3;column-gap:6mm}"
    ".tr-line{font-size:10pt;margin-top:3mm}"
    ".key{margin-top:5mm;font-size:10pt;line-height:1.6}"
)


def translate_sheet(script: dict, passage: int | None = None) -> str:
    """Render the three-stage translation sheet for `script` as one HTML document.

    Args:
        script: An alphabet data document (from `scripts.load`).
        passage: 1-based index into the glossed copy lines; all of them when None.

    Raises:
        ValueError: If the script has no glossed copy line, or `passage` is out of range.
    """
    lines = glossed_lines(script)
    if not lines:
        raise ValueError(f"{script['id']} has no copy line with a word-for-word gloss")
    total = len(lines)
    if passage is None:
        chosen = list(enumerate(lines, 1))
    elif 1 <= passage <= total:
        chosen = [(passage, lines[passage - 1])]
    else:
        raise ValueError(f"--passage must be between 1 and {total} for {script['id']}")
    body = "".join(
        stage_section(script, line, n, total, stage) for n, line in chosen for stage in (1, 2, 3)
    )
    title = f"{script['name']} translation practice"
    if passage is not None:
        title += f" - passage {passage}"
    return sheets._page(title, body, script["direction"], script["font"], CSS_EXTRA)
