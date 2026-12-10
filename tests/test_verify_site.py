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


def test_css_url_and_import_references_are_checked(folder: Path) -> None:
    rebuilt_with(
        folder,
        "index.html",
        '<style>@import "https://example.org/a.css"; a{background:url(missing.png)}'
        "b{background:url('http://example.org/b.png')}c{background:url(data:image/png;base64,AA)}"
        '</style><p style="background:url(//example.org/c.png)">x</p>',
    )
    problems = site_verify.verify(folder).problems
    assert sorted(p.kind for p in problems) == [
        "broken-link",
        "network-reference",
        "network-reference",
        "network-reference",
    ]


def test_a_malformed_url_is_a_problem_not_a_crash(folder: Path) -> None:
    rebuilt_with(folder, "index.html", '<a href="http://[">x</a><a href="//]y">y</a>')
    assert [p.kind for p in site_verify.verify(folder).problems] == ["malformed-link"] * 2


def test_a_link_to_the_manifest_is_not_broken(folder: Path) -> None:
    rebuilt_with(folder, "index.html", '<a href="site-manifest.json">m</a>')
    assert site_verify.verify(folder).ok


def test_an_unlisted_symlink_is_reported(folder: Path) -> None:
    try:
        (folder / "notes.html").symlink_to(folder / "index.html")
    except (OSError, NotImplementedError):
        pytest.skip("cannot create symlinks here")
    assert [(p.kind, p.path) for p in site_verify.verify(folder).problems] == [
        ("unlisted", "notes.html")
    ]


def test_an_unreadable_file_is_a_problem_not_a_crash(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    victim = folder / sorted(p.name for p in folder.glob("*.html") if p.name != "index.html")[0]
    real = Path.read_bytes

    def read_bytes(self: Path) -> bytes:
        if self == victim:
            raise PermissionError("denied")
        return real(self)

    monkeypatch.setattr(Path, "read_bytes", read_bytes)
    problems = site_verify.verify(folder).problems
    assert [(p.kind, p.path) for p in problems] == [("unreadable", victim.name)]


def test_css_comments_and_string_literals_are_not_references(folder: Path) -> None:
    rebuilt_with(
        folder,
        "index.html",
        '<style>/* @import "https://example.org/unused.css"; url(gone.png) */'
        'a::before{content:"url(missing.png) @import"}'
        "b{background:url( 'index.html' )}</style>",
    )
    assert site_verify.verify(folder).ok


# --- the published site (``--url``): a local http.server fixture, no network -------------


@pytest.fixture()
def served(folder: Path):  # type: ignore[no-untyped-def]
    import functools
    import http.server
    import threading

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args: object) -> None:
            pass

    handler = functools.partial(Quiet, directory=str(folder))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}/"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_a_published_copy_of_main_verifies(served: str, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["verify-site", "--url", served]) == 0
    out = capsys.readouterr()
    assert out.err == ""
    assert out.out.startswith("published site ok: ")


def test_a_published_page_gone_or_edited_is_reported(served: str, folder: Path) -> None:
    pages = sorted(p for p in folder.glob("*.html") if p.name != "index.html")
    pages[0].unlink()
    pages[1].write_bytes(pages[1].read_bytes() + b"<!-- edited -->")
    problems = site_verify.verify_published(served).problems
    got = {(p.kind, p.path) for p in problems}
    assert ("missing", pages[0].name) in got
    assert ("changed", pages[1].name) in got
    assert not any(p.kind == "behind" for p in problems)


def test_a_site_behind_main_is_reported(served: str, folder: Path) -> None:
    pages = sorted(p for p in folder.glob("*.html") if p.name != "index.html")
    # Re-seal the manifest over an old page and an extra one, as an older build would.
    pages[0].write_text("<p>older</p>", encoding="utf-8")
    ghost = folder / "retired.html"
    ghost.write_text("<p>retired</p>", encoding="utf-8")
    pages[1].unlink()
    files = [p for p in folder.rglob("*") if p.is_file()]
    (folder / site_verify.MANIFEST_NAME).write_bytes(
        site_verify.build_manifest(folder, files, "0.0.1", "2026-12-01")
    )
    problems = site_verify.verify_published(served).problems
    got = {(p.kind, p.path) for p in problems}
    assert ("behind", site_verify.MANIFEST_NAME) in got
    assert ("behind", pages[0].name) in got
    assert ("behind", "retired.html") in got
    assert ("behind", pages[1].name) in got
    assert {p.kind for p in problems} == {"behind"}


def test_an_unreachable_or_bad_published_manifest_is_a_problem(served: str, folder: Path) -> None:
    report = site_verify.verify_published("http://127.0.0.1:9/", timeout=2)
    assert [p.kind for p in report.problems] == ["unreachable"]
    assert [p.kind for p in site_verify.verify_published("ftp://example.org/").problems] == [
        "unreachable"
    ]
    (folder / site_verify.MANIFEST_NAME).write_text("{not json", encoding="utf-8")
    assert [p.kind for p in site_verify.verify_published(served).problems] == ["bad-manifest"]
    (folder / site_verify.MANIFEST_NAME).unlink()
    assert [p.kind for p in site_verify.verify_published(served).problems] == ["missing"]


def test_the_published_check_is_bounded(served: str) -> None:
    small = site_verify.verify_published(served, max_files=3).problems
    assert [p.kind for p in small] == ["too-large"]
    big = site_verify.verify_published(served, max_bytes=10).problems
    assert any(p.kind == "unreachable" or p.kind == "too-large" for p in big)


def test_published_json_output_names_the_url(
    served: str, folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (folder / "index.html").write_bytes(b"changed")
    assert cli.main(["verify-site", "--url", served, "--json"]) == 1
    doc = json.loads(capsys.readouterr().out)
    assert doc["url"] == served and "folder" not in doc and doc["ok"] is False
    assert any(p["kind"] == "changed" and p["path"] == "index.html" for p in doc["problems"])


def test_a_folder_and_a_url_together_or_neither_is_an_error(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["verify-site"]) == 2
    assert cli.main(["verify-site", str(folder), "--url", "http://127.0.0.1:9/"]) == 2
    assert capsys.readouterr().err.count("error:") == 2


def test_a_published_site_with_bundled_fonts_is_built_with_them(
    served: str, folder: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (folder / "fonts").mkdir()
    (folder / "fonts" / "Face.ttf").write_bytes(b"face")
    files = [p for p in folder.rglob("*") if p.is_file()]
    (folder / site_verify.MANIFEST_NAME).write_bytes(
        site_verify.build_manifest(folder, files, "0.0.1", "2026-12-01")
    )
    # Without the faces the build cannot be compared: said so, not reported as behind.
    problems = site_verify.verify_published(served, font_dir=tmp_path / "none").problems
    assert [p.kind for p in problems] == ["not-compared"]
    assert "fonts --fetch" in problems[0].detail
    # With them the local build bundles fonts from the given folder.
    seen: dict[str, object] = {}
    real = site.build_site

    def build(out: Path, start: date, *args: object, **kwargs: object) -> list[Path]:
        seen.update(kwargs)
        return real(out, start)

    monkeypatch.setattr(site, "build_site", build)
    site_verify.verify_published(served, font_dir=tmp_path)
    assert seen == {"bundle_fonts": True, "font_dir": tmp_path}


def test_an_interrupted_download_is_a_problem_not_a_crash() -> None:
    import socket
    import threading

    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(5)

    def serve() -> None:
        while True:
            try:
                conn, _ = listener.accept()
            except OSError:
                return
            conn.recv(4096)
            conn.sendall(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\na\r\nabc")
            conn.close()

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{listener.getsockname()[1]}/"
        report = site_verify.verify_published(url, timeout=5)
    finally:
        listener.close()
        thread.join(timeout=5)
    assert [p.kind for p in report.problems] == ["unreachable"]


def test_a_manifest_date_the_builder_cannot_use_is_a_problem(served: str, folder: Path) -> None:
    (folder / site_verify.MANIFEST_NAME).write_bytes(
        site_verify.build_manifest(folder, [], "0.0.1", "9999-12-31")
    )
    assert [p.kind for p in site_verify.verify_published(served).problems] == ["bad-manifest"]


def test_the_file_bound_admits_the_registered_fonts() -> None:
    assert site_verify.MAX_FILE_BYTES >= 12 * 1024 * 1024
