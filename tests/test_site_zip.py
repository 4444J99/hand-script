"""Deterministic, safe ZIP bundles of the completed offline site."""

import zipfile
from datetime import date
from pathlib import Path

import pytest

from hand_script import cli, site


def test_cli_zip_requires_explicit_overwrite(tmp_path: Path, monkeypatch, capsys) -> None:
    root = tmp_path / "site"
    destination = tmp_path / "portable.zip"

    def fake_build(out: Path, *_args, **_kwargs) -> list[Path]:
        out.mkdir(parents=True, exist_ok=True)
        page = out / "index.html"
        page.write_text("site", encoding="utf-8")
        return [page]

    monkeypatch.setattr(site, "build_site", fake_build)
    args = ["site", "--out", str(root), "--zip", str(destination)]
    assert cli.main(args) == 0
    original = destination.read_bytes()
    assert cli.main(args) == 1
    assert destination.read_bytes() == original
    assert "use --overwrite" in capsys.readouterr().err
    assert cli.main([*args, "--overwrite"]) == 0
    assert site.verify_zip(destination) == ["index.html"]


def test_plain_site_archive_is_complete_verified_and_deterministic(tmp_path: Path) -> None:
    root = tmp_path / "site"
    written = site.build_site(root, date(2026, 12, 1))
    first = site.write_zip(tmp_path / "first.zip", root, written)
    second = site.write_zip(tmp_path / "second.zip", root, written)

    assert first.read_bytes() == second.read_bytes()
    expected = sorted(path.relative_to(root).as_posix() for path in written)
    assert site.verify_zip(first) == expected
    with zipfile.ZipFile(first) as archive:
        names = archive.namelist()
        assert names == sorted(names)
        assert len(names) == len(set(names)) == len(written) + 1
        assert all(not name.startswith("/") and ".." not in Path(name).parts for name in names)
        for info in archive.infolist():
            assert info.date_time == site.ZIP_TIMESTAMP
            assert (info.external_attr >> 16) & 0o777 == 0o644


def test_unicode_names_manifest_tamper_and_overwrite(tmp_path: Path) -> None:
    root = tmp_path / "site"
    root.mkdir()
    payload = root / "练习-é.html"
    payload.write_text("practice\n", encoding="utf-8")
    archive_path = site.write_zip(tmp_path / "site.zip", root, [payload])
    assert site.verify_zip(archive_path) == [payload.name]

    original = archive_path.read_bytes()
    with pytest.raises(site.SiteArchiveError, match="already exists"):
        site.write_zip(archive_path, root, [payload])
    assert archive_path.read_bytes() == original

    site.write_zip(archive_path, root, [payload], overwrite=True)
    with zipfile.ZipFile(archive_path) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    members[payload.name] = b"tampered\n"
    with zipfile.ZipFile(archive_path, "w") as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    with pytest.raises(site.SiteArchiveError, match="checksum mismatch"):
        site.verify_zip(archive_path)


def test_archive_rejects_files_outside_site_root_and_unsafe_members(tmp_path: Path) -> None:
    root = tmp_path / "site"
    root.mkdir()
    outside = tmp_path / "outside.html"
    outside.write_text("outside", encoding="utf-8")
    with pytest.raises(site.SiteArchiveError, match="escapes"):
        site.write_zip(tmp_path / "bad.zip", root, [outside])

    bad = tmp_path / "traversal.zip"
    with zipfile.ZipFile(bad, "w") as archive:
        archive.writestr("../escape.html", "bad")
        archive.writestr(site.ZIP_MANIFEST, "")
    with pytest.raises(site.SiteArchiveError, match="unsafe"):
        site.verify_zip(bad)


def test_overwrite_does_not_delete_archive_when_open_fails(tmp_path: Path, monkeypatch) -> None:
    root = tmp_path / "site"
    root.mkdir()
    payload = root / "index.html"
    payload.write_text("site", encoding="utf-8")
    destination = tmp_path / "site.zip"
    site.write_zip(destination, root, [payload])
    original = destination.read_bytes()
    original_open = Path.open

    def fail_destination_write(self, mode="r", *args, **kwargs):
        if self == destination and "w" in str(mode):
            raise PermissionError("read-only archive")
        return original_open(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fail_destination_write)
    with pytest.raises(PermissionError, match="read-only archive"):
        site.write_zip(destination, root, [payload], overwrite=True)
    assert destination.is_file()
    assert destination.read_bytes() == original
