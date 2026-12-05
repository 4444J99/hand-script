"""Every glyph on every sheet draws: a check of each page's text against its font stacks.

A browser draws each character cluster (a letter and the marks on it) in the first
family of the element's `font-family` stack that has a glyph for it; when no family
in the stack has one it falls back to whatever face the system offers, or prints a
missing-glyph box. `check` renders every page the commands make, as a browser would
read it: it applies the page's CSS (`paper`'s cascade: selectors, inheritance, inline
styles, the `font` shorthand and SVG `font-family` attributes) to find the stack of
every run of text, splits the text into clusters, and finds the face that draws each
one: the first family in the stack that is in the font registry (`fonts.json`) and
covers every code point of the cluster (in NFC, or else NFD). A cluster no registered
face in its stack can draw whole is a fault: it would print as a box, or in a face the
sheet never named.

The pages are those of `hand-script site` (every sheet, workbook, daily page, chart and
the index) and those built from the practice log (packets, report, next, review, today:
here from an empty log), at A4 and at US Letter (each workbook at its own paper). The
check reads only the registry's recorded coverage, so it runs without the font files.

`render_markdown` writes the result as `docs/GLYPHS.md`: per script, the pages, the
distinct clusters and the faces that draw them, and what is still undrawable at each
paper size.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from functools import cache

from hand_script import fonts, paper

REFERENCE_DATE = date(2026, 12, 1)  # the date docs/GLYPHS.md is generated for
DEFAULT_STACK = "serif"  # a browser's default when no rule sets a family
# The browser's own stylesheet: these elements take their family from it unless an
# author rule sets one, so they do not inherit the page's stack.
UA_STACKS = {
    "code": "monospace",
    "kbd": "monospace",
    "samp": "monospace",
    "pre": "monospace",
    "tt": "monospace",
    "button": "system-ui",
    "input": "system-ui",
    "select": "system-ui",
    "textarea": "monospace",
}
_SKIP_TAGS = frozenset({"style", "title", "script", "head"})
_JOINERS = frozenset({"‍"})
_FONT_SHORTHAND = re.compile(
    r"(?:^|\s)(?:[\d.]+(?:px|pt|em|rem|ex|%|mm|cm|in)|xx-small|x-small|small|medium|large|"
    r"x-large|xx-large|smaller|larger)(?:\s*/\s*\S+)?\s+(.+)$"
)


@dataclass(frozen=True)
class Problem:
    """A cluster no face in its stack can draw."""

    paper: str
    page: str
    group: str
    cluster: str
    stack: str
    reason: str


@dataclass
class GroupResult:
    """What one script's pages draw, and with which faces."""

    pages: set[str] = field(default_factory=set)
    faces: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    clusters: set[str] = field(default_factory=set)


@dataclass
class PaperResult:
    """The check of every page at one paper size."""

    paper: str
    pages: int = 0
    groups: dict[str, GroupResult] = field(default_factory=lambda: defaultdict(GroupResult))
    problems: list[Problem] = field(default_factory=list)


# --- text runs ---------------------------------------------------------------------------


def _shorthand_families(value: str) -> str | None:
    """The family list of a CSS `font` shorthand ('15px/1.4 a, b, serif' -> 'a, b, serif')."""
    m = _FONT_SHORTHAND.search(value.strip())
    return m.group(1).strip() if m else None


def _stack(node: paper._Node | None) -> str:
    """The font-family stack in effect for a node: its own or the nearest ancestor's
    `font-family`, or the family list of a `font` shorthand; an element the browser's
    own stylesheet sets a family on (`UA_STACKS`: code, kbd, pre ...) stops the search
    there; else the browser default."""
    cur = node
    while cur is not None:
        style = cur.style or {}
        fam = style.get("font-family")
        if fam and fam.strip() != "inherit":
            return fam
        short = style.get("font")
        if short and short.strip() != "inherit":
            fams = _shorthand_families(short)
            if fams:
                return fams
        if cur.tag in UA_STACKS and not (fam or short):
            return UA_STACKS[cur.tag]
        cur = cur.parent
    return DEFAULT_STACK


def text_runs(html: str) -> list[tuple[str, str]]:
    """(font stack, text) of every run of text a browser draws on the page.

    Text in `<head>`, `<style>`, `<title>` and `<script>` is not drawn and is left out.
    """
    tree = paper._Tree()
    tree.feed(html)
    rules, _ = paper._parse_css("\n".join(tree.css))
    paper._style_tree(tree.root, rules)
    runs: list[tuple[str, str]] = []
    for node in paper._walk(tree.root):
        parent = node.parent
        if node.tag != "#text" or parent is None:
            continue
        anc: paper._Node | None = parent
        hidden = False
        while anc is not None:
            if anc.tag in _SKIP_TAGS:
                hidden = True
                break
            anc = anc.parent
        if not hidden:
            runs.append((_stack(parent), node.text))
    return runs


def clusters(text: str) -> list[str]:
    """The character clusters of a text: each base with the marks, joiners and variation
    selectors after it. Spaces, control and format characters (bidi marks, the zero
    width non-joiner) draw nothing and are left out."""
    out: list[str] = []
    open_ = False  # whether the last cluster can take a mark (no space since it)
    for ch in text:
        cat = unicodedata.category(ch)
        attaches = cat in ("Mn", "Mc", "Me") or ch in _JOINERS or 0xFE00 <= ord(ch) <= 0xFE0F
        if attaches and open_:
            out[-1] += ch
            continue
        if ch.isspace() or cat in ("Cc", "Zs", "Zl", "Zp"):
            open_ = False
            continue
        if cat == "Cf":
            continue
        out.append(ch)  # a base, or a mark with no base before it (drawn on its own)
        open_ = True
    return out


def drawing_face(stack: str, cluster: str) -> str | None:
    """The first registered face in the stack that covers the whole cluster, or None."""
    registered = set(fonts.families())
    forms = [unicodedata.normalize("NFC", cluster), unicodedata.normalize("NFD", cluster)]
    for fam in paper.families(stack):
        if fam not in registered:
            continue
        for form in forms:
            if all(fonts.covers(fam, ord(c)) for c in form if c not in _JOINERS):
                return fam
    return None


def _reason(stack: str, cluster: str) -> str:
    registered = [f for f in paper.families(stack) if f in set(fonts.families())]
    if not registered:
        return "its stack names no registered face"
    lacking = [
        c
        for c in unicodedata.normalize("NFC", cluster)
        if c not in _JOINERS and not any(fonts.covers(f, ord(c)) for f in registered)
    ]
    if lacking:
        names = ", ".join(f"U+{ord(c):04X} {unicodedata.name(c, '?')}" for c in lacking)
        return f"no face in its stack has {names}"
    return "no one face in its stack has the whole cluster"


_MEMO: dict[str, tuple[tuple[str, str, str | None], ...]] = {}


def _page_clusters(key: str, html: str) -> tuple[tuple[str, str, str | None], ...]:
    """(stack, cluster, face) of every distinct cluster on a page (memoised by content)."""
    if key in _MEMO:
        return _MEMO[key]
    seen = {}
    for stack, text in text_runs(html):
        for cl in clusters(text):
            if (stack, cl) not in seen:
                seen[(stack, cl)] = drawing_face(stack, cl)
    _MEMO[key] = tuple((s, c, f) for (s, c), f in sorted(seen.items()))
    return _MEMO[key]


def _key(html: str) -> str:
    """The page's identity for the memo: its content without the @page rule."""
    return hashlib.sha256(paper._PAGE_RULE.sub("", html).encode("utf-8")).hexdigest()


def check_page(html: str) -> list[tuple[str, str, str | None]]:
    """(stack, cluster, face or None) of every distinct cluster drawn on the page."""
    return list(_page_clusters(_key(html), html))


# --- every page ----------------------------------------------------------------------------


def pages(paper_id: str, start: date = REFERENCE_DATE) -> list[tuple[str, tuple[str, ...], str]]:
    """(file name, script groups, html) of every page at a paper size: the site's pages
    as `hand-script site` writes them (each workbook only at its own paper), the index,
    and the pages built from the practice log, here from an empty log."""
    from hand_script import packet, report, review, scripts, sequencing, site, today

    out = []
    all_pages = site.pages(start)
    for p in all_pages:
        if p.kind.startswith("workbook"):
            if p.kind != f"workbook-{paper_id}":
                continue
            html = p.html
        else:
            html = paper.apply(p.html, paper_id)
        out.append((p.filename, p.groups, site.add_bar(html)))
    out.append(("index.html", (site.CROSS,), site.render_index(all_pages, start)))
    for sid in scripts.available():
        html = packet.packet(scripts.load(sid), [], start)
        out.append((f"packet-{sid}.html", (sid,), paper.apply(html, paper_id)))
    log_pages = {
        "report.html": report.render_report(report.build_report([], start)),
        "next.html": sequencing.render_next(sequencing.next_step([], start)),
        "review.html": review.review(start, 7),
        "today.html": today.render_today(today.build_today([], start)),
    }
    for name, html in log_pages.items():
        out.append((name, (site.CROSS,), paper.apply(html, paper_id)))
    return out


def check(paper_id: str, start: date = REFERENCE_DATE) -> PaperResult:
    """The glyph check of every page at one paper size."""
    result = PaperResult(paper_id)
    for name, groups, html in pages(paper_id, start):
        result.pages += 1
        for stack, cl, face in check_page(html):
            for g in groups:
                gr = result.groups[g]
                gr.pages.add(name)
                gr.clusters.add(cl)
                if face is not None:
                    gr.faces[face].add(cl)
            if face is None:
                for g in groups:
                    result.problems.append(
                        Problem(paper_id, name, g, cl, stack, _reason(stack, cl))
                    )
    return result


@cache
def check_all(start: date = REFERENCE_DATE) -> tuple[PaperResult, ...]:
    """The check at every paper size, A4 first (cached)."""
    return tuple(check(p, start) for p in paper.PAPERS)


# --- the report ----------------------------------------------------------------------------


def _group_names() -> dict[str, str]:
    from hand_script import site

    names = {g.key: g.name for g in site.groups()}
    names[site.CROSS] = "Cross-script pages"
    return names


def render_markdown(results: tuple[PaperResult, ...] | None = None) -> str:
    """`docs/GLYPHS.md`: the faces, then per script what its pages draw and with what,
    and what is still undrawable at each paper size."""
    results = results or check_all()
    names = _group_names()
    reg = fonts.load()["faces"]
    lines = [
        "# Glyph check: every glyph on every sheet draws",
        "",
        "Generated by `hand-script glyphs --write`; `tests/test_glyphs.py` keeps it identical to "
        "the generator. Every page `hand-script site` makes (with its pages dated from "
        f"{REFERENCE_DATE.isoformat()}), the site index, and the pages made from the practice "
        "log (packets, report, next, review, today; here from an empty log) are read as a "
        "browser reads them: each run of text takes the font stack its CSS gives it, and each "
        "character cluster (a letter and its marks) is drawn by the first face of that stack "
        "that has every code point of it. Only the faces of the font registry "
        "(`src/hand_script/data/fonts.json`) count, so a cluster passes only when a face the "
        "repository may ship draws it, never a system font or a missing-glyph box.",
        "",
        "## Faces",
        "",
        "All are under the SIL Open Font License 1.1, which allows them to be bundled and "
        "redistributed with the sheets. `hand-script fonts --fetch` downloads them (pinned, "
        "SHA-256 verified) into `fonts/`.",
        "",
        "| Face | Version | Licence | Clusters drawn |",
        "| --- | --- | --- | --- |",
    ]
    first = results[0]
    drawn: dict[str, set[str]] = defaultdict(set)
    for gr in first.groups.values():
        for face, cls in gr.faces.items():
            drawn[face] |= cls
    for f in reg:
        lines.append(
            f"| {f['family']} | {f['version']} | [{f['license']}]({f['license_url']}) | "
            f"{len(drawn.get(f['family'], ()))} |"
        )
    lines += [
        "",
        "## Pages by script",
        "",
        "A page about several scripts counts under each of them. Undrawable: clusters that no "
        "face of their stack draws, at each paper size.",
        "",
        "| Script | Pages | Distinct clusters | Drawn by | "
        + " | ".join(f"Undrawable ({paper.get(r.paper).name})" for r in results)
        + " |",
        "| --- | --- | --- | --- | " + " | ".join("---" for _ in results) + " |",
    ]
    order = list(names)
    keys = sorted(first.groups, key=lambda k: (order.index(k) if k in order else len(order), k))
    for key in keys:
        gr = first.groups[key]
        faces = ", ".join(
            f"{f} {len(c)}"
            for f, c in sorted(gr.faces.items(), key=lambda kv: (-len(kv[1]), kv[0]))
        )
        counts = []
        for r in results:
            bad = {p.cluster for p in r.problems if p.group == key}
            counts.append(str(len(bad)))
        lines.append(
            f"| {names.get(key, key)} | {len(gr.pages)} | {len(gr.clusters)} | {faces} | "
            + " | ".join(counts)
            + " |"
        )
    lines += ["", "## Still undrawable", ""]
    problems = [p for r in results for p in r.problems]
    if not problems:
        lines.append(
            f"None: at {' and '.join(paper.get(r.paper).name for r in results)}, every cluster "
            f"on all {first.pages} pages is drawn by a registered face of its stack."
        )
    else:
        lines += ["| Paper | Page | Cluster | Stack | Why |", "| --- | --- | --- | --- | --- |"]
        seen = set()
        for p in problems:
            row = (p.paper, p.page, p.cluster, p.stack, p.reason)
            if row in seen:
                continue
            seen.add(row)
            lines.append(
                f"| {paper.get(p.paper).name} | {p.page} | {p.cluster} | `{p.stack}` | {p.reason} |"
            )
    return "\n".join(lines) + "\n"


def summary(results: tuple[PaperResult, ...] | None = None) -> list[str]:
    """One line per paper size, then one per undrawable cluster."""
    results = results or check_all()
    out = []
    for r in results:
        n = len({p.cluster for p in r.problems})
        out.append(
            f"{paper.get(r.paper).name}: {r.pages} pages, "
            f"{sum(len(g.clusters) for g in r.groups.values())} clusters by script, "
            + (f"{n} undrawable" if n else "every cluster drawn by a registered face")
        )
        for p in r.problems:
            out.append(f"  {p.page}: {p.cluster!r} in {p.stack}: {p.reason}")
    return out
