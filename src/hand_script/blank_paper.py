"""Blank ruled guide paper: `hand-script paper SCRIPT`.

One printable page of empty ruled lines in the ruling geometry that `scripts.json`
records for the script (`four-line`, `abjad-rtl`, `head-line` or `square-grid`), with no
model text: the learner writes a diary line or a word from the log on it. The lines are
the same drawings `practice.render_ruling_svg` gives the practice sheets, so the guide
lines match the sheets the learner already traces on. A right-to-left script
(`direction` `rtl` in `scripts.json`) gets a right-to-left page.

The page is the A4 default; `paper.apply` retargets it to US Letter. `capacity` is the
number of lines that fit one page of the chosen paper and `--lines` may ask for fewer.
The page is deterministic: the same script, line count and paper give the same bytes.
"""

from __future__ import annotations

import html

from hand_script import paper
from hand_script.compare import resolve_script_id
from hand_script.practice import _SHEET_CSS, render_ruling_svg
from hand_script.scripts import ScriptCatalog, ScriptSpec, load_script_catalog

BOXES_PER_ROW = 10
# viewBox (width, height) of one drawn line in `practice.render_ruling_svg`, label-free.
_VIEWBOX_SQUARE = (BOXES_PER_ROW * 56 + (BOXES_PER_ROW - 1) * 6, 58)
_VIEWBOX_LINE = (680, 56)
HEADER_MM = 26.0  # title, meta strip and rules above the first line, with a safety margin
LINE_GAP_MM = 2.2  # the 4px margin above and below each `.ruling-wrap`

_PAPER_CSS = """
.paper-lines { margin: 0; }
.paper-line { break-inside: avoid; }
/* the page may be right-to-left; the drawn ruling and its cue keep their own geometry */
svg.ruling { direction: ltr; }
"""


def line_height_mm(ruling: str, paper_id: str | paper.Paper = paper.DEFAULT) -> float:
    """Printed height of one ruled line of `ruling` on the paper, in millimetres."""
    box = _VIEWBOX_SQUARE if ruling == "square-grid" else _VIEWBOX_LINE
    p = paper.get(paper_id)
    return p.content_width * box[1] / box[0]


def capacity(ruling: str, paper_id: str | paper.Paper = paper.DEFAULT) -> int:
    """Lines of `ruling` that fit one page of the paper under the header."""
    p = paper.get(paper_id)
    pitch = line_height_mm(ruling, p) + LINE_GAP_MM
    return max(1, int((p.content_height - HEADER_MM) // pitch))


def resolve(script_id: str, catalog: ScriptCatalog | None = None) -> ScriptSpec:
    """The catalog entry for a script id (alphabet-file ids and aliases accepted).

    Raises:
        KeyError: If the id names no script.
    """
    cat = catalog or load_script_catalog()
    return cat.get_script(resolve_script_id(script_id, cat))


def render_paper(
    script_id: str,
    *,
    lines: int | None = None,
    paper_id: str | paper.Paper = paper.DEFAULT,
    catalog: ScriptCatalog | None = None,
) -> str:
    """The blank ruled page for a script: `lines` ruled lines (default: a full page).

    The page is written for A4; `paper.apply` sets the page rule for another paper, and
    `paper_id` here only decides the capacity and the default line count.

    Raises:
        KeyError: If the id names no script.
        ValueError: If `lines` is below 1 or more than fit one page of the paper.
    """
    spec = resolve(script_id, catalog)
    room = capacity(spec.ruling, paper_id)
    count = room if lines is None else lines
    if count < 1:
        raise ValueError("--lines must be at least 1")
    if count > room:
        raise ValueError(
            f"{count} lines do not fit one {paper.get(paper_id).name} page of "
            f"{spec.ruling} ruling (at most {room})"
        )
    direction = "rtl" if spec.direction == "rtl" else "ltr"
    title = f"Blank ruled paper: {spec.name}"
    row = (
        '<div class="ruling-wrap paper-line">'
        + render_ruling_svg(spec.ruling, boxes_per_row=BOXES_PER_ROW)
        + "</div>"
    )
    return (
        "<!DOCTYPE html>\n"
        f'<html lang="en" dir="{direction}">\n'
        "<head>\n"
        '  <meta charset="utf-8">\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"  <title>{html.escape(title)}</title>\n"
        f"  <style>{_SHEET_CSS}{_PAPER_CSS}</style>\n"
        "</head>\n"
        "<body>\n"
        "<main>\n"
        '  <header class="sheet-header">\n'
        f"    <h1>{html.escape(title)}</h1>\n"
        '    <div class="meta-strip">\n'
        f"      <span><strong>Ruling:</strong> {html.escape(spec.ruling)}</span>\n"
        f"      <span><strong>Direction:</strong> {html.escape(spec.direction)}</span>\n"
        f"      <span><strong>Lines:</strong> {count}</span>\n"
        "    </div>\n"
        "  </header>\n"
        f'  <div class="paper-lines">{row * count}</div>\n'
        "</main>\n"
        "</body>\n"
        "</html>\n"
    )
