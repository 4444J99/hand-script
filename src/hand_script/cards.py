"""Printable letter flashcards: `hand-script cards SCRIPT`.

Cut-and-use cards built from one alphabet data file's main `letters` table, with no new
data: the front carries the letter (capital and small form where the script has both); the
back carries its name, transliteration (under the standard the file names), sound and
formation note, exactly as the data file records them.

Layout. A page is a grid of `COLUMNS` x `ROWS` cards, each `CARD_HEIGHT_MM` tall. Fronts and
backs alternate page by page: front page 1, back page 1, front page 2, and so on, so one
duplex print (flip on the long edge) puts every back behind its front. The backs of one page
mirror the columns of its fronts, because turning the sheet over swaps left and right: the
card at row r, column c of a front page has its back at row r, column `COLUMNS - 1 - c` of
the next page. A right-to-left script (`direction` `rtl`) fills each front row from the
right, so the first letter of the alphabet sits at the right of the first row, as the script
is read; the backs mirror that. Every card carries `data-card`, `data-side`, `data-row` and
`data-col` (physical column, counted from the left) so the pairing can be checked.

The page is the A4 default; `paper.apply` retargets it to US Letter. Both papers give the
same grid, so the same cards fall on the same cells at either size. The page is
deterministic: the same script gives the same bytes.
"""

from __future__ import annotations

import html
import math
from typing import Any

from hand_script import paper, scripts

COLUMNS = 2
ROWS = 4
PER_PAGE = COLUMNS * ROWS
CARD_HEIGHT_MM = 58.0
CAPTION_MM = 9.0  # the one-line caption above each page's grid
LONG_NOTE = 300  # a formation note longer than this is set smaller to stay on its card

_CSS = (
    """\
@page { size: A4; margin: 12mm; }
* { box-sizing: border-box; }
body { margin: 0; background: #ffffff; color: #181818;
  font-family: "Noto Serif", "Iowan Old Style", "Palatino Linotype", Georgia, FALLBACK_FONTS,
    serif;
  font-size: 9pt; line-height: 1.3; }
.cards-page { break-inside: avoid; break-after: page; }
.cards-page:last-child { break-after: auto; }
.cards-caption { height: """
    + f"{CAPTION_MM:g}"
    + """mm; margin: 0; padding-top: 2mm; font-size: 8pt; color: #555555; }
.cards-grid { display: grid; direction: ltr; grid-template-columns: repeat("""
    + f"{COLUMNS}"
    + """, 1fr);
  grid-template-rows: repeat("""
    + f"{ROWS}"
    + """, """
    + f"{CARD_HEIGHT_MM:g}"
    + """mm); }
.card { border: 0.3mm dashed #888888; padding: 4mm 5mm; overflow: hidden; }
.card-front { display: flex; flex-direction: column; align-items: center;
  justify-content: center; }
.card-glyph { font-size: 54pt; line-height: 1.2; }
.card-count { font-size: 8pt; color: #555555; }
.card-back .card-name { font-size: 15pt; font-weight: 700; margin: 0 0 1mm; }
.card-back p { margin: 0 0 1.2mm; }
.card-back .card-label { font-size: 7.5pt; color: #555555; text-transform: uppercase; }
.card-back.long { font-size: 7.5pt; line-height: 1.25; }
"""
)
CSS = paper.page_css(_CSS)


def _text(letter: dict[str, Any], *keys: str) -> str:
    for key in keys:
        value = letter.get(key)
        if value not in (None, ""):
            return str(value)
    return ""


def _face(letter: dict[str, Any]) -> str:
    """The text on a card front: capital and small form where the script has both."""
    upper, lower = str(letter.get("upper", "")), str(letter["lower"])
    return f"{upper} {lower}" if upper and upper != lower else lower


def front_column(index: int, rtl: bool) -> int:
    """Physical column (from the left) of card `index` (0-based) on its front page."""
    slot = index % COLUMNS
    return COLUMNS - 1 - slot if rtl else slot


def back_column(index: int, rtl: bool) -> int:
    """Physical column of card `index` on its back page: the front column, mirrored."""
    return COLUMNS - 1 - front_column(index, rtl)


def pages_needed(count: int) -> int:
    """Pairs of pages (fronts, backs) that `count` cards take."""
    return math.ceil(count / PER_PAGE)


def _cell(side: str, number: int, row: int, col: int, body: str, extra: str = "") -> str:
    return (
        f'<div class="card card-{side}{extra}" data-card="{number}" data-side="{side}" '
        f'data-row="{row}" data-col="{col}" '
        f'style="grid-row: {row + 1}; grid-column: {col + 1}">{body}</div>'
    )


def _front(letter: dict[str, Any], number: int, total: int, font: str, rtl: bool) -> str:
    direction = "rtl" if rtl else "ltr"
    return (
        f'<div class="card-glyph" dir="{direction}" lang="und" '
        f'style="font-family: {html.escape(font)}"><bdi>{html.escape(_face(letter))}</bdi></div>'
        f'<div class="card-count">{number} / {total}</div>'
    )


def _runs(value: str) -> str:
    """Escaped text, each run of another script set in a font stack that covers it."""
    out: list[str] = []
    buf = ""
    key: str | None = None

    def flush() -> None:
        nonlocal buf
        if not buf:
            return
        if key is None:
            out.append(html.escape(buf))
        else:
            stack = ", ".join(f"'{f}'" for f in paper.SCRIPT_FONTS[key])
            out.append(
                f'<span style="font-family: {html.escape(stack)}, serif">{html.escape(buf)}</span>'
            )
        buf = ""

    for ch in value:
        k = paper.script_of(ch)
        if k != key:
            flush()
            key = k
        buf += ch
    flush()
    return "".join(out)


def _back(letter: dict[str, Any]) -> tuple[str, bool]:
    note = _text(letter, "formation", "stroke_order")
    fields = (
        ("Transliteration", _text(letter, "translit", "reading")),
        ("Sound", _text(letter, "sound")),
        ("Formation", note),
    )
    body = [f'<p class="card-name">{html.escape(_text(letter, "name"))}</p>']
    for label, value in fields:
        if value:
            body.append(f'<p><span class="card-label">{label}</span><br>{_runs(value)}</p>')
    return "".join(body), len(note) > LONG_NOTE


def render_cards(script_id: str) -> str:
    """The card pages for one alphabet data file, fronts and backs alternating.

    Raises:
        KeyError: If no alphabet data file has the id.
    """
    data = scripts.load(script_id)
    letters: list[dict[str, Any]] = data["letters"]
    rtl = data["direction"] == "rtl"
    font = str(data["font"])
    total = len(letters)
    name = str(data["name"])
    pages: list[str] = []
    for page in range(pages_needed(total)):
        chunk = list(enumerate(letters[page * PER_PAGE : (page + 1) * PER_PAGE]))
        fronts: list[str] = []
        backs: list[str] = []
        for slot, letter in chunk:
            index = page * PER_PAGE + slot
            number = index + 1
            row = slot // COLUMNS
            fronts.append(
                _cell(
                    "front",
                    number,
                    row,
                    front_column(slot, rtl),
                    _front(letter, number, total, font, rtl),
                )
            )
            text, long_note = _back(letter)
            backs.append(
                _cell("back", number, row, back_column(slot, rtl), text, " long" * long_note)
            )
        first, last = page * PER_PAGE + 1, page * PER_PAGE + len(chunk)
        for side, cells, hint in (
            ("Fronts", fronts, "print duplex, flip on the long edge"),
            ("Backs", backs, "columns mirrored to sit behind the fronts"),
        ):
            pages.append(
                '<section class="cards-page">'
                f'<p class="cards-caption">{html.escape(name)} cards {first}-{last} of {total}: '
                f"{side.lower()} ({hint})</p>"
                f'<div class="cards-grid">{"".join(cells)}</div></section>'
            )
    title = f"Letter cards: {name}"
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '  <meta charset="utf-8">\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"  <title>{html.escape(title)}</title>\n"
        f"  <style>{CSS}</style>\n"
        "</head>\n"
        "<body>\n" + "\n".join(pages) + "\n</body>\n</html>\n"
    )
