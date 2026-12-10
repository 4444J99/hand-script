"""Printable HTML practice sheets: letter sheets and line-copy sheets."""

from __future__ import annotations

from collections.abc import Callable
from html import escape

from hand_script import paper, strokes

CSS = """
@page { size: A4; margin: 12mm; }
* { box-sizing: border-box; }
body { font-family: Helvetica, Arial, FALLBACK_FONTS, sans-serif; color: #222; margin: 0; }
h1 { font-size: 16pt; margin: 0 0 2mm; }
.sub { font-size: 9pt; color: #666; margin-bottom: 4mm; }
.row { display: flex; align-items: center; border-bottom: 0.2mm solid #ddd;
       page-break-inside: avoid; }
.meta { width: 26mm; font-size: 8pt; line-height: 1.2; flex: none; }
.meta b { font-size: 10pt; }
.cells { display: flex; flex: 1; }
.cells.rtl { flex-direction: row-reverse; }
.cell { position: relative; width: 14mm; height: 14mm; flex: none;
        border-left: 0.2mm solid #ccc; text-align: center;
        font-size: 30pt; line-height: 14mm; }
.cell i { position: absolute; left: 0; right: 0; height: 0;
          border-top: 0.2mm solid #9bd; }
.cell i.base { border-top: 0.35mm solid #47a; top: 10.5mm; }
.cell i.mid { top: 6mm; border-top-style: dashed; }
.cell i.top { top: 2mm; }
.cell span { position: relative; color: #bbb; z-index: 1; }
.cell.model span { color: #555; }
.cell.blank span { color: transparent; }
.copy { margin-bottom: 3mm; page-break-inside: avoid; }
.copy .src { font-size: 8pt; color: #666; }
.copy .gloss { font-size: 8pt; color: #888; font-style: italic; }
.copy .ed { font-size: 7pt; color: #999; }
.words { font-size: 8pt; color: #666; margin: 1mm 0 0; }
.words span { display: inline-block; margin: 0 3mm 1mm 0; }
.words b { font-weight: normal; color: #333; }
h2.supp { font-size: 11pt; margin: 4mm 0 1mm; }
ol.notes { font-size: 9pt; line-height: 1.35; margin: 1mm 0 0 5mm; padding: 0; }
ol.notes li { margin-bottom: 1mm; page-break-inside: avoid; }
.line { position: relative; height: 16mm; border-bottom: 0.35mm solid #47a;
        break-inside: avoid; page-break-inside: avoid; }
.line::before { content: ""; position: absolute; left: 0; right: 0; top: 6mm;
                border-top: 0.2mm dashed #9bd; }
.line.model { font-size: 26pt; line-height: 16mm; color: #bbb;
               white-space: nowrap; overflow: hidden; }
.line.model.dark { color: #555; }
:focus-visible { outline: 3px solid #0b57d0; outline-offset: 2px; }
@media screen and (prefers-color-scheme: dark) {
  :focus-visible { outline-color: #ffd23c; }
  body { color: #e5e5e5; background: #111; }
  .row { border-bottom-color: #555; }
  .cell { border-left-color: #555; }
  .cell i { border-top-color: #5a9bd; }
  .cell i.base { border-top-color: #47a; }
  .line { border-bottom-color: #47a; }
  .line::before { border-top-color: #5a9bd; }
  .copy .src { color: #888; }
  .copy .gloss { color: #888; }
  .copy .ed { color: #999; }
  .words b { color: #ddd; }
  h2.supp { color: #e5e5e5; }
  ol.notes { color: #e5e5e5; }
}
@media print { body { color: #222 !important; background: #fff !important; }
  :focus-visible { outline: none !important; } }
"""
CSS = paper.page_css(CSS)

DIAGRAM_CSS = """
.diagram { display: flex; align-items: center; gap: 3mm; padding: 1.5mm 0 0;
           page-break-after: avoid; page-break-inside: avoid; }
.diagram svg { flex: none; }
.diagram .dcap { font-size: 7.5pt; color: #777; }
.diagram.none { font-size: 7.5pt; color: #999; font-style: italic; }
"""

GUIDES = '<i class="top"></i><i class="mid"></i><i class="base"></i>'


def _page(title: str, body: str, direction: str, font: str, extra_css: str = "") -> str:
    return (
        "<!doctype html>\n"
        f'<html lang="en"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{escape(title)}</title>"
        f"<style>{CSS}\n.cell, .line.model {{ font-family: {font}; }}{extra_css}</style></head>"
        f'<body dir="ltr">{body}</body></html>\n'
    )


def _cell(char: str, kind: str) -> str:
    return f'<div class="cell {kind}">{GUIDES}<span>{escape(char)}</span></div>'


def word_gloss(item: dict) -> str:
    """Word-for-word gloss of a copy line as HTML, or "" when the line has none."""
    words = item.get("words") or []
    if not words:
        return ""
    spans = "".join(f"<span><b>{escape(w['w'])}</b> {escape(w['g'])}</span>" for w in words)
    return f'<div class="words">{spans}</div>'


def form_sound(letter: dict, i: int) -> str:
    """Label for the `i`-th practice form: its entry in `labels` if given, else `sound`.

    `labels` lets one letter carry several differently sounded forms, e.g. the
    seven vowel orders of an Ethiopic consonant.
    """
    labels = letter.get("labels")
    return labels[i] if labels else letter["sound"]


def _letter_rows(
    letters: list[dict], rtl: bool, ghosts: int, blanks: int, diagrams: bool = False
) -> list[str]:
    rows = []
    for letter in letters:
        if diagrams:
            rows.append(strokes.letter_diagram_html(letter))
        for i, form in enumerate(letter["practice"]):
            cells = [_cell(form, "model")]
            cells += [_cell(form, "ghost") for _ in range(ghosts)]
            cells += [_cell(form, "blank") for _ in range(blanks)]
            meta = f"<b>{escape(letter['name'])}</b><br>{escape(form_sound(letter, i))}"
            rows.append(
                f'<div class="row"><div class="meta">{meta}</div>'
                f'<div class="cells{" rtl" if rtl else ""}">{"".join(cells)}</div></div>'
            )
    return rows


def supplements(script: dict) -> list[dict]:
    """A script's supplement tables as a list (the `supplement` key holds one or a list)."""
    supp = script.get("supplement")
    if not supp:
        return []
    return [supp] if isinstance(supp, dict) else list(supp)


def notes_html(script: dict) -> str:
    """The optional `notes` block (`{"title": ..., "items": [...]}`) as a numbered list."""
    notes = script.get("notes")
    if not notes:
        return ""
    items = "".join(f"<li>{escape(i)}</li>" for i in notes["items"])
    return f'<h2 class="supp">{escape(notes["title"])}</h2><ol class="notes">{items}</ol>'


def letter_sheet(script: dict, ghosts: int = 2, blanks: int = 8) -> str:
    """One row per letter form: a dark model, `ghosts` light copies, then blanks.

    An optional `supplement` (`{"title": ..., "letters": [...]}`, or a list of
    them) is printed after the main table, each under its own heading, e.g. Church
    Slavonic letters, archaic kana, or Hangul syllable blocks. Optional `notes`
    (`{"title": ..., "items": [...]}`) close the sheet: block-building rules,
    vowel orders, stroke order.

    In a file with stroke data (`stroke_source`), each letter's numbered stroke-order
    diagram (or a not-yet-drawn mark) stands above its practice rows; the sheet head
    says whether the script's diagrams are drawn.
    """
    rtl = script["direction"] == "rtl"
    diagrams = strokes.has_strokes(script)
    rows = _letter_rows(script["letters"], rtl, ghosts, blanks, diagrams)
    for supp in supplements(script):
        rows.append(f'<h2 class="supp">{escape(supp["title"])}</h2>')
        rows += _letter_rows(supp["letters"], rtl, ghosts, blanks, diagrams)
    rows.append(notes_html(script))
    head = (
        f"<h1>{escape(script['name'])} letters</h1>"
        f'<div class="sub">{escape(script["reason"])} &middot; trace the model, '
        "copy the light letters, then write from memory in the blank cells.</div>"
        + strokes.script_note_html(script)
    )
    return _page(
        f"{script['name']} letter sheet",
        head + "".join(rows),
        script["direction"],
        script["font"],
        extra_css=DIAGRAM_CSS if diagrams else "",
    )


def form_items(script: dict) -> list[dict]:
    """Flatten a script's optional `forms` table into `{form, name, sound}` dicts.

    `forms` is `{"title", "edition", "sections": [{"title", "items": [...]}]}`; it
    holds the forms a learner meets on the page beyond the bare letters (Devanagari
    vowel signs and conjuncts, Arabic positional forms, Hebrew niqqud). Scripts
    without one return an empty list.
    """
    table = script.get("forms")
    if not table:
        return []
    return [dict(i) for sec in table["sections"] for i in sec["items"]]


def forms_sheet(script: dict, ghosts: int = 2, blanks: int = 8) -> str:
    """One row per entry of the script's `forms` table, grouped by section.

    Raises:
        KeyError: If the script has no `forms` table.
    """
    table = script["forms"]
    rtl = script["direction"] == "rtl"
    rows = []
    for sec in table["sections"]:
        rows.append(f'<h2 class="supp">{escape(sec["title"])}</h2>')
        entries = [
            {"name": i["name"], "sound": i["sound"], "practice": [i["form"]]} for i in sec["items"]
        ]
        rows += _letter_rows(entries, rtl, ghosts, blanks)
    head = (
        f"<h1>{escape(script['name'])}: {escape(table['title'])}</h1>"
        '<div class="sub">Trace the model, copy the light forms, then write from memory '
        "in the blank cells.</div>"
        f'<div class="copy"><div class="ed">{escape(table["edition"])}</div></div>'
    )
    return _page(
        f"{script['name']} forms sheet", head + "".join(rows), script["direction"], script["font"]
    )


def sheet_kinds(script: dict) -> list[tuple[str, Callable[[dict], str]]]:
    """The `(kind, renderer)` pairs written for a script by `sheets`.

    Letters and copy always; forms and family tree when the data has them; the
    joining sheet when `joining.json` covers the script; the marks drill when
    `marks.json` does; the numerals, punctuation
    and dates sheet when `writing_conventions.json` covers it. The answer key to all
    of them (and to the translation practice) comes last, from `answer_keys`.
    """
    kinds: list[tuple[str, Callable[[dict], str]]] = [
        ("letters", letter_sheet),
        ("copy", copy_sheet),
    ]
    if script.get("forms"):
        kinds.append(("forms", forms_sheet))
    if script.get("descent"):
        kinds.append(("family-tree", family_tree_sheet))
    from hand_script import conventions, joining, marks

    if joining.for_script(script["id"]) is not None:
        kinds.append(("joining", joining.joining_sheet))
    if marks.for_script(script["id"]) is not None:
        kinds.append(("marks", marks.marks_sheet))

    if conventions.for_script(script["id"]) is not None:
        kinds.append(("conventions", conventions.conventions_sheet))
    from hand_script import answer_keys

    kinds.append(("key", answer_keys.key_sheet))
    return kinds


def _tree_html(node: dict) -> str:
    """One family-tree node and its descendants as a nested list item."""
    name = escape(node["name"])
    if node.get("script"):
        name = f'<a href="{escape(node["script"])}-letters.html">{name}</a>'
    date = f' <span class="date">{escape(node["date"])}</span>' if node.get("date") else ""
    note = f'<div class="note">{escape(node["note"])}</div>' if node.get("note") else ""
    kids = "".join(_tree_html(c) for c in node.get("children", []))
    return f"<li><b>{name}</b>{date}{note}" + (f"<ul>{kids}</ul>" if kids else "") + "</li>"


def tree_scripts(node: dict) -> list[str]:
    """Every alphabet-data id named in a family-tree node and its descendants, in order."""
    own = [node["script"]] if node.get("script") else []
    return own + [s for c in node.get("children", []) for s in tree_scripts(c)]


TREE_CSS = """
ul.tree, ul.tree ul { list-style: none; margin: 0; padding-left: 6mm; }
ul.tree { padding-left: 0; font-size: 9pt; }
ul.tree li { border-left: 0.3mm solid #9bd; padding: 0.5mm 0 0.5mm 3mm; }
ul.tree a { color: #222; text-decoration: none; }
ul.tree .date { color: #888; font-size: 8pt; }
ul.tree .note { color: #555; font-size: 8pt; }
table.descent { border-collapse: collapse; width: 100%; margin-top: 2mm; }
table.descent th { font-size: 8pt; font-weight: normal; color: #666; text-align: center;
                   border-bottom: 0.3mm solid #47a; padding: 0.5mm 1mm; }
table.descent td { border-bottom: 0.2mm solid #ddd; text-align: center; padding: 0.3mm 1mm;
                   font-size: 15pt; page-break-inside: avoid; }
table.descent td.meta { text-align: left; font-size: 8pt; width: 30mm; }
table.descent td.write { width: 14mm; border-left: 0.2mm solid #ccc; }
table.descent td.none { color: #bbb; font-size: 9pt; }
"""


def family_tree_sheet(script: dict) -> str:
    """The "family tree of the alphabet" sheet, generated from the script's `descent` data.

    `descent` is `{"title", "edition", "columns": [{"id", "name", "route"}], "tree",
    "outside"}`; each letter carries `descent[column id]`, the list of letters that
    descend from it in that script (empty when the line died out). The sheet prints
    the tree, then one row per letter: the letter, its descendants column by column
    (each in its own script's font), and a blank cell to write the letter from memory.

    Raises:
        KeyError: If the script has no `descent` table.
    """
    from hand_script import scripts as alphabet_data

    table = script["descent"]
    cols = table["columns"]
    fonts = {c["id"]: alphabet_data.load(c["id"])["font"] for c in cols}
    style = "".join(f"\ntd.d-{escape(c['id'])} {{ font-family: {fonts[c['id']]}; }}" for c in cols)
    head_cells = "".join(
        f'<th>{escape(c["name"])}<br><span class="date">{escape(c["route"])}</span></th>'
        for c in cols
    )
    rows = []
    for letter in script["letters"]:
        cells = []
        for c in cols:
            forms = letter["descent"][c["id"]]
            if forms:
                cells.append(f'<td class="d-{escape(c["id"])}">{escape(" ".join(forms))}</td>')
            else:
                cells.append('<td class="none">none</td>')
        rows.append(
            "<tr>"
            f'<td class="meta"><b>{escape(letter["name"])}</b><br>{escape(letter["sound"])}</td>'
            f'<td class="cell-model">{escape(letter["lower"])}</td>'
            + "".join(cells)
            + '<td class="write"></td></tr>'
        )
    outside = "".join(
        f'<li><b>{escape(o["name"])}</b><div class="note">{escape(o["note"])}</div></li>'
        for o in table.get("outside", [])
    )
    body = (
        f"<h1>{escape(table['title'])}</h1>"
        f'<div class="sub">From {escape(script["name"])}: which scripts descend from it, '
        "and what each letter became. Write the letter in the last column from memory.</div>"
        f'<ul class="tree">{_tree_html(table["tree"])}</ul>'
        + (
            f'<h2 class="supp">Not descended by letter shape</h2><ul class="tree">{outside}</ul>'
            if outside
            else ""
        )
        + f'<h2 class="supp">Letter by letter</h2><table class="descent"><tr><th></th>'
        f"<th>{escape(script['name'])}</th>{head_cells}<th>write</th></tr>"
        + "".join(rows)
        + "</table>"
        + f'<div class="copy"><div class="ed">{escape(table["edition"])}</div></div>'
    )
    return _page(
        f"{table['title']} ({script['name']})",
        body,
        script["direction"],
        script["font"],
        extra_css=TREE_CSS + f"\ntd.cell-model {{ font-family: {script['font']}; }}" + style,
    )


def copy_sheet(script: dict, blank_lines: int = 2) -> str:
    """Model line to copy, a ghost trace line, then blank ruled lines per text."""
    rtl = script["direction"] == "rtl"
    style = ' style="direction:rtl;text-align:right"' if rtl else ""
    blocks = []
    for item in script["copy_lines"]:
        text = escape(item["text"])
        blocks.append(
            '<div class="copy">'
            f'<div class="src">{escape(item["source"])}</div>'
            f'<div class="line model dark"{style}>{text}</div>'
            f'<div class="line model"{style}>{text}</div>'
            + '<div class="line"></div>' * blank_lines
            + f'<div class="gloss">{escape(item["gloss"])}</div>'
            + word_gloss(item)
            + (f'<div class="ed">{escape(item["edition"])}</div>' if item.get("edition") else "")
            + "</div>"
        )
    head = (
        f"<h1>{escape(script['name'])} line copying</h1>"
        '<div class="sub">Daily minimum: copy 3-5 lines by hand, slowly. '
        "Script first, grammar second, translation third.</div>"
    )
    return _page(
        f"{script['name']} copy sheet", head + "".join(blocks), script["direction"], script["font"]
    )
