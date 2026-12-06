"""tools/checksums.py: the stdlib writer and verifier of the SHA256SUMS format."""

from __future__ import annotations

import hashlib
import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "checksums.py"
_spec = importlib.util.spec_from_file_location("checksums", TOOL)
cs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cs)


def _sums(folder: Path) -> list[str]:
    return (folder / "SHA256SUMS").read_bytes().decode("utf-8").split("\n")[:-1]


def test_write_is_sorted_posix_lf_and_matches_sha256sum_format(tmp_path: Path) -> None:
    (tmp_path / "b" / "c").mkdir(parents=True)
    (tmp_path / "b" / "c" / "z.txt").write_bytes(b"z")
    (tmp_path / "a.txt").write_bytes(b"a")
    cs.write_manifest(tmp_path)
    raw = (tmp_path / "SHA256SUMS").read_bytes()
    assert b"\r" not in raw
    assert (
        raw
        == (
            f"{hashlib.sha256(b'a').hexdigest()}  a.txt\n"
            f"{hashlib.sha256(b'z').hexdigest()}  b/c/z.txt\n"
        ).encode()
    )
    assert cs.verify_manifest(tmp_path) == 2
    if shutil.which("sha256sum"):
        subprocess.run(
            ["sha256sum", "--check", "--strict", "--quiet", "SHA256SUMS"], cwd=tmp_path, check=True
        )


def test_rewriting_is_deterministic_and_ignores_the_old_list(tmp_path: Path) -> None:
    (tmp_path / "x").write_bytes(b"1")
    first = cs.write_manifest(tmp_path).read_bytes()
    assert cs.write_manifest(tmp_path).read_bytes() == first


def test_spaces_and_unicode_names(tmp_path: Path) -> None:
    for name in ("with space.txt", "naïve – 日本.txt", "two  spaces.txt"):
        (tmp_path / name).write_bytes(name.encode())
    cs.write_manifest(tmp_path)
    assert cs.verify_manifest(tmp_path) == 3
    assert sorted(line.split("  ", 1)[1] for line in _sums(tmp_path)) == sorted(
        ["with space.txt", "naïve – 日本.txt", "two  spaces.txt"]
    )


def test_binary_mode_hashing_does_not_translate_newlines(tmp_path: Path) -> None:
    data = b"a\r\nb\nc\r\x00\xff" * 200_000  # also crosses the read block size
    (tmp_path / "bin").write_bytes(data)
    cs.write_manifest(tmp_path)
    assert _sums(tmp_path) == [f"{hashlib.sha256(data).hexdigest()}  bin"]


def test_named_files_only(tmp_path: Path) -> None:
    (tmp_path / "keep").write_bytes(b"k")
    (tmp_path / "other").write_bytes(b"o")
    cs.write_manifest(tmp_path, ["keep"])
    assert [line.split("  ")[1] for line in _sums(tmp_path)] == ["keep"]
    count, problems = cs.check_manifest(tmp_path)
    assert count == 1 and problems == ["SHA256SUMS omits other"]


def test_write_refuses_missing_traversal_duplicate_and_list_itself(tmp_path: Path) -> None:
    (tmp_path / "f").write_bytes(b"f")
    for files, text in (
        (["gone"], "gone: is not a regular file"),
        (["../f"], "climbs out"),
        (["/etc/passwd"], "is absolute"),
        (["f", "f"], "is listed twice"),
        (["SHA256SUMS"], "the list itself"),
        (["a\\b"], "backslash"),
        (["D:outside.txt"], "colon"),
        (["a\nb"], "control character"),
    ):
        with pytest.raises(cs.ChecksumError, match=text):
            cs.write_manifest(tmp_path, files)
    assert not (tmp_path / "SHA256SUMS").exists()


def _good(folder: Path) -> Path:
    (folder / "d").mkdir()
    (folder / "d" / "f.txt").write_bytes(b"one")
    (folder / "g.txt").write_bytes(b"two")
    cs.write_manifest(folder)
    return folder / "SHA256SUMS"


def test_verify_reports_each_problem_per_file(tmp_path: Path) -> None:
    _good(tmp_path)
    (tmp_path / "d" / "f.txt").write_bytes(b"changed")
    (tmp_path / "g.txt").unlink()
    (tmp_path / "extra.txt").write_bytes(b"x")
    count, problems = cs.check_manifest(tmp_path)
    assert count == 2
    assert sorted(problems) == sorted(
        [
            "SHA256SUMS omits extra.txt",
            "SHA256SUMS lists g.txt, which is missing",
            "d/f.txt: checksum differs from SHA256SUMS",
        ]
    )
    with pytest.raises(cs.ChecksumError) as err:
        cs.verify_manifest(tmp_path)
    assert len(err.value.problems) == 3


def test_malformed_lines(tmp_path: Path) -> None:
    sums = _good(tmp_path)
    good = sums.read_bytes().decode()
    for bad in (
        "nothex  g.txt\n",
        f"{'a' * 64} g.txt\n",  # one space
        f"{'a' * 64}  \n",  # no path
        f"{'A' * 64}  g.txt\n",  # upper case
        f"{'a' * 63}  g.txt\n",
        "\n",
    ):
        sums.write_bytes((good + bad).encode())
        assert any("malformed line" in p for p in cs.check_manifest(tmp_path)[1]), bad
    sums.write_bytes(good.rstrip("\n").encode())
    assert any("end with a newline" in p for p in cs.check_manifest(tmp_path)[1])
    sums.write_bytes(good.replace("\n", "\r\n").encode())
    assert any("control character" in p for p in cs.check_manifest(tmp_path)[1])
    sums.write_bytes(b"\xff\xfe")
    assert cs.check_manifest(tmp_path)[1] == ["SHA256SUMS: not valid UTF-8"]


def test_duplicate_paths_are_rejected(tmp_path: Path) -> None:
    sums = _good(tmp_path)
    line = sums.read_bytes().decode().splitlines()[0]
    sums.write_bytes((sums.read_bytes().decode() + line + "\n").encode())
    assert any("is listed twice" in p for p in cs.check_manifest(tmp_path)[1])


def test_manifest_path_traversal_is_refused_and_never_opened(tmp_path: Path) -> None:
    outside = tmp_path / "outside.txt"
    outside.write_bytes(b"secret")
    root = tmp_path / "root"
    root.mkdir()
    (root / "ok").write_bytes(b"ok")
    digest = hashlib.sha256(b"secret").hexdigest()
    for name in (
        "../outside.txt",
        "/etc/passwd",
        "C:/x",
        "a/../../outside.txt",
        "./ok",
        "a//b",
        "d\\..\\outside.txt",
    ):
        (root / "SHA256SUMS").write_bytes(f"{digest}  {name}\n".encode())
        problems = cs.check_manifest(root)[1]
        assert any(f"unsafe path {name!r}" in p for p in problems), name
    (root / "SHA256SUMS").write_bytes(f"{digest}  SHA256SUMS\n".encode())
    assert any("the list itself" in p for p in cs.check_manifest(root)[1])


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="no symlinks")
def test_symlinks_are_never_followed(tmp_path: Path) -> None:
    outside = tmp_path / "outside.txt"
    outside.write_bytes(b"secret")
    root = tmp_path / "root"
    (root / "real").mkdir(parents=True)
    (root / "real" / "f").write_bytes(b"f")
    try:
        (root / "link").symlink_to(outside)
        (root / "linkdir").symlink_to(root / "real", target_is_directory=True)
    except OSError:
        pytest.skip("cannot create symlinks here")
    with pytest.raises(cs.ChecksumError, match="symbolic link"):
        cs.write_manifest(root)
    (root / "link").unlink()
    (root / "linkdir").unlink()
    cs.write_manifest(root)
    digest = hashlib.sha256(b"secret").hexdigest()
    (root / "link").symlink_to(outside)
    (root / "SHA256SUMS").write_bytes(
        (root / "SHA256SUMS").read_bytes() + f"{digest}  link\n".encode()
    )
    assert any(
        "link: is or passes through a symbolic link" in p for p in cs.check_manifest(root)[1]
    )


def test_missing_manifest_and_not_a_folder(tmp_path: Path, capsys) -> None:
    assert cs.check_manifest(tmp_path)[1][0].startswith("SHA256SUMS: cannot read")
    assert cs.main(["verify", str(tmp_path)]) == 1
    assert cs.main(["verify", str(tmp_path / "nope")]) == 1
    assert "not a folder" in capsys.readouterr().err


def test_command_line_round_trip_and_nonzero_exit(tmp_path: Path) -> None:
    (tmp_path / "a b.txt").write_bytes(b"x")

    def run(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(TOOL), *args], capture_output=True, text=True, cwd=ROOT
        )

    assert run("write", str(tmp_path)).returncode == 0
    ok = run("verify", str(tmp_path))
    assert ok.returncode == 0 and "1 files OK" in ok.stdout
    (tmp_path / "a b.txt").write_bytes(b"y")
    bad = run("verify", str(tmp_path))
    assert bad.returncode == 1 and "a b.txt: checksum differs" in bad.stderr
    assert run("write", str(tmp_path), "../x").returncode == 1


def test_release_candidate_and_checker_use_this_implementation() -> None:
    spec = importlib.util.spec_from_file_location(
        "release_candidate", ROOT / "tools" / "release_candidate.py"
    )
    rc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rc)
    assert rc.checksums.SUMS == rc.SUMS == cs.SUMS
    assert rc.checksums.write_manifest.__code__.co_code == cs.write_manifest.__code__.co_code


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="no symlinks")
def test_a_symlinked_manifest_is_never_written_or_read_through(tmp_path: Path) -> None:
    target = tmp_path / "target.txt"
    target.write_bytes(b"keep me")
    root = tmp_path / "root"
    root.mkdir()
    (root / "artifact").write_bytes(b"a")
    try:
        (root / "SHA256SUMS").symlink_to(target)
    except OSError:
        pytest.skip("cannot create symlinks here")
    for files in (["artifact"], None):
        with pytest.raises(cs.ChecksumError, match="symbolic link"):
            cs.write_manifest(root, files)
    assert target.read_bytes() == b"keep me"
    assert cs.check_manifest(root)[1] == ["SHA256SUMS: is a symbolic link"]
