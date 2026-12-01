"""Printable HTML practice sheets: letter sheets and line-copy sheets."""

from __future__ import annotations

from collections.abc import Callable
from html import escape

CSS = """
@page { size: A4; margin: 12mm; }
* { box-sizing: border-box; }
body { font-family: Helvetica, Arial, sans-serif; color: #222; margin: 0; }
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
.line { position: relative; height: 16mm; border-bottom: 0.35mm solid #47a; }
.line::before { content: ""; position: absolute; left: 0; right: 0; top: 6mm;
                border-top: 0.2mm dashed #9bd; }
.line.model { font-size: 26pt; line-height: 16mm; color: #bbb;
               white-space: nowrap; overflow: hidden; }
.line.model.dark { color: #555; }
"""

GUIDES = '<i class="top"></i><i class="mid"></i><i class="base"></i>'


def _page(title: str, body: str, direction: str, font: str) -> str:
    return (
        "<!doctype html>\n"
        f'<html lang="en"><head><meta charset="utf-8"><title>{escape(title)}</title>'
        f"<style>{CSS}\n.cell, .line.model {{ font-family: {font}; }}</style></head>"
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


def _letter_rows(letters: list[dict], rtl: bool, ghosts: int, blanks: int) -> list[str]:
    rows = []
    for letter in letters:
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
    """
    rtl = script["direction"] == "rtl"
    rows = _letter_rows(script["letters"], rtl, ghosts, blanks)
    for supp in supplements(script):
        rows.append(f'<h2 class="supp">{escape(supp["title"])}</h2>')
        rows += _letter_rows(supp["letters"], rtl, ghosts, blanks)
    rows.append(notes_html(script))
    head = (
        f"<h1>{escape(script['name'])} letters</h1>"
        f'<div class="sub">{escape(script["reason"])} &middot; trace the model, '
        "copy the light letters, then write from memory in the blank cells.</div>"
    )
    return _page(
        f"{script['name']} letter sheet", head + "".join(rows), script["direction"], script["font"]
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
    """The `(kind, renderer)` pairs written for a script by `sheets`: letters, copy, forms."""
    kinds: list[tuple[str, Callable[[dict], str]]] = [
        ("letters", letter_sheet),
        ("copy", copy_sheet),
    ]
    if script.get("forms"):
        kinds.append(("forms", forms_sheet))
    return kinds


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
