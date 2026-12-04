"""Where each script came from: one sourced history page per script family.

`script_families.json` holds every family of the writing systems in `scripts.json`:
its origin, a note on the direction of writing, and its family tree. Each tree node
gives a script's name, date, a note and the source. The Phoenician family takes its
tree from `phoenician.json` (the descents after Naveh, 1982), so that tree is kept in
one place.

Every claim names a source by id from the file's `sources` table, and the page prints
it as a numbered reference. Nothing on a page is uncited. Each page has:

- the origin;
- the dated stages of the tree;
- the parent and daughter scripts of each script in the repo;
- the direction of writing: the family's history where the source gives it, and each
  script's direction from Unicode's Bidi_Class of its exemplar letters (checked here,
  not asserted);
- the tree, drawn as SVG.

`hand-script family-history` writes the pages (`family-<id>.html`), and every page of
the typology atlas links to its family's page.
"""

from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass
from functools import cache
from html import escape
from importlib import resources

from . import paper
from . import scripts as alphabet_data
from .atlas import PRACTICE_TO_CATALOG
from .conventions import _isolate_rtl as isolate_rtl
from .scripts import load_script_catalog

SVG_FONT = "Helvetica, Arial, 'Noto Sans', sans-serif"  # the tree's labels

SCHEMA = "hand-script.script-families/1"
TREE_SOURCE = "naveh"  # the source of the tree taken from phoenician.json
RTL_CLASSES = frozenset({"R", "AL"})


class FamilyError(ValueError):
    """Raised when `script_families.json` breaks a structural rule."""


@dataclass(frozen=True)
class Node:
    """One script (or stage) of a family tree."""

    name: str
    script: str | None  # writing-system id of scripts.json, if the repo has it
    date: str | None
    note: str
    source: str
    children: tuple[Node, ...]


@dataclass(frozen=True)
class Claim:
    """A statement and the id of its source."""

    text: str
    source: str


@dataclass(frozen=True)
class Family:
    """One script family: its origin, direction notes and tree."""

    id: str
    name: str
    origin: Claim
    direction: tuple[Claim, ...]
    tree: Node


def _raw() -> dict:
    text = resources.files("hand_script.data").joinpath("script_families.json").read_text("utf-8")
    return json.loads(text)


def _catalog_id(script: str | None) -> str | None:
    if script is None:
        return None
    return PRACTICE_TO_CATALOG.get(script, script)


def _node(raw: dict, ctx: str, default_source: str | None = None) -> Node:
    for key in ("name", "note"):
        if not isinstance(raw.get(key), str) or not raw[key]:
            raise FamilyError(f"{ctx}: missing '{key}'")
    source = raw.get("source", default_source)
    if not source:
        raise FamilyError(f"{ctx} ({raw['name']}): no source")
    kids = tuple(
        _node(c, f"{ctx} > {raw['name']}", default_source) for c in raw.get("children", [])
    )
    return Node(
        raw["name"], _catalog_id(raw.get("script")), raw.get("date"), raw["note"], source, kids
    )


@cache
def sources() -> dict[str, str]:
    """Source id -> full citation."""
    return dict(_raw()["sources"])


@cache
def families() -> tuple[Family, ...]:
    """Every family, validated.

    Raises:
        FamilyError: On a wrong schema, a missing field, or a claim or node whose
            source is not in the `sources` table.
    """
    raw = _raw()
    if raw.get("schema") != SCHEMA:
        raise FamilyError(f"schema must be {SCHEMA!r}")
    out = []
    for f in raw["families"]:
        ctx = f"family {f.get('id')!r}"
        if "tree_from" in f:
            tree_raw = alphabet_data.load(f["tree_from"])["descent"]["tree"]
            tree = _node(tree_raw, ctx, TREE_SOURCE)
        else:
            tree = _node(f["tree"], ctx)
        fam = Family(
            f["id"],
            f["name"],
            Claim(f["origin"]["text"], f["origin"]["source"]),
            tuple(Claim(d["text"], d["source"]) for d in f.get("direction", [])),
            tree,
        )
        for claim in (fam.origin, *fam.direction):
            if claim.source not in raw["sources"]:
                raise FamilyError(f"{ctx}: unknown source {claim.source!r}")
        for node in walk(fam.tree):
            if node.source not in raw["sources"]:
                raise FamilyError(f"{ctx} ({node.name}): unknown source {node.source!r}")
        out.append(fam)
    return tuple(out)


def walk(node: Node) -> list[Node]:
    """The node and all its descendants, depth first."""
    out = [node]
    for c in node.children:
        out.extend(walk(c))
    return out


def parents(node: Node, parent: Node | None = None) -> dict[str, Node | None]:
    """Node name -> its parent node (None for the root)."""
    out: dict[str, Node | None] = {node.name: parent}
    for c in node.children:
        out.update(parents(c, node))
    return out


def members(family: Family) -> list[str]:
    """The writing systems of `scripts.json` in the family's tree, in tree order."""
    seen: list[str] = []
    for n in walk(family.tree):
        if n.script and n.script not in seen:
            seen.append(n.script)
    return seen


def family_of(catalog_id: str) -> Family | None:
    """The family a writing system belongs to."""
    return next((f for f in families() if catalog_id in members(f)), None)


def page_name(family: Family) -> str:
    """The family page's file name."""
    return f"family-{family.id}.html"


def direction(catalog_id: str) -> tuple[str, str]:
    """`(direction, letters checked)` from the Unicode Bidi_Class of the exemplar letters.

    Raises:
        FamilyError: If the exemplars mix directions or have no letter.
    """
    spec = load_script_catalog().get_script(catalog_id)
    letters = [
        ch
        for ex in spec.exemplars
        for ch in ex.glyph
        if unicodedata.category(ch) in ("Lu", "Ll", "Lo")  # not the tatweel (Lm)
    ]
    classes = {unicodedata.bidirectional(ch) for ch in letters}
    if not letters:
        raise FamilyError(f"{catalog_id}: no exemplar letter")
    if classes <= RTL_CLASSES:
        return "right to left", "".join(letters[:3])
    if classes == {"L"}:
        return "left to right", "".join(letters[:3])
    raise FamilyError(f"{catalog_id}: exemplar letters of mixed direction {sorted(classes)}")


# --- the tree drawing -----------------------------------------------------------------

BOX_W, BOX_H, GAP_X, GAP_Y = 21.0, 10.0, 2.0, 3.0  # mm
FONT, LINE = 2.2, 2.2  # mm: label font size and line step; at most MAX_LINES lines
MAX_LINES = 3
MAX_WIDTH = 180.0  # mm: inside A4's 186 mm and US Letter's 190.5 mm printable width
# One printed page. A table row takes about 5 mm and a tree level 13 mm, so a page's
# load is its rows plus three per tree level. The heaviest family (Phoenician: 15 rows,
# 5 levels, load 30) was checked in Chromium to print on one sheet of A4 and of US Letter
# (250 mm of the Letter's 254); tests hold every family to that load.
PAGE_BUDGET = 30


def page_load(family: Family) -> int:
    """The family page's height load: table rows plus three per tree level."""
    depth = max(d for _, d in _layout(family.tree).values()) + 1
    return len(walk(family.tree)) + 3 * depth


def _wrap(text: str, width: int = 15) -> list[str]:
    lines: list[str] = []
    words = []
    for word in text.split():
        while len(word) > width and "-" in word[1:]:  # Bengali-Assamese: break at the hyphen
            head, word = word.split("-", 1)
            words.append(head + "-")
        words.append(word)
    for word in words:
        if lines and len(lines[-1]) + 1 + len(word) <= width:
            lines[-1] += " " + word
        else:
            lines.append(word)
    return lines


def _layout(node: Node) -> dict[int, tuple[float, int]]:
    """id(node) -> (x column, depth): leaves in order, parents centred over children."""
    pos: dict[int, tuple[float, int]] = {}
    next_leaf = [0.0]

    def place(n: Node, depth: int) -> float:
        if not n.children:
            x = next_leaf[0]
            next_leaf[0] += 1
        else:
            xs = [place(c, depth + 1) for c in n.children]
            x = (xs[0] + xs[-1]) / 2
        pos[id(n)] = (x, depth)
        return x

    place(node, 0)
    return pos


def _n(v: float) -> str:
    return f"{v:.1f}".rstrip("0").rstrip(".")


def tree_svg(family: Family) -> str:
    """The family tree as inline SVG: one box per node, lines from parent to child.

    Boxes of scripts in the repo are drawn with a dark border; the others (stages and
    scripts not studied here) with a light one.
    """
    pos = _layout(family.tree)
    cols = max(x for x, _ in pos.values()) + 1
    depth = max(d for _, d in pos.values()) + 1
    step = min(BOX_W + GAP_X, MAX_WIDTH / cols)
    box_w = step - GAP_X
    width = cols * step
    height = depth * (BOX_H + GAP_Y) - GAP_Y
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{_n(width)}mm" '
        f'height="{_n(height)}mm" viewBox="0 0 {_n(width)} {_n(height)}" '
        f'role="img" aria-label="{escape(family.name)}: family tree">'
        f"<title>{escape(family.name)}: family tree</title>"
    ]

    def centre(n: Node) -> tuple[float, float]:
        x, d = pos[id(n)]
        return x * step + box_w / 2, d * (BOX_H + GAP_Y)

    for n in walk(family.tree):
        cx, top = centre(n)
        for c in n.children:
            ccx, ctop = centre(c)
            mid = top + BOX_H + GAP_Y / 2
            parts.append(
                f'<path d="M{_n(cx)} {_n(top + BOX_H)} V{_n(mid)} H{_n(ccx)} V{_n(ctop)}" '
                'fill="none" stroke="#888" stroke-width="0.3"/>'
            )
    for n in walk(family.tree):
        cx, top = centre(n)
        stroke = "#222" if n.script else "#aaa"
        weight = "0.5" if n.script else "0.3"
        parts.append(
            f'<rect x="{_n(cx - box_w / 2)}" y="{_n(top)}" width="{_n(box_w)}" '
            f'height="{_n(BOX_H)}" rx="1" fill="#fff" stroke="{stroke}" '
            f'stroke-width="{weight}"/>'
        )
        lines = _wrap(n.name)
        if len(lines) > MAX_LINES:
            raise FamilyError(f"{n.name}: name too long for its box")
        y = top + (2.4 if len(lines) == MAX_LINES else 2.7)
        for line in lines:
            parts.append(
                f'<text x="{_n(cx)}" y="{_n(y)}" font-size="{FONT}" text-anchor="middle" '
                f'font-family="{SVG_FONT}">{escape(line)}</text>'
            )
            y += LINE
        if n.date:
            parts.append(
                f'<text x="{_n(cx)}" y="{_n(top + BOX_H - 0.7)}" font-size="1.9" '
                f'text-anchor="middle" fill="#555" '
                f'font-family="{SVG_FONT}">{escape(n.date)}</text>'
            )
    parts.append("</svg>")
    return "".join(parts)


# --- the page -------------------------------------------------------------------------

_CSS = """
@page { size: A4; margin: 12mm; }
* { box-sizing: border-box; }
body { font-family: Helvetica, Arial, FALLBACK_FONTS, sans-serif;
       color: #222; margin: 0; font-size: 8pt; line-height: 1.2; }
h1 { font-size: 14pt; margin: 0 0 1.5mm; }
h2 { font-size: 10pt; margin: 2mm 0 0.6mm; }
p { margin: 0 0 1mm; }
sup { font-size: 6.5pt; color: #555; }
table { width: 100%; border-collapse: collapse; }
th, td { border-bottom: 0.2mm solid #ddd; padding: 0.4mm 1.2mm; text-align: left;
         vertical-align: top; }
th { font-size: 7.5pt; color: #555; }
table { font-size: 7pt; table-layout: fixed; }
td.s { width: 7mm; } td.s sup { font-size: 7.5pt; vertical-align: baseline; }
.tree { break-inside: avoid; page-break-inside: avoid; margin: 1mm 0 1mm; }
ol.refs { font-size: 7.5pt; padding-left: 5mm; margin: 0; }
.back { font-size: 7.5pt; color: #555; }
"""
_CSS = paper.page_css(_CSS)
NONE = "-"


def render(family: Family) -> str:
    """One family's printable page (one sheet of A4 or US Letter): every claim followed
    by its numbered source."""
    refs: list[str] = []

    def cite(source_id: str) -> str:
        if source_id not in refs:
            refs.append(source_id)
        return f"<sup>[{refs.index(source_id) + 1}]</sup>"

    parts = [
        f"<h1>{escape(family.name)}</h1>",
        f"<h2>Origin</h2><p>{isolate_rtl(family.origin.text)}{cite(family.origin.source)}</p>",
    ]

    ups = parents(family.tree)
    rows = []
    for n in walk(family.tree):
        up = ups[n.name]
        date = escape(n.date) if n.date else NONE
        parent = escape(up.name) if up else NONE
        kids = ", ".join(escape(c.name) for c in n.children) or NONE
        name = f"<b>{escape(n.name)}</b>" if n.script else escape(n.name)
        rows.append(
            f'<tr><td class="n">{name}</td><td class="d">{date}</td>'
            f'<td class="u">{parent}</td><td class="k">{kids}</td>'
            f'<td>{isolate_rtl(n.note)}</td><td class="s">{cite(n.source)}</td></tr>'
        )
    parts.append(
        "<h2>Scripts and stages: dates, parent and daughter scripts</h2>"
        '<p class="back">Each row\'s date, parent and note are from the source in its last '
        "column; a script's daughters are the rows that name it as their parent.</p>"
        '<table><colgroup><col style="width:24mm"><col style="width:15mm">'
        '<col style="width:22mm"><col style="width:30mm"><col><col style="width:7mm">'
        "</colgroup><tr><th>Script or stage</th><th>Date</th><th>Parent</th><th>Daughters</th>"
        f"<th>Note</th><th>Source</th></tr>{''.join(rows)}</table>"
    )

    dirs = [f"<p>{isolate_rtl(c.text)}{cite(c.source)}</p>" for c in family.direction]
    names: dict[str, str] = {}
    for n in walk(family.tree):
        if n.script:
            names.setdefault(n.script, n.name)
    groups: dict[str, list[str]] = {}
    for sid in members(family):
        way, letters = direction(sid)
        groups.setdefault(way, []).append(f"{escape(names[sid])} ({_isolate(letters)})")
    bidi = {"right to left": "R or AL", "left to right": "L"}
    phrases = [
        f"{way} (Bidi_Class {bidi[way]}): {', '.join(items)}"
        for way, items in sorted(groups.items(), reverse=True)
    ]
    dirs.append(f"<p>In Unicode, written {'; '.join(phrases)}{cite('unicode')}.</p>")
    parts.append("<h2>Direction of writing</h2>" + "".join(dirs))

    tree_sources = list(dict.fromkeys(n.source for n in walk(family.tree)))
    tree_cites = " and ".join(f"source{cite(sid)}" for sid in tree_sources)
    parts.append(
        "<h2>Family tree</h2>"
        '<p class="back">Scripts studied in this repository are in bold in the table and in '
        f"dark boxes in the tree; light boxes are stages and scripts outside it. Tree after "
        f"{tree_cites}.</p>"
        f'<div class="tree">{tree_svg(family)}</div>'
    )
    cites = "".join(f"<li>{escape(sources()[s])}</li>" for s in refs)
    parts.append(f'<h2>Sources</h2><ol class="refs">{cites}</ol>')
    parts.append(
        '<p class="back">See also the <a href="typology-atlas.html">typology atlas</a>.</p>'
    )
    return (
        "<!doctype html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{escape(family.name)}: history</title>"
        f"<style>{_CSS}</style></head><body>{''.join(parts)}</body></html>\n"
    )


def _isolate(text: str) -> str:
    return f"<bdi>{escape(text)}</bdi>"


def render_all() -> dict[str, str]:
    """File name -> page, for every family."""
    return {page_name(f): render(f) for f in families()}
