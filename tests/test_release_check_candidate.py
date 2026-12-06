"""``tools/release_check.py --candidate``: a complete candidate passes, each defect is named."""

from __future__ import annotations

import importlib.util
import io
import shutil
import tarfile
import zipfile
from pathlib import Path

import pytest

import hand_script

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rcheck = _load("release_check")
rc = _load("release_candidate")
VERSION = hand_script.__version__
DAY = "2026-01-02"


def _write_site(site: Path, day: str, *, fonts: bool) -> None:
    site.mkdir(parents=True)
    (site / "index.html").write_text(f"<html>{day}</html>", encoding="utf-8")
    (site / f"daily-{day}.html").write_text("daily", encoding="utf-8")
    if fonts:
        (site / "fonts").mkdir()
        (site / "fonts" / "OFL.txt").write_text("licence", encoding="utf-8")


@pytest.fixture(scope="module")
def parts(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Real wheel and sdist plus a small site, as a pristine source for each case."""
    base = tmp_path_factory.mktemp("parts")
    rc.build_wheel(base)
    rc.build_sdist(base)
    _write_site(base / "bundled", DAY, fonts=True)
    return base


@pytest.fixture
def candidate(parts: Path, tmp_path: Path) -> Path:
    folder = tmp_path / "candidate"
    folder.mkdir()
    names = rc.candidate_names(VERSION)
    shutil.copy2(parts / names["wheel"], folder)
    shutil.copy2(parts / names["sdist"], folder)
    rc.build_site_zip(parts / "bundled", folder / names["site_zip"])
    _write_site(folder / "site", DAY, fonts=False)
    rc.write_sums(folder)
    return folder


def _check(folder: Path, date: str | None = DAY) -> list[str]:
    return rcheck.check_candidate(folder, VERSION, date)


def _resum(folder: Path) -> None:
    (folder / "SHA256SUMS").unlink()
    rc.write_sums(folder)


def _rewrite_zip(path: Path, edit) -> None:
    with zipfile.ZipFile(path) as zf:
        members = [(i, zf.read(i)) for i in zf.infolist()]
    with zipfile.ZipFile(path, "w") as out:
        for info, data in edit(members):
            out.writestr(info, data)


def test_complete_candidate_passes(candidate: Path) -> None:
    assert _check(candidate) == []
    assert _check(candidate, None) == []


def test_cli_exit_status_and_read_only(candidate: Path, capsys) -> None:
    before = sorted((p.name, p.stat().st_mtime_ns) for p in candidate.rglob("*"))
    assert rcheck.main(["--candidate", str(candidate), "--date", DAY]) == 0
    assert sorted((p.name, p.stat().st_mtime_ns) for p in candidate.rglob("*")) == before
    (candidate / "stray.txt").write_text("x", encoding="utf-8")
    assert rcheck.main(["--candidate", str(candidate)]) == 1
    assert "stray.txt" in capsys.readouterr().out


def test_missing_asset_and_not_a_folder(candidate: Path, tmp_path: Path) -> None:
    name = rc.candidate_names(VERSION)["sdist"]
    (candidate / name).unlink()
    problems = _check(candidate)
    assert f"missing top-level entry: {name}" in problems
    assert any(f"lists {name}" in p for p in problems)
    assert _check(tmp_path / "nope")[0].endswith("not a candidate folder")


def test_extra_file_is_unexpected_and_unlisted(candidate: Path) -> None:
    (candidate / "notes.txt").write_text("x", encoding="utf-8")
    problems = _check(candidate)
    assert "unexpected top-level entry: notes.txt" in problems
    assert "SHA256SUMS omits notes.txt" in problems


def test_checksum_manifest_omission_and_corruption(candidate: Path) -> None:
    sums = candidate / "SHA256SUMS"
    lines = sums.read_text(encoding="utf-8").splitlines(keepends=True)
    wheel = rc.candidate_names(VERSION)["wheel"]
    sums.write_text("".join(ln for ln in lines if wheel not in ln), encoding="utf-8")
    assert f"SHA256SUMS omits {wheel}" in _check(candidate)
    sums.write_text("".join(lines) + lines[0], encoding="utf-8")
    assert any("is listed twice" in p for p in _check(candidate))
    sums.write_text("".join(lines), encoding="utf-8")
    (candidate / "site" / "index.html").write_text("changed", encoding="utf-8")
    assert "site/index.html: checksum differs from SHA256SUMS" in _check(candidate)


def test_unsafe_or_malformed_checksum_lines(candidate: Path) -> None:
    sums = candidate / "SHA256SUMS"
    sums.write_text(sums.read_text() + f"{'0' * 64}  ../escape\nnot a line\n", encoding="utf-8")
    problems = _check(candidate)
    assert any("unsafe path '../escape'" in p for p in problems)
    assert any("malformed line" in p for p in problems)


def test_corrupt_wheel_is_named(candidate: Path) -> None:
    wheel = candidate / rc.candidate_names(VERSION)["wheel"]
    wheel.write_bytes(b"not a zip")
    _resum(candidate)
    assert any(p.startswith(f"{wheel.name}:") for p in _check(candidate))


def test_stale_wheel_version_is_named(candidate: Path) -> None:
    names = rc.candidate_names(VERSION)
    stale = names["wheel"].replace(f"-{VERSION}-", "-0.0.1-")
    (candidate / names["wheel"]).rename(candidate / stale)
    _resum(candidate)
    problems = _check(candidate)
    assert f"missing top-level entry: {names['wheel']}" in problems
    assert f"unexpected top-level entry: {stale}" in problems


def test_wheel_metadata_version_is_checked(candidate: Path) -> None:
    wheel = candidate / rc.candidate_names(VERSION)["wheel"]

    def edit(members):
        for info, data in members:
            if info.filename.endswith(".dist-info/METADATA"):
                data = data.replace(f"Version: {VERSION}".encode(), b"Version: 9.9.9")
            yield info, data

    _rewrite_zip(wheel, edit)
    _resum(candidate)
    problems = _check(candidate)
    assert any(f"{wheel.name}:" in p and "9.9.9" in p for p in problems)
    assert any("disagree" in p for p in problems)


def test_wheel_missing_packaged_file(candidate: Path) -> None:
    wheel = candidate / rc.candidate_names(VERSION)["wheel"]
    _rewrite_zip(wheel, lambda ms: [m for m in ms if not m[0].filename.endswith("cli.py")])
    _resum(candidate)
    assert any("missing from wheel: hand_script/cli.py" in p for p in _check(candidate))


def _rewrite_tar(path: Path, edit) -> None:
    with tarfile.open(path, "r:gz") as tf:
        members = [(m, tf.extractfile(m).read() if m.isfile() else None) for m in tf.getmembers()]
    with tarfile.open(path, "w:gz") as out:
        for info, data in edit(members):
            out.addfile(info, io.BytesIO(data) if data is not None else None)


def test_sdist_extra_traversal_and_link_members(candidate: Path) -> None:
    sdist = candidate / rc.candidate_names(VERSION)["sdist"]
    prefix = f"hand_script-{VERSION}/"

    def edit(members):
        yield from members
        extra = tarfile.TarInfo(prefix + "extra.txt")
        extra.size = 1
        yield extra, b"x"
        escape = tarfile.TarInfo("../escape.txt")
        escape.size = 1
        yield escape, b"x"
        link = tarfile.TarInfo(prefix + "link")
        link.type = tarfile.SYMTYPE
        link.linkname = "/etc/passwd"
        yield link, None
        yield members[-1]

    _rewrite_tar(sdist, edit)
    _resum(candidate)
    problems = _check(candidate)
    assert any("unsafe member path '../escape.txt'" in p for p in problems)
    assert any("member hand_script-" in p and "link is a link" in p for p in problems)
    assert any("duplicate member" in p for p in problems)
    assert any("unexpected in sdist: extra.txt" in p for p in problems)


def test_site_zip_corruption_and_missing_licence(candidate: Path) -> None:
    zip_path = candidate / rc.candidate_names(VERSION)["site_zip"]
    _rewrite_zip(zip_path, lambda ms: [m for m in ms if m[0].filename != "fonts/OFL.txt"])
    _resum(candidate)
    problems = _check(candidate)
    assert any(zip_path.name in p for p in problems)

    zip_path.write_bytes(b"junk")
    _resum(candidate)
    assert any(p.startswith(f"{zip_path.name}:") for p in _check(candidate))


def test_site_zip_bad_checksum_member(candidate: Path) -> None:
    zip_path = candidate / rc.candidate_names(VERSION)["site_zip"]

    def edit(members):
        for info, data in members:
            yield info, (b"tampered" if info.filename == "index.html" else data)

    _rewrite_zip(zip_path, edit)
    _resum(candidate)
    assert any("checksum mismatch: index.html" in p for p in _check(candidate))


def test_site_folder_needs_index_and_licence_with_fonts(candidate: Path) -> None:
    (candidate / "site" / "index.html").unlink()
    (candidate / "site" / "fonts").mkdir()
    _resum(candidate)
    problems = _check(candidate)
    assert "site/: missing index.html" in problems
    assert "site/: has fonts but no fonts/OFL.txt" in problems


def test_symlink_is_rejected(candidate: Path) -> None:
    (candidate / "site" / "link.html").symlink_to(candidate / "site" / "index.html")
    problems = _check(candidate)
    assert "site/link.html: is a symlink" in problems


def test_stale_generated_dates(candidate: Path, tmp_path: Path) -> None:
    assert any("stale generated date" in p for p in _check(candidate, "2026-02-03"))
    shutil.rmtree(candidate / "site")
    _write_site(candidate / "site", "2025-12-31", fonts=False)
    _resum(candidate)
    problems = _check(candidate, None)
    assert any("stale generated dates" in p and "2025-12-31" in p for p in problems)


def test_default_mode_rejects_a_stray_date_option() -> None:
    with pytest.raises(SystemExit):
        rcheck.main(["--date", DAY])


def test_site_must_be_a_directory(candidate: Path) -> None:
    shutil.rmtree(candidate / "site")
    (candidate / "site").write_text("not a folder", encoding="utf-8")
    _resum(candidate)
    assert "site: is not a directory" in _check(candidate)


def test_sdist_without_pkg_info_fields_is_rejected(candidate: Path) -> None:
    sdist = candidate / rc.candidate_names(VERSION)["sdist"]

    def edit(members):
        for info, data in members:
            if info.name.endswith("/PKG-INFO"):
                info.size, data = 0, b""
            yield info, data

    _rewrite_tar(sdist, edit)
    _resum(candidate)
    assert any(
        p == f"{sdist.name}: metadata lacks a Name or Version field" for p in _check(candidate)
    )


def test_truncated_sdist_gzip_trailer_is_rejected(candidate: Path) -> None:
    sdist = candidate / rc.candidate_names(VERSION)["sdist"]
    sdist.write_bytes(sdist.read_bytes()[:-8])
    _resum(candidate)
    assert any(p.startswith(f"{sdist.name}:") for p in _check(candidate))
