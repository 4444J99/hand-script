"""Static offline site: every generated sheet in one folder with a searchable index.

`build_site(out, start)` writes, flat into `out`, every page the other commands
generate from the committed data (the letter, copy, forms, family-tree and
numerals/punctuation/dates sheets, the self-assessment rubrics,
the vocabulary list and fold-over vocabulary self-test,
the confusable-letter tell-apart sheet, minimal pairs and an unweighted review pack
(dated `start`; the log-weighted pack comes from `hand-script confusables`),
both workbooks per script, one daily page per script, the exemplar glyph sheets,
the Latin hand sheets, the concept sheets, the look-alike sheet, the atlas, the typology atlas, the
opening-passages sheet and the 12-week plan), and an `index.html` listing them by
script and by kind of sheet. The pages are kept flat because the atlas and the
family tree link to sibling sheets by bare file name.

Nothing is fetched: the index's CSS and search script are inline, and the pages are
the same self-contained HTML the commands write, with a small screen-only bar added
(a link back to the index and a print button) that is hidden in print. The output
depends only on the data and `start`, so a build with the same `start` is
byte-identical. The practice log is never read: the packet and the progress report,
which are built from it, are not part of the site.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from html import escape
from pathlib import Path

from hand_script import (
    assess,
    confusables,
    daily,
    family_history,
    fonts,
    hands,
    paper,
    plan,
    scripts,
    sheets,
    typology_atlas,
    vocabulary,
    workbook,
)
from hand_script.atlas import render_atlas
from hand_script.concepts import concept_view, render_concept_sheet
from hand_script.etymology import load_lexical_network
from hand_script.lookalikes import render_do_not_confuse_sheet
from hand_script.paper import FONT_FACES
from hand_script.practice import render_glyph_sheet, render_practice_sheet
from hand_script.scripts import load_script_catalog
from hand_script.study_resources import load_study_resources

CROSS = "cross-script"  # group key for pages that cover many scripts at once

# Kinds of sheet, in index order: (kind, heading).
KINDS: tuple[tuple[str, str], ...] = (
    ("letters", "Letter sheets"),
    ("copy", "Line-copy sheets"),
    ("forms", "Forms sheets"),
    ("family-tree", "Family tree"),
    ("joining", "Joining sheets"),
    ("conventions", "Numerals, punctuation and dates sheets"),
    ("key", "Answer keys"),
    ("rubric", "Self-assessment rubrics"),
    ("vocabulary", "Vocabulary lists"),
    ("vocab-test", "Vocabulary self-tests"),
    ("confusables", "Confusable letters: tell-apart sheets"),
    ("minimal-pairs", "Confusable letters: minimal pairs"),
    ("confusables-review", "Confusable letters: review packs (unweighted)"),
    ("workbook-a4", "Workbooks, A4"),
    ("workbook-letter", "Workbooks, US Letter"),
    ("daily", "Daily copy-and-translate pages"),
    ("glyph", "Exemplar glyph sheets"),
    ("hand", "Latin hand exemplar sheets"),
    ("concept", "Concept sheets (one concept in every script)"),
    ("reference", "Reference charts"),
    ("plan", "12-week study plan"),
)
KIND_LABEL = dict(KINDS)

BAR_CSS = (
    "<style>.hs-site-bar{position:fixed;top:6px;right:6px;z-index:1000;display:flex;gap:6px;"
    "font:13px/1.2 system-ui,sans-serif}.hs-site-bar a,.hs-site-bar button{background:#fff;"
    "color:#111;border:1px solid #888;border-radius:4px;padding:4px 8px;text-decoration:none;"
    "cursor:pointer;font:inherit}@media print{.hs-site-bar{display:none!important}}</style>"
)
BAR = (
    '<nav class="hs-site-bar" dir="ltr"><a href="index.html">Index</a>'
    '<button type="button" onclick="window.print()">Print</button></nav>'
)


@dataclass(frozen=True)
class Page:
    """One page of the site: its file name, title, kind and the script groups it is listed under."""

    filename: str
    title: str
    kind: str
    groups: tuple[str, ...]
    html: str


@dataclass(frozen=True)
class Group:
    """A script as listed in the index: its key, display name and search terms."""

    key: str
    name: str
    terms: tuple[str, ...]


def add_bar(page_html: str) -> str:
    """Add the screen-only index link and print button to a page; print output is unchanged."""
    page_html = page_html.replace("</head>", BAR_CSS + "</head>", 1)
    match = re.search(r"<body[^>]*>", page_html)
    if match is None:
        raise ValueError("page has no <body> tag")
    return page_html[: match.end()] + BAR + page_html[match.end() :]


def groups() -> list[Group]:
    """Script groups: one per alphabet data file, then catalog scripts with no data file."""
    cat = load_script_catalog()
    aliases = load_study_resources().aliases
    catalog_names = {s.id: s.name for s in cat.scripts}
    out = []
    covered = set()
    for sid in scripts.available():
        data = scripts.load(sid)
        cid = aliases.get(sid, sid)
        covered.add(cid)
        terms = {sid, data.get("name", sid), cid}
        if cid in catalog_names:
            terms.add(catalog_names[cid])
        out.append(Group(sid, data.get("name", sid), tuple(sorted(terms))))
    for s in cat.scripts:
        if s.id not in covered:
            out.append(Group(s.id, s.name, tuple(sorted({s.id, s.name}))))
    out.append(Group(CROSS, "Cross-script", ("cross-script", "all scripts")))
    return out


def files_for_catalog(catalog_id: str) -> tuple[str, ...]:
    """The script groups a catalog script id is listed under (its alphabet files, or itself)."""
    aliases = load_study_resources().aliases
    files = [sid for sid in scripts.available() if aliases.get(sid, sid) == catalog_id]
    return tuple(files) if files else (catalog_id,)


def pages(start: date) -> list[Page]:
    """Every page of the site, rendered; `start` fixes the daily pages and the plan."""
    result: list[Page] = []
    for sid in scripts.available():
        data = scripts.load(sid)
        name = data.get("name", sid)
        for kind, fn in sheets.sheet_kinds(data):
            title = f"{name}: {KIND_LABEL[kind].rstrip('s').lower()}"
            if kind == "family-tree":
                title = f"{name}: family tree"
            result.append(Page(f"{sid}-{kind}.html", title, kind, (sid,), fn(data)))
        result.append(
            Page(
                f"{sid}-rubric.html",
                f"{name}: self-assessment rubric",
                "rubric",
                (sid,),
                assess.rubric_sheet(data),
            )
        )
        if vocabulary.vocabulary(data):
            result.append(
                Page(
                    f"{sid}-vocabulary.html",
                    f"{name}: vocabulary list",
                    "vocabulary",
                    (sid,),
                    vocabulary.word_list_sheet(data),
                )
            )
            result.append(
                Page(
                    f"{sid}-vocab-test.html",
                    f"{name}: vocabulary self-test",
                    "vocab-test",
                    (sid,),
                    vocabulary.self_test_sheet(data),
                )
            )
        result.append(
            Page(
                f"{sid}-confusables.html",
                f"{name}: confusable letters, tell them apart",
                "confusables",
                (sid,),
                confusables.tell_apart_sheet(data),
            )
        )
        result.append(
            Page(
                f"{sid}-minimal-pairs.html",
                f"{name}: confusable letters, minimal pairs",
                "minimal-pairs",
                (sid,),
                confusables.minimal_pairs_sheet(data),
            )
        )
        result.append(
            Page(
                f"{sid}-confusables-review.html",
                f"{name}: confusable letters, review pack (no log read)",
                "confusables-review",
                (sid,),
                confusables.review_sheet(data, [], start),
            )
        )
        for paper_id in workbook.PAPERS:
            result.append(
                Page(
                    workbook.filename(sid, paper_id),
                    f"{name}: workbook ({workbook.PAPERS[paper_id].name})",
                    f"workbook-{paper_id}",
                    (sid,),
                    workbook.workbook(data, paper_id),
                )
            )

    rot = daily.rotation()
    for i in range(len(rot)):
        day = start + timedelta(days=i)
        script = daily.pick(day, rot)["script"]
        result.append(
            Page(
                f"daily-{day.isoformat()}.html",
                f"Daily page {day.isoformat()}: {script['name']}",
                "daily",
                (script["id"],),
                daily.daily(day, 1),
            )
        )

    cat = load_script_catalog()
    for spec in cat.scripts:
        result.append(
            Page(
                f"glyph-{spec.id}.html",
                f"{spec.name}: exemplar glyph sheet",
                "glyph",
                files_for_catalog(spec.id),
                render_glyph_sheet(spec.id, catalog=cat),
            )
        )

    doc = hands.load_hands()
    for hand in doc["hands"]:
        result.append(
            Page(
                f"hand-{hand['id']}.html",
                f"Latin hand: {hand['name']}",
                "hand",
                ("latin",),
                hands.hand_sheet(hand),
            )
        )

    net = load_lexical_network()
    for cluster in net.clusters:
        view = concept_view(cluster.id, network=net)
        groups_of = sorted({g for c in view.scripts for g in files_for_catalog(c)})
        result.append(
            Page(
                f"concept-{cluster.id}.html",
                f"Concept: {cluster.title}",
                "concept",
                (CROSS, *groups_of),
                render_concept_sheet(cluster.id, network=net),
            )
        )

    result.append(
        Page(
            "do-not-confuse.html",
            "Do not confuse: look-alike letters across scripts",
            "reference",
            (CROSS,),
            render_do_not_confuse_sheet(None),
        )
    )
    result.append(
        Page(
            "atlas.html",
            "Comparative script, root and canon atlas",
            "reference",
            (CROSS,),
            render_atlas(),
        )
    )
    result.append(
        Page(
            "typology-atlas.html",
            "Typology atlas: how each writing system works",
            "reference",
            (CROSS, *scripts.available()),
            typology_atlas.render(),
        )
    )
    for fam in family_history.families():
        files = [g for cid in family_history.members(fam) for g in files_for_catalog(cid)]
        result.append(
            Page(
                family_history.page_name(fam),
                f"History: {fam.name}",
                "reference",
                (CROSS, *files),
                family_history.render(fam),
            )
        )
    result.append(
        Page(
            "opening-passages.html",
            "Opening passages: multi-script practice sheet",
            "reference",
            (CROSS,),
            render_practice_sheet(),
        )
    )
    built = plan.build_plan(start)
    result.append(
        Page(
            f"plan-{start.isoformat()}.html",
            f"12-week study plan from {start.isoformat()} ({built.track})",
            "plan",
            (CROSS,),
            plan.render_plan(built),
        )
    )
    return result


INDEX_CSS = """
:root { color-scheme: light; }
body { font: 15px/1.45 system-ui, -apple-system, "Segoe UI", sans-serif; margin: 0 auto;
  max-width: 980px; padding: 16px; color: #111; background: #fff; }
h1 { font-size: 1.6rem; margin: 0 0 4px; }
h2 { font-size: 1.25rem; border-bottom: 1px solid #ccc; padding-bottom: 4px; margin-top: 28px; }
h3 { font-size: 1.05rem; margin: 18px 0 4px; }
p.lede { color: #444; margin: 0 0 12px; }
.search { position: sticky; top: 0; background: #fff; padding: 8px 0; z-index: 1; }
.search input { width: 100%; box-sizing: border-box; font: inherit; padding: 8px 10px;
  border: 1px solid #888; border-radius: 4px; }
nav.toc a { margin-right: 12px; }
ul { margin: 0; padding-left: 20px; }
li { margin: 2px 0; }
.kind { color: #666; font-size: 0.9em; }
.count { color: #666; font-weight: normal; font-size: 0.9em; }
[hidden] { display: none !important; }
@media print { .search, nav.toc { display: none; } }
"""

INDEX_JS = """
(function () {
  var box = document.getElementById('q');
  var items = Array.prototype.slice.call(document.querySelectorAll('[data-search]'));
  var sections = Array.prototype.slice.call(document.querySelectorAll('[data-section]'));
  var empty = document.getElementById('none');
  function apply() {
    var q = box.value.trim().toLowerCase();
    var shown = 0;
    items.forEach(function (el) {
      var hit = !q || el.getAttribute('data-search').indexOf(q) !== -1;
      el.hidden = !hit;
      if (hit) { shown++; }
    });
    sections.forEach(function (sec) {
      sec.hidden = !sec.querySelector('[data-search]:not([hidden])');
    });
    empty.hidden = shown > 0;
  }
  box.addEventListener('input', apply);
  if (location.hash.indexOf('#q=') === 0) {
    box.value = decodeURIComponent(location.hash.slice(3));
  }
  apply();
})();
"""


def _search_terms(page: Page, by_key: dict[str, Group]) -> str:
    terms = []
    for g in page.groups:
        terms.extend(by_key[g].terms)
    terms.append(page.title)
    return escape(" ".join(terms).lower())


def render_index(all_pages: list[Page], start: date) -> str:
    """The index: every page listed by script and by kind, filterable by script name."""
    grps = groups()
    by_key = {g.key: g for g in grps}
    for p in all_pages:
        for g in p.groups:
            if g not in by_key:
                raise ValueError(f"page {p.filename} lists unknown script group {g!r}")

    script_parts = []
    for g in grps:
        listed = [p for p in all_pages if g.key in p.groups]
        if not listed:
            continue
        terms = escape(" ".join(g.terms).lower())
        rows = "".join(
            f'<li data-search="{terms} {escape(p.title.lower())}"><a href="{escape(p.filename)}">'
            f'{escape(p.title)}</a> <span class="kind">({escape(KIND_LABEL[p.kind])})</span></li>'
            for p in listed
        )
        script_parts.append(
            f'<section data-section id="script-{escape(g.key)}"><h3>{escape(g.name)} '
            f'<span class="count">{len(listed)} pages</span></h3><ul>{rows}</ul></section>'
        )

    kind_parts = []
    for kind, label in KINDS:
        listed = [p for p in all_pages if p.kind == kind]
        if not listed:
            continue
        rows = "".join(
            f'<li data-search="{_search_terms(p, by_key)}"><a href="{escape(p.filename)}">'
            f"{escape(p.title)}</a></li>"
            for p in listed
        )
        kind_parts.append(
            f'<section data-section id="kind-{escape(kind)}"><h3>{escape(label)} '
            f'<span class="count">{len(listed)}</span></h3><ul>{rows}</ul></section>'
        )

    return (
        "<!doctype html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>hand-script sheets</title><style>{FONT_FACES}{INDEX_CSS}</style></head><body>"
        "<h1>hand-script sheets</h1>"
        f'<p class="lede">{len(all_pages)} printable pages, generated from the data files. '
        f"Daily pages and the plan start {start.isoformat()}. Open any page and use its "
        "<em>Print</em> button (top right; it is not printed). Workbooks print on the paper "
        "named in their title, scale 100%, headers and footers off.</p>"
        '<div class="search"><label for="q">Search by script name</label> '
        '<input id="q" type="search" placeholder="e.g. Greek, Devanagari, runes" '
        'autocomplete="off"></div>'
        '<p id="none" hidden>No page matches that script name.</p>'
        '<nav class="toc"><a href="#by-script">By script</a><a href="#by-kind">By kind of sheet</a>'
        "</nav>"
        f'<h2 id="by-script">By script</h2>{"".join(script_parts)}'
        f'<h2 id="by-kind">By kind of sheet</h2>{"".join(kind_parts)}'
        f"<script>{INDEX_JS}</script></body></html>\n"
    )


def build_site(out: Path, start: date, paper_id: str = paper.DEFAULT) -> list[Path]:
    """Write every page and `index.html` into `out`; return the written paths, index last.

    Every sheet is set for `paper_id` ('a4' or 'letter'); the workbooks, which come
    in both sizes, keep their own. The shipped fonts go into `out/fonts/`.
    """
    paper.get(paper_id)
    out.mkdir(parents=True, exist_ok=True)
    all_pages = pages(start)
    names = [p.filename for p in all_pages]
    dupes = sorted({n for n in names if names.count(n) > 1})
    if dupes or "index.html" in names:
        raise ValueError(f"duplicate page file names: {dupes or ['index.html']}")
    written = []
    for p in all_pages:
        path = out / p.filename
        html = p.html if p.kind.startswith("workbook") else paper.apply(p.html, paper_id)
        path.write_text(add_bar(html), encoding="utf-8")
        written.append(path)
    index = out / "index.html"
    index.write_text(render_index(all_pages, start), encoding="utf-8")
    written.append(index)
    fonts.install(out)
    return written
