"""Latin-alphabet hands: letter forms, pen angle, proportions, ductus and ruled sheets.

`data/hands.json` (`hand-script.hands/1`) describes italic, uncial, Carolingian
minuscule, English secretary hand and modern cursive. Each hand gives its pen angle,
its x-height, ascender and descender (in nib widths for broad-pen hands, in
x-heights for monoline cursive), its slant, and the ductus of every letter: numbered
strokes, each saying where the pen starts and which way it moves. A hand may list
the alphabet data files written in it (`scripts`: the italic hand writes `latin` and
`italian`), which `for_script` looks up. `hand_sheet` renders a printable A4
exemplar sheet whose guide lines are drawn to those proportions.
"""

from __future__ import annotations

import json
import math
from html import escape
from importlib import resources
from typing import Any

from hand_script import paper

EXPECTED_SCHEMA = "hand-script.hands/1"
UNITS = ("nib widths", "x-heights")
MEASURES = ("x_height", "ascender", "descender", "slant_deg")
PAGE_W = 186.0  # mm of ruled width inside A4 with 12 mm margins
ROW_GAP = 3.0  # mm between the descender line of one row and the ascender line of the next
PRACTICE_HEADING_MM = 10.0  # h2 line box plus its top and bottom margins


class HandError(ValueError):
    """Raised when `hands.json` breaks a structural or proportional invariant."""


def _range(entry: Any, ctx: str) -> dict:
    if not isinstance(entry, dict) or set(entry) != {"nominal", "range"}:
        raise HandError(f"{ctx}: must be {{'nominal': n, 'range': [lo, hi]}}")
    lo, hi = entry["range"]
    if not lo <= entry["nominal"] <= hi:
        raise HandError(f"{ctx}: nominal {entry['nominal']} outside range [{lo}, {hi}]")
    return entry


def validate(raw: dict) -> dict:
    """Check a decoded `hands.json` document and return it unchanged.

    Raises:
        HandError: On a wrong schema, duplicate ids or letters, a nominal value
            outside its range, a broad-pen hand without a pen angle, a letter
            without strokes, or an alphabet data file linked to two hands.
    """
    if raw.get("schema") != EXPECTED_SCHEMA:
        raise HandError(f"hands: unsupported schema {raw.get('schema')!r}")
    hands = raw.get("hands")
    if not isinstance(hands, list) or not hands:
        raise HandError("hands.hands must be a non-empty list")
    seen: set[str] = set()
    linked: dict[str, str] = {}  # alphabet data file id -> the hand it is written in
    for hand in hands:
        hid = hand.get("id")
        ctx = f"hands[{hid}]"
        if not hid or hid in seen:
            raise HandError(f"{ctx}: missing or duplicate id")
        seen.add(hid)
        for key in ("name", "period", "description", "tool", "font"):
            if not hand.get(key):
                raise HandError(f"{ctx}: missing {key}")
        if hand.get("unit") not in UNITS:
            raise HandError(f"{ctx}: unit must be one of {UNITS}")
        for key in MEASURES:
            _range(hand.get(key), f"{ctx}.{key}")
        angle = hand.get("pen_angle_deg")
        if hand["unit"] == "nib widths":
            if angle is None:
                raise HandError(f"{ctx}: a broad-pen hand needs a pen angle")
            _range(angle, f"{ctx}.pen_angle_deg")
            if not 0 <= angle["range"][0] <= angle["range"][1] <= 90:
                raise HandError(f"{ctx}: pen angle must lie between 0 and 90 degrees")
        elif angle is not None:
            raise HandError(f"{ctx}: a monoline hand has no pen angle")
        if not hand.get("sources"):
            raise HandError(f"{ctx}: cite at least one source")
        written = hand.get("scripts", [])
        if not isinstance(written, list) or not all(isinstance(s, str) and s for s in written):
            raise HandError(f"{ctx}: scripts must be a list of alphabet data file ids")
        for sid in written:
            if sid in linked:
                raise HandError(f"{ctx}: script {sid!r} is already written in {linked[sid]!r}")
            linked[sid] = hid
        if not isinstance(hand.get("scale_mm"), int | float) or hand["scale_mm"] <= 0:
            raise HandError(f"{ctx}: scale_mm must be positive")
        letters = hand.get("letters") or []
        if not letters:
            raise HandError(f"{ctx}: no letters")
        chars = [x["letter"] for x in letters]
        if len(chars) != len(set(chars)):
            raise HandError(f"{ctx}: duplicate letters")
        for x in letters:
            if not x.get("form") or not x.get("strokes"):
                raise HandError(f"{ctx}.{x['letter']}: needs a form and strokes")
            if not all(isinstance(s, str) and s.strip() for s in x["strokes"]):
                raise HandError(f"{ctx}.{x['letter']}: empty stroke")
        copy = hand.get("copy") or {}
        for key in ("source", "edition", "text", "gloss"):
            if not copy.get(key):
                raise HandError(f"{ctx}.copy: missing {key}")
    return raw


def load_hands() -> dict:
    """Load and validate the packaged `hands.json`."""
    text = resources.files("hand_script.data").joinpath("hands.json").read_text(encoding="utf-8")
    return validate(json.loads(text))


def get_hand(hand_id: str, doc: dict | None = None) -> dict:
    """Return one hand by id.

    Raises:
        KeyError: If no hand has that id.
    """
    doc = doc or load_hands()
    for hand in doc["hands"]:
        if hand["id"] == hand_id:
            return hand
    ids = ", ".join(h["id"] for h in doc["hands"])
    raise KeyError(f"unknown hand {hand_id!r}; available: {ids}")


def for_script(script_id: str, doc: dict | None = None) -> dict | None:
    """The hand an alphabet data file is written in (its id in a hand's `scripts`), or None.

    The italic (chancery) hand writes both `latin` and `italian`; other files have none.
    """
    doc = doc or load_hands()
    for hand in doc["hands"]:
        if script_id in hand.get("scripts", []):
            return hand
    return None


def line_offsets(hand: dict) -> dict[str, float]:
    """Distances in mm from the ascender line down to each guide line of one row.

    One unit is `scale_mm`: one nib width for broad-pen hands, one x-height for
    monoline cursive. Nominal proportions are used.
    """
    u = hand["scale_mm"]
    asc = hand["ascender"]["nominal"] * u
    x = hand["x_height"]["nominal"] * u
    desc = hand["descender"]["nominal"] * u
    return {"ascender": 0.0, "waist": asc, "base": asc + x, "descender": asc + x + desc}


HEADING_MM = 20.0  # height reserved on a page for the section heading and caption


def _f(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".")


<<<<<<< HEAD
def ruled_rows(
    hand: dict, rows: int, texts: list[str] | None = None, paper_size: str | paper.Paper = "a4"
) -> str:
||||||| e4eb9e1
def ruled_rows(hand: dict, rows: int, texts: list[str] | None = None) -> str:
=======
def rows_per_page(hand: dict, paper_size: str | paper.Paper = "a4") -> int:
    """Most ruled rows of `hand` that fit on one printed page beside a heading."""
    row_h = line_offsets(hand)["descender"] + ROW_GAP
    return max(1, int((paper.get(paper_size).content_height - HEADING_MM) // row_h))


def ruled_rows(
    hand: dict, rows: int, texts: list[str] | None = None, paper_size: str | paper.Paper = "a4"
) -> str:
>>>>>>> origin/main
    """SVG of `rows` ruled rows at the hand's proportions, in millimetres.

    Every row has the ascender line, waistline, baseline and descender line, slant
    guides at the hand's nominal slant every 12 mm, and, for broad-pen hands, a
<<<<<<< HEAD
    pen-angle mark in the left margin. ``texts`` remains accepted for API compatibility,
    but is deliberately not rendered: an unavailable specialty font must never turn an
    ordinary fallback face into a copying model.
||||||| e4eb9e1
    pen-angle mark in the left margin. `texts[i]`, if given, is printed as a light
    model on row `i` (see `wrap`).
=======
    pen-angle mark in the left margin. ``texts`` remains accepted for API compatibility,
    but is deliberately not rendered: an unavailable specialty font must never turn an
    ordinary fallback face into a copying model. More rows than fit on one page are
    split into page-sized blocks, each its own SVG, separated by a page break.
>>>>>>> origin/main
    """
    off = line_offsets(hand)
    row_h = off["descender"] + ROW_GAP
    page = paper.get(paper_size)
    per_page = rows_per_page(hand, page)
    if rows > per_page:
        blocks = [
            ruled_rows(hand, min(per_page, rows - first), paper_size=page)
            for first in range(0, rows, per_page)
        ]
        return '<div class="page-break"></div>'.join(blocks)
    height = rows * row_h
    page = paper.get(paper_size)
    if height > page.content_height:
        raise ValueError(f"{rows} rows do not fit on a {page.name} page at {hand['name']} scale")
    slant = math.tan(math.radians(hand["slant_deg"]["nominal"]))
    parts = [
        f'<svg class="hand-rows" width="{_f(PAGE_W)}mm" height="{_f(height)}mm" '
        f'viewBox="0 0 {_f(PAGE_W)} {_f(height)}" xmlns="http://www.w3.org/2000/svg" '
        f'role="img" aria-label="{escape(hand["name"])} guide lines">'
    ]
    angle = hand.get("pen_angle_deg")
    for r in range(rows):
        top = r * row_h
        y = {k: top + v for k, v in off.items()}
        for k, style in (
            ("ascender", 'stroke="#9bd" stroke-width="0.15"'),
            ("waist", 'stroke="#9bd" stroke-width="0.2" stroke-dasharray="1,0.8"'),
            ("base", 'stroke="#47a" stroke-width="0.35"'),
            ("descender", 'stroke="#9bd" stroke-width="0.15"'),
        ):
            parts.append(
                f'<line class="g-{k}" x1="0" y1="{_f(y[k])}" x2="{_f(PAGE_W)}" '
                f'y2="{_f(y[k])}" {style}/>'
            )
        dx = (y["base"] - y["ascender"]) * slant
        for x0 in range(12, int(PAGE_W) - 4, 12):
            parts.append(
                f'<line class="g-slant" x1="{_f(x0)}" y1="{_f(y["base"])}" '
                f'x2="{_f(x0 + dx)}" y2="{_f(y["ascender"])}" stroke="#ddd" stroke-width="0.15"/>'
            )
        if angle is not None:
            a = math.radians(angle["nominal"])
            length = hand["scale_mm"] * 2
            x1, y1 = 2.0, y["base"]
            parts.append(
                f'<line class="g-pen" x1="{_f(x1)}" y1="{_f(y1)}" '
                f'x2="{_f(x1 + length * math.cos(a))}" y2="{_f(y1 - length * math.sin(a))}" '
                f'stroke="#c66" stroke-width="0.35"/>'
            )
    parts.append("</svg>")
    return "".join(parts)


def font_size(hand: dict) -> float:
    """Model-text font size in mm, so that a typical x-height (0.48 em) fills the band."""
    off = line_offsets(hand)
    return (off["base"] - off["waist"]) / 0.48


def wrap(hand: dict, text: str) -> list[str]:
    """Split `text` into model rows that fit the ruled width at the hand's scale.

    A " / " marks a verse line break and always starts a new row. Widths are
    estimated at half an em per character, so the split is deterministic.
    """
    per_row = max(8, int((PAGE_W - 10) / (font_size(hand) * 0.5)))
    rows: list[str] = []
    for verse in text.split(" / "):
        line = ""
        for word in verse.split():
            if line and len(line) + 1 + len(word) > per_row:
                rows.append(line)
                line = word
            else:
                line = f"{line} {word}" if line else word
        rows.append(line)
    return rows


def nib_ladder(hand: dict) -> str:
    """SVG ladder of nib-width squares, stepped left and right, to set the x-height.

    Broad-pen hands only: the ladder has one square per nib width of the nominal
    x-height (a half square for a half unit), with the ascender and descender
    measured off beside it. Monoline hands return an empty string.
    """
    if hand.get("pen_angle_deg") is None:
        return ""
    u = hand["scale_mm"]
    off = line_offsets(hand)
    w = u * 4 + 30
    parts = [
        f'<svg class="nib-ladder" width="{_f(w)}mm" height="{_f(off["descender"])}mm" '
        f'viewBox="0 0 {_f(w)} {_f(off["descender"])}" xmlns="http://www.w3.org/2000/svg" '
        f'role="img" aria-label="nib-width ladder">'
    ]
    zones = (("ascender", off["ascender"]), ("x_height", off["waist"]), ("descender", off["base"]))
    for key, start in zones:
        n = hand[key]["nominal"]
        y, i = start, 0
        while n > 1e-9:
            h = min(1.0, n) * u
            x = u if i % 2 else 0.0
            parts.append(
                f'<rect x="{_f(x)}" y="{_f(y)}" width="{_f(u)}" height="{_f(h)}" fill="#333"/>'
            )
            y += h
            n -= 1.0
            i += 1
    for k in ("ascender", "waist", "base", "descender"):
        parts.append(
            f'<line x1="0" y1="{_f(off[k])}" x2="{_f(w)}" y2="{_f(off[k])}" '
            'stroke="#9bd" stroke-width="0.15"/>'
        )
    labels = (
        ("x_height", off["waist"], off["base"]),
        ("ascender", off["ascender"], off["waist"]),
        ("descender", off["base"], off["descender"]),
    )
    for key, a, b in labels:
        parts.append(
            f'<text x="{_f(u * 2 + 2)}" y="{_f((a + b) / 2 + 1)}" font-size="3" fill="#555">'
            f"{escape(key.replace('_', '-'))} {_f(hand[key]['nominal'])}</text>"
        )
    parts.append("</svg>")
    return "".join(parts)


def _measure(m: dict, unit: str) -> str:
    lo, hi = m["range"]
    span = f" (range {_f(lo)}-{_f(hi)})" if lo != hi else ""
    if m["nominal"] == 1 and unit.endswith("s"):
        unit = unit[:-1]  # "1 nib width", "1 x-height"
    return f"{_f(m['nominal'])} {unit}{span}"


def spec_rows(hand: dict) -> list[tuple[str, str]]:
    """The hand's specification as (label, value) pairs, for text and HTML output."""
    angle = hand.get("pen_angle_deg")
    unit = hand["unit"]
    rows = [
        ("Period", hand["period"]),
        ("Tool", hand["tool"]),
        ("Pen angle", _measure(angle, "degrees") if angle else "none (monoline)"),
        ("x-height", _measure(hand["x_height"], unit)),
        ("Ascender", _measure(hand["ascender"], unit) + " above the waistline"),
        ("Descender", _measure(hand["descender"], unit) + " below the baseline"),
        ("Slant", _measure(hand["slant_deg"], "degrees from vertical")),
        (
            "Sheet scale",
            f"1 {unit[:-1] if unit.endswith('s') else unit} = {_f(hand['scale_mm'])} mm",
        ),
    ]
    return rows


def format_hand(hand: dict, ductus: bool = True) -> str:
    """Plain-text summary of one hand, optionally with the ductus of every letter."""
    lines = [f"{hand['name']} [{hand['id']}]", f"  {hand['description']}"]
    lines += [f"  {k}: {v}" for k, v in spec_rows(hand)]
    lines += [f"  Source: {s}" for s in hand["sources"]]
    if ductus:
        for x in hand["letters"]:
            lines.append(f"  {x['letter']}  {x['form']}")
            lines += [f"       {i}. {s}" for i, s in enumerate(x["strokes"], 1)]
    c = hand["copy"]
    lines.append(f"  Copy: {c['text']}  ({c['source']})")
    return "\n".join(lines)


CSS = """
@page { size: A4; margin: 12mm; }
* { box-sizing: border-box; }
body { font-family: Helvetica, Arial, FALLBACK_FONTS, sans-serif; color: #222; margin: 0; }
h1 { font-size: 16pt; margin: 0 0 1mm; }
h2 { font-size: 11pt; margin: 4mm 0 1mm; }
.sub { font-size: 9pt; color: #555; margin-bottom: 2mm; }
.top { display: flex; gap: 6mm; align-items: flex-start; }
table.spec { font-size: 8.5pt; border-collapse: collapse; }
table.spec th { text-align: left; padding-right: 3mm; color: #666; font-weight: normal; }
.src { font-size: 7.5pt; color: #888; }
.ductus { columns: 2; column-gap: 6mm; font-size: 8pt; line-height: 1.25; }
.ductus div { break-inside: avoid; margin-bottom: 1.5mm; }
.ductus b { font-size: 13pt; margin-right: 1mm; font-style: normal; }
.page-break { page-break-after: always; break-after: page; height: 0; }
.ductus ol { margin: 0 0 0 4mm; padding: 0; }
.copy { page-break-inside: avoid; }
.gloss { font-size: 8pt; color: #888; font-style: italic; }
.ed { font-size: 7pt; color: #999; }
.rows { page-break-before: always; }
"""
CSS = paper.page_css(CSS)


def hand_sheet(hand: dict, rows: int = 6, paper_size: str | paper.Paper = "a4") -> str:
    """Printable A4 exemplar sheet for one hand.

    Page 1: specification, nib ladder, letter-form and ductus table. Page 2: the
    copy passage on a ruled model row, then `rows` blank ruled rows, all drawn to
    the hand's nominal proportions with slant and pen-angle guides.
    """
    spec = "".join(f"<tr><th>{escape(k)}</th><td>{escape(v)}</td></tr>" for k, v in spec_rows(hand))
    sources = "".join(f'<div class="src">{escape(s)}</div>' for s in hand["sources"])
    ductus = "".join(
        f'<div><b class="label">{escape(x["letter"])}</b> {escape(x["form"])}<ol>'
        + "".join(f"<li>{escape(s)}</li>" for s in x["strokes"])
        + "</ol></div>"
        for x in hand["letters"]
    )
    c = hand["copy"]
    model = wrap(hand, c["text"])
<<<<<<< HEAD
    # The named historical-hand fonts are optional local fonts.  Ordinary
    # browser fallbacks are useful for labels but must never masquerade as a
    # copyable exemplar of a secretary, uncial, or chancery form.
    page = paper.get(paper_size)
    row_height = line_offsets(hand)["descender"] + ROW_GAP
    max_rows = max(1, int((page.content_height - PRACTICE_HEADING_MM) / row_height))
    practice = "".join(
        f'<section class="rows"><h2>Practice rows'
        f"{f' {first + 1}-{min(first + max_rows, rows)}' if rows > max_rows else ''}</h2>"
        f"{ruled_rows(hand, min(max_rows, rows - first), paper_size=page)}</section>"
        for first in range(0, rows, max_rows)
||||||| e4eb9e1
    # The named historical-hand fonts are optional local fonts.  Ordinary
    # browser fallbacks are useful for labels but must never masquerade as a
    # copyable exemplar of a secretary, uncial, or chancery form.
    max_rows = max(1, int(245 / (line_offsets(hand)["descender"] + ROW_GAP)))
    practice = "".join(
        f'<section class="rows"><h2>Practice rows {first + 1}-{min(first + max_rows, rows)}</h2>'
        f"{ruled_rows(hand, min(max_rows, rows - first))}</section>"
        for first in range(0, rows, max_rows)
=======
    per_page = rows_per_page(hand, paper_size)
    practice = '<div class="page-break"></div>'.join(
        f'<section class="rows"><h2>Practice rows {first + 1}-{min(first + per_page, rows)}</h2>'
        f"{ruled_rows(hand, min(per_page, rows - first), paper_size=paper_size)}</section>"
        for first in range(0, rows, per_page)
>>>>>>> origin/main
    )
    body = (
        f"<h1>{escape(hand['name'])}</h1>"
        f'<div class="sub">{escape(hand["description"])}</div>'
        f'<div class="top"><div><table class="spec">{spec}</table>{sources}</div>'
        f"{nib_ladder(hand)}</div>"
        f"<h2>Letter forms and ductus</h2>"
<<<<<<< HEAD
        f'<div class="sub">Strokes in writing order. Letter glyphs and passage text are labels, '
        f"not copying models: ordinary font fallback may not reproduce this historical hand. "
        f"Follow the cited form descriptions and ductus on the blank ruled lines. Lines: ascender "
        f"line, waistline, baseline, descender line.</div>"
        f'<div class="sub"><b>Letter labels are not copying models.</b> Their appearance may '
        f"fall back to an ordinary browser font; follow the cited stroke descriptions.</div>"
||||||| e4eb9e1
        f'<div class="sub">Strokes in writing order. Lines: ascender line, waistline, '
        f"baseline, descender line.</div>"
        f'<div class="sub"><b>Letter labels are not copying models.</b> Their appearance may '
        f"fall back to an ordinary browser font; follow the cited stroke descriptions.</div>"
=======
        f'<div class="sub">Strokes in writing order. Letter labels are not copying models; '
        f"they are shown in a neutral face, never as copying models, because ordinary fonts "
        f"do not reproduce this historical hand. "
        f"Follow the cited form descriptions and ductus on the blank ruled lines. Lines: ascender "
        f"line, waistline, baseline, descender line.</div>"
>>>>>>> origin/main
        f'<div class="ductus">{ductus}</div>'
        f'<section class="rows"><h2>Copy: {escape(c["source"])}</h2>'
<<<<<<< HEAD
        f'<div class="copy"><div class="sub">The passage below is a text label, not a letterform '
        f"model. Use the cited exemplar and ductus above.</div>"
        f'<div class="reference-text">{escape(c["text"])}</div>'
        f"{ruled_rows(hand, len(model), paper_size=paper_size)}"
||||||| e4eb9e1
        f'<div class="copy"><div class="sub">The passage below is a text label, not a letterform '
        f"model. Use the cited exemplar and ductus above.</div>{ruled_rows(hand, len(model))}"
        f'<div class="copy-text">{escape(c["text"])}</div>'
=======
        f'<div class="copy"><div class="reference-text">{escape(c["text"])}</div>'
        f"{ruled_rows(hand, len(model), paper_size=paper_size)}"
>>>>>>> origin/main
        f'<div class="gloss">{escape(c["gloss"])}</div>'
        f'<div class="ed">{escape(c["edition"])}</div></div>'
        f"</section>{practice}"
    )
    html = (
        "<!doctype html>\n"
        f'<html lang="en"><head><meta charset="utf-8"><title>{escape(hand["name"])} '
        f"hand sheet</title><style>{CSS}</style></head><body>{body}</body></html>\n"
    )
    return paper.apply(html, page)
