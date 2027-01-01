"""Side-by-side comparison of two or more scripts (`hand-script compare`).

Brings together what the registries already record about a selection of scripts: the
typology rows (`typology_atlas`), the interference warnings (`scripts.check_interference`),
every cross-script look-alike pair (`lookalikes.json`) and the concept clusters whose
lexical network links the scripts (`lexical_network.json`). It adds no data of its own.
The printable sheet pairs each look-alike with ruled trace cells drawn by
`practice.render_ruling_svg`, so the confusable forms are written next to each other.
"""

from __future__ import annotations

import html
import json
from dataclasses import dataclass
from typing import Any

from hand_script import typology_atlas
from hand_script.atlas import PRACTICE_TO_CATALOG
from hand_script.etymology import LexicalNetwork, load_lexical_network
from hand_script.lookalikes import LookalikePair, LookalikeRegistry, load_lookalikes
from hand_script.practice import _SHEET_CSS, render_ruling_svg
from hand_script.scripts import ScriptCatalog, ScriptSpec, check_interference, load_script_catalog
from hand_script.study_resources import load_study_resources

SCHEMA = "hand-script.compare/1"
# The typology rows shown side by side (the atlas also holds numerals and descent).
COMPARED_ROWS = ("Type", "Direction", "Vowels", "Case", "Joining")
TRACE_REPEATS = 4

_COMPARE_CSS = """\
table.typo { width: 100%; border-collapse: collapse; margin: 4px 0 10px; }
table.typo th, table.typo td {
  border: 1px solid #dbd7cf; padding: 4px 6px; vertical-align: top; font-size: 8.8pt;
  text-align: left;
}
table.typo th { background: #f0eee8; }
table.typo td.prop { font-weight: 700; width: 14%; }
.exemplars { font-size: 15pt; font-weight: 400; }
.callout { background: #fbf1ef; border-left: 3px solid #7a1f1f; padding: 5px 10px;
  margin: 4px 0; font-size: 8.8pt; }
.callout.ok { background: #f4f7f1; border-left-color: #4a6a3a; }
section.pair-card { border: 1px solid #dbd7cf; padding: 6px 10px; margin-bottom: 8px;
  break-inside: avoid; }
section.pair-card h3 { font-size: 10pt; margin: 0 0 3px; }
.pair-glyphs { font-size: 22pt; }
.risk-high { font-weight: 700; color: #7a1f1f; }
.risk-medium { color: #6b4a10; }
.risk-low { color: #4a4a4a; }
table.bridge td, table.bridge th {
  border-bottom: 1px solid #ece9e1; padding: 2px 6px; font-size: 8.6pt; text-align: left;
}
"""


@dataclass(frozen=True)
class ScriptColumn:
    """One compared script: its identity, ruling and the typology rows."""

    id: str
    name: str
    ruling: str
    direction: str
    exemplars: tuple[str, ...]
    rows: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class ConceptBridge:
    """A concept cluster whose lexical network reaches two or more compared scripts."""

    cluster: str
    title: str
    nodes: tuple[tuple[str, str, str, str], ...]  # (script, language, form, gloss)
    edges: tuple[tuple[str, str, str], ...]  # (source form, relation, target form)


@dataclass(frozen=True)
class Comparison:
    """Everything `hand-script compare` shows for one selection of scripts."""

    scripts: tuple[ScriptColumn, ...]
    warnings: tuple[str, ...]
    epistemic_note: str
    lookalikes: tuple[LookalikePair, ...]
    bridges: tuple[ConceptBridge, ...]


def resolve_script_id(raw: str, catalog: ScriptCatalog | None = None) -> str:
    """Map a catalog id, an alphabet-file id or a study-resources alias (any case) to a catalog id.

    Raises:
        KeyError: If the id names no script.
    """
    cat = catalog or load_script_catalog()
    known = {s.id for s in cat.scripts}
    aliases = dict(load_study_resources(script_catalog=cat).aliases)
    key = raw.strip().lower()
    sid = key if key in known else PRACTICE_TO_CATALOG.get(key, aliases.get(key, key))
    if sid not in known:
        raise KeyError(f"unknown script '{raw}' (known: {', '.join(sorted(known))})")
    return sid


def normalize_script_ids(
    script_ids: list[str] | tuple[str, ...], catalog: ScriptCatalog | None = None
) -> list[str]:
    """Map catalog ids and alphabet-file ids to distinct catalog ids, in the order given.

    Accepts `scripts.json` ids, the alphabet-file ids of `atlas.PRACTICE_TO_CATALOG`
    (`hiragana`, `persian`, ...) and the aliases of `study_resources.json`, in any case.

    Raises:
        KeyError: If an id names no script.
        ValueError: If fewer than two distinct scripts remain.
    """
    cat = catalog or load_script_catalog()
    out: list[str] = []
    for raw in script_ids:
        sid = resolve_script_id(raw, cat)
        if sid not in out:
            out.append(sid)
    if len(out) < 2:
        raise ValueError("compare needs at least two different scripts")
    return out


def _column(spec: ScriptSpec, profile: typology_atlas.Profile) -> ScriptColumn:
    return ScriptColumn(
        id=spec.id,
        name=spec.name,
        ruling=spec.ruling,
        direction=spec.direction,
        exemplars=tuple(e.glyph for e in spec.exemplars[:6]),
        rows=tuple((prop, profile.row(prop).value) for prop in COMPARED_ROWS),
    )


def _bridges(net: LexicalNetwork, selected: list[str]) -> tuple[ConceptBridge, ...]:
    nodes = net.nodes_by_id()
    wanted = set(selected)
    out: list[ConceptBridge] = []
    for cluster in net.clusters:
        edges = net.get_cluster_edges(cluster.id)
        ids: list[str] = []
        for e in edges:
            for nid in (e.source, e.target):
                if nodes[nid].script in wanted and nid not in ids:
                    ids.append(nid)
        if len({nodes[n].script for n in ids}) < 2:
            continue
        links = tuple(
            (nodes[e.source].form, e.relation, nodes[e.target].form)
            for e in edges
            if e.source in ids and e.target in ids
        )
        out.append(
            ConceptBridge(
                cluster=cluster.id,
                title=cluster.title,
                nodes=tuple(
                    (nodes[n].script, nodes[n].language, nodes[n].form, nodes[n].gloss) for n in ids
                ),
                edges=links,
            )
        )
    return tuple(out)


def build_comparison(
    script_ids: list[str] | tuple[str, ...],
    *,
    catalog: ScriptCatalog | None = None,
    registry: LookalikeRegistry | None = None,
    network: LexicalNetwork | None = None,
) -> Comparison:
    """Gather the comparison of two or more scripts.

    Raises:
        KeyError: If an id names no script.
        ValueError: If fewer than two distinct scripts are given.
    """
    cat = catalog or load_script_catalog()
    ids = normalize_script_ids(script_ids, cat)
    reg = registry or load_lookalikes(script_catalog=cat)
    net = network or load_lexical_network(script_catalog=cat)
    profiles = {p.spec.id: p for p in typology_atlas.profiles(cat)}
    report = check_interference(ids, cat, lookalike_registry=reg)
    return Comparison(
        scripts=tuple(_column(cat.get_script(sid), profiles[sid]) for sid in ids),
        warnings=report.warnings,
        epistemic_note=report.epistemic_note,
        lookalikes=report.lookalikes,
        bridges=_bridges(net, ids),
    )


def to_dict(cmp: Comparison) -> dict[str, Any]:
    """The comparison as a JSON-ready dict (stable key order is set by `to_json`)."""
    return {
        "schema": SCHEMA,
        "scripts": [
            {
                "id": s.id,
                "name": s.name,
                "ruling": s.ruling,
                "direction": s.direction,
                "exemplars": list(s.exemplars),
                "typology": {prop: value for prop, value in s.rows},
            }
            for s in cmp.scripts
        ],
        "interference": {"warnings": list(cmp.warnings), "note": cmp.epistemic_note},
        "lookalikes": [
            {
                "risk": p.risk,
                "a": {"script": p.a.script, "glyph": p.a.glyph, "value": p.a.value},
                "b": {"script": p.b.script, "glyph": p.b.glyph, "value": p.b.value},
                "note": p.note,
            }
            for p in cmp.lookalikes
        ],
        "concept_clusters": [
            {
                "cluster": b.cluster,
                "title": b.title,
                "nodes": [
                    {"script": s, "language": lang, "form": form, "gloss": gloss}
                    for s, lang, form, gloss in b.nodes
                ],
                "edges": [
                    {"source": src, "relation": rel, "target": tgt} for src, rel, tgt in b.edges
                ],
            }
            for b in cmp.bridges
        ],
    }


def to_json(cmp: Comparison) -> str:
    """One deterministic UTF-8 JSON document."""
    return json.dumps(to_dict(cmp), indent=2, sort_keys=True, ensure_ascii=False)


def format_text(cmp: Comparison) -> str:
    """The comparison as plain text for the terminal."""
    names = ", ".join(s.name for s in cmp.scripts)
    lines = [f"Comparing: {names}", "", "Typology"]
    for idx, prop in enumerate(COMPARED_ROWS):
        lines.append(f"  {prop}:")
        for s in cmp.scripts:
            lines.append(f"    {s.name}: {s.rows[idx][1]}")
    lines.append("  Ruling:")
    for s in cmp.scripts:
        lines.append(f"    {s.name}: {s.ruling} ({s.direction})")
    lines.append("")
    if cmp.warnings:
        lines.append("Interference")
        lines += [f"  WARNING: {w}" for w in cmp.warnings]
    else:
        lines.append("Interference: none (no group collisions or concurrency-cap warnings)")
    lines.append(f"  Note: {cmp.epistemic_note}")
    lines.append("")
    lines.append(f"Look-alike letters ({len(cmp.lookalikes)})")
    for p in cmp.lookalikes:
        lines.append(
            f"  {p.a.glyph} ({p.a.script}, {p.a.value}) vs {p.b.glyph} ({p.b.script}, "
            f"{p.b.value}) [{p.risk}]: {p.note}"
        )
    lines.append("")
    lines.append(f"Shared concept clusters ({len(cmp.bridges)})")
    for b in cmp.bridges:
        lines.append(f"  {b.title} [{b.cluster}]")
        for script, lang, form, gloss in b.nodes:
            lines.append(f"    {script} / {lang}: {form}: {gloss}")
        for src, rel, tgt in b.edges:
            lines.append(f"    {src} -{rel}-> {tgt}")
    lines.extend(["", "Study sources"])
    registry = load_study_resources()
    for column in cmp.scripts:
        sources = registry.for_script(column.id)
        lines.append(f"  {column.name}")
        lines.append(f"    Digital: {sources.digital.citation()} {sources.digital.use}")
        lines.append(f"    Print: {sources.paper.citation()} {sources.paper.use}")
    return "\n".join(lines)


def _trace_text(glyph: str, ruling: str) -> str:
    if ruling == "square-grid":
        return glyph * TRACE_REPEATS
    return " ".join([glyph] * TRACE_REPEATS)


def _bdi(text: str, direction: str) -> str:
    return f'<bdi dir="{direction}">{html.escape(text)}</bdi>'


def _typology_table(cmp: Comparison) -> str:
    head = "".join(
        f'<th>{html.escape(s.name)}<div class="exemplars">'
        f"{_bdi(' '.join(s.exemplars), s.direction)}</div></th>"
        for s in cmp.scripts
    )
    rows = []
    for idx, prop in enumerate(COMPARED_ROWS):
        cells = "".join(f"<td>{_bdi(s.rows[idx][1], s.direction)}</td>" for s in cmp.scripts)
        rows.append(f'<tr><td class="prop">{html.escape(prop)}</td>{cells}</tr>')
    ruling = "".join(
        f"<td>{html.escape(s.ruling)} ({html.escape(s.direction)})</td>" for s in cmp.scripts
    )
    rows.append(f'<tr><td class="prop">Ruling</td>{ruling}</tr>')
    return (
        f'<table class="typo"><thead><tr><th></th>{head}</tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table>"
    )


def _pair_card(p: LookalikePair, rulings: dict[str, str], names: dict[str, str]) -> str:
    traces = []
    for g in (p.a, p.b):
        traces.append(
            render_ruling_svg(
                rulings[g.script],
                trace_text=_trace_text(g.glyph, rulings[g.script]),
                boxes_per_row=6,
                label=f"{names[g.script]}: {g.glyph} = {g.value}",
            )
        )
    return (
        '<section class="pair-card">'
        f'<h3><span class="pair-glyphs">{_bdi(p.a.glyph, "ltr")}</span> '
        f"{html.escape(names[p.a.script])} {html.escape(p.a.value)} &harr; "
        f'<span class="pair-glyphs">{_bdi(p.b.glyph, "ltr")}</span> '
        f"{html.escape(names[p.b.script])} {html.escape(p.b.value)} "
        f'<span class="risk-{p.risk}">[{html.escape(p.risk)}]</span></h3>'
        f'<div class="subnote">{html.escape(p.note)}</div>'
        f'<div class="ruling-wrap">{traces[0]}</div>'
        f'<div class="ruling-wrap">{traces[1]}</div>'
        "</section>"
    )


def _bridge_block(b: ConceptBridge) -> str:
    rows = "".join(
        f"<tr><td>{html.escape(script)} / {html.escape(lang)}</td>"
        f"<td>{_bdi(form, 'ltr')}</td><td>{html.escape(gloss)}</td></tr>"
        for script, lang, form, gloss in b.nodes
    )
    links = "".join(
        f"<li>{_bdi(src, 'ltr')} &mdash;{html.escape(rel)}&rarr; {_bdi(tgt, 'ltr')}</li>"
        for src, rel, tgt in b.edges
    )
    link_block = f'<ul class="lexical-list">{links}</ul>' if links else ""
    return (
        f'<section class="pair-card"><h3>{html.escape(b.title)}</h3>'
        f'<table class="bridge"><tbody>{rows}</tbody></table>{link_block}</section>'
    )


def render_compare_sheet(cmp: Comparison) -> str:
    """Render the deterministic printable comparison sheet (A4; `paper.apply` retargets it)."""
    rulings = {s.id: s.ruling for s in cmp.scripts}
    names = {s.id: s.name for s in cmp.scripts}
    title = "Compare: " + " / ".join(s.name for s in cmp.scripts)
    if cmp.warnings:
        callouts = "".join(f'<div class="callout">{html.escape(w)}</div>' for w in cmp.warnings)
    else:
        callouts = (
            '<div class="callout ok">No structural group collision or concurrency-cap '
            "warning for this selection.</div>"
        )
    pairs = "".join(_pair_card(p, rulings, names) for p in cmp.lookalikes)
    if not pairs:
        pairs = (
            '<div class="subnote">No look-alike letter pair is recorded for these scripts.</div>'
        )
    bridges = "".join(_bridge_block(b) for b in cmp.bridges)
    if not bridges:
        bridges = (
            '<div class="subnote">No concept cluster of the lexical network reaches two of '
            "these scripts.</div>"
        )
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '  <meta charset="utf-8">\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"  <title>{html.escape(title)}</title>\n"
        f"  <style>{_SHEET_CSS}{_COMPARE_CSS}</style>\n"
        "</head>\n"
        "<body>\n"
        "<main>\n"
        '  <header class="sheet-header">\n'
        f"    <h1>{html.escape(title)}</h1>\n"
        '    <div class="meta-strip">\n'
        f"      <span><strong>Scripts:</strong> {len(cmp.scripts)}</span>\n"
        f"      <span><strong>Look-alike pairs:</strong> {len(cmp.lookalikes)}</span>\n"
        f"      <span><strong>Shared concept clusters:</strong> {len(cmp.bridges)}</span>\n"
        "    </div>\n"
        "  </header>\n"
        "  <h2>Typology side by side</h2>\n"
        f"  {_typology_table(cmp)}\n"
        "  <h2>Interference</h2>\n"
        f"  {callouts}\n"
        f'  <div class="subnote">{html.escape(cmp.epistemic_note)}</div>\n'
        "  <h2>Look-alike letters: trace both, say both</h2>\n"
        f"  {pairs}\n"
        "  <h2>Shared concepts</h2>\n"
        f"  {bridges}\n"
        "</main>\n"
        "</body>\n"
        "</html>\n"
    )
