"""One-page cheat sheet per script: `hand-script cheatsheet SCRIPT`.

A single page to keep beside the paper while writing, built only from data the repository
already holds: the letter inventory of the alphabet data file (name and transliteration
under the standard the file names, and a stroke count where the file has stroke data), the
joining summary of `joining.json`, the numeral signs of `writing_conventions.json` and the
confusable sets of `confusables.json` (with the computed sets of `confusables.sets`).
Nothing is added and nothing is invented: a section whose data does not exist says so.

Layout. The letters fill a grid of `COLUMNS` x `ROWS` cells, `MAX_LETTERS` at most, in the
order of the data file (a right-to-left script fills each row from the right). A script
with more letters (Cherokee, Hanzi, the Kangxi radicals) prints the first `MAX_LETTERS` and
says how many it leaves out and which command prints them all (`hand-script cards`). The
sections below the grid are capped (`MAX_NUMERALS`, `MAX_SETS`) and each says what it
leaves out. Every section's height is fixed, so `paper.audit` finds an overflow on A4 or
US Letter. The page is deterministic: the same script gives the same bytes.
"""

from __future__ import annotations

import html
import math
from collections import Counter
from typing import Any

from hand_script import confusables, conventions, joining, paper, scripts

COLUMNS = 6
ROWS = 10
MAX_LETTERS = COLUMNS * ROWS
CELL_MM = 12.5
MAX_NUMERALS = 16
MAX_SETS = 4

_CSS = (
    """\
@page { size: A4; margin: 12mm; }
* { box-sizing: border-box; }
body { margin: 0; background: #ffffff; color: #181818;
  font-family: "Noto Serif", "Iowan Old Style", "Palatino Linotype", Georgia, FALLBACK_FONTS,
    serif;
  font-size: 7.5pt; line-height: 1.25; }
.cs-head, .cs-sec, .cs-omit { break-inside: avoid; }
.cs-head { height: 11mm; border-bottom: 0.4mm solid #181818; overflow: hidden; }
.cs-head h1 { margin: 0; font-size: 14pt; line-height: 1.1; }
.cs-head p { margin: 0; font-size: 7pt; color: #444444; }
.cs-grid { display: grid; direction: ltr; grid-template-columns: repeat("""
    + f"{COLUMNS}"
    + """, 1fr);
  grid-auto-rows: """
    + f"{CELL_MM:g}"
    + """mm; margin-top: 1mm; }
.cs-cell { display: flex; align-items: center; gap: 1.5mm; border: 0.2mm solid #bbbbbb;
  padding: 0 1.5mm; overflow: hidden; }
.cs-glyph { flex: none; width: 9mm; text-align: center; font-size: 15pt; line-height: 1; }
.cs-text { min-width: 0; font-size: 6.5pt; line-height: 1.2; }
.cs-text span { display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.cs-name { font-weight: 700; }
.cs-omit { height: 5mm; margin: 0; padding-top: 1mm; font-size: 7pt; overflow: hidden; }
.cs-sec { margin-top: 1.5mm; overflow: hidden; }
.cs-sec h2 { margin: 0 0 0.5mm; font-size: 8pt; border-bottom: 0.2mm solid #888888; }
.cs-sec p { margin: 0 0 0.5mm; }
.cs-join { height: 13mm; }
.cs-num { height: 17mm; }
.cs-conf { height: 27mm; }
.cs-src { font-size: 6pt; color: #444444; line-height: 1.2; }
.cs-signs span { display: inline-block; margin: 0 2mm 0.5mm 0; white-space: nowrap; }
.cs-sets { margin: 0; padding: 0; list-style: none; }
.cs-sets li { margin: 0 0 0.6mm; font-size: 6.5pt; line-height: 1.2; max-height: 6mm;
  overflow: hidden; }
.cs-src p { margin: 0 0 0.3mm; }
"""
)
CSS = paper.page_css(_CSS)


def _esc(value: object) -> str:
    return html.escape(str(value))


def _first(letter: dict[str, Any], *keys: str) -> str:
    for key in keys:
        value = letter.get(key)
        if value not in (None, ""):
            return str(value)
    return ""


def stroke_count(letter: dict[str, Any]) -> int | None:
    """The letter's stroke count: the file's `strokes`, else its number of stroke paths."""
    strokes = letter.get("strokes")
    if isinstance(strokes, int) and not isinstance(strokes, bool):
        return strokes
    paths = letter.get("stroke_paths")
    return len(paths) if paths else None


def _face(letter: dict[str, Any]) -> str:
    upper, lower = str(letter.get("upper", "")), str(letter["lower"])
    return f"{upper} {lower}" if upper and upper != lower else lower


def _cell(letter: dict[str, Any], font: str, rtl: bool) -> str:
    direction = "rtl" if rtl else "ltr"
    name = _first(letter, "name")
    detail = _first(letter, "translit", "reading")
    count = stroke_count(letter)
    line2 = f"{detail} · {count} str." if count is not None and detail else detail
    if count is not None and not detail:
        line2 = f"{count} str."
    return (
        '<div class="cs-cell">'
        f'<div class="cs-glyph" dir="{direction}" lang="und" '
        f'style="font-family: {_esc(font)}"><bdi>{_esc(_face(letter))}</bdi></div>'
        f'<div class="cs-text"><span class="cs-name">{_esc(name)}</span>'
        f"<span>{_esc(line2)}</span></div></div>"
    )


def _grid(letters: list[dict[str, Any]], font: str, rtl: bool) -> str:
    shown = letters[:MAX_LETTERS]
    cells: list[str] = []
    for start in range(0, len(shown), COLUMNS):
        row = [_cell(letter, font, rtl) for letter in shown[start : start + COLUMNS]]
        if rtl:
            # `direction` stays ltr on the grid so rows are physically right to left:
            # pad the row on its left, then reverse it.
            row = [""] * (COLUMNS - len(row)) + row[::-1]
        cells.extend(row)
    body = "".join(c or "<div></div>" for c in cells)
    return f'<div class="cs-grid" data-rows="{math.ceil(len(shown) / COLUMNS)}">{body}</div>'


def source_text(script: dict[str, Any]) -> str:
    """The script text of the page: the letters shown, the numeral signs and the confusables."""
    out = [_face(letter) for letter in script["letters"][:MAX_LETTERS]]
    entry = conventions.for_script(script["id"]) or {}
    systems = [s for s in entry.get("numerals", []) if s.get("signs")]
    if systems:
        out += [str(sign["glyph"]) for sign in systems[0]["signs"][:MAX_NUMERALS]]
    out += [letter.glyph for cset in confusables.sets(script)[:MAX_SETS] for letter in cset.letters]
    return "\n".join(out)


def omitted(letters: list[dict[str, Any]]) -> int:
    """How many letters of the file the one page leaves out."""
    return max(0, len(letters) - MAX_LETTERS)


def _joining_section(script_id: str) -> tuple[str, str]:
    entry = joining.for_script(script_id)
    if entry is None:
        body = "<p>No joining entry for this script in joining.json.</p>"
        return body, ""
    classes = Counter(str(item.get("joins", "")) for item in entry.get("letters", []))
    parts = [
        f"{classes[key]} {label}"
        for key, label in (
            ("dual", "join on both sides"),
            ("right", "join on one side only"),
            ("none", "do not join"),
        )
        if classes[key]
    ]
    ligatures = entry.get("ligatures", [])
    line1 = f"Model: {_esc(entry['model'])}. Hand: {_esc(entry['hand'])}."
    line2 = "; ".join([*parts, f"{len(ligatures)} common ligature(s) listed"])
    body = f"<p>{line1}</p><p>{_esc(line2)}. Full table: {_esc(script_id)}-joining.html.</p>"
    sources = entry.get("sources", [])
    return body, str(sources[0]) if sources else ""


def _numeral_section(script_id: str) -> tuple[str, str]:
    entry = conventions.for_script(script_id)
    if entry is None:
        return "<p>No numerals entry for this script in writing_conventions.json.</p>", ""
    source = str((entry.get("sources") or [""])[0])
    systems = [s for s in entry.get("numerals", []) if s.get("signs")]
    if not systems:
        note = entry.get("numerals_note") or "This script has no numeral signs."
        return f"<p>{_esc(note)}</p>", source
    system = systems[0]
    signs = system["signs"]
    chips = "".join(
        f"<span>{_esc(s['glyph'])} = {_esc(s['value'])}</span>" for s in signs[:MAX_NUMERALS]
    )
    more = len(signs) - MAX_NUMERALS
    tail = f" {more} more sign(s) in {script_id}-conventions.html." if more > 0 else ""
    extra = len(systems) - 1
    if extra:
        tail += f" {extra} more numeral system(s) there."
    body = (
        f"<p>{_esc(system['system'])} ({_esc(system['kind'])}).{_esc(tail)}</p>"
        f'<p class="cs-signs" dir="ltr">{chips}</p>'
    )
    return body, source


def _confusable_section(script: dict[str, Any]) -> tuple[str, list[str]]:
    found = confusables.sets(script)
    if not found:
        return f"<p>{_esc(confusables.gap(script) or 'No confusable sets recorded.')}</p>", []
    items = []
    for cset in found[:MAX_SETS]:
        glyphs = " / ".join(letter.glyph for letter in cset.letters)
        items.append(f'<li><b dir="auto">{_esc(glyphs)}</b>: {_esc(cset.tell)}</li>')
    more = len(found) - MAX_SETS
    note = ""
    if more > 0:
        note = f"<p>{more} more set(s): hand-script confusables {_esc(script['id'])}.</p>"
    sources = sorted({cset.source for cset in found[:MAX_SETS] if cset.source})
    return f'<ul class="cs-sets">{"".join(items)}</ul>{note}', sources


def render_cheatsheet(script_id: str) -> str:
    """The one-page cheat sheet for one alphabet data file.

    Raises:
        KeyError: If no alphabet data file has the id.
    """
    data = scripts.load(script_id)
    letters: list[dict[str, Any]] = data["letters"]
    rtl = data["direction"] == "rtl"
    name = str(data["name"])
    sid = str(data["id"])
    join_body, join_source = _joining_section(sid)
    num_body, num_source = _numeral_section(sid)
    conf_body, conf_sources = _confusable_section(data)
    left_out = omitted(letters)
    omit = ""
    if left_out:
        omit = (
            f'<p class="cs-omit">First {MAX_LETTERS} of {len(letters)} letters shown; {left_out} '
            f"omitted. Print every letter with: hand-script cards {_esc(sid)}</p>"
        )
    has_strokes = any(stroke_count(letter) is not None for letter in letters)
    cited = [
        f"Letters, names and transliteration: {data['translit_system']}"
        if data.get("translit_system")
        else "Letters, names and transliteration: the alphabet data file",
    ]
    if has_strokes and data.get("stroke_source"):
        cited.append(f"Stroke counts: {data['stroke_source']}")
    elif not has_strokes:
        cited.append("Stroke counts: none, the data file holds no stroke data for this script.")
    if join_source:
        cited.append(f"Joining: {join_source}")
    if num_source:
        cited.append(f"Numerals: {num_source}")
    cited.extend(f"Confusables: {s}" for s in conf_sources)
    sources = "".join(f"<p>{_esc(c)}</p>" for c in cited)
    direction = "right to left" if rtl else "left to right"
    title = f"Cheat sheet: {name}"
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '  <meta charset="utf-8">\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"  <title>{_esc(title)}</title>\n"
        f"  <style>{CSS}</style>\n"
        "</head>\n"
        "<body>\n"
        f'<div class="cs-head"><h1>{_esc(name)}</h1>'
        f"<p>Written {direction}. {len(letters)} letters.</p></div>\n"
        f"{_grid(letters, str(data['font']), rtl)}\n{omit}\n"
        f'<div class="cs-sec cs-join"><h2>Joining</h2>{join_body}</div>\n'
        f'<div class="cs-sec cs-num"><h2>Numerals</h2>{num_body}</div>\n'
        f'<div class="cs-sec cs-conf"><h2>Easily confused</h2>{conf_body}</div>\n'
        f'<div class="cs-sec cs-src"><h2>Sources</h2>{sources}</div>\n'
        "</body>\n</html>\n"
    )
