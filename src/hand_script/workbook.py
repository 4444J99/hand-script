"""Printable workbook: one bound, print-ready HTML document per script.

A workbook is a fixed sequence of physical pages, each one ``<section class="page">``
sized to the printable area of the chosen paper, so the browser's *Save as PDF*
produces exactly one PDF page per section. Pages are laid out here, in Python, with
known heights in millimetres; nothing depends on the browser's own pagination.

Order of the book:

1. cover (page 1, a recto) with the contents and the sources;
2. letter chart: every letter and supplement letter as a tile;
3. stroke order: the script's ductus notes and, where the data records it, the
   stroke order or stroke count of each letter;
4. practice: one drill row per letter form (model, two light copies, blanks), the
   `forms` table if the script has one, then free pages in the script's ruling;
5. founding texts: for each copy line, the gloss on a verso (even page) facing
   the copy page on the recto (odd page);
6. recall test: write each letter from its name and sound, each line from its
   translation;
7. answer key, at the back.

Paper geometry follows ISO 216 (A4, 210 x 297 mm) and ANSI/ASME Y14.1 (US Letter,
8.5 x 11 in). Margins are mirrored for binding: the inner (gutter) margin is wider.
Output is a pure function of the script data, so it is byte-deterministic.
"""

from __future__ import annotations

import math
import unicodedata
from dataclasses import dataclass
from html import escape

from hand_script import paper as paper_fonts

from . import hands, scripts, sheets
from .founding import load_founding_texts
from .scripts import load_script_catalog
from .study_resources import load_study_resources

PT = 0.3528  # millimetres per typographic point


@dataclass(frozen=True)
class Paper:
    """A paper size with mirrored binding margins, all in millimetres."""

    id: str
    name: str
    standard: str
    width: float
    height: float
    top: float
    bottom: float
    inner: float
    outer: float

    @property
    def content_width(self) -> float:
        return self.width - self.inner - self.outer

    @property
    def content_height(self) -> float:
        return self.height - self.top - self.bottom


PAPERS: dict[str, Paper] = {
    "a4": Paper("a4", "A4", "ISO 216: 210 x 297 mm", 210, 297, 12, 12, 20, 12),
    "letter": Paper(
        "letter",
        "US Letter",
        "ANSI/ASME Y14.1: 8.5 x 11 in (215.9 x 279.4 mm)",
        215.9,
        279.4,
        12.7,
        12.7,
        19.05,
        12.7,
    ),
}

SAFETY = 1.0  # mm kept free at the foot of each page against rounding in print engines
FOLIO_H = 6.0  # page-number strip
HEAD_H = 14.0  # page heading and one line of instructions
CELL = 14.0  # practice cell (square), as on the loose sheets
META_W = 26.0  # name / sound column of a drill row
TILE_W = 25.0
CHART_TILE_H = 20.0
RECALL_TILE_H = 22.0
KEY_TILE_H = 18.0
SUBHEAD_H = 8.0
SRCLINE_H = 6.0  # source line at the top of a copy page
RULE_H = 16.0  # one ruled writing line
COPY_PT = 20.0  # model text size on copy and gloss pages
LINE_HEIGHT = 1.35
# Width of one half-em unit of model text, in em. Measured in Chromium against the
# fonts each script names (0.38 em for Bengali up to 0.69 em for Cherokee, 1.0 em
# for Ogham), then rounded up so other installed fonts still fit the line.
COPY_EM = 0.6
COPY_EM_BY_SCRIPT = {
    "ogham": 1.15,
    "cherokee": 0.8,
    "armenian": 0.75,
    "ethiopic": 0.72,
    "tamil": 0.68,
    "georgian": 0.68,
    "thai": 0.68,
    "elder-futhark": 0.66,
    "hangul": 0.64,
}
SECTIONS = (
    "Letter chart",
    "Stroke order",
    "Practice",
    "Founding texts",
    "Recall test",
    "Answer key",
)


def page_height(paper: Paper) -> float:
    """Height of one `.page` box: the printable area less `SAFETY`."""
    return paper.content_height - SAFETY


def body_height(paper: Paper) -> float:
    """Room left for content on a page under the heading and above the folio."""
    return page_height(paper) - FOLIO_H - HEAD_H


# --- text measurement -------------------------------------------------------------


def _units(text: str) -> int:
    """Width of `text` in half-em units: wide (CJK) characters 2, marks 0, others 1."""
    n = 0
    for ch in text:
        if unicodedata.combining(ch) or unicodedata.category(ch) in ("Mn", "Me", "Cf"):
            continue
        n += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return n


def _unit_mm(font_pt: float) -> float:
    """Generous width of one half-em unit at `font_pt` (0.58 em, above the Latin mean)."""
    return font_pt * PT * 0.58


def text_lines(text: str, width_mm: float, font_pt: float) -> int:
    """Lines `text` needs when wrapped at spaces into `width_mm` (a generous estimate)."""
    per_line = max(1, int(width_mm / _unit_mm(font_pt)))
    lines, used = 1, 0
    for word in text.split(" "):
        w = _units(word)
        if used and used + 1 + w > per_line:
            lines += 1
            used = 0
        used += (1 if used else 0) + w
        while used > per_line:
            lines += 1
            used -= per_line
    return lines


def text_height(text: str, width_mm: float, font_pt: float) -> float:
    """Height in mm of a wrapped paragraph at `LINE_HEIGHT`."""
    return text_lines(text, width_mm, font_pt) * font_pt * PT * LINE_HEIGHT


_BREAK_AFTER = " ་།、。，"  # space, tsheg, shad, CJK comma/full stop


def wrap_text(text: str, max_units: int) -> list[str]:
    """Split `text` into lines of at most `max_units` (see `_units`), for ruled rows.

    Lines break after a space, a Tibetan tsheg or shad, or CJK punctuation. A run
    with no break that is still too long is split between characters, never before
    a combining mark, so a letter keeps its vowel signs and diacritics.
    """
    chunks: list[str] = []
    cur = ""
    for ch in text:
        cur += ch
        if ch in _BREAK_AFTER:
            chunks.append(cur)
            cur = ""
    if cur:
        chunks.append(cur)
    pieces: list[str] = []
    for chunk in chunks:
        while _units(chunk) > max_units:
            cut, n = 0, 0
            for i, ch in enumerate(chunk):
                n += _units(ch)
                if n > max_units:
                    break
                nxt = chunk[i + 1] if i + 1 < len(chunk) else ""
                if not nxt or not (unicodedata.combining(nxt) or unicodedata.category(nxt) == "Mc"):
                    cut = i + 1
            cut = cut or 1
            pieces.append(chunk[:cut])
            chunk = chunk[cut:]
        pieces.append(chunk)
    lines: list[str] = []
    cur = ""
    for p in pieces:
        if cur and _units(cur + p.rstrip(" ")) > max_units:
            lines.append(cur.rstrip(" "))
            cur = ""
        cur += p
    if cur.strip():
        lines.append(cur.rstrip(" "))
    return lines or [""]


def script_text_height(
    script: dict, text: str, width: float, font_pt: float, leading: float = LINE_HEIGHT
) -> float:
    """Height in mm of `text` set in the script's own font, wrapped into `width`."""
    em = COPY_EM_BY_SCRIPT.get(script["id"], COPY_EM)
    units = max(8, int(width / (font_pt * PT * em)))
    return len(wrap_text(text, units)) * font_pt * PT * leading


def copy_units(script: dict, paper: Paper, font_pt: float = COPY_PT) -> int:
    """Half-em units of the script's model text that fit on one ruled line."""
    em = COPY_EM_BY_SCRIPT.get(script["id"], COPY_EM)
    return max(8, int((paper.content_width - 4) / (font_pt * PT * em)))


# --- the script's context ---------------------------------------------------------


def context(script: dict) -> dict:
    """Typology entry, study resources, matching founding texts and hand for a script.

    Alphabet files that share a typology entry resolve through the aliases of
    `study_resources.json` (`persian` -> `arabic`, `hanzi` -> `kanji`, ...).
    """
    res_all = load_study_resources()
    typ_id = res_all.aliases.get(script["id"], script["id"])
    catalog = load_script_catalog().by_id()
    spec = catalog.get(typ_id)
    try:
        res = res_all.for_script(script["id"])
    except KeyError:
        res = None
    founding = {}
    for t in load_founding_texts().texts:
        if t.passage is not None:
            founding[t.passage.text.strip().casefold()] = t
    hand = hands.for_script(script["id"])  # whose ductus the workbook prints, if any
    return {"spec": spec, "resources": res, "founding": founding, "hand": hand}


def copy_line_edition(item: dict, ctx: dict) -> str:
    """The cited edition of a copy line: its own `edition`, or the founding-texts entry
    with the same passage; "" when neither records one."""
    if item.get("edition"):
        return item["edition"]
    t = ctx["founding"].get(item["text"].strip().casefold())
    return t.edition if t is not None else ""


# --- building blocks --------------------------------------------------------------


@dataclass
class Page:
    """One physical page: its section, heading, instructions and body HTML."""

    section: str
    kind: str
    title: str
    sub: str
    body: str
    number: int = 0


def paginate(blocks: list[tuple[float, str]], avail: float) -> list[str]:
    """Pack `(height_mm, html)` blocks onto pages of height `avail`, in order.

    Raises:
        ValueError: If a single block is taller than a page.
    """
    pages: list[list[str]] = [[]]
    used = 0.0
    for h, html in blocks:
        if h > avail + 1e-6:
            raise ValueError(f"block of {h:.1f} mm does not fit a page of {avail:.1f} mm")
        if used + h > avail + 1e-6 and pages[-1]:
            pages.append([])
            used = 0.0
        pages[-1].append(html)
        used += h
    return ["".join(p) for p in pages if p]


def _block(height: float, inner: str, cls: str = "blk") -> tuple[float, str]:
    return height, f'<div class="{cls}" style="height:{height:.2f}mm">{inner}</div>'


def _para(text_html: str, plain: str, width: float, pt: float, cls: str) -> tuple[float, str]:
    h = text_height(plain, width, pt) + 3
    return _block(h, f'<p class="{cls}" style="font-size:{pt}pt">{text_html}</p>')


def _subhead(text: str) -> tuple[float, str]:
    return _block(SUBHEAD_H, f"<h3>{escape(text)}</h3>")


def _tile_rows(tiles: list[str], cols: int, height: float, rtl: bool) -> list[tuple[float, str]]:
    rows = []
    for i in range(0, len(tiles), cols):
        inner = "".join(tiles[i : i + cols])
        rows.append(_block(height, inner, "tiles rtl" if rtl else "tiles"))
    return rows


def _glyphs(letter: dict) -> str:
    """The forms shown for a letter on the chart and in the answer key."""
    forms = list(dict.fromkeys(letter.get("practice") or []))
    if not forms:
        forms = [f for f in (letter.get("upper"), letter.get("lower")) if f]
    return " ".join(forms)


def all_letter_groups(script: dict) -> list[tuple[str, list[dict]]]:
    """`(heading, letters)` for the main table and each supplement table."""
    groups = [(f"{script['name']} letters", script["letters"])]
    for supp in sheets.supplements(script):
        groups.append((supp["title"], supp["letters"]))
    return groups


def _cols(paper: Paper) -> int:
    return int(paper.content_width // TILE_W)


def _small_glyph(glyphs: str) -> str:
    return " small" if _units(glyphs.replace(" ", "")) > 4 else ""


# --- sections ---------------------------------------------------------------------


def chart_pages(script: dict, paper: Paper) -> list[Page]:
    """Every letter (and supplement letter) as a tile: forms, name, sound."""
    rtl = script["direction"] == "rtl"
    blocks: list[tuple[float, str]] = []
    for heading, letters in all_letter_groups(script):
        blocks.append(_subhead(heading))
        tiles = []
        for letter in letters:
            g = _glyphs(letter)
            tiles.append(
                f'<div class="tile chart"><div class="g s{_small_glyph(g)}">{escape(g)}</div>'
                f'<div class="n">{escape(letter["name"])}</div>'
                f'<div class="n">{escape(letter["sound"])}</div></div>'
            )
        blocks += _tile_rows(tiles, _cols(paper), CHART_TILE_H, rtl)
    sub = "Every letter with its name and sound. Read the chart aloud before each sitting."
    return [
        Page("Letter chart", "chart", f"{script['name']}: letter chart", sub, body)
        for body in paginate(blocks, body_height(paper))
    ]


def stroke_entries(script: dict, ctx: dict) -> list[tuple[str, str]]:
    """`(model glyph, stroke-order text)` per letter, from what the data records.

    Hanzi carry a stroke-order description, Kangxi radicals a stroke count, Ogham
    letters a stroke count within their aicme, and a file that `hands.json` links to a
    hand (Latin and Italian, the italic hand) takes that hand's ductus. Other scripts
    record no per-letter stroke order, and return an empty list.
    """
    sid = script["id"]
    out: list[tuple[str, str]] = []
    if sid == "hanzi":
        for c in script["letters"]:
            out.append(
                (
                    c["lower"],
                    f"{c['reading']} '{c['gloss']}', {c['strokes']} strokes: {c['stroke_order']}",
                )
            )
    elif sid == "kangxi-radicals":
        for c in script["letters"]:
            n = c["strokes"]
            out.append(
                (c["lower"], f"radical {c['number']} '{c['meaning']}': {n} stroke{'s' * (n > 1)}")
            )
    elif sid == "ogham":
        for c in script["letters"]:
            n = c["strokes"]
            out.append(
                (
                    c["lower"],
                    f"{c['name']}, {c['sound']}: {c['aicme']}, {n} stroke"
                    f"{'s' * (n > 1)} against the stem line",
                )
            )
    elif ctx["hand"] is not None:
        for lt in ctx["hand"]["letters"]:
            steps = " ".join(f"({i}) {s}" for i, s in enumerate(lt["strokes"], 1))
            out.append((lt["letter"], f"{lt['form']}. {steps}"))
    return out


def stroke_pages(script: dict, paper: Paper, ctx: dict) -> list[Page]:
    """The script's ductus notes and writing notes, then per-letter stroke order."""
    width = paper.content_width
    blocks: list[tuple[float, str]] = []
    spec = ctx["spec"]
    if spec is not None:
        blocks.append(_subhead("Ductus"))
        blocks.append(_para(escape(spec.ductus_notes), spec.ductus_notes, width, 10, "note"))
    notes = script.get("notes")
    if notes and script["id"] != "hanzi":  # hanzi notes repeat the per-letter stroke order
        blocks.append(_subhead(notes["title"]))
        for i, item in enumerate(notes["items"], 1):
            blocks.append(_para(f"<b>{i}.</b> {escape(item)}", f"{i}. {item}", width, 9, "note"))
    entries = stroke_entries(script, ctx)
    if ctx["hand"] is not None:
        hand = ctx["hand"]
        blocks.append(_subhead(f"Ductus of the {hand['name'].lower()} hand"))
        src = "; ".join(hand["sources"])
        blocks.append(
            _para(
                escape(f"{hands.load_hands()['ductus_note']} Source: {src}."),
                f"{hands.load_hands()['ductus_note']} Source: {src}.",
                width,
                8,
                "note",
            )
        )
    elif entries:
        blocks.append(_subhead("Letter by letter"))
    if entries:
        text_w = width - CELL * 4 - 4
        for glyph, text in entries:
            h = max(CELL, text_height(text, text_w, 8) + 2)
            cells = sheets._cell(glyph, "model") + sheets._cell(glyph, "ghost")
            cells += sheets._cell(glyph, "blank") * 2
            blocks.append(
                _block(
                    h,
                    f'<div class="cells">{cells}</div><p class="st" style="font-size:8pt">'
                    f"{escape(text)}</p>",
                    "stroke",
                )
            )
    else:
        res = ctx["resources"]
        where = f" Follow the stroke order in {res.paper.citation()}" if res else ""
        msg = (
            f"This repository records no per-letter stroke order for {script['name']}; "
            f"the notes above give the direction and order of writing.{where}"
        )
        blocks.append(_para(escape(msg), msg, width, 9, "note dim"))
    sub = "Write each stroke in the order and direction given; say the count as you go."
    return [
        Page("Stroke order", "strokes", f"{script['name']}: stroke order", sub, body)
        for body in paginate(blocks, body_height(paper))
    ]


def _drill_row(form: str, name: str, sound: str, rtl: bool, paper: Paper) -> tuple[float, str]:
    n = int((paper.content_width - META_W) // CELL)
    cells = [sheets._cell(form, "model")] + [sheets._cell(form, "ghost")] * 2
    cells += [sheets._cell(form, "blank")] * (n - 3)
    meta = f"<b>{escape(name)}</b><br>{escape(sound)}"
    return _block(
        CELL,
        f'<div class="meta">{meta}</div><div class="cells{" rtl" if rtl else ""}">'
        f"{''.join(cells)}</div>",
        "row",
    )


def ruling(script: dict, ctx: dict) -> str:
    """The ruling geometry for the script: `four-line`, `abjad-rtl`, `head-line`,
    or `square-grid` (from `scripts.json`; four-line when the catalog has none)."""
    spec = ctx["spec"]
    return spec.ruling if spec is not None else "four-line"


def ruled_lines(kind: str, count: int, rtl: bool, paper: Paper, texts=(), ghost=False) -> str:
    """`count` ruled writing lines in the geometry `kind`; the first `len(texts)` carry
    model text (dark, or light when `ghost`)."""
    if kind == "square-grid":
        n = int(paper.content_width // CELL)
        rows = []
        for i in range(count):
            chars = _square_clusters(texts[i]) if i < len(texts) else []
            kind_ = "ghost" if ghost else "model"
            cells = [sheets._cell(c, kind_ if c.strip() else "blank") for c in chars[:n]]
            cells += [sheets._cell("", "blank")] * (n - len(cells))
            rows.append(f'<div class="grid">{"".join(cells)}</div>')
        return "".join(rows)
    out = []
    d = ' dir="rtl"' if rtl else ""
    for i in range(count):
        t = escape(texts[i]) if i < len(texts) else ""
        tone = " ghost" if ghost else " dark"
        out.append(f'<div class="rl {kind}{tone if t else ""}"{d}><span>{t}</span></div>')
    return "".join(out)


<<<<<<< HEAD
def _is_jamo(ch: str) -> bool:
    cp = ord(ch)
    return 0x1100 <= cp <= 0x11FF or 0xA960 <= cp <= 0xA97F or 0xD7B0 <= cp <= 0xD7FF


def _is_leading_jamo(ch: str) -> bool:
    cp = ord(ch)
    return 0x1100 <= cp <= 0x115F or 0xA960 <= cp <= 0xA97F


def _is_hangul_syllable(ch: str) -> bool:
    return 0xAC00 <= ord(ch) <= 0xD7A3


def _graphemes(text: str) -> list[str]:
    """Visible cells, including one conjoining-jamo syllable per cell."""
||||||| e4eb9e1
def _square_clusters(text: str) -> list[str]:
    """Keep combining marks and conjoining Hangul jamo in one writing cell."""
=======
def _is_jamo(ch: str) -> bool:
    cp = ord(ch)
    return 0x1100 <= cp <= 0x11FF or 0xA960 <= cp <= 0xA97F or 0xD7B0 <= cp <= 0xD7FF


def _is_leading_jamo(ch: str) -> bool:
    cp = ord(ch)
    return 0x1100 <= cp <= 0x115F or 0xA960 <= cp <= 0xA97F


def _square_clusters(text: str) -> list[str]:
    """Visible cells, including one conjoining-jamo syllable per cell."""
>>>>>>> origin/main
    out: list[str] = []
<<<<<<< HEAD
    for ch in text:
        mark = unicodedata.combining(ch) or unicodedata.category(ch).startswith("M")
        joins_jamo = (
            bool(out)
            and _is_jamo(ch)
            and not _is_leading_jamo(ch)
            and (_is_jamo(out[-1][-1]) or _is_hangul_syllable(out[-1][-1]))
||||||| e4eb9e1
    for char in text:
        name = unicodedata.name(char, "")
        joins = unicodedata.combining(char) or name.startswith(
            ("HANGUL JUNGSEONG", "HANGUL JONGSEONG")
=======
    for ch in text:
        mark = unicodedata.combining(ch) or unicodedata.category(ch).startswith("M")
        joins_jamo = (
            bool(out) and _is_jamo(ch) and _is_jamo(out[-1][-1]) and not _is_leading_jamo(ch)
>>>>>>> origin/main
        )
        if out and (mark or joins_jamo):
            out[-1] += ch
        else:
            out.append(ch)
    return out


<<<<<<< HEAD
def _square_clusters(text: str) -> list[str]:
    """Compatibility name for square-grid grapheme clustering."""
    return _graphemes(text)


||||||| e4eb9e1
=======
# Backward-compatible private name used by existing callers and tests.
_graphemes = _square_clusters


>>>>>>> origin/main
def _rule_h(kind: str) -> float:
    return CELL if kind == "square-grid" else RULE_H


def practice_pages(script: dict, paper: Paper, ctx: dict, free_pages: int = 2) -> list[Page]:
    """Drill rows for every letter form and `forms` entry, then free ruled pages."""
    rtl = script["direction"] == "rtl"
    blocks: list[tuple[float, str]] = []
    for heading, letters in all_letter_groups(script):
        blocks.append(_subhead(heading))
        for letter in letters:
            for i, form in enumerate(letter["practice"]):
                blocks.append(
                    _drill_row(form, letter["name"], sheets.form_sound(letter, i), rtl, paper)
                )
    table = script.get("forms")
    if table:
        for sec in table["sections"]:
            blocks.append(_subhead(f"{table['title']}: {sec['title']}"))
            for item in sec["items"]:
                blocks.append(_drill_row(item["form"], item["name"], item["sound"], rtl, paper))
        blocks.append(
            _para(escape(table["edition"]), table["edition"], paper.content_width, 7, "ed")
        )
    sub = "Trace the dark model, copy the light letters, then write from memory in the blanks."
    pages = [
        Page("Practice", "drill", f"{script['name']}: letter practice", sub, body)
        for body in paginate(blocks, body_height(paper))
    ]
    kind = ruling(script, ctx)
    n = int(body_height(paper) // _rule_h(kind))
    for _ in range(free_pages):
        pages.append(
            Page(
                "Practice",
                "ruled",
                f"{script['name']}: free practice",
                f"Ruling: {kind}. Write whole words and lines from memory.",
                ruled_lines(kind, n, rtl, paper),
            )
        )
    return pages


def _font(script: dict) -> str:
    return f'style="font-family:{escape(script["font"])}"'


def gloss_page(script: dict, item: dict, ctx: dict, paper: Paper, index: int = 1) -> Page:
    """Verso: the passage, its transliteration, translation, word gloss and edition."""
    width = paper.content_width
    d = ' dir="rtl"' if script["direction"] == "rtl" else ""
    parts = [
        f'<p class="srcline">{escape(item["source"])}</p>',
        f'<p class="passage s"{d} style="font-size:{COPY_PT}pt">{escape(item["text"])}</p>',
    ]
    if item.get("translit"):
        parts.append(f'<p class="tr">{escape(item["translit"])}</p>')
    parts.append(f'<p class="tl">{escape(item["gloss"])}</p>')
    words = item.get("words") or []
    if words:
        rows = "".join(
            f'<tr><td class="s"{d}>{escape(w["w"])}</td><td>{escape(w["g"])}</td></tr>'
            for w in words
        )
        parts.append(f'<table class="wg"><tr><th>word</th><th>gloss</th></tr>{rows}</table>')
    ed = copy_line_edition(item, ctx)
    parts.append(
        f'<p class="ed">Edition: {escape(ed)}</p>'
        if ed
        else '<p class="ed">Edition: not recorded in this data file.</p>'
    )
    parts.append('<p class="dim">Copy it on the facing page &rarr;</p>')
    used = (
        text_height(item["source"], width, 10)
        + script_text_height(script, item["text"], width, COPY_PT, 1.5)
        + text_height(item.get("translit", ""), width, 10)
        + text_height(item["gloss"], width, 11)
        + 6.5 * (len(words) + 1)
        + text_height(ed or "x", width, 7)
        + 24
    )
    if used > body_height(paper):
        raise ValueError(f"{script['id']}: gloss of {item['source']} does not fit a page")
    return Page(
        "Founding texts",
        "gloss",
        f"Founding text {index}: gloss",
        "Read the passage aloud with the gloss, word by word, before you copy it.",
        "".join(parts),
    )


def copy_page(script: dict, item: dict, ctx: dict, paper: Paper, index: int = 1) -> Page:
    """Recto: the passage as dark model lines, then light trace lines, then blank rules."""
    rtl = script["direction"] == "rtl"
    kind = ruling(script, ctx)
    if kind == "square-grid":
        n_cells = int(paper.content_width // CELL)
<<<<<<< HEAD
        cells = _graphemes(item["text"])
        lines = ["".join(cells[i : i + n_cells]) for i in range(0, len(cells), n_cells)]
||||||| e4eb9e1
        text = item["text"]
        lines = [text[i : i + n_cells] for i in range(0, len(text), n_cells)]
=======
        cells = _square_clusters(item["text"])
        lines = ["".join(cells[i : i + n_cells]) for i in range(0, len(cells), n_cells)]
>>>>>>> origin/main
    else:
        lines = wrap_text(item["text"], copy_units(script, paper))
    rh = _rule_h(kind)
    total = int((body_height(paper) - SRCLINE_H) // rh)
    blank = total - 2 * len(lines)
    if blank < 1:
        raise ValueError(f"{script['id']}: {item['source']} is too long for one copy page")
    body = (
        f'<div class="srcline one" style="height:{SRCLINE_H}mm">{escape(item["source"])}</div>'
        + ruled_lines(kind, len(lines), rtl, paper, lines)
        + ruled_lines(kind, len(lines), rtl, paper, lines, ghost=True)
        + ruled_lines(kind, blank, rtl, paper)
    )
    return Page(
        "Founding texts",
        "copy",
        f"Founding text {index}: copy",
        "Copy the dark line, trace the light one, then write it on the rules until the page is "
        "full.",
        body,
    )


def founding_pages(script: dict, paper: Paper, ctx: dict, start: int) -> list[Page]:
    """Gloss/copy pairs; a ruled notes page is inserted where needed so that each gloss
    falls on a verso (even page) facing its copy page. `start` is the next page number."""
    pages: list[Page] = []
    rtl = script["direction"] == "rtl"
    kind = ruling(script, ctx)
    for index, item in enumerate(script["copy_lines"], 1):
        if (start + len(pages)) % 2 == 1:
            n = int(body_height(paper) // _rule_h(kind))
            pages.append(
                Page(
                    "Founding texts",
                    "notes",
                    "Notes",
                    "Left ruled so that each gloss faces its copy page.",
                    ruled_lines(kind, n, rtl, paper),
                )
            )
        pages.append(gloss_page(script, item, ctx, paper, index))
        pages.append(copy_page(script, item, ctx, paper, index))
    return pages


def recall_pages(script: dict, paper: Paper, ctx: dict) -> list[Page]:
    """Letters from name and sound, then each copy line from its translation."""
    rtl = script["direction"] == "rtl"
    kind = ruling(script, ctx)
    blocks: list[tuple[float, str]] = []
    n = 0
    for heading, letters in all_letter_groups(script):
        blocks.append(_subhead(heading))
        tiles = []
        for letter in letters:
            n += 1
            tiles.append(
                f'<div class="tile recall"><div class="n"><b>{n}.</b> '
                f'{escape(letter["name"])}</div><div class="n">{escape(letter["sound"])}</div>'
                '<div class="box"></div></div>'
            )
        blocks += _tile_rows(tiles, _cols(paper), RECALL_TILE_H, rtl)
    blocks.append(_subhead("Write each line from its translation"))
    for i, item in enumerate(script["copy_lines"], 1):
        cue = f"{i}. {item['gloss']} ({item['source']})"
        qh = text_height(cue, paper.content_width, 9) + 3
        q = f'<p class="q" style="font-size:9pt">{escape(cue)}</p>'
        lines = len(wrap_text(item["text"], copy_units(script, paper)))
        if kind == "square-grid":
<<<<<<< HEAD
            lines = math.ceil(len(_graphemes(item["text"])) / int(paper.content_width // CELL))
||||||| e4eb9e1
            lines = math.ceil(len(item["text"]) / int(paper.content_width // CELL))
=======
            lines = math.ceil(
                len(_square_clusters(item["text"])) / int(paper.content_width // CELL)
            )
>>>>>>> origin/main
        h = qh + lines * _rule_h(kind)
        blocks.append(_block(h, q + ruled_lines(kind, lines, rtl, paper)))
    sub = "Cover the chart. Write from memory, then check against the key at the back."
    return [
        Page("Recall test", "recall", f"{script['name']}: recall test", sub, body)
        for body in paginate(blocks, body_height(paper))
    ]


def key_pages(script: dict, paper: Paper, ctx: dict) -> list[Page]:
    """Answers to the recall test, numbered to match."""
    rtl = script["direction"] == "rtl"
    blocks: list[tuple[float, str]] = []
    n = 0
    for heading, letters in all_letter_groups(script):
        blocks.append(_subhead(heading))
        tiles = []
        for letter in letters:
            n += 1
            g = _glyphs(letter)
            tiles.append(
                f'<div class="tile key"><div class="n"><b>{n}.</b> {escape(letter["name"])}</div>'
                f'<div class="g s{_small_glyph(g)}">{escape(g)}</div></div>'
            )
        blocks += _tile_rows(tiles, _cols(paper), KEY_TILE_H, rtl)
    blocks.append(_subhead("Lines"))
    width = paper.content_width
    d = ' dir="rtl"' if rtl else ""
    for i, item in enumerate(script["copy_lines"], 1):
        tr = item.get("translit", "")
        html = (
            f'<p class="q"><b>{i}.</b> {escape(item["source"])}</p>'
            f'<p class="ans s"{d} style="font-size:14pt">{escape(item["text"])}</p>'
            + (f'<p class="tr">{escape(tr)}</p>' if tr else "")
        )
        h = (
            text_height("x", width, 9)
            + script_text_height(script, item["text"], width, 14)
            + (text_height(tr, width, 9) if tr else 0)
            + 6
        )
        blocks.append(_block(h, html))
    sub = "Mark each answer right or wrong; practise the wrong ones again tomorrow."
    return [
        Page("Answer key", "key", f"{script['name']}: answer key", sub, body)
        for body in paginate(blocks, body_height(paper))
    ]


def cover_body(script: dict, paper: Paper, ctx: dict, contents: list[tuple[str, int]]) -> str:
    """Title, contents with page numbers, paper and margins, and the cited sources."""
    rows = "".join(
        f'<tr><td>{escape(name)}</td><td class="pn">{num}</td></tr>' for name, num in contents
    )
    sources = []
    res = ctx["resources"]
    if res is not None:
        sources.append(f"Letter identity: {res.digital.citation()}")
        sources.append(f"Paper source: {res.paper.citation()}")
    if ctx["spec"] is not None:
        sources.append(f"Ruling and ductus: scripts.json entry '{ctx['spec'].id}'.")
    if ctx["hand"] is not None:
        hand = ctx["hand"]
        sources.append(f"Ductus of the {hand['name'].lower()} hand: {'; '.join(hand['sources'])}.")
    table = script.get("forms")
    if table:
        sources.append(f"{table['title']}: {table['edition']}")
    sources.append(
        "Copy-line editions are cited on each gloss page. Page sizes: "
        f"{PAPERS['a4'].standard}; {PAPERS['letter'].standard}."
    )
    src = "".join(f"<li>{escape(s)}</li>" for s in sources)
    m = paper
    return (
        f'<div class="cover-glyphs s">{escape(" ".join(_glyphs(x) for x in script["letters"][:6]))}'
        "</div>"
        f'<p class="lede">{escape(script["reason"])}</p>'
        f'<h3>Contents</h3><table class="toc">{rows}</table>'
        f'<h3>Printing</h3><p class="note">{escape(m.name)} ({escape(m.standard)}). Margins: '
        f"top {m.top:g} mm, bottom {m.bottom:g} mm, inner {m.inner:g} mm, outer {m.outer:g} mm, "
        "mirrored for binding. In the print dialog choose this paper size, margins "
        "<i>Default</i>, scale 100%, and turn headers and footers off; print double-sided, "
        "flipping on the long edge, so each gloss faces its copy page.</p>"
        f'<h3>Sources</h3><ul class="src">{src}</ul>'
    )


# --- document ---------------------------------------------------------------------


def css(script: dict, paper: Paper) -> str:
    """Print stylesheet: mirrored @page margins and fixed-height page boxes."""
    p = paper
    return f"""
@page {{ size: {p.width}mm {p.height}mm; margin: {p.top}mm {p.outer}mm {p.bottom}mm {p.inner}mm; }}
@page :left {{ margin: {p.top}mm {p.inner}mm {p.bottom}mm {p.outer}mm; }}
@page :right {{ margin: {p.top}mm {p.outer}mm {p.bottom}mm {p.inner}mm; }}
* {{ box-sizing: border-box; }}
html, body {{ margin: 0; padding: 0; background: #fff; }}
body {{ font-family: Helvetica, Arial, {paper_fonts.FALLBACK_FONTS}, sans-serif; color: #222;
       -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
.s, .cell, .rl {{ font-family: {script["font"]}; }}
{paper_fonts.MONO_RULE}
.page {{ position: relative; width: {p.content_width:.2f}mm; height: {page_height(p):.2f}mm;
         overflow: hidden; break-after: page; page-break-after: always; }}
.page:last-child {{ break-after: auto; page-break-after: auto; }}
@media screen {{
  body {{ background: #e8e8e8; }}
  .page {{ margin: 8mm auto; background: #fff; outline: 0.3mm solid #ccc;
           box-shadow: 0 0 0 {p.outer}mm #fff; }}
}}
.head {{ height: {HEAD_H}mm; overflow: hidden; }}
.head h2 {{ font-size: 13pt; margin: 0; line-height: 7mm; white-space: nowrap;
            overflow: hidden; text-overflow: ellipsis; }}
.head .sub {{ font-size: 8pt; color: #666; line-height: 4mm; white-space: nowrap;
              overflow: hidden; text-overflow: ellipsis; }}
.body {{ height: {body_height(p):.2f}mm; overflow: hidden; }}
.folio {{ position: absolute; bottom: 0; left: 0; right: 0; height: {FOLIO_H}mm;
          line-height: {FOLIO_H}mm; font-size: 9pt; color: #555; }}
.folio .sec {{ color: #999; font-size: 7pt; margin: 0 3mm; }}
.page.recto .folio {{ text-align: right; }}
.page.verso .folio {{ text-align: left; }}
.blk, .row, .tiles, .stroke {{ overflow: hidden; }}
h3 {{ font-size: 10pt; margin: 0; padding-top: 2.5mm; line-height: 5mm; }}
p {{ margin: 0; line-height: {LINE_HEIGHT}; }}
.note {{ padding-top: 1mm; }}
.dim {{ color: #888; }}
.ed {{ font-size: 7pt; color: #888; padding-top: 1mm; }}
.row {{ display: flex; align-items: stretch; border-bottom: 0.2mm solid #ddd; }}
.meta {{ width: {META_W}mm; font-size: 7.5pt; line-height: 1.2; flex: none; overflow: hidden;
         padding-top: 1mm; }}
.meta b {{ font-size: 9pt; }}
.cells {{ display: flex; flex: none; }}
.cells.rtl {{ flex-direction: row-reverse; }}
.cell {{ position: relative; width: {CELL}mm; height: {CELL}mm; flex: none;
         border-left: 0.2mm solid #ccc; text-align: center; font-size: 26pt;
         line-height: {CELL}mm; overflow: hidden; }}
.cell i {{ position: absolute; left: 0; right: 0; height: 0; border-top: 0.2mm solid #9bd; }}
.cell i.base {{ border-top: 0.35mm solid #47a; top: 10.5mm; }}
.cell i.mid {{ top: 6mm; border-top-style: dashed; }}
.cell i.top {{ top: 2mm; }}
.cell span {{ position: relative; color: #bbb; z-index: 1; }}
.cell.model span {{ color: #444; }}
.cell.blank span {{ color: transparent; }}
.stroke {{ display: flex; gap: 3mm; border-bottom: 0.2mm solid #ddd; }}
.stroke .st {{ flex: 1; padding-top: 1mm; }}
.tiles {{ display: flex; }}
.tiles.rtl {{ flex-direction: row-reverse; }}
.tile {{ width: {TILE_W}mm; flex: none; border: 0.2mm solid #ddd; margin: 0 -0.2mm -0.2mm 0;
         padding: 0.8mm 1mm; overflow: hidden; text-align: center; }}
.tile.chart {{ height: {CHART_TILE_H}mm; }}
.tile.recall {{ height: {RECALL_TILE_H}mm; }}
.tile.key {{ height: {KEY_TILE_H}mm; }}
.tile .g {{ font-size: 17pt; line-height: 10mm; height: 10mm; white-space: nowrap;
            overflow: hidden; }}
.tile .g.small {{ font-size: 10pt; white-space: normal; line-height: 5mm; }}
.tile .n {{ font-size: 6.5pt; line-height: 3.2mm; white-space: nowrap; overflow: hidden;
            text-overflow: ellipsis; color: #444; }}
.tile .box {{ margin: 1mm auto 0; width: 21mm; height: 12mm; border-bottom: 0.35mm solid #47a; }}
.rl {{ position: relative; height: {RULE_H}mm; font-size: {COPY_PT}pt; white-space: nowrap;
       overflow: hidden; color: transparent; }}
.rl span {{ position: absolute; left: 1mm; right: 1mm; bottom: 4.2mm; line-height: 1; }}
.rl[dir="rtl"] span {{ text-align: right; }}
.rl.dark {{ color: #333; }}
.rl.ghost {{ color: #c4c4c4; }}
.rl::before, .rl::after {{ content: ""; position: absolute; left: 0; right: 0; height: 0; }}
.rl.four-line {{ border-top: 0.2mm solid #cde; }}
.rl.four-line::before {{ top: 5.5mm; border-top: 0.2mm dashed #9bd; }}
.rl.four-line::after {{ top: 11.8mm; border-top: 0.35mm solid #47a; }}
.rl.abjad-rtl::before {{ top: 6.5mm; border-top: 0.2mm dashed #9bd; }}
.rl.abjad-rtl::after {{ top: 11.8mm; border-top: 0.35mm solid #47a; }}
.rl.head-line::before {{ top: 4mm; border-top: 0.35mm solid #47a; }}
.rl.head-line::after {{ top: 11.8mm; border-top: 0.2mm dashed #9bd; }}
.rl.head-line span {{ bottom: 4.5mm; }}
.grid {{ display: flex; height: {CELL}mm; overflow: hidden; }}
.grid .cell {{ border-bottom: 0.2mm solid #ccc;
  background-image: linear-gradient(45deg, transparent 49.5%, #ddd 49.5%,
    #ddd 50.5%, transparent 50.5%),
    linear-gradient(-45deg, transparent 49.5%, #ddd 49.5%, #ddd 50.5%, transparent 50.5%); }}
.grid .cell i.mid {{ top: 50%; border-top-style: dashed; }}
.grid .cell i.top {{ top: 0; bottom: 0; left: 50%; right: auto; border-top: 0;
  height: auto; border-left: 0.2mm dashed #9bd; }}
.grid .cell {{ font-size: 24pt; }}
.grid .cell i.top, .grid .cell i.base {{ display: none; }}
.grid .cell i.mid {{ top: 7mm; border-top: 0.2mm dashed #9bd; }}
.grid .cell::after {{ content: ""; position: absolute; top: 0; bottom: 0; left: 7mm;
                      border-left: 0.2mm dashed #9bd; }}
.srcline {{ font-size: 10pt; font-weight: bold; }}
.srcline.one {{ line-height: {SRCLINE_H}mm; white-space: nowrap; overflow: hidden;
                text-overflow: ellipsis; }}
.passage {{ line-height: 1.5; padding: 2mm 0; }}
.tr {{ font-size: 10pt; font-style: italic; color: #444; padding: 1mm 0; }}
.tl {{ font-size: 11pt; padding: 1mm 0 2mm; }}
table.wg {{ border-collapse: collapse; font-size: 9pt; width: 100%; }}
table.wg th {{ text-align: left; font-weight: normal; color: #888; font-size: 7.5pt;
              border-bottom: 0.3mm solid #47a; }}
table.wg td {{ border-bottom: 0.2mm solid #ddd; height: 6.5mm; padding: 0 2mm 0 0; }}
table.wg td.s {{ font-size: 13pt; width: 45%; }}
.q {{ font-size: 9pt; padding-top: 1mm; }}
.ans {{ line-height: {LINE_HEIGHT}; }}
.cover .head h2 {{ font-size: 22pt; line-height: 10mm; }}
.cover-glyphs {{ font-size: 30pt; line-height: 16mm; height: 16mm; overflow: hidden;
                 white-space: nowrap; color: #555; }}
.lede {{ font-size: 10pt; color: #444; padding: 2mm 0; }}
table.toc {{ border-collapse: collapse; font-size: 10pt; width: 100%; }}
table.toc td {{ border-bottom: 0.2mm dotted #bbb; line-height: 6mm; }}
table.toc td.pn {{ text-align: right; width: 15mm; }}
ul.src {{ font-size: 8pt; margin: 1mm 0 0 4mm; padding: 0; line-height: 1.35; }}
"""


def build(script: dict, paper: Paper) -> list[Page]:
    """All pages of the workbook in order, numbered from 1 (the cover, a recto)."""
    ctx = context(script)
    pages: list[Page] = [Page("Cover", "cover", f"{script['name']} workbook", "", "")]
    pages += chart_pages(script, paper)
    pages += stroke_pages(script, paper, ctx)
    pages += practice_pages(script, paper, ctx)
    pages += founding_pages(script, paper, ctx, len(pages) + 1)
    pages += recall_pages(script, paper, ctx)
    pages += key_pages(script, paper, ctx)
    for i, page in enumerate(pages, 1):
        page.number = i
    contents = []
    for name in SECTIONS:
        first = next(p.number for p in pages if p.section == name)
        contents.append((name, first))
    cover = pages[0]
    cover.sub = f"Handwriting workbook &middot; {len(pages)} pages &middot; {paper.name}"
    cover.body = cover_body(script, paper, ctx, contents)
    return pages


def _render_page(page: Page) -> str:
    side = "recto" if page.number % 2 else "verso"
    sub = page.sub if page.kind == "cover" else escape(page.sub)
    folio = (
        f'<span class="sec">{escape(page.section)}</span>{page.number}'
        if side == "recto"
        else f'{page.number}<span class="sec">{escape(page.section)}</span>'
    )
    return (
        f'<section class="page {page.kind} {side}" data-page="{page.number}" '
        f'data-kind="{page.kind}" data-section="{escape(page.section)}">'
        f'<div class="head"><h2>{escape(page.title)}</h2><div class="sub">{sub}</div></div>'
        f'<div class="body">{page.body}</div>'
        f'<div class="folio">{folio}</div></section>'
    )


def workbook(script: dict, paper: str = "a4") -> str:
    """Render the whole workbook for `script` on `paper` (`a4` or `letter`) as HTML.

    Raises:
        KeyError: If `paper` is not a known paper size.
    """
    if paper not in PAPERS:
        raise KeyError(f"unknown paper {paper!r}; choose from {', '.join(PAPERS)}")
    p = PAPERS[paper]
    pages = build(script, p)
    return (
        "<!doctype html>\n"
        f'<html lang="en"><head><meta charset="utf-8">'
        f"<title>{escape(script['name'])} workbook ({escape(p.name)})</title>"
        f"<style>{css(script, p)}</style></head>"
        f'<body data-paper="{p.id}">{"".join(_render_page(pg) for pg in pages)}</body></html>\n'
    )


def filename(script_id: str, paper: str) -> str:
    """Output file name of a workbook, e.g. ``greek-workbook-a4.html``."""
    return f"{script_id}-workbook-{paper}.html"


def available() -> list[str]:
    """Alphabet data ids a workbook can be made for (all of them)."""
    return scripts.available()
