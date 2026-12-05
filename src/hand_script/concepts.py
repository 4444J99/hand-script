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
from hand_script.scripts import ScriptCatalog, load_script_catalog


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
        if edge is None:
            forms.append(ConceptForm(node=node, relation="anchor", via=None, evidence=""))
        else:
            forms.append(
                ConceptForm(
                    node=node, relation=edge.relation, via=edge.source, evidence=edge.evidence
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
        text_dir = "rtl" if spec.direction == "rtl" else "ltr"
        rows: list[str] = []
        for f in view.forms_in_script(sid):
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
