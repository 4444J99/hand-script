"""Sourced script-family histories (`family_history.py`, `hand-script family-history`)."""

from __future__ import annotations

import copy
import re
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

import pytest

from hand_script import cli, paper, scripts, typology_atlas
from hand_script import family_history as F
from hand_script.scripts import load_script_catalog

ROOT = Path(__file__).resolve().parents[1]
CATALOG = load_script_catalog()
SVG = "{http://www.w3.org/2000/svg}"


def test_every_writing_system_is_in_exactly_one_family() -> None:
    ids = [s.id for s in CATALOG.scripts]
    counts = {i: sum(i in F.members(f) for f in F.families()) for i in ids}
    assert counts == dict.fromkeys(ids, 1)
    for f in F.families():
        assert set(F.members(f)) <= set(ids), f.id


def test_every_claim_and_node_names_a_known_source() -> None:
    used = set()
    for f in F.families():
        for claim in (f.origin, *f.direction):
            assert claim.text and claim.source in F.sources()
            used.add(claim.source)
        for node in F.walk(f.tree):
            assert node.note and node.source in F.sources(), (f.id, node.name)
            used.add(node.source)
    assert used | {"unicode"} == set(F.sources()), "no source listed but unused"


def test_unknown_sources_and_missing_fields_are_rejected(monkeypatch) -> None:
    raw = F._raw()
    broken = copy.deepcopy(raw)
    broken["families"][1]["tree"]["children"][0]["source"] = "hearsay"
    monkeypatch.setattr(F, "_raw", lambda: broken)
    F.families.cache_clear()
    with pytest.raises(F.FamilyError, match="hearsay"):
        F.families()
    broken = copy.deepcopy(raw)
    del broken["families"][2]["tree"]["note"]
    monkeypatch.setattr(F, "_raw", lambda: broken)
    F.families.cache_clear()
    with pytest.raises(F.FamilyError, match="note"):
        F.families()
    monkeypatch.undo()
    F.families.cache_clear()


def test_the_phoenician_tree_is_the_one_in_phoenician_json() -> None:
    fam = next(f for f in F.families() if f.id == "phoenician")
    data = scripts.load("phoenician")["descent"]["tree"]

    def names(n: dict) -> list[str]:
        return [n["name"], *(x for c in n.get("children", []) for x in names(c))]

    assert [n.name for n in F.walk(fam.tree)] == names(data)
    assert {n.source for n in F.walk(fam.tree)} == {F.TREE_SOURCE}
    assert "Naveh" in F.sources()[F.TREE_SOURCE]


def _matches(a: str, b: str) -> bool:
    a, b = a.casefold(), b.casefold()
    return a.startswith(b) or b.startswith(a)


def test_trees_agree_with_the_descent_routes_of_scripts_json() -> None:
    raw = typology_atlas._raw_entries()
    for sid, entry in raw.items():
        route = (entry.get("descent") or {}).get("route")
        if not route:
            continue
        fam = F.family_of(sid)
        ups = F.parents(fam.tree)
        node = next(n for n in F.walk(fam.tree) if n.script == sid)
        path = [node.name]
        up = ups[node.name]
        while up is not None:
            path.append(up.name)
            up = ups[up.name]
        with_ancestry = [r for r in route if not r.startswith(("Devised", "Chinese characters"))]
        for step in with_ancestry:
            assert any(_matches(step, p) for p in path), (sid, step, path)


def test_directions_come_from_unicode_and_agree_with_the_registry() -> None:
    for spec in CATALOG.scripts:
        way, letters = F.direction(spec.id)
        assert letters
        expected = "right to left" if spec.direction == "rtl" else "left to right"
        assert way == expected, spec.id


@pytest.mark.parametrize("fam", F.families(), ids=lambda f: f.id)
def test_every_statement_on_the_page_is_cited(fam: F.Family) -> None:
    html = F.render(fam)
    refs = re.findall(r"<li>(.*?)</li>", html.split('<ol class="refs">')[1])
    cited = sorted({int(n) for n in re.findall(r"<sup>\[(\d+)\]</sup>", html)})
    assert cited == list(range(1, len(refs) + 1)), "every listed source is cited, in order"
    body = html.split("<h2>Sources</h2>")[0]
    claims = re.findall(r"<p>(.*?)</p>", body)
    assert len(claims) == 1 + len(fam.direction) + 1  # origin, direction notes, Unicode
    for para in claims:
        assert re.search(r"</sup>\.?$", para), para
    rows = re.findall(r"<tr><td.*?</tr>", body)
    assert len(rows) == len(F.walk(fam.tree)), "one row per script or stage"
    for row in rows:
        assert re.search(r'<td class="s"><sup>\[\d+\]</sup></td></tr>$', row), row
    for section in ("Origin", "Scripts and stages", "Direction of writing", "Family tree"):
        assert f"<h2>{section}" in html


def test_every_family_fits_the_one_page_budget() -> None:
    # The heaviest page (Phoenician) was checked in Chromium to print on one sheet of A4
    # and of US Letter; a family over its load must be checked again.
    loads = {f.id: F.page_load(f) for f in F.families()}
    assert loads["phoenician"] == F.PAGE_BUDGET
    assert max(loads.values()) <= F.PAGE_BUDGET, loads


def test_neo_tifinagh_is_cited_to_a_source_that_covers_it() -> None:
    fam = next(f for f in F.families() if f.id == "libyco-berber")
    leaf = next(n for n in F.walk(fam.tree) if n.script == "tifinagh")
    assert leaf.source == "unicode" and "Tifinagh block" in F.sources()["unicode"]
    assert "IRCAM" not in F.render(fam), "no claim the 1996 source cannot support"


@pytest.mark.parametrize("fam", F.families(), ids=lambda f: f.id)
def test_tree_svg_draws_every_node(fam: F.Family) -> None:
    svg = F.tree_svg(fam)
    root = ET.fromstring(svg)
    nodes = F.walk(fam.tree)
    rects = list(root.iter(SVG + "rect"))
    assert len(rects) == len(nodes)
    dark = [r for r in rects if r.get("stroke") == "#222"]
    assert len(dark) == sum(1 for n in nodes if n.script)
    assert len(list(root.iter(SVG + "path"))) == len(nodes) - 1
    assert float(root.get("width").removesuffix("mm")) <= F.MAX_WIDTH


def test_pages_are_deterministic_and_committed() -> None:
    pages = F.render_all()
    assert pages == F.render_all()
    assert len(pages) == len(F.families())
    for name, html in pages.items():
        assert (ROOT / "sheets" / name).read_text(encoding="utf-8") == html, name


def test_typology_atlas_links_every_script_to_its_family_page() -> None:
    html = typology_atlas.render()
    for spec in CATALOG.scripts:
        page = F.page_name(F.family_of(spec.id))
        assert f'href="{page}"' in html
        assert (ROOT / "sheets" / page).is_file()
    assert html.count("Where it came from:") == len(CATALOG.scripts)


@pytest.mark.parametrize("paper_id", list(paper.PAPERS))
def test_pages_pass_the_print_audit(paper_id: str) -> None:
    failures = []
    for name, html in F.render_all().items():
        failures += [f"{name}: {p}" for p in paper.audit(paper.apply(html, paper_id), paper_id)]
    assert failures == []


def test_cli(tmp_path) -> None:
    out = tmp_path / "brahmic.html"
    assert cli.main(["family-history", "brahmic", "-o", str(out)]) == 0
    assert out.read_text(encoding="utf-8") == F.render_all()["family-brahmic.html"]
    letter = tmp_path / "ogham.html"
    assert cli.main(["family-history", "ogham", "--paper", "letter", "-o", str(letter)]) == 0
    assert "size: letter" in letter.read_text(encoding="utf-8")
    assert cli.main(["family-history", "all", "--out", str(tmp_path / "all")]) == 0
    assert len(list((tmp_path / "all").glob("family-*.html"))) == len(F.families())
    assert cli.main(["family-history", "klingon", "-o", str(out)]) == 2


def test_standalone_atlas_writes_the_family_pages_it_links_to(tmp_path) -> None:
    out = tmp_path / "atlas" / "typology-atlas.html"
    assert cli.main(["typology-atlas", "-o", str(out)]) == 0
    for href in set(re.findall(r'href="(family-[^"]+)"', out.read_text(encoding="utf-8"))):
        assert (out.parent / href).is_file(), href


def test_site_lists_each_history_under_its_scripts() -> None:
    from hand_script import site

    pages = {p.filename: p for p in site.pages(date(2026, 12, 1))}
    assert "tifinagh" in pages["family-libyco-berber.html"].groups
    assert {"hiragana", "katakana", "hanzi", "kangxi-radicals"} <= set(
        pages["family-chinese.html"].groups
    )
