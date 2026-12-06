"""Build the complete release candidate and its SHA-256 list.

Run from a clean checkout of the commit to package, with ``hatchling`` and the
project itself installed (``python -m pip install "hatchling>=1.24" .``)::

    python tools/release_candidate.py --out candidate

It writes the versioned wheel and source distribution, ``hand-script-site.zip``,
``candidate/site/`` and ``candidate/SHA256SUMS`` (``sha256sum -c`` format, paths
relative to ``candidate``). The site is dated from
the commit's committer date (``git log -1 --format=%cs``), never the wall clock, so
a rerun on the same commit writes the same files. It fails if the wheel's version is
not ``hand_script.__version__``. It publishes, tags and uploads nothing:
``.github/workflows/release-candidate.yml`` uploads the folder as a workflow artifact.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import re
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import zipfile
from datetime import date
from email.parser import HeaderParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INIT = ROOT / "src" / "hand_script" / "__init__.py"
SUMS = "SHA256SUMS"
SITE = "site"


DAILY_PAGE = re.compile(r"daily-(\d{4}-\d{2}-\d{2})\.html")


class CandidateError(Exception):
    """The candidate cannot be built as asked, or failed one of its checks."""


def source_version(init: Path = INIT) -> str:
    """``__version__`` as written in the package source, read without importing it."""
    for node in ast.parse(init.read_text(encoding="utf-8")).body:
        if (
            isinstance(node, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "__version__" for t in node.targets)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            return node.value.value
    raise CandidateError(f"no __version__ string in {init}")


def project_name(root: Path = ROOT) -> str:
    """The distribution name declared by the repository's ``pyproject.toml``."""
    data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    name = data.get("project", {}).get("name")
    if not isinstance(name, str) or not name:
        raise CandidateError("pyproject.toml has no project.name")
    return name


def candidate_names(version: str, root: Path = ROOT) -> dict[str, str]:
    """The file names a complete candidate holds at its top level, by role."""
    name = project_name(root).replace("-", "_")
    return {
        "wheel": f"{name}-{version}-py3-none-any.whl",
        "sdist": f"{name}-{version}.tar.gz",
        "site_zip": f"{project_name(root)}-site.zip",
        "sums": SUMS,
        "site": SITE,
    }


def unsafe_member_name(name: str) -> bool:
    """True for an archive member name that is absolute, climbs out, or is ambiguous."""
    parts = name.replace("\\", "/").split("/")
    return (
        not name
        or name.startswith("/")
        or "\\" in name
        or ".." in parts
        or (len(parts[0]) == 2 and parts[0][1] == ":")
    )


def commit_date(root: Path = ROOT, rev: str = "HEAD") -> date:
    """The committer date (YYYY-MM-DD, committer's zone) of ``rev``."""
    done = subprocess.run(
        ["git", "log", "-1", "--format=%cs", rev],
        cwd=root,
        capture_output=True,
        text=True,
    )
    if done.returncode != 0 or not done.stdout.strip():
        raise CandidateError(f"cannot read the commit date of {rev}: {done.stderr.strip()}")
    return date.fromisoformat(done.stdout.strip())


def wheel_version(wheel: Path) -> str:
    """The ``Version`` field of the wheel's ``.dist-info/METADATA``."""
    with zipfile.ZipFile(wheel) as zf:
        names = [n for n in zf.namelist() if n.endswith(".dist-info/METADATA")]
        if len(names) != 1:
            raise CandidateError(f"{wheel.name}: expected one METADATA, found {names}")
        meta = HeaderParser().parsestr(zf.read(names[0]).decode("utf-8"))
    version = meta.get("Version")
    if not version:
        raise CandidateError(f"{wheel.name}: METADATA has no Version")
    return version


def check_wheel_version(wheel: Path, expected: str) -> None:
    """Fail unless both the wheel's file name and its METADATA carry ``expected``."""
    found = wheel_version(wheel)
    name_version = wheel.name.split("-")[1] if wheel.name.count("-") >= 4 else None
    if found != expected or name_version != expected:
        raise CandidateError(
            f"{wheel.name}: wheel version {found} (file name {name_version}) "
            f"differs from hand_script.__version__ {expected}"
        )


def build_wheel(out: Path, root: Path = ROOT) -> Path:
    """Build the wheel with hatchling's PEP 517 hook in ``root``; return its path."""
    code = "import sys, hatchling.build; print(hatchling.build.build_wheel(sys.argv[1]))"
    done = subprocess.run(
        [sys.executable, "-c", code, str(out.resolve())],
        cwd=root,
        capture_output=True,
        text=True,
    )
    if done.returncode != 0:
        raise CandidateError(f"wheel build failed:\n{done.stderr}")
    return out / done.stdout.strip().splitlines()[-1]


def build_sdist(out: Path, root: Path = ROOT) -> Path:
    """Build the source distribution with hatchling's PEP 517 hook in ``root``."""
    code = "import sys, hatchling.build; print(hatchling.build.build_sdist(sys.argv[1]))"
    done = subprocess.run(
        [sys.executable, "-c", code, str(out.resolve())],
        cwd=root,
        capture_output=True,
        text=True,
    )
    if done.returncode != 0:
        raise CandidateError(f"sdist build failed:\n{done.stderr}")
    return out / done.stdout.strip().splitlines()[-1]


FORBIDDEN_SDIST_PARTS = frozenset(
    {"__pycache__", ".pytest_cache", ".ruff_cache", "fonts", "sheets"}
)
FORBIDDEN_SDIST_SUFFIXES = (".log", ".jsonl", ".pyc")


def expected_sdist_files(root: Path = ROOT) -> set[str]:
    """The sdist's allowlist: the files it must contain, and no others."""
    package = root / "src" / "hand_script"
    return {
        "CHANGELOG.md",
        ".gitignore",
        "README.md",
        "pyproject.toml",
        "PKG-INFO",
        *(p.relative_to(root).as_posix() for p in package.glob("*.py")),
        *(p.relative_to(root).as_posix() for p in (package / "data").rglob("*") if p.is_file()),
    }


def sdist_problems(sdist: Path, version: str, root: Path = ROOT) -> list[str]:
    """What is wrong with ``sdist`` against the allowlist (empty when it is right)."""
    prefix = f"hand_script-{version}/"
    with tarfile.open(sdist, "r:gz") as archive:
        members = archive.getmembers()
    problems = [f"{m.name}: outside {prefix}" for m in members if not m.name.startswith(prefix)]
    files = {m.name.removeprefix(prefix) for m in members if m.isfile()}
    expected = expected_sdist_files(root)
    problems += [f"unexpected in sdist: {n}" for n in sorted(files - expected)]
    problems += [f"missing from sdist: {n}" for n in sorted(expected - files)]
    problems += [
        f"generated or cached file in sdist: {n}"
        for n in sorted(files)
        if FORBIDDEN_SDIST_PARTS & set(Path(n).parts) or n.endswith(FORBIDDEN_SDIST_SUFFIXES)
    ]
    return problems


def wheel_problems(wheel: Path, root: Path = ROOT) -> list[str]:
    """Packaged data files and modules the wheel lacks (empty when it is right)."""
    package = root / "src" / "hand_script"
    with zipfile.ZipFile(wheel) as zf:
        names = set(zf.namelist())
    wanted = [
        p.relative_to(package.parent).as_posix()
        for p in [*(package / "data").rglob("*"), *package.glob("*.py")]
        if p.is_file()
    ]
    return [f"missing from wheel: {n}" for n in sorted(wanted) if n not in names]


def build_site(out: Path, day: date, *, bundle_fonts: bool = False) -> None:
    """Write the offline site with the installed ``hand_script``, dated ``day``."""
    command = [
        sys.executable,
        "-m",
        "hand_script",
        "site",
        "--out",
        str(out),
        "--date",
        day.isoformat(),
    ]
    if bundle_fonts:
        command.append("--fonts")
    done = subprocess.run(
        command,
        capture_output=True,
        text=True,
    )
    if done.returncode != 0:
        raise CandidateError(f"site build failed:\n{done.stdout}{done.stderr}")


def build_site_zip(site_dir: Path, destination: Path) -> Path:
    """Archive every generated site file with the package's deterministic writer."""
    from hand_script.site import SiteArchiveError, verify_zip, write_zip

    files = [path for path in site_dir.rglob("*") if path.is_file()]
    try:
        archive = write_zip(destination, site_dir, files)
        verify_zip(archive)
    except SiteArchiveError as e:
        raise CandidateError(f"site zip build failed: {e}") from e
    return archive


def _digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def write_sums(folder: Path) -> Path:
    """List every file under ``folder`` (except the list itself) with its SHA-256.

    One ``<hex>  <path>`` line per file, POSIX paths relative to ``folder``, sorted,
    so ``cd folder && sha256sum -c SHA256SUMS`` checks them.
    """
    sums = folder / SUMS
    files = sorted(
        p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file() and p != sums
    )
    sums.write_text("".join(f"{_digest(folder / f)}  {f}\n" for f in files), encoding="utf-8")
    return sums


def verify_sums(folder: Path) -> int:
    """Check ``folder/SHA256SUMS`` against the files; return how many it lists.

    Fails if a listed file is missing or differs, or a file is present but unlisted.
    """
    sums = folder / SUMS
    listed: dict[str, str] = {}
    for line in sums.read_text(encoding="utf-8").splitlines():
        digest, sep, name = line.partition("  ")
        if not sep or len(digest) != 64:
            raise CandidateError(f"{SUMS}: malformed line {line!r}")
        listed[name] = digest
    present = {
        p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file() and p != sums
    }
    if present != set(listed):
        raise CandidateError(
            f"{SUMS} does not match the files: unlisted {sorted(present - set(listed))}, "
            f"missing {sorted(set(listed) - present)}"
        )
    bad = [name for name, digest in listed.items() if _digest(folder / name) != digest]
    if bad:
        raise CandidateError(f"{SUMS}: checksum mismatch for {bad}")
    return len(listed)


def build(
    out: Path, day: date | None = None, root: Path = ROOT, *, bundle_fonts: bool = False
) -> dict[str, object]:
    """Build the whole candidate into ``out``, which must be absent or empty."""
    if out.exists() and any(out.iterdir()):
        raise CandidateError(f"{out} is not empty; the candidate is built into a fresh folder")
    out.mkdir(parents=True, exist_ok=True)
    expected = source_version(root / "src" / "hand_script" / "__init__.py")
    import hand_script

    if hand_script.__version__ != expected:
        raise CandidateError(
            f"installed hand_script is {hand_script.__version__}, the source says {expected}; "
            "install this checkout first"
        )
    wheel = build_wheel(out, root)
    check_wheel_version(wheel, expected)
    sdist = build_sdist(out, root)
    problems = sdist_problems(sdist, expected, root)
    if problems:
        raise CandidateError("source distribution failed validation:\n" + "\n".join(problems))
    day = day or commit_date(root)
    build_site(out / SITE, day, bundle_fonts=bundle_fonts)
    with tempfile.TemporaryDirectory() as temporary:
        bundled_site = Path(temporary) / SITE
        build_site(bundled_site, day, bundle_fonts=True)
        site_zip = build_site_zip(bundled_site, out / candidate_names(expected, root)["site_zip"])
    write_sums(out)
    count = verify_sums(out)
    return {
        "version": expected,
        "wheel": wheel.name,
        "sdist": sdist.name,
        "site_zip": site_zip.name,
        "date": day.isoformat(),
        "files": count,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True, help="folder for the candidate (absent or empty)")
    ap.add_argument(
        "--date", help="YYYY-MM-DD for the site (default: the HEAD commit's committer date)"
    )
    ap.add_argument(
        "--fonts",
        action="store_true",
        help="bundle the registered, SHA-256-verified faces with the site",
    )
    args = ap.parse_args(argv)
    try:
        made = build(
            Path(args.out),
            date.fromisoformat(args.date) if args.date else None,
            bundle_fonts=args.fonts,
        )
    except (CandidateError, ValueError) as e:
        print(f"release-candidate: {e}", file=sys.stderr)
        return 1
    for key, value in made.items():
        print(f"{key}={value}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
