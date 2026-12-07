"""``hand-script verify-site``: a site folder checked offline against its manifest."""

from __future__ import annotations

import json
import zipfile
from datetime import date
from pathlib import Path

import pytest

from hand_script import cli, site, site_verify

DAY = date(2026, 12, 1)


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("built") / "site"
    site.build_site(root, DAY)
    return root


@pytest.fixture()
def folder(built: Path, tmp_path: Path) -> Path:
    copy = tmp_path / "site"
    copy.mkdir()
    for path in built.rglob("*"):
        if path.is_file():
            target = copy / path.relative_to(built)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(path.read_bytes())
    return copy


def kinds(folder: Path) -> set[str]:
    return {p.kind for p in site_verify.verify(folder).problems}


def test_a_clean_site_verifies_with_a_one_line_summary(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["verify-site", str(folder)]) == 0
    out = capsys.readouterr()
    assert out.err == ""
    assert out.out.count("\n") == 1
    assert out.out.startswith("site ok: ")
    assert "2026-12-01" in out.out


def test_manifest_lists_sorted_posix_paths_and_the_build(folder: Path) -> None:
    doc = json.loads((folder / site_verify.MANIFEST_NAME).read_text(encoding="utf-8"))
    assert doc["schema"] == site_verify.SCHEMA
    assert doc["date"] == "2026-12-01"
    assert doc["version"]
    names = list(doc["files"])
    assert names == sorted(names)
    assert "index.html" in names and site_verify.MANIFEST_NAME not in names
    assert all("\\" not in n and len(h) == 64 for n, h in doc["files"].items())


def test_two_builds_from_one_date_have_identical_manifests(built: Path, tmp_path: Path) -> None:
    site.build_site(tmp_path / "again", DAY)
    name = site_verify.MANIFEST_NAME
    assert (tmp_path / "again" / name).read_bytes() == (built / name).read_bytes()


def test_a_deleted_page_is_reported(folder: Path) -> None:
    victim = sorted(p for p in folder.glob("*.html") if p.name != "index.html")[0]
    victim.unlink()
    problems = site_verify.verify(folder).problems
    assert any(p.kind == "missing" and p.path == victim.name for p in problems)


def test_an_edited_page_is_reported(folder: Path) -> None:
    victim = sorted(p for p in folder.glob("*.html") if p.name != "index.html")[0]
    victim.write_bytes(victim.read_bytes() + b"<!-- edited -->")
    problems = site_verify.verify(folder).problems
    assert [(p.kind, p.path) for p in problems if p.kind == "changed"] == [("changed", victim.name)]


def test_an_extra_file_is_reported(folder: Path) -> None:
    (folder / "notes.txt").write_text("not part of the site", encoding="utf-8")
    problems = site_verify.verify(folder).problems
    assert [(p.kind, p.path) for p in problems] == [("unlisted", "notes.txt")]


def rebuilt_with(folder: Path, page: str, html: str) -> None:
    """Replace ``page`` and re-seal the manifest, so only the link checks can object."""
    (folder / page).write_text(html, encoding="utf-8")
    files = [p for p in folder.rglob("*") if p.is_file()]
    (folder / site_verify.MANIFEST_NAME).write_bytes(
        site_verify.build_manifest(folder, files, "0.1.0", "2026-12-01")
    )


def test_a_broken_relative_link_is_reported(folder: Path) -> None:
    rebuilt_with(folder, "index.html", '<a href="no-such-page.html#top">x</a>')
    problems = site_verify.verify(folder).problems
    assert [(p.kind, p.path) for p in problems] == [("broken-link", "index.html")]


def test_a_link_leaving_the_folder_is_reported(folder: Path) -> None:
    rebuilt_with(folder, "index.html", '<a href="../elsewhere.html">x</a><img src="/abs.png">')
    problems = site_verify.verify(folder).problems
    assert [p.kind for p in problems] == ["outside-link", "outside-link"]


def test_an_http_reference_is_reported(folder: Path) -> None:
    rebuilt_with(
        folder,
        "index.html",
        '<script src="https://example.org/a.js"></script><a href="http://example.org/">x</a>'
        '<link href="//example.org/s.css">',
    )
    problems = site_verify.verify(folder).problems
    assert [p.kind for p in problems] == ["network-reference"] * 3


def test_fragments_and_in_folder_links_are_fine(folder: Path) -> None:
    other = sorted(p.name for p in folder.glob("*.html") if p.name != "index.html")[0]
    rebuilt_with(folder, "index.html", f'<a href="#top">a</a><a href="{other}?x=1#y">b</a>')
    assert site_verify.verify(folder).ok


def test_a_missing_or_damaged_manifest_is_reported(folder: Path) -> None:
    manifest = folder / site_verify.MANIFEST_NAME
    manifest.write_text("{not json", encoding="utf-8")
    assert kinds(folder) == {"bad-manifest"}
    manifest.unlink()
    assert kinds(folder) == {"no-manifest"}
    assert kinds(folder / "nowhere") == {"no-folder"}


def test_json_output_and_exit_status(folder: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["verify-site", str(folder), "--json"]) == 0
    clean = json.loads(capsys.readouterr().out)
    assert clean["ok"] is True and clean["problems"] == [] and clean["files"] > 500
    (folder / "extra.txt").write_text("x", encoding="utf-8")
    assert cli.main(["verify-site", str(folder), "--json"]) == 1
    bad = json.loads(capsys.readouterr().out)
    assert bad["ok"] is False
    assert bad["problems"] == [
        {"kind": "unlisted", "path": "extra.txt", "detail": "not in the manifest"}
    ]


def test_problems_go_to_stderr_and_fail_the_command(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (folder / "extra.txt").write_text("x", encoding="utf-8")
    assert cli.main(["verify-site", str(folder)]) == 1
    out = capsys.readouterr()
    assert "unlisted: extra.txt" in out.err
    assert out.out.startswith("site NOT ok")


def test_the_zip_contains_the_manifest_and_unzips_to_a_verified_site(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "site"
    archive = tmp_path / "site.zip"
    assert (
        cli.main(["site", "--out", str(root), "--zip", str(archive), "--date", "2026-12-01"]) == 0
    )
    capsys.readouterr()
    with zipfile.ZipFile(archive) as z:
        assert site_verify.MANIFEST_NAME in z.namelist()
        z.extractall(tmp_path / "unzipped")
    assert site_verify.verify(tmp_path / "unzipped").ok
