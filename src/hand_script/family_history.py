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

BOX_W, BOX_H, GAP_X, GAP_Y = 21.0, 16.0, 2.0, 7.0  # mm
MAX_WIDTH = 180.0  # mm: inside A4's 186 mm and US Letter's 190.5 mm printable width


def _wrap(text: str, width: int = 13) -> list[str]:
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
        y = top + 3.4
        for line in lines:
            parts.append(
                f'<text x="{_n(cx)}" y="{_n(y)}" font-size="2.6" text-anchor="middle" '
                f'font-family="Helvetica, Arial, sans-serif">{escape(line)}</text>'
            )
            y += 2.9
        if n.date:
            parts.append(
                f'<text x="{_n(cx)}" y="{_n(top + BOX_H - 1.0)}" font-size="2.3" '
                f'text-anchor="middle" fill="#555" '
                f'font-family="Helvetica, Arial, sans-serif">{escape(n.date)}</text>'
            )
    parts.append("</svg>")
    return "".join(parts)


# --- the page -------------------------------------------------------------------------

_CSS = """
@page { size: A4; margin: 12mm; }
* { box-sizing: border-box; }
body { font-family: Helvetica, Arial, FALLBACK_FONTS, sans-serif;
       color: #222; margin: 0; font-size: 9.5pt; line-height: 1.35; }
h1 { font-size: 15pt; margin: 0 0 2mm; }
h2 { font-size: 11pt; margin: 4mm 0 1mm; }
p { margin: 0 0 1.5mm; }
sup { font-size: 7pt; color: #555; }
table { width: 100%; border-collapse: collapse; }
th, td { border-bottom: 0.2mm solid #ddd; padding: 0.7mm 1.5mm; text-align: left;
         vertical-align: top; }
th { font-size: 8pt; color: #555; }
.tree { break-inside: avoid; page-break-inside: avoid; margin: 1mm 0 2mm; }
ol.refs { font-size: 8pt; padding-left: 5mm; margin: 0; }
.back { font-size: 8pt; color: #555; }
"""
_CSS = _CSS.replace("FALLBACK_FONTS", paper.FALLBACK_FONTS)


def render(family: Family) -> str:
    """One family's printable page: every claim followed by its numbered source."""
    refs: list[str] = []

    def cite(source_id: str) -> str:
        if source_id not in refs:
            refs.append(source_id)
        return f"<sup>[{refs.index(source_id) + 1}]</sup>"

    names: dict[str, str] = {}
    for n in walk(family.tree):
        if n.script:
            names.setdefault(n.script, n.name)
    parts = [
        f"<h1>{escape(family.name)}</h1>",
        f"<h2>Origin</h2><p>{isolate_rtl(family.origin.text)}{cite(family.origin.source)}</p>",
    ]

    dated = [n for n in walk(family.tree) if n.date]
    if dated:
        rows = "".join(
            f"<tr><td>{escape(n.name)}</td><td>{escape(n.date)}{cite(n.source)}</td>"
            f"<td>{isolate_rtl(n.note)}{cite(n.source)}</td></tr>"
            for n in dated
        )
        parts.append(
            "<h2>Dates</h2><table><tr><th>Script or stage</th><th>Date</th><th>Note</th></tr>"
            f"{rows}</table>"
        )

    ups = parents(family.tree)
    rows = []
    for n in walk(family.tree):
        if not n.script:
            continue
        up = ups[n.name]
        parent = f"{escape(up.name)}{cite(n.source)}" if up else "none in this tree"
        kids = ", ".join(escape(c.name) for c in n.children)
        daughters = f"{kids}{cite(n.children[0].source)}" if kids else "none in this tree"
        rows.append(f"<tr><td>{escape(n.name)}</td><td>{parent}</td><td>{daughters}</td></tr>")
    parts.append(
        "<h2>Parent and daughter scripts</h2><table><tr><th>Script</th><th>Parent</th>"
        f"<th>Daughters</th></tr>{''.join(rows)}</table>"
    )

    dirs = [f"<p>{isolate_rtl(c.text)}{cite(c.source)}</p>" for c in family.direction]
    for sid in members(family):
        way, letters = direction(sid)
        dirs.append(
            f"<p>In Unicode, {escape(names[sid])} is written {way}: its letters "
            f"{_isolate(letters)} have Bidi_Class "
            f"{'R or AL' if way == 'right to left' else 'L'}{cite('unicode')}.</p>"
        )
    parts.append("<h2>Direction of writing</h2>" + "".join(dirs))

    tree_sources = list(dict.fromkeys(n.source for n in walk(family.tree)))
    tree_cites = " and ".join(f"source{cite(sid)}" for sid in tree_sources)
    parts.append(
        "<h2>Family tree</h2>"
        '<p class="back">Dark boxes are scripts studied in this repository; light boxes are '
        f"stages and scripts outside it. Tree after "
        f"{tree_cites}."
        f'</p><div class="tree">{tree_svg(family)}</div>'
    )
    cites = "".join(f"<li>{escape(sources()[s])}</li>" for s in refs)
    parts.append(f'<h2>Sources</h2><ol class="refs">{cites}</ol>')
    parts.append(
        '<p class="back">See also the <a href="typology-atlas.html">typology atlas</a>.</p>'
    )
    return (
        "<!doctype html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        f"<title>{escape(family.name)}: history</title>"
        f"<style>{_CSS}</style></head><body>{''.join(parts)}</body></html>\n"
    )


def _isolate(text: str) -> str:
    return f"<bdi>{escape(text)}</bdi>"


def render_all() -> dict[str, str]:
    """File name -> page, for every family."""
    return {page_name(f): render(f) for f in families()}
