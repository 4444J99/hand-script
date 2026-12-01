"""Every glyph on every page draws: no missing-glyph boxes, no wrong-font fallbacks.

For each page the commands make, at A4 and at US Letter, `check` takes every run
of text with the font stack it inherits through the page's print styles
(`paper.text_runs`) and splits it into clusters (a base character with its
combining marks). Each cluster is drawn by the first family in its stack that can
draw all of it. A family counts only when its drawing is known: a shipped font
(`hand_script.fonts`, read from its character map) or, for printable ASCII and
Latin-1 alone, a generic family, which every browser fills. A system face such as
`Geeza Pro` may also be there, but nothing guarantees it, so it is passed over.

Three faults are reported (`Problem.kind`):

- `missing`: some character of the cluster is in no counted face of its stack, so
  a reader without the right system font sees a missing-glyph box;
- `split`: each character is drawable but no one face draws the whole cluster, so
  a combining mark is set in another font than its base and lands detached;
- `wrong-font`: a letter, mark or digit is drawn, but by a face that is not one for
  its script (`paper.SCRIPT_FONTS`), so it shows in a stranger's design. A script's
  punctuation (the Armenian full stop in an English sentence) may take the face of
  the text around it.

`report` writes the per-script account and the shipped fonts with their licences
(`docs/GLYPHS.md`, kept identical by a test), and lists whatever is still
undrawable.
"""

from __future__ import annotations

import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from functools import cache, lru_cache

from hand_script import fonts, paper

KINDS = ("missing", "split", "wrong-font")
CJK_SUBSET = frozenset({"han", "kana", "hangul"})  # scripts drawn by the subset CJK faces
START = date(2026, 12, 1)  # fixes the dated pages (plan, daily, today) of the report

# Drawn by every generic family in every browser: printable ASCII and Latin-1.
GENERIC_SAFE = frozenset(range(0x20, 0x7F)) | frozenset(range(0xA0, 0x100))
# Characters that draw nothing: joiners, bidi controls, variation selectors.
_IGNORABLE = frozenset(
    {0x00AD, 0x034F, 0x061C, 0x180E, 0xFEFF}.union(
        range(0x200B, 0x2010),
        range(0x202A, 0x202F),
        range(0x2060, 0x2070),
        range(0xFE00, 0xFE10),
        range(0xE0100, 0xE01F0),
    )
)


@dataclass(frozen=True)
class Problem:
    """One cluster on one page that does not draw as it should."""

    page: str
    paper: str
    script: str
    cluster: str
    kind: str  # one of KINDS
    detail: str

    def __str__(self) -> str:
        cps = " ".join(f"U+{ord(c):04X}" for c in self.cluster)
        where = f"{self.page} [{self.paper}] {self.script}"
        return f"{where}: {self.kind} {self.cluster!r} ({cps}) {self.detail}"


def ignorable(ch: str) -> bool:
    """Whether a character draws nothing of its own (space, control, joiner)."""
    cp = ord(ch)
    return ch.isspace() or cp in _IGNORABLE or unicodedata.category(ch) in ("Cc", "Zl", "Zp")


def script_key(ch: str) -> str:
    """The script a character is checked under: a `SCRIPT_FONTS` key, or latin,
    greek, cyrillic, or common for digits, punctuation and symbols."""
    key = paper.script_of(ch)
    if key:
        return key
    name = unicodedata.name(ch, "")
    for prefix in ("LATIN", "GREEK", "CYRILLIC"):
        if name.startswith(prefix):
            return prefix.lower()
    if name.startswith("COMBINING"):
        return "latin"
    return "common"


def clusters(text: str) -> list[str]:
    """The text cut into base characters, each with its combining marks.

    A mark joins the cluster before it when that cluster starts with a letter or a
    digit and nothing but joiners stands between them; a mark after a space or a
    bracket (`virama (्)`) is shown on its own and is a cluster by itself. Spaces and
    ignorables are dropped.
    """
    out: list[str] = []
    attach = False
    for ch in text:
        if ch.isspace():
            attach = False
            continue
        if ignorable(ch):
            continue
        if attach and unicodedata.category(ch).startswith("M"):
            out[-1] += ch
        else:
            out.append(ch)
            attach = unicodedata.category(ch)[0] in "LNM"
    return out


def _draws(family: str, cps: Iterable[int]) -> bool:
    if family.lower() in paper.GENERIC:
        return all(cp in GENERIC_SAFE for cp in cps)
    cover = fonts.coverage(family)
    return bool(cover) and all(cp in cover for cp in cps)


def face_for(cluster: str, stack: Sequence[str]) -> str | None:
    """The first family of `stack` known to draw the whole cluster, or None."""
    cps = [ord(c) for c in cluster]
    for family in stack:
        if _draws(family, cps):
            return family
    return None


@cache
def judge(cluster: str, stack_css: str) -> tuple[str | None, tuple[str, str] | None]:
    """The face that draws a cluster set in `stack_css`, and its fault `(kind, detail)`
    if it does not draw as it should."""
    stack = paper.families(stack_css)
    face = face_for(cluster, stack)
    key = script_key(cluster[0])
    if face is None:
        lost = [c for c in cluster if face_for(c, stack) is None]
        if lost:
            names = ", ".join(unicodedata.name(c, f"U+{ord(c):04X}") for c in lost)
            hint = ""
            if any(script_key(c) in CJK_SUBSET for c in lost):
                hint = "; the CJK faces are subsets: add it with tools/build_fonts.py"
            return None, ("missing", f"no face in the stack draws {names}{hint}")
        return None, ("split", "no one face draws the base with its marks")
    if key in paper.SCRIPT_FONTS and unicodedata.category(cluster[0])[0] in "LMN":
        allowed = {f.lower() for f in paper.SCRIPT_FONTS[key]}
        if face.lower() not in allowed:
            return face, ("wrong-font", f"drawn by {face}, not a {key} face")
    return face, None


_Drawn = tuple[tuple[str, str, str, int], ...]


def _drawn(html: str) -> _Drawn:
    """`(cluster, font stack, element label, count)` for everything a page draws, in
    page order. A page's `@page` rules (its paper) cannot change a font, so pages
    that differ only there share one analysis."""
    return _drawn_cached(paper.strip_page_rules(html))


@lru_cache(maxsize=1024)
def _drawn_cached(html: str) -> _Drawn:
    counts: Counter[tuple[str, str, str]] = Counter()
    for text, stack_css, label in paper.text_runs(html):
        for cl in clusters(text):
            counts[(cl, stack_css, label)] += 1
    return tuple((cl, st, label, n) for (cl, st, label), n in counts.items())


def check(html: str, page: str = "page", paper_id: str = paper.DEFAULT) -> list[Problem]:
    """Every cluster of a rendered page that does not draw as it should."""
    found: dict[tuple[str, str], Problem] = {}
    for cl, stack_css, label, _n in _drawn(html):
        _face, fault = judge(cl, stack_css)
        if fault and (cl, fault[0]) not in found:
            kind, detail = fault
            found[(cl, kind)] = Problem(
                page, paper_id, script_key(cl[0]), cl, kind, f"in {label}: {detail}"
            )
    return sorted(found.values(), key=lambda p: (p.script, p.cluster, p.kind))


def _per_paper(name: str, kind: str, html: str) -> Iterable[tuple[str, str]]:
    """(paper id, page html) for each paper the page is printed on."""
    for pid in paper.PAPERS:
        if kind.startswith("workbook"):
            if name.endswith(f"-{pid}.html"):
                yield pid, html  # each workbook file is laid out for one paper
        else:
            yield pid, paper.apply(html, pid)


def check_pages(pages: Iterable[tuple[str, str, str]]) -> list[Problem]:
    """Every problem on `(file name, kind, html)` pages, each at every paper size."""
    out = []
    for name, kind, html in pages:
        for pid, page in _per_paper(name, kind, html):
            out += check(page, name, pid)
    return out


def default_pages(start: date = START) -> list[tuple[str, str, str]]:
    """`(file name, kind, html)` of every page the commands make with an empty log."""
    from hand_script import packet, report, review, scripts, sequencing, site, today

    out = [(p.filename, p.kind, p.html) for p in site.pages(start)]
    for sid in scripts.available():
        out.append((f"packet-{sid}.html", "packet", packet.packet(scripts.load(sid), [], start)))
    out.append(("report.html", "report", report.render_report(report.build_report([], start))))
    out.append(("next.html", "next", sequencing.render_next(sequencing.next_step([], start))))
    out.append(("review.html", "review", review.review(start, 7)))
    out.append(("today.html", "today", today.render_today(today.build_today([], start))))
    return out


# --- the per-script account -----------------------------------------------------------


@dataclass
class ScriptCoverage:
    """What one script needs drawn across the pages, and what draws it."""

    script: str
    characters: set[str]
    faces: Counter
    pages: set[str]
    papers: set[str]
    problems: list[Problem]


def coverage(pages: Iterable[tuple[str, str, str]]) -> dict[str, ScriptCoverage]:
    """Per script: the clusters on the pages, the faces that draw them, the problems."""
    rows: dict[str, ScriptCoverage] = {}
    for name, kind, html in pages:
        for pid, page in _per_paper(name, kind, html):
            for cl, stack_css, _label, n in _drawn(page):
                key = script_key(cl[0])
                if key not in rows:
                    rows[key] = ScriptCoverage(key, set(), Counter(), set(), set(), [])
                row = rows[key]
                row.characters.add(cl)
                row.pages.add(name)
                row.papers.add(pid)
                row.faces[judge(cl, stack_css)[0] or "(none)"] += n
            for prob in check(page, name, pid):
                rows[prob.script].problems.append(prob)
    return dict(sorted(rows.items()))


def _md(text: str) -> str:
    return text.replace("|", "\\|")


def report(pages: Iterable[tuple[str, str, str]] | None = None) -> str:
    """The Markdown account of `docs/GLYPHS.md`: fonts, licences, per-script coverage,
    and whatever is still undrawable."""
    pages = list(default_pages() if pages is None else pages)
    rows = coverage(pages)
    lines = [
        "# Glyph coverage",
        "",
        "Generated by `hand-script glyphs --output docs/GLYPHS.md`; `tests/test_glyphs.py`",
        "keeps it identical. Every page the commands make (the static site, a weekly",
        "packet per script, the report, next step, review and today pages, with an empty",
        f"log and the plan starting {START.isoformat()}) is checked at A4 and at US Letter:",
        "every character must be drawn by a font the repository ships, or, for printable",
        "ASCII and Latin-1, by the generic family that ends its stack; a combining mark",
        "must be drawn by its base's face; and a letter must be drawn by a face for its",
        "script. See `src/hand_script/glyphs.py`.",
        "",
        "## Shipped fonts",
        "",
        "In `src/hand_script/data/fonts/`, copied into `fonts/` beside every directory",
        "of written pages and named in each page's `@font-face` rules. Every one is",
        "under the SIL Open Font License 1.1 (`OFL-1.1`), which allows bundling with",
        "software under any licence; the licence text ships beside the fonts. Rebuild",
        "with `python tools/build_fonts.py` (needs `fontTools`).",
        "",
        "| Family | File | Version | Licence | Copyright | Code points | Source |",
        "|---|---|---|---|---|---|---|",
    ]
    for f in fonts.load():
        sub = f" (subset: {f.subset})" if f.subset else ""
        lines.append(
            f"| {f.family} | `{f.file}` | {f.version} | {f.licence} (`{f.licence_file}`) | "
            f"{_md(f.copyright)} | {f.codepoints} | {f.source}{sub} |"
        )
    lines += [
        "",
        "## Per script",
        "",
        "Clusters are distinct base characters with their marks; faces are the shipped",
        "or generic families that draw them, with the number of draws over all pages.",
        "",
        "| Script | Clusters | Pages | Papers | Drawn by | Problems |",
        "|---|---|---|---|---|---|",
    ]
    for key, row in rows.items():
        faces = ", ".join(
            f"{f} ({n})" for f, n in sorted(row.faces.items(), key=lambda x: (-x[1], x[0]))
        )
        lines.append(
            f"| {key} | {len(row.characters)} | {len(row.pages)} | "
            f"{', '.join(sorted(row.papers))} | {faces} | {len(row.problems)} |"
        )
    problems = sorted(
        {(p.script, p.cluster, p.kind, p.detail) for r in rows.values() for p in r.problems}
    )
    lines += ["", "## Still undrawable", ""]
    if not problems:
        lines.append("None: every cluster on every page draws in a face for its script.")
    else:
        by: dict[tuple[str, str, str, str], set[str]] = defaultdict(set)
        for r in rows.values():
            for p in r.problems:
                by[(p.script, p.cluster, p.kind, p.detail)].add(p.page)
        lines += ["| Script | Cluster | Code points | Fault | Pages |", "|---|---|---|---|---|"]
        for script, cl, kind, detail in problems:
            cps = " ".join(f"U+{ord(c):04X}" for c in cl)
            pages_hit = by[(script, cl, kind, detail)]
            lines.append(
                f"| {script} | {_md(cl)} | {cps} | {kind}: {_md(detail)} | "
                f"{len(pages_hit)} ({', '.join(sorted(pages_hit)[:3])}) |"
            )
    return "\n".join(lines) + "\n"
