"""The concepts index and concept sheets in the static site."""

from datetime import date

import pytest

from hand_script import concepts, paper, site, site_verify
from hand_script.etymology import load_lexical_network

START = date(2026, 12, 1)


@pytest.fixture(scope="module")
def pages():
    return {p.filename: p for p in site.pages(START)}


def test_index_and_every_cluster_page_are_in_the_site(pages):
    clusters = load_lexical_network().clusters
    assert len(clusters) == 25
    assert concepts.INDEX_FILENAME in pages
    for c in clusters:
        assert f"concept-{c.id}.html" in pages


def test_index_lists_every_cluster_with_scripts_and_relations(pages):
    net = load_lexical_network()
    html = pages[concepts.INDEX_FILENAME].html
    for c in net.clusters:
        assert f'href="concept-{c.id}.html"' in html
        used = {e.relation for e in net.get_cluster_edges(c.id)}
        row = html.split(f'href="concept-{c.id}.html"', 1)[1].split("</tr>", 1)[0]
        for rel in used:
            assert f"{rel} " in row
    for rel in ("cognate", "borrowing", "word_formation", "comparison", "translation"):
        assert rel in html


def test_index_is_self_contained(pages):
    assert "http://" not in pages[concepts.INDEX_FILENAME].html
    assert "https://" not in pages[concepts.INDEX_FILENAME].html


def test_index_is_deterministic():
    assert concepts.render_concepts_index() == concepts.render_concepts_index()


def test_every_script_contents_page_links_a_concept_it_spans(pages):
    net = load_lexical_network()
    for c in net.clusters:
        view = concepts.concept_view(c.id, network=net)
        for sid in view.scripts:
            for g in site.files_for_catalog(sid):
                contents = pages[site.contents_filename(g)].html
                assert f'href="concept-{c.id}.html"' in contents
                assert f'href="{concepts.INDEX_FILENAME}"' in contents


@pytest.mark.parametrize("paper_id", ["a4", "letter"])
def test_print_audit_passes(pages, paper_id):
    names = [concepts.INDEX_FILENAME] + [
        f"concept-{c.id}.html" for c in load_lexical_network().clusters
    ]
    for name in names:
        problems = paper.audit(paper.apply(pages[name].html, paper_id), paper_id)
        assert not problems, (name, problems)


def test_built_site_lists_and_verifies(tmp_path):
    out = tmp_path / "site"
    site.build_site(out, START)
    index = (out / "index.html").read_text(encoding="utf-8")
    assert concepts.INDEX_FILENAME in index
    assert (out / concepts.INDEX_FILENAME).is_file()
    assert (out / "site-manifest.json").is_file()
    assert "concepts-index.html" in (out / "site-manifest.json").read_text(encoding="utf-8")
    assert site_verify.verify(out).ok
