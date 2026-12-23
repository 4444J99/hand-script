"""Tests for the cross-script layer: founding texts, concepts, resources, look-alikes."""

from __future__ import annotations

import copy
import dataclasses
import itertools
import json
import re
import xml.etree.ElementTree as ET
from importlib import resources
from pathlib import Path

import pytest

from hand_script.cli import main
from hand_script.concepts import (
    concept_view,
    inherited_root,
    render_concept_sheet,
    render_script_roots_sheet,
    scripts_with_concepts,
)
from hand_script.curriculum import load_language_map
from hand_script.etymology import load_lexical_network
from hand_script.founding import (
    FoundingTextError,
    load_founding_texts,
    parse_founding_texts,
)
from hand_script.lookalikes import (
    LookalikeError,
    load_lookalikes,
    parse_lookalikes,
    render_do_not_confuse_sheet,
)
from hand_script.scripts import check_interference, load_script_catalog
from hand_script.study_resources import (
    StudyResourceError,
    load_study_resources,
    parse_study_resources,
)


def _raw(name: str) -> dict:
    return json.loads(resources.files("hand_script.data").joinpath(name).read_text("utf-8"))


def _valid_svgs(html_doc: str) -> None:
    assert "<script" not in html_doc.lower()
    for svg in re.findall(r"<svg\b.*?</svg>", html_doc, flags=re.DOTALL):
        ET.fromstring(svg)


# --- founding texts -------------------------------------------------------------


def test_every_language_pathway_has_a_founding_text() -> None:
    reg = load_founding_texts()
    lmap = load_language_map()
    assert reg.coverage_gaps(lmap) == ()
    assert {t.language for t in reg.texts} == {lang.id for lang in lmap.languages}
    for t in reg.texts:
        assert t.edition and t.public_domain_note
        if t.verification == "certain":
            assert t.passage is not None and t.passage.word_gloss
        else:
            assert t.verification_note


def test_certain_passages_gloss_every_word_in_the_text() -> None:
    reg = load_founding_texts()
    genesis = next(t for t in reg.texts if t.passage and t.passage.ref == "GENESIS.1.1")
    assert genesis.verification == "certain"
    assert genesis.passage.word_gloss[0].form == "בְּרֵאשִׁית"
    iliad = next(t for t in reg.texts if t.passage and t.passage.ref == "ILIAD.1.1")
    assert len(iliad.passage.word_gloss) == len(iliad.passage.text.split())
    # Unverified material is flagged, not dropped.
    flagged = {t.language for t in reg.needing_verification()}
    assert {"classical-malay", "swahili", "classical-nahuatl", "japanese"} <= flagged


def test_founding_texts_reject_bad_entries() -> None:
    raw = _raw("founding_texts.json")

    unknown = copy.deepcopy(raw)
    unknown["texts"][0]["pathway"] = "no-such-pathway"
    with pytest.raises(FoundingTextError, match="unknown pathway"):
        parse_founding_texts(unknown)

    wrong_word = copy.deepcopy(raw)
    iliad = next(t for t in wrong_word["texts"] if t.get("passage", {}).get("ref") == "ILIAD.1.1")
    iliad["passage"]["word_gloss"][0]["form"] = "Ὀδυσσεύς"
    with pytest.raises(FoundingTextError, match="does not occur in the text"):
        parse_founding_texts(wrong_word)

    wrong_script = copy.deepcopy(raw)
    iliad = next(t for t in wrong_script["texts"] if t.get("passage", {}).get("ref") == "ILIAD.1.1")
    iliad["passage"]["text"] = iliad["passage"]["text"].replace("Μ", "M")  # Latin M
    with pytest.raises(FoundingTextError, match="outside GREEK"):
        parse_founding_texts(wrong_script)

    no_note = copy.deepcopy(raw)
    entry = next(t for t in no_note["texts"] if t["verification"] == "needs-verification")
    del entry["verification_note"]
    with pytest.raises(FoundingTextError, match="must say what to check"):
        parse_founding_texts(no_note)

    certain_without_passage = copy.deepcopy(raw)
    entry = next(t for t in certain_without_passage["texts"] if "passage" not in t)
    entry["verification"] = "certain"
    with pytest.raises(FoundingTextError):
        parse_founding_texts(certain_without_passage)


# --- concepts -------------------------------------------------------------------


def test_lexical_map_has_twenty_plus_concepts_spanning_many_scripts() -> None:
    net = load_lexical_network()
    assert len(net.clusters) >= 20
    wide = [cl.id for cl in net.clusters if len(concept_view(cl.id, network=net).scripts) >= 8]
    assert len(wide) >= 15
    every_script_used = {n.script for n in net.nodes}
    assert {"latin", "greek", "cyrillic", "hebrew", "arabic", "hangul"} <= every_script_used
    assert {"devanagari", "kana", "kanji"} <= every_script_used


def test_concept_view_keeps_relation_discipline() -> None:
    view = concept_view("king")
    by_form = {f.node.form: f for f in view.forms}
    assert by_form["rēx"].relation == "cognate"
    assert by_form["kuningas"].relation == "borrowing"
    assert by_form["царь"].relation == "borrowing"
    assert by_form["βασιλεύς"].relation == "comparison"
    assert {r.form for r in view.roots} == {"*h₃rḗǵs", "*malk-", "*kuningaz"}
    # Scripts come out in catalog order and every form sits under its own script.
    cat_order = [s.id for s in load_script_catalog().scripts]
    assert list(view.scripts) == sorted(view.scripts, key=cat_order.index)
    seven = concept_view("seven")
    pairs = {(f.via, f.node.id): f.relation for f in seven.forms}
    assert pairs[("ar-seven", "sw-seven")] == "borrowing"
    assert pairs[("pie-seven", "fi-seven")] == "comparison"


def test_concept_sheet_renders_every_script_with_its_own_ruling() -> None:
    html_doc = render_concept_sheet("heart")
    _valid_svgs(html_doc)
    assert html_doc == render_concept_sheet("heart")  # deterministic
    for form in ("हृद्", "καρδία", "сердце", "לֵב", "قَلْب", "마음", "こころ", "心", "heorte"):
        assert form in html_doc
    for ruling in ("ruling-four-line", "ruling-abjad-rtl", "ruling-head-line", "ruling-square"):
        assert ruling in html_doc
    with pytest.raises(KeyError, match="unknown concept"):
        render_concept_sheet("no-such-concept")


# --- study resources ------------------------------------------------------------


def test_every_script_has_a_digital_and_a_paper_source() -> None:
    reg = load_study_resources()
    cat = load_script_catalog()
    assert reg.coverage_gaps(cat) == ()
    assert len(reg.resources) == len(cat.scripts)
    for res in reg.resources:
        assert res.digital.url.startswith("https://")
        assert str(res.paper.year) in res.paper.citation()
        assert res.paper.author in res.paper.citation()
    assert reg.for_script("persian").script == "arabic"
    assert reg.for_script("hiragana").script == "kana"
    with pytest.raises(KeyError):
        reg.for_script("klingon")


def test_study_resources_reject_bad_entries() -> None:
    raw = _raw("study_resources.json")
    dup = copy.deepcopy(raw)
    dup["resources"].append(copy.deepcopy(dup["resources"][0]))
    with pytest.raises(StudyResourceError, match="duplicate script"):
        parse_study_resources(dup)
    http = copy.deepcopy(raw)
    http["resources"][0]["digital"]["url"] = "http://example.org"
    with pytest.raises(StudyResourceError, match="https"):
        parse_study_resources(http)
    no_year = copy.deepcopy(raw)
    del no_year["resources"][0]["paper"]["year"]
    with pytest.raises(StudyResourceError, match="year"):
        parse_study_resources(no_year)


# --- look-alikes ----------------------------------------------------------------


def test_every_script_pair_is_reviewed_for_lookalikes() -> None:
    cat = load_script_catalog()
    reg = load_lookalikes(script_catalog=cat)
    assert reg.coverage_gaps(cat) == ()
    ids = [s.id for s in cat.scripts]
    statuses = {reg.pair_status(a, b) for a, b in itertools.combinations(ids, 2)}
    assert statuses == {"lookalikes", "clear"}
    gc = {(p.a.glyph, p.b.glyph) for p in reg.for_scripts(["greek", "cyrillic"])}
    assert ("Η", "Н") in gc
    assert reg.for_scripts(["greek", "cyrillic"], min_risk="high")
    assert all(p.risk == "high" for p in reg.for_scripts(ids, min_risk="high"))


def test_lookalikes_reject_wrong_unicode_and_double_listing() -> None:
    raw = _raw("lookalikes.json")
    fake = copy.deepcopy(raw)
    # A Latin capital H pasted where Greek eta belongs: invisible, but caught.
    entry = next(p for p in fake["pairs"] if p["b"]["glyph"] == "Η")
    entry["b"]["glyph"] = "H"
    with pytest.raises(LookalikeError, match="labelled greek"):
        parse_lookalikes(fake)

    both = copy.deepcopy(raw)
    both["clear_pairs"].append(["latin", "greek"])
    with pytest.raises(LookalikeError, match="both cleared and listed"):
        parse_lookalikes(both)

    same = copy.deepcopy(raw)
    same["pairs"][0]["scripts"] = ["latin", "latin"]
    with pytest.raises(LookalikeError, match="two different scripts"):
        parse_lookalikes(same)


def test_interference_check_reports_lookalikes_without_new_warnings() -> None:
    rep = check_interference(["latin", "arabic", "kanji"])
    assert rep.warnings == ()
    assert rep.lookalikes  # Latin l / Arabic alif, Latin O / 口, ...
    kana_kanji = check_interference(["kana", "kanji"])
    glyphs = {(p.a.glyph, p.b.glyph) for p in kana_kanji.lookalikes}
    assert ("カ", "力") in glyphs and ("ニ", "二") in glyphs
    clear = check_interference(["devanagari", "georgian"])
    assert clear.lookalikes == ()


def test_do_not_confuse_sheet() -> None:
    full = render_do_not_confuse_sheet()
    _valid_svgs(full)
    assert full == render_do_not_confuse_sheet()
    assert "Clear pairs:" in full
    sub = render_do_not_confuse_sheet(["greek", "latin"])
    assert "Ρ" in sub and "Н" not in sub
    with pytest.raises(ValueError):
        render_do_not_confuse_sheet(["greek"])
    with pytest.raises(KeyError):
        render_do_not_confuse_sheet(["greek", "klingon"])


# --- One script's roots and words ------------------------------------------------


def test_script_roots_sheet_has_every_form_and_the_opening_passage() -> None:
    net = load_lexical_network()
    for script_id in scripts_with_concepts(net):
        page = render_script_roots_sheet(script_id, network=net)
        for cluster in net.clusters:
            for f in concept_view(cluster.id, network=net).forms_in_script(script_id):
                assert f"<bdi>{f.node.form}</bdi>" in page
        for passage in net.passages:
            assert (passage.ref in page) == (passage.script == script_id)


def test_script_roots_sheet_lists_only_roots_reached_by_descent() -> None:
    net = load_lexical_network()
    inherited = 0
    for cluster in net.clusters:
        view = concept_view(cluster.id, network=net)
        for f in view.forms:
            root = inherited_root(f, view)
            if not f.descends_from:
                assert root is None
            inherited += root is not None
    assert inherited > 0
    # Korean forms are tied to these groups by comparison only, so no root is claimed.
    assert "<strong>Root:</strong>" not in render_script_roots_sheet("hangul", network=net)
    assert "<strong>Root:</strong>" in render_script_roots_sheet("greek", network=net)


def test_a_root_is_found_when_another_relation_reaches_the_form_first() -> None:
    net = load_lexical_network()
    for cluster in net.clusters:
        view = concept_view(cluster.id, network=net)
        form = next((f for f in view.forms if inherited_root(f, view) is not None), None)
        if form is not None:
            break
    assert form is not None
    other = next(f for f in view.forms if f.node.id not in {form.node.id, form.via})
    first = next(e for e in net.get_cluster_edges(cluster.id) if e.target == form.node.id)
    comparison = dataclasses.replace(first, source=other.node.id, relation="comparison")
    mixed = dataclasses.replace(net, edges=(comparison, *net.edges))
    again = concept_view(cluster.id, network=mixed)
    shown = next(f for f in again.forms if f.node.id == form.node.id)
    assert shown.relation == "comparison"
    assert inherited_root(shown, again) == inherited_root(form, view)
    # A dead-end first parent must not hide the second; no root without a descent edge.
    dead_end = dataclasses.replace(form, descends_from=("elsewhere", *form.descends_from))
    assert inherited_root(dead_end, view) == inherited_root(form, view)
    assert inherited_root(dataclasses.replace(form, descends_from=()), view) is None


def test_the_opening_passage_may_wrap_inside_its_card() -> None:
    page = render_script_roots_sheet("hangul")
    assert 'style="flex: 1 1 auto; min-width: 0"' in page


def test_concept_sheet_takes_a_concept_or_a_script(capsys, tmp_path: Path) -> None:
    sheet = tmp_path / "greek.html"
    assert main(["concept-sheet", "--script", "greek", "-o", str(sheet)]) == 0
    assert "ὕδωρ" in sheet.read_text(encoding="utf-8")
    assert main(["concept-sheet"]) == 2
    assert main(["concept-sheet", "water", "--script", "greek"]) == 2
    assert main(["concept-sheet", "--script", "georgian"]) == 2
    assert "scripts with them" in capsys.readouterr().err


# --- CLI ------------------------------------------------------------------------


def test_cross_script_cli_commands(capsys, tmp_path: Path) -> None:
    assert main(["concept", "--json"]) == 0
    listing = json.loads(capsys.readouterr().out)
    assert len(listing) >= 20

    assert main(["concept", "water", "--json"]) == 0
    water = json.loads(capsys.readouterr().out)
    assert "hangul" in water["scripts"]

    assert main(["concept", "water"]) == 0
    assert "вода" in capsys.readouterr().out

    sheet = tmp_path / "water.html"
    assert main(["concept-sheet", "water", "-o", str(sheet)]) == 0
    assert "ὕδωρ" in sheet.read_text(encoding="utf-8")

    assert main(["founding-texts", "--language", "latin", "--json"]) == 0
    latin = json.loads(capsys.readouterr().out)
    assert {t["pathway"] for t in latin} == {"classical-augustan", "late-vulgate"}

    assert main(["founding-texts", "--unverified"]) == 0
    assert "needs-verification" in capsys.readouterr().out

    assert main(["resources", "kanji"]) == 0
    assert "kanjivg" in capsys.readouterr().out.lower()

    assert main(["lookalikes", "latin", "cherokee", "--json"]) == 0
    assert len(json.loads(capsys.readouterr().out)) >= 10

    assert main(["check-interference", "latin", "greek"]) == 0
    assert "Look-alike letters to drill" in capsys.readouterr().out

    dnc = tmp_path / "dnc.html"
    assert main(["do-not-confuse", "hangul", "kana", "-o", str(dnc)]) == 0
    assert "ㅁ" in dnc.read_text(encoding="utf-8")

    assert main(["concept", "no-such-concept"]) == 2
    assert main(["resources", "klingon"]) == 2
    capsys.readouterr()


def test_every_alphabet_data_file_resolves_to_study_resources() -> None:
    from hand_script import scripts

    reg = load_study_resources()
    for alphabet_id in scripts.available():
        assert reg.for_script(alphabet_id).paper.title
