"""Tests for project_manifest.json, scripts.json, languages.json, and linguistics_canon.json."""

from __future__ import annotations

import copy
import json
from importlib import resources
from pathlib import Path

import pytest

from hand_script.curriculum import (
    CurriculumError,
    load_language_map,
    load_linguistics_canon,
    parse_language_map,
    parse_linguistics_canon,
)
from hand_script.manifest import (
    ManifestError,
    load_manifest,
    parse_manifest,
    verify_preserved_copies,
)
from hand_script.scripts import (
    ScriptRegistryError,
    check_interference,
    load_script_catalog,
    parse_script_catalog,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_manifest_loads_and_verifies_preserved_docs() -> None:
    mf = load_manifest()
    assert mf.schema == "hand-script.manifest/1"
    assert mf.space.id == "053d129c-8941-4aa7-8dde-61aede81813d"
    assert len(mf.threads) == 12
    assert len(mf.external_exports) == 3

    verified = verify_preserved_copies(mf, REPO_ROOT)
    assert len(verified) == 3
    verified_paths = {rel for _, rel, _ in verified}
    assert "docs/perplexity/HS-M001-project-manifest.md" in verified_paths
    assert "docs/perplexity/HS-M001-inventory.json" in verified_paths
    assert "docs/perplexity/HS-F001-F002-preservation-report.md" in verified_paths


def test_manifest_implemented_modules_exist_and_import() -> None:
    mf = load_manifest()
    implemented = [c for c in mf.components if c.status == "implemented"]
    assert len(implemented) == 9
    for comp in implemented:
        assert comp.module is not None
        __import__(comp.module)


def test_manifest_rejects_bad_uuid_or_digest_mismatch(tmp_path: Path) -> None:
    raw = json.loads(
        resources.files("hand_script.data")
        .joinpath("project_manifest.json")
        .read_text(encoding="utf-8")
    )
    bad_uuid = copy.deepcopy(raw)
    bad_uuid["space"]["id"] = "NOT-A-LOWERCASE-UUID"
    with pytest.raises(ManifestError, match="UUID"):
        parse_manifest(bad_uuid)

    mf = parse_manifest(raw)
    doc = mf.imported_documents[0]
    fake_file = tmp_path / doc.path
    fake_file.parent.mkdir(parents=True, exist_ok=True)
    fake_file.write_text("tampered content\n", encoding="utf-8")
    with pytest.raises(ManifestError, match="sha256 mismatch"):
        verify_preserved_copies(mf, tmp_path)


def test_script_catalog_typologies_and_tracks() -> None:
    cat = load_script_catalog()
    assert len(cat.scripts) == 23
    ids = set(cat.by_id())
    assert {
        "latin",
        "greek",
        "cyrillic",
        "hebrew",
        "arabic",
        "hangul",
        "devanagari",
        "kana",
        "kanji",
    }.issubset(ids)

    kanji_stack = cat.get_track("kanji-first-stack")
    assert kanji_stack.scripts == ("latin", "cyrillic", "arabic", "kanji")
    greek_first = cat.get_track("greek-first-protocol")
    assert greek_first.scripts[0] == "greek"


def test_script_catalog_rejects_unknown_track_script() -> None:
    raw = json.loads(
        resources.files("hand_script.data").joinpath("scripts.json").read_text(encoding="utf-8")
    )
    broken = copy.deepcopy(raw)
    broken["tracks"]["kanji-first-stack"]["scripts"].append("klingon")
    with pytest.raises(ScriptRegistryError, match="unknown script 'klingon'"):
        parse_script_catalog(broken)


def test_interference_checks_flag_lookalikes_rtl_and_cap() -> None:
    # Greek + Cyrillic share bicameral lookalike group
    rep_gc = check_interference(["greek", "cyrillic"])
    assert "greco-roman-cyrillic-bicameral" in rep_gc.group_collisions
    assert len(rep_gc.warnings) >= 1

    # Hebrew + Arabic trigger concurrent RTL abjad warning
    rep_rtl = check_interference(["hebrew", "arabic"])
    assert "rtl-semitic-abjad-regime" in rep_rtl.group_collisions

    # Latin (baseline) + Arabic + Kanji stays within cap=2 with distinct regimes
    rep_clean = check_interference(["latin", "arabic", "kanji"])
    assert rep_clean.active_count == 2
    assert not rep_clean.exceeds_recommended_cap
    assert rep_clean.warnings == ()

    # Four active scripts exceed conservative cap=2
    rep_cap = check_interference(["greek", "arabic", "hangul", "devanagari"])
    assert rep_cap.exceeds_recommended_cap


def test_language_map_count_audit_and_chaucer_boundary() -> None:
    lmap = load_language_map()
    audit = lmap.count_audit()
    assert audit["turn6_core_languages"] == 16
    assert audit["archive_expansion_languages"] == 2
    assert audit["total_languages"] == 18
    assert audit["turn6_core_families"] == 9

    grc = lmap.filter_languages(script="greek")[0]
    pathway_ids = {p.id for p in grc.pathways}
    assert {"homeric", "koine-biblical"} == pathway_ids

    enm = next(lg for lg in lmap.languages if lg.id == "middle-english")
    assert "4444J99/chaucer" in enm.pathways[0].notes


def test_language_map_and_canon_validation_errors() -> None:
    raw_langs = json.loads(
        resources.files("hand_script.data").joinpath("languages.json").read_text(encoding="utf-8")
    )
    bad_langs = copy.deepcopy(raw_langs)
    bad_langs["languages"][0]["scripts"] = ["nonexistent-script"]
    with pytest.raises(CurriculumError, match="unknown script reference"):
        parse_language_map(bad_langs)

    canon = load_linguistics_canon()
    assert len(canon.works) >= 25
    ws_works = canon.filter_works(subfield="writing_systems")
    assert any(w.id == "daniels-bright-1996" for w in ws_works)

    raw_canon = json.loads(
        resources.files("hand_script.data")
        .joinpath("linguistics_canon.json")
        .read_text(encoding="utf-8")
    )
    bad_canon = copy.deepcopy(raw_canon)
    bad_canon["works"][0]["stage"] = "postdoctoral-mythic"
    with pytest.raises(CurriculumError, match="unknown stage"):
        parse_linguistics_canon(bad_canon)
<<<<<<< ours
||||||| base


# Complete scripts that no sequencing track in scripts.json schedules yet. Adding a track
# that covers one is the owner's decision (see issue #281); until then each is listed here,
# and the test below fails if a listed script gets onto a track, so this set cannot go stale.
COMPLETE_BUT_ON_NO_TRACK = {"coptic", "ogham", "runic", "syriac"}


def test_every_catalog_script_has_exactly_one_study_resource_row() -> None:
    from hand_script.study_resources import load_study_resources

    catalog_ids = [s.id for s in load_script_catalog().scripts]
    rows = [r.script for r in load_study_resources().resources]
    assert sorted(rows) == sorted(set(rows)), "duplicate study_resources.json rows"
    assert not set(catalog_ids) - set(rows), "scripts with no study_resources.json row"
    assert not set(rows) - set(catalog_ids), "orphan study_resources.json rows"


def test_every_complete_script_is_on_a_plan_track_within_the_cap() -> None:
    from datetime import date

    from hand_script import coverage, plan, scripts
    from hand_script.atlas import PRACTICE_TO_CATALOG

    catalog = load_script_catalog()
    complete = {PRACTICE_TO_CATALOG.get(s, s) for s in scripts.available() if not coverage.gaps(s)}
    assert complete, "COVERAGE.md lists no complete script"
    on_plan: set[str] = set()
    for track in catalog.tracks:
        p = plan.build_plan(date(2027, 1, 4), track=track.id)
        scheduled = {s for wk in p.weeks for s, _ in wk.active}
        # Scripts the track names but the plan reaches only after week 12, or keeps as
        # the baseline, are still on the plan; scripts without data cannot be scheduled.
        on_plan |= scheduled | set(p.baseline) | set(p.after)
        for wk in p.weeks:
            active = [s for s, _ in wk.active]
            assert len(active) <= p.cap, (track.id, wk.number, active)
            if active:
                report = check_interference(active, catalog, recommended_active_cap=p.cap)
                assert not report.group_collisions, (track.id, wk.number, active)
                assert not report.exceeds_recommended_cap, (track.id, wk.number, active)
    missing = complete - on_plan
    assert missing == COMPLETE_BUT_ON_NO_TRACK, (
        f"complete scripts absent from every plan track: {sorted(missing)}"
    )
=======


def test_every_catalog_script_has_exactly_one_study_resource_row() -> None:
    from hand_script.study_resources import load_study_resources

    catalog_ids = [s.id for s in load_script_catalog().scripts]
    rows = [r.script for r in load_study_resources().resources]
    assert sorted(rows) == sorted(set(rows)), "duplicate study_resources.json rows"
    assert not set(catalog_ids) - set(rows), "scripts with no study_resources.json row"
    assert not set(rows) - set(catalog_ids), "orphan study_resources.json rows"


def test_every_complete_script_is_on_a_plan_track_within_the_cap() -> None:
    from datetime import date

    from hand_script import coverage, plan, scripts
    from hand_script.atlas import PRACTICE_TO_CATALOG

    catalog = load_script_catalog()
    complete = {PRACTICE_TO_CATALOG.get(s, s) for s in scripts.available() if not coverage.gaps(s)}
    assert complete, "COVERAGE.md lists no complete script"
    on_plan: set[str] = set()
    for track in catalog.tracks:
        p = plan.build_plan(date(2027, 1, 4), track=track.id)
        scheduled = {s for wk in p.weeks for s, _ in wk.active}
        # Latin is the established baseline; all other complete scripts must be active.
        on_plan |= scheduled | set(p.baseline)
        for wk in p.weeks:
            active = [s for s, _ in wk.active]
            assert len(active) <= p.cap, (track.id, wk.number, active)
            if active:
                report = check_interference(active, catalog, recommended_active_cap=p.cap)
                assert not report.group_collisions, (track.id, wk.number, active)
                assert not report.exceeds_recommended_cap, (track.id, wk.number, active)
    missing = complete - on_plan
    assert not missing, f"complete scripts absent from active plan weeks: {sorted(missing)}"
>>>>>>> theirs
