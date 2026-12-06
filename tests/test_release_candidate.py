"""The release-candidate build (tools/release_candidate.py) and its workflow.

The site build itself is exercised by test_site.py; here it is replaced by a stub
that records the date it was given, so the checks stay fast and offline.
"""

from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import zipfile
from datetime import date
from pathlib import Path

import pytest

import hand_script

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "release-candidate.yml"

_spec = importlib.util.spec_from_file_location(
    "release_candidate", ROOT / "tools" / "release_candidate.py"
)
rc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rc)


def _fake_wheel(folder: Path, name_version: str, meta_version: str) -> Path:
    wheel = folder / f"hand_script-{name_version}-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as zf:
        zf.writestr(
            f"hand_script-{name_version}.dist-info/METADATA",
            f"Metadata-Version: 2.3\nName: hand-script\nVersion: {meta_version}\n",
        )
    return wheel


def test_source_version_is_the_package_version() -> None:
    assert rc.source_version() == hand_script.__version__
    assert rc.project_name() == "hand-script"


def test_wheel_version_check(tmp_path: Path) -> None:
    v = hand_script.__version__
    rc.check_wheel_version(_fake_wheel(tmp_path, v, v), v)
    with pytest.raises(rc.CandidateError, match="differs"):
        rc.check_wheel_version(_fake_wheel(tmp_path, v, "9.9.9"), v)
    with pytest.raises(rc.CandidateError, match="differs"):
        rc.check_wheel_version(_fake_wheel(tmp_path, "9.9.9", v), v)


def test_sums_round_trip_and_catch_changes(tmp_path: Path) -> None:
    (tmp_path / "site" / "sub").mkdir(parents=True)
    (tmp_path / "a.whl").write_bytes(b"wheel")
    (tmp_path / "a.tar.gz").write_bytes(b"sdist")
    (tmp_path / "hand-script-site.zip").write_bytes(b"site zip")
    (tmp_path / "site" / "index.html").write_text("<p>i</p>", encoding="utf-8")
    (tmp_path / "site" / "sub" / "x.html").write_text("<p>x</p>", encoding="utf-8")
    sums = rc.write_sums(tmp_path)
    lines = sums.read_text(encoding="utf-8").splitlines()
    assert [line.split("  ")[1] for line in lines] == [
        "a.tar.gz",
        "a.whl",
        "hand-script-site.zip",
        "site/index.html",
        "site/sub/x.html",
    ]
    assert rc.verify_sums(tmp_path) == 5
    if shutil.which("sha256sum"):
        subprocess.run(
            ["sha256sum", "--check", "--strict", "--quiet", rc.SUMS], cwd=tmp_path, check=True
        )

    (tmp_path / "site" / "index.html").write_text("<p>changed</p>", encoding="utf-8")
    with pytest.raises(rc.CandidateError, match="differs"):
        rc.verify_sums(tmp_path)
    rc.write_sums(tmp_path)
    (tmp_path / "extra.txt").write_text("x", encoding="utf-8")
    with pytest.raises(rc.CandidateError, match=r"omits extra\.txt"):
        rc.verify_sums(tmp_path)


def _repo_with_commit(path: Path, when: str) -> None:
    env = {
        **os.environ,
        "GIT_AUTHOR_DATE": when,
        "GIT_COMMITTER_DATE": when,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.invalid",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.invalid",
    }
    for cmd in (["git", "init", "-q"], ["git", "commit", "-q", "--allow-empty", "-m", "c"]):
        subprocess.run(cmd, cwd=path, env=env, check=True, capture_output=True)


def test_commit_date_is_the_committer_date(tmp_path: Path) -> None:
    _repo_with_commit(tmp_path, "2026-03-04T23:30:00+00:00")
    assert rc.commit_date(tmp_path) == date(2026, 3, 4)
    with pytest.raises(rc.CandidateError):
        rc.commit_date(tmp_path, "no-such-rev")


def test_build_refuses_a_non_empty_folder(tmp_path: Path) -> None:
    (tmp_path / "stale.whl").write_bytes(b"old")
    with pytest.raises(rc.CandidateError, match="not empty"):
        rc.build(tmp_path)


def test_build_dates_the_site_from_the_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    given: list[tuple[date, bool]] = []

    def fake_site(out: Path, day: date, *, bundle_fonts: bool = False) -> None:
        given.append((day, bundle_fonts))
        out.mkdir()
        (out / "index.html").write_text(f"<p>{day}</p>", encoding="utf-8")
        if bundle_fonts:
            (out / "fonts").mkdir()
            (out / "fonts" / "OFL.txt").write_text("font licence", encoding="utf-8")

    monkeypatch.setattr(rc, "build_site", fake_site)
    out = tmp_path / "candidate"
    made = rc.build(out)
    assert given == [(rc.commit_date(), False), (rc.commit_date(), True)]
    assert made["version"] == hand_script.__version__
    assert made["wheel"] == f"hand_script-{hand_script.__version__}-py3-none-any.whl"
    assert made["sdist"] == f"hand_script-{hand_script.__version__}.tar.gz"
    assert made["site_zip"] == "hand-script-site.zip"
    assert made["files"] == 4
    assert {p.name for p in out.iterdir()} == {
        rc.SUMS,
        "hand-script-site.zip",
        made["sdist"],
        made["wheel"],
        "site",
    }
    assert rc.verify_sums(out) == 4
    with zipfile.ZipFile(out / "hand-script-site.zip") as archive:
        assert "fonts/OFL.txt" in archive.namelist()


def test_two_candidate_builds_have_identical_archives_and_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_site(out: Path, day: date, *, bundle_fonts: bool = False) -> None:
        out.mkdir()
        (out / "index.html").write_text(f"<p>{day}</p>\n", encoding="utf-8")
        if bundle_fonts:
            (out / "fonts").mkdir()
            (out / "fonts" / "face.ttf").write_bytes(b"font")

    monkeypatch.setattr(rc, "build_site", fake_site)
    first = tmp_path / "first"
    second = tmp_path / "second"
    rc.build(first, date(2026, 12, 1))
    rc.build(second, date(2026, 12, 1))
    release_files = {
        f"hand_script-{hand_script.__version__}-py3-none-any.whl",
        f"hand_script-{hand_script.__version__}.tar.gz",
        "hand-script-site.zip",
        rc.SUMS,
    }
    for name in release_files:
        assert (first / name).read_bytes() == (second / name).read_bytes(), name


def test_build_can_request_the_verified_font_site(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bundled: list[bool] = []

    def fake_site(out: Path, day: date, *, bundle_fonts: bool = False) -> None:
        bundled.append(bundle_fonts)
        out.mkdir()
        (out / "index.html").write_text(f"<p>{day}</p>", encoding="utf-8")

    monkeypatch.setattr(rc, "build_site", fake_site)
    rc.build(tmp_path / "candidate", bundle_fonts=True)
    assert bundled == [True, True]


def test_main_reports_failures_without_a_traceback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert rc.main(["--out", str(tmp_path), "--date", "not-a-date"]) == 1
    assert "release-candidate:" in capsys.readouterr().err


def test_workflow_builds_on_main_and_publishes_nothing() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "  push:\n    branches: [main]\n  workflow_dispatch:\n" in text
    assert "permissions:\n  contents: read\n" in text
    assert "python tools/release_candidate.py --out candidate" in text
    assert "hand-script fonts --fetch" in text
    assert "python tools/checksums.py verify candidate" in text and "sha256sum" not in text
    assert "actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02 # v4.6.2" in text
    assert "path: candidate/" in text
    for word in ("secrets.", "release create", "git tag", "twine", "pypi", "softprops"):
        assert word not in text.lower(), word
