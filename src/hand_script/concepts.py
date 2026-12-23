"""One concept across every script: a view and a printable sheet over the lexical map."""

from __future__ import annotations

import html
from dataclasses import dataclass
from typing import Any

from hand_script.etymology import (
    ConceptCluster,
    LexicalNetwork,
    LexicalNode,
    load_lexical_network,
)
from hand_script.practice import _SHEET_CSS, render_ruling_svg
from hand_script.scripts import ScriptCatalog, ScriptSpec, load_script_catalog


@dataclass(frozen=True)
class ConceptForm:
    """One written form of a concept and how it is tied to the rest of the group.

    `relation` is the label of the edge that leads to this form inside the cluster
    (`cognate`, `borrowing`, `comparison`, ...), or `anchor` for a form that only
    starts edges. `via` names the node that edge comes from.
    """

    node: LexicalNode
    relation: str
    via: str | None
    evidence: str
    # Every node a descent edge leads here from, whichever edge `relation` names.
    descends_from: tuple[str, ...] = ()


@dataclass(frozen=True)
class ConceptView:
    """A concept cluster laid out by script: roots first, then every written form."""

    cluster: ConceptCluster
    roots: tuple[LexicalNode, ...]
    forms: tuple[ConceptForm, ...]
    scripts: tuple[str, ...]

    def forms_in_script(self, script_id: str) -> tuple[ConceptForm, ...]:
        """Return the forms written in one script, in cluster order."""
        return tuple(f for f in self.forms if f.node.script == script_id)

    def languages(self) -> tuple[str, ...]:
        """Return the distinct languages of the forms, in first-seen order."""
        seen: list[str] = []
        for f in self.forms:
            if f.node.language not in seen:
                seen.append(f.node.language)
        return tuple(seen)


_INDEX_CSS = """\
table.concepts { width: 100%; border-collapse: collapse; table-layout: fixed; }
table.concepts th, table.concepts td { border-bottom: 0.3mm solid #bbbbbb; padding: 1mm 1.5mm;
  text-align: left; vertical-align: top; overflow-wrap: anywhere; font-size: 9pt; }
table.concepts tr { break-inside: avoid; }
table.concepts thead { display: table-header-group; }
"""


def concept_view(
    cluster_id: str,
    *,
    network: LexicalNetwork | None = None,
    catalog: ScriptCatalog | None = None,
) -> ConceptView:
    """Collect every node of a cluster and group the lexemes by script.

    Raises:
        KeyError: If the cluster id is unknown.
    """
    cat = catalog or load_script_catalog()
    net = network or load_lexical_network(script_catalog=cat)
    clusters = net.clusters_by_id()
    if cluster_id not in clusters:
        raise KeyError(f"unknown concept '{cluster_id}' (known: {', '.join(sorted(clusters))})")
    edges = net.get_cluster_edges(cluster_id)
    nodes = net.nodes_by_id()

    ordered: list[str] = []
    for e in edges:
        for nid in (e.source, e.target):
            if nid not in ordered:
                ordered.append(nid)
    incoming: dict[str, Any] = {}
    for e in edges:
        incoming.setdefault(e.target, e)

    roots = tuple(nodes[n] for n in ordered if nodes[n].kind == "root")
    forms: list[ConceptForm] = []
    for nid in ordered:
        node = nodes[nid]
        if node.kind == "root":
            continue
        edge = incoming.get(nid)
        parents = tuple(
            e.source for e in edges if e.target == nid and e.relation in INHERITED_RELATIONS
        )
        if edge is None:
            forms.append(ConceptForm(node=node, relation="anchor", via=None, evidence=""))
        else:
            forms.append(
                ConceptForm(
                    node=node,
                    relation=edge.relation,
                    via=edge.source,
                    evidence=edge.evidence,
                    descends_from=parents,
                )
            )
    script_order = [s.id for s in cat.scripts]
    used = {f.node.script for f in forms}
    return ConceptView(
        cluster=clusters[cluster_id],
        roots=roots,
        forms=tuple(forms),
        scripts=tuple(s for s in script_order if s in used),
    )


def format_concept_view(view: ConceptView, network: LexicalNetwork | None = None) -> str:
    """Render a concept view as plain text for the terminal."""
    net = network or load_lexical_network()
    nodes = net.nodes_by_id()
    lines = [view.cluster.title, view.cluster.summary]
    for root in view.roots:
        lines.append(f"Root: {root.form} ({root.language}) '{root.gloss}'")
    lines.append(f"{len(view.forms)} forms in {len(view.scripts)} scripts")
    for sid in view.scripts:
        lines.append(f"[{sid}]")
        for f in view.forms_in_script(sid):
            via = f" <- {nodes[f.via].form}" if f.via else ""
            lines.append(
                f"  {f.node.form}  {f.node.transliteration}  ({f.node.language}) "
                f"'{f.node.gloss}'  [{f.relation}{via}]"
            )
    return "\n".join(lines)


_CONCEPT_CSS = """\
.form-row { display: flex; align-items: baseline; gap: 10px; margin: 6px 0 2px; }
.form-specimen { font-size: 18pt; min-width: 22mm; flex: 0 0 auto; }
.form-meta { font-size: 8.8pt; color: #333333; }
.root-line { font-size: 10pt; margin: 2px 0; }
"""


def _form_rows(
    spec: ScriptSpec,
    forms: tuple[ConceptForm, ...],
    nodes: dict[str, LexicalNode],
) -> list[str]:
    """Each form with its relation badge and evidence, over a trace row in the script's ruling."""
    text_dir = "rtl" if spec.direction == "rtl" else "ltr"
    rows: list[str] = []
    for f in forms:
        via = f" from <bdi>{html.escape(nodes[f.via].form)}</bdi>" if f.via else ""
        evidence = f" — {html.escape(f.evidence)}" if f.evidence else ""
        trace = f.node.form if spec.ruling == "square-grid" else f"{f.node.form}   " * 3
        rows.append(
            '<div class="form-row">'
            f'<span class="form-specimen" dir="{text_dir}">'
            f"<bdi>{html.escape(f.node.form)}</bdi></span>"
            f'<span class="form-meta"><strong>{html.escape(f.node.transliteration)}</strong>'
            f" · {html.escape(f.node.language)} · {html.escape(f.node.gloss)} "
            f'<span class="badge">{html.escape(f.relation)}</span>{via}{evidence}</span>'
            "</div>"
            '<div class="ruling-wrap">'
            + render_ruling_svg(spec.ruling, trace_text=trace.strip(), boxes_per_row=10)
            + "</div>"
        )
    return rows


def render_concept_sheet(
    cluster_id: str,
    *,
    network: LexicalNetwork | None = None,
    catalog: ScriptCatalog | None = None,
) -> str:
    """Render a printable A4 sheet of one concept written in every script it appears in.

    Each script gets its own card with its own ruling geometry, and each form gets a
    trace row in that ruling.

    Raises:
        KeyError: If the cluster id is unknown.
    """
    cat = catalog or load_script_catalog()
    net = network or load_lexical_network(script_catalog=cat)
    view = concept_view(cluster_id, network=net, catalog=cat)
    nodes = net.nodes_by_id()

    cards: list[str] = []
    for sid in view.scripts:
        spec = cat.get_script(sid)
        rows = _form_rows(spec, view.forms_in_script(sid), nodes)
        cards.append(
            '<section class="glyph-card">'
            '<div class="glyph-header">'
            f"<div><strong>{html.escape(spec.name)}</strong> "
            f"({html.escape(spec.typology)}, {html.escape(spec.direction)})</div>"
            f'<span class="badge">{html.escape(spec.ruling)}</span>'
            "</div>"
            f"{''.join(rows)}"
            "</section>"
        )

    root_lines = "".join(
        f'<div class="root-line"><strong>Root:</strong> {html.escape(r.form)} '
        f"({html.escape(r.language)}) — {html.escape(r.gloss)}</div>"
        for r in view.roots
    )
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '  <meta charset="utf-8">\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"  <title>Hand-Script Concept Sheet — {html.escape(view.cluster.title)}</title>\n"
        f"  <style>{_SHEET_CSS}{_CONCEPT_CSS}</style>\n"
        "</head>\n"
        "<body>\n"
        "<main>\n"
        '  <header class="sheet-header">\n'
        f"    <h1>{html.escape(view.cluster.title)}</h1>\n"
        '    <div class="meta-strip">\n'
        f"      <span><strong>Concept:</strong> {html.escape(view.cluster.id)}</span>\n"
        f"      <span><strong>Forms:</strong> {len(view.forms)}</span>\n"
        f"      <span><strong>Scripts:</strong> {len(view.scripts)}</span>\n"
        f"      <span><strong>Languages:</strong> {len(view.languages())}</span>\n"
        "    </div>\n"
        "  </header>\n"
        f'  <div class="caveat-box">{html.escape(view.cluster.summary)} '
        "Relation badges keep the discipline: <em>cognate</em> means inherited from the "
        "root, <em>borrowing</em> means taken from another language, and "
        "<em>comparison</em> means the same meaning with no shared origin.</div>\n"
        f"  {root_lines}\n"
        f"  {''.join(cards)}\n"
        "</main>\n"
        "</body>\n"
        "</html>\n"
    )


RELATION_ORDER = (
    "cognate",
    "borrowing",
    "word_formation",
    "comparison",
    "translation",
    "interpretation",
)

INDEX_FILENAME = "concepts-index.html"


def concept_filename(cluster_id: str) -> str:
    """The file name of a concept's sheet in the site."""
    return f"concept-{cluster_id}.html"


def render_concepts_index(
    *,
    network: LexicalNetwork | None = None,
    catalog: ScriptCatalog | None = None,
) -> str:
    """Render the printable landing sheet of every concept cluster.

    One row per cluster: its title (linking to `concept-<id>.html`), the scripts it
    spans and its edges counted by relation type. Only Latin text is set, so the page
    needs no script fonts.
    """
    cat = catalog or load_script_catalog()
    net = network or load_lexical_network(script_catalog=cat)
    names = {s.id: s.name for s in cat.scripts}
    rows: list[str] = []
    totals: dict[str, int] = {}
    for cluster in net.clusters:
        view = concept_view(cluster.id, network=net, catalog=cat)
        counts: dict[str, int] = {}
        for e in net.get_cluster_edges(cluster.id):
            counts[e.relation] = counts.get(e.relation, 0) + 1
            totals[e.relation] = totals.get(e.relation, 0) + 1
        rels = "; ".join(f"{r} {counts[r]}" for r in RELATION_ORDER if r in counts) or "none"
        spanned = ", ".join(html.escape(names.get(sid, sid)) for sid in view.scripts)
        rows.append(
            "<tr>"
            f'<td><a href="{concept_filename(cluster.id)}">{html.escape(cluster.title)}</a></td>'
            f"<td>{len(view.scripts)}: {spanned}</td>"
            f"<td>{html.escape(rels)}</td>"
            "</tr>"
        )
    total_text = "; ".join(f"{r} {totals[r]}" for r in RELATION_ORDER if r in totals)
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '  <meta charset="utf-8">\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1">\n'
        "  <title>Hand-Script Concepts: one concept in every script</title>\n"
        f"  <style>{_SHEET_CSS}{_INDEX_CSS}</style>\n"
        "</head>\n"
        "<body>\n"
        "<main>\n"
        '  <header class="sheet-header">\n'
        "    <h1>Concepts: one meaning across the scripts</h1>\n"
        '    <div class="meta-strip">\n'
        f"      <span><strong>Concepts:</strong> {len(net.clusters)}</span>\n"
        f"      <span><strong>Relations:</strong> {html.escape(total_text)}</span>\n"
        "    </div>\n"
        "  </header>\n"
        '  <div class="caveat-box">Each concept sheet writes the same meaning in every '
        "script it appears in, with the relation that ties each form to its root: "
        "<em>cognate</em> (inherited), <em>borrowing</em>, <em>word_formation</em>, "
        "<em>comparison</em> (same meaning, no shared origin) or <em>translation</em>.</div>\n"
        '  <table class="concepts">\n'
        "<thead><tr><th>Concept</th><th>Scripts spanned</th><th>Relations</th></tr></thead>\n"
        f"<tbody>{''.join(rows)}</tbody></table>\n"
        "</main>\n"
        "</body>\n"
        "</html>\n"
    )


# Relations that mean a form descends from the node the edge starts at.
INHERITED_RELATIONS = frozenset({"cognate", "word_formation"})


def scripts_with_concepts(network: LexicalNetwork | None = None) -> tuple[str, ...]:
    """Return the ids of the scripts at least one concept form is written in, sorted."""
    net = network or load_lexical_network()
    clustered = {n for e in net.edges for n in (e.source, e.target)}
    return tuple(sorted({n.script for n in net.nodes if n.kind != "root" and n.id in clustered}))


def inherited_root(form: ConceptForm, view: ConceptView) -> LexicalNode | None:
    """Follow a form's descent edges back to a root.

    Every descent edge into a form is tried, in the network's order. Returns None when
    no chain of descent edges ends at a root: borrowing, comparison and other relations
    do not mean shared descent.
    """
    by_id = {f.node.id: f for f in view.forms}
    roots = {r.id: r for r in view.roots}
    seen: set[str] = {form.node.id}
    pending = list(form.descends_from)
    while pending:
        parent = pending.pop(0)
        if parent in roots:
            return roots[parent]
        if parent in by_id and parent not in seen:
            seen.add(parent)
            pending.extend(by_id[parent].descends_from)
    return None


def render_script_roots_sheet(
    script_id: str,
    *,
    network: LexicalNetwork | None = None,
    catalog: ScriptCatalog | None = None,
) -> str:
    """Render one script's concept words under their roots, after its opening passages.

    The inverse of `render_concept_sheet`: one script, every concept written in it.
    Only the network's own passages, nodes and edges are used.

    Raises:
        KeyError: If no concept is written in the script.
    """
    cat = catalog or load_script_catalog()
    net = network or load_lexical_network(script_catalog=cat)
    known = scripts_with_concepts(net)
    if script_id not in known:
        raise KeyError(
            f"no concept words are written in '{script_id}' (scripts with them: {', '.join(known)})"
        )
    spec = cat.get_script(script_id)
    text_dir = "rtl" if spec.direction == "rtl" else "ltr"
    nodes = net.nodes_by_id()

    cards: list[str] = []
    concept_of: dict[str, str] = {}
    total = 0
    for cluster in net.clusters:
        view = concept_view(cluster.id, network=net, catalog=cat)
        forms = view.forms_in_script(script_id)
        if not forms:
            continue
        total += len(forms)
        roots: dict[str, LexicalNode] = {}
        for f in forms:
            concept_of[f.node.id] = cluster.title
            root = inherited_root(f, view)
            if root is not None:
                roots[root.id] = root
        root_lines = "".join(
            f'<div class="root-line"><strong>Root:</strong> {html.escape(r.form)} '
            f"({html.escape(r.language)}) — {html.escape(r.gloss)}</div>"
            for r in roots.values()
        )
        cards.append(
            '<section class="glyph-card">'
            '<div class="glyph-header">'
            f"<div><strong>{html.escape(cluster.title)}</strong></div>"
            f'<span class="badge">{html.escape(cluster.id)}</span>'
            "</div>"
            f"{root_lines}{''.join(_form_rows(spec, forms, nodes))}"
            "</section>"
        )

    passages: list[str] = []
    for p in net.passages:
        if p.script != script_id:
            continue
        focus = "; ".join(
            f"<bdi>{html.escape(nodes[n].form)}</bdi> ({html.escape(concept_of[n])})"
            for n in p.focus_nodes
            if n in concept_of
        )
        focus_line = f'<div class="root-line">Words to find below: {focus}</div>' if focus else ""
        passages.append(
            '<section class="glyph-card">'
            '<div class="glyph-header">'
            f"<div><strong>{html.escape(p.work)}</strong> ({html.escape(p.language)})</div>"
            f'<span class="badge">{html.escape(p.ref)}</span>'
            "</div>"
            # A passage is a sentence: let it wrap, unlike the one-word specimens.
            '<div class="form-row"><span class="form-specimen" '
            f'style="flex: 1 1 auto; min-width: 0" dir="{text_dir}">'
            f"<bdi>{html.escape(p.text)}</bdi></span></div>"
            f'<div class="form-meta">{html.escape(p.transliteration)}</div>'
            f'<div class="form-meta">{html.escape(p.gloss)}</div>'
            f"{focus_line}"
            "</section>"
        )

    title = f"{spec.name}: roots and words"
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '  <meta charset="utf-8">\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"  <title>Hand-Script Roots Sheet — {html.escape(spec.name)}</title>\n"
        f"  <style>{_SHEET_CSS}{_CONCEPT_CSS}</style>\n"
        "</head>\n"
        "<body>\n"
        "<main>\n"
        '  <header class="sheet-header">\n'
        f"    <h1>{html.escape(title)}</h1>\n"
        '    <div class="meta-strip">\n'
        f"      <span><strong>Concepts:</strong> {len(cards)}</span>\n"
        f"      <span><strong>Forms:</strong> {total}</span>\n"
        "    </div>\n"
        "  </header>\n"
        '  <div class="caveat-box">A root is listed only where a word on this sheet descends '
        "from it. <em>Borrowing</em> means taken from another language, and "
        "<em>comparison</em> means the same meaning with no shared origin.</div>\n"
        f"  {''.join(passages)}\n"
        f"  {''.join(cards)}\n"
        "</main>\n"
        "</body>\n"
        "</html>\n"
    )
