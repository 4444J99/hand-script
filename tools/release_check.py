"""Say what is ready for the release and what only the owner can do.

Run from a checkout with the project installed (``pip install -e ".[dev]"``)::

    .venv/bin/python tools/release_check.py
    .venv/bin/python tools/release_check.py --candidate candidate [--date YYYY-MM-DD]

Every check an agent can satisfy is run: the version in the built wheel, the
``[Unreleased]`` section of ``CHANGELOG.md``, the README "Releasing" section, the wheel
and source distribution (built into a temporary folder and compared with the allowlist
that ``tests/test_packaging.py`` also uses), and the generated block of
``docs/COVERAGE.md``. The exit status is 0 only when none of them fails. The steps
that only the owner takes are always printed afterwards. The tool is stdlib-only, writes
nothing into the checkout, and publishes, tags and uploads nothing.

With ``--candidate DIR`` the tool instead validates the folder of files meant for the
release (see ``tools/release_candidate.py``) and nothing else: it reads, never extracts
or changes anything, and exits 0 only for a complete candidate built from the current
version. The default mode is unchanged.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import importlib.util
import re
import sys
import tarfile
import tempfile
import tomllib
import zipfile
import zlib
from email.parser import HeaderParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECTION_ORDER = ("Added", "Changed", "Fixed", "Removed")
PR_CITATION = re.compile(r"\(#\d+(?:[,;]? ?#\d+)*\)")


def _load_candidate():
    """``tools/release_candidate.py``, which holds the build and allowlist helpers."""
    spec = importlib.util.spec_from_file_location(
        "release_candidate", Path(__file__).with_name("release_candidate.py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def owner_steps(version: str, licence_pending: bool) -> list[str]:
    """The steps no agent takes, worded as README "Releasing" step 5 words them."""
    steps = []
    if licence_pending:
        steps.append("choose a licence")
    steps += [
        "date the version's section in `CHANGELOG.md`",
        f"tag the release commit (`v{version}`)",
        "publish both artifacts",
    ]
    return steps


def licence_pending(pyproject: Path) -> bool:
    """True while ``pyproject.toml`` still says the licence is the owner's decision."""
    project = tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]
    licence = project.get("license", "")
    text = licence.get("text", "") if isinstance(licence, dict) else str(licence)
    return "pending" in text.lower()


def check_changelog(path: Path) -> list[str]:
    """Problems in the ``[Unreleased]`` section, each naming the file and line."""
    lines = path.read_text(encoding="utf-8").splitlines()
    name = path.name
    start = next((i for i, ln in enumerate(lines) if ln.strip() == "## [Unreleased]"), None)
    if start is None:
        return [f"{name}: no `## [Unreleased]` section"]
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))

    problems: list[str] = []
    seen: list[str] = []
    heading = None
    items: list[tuple[int, str, list[str]]] = []  # (line number, subsection, text lines)
    for i in range(start + 1, end):
        line = lines[i]
        number = i + 1
        if line.startswith("### "):
            heading = line[4:].strip()
            if heading not in SECTION_ORDER:
                problems.append(
                    f"{name}:{number}: unknown section `{heading}` (use {', '.join(SECTION_ORDER)})"
                )
            elif heading in seen:
                problems.append(f"{name}:{number}: section `{heading}` appears twice")
            else:
                known = [s for s in seen if s in SECTION_ORDER]
                if known and SECTION_ORDER.index(heading) < SECTION_ORDER.index(known[-1]):
                    problems.append(
                        f"{name}:{number}: section `{heading}` is after `{known[-1]}`; "
                        f"the order is {' / '.join(SECTION_ORDER)}"
                    )
            seen.append(heading)
        elif line.startswith("- "):
            if heading is None:
                problems.append(f"{name}:{number}: item outside a `###` section")
            items.append((number, heading or "", [line[2:]]))
        elif line.strip() and items and line.startswith(" "):
            items[-1][2].append(line.strip())
        elif line.strip() and not line.startswith("<!--"):
            problems.append(f"{name}:{number}: text that is neither a section nor an item")
    for number, _section, text in items:
        body = " ".join(part.strip() for part in text).strip()
        if not body:
            problems.append(f"{name}:{number}: empty item")
        elif not PR_CITATION.search(body):
            problems.append(f"{name}:{number}: item cites no pull request as `(#N)`")
    return problems


def check_readme(path: Path, version: str) -> list[str]:
    """README "Releasing" must list the steps this tool prints and name this tool."""
    text = path.read_text(encoding="utf-8")
    match = re.search(r"^## Releasing\n(.*?)(?=^## )", text, re.S | re.M)
    if not match:
        return [f"{path.name}: no `## Releasing` section"]
    section = " ".join(match.group(1).split())
    problems = [
        f"{path.name}: Releasing does not list the owner step `{step}`"
        for step in owner_steps(version, True)
        if step not in section
    ]
    if "tools/release_check.py" not in section:
        problems.append(f"{path.name}: Releasing does not mention `tools/release_check.py`")
    return problems


def check_coverage(path: Path) -> list[str]:
    """The generated block of ``docs/COVERAGE.md`` equals ``coverage.render_block()``."""
    from hand_script import coverage

    text = path.read_text(encoding="utf-8")
    if coverage.START not in text or coverage.END not in text:
        return [f"{path.name}: coverage block markers are missing"]
    block = text[text.index(coverage.START) : text.index(coverage.END) + len(coverage.END)]
    if block != coverage.render_block():
        return [f"{path.name}: the coverage block is out of date; regenerate it (see the file)"]
    return []


def check_artifacts(root: Path, version: str) -> list[str]:
    """Build the wheel and sdist, then check their versions and contents."""
    rc = _load_candidate()
    problems: list[str] = []
    try:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            wheel = rc.build_wheel(out, root)
            rc.check_wheel_version(wheel, version)
            problems += rc.wheel_problems(wheel, root)
            sdist = rc.build_sdist(out, root)
            problems += rc.sdist_problems(sdist, version, root)
    except (rc.CandidateError, OSError, ValueError) as e:
        problems.append(f"artifacts: {e}")
    return problems


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _tree_problems(folder: Path) -> list[str]:
    """Symlinks anywhere in ``folder``, and (for the caller) nothing else."""
    return [
        f"{p.relative_to(folder).as_posix()}: is a symlink"
        for p in sorted(folder.rglob("*"))
        if p.is_symlink()
    ]


def _sums_problems(folder: Path, rc) -> list[str]:
    """``SHA256SUMS`` must list every file of the folder, once, with the right digest."""
    sums = folder / rc.SUMS
    problems: list[str] = []
    listed: dict[str, str] = {}
    for number, line in enumerate(sums.read_text(encoding="utf-8").splitlines(), 1):
        digest, sep, name = line.partition("  ")
        if not sep or not re.fullmatch(r"[0-9a-f]{64}", digest):
            problems.append(f"{rc.SUMS}:{number}: malformed line")
        elif rc.unsafe_member_name(name):
            problems.append(f"{rc.SUMS}:{number}: unsafe path {name!r}")
        elif name in listed:
            problems.append(f"{rc.SUMS}:{number}: {name} is listed twice")
        else:
            listed[name] = digest
    present = {
        p.relative_to(folder).as_posix()
        for p in folder.rglob("*")
        if p.is_file() and not p.is_symlink() and p != sums
    }
    problems += [f"{rc.SUMS} omits {n}" for n in sorted(present - set(listed))]
    problems += [
        f"{rc.SUMS} lists {n}, which is not in the candidate" for n in sorted(set(listed) - present)
    ]
    for name in sorted(set(listed) & present):
        if _digest((folder / name).read_bytes()) != listed[name]:
            problems.append(f"{name}: checksum differs from {rc.SUMS}")
    return problems


def _member_problems(label: str, infos: list, rc) -> list[str]:
    """Traversal, duplicate and link members of an archive's member list."""
    problems: list[str] = []
    seen: set[str] = set()
    for member in infos:
        if isinstance(member, tarfile.TarInfo):
            name, link = member.name, member.issym() or member.islnk()
            special = member.isdev()
        else:
            name = member.filename
            mode = (member.external_attr >> 16) & 0o170000
            link, special = mode == 0o120000, False
        if rc.unsafe_member_name(name):
            problems.append(f"{label}: unsafe member path {name!r}")
        if name in seen:
            problems.append(f"{label}: duplicate member {name}")
        seen.add(name)
        if link:
            problems.append(f"{label}: member {name} is a link")
        if special:
            problems.append(f"{label}: member {name} is a device or fifo")
    return problems


def _metadata(text: str) -> tuple[str | None, str | None]:
    meta = HeaderParser().parsestr(text)
    return meta.get("Name"), meta.get("Version")


def _dates(names: list[str], rc) -> set[str]:
    return {m.group(1) for n in names if (m := rc.DAILY_PAGE.fullmatch(Path(n).name)) is not None}


def check_candidate(folder: Path, version: str, expected_date: str | None = None) -> list[str]:
    """Problems in a release-candidate folder; empty when it is complete and current.

    Read-only: archives are inspected in memory, never extracted, and nothing in the
    folder is touched. Each problem names the file, member or checksum that is wrong.
    """
    rc = _load_candidate()
    if not folder.is_dir():
        return [f"{folder}: not a candidate folder"]
    names = rc.candidate_names(version)
    wheel, sdist, zip_name = names["wheel"], names["sdist"], names["site_zip"]
    problems = _tree_problems(folder)

    wanted = set(names.values())
    present = {p.name for p in folder.iterdir()}
    problems += [f"missing top-level entry: {n}" for n in sorted(wanted - present)]
    problems += [f"unexpected top-level entry: {n}" for n in sorted(present - wanted)]
    if names["sums"] in present:
        try:
            problems += _sums_problems(folder, rc)
        except (OSError, UnicodeDecodeError) as e:
            problems.append(f"{names['sums']}: unreadable ({e})")

    wheel_meta = sdist_meta = (None, None)
    if wheel in present:
        try:
            with zipfile.ZipFile(folder / wheel) as zf:
                bad = zf.testzip()
                if bad:
                    problems.append(f"{wheel}: corrupt member {bad}")
                problems += _member_problems(wheel, zf.infolist(), rc)
                metas = [n for n in zf.namelist() if n.endswith(".dist-info/METADATA")]
                if len(metas) == 1:
                    wheel_meta = _metadata(zf.read(metas[0]).decode("utf-8"))
            rc.check_wheel_version(folder / wheel, version)
            problems += [f"{wheel}: {p}" for p in rc.wheel_problems(folder / wheel, ROOT)]
        except (zipfile.BadZipFile, rc.CandidateError, OSError, UnicodeDecodeError) as e:
            problems.append(f"{wheel}: {e}")
    if sdist in present:
        try:
            with gzip.open(folder / sdist) as stream:
                while stream.read(1 << 20):  # to the trailer, so a cut or damaged file fails
                    pass
            with tarfile.open(folder / sdist, "r:gz") as archive:
                members = archive.getmembers()
                problems += _member_problems(sdist, members, rc)
                info = next(
                    (m for m in members if m.name == f"hand_script-{version}/PKG-INFO"), None
                )
                handle = archive.extractfile(info) if info and info.isfile() else None
                if handle:
                    sdist_meta = _metadata(handle.read().decode("utf-8"))
            problems += [f"{sdist}: {p}" for p in rc.sdist_problems(folder / sdist, version, ROOT)]
        except (tarfile.TarError, OSError, EOFError, zlib.error, UnicodeDecodeError) as e:
            problems.append(f"{sdist}: {e}")
    for label, meta in ((wheel, wheel_meta), (sdist, sdist_meta)):
        if label in present and not all(meta):
            problems.append(f"{label}: metadata lacks a Name or Version field")
    if all(wheel_meta) and all(sdist_meta) and wheel_meta != sdist_meta:
        problems.append(
            f"{wheel} and {sdist} disagree: wheel {wheel_meta}, source distribution {sdist_meta}"
        )
    for label, meta in ((wheel, wheel_meta), (sdist, sdist_meta)):
        if meta[1] is not None and meta[1] != version:
            problems.append(f"{label}: metadata Version {meta[1]} is not {version}")

    zip_dates: set[str] = set()
    if zip_name in present:
        from hand_script.site import SiteArchiveError, verify_zip

        try:
            members = verify_zip(folder / zip_name)
            with zipfile.ZipFile(folder / zip_name) as zf:
                problems += _member_problems(zip_name, zf.infolist(), rc)
            problems += [
                f"{zip_name}: missing {required}"
                for required in ("index.html", "fonts/OFL.txt")
                if required not in members
            ]
            zip_dates = _dates(members, rc)
        except (SiteArchiveError, zipfile.BadZipFile, OSError) as e:
            problems.append(f"{zip_name}: {e}")

    site_dates: set[str] = set()
    site = folder / rc.SITE
    if rc.SITE in present and not site.is_dir():
        problems.append(f"{rc.SITE}: is not a directory")
    if site.is_dir() and not site.is_symlink():
        files = [p.relative_to(site).as_posix() for p in site.rglob("*") if p.is_file()]
        if "index.html" not in files:
            problems.append(f"{rc.SITE}/: missing index.html")
        if (site / "fonts").exists() and "fonts/OFL.txt" not in files:
            problems.append(f"{rc.SITE}/: has fonts but no fonts/OFL.txt")
        site_dates = _dates(files, rc)

    for label, found in ((zip_name, zip_dates), (f"{rc.SITE}/", site_dates)):
        if not found:
            if label == zip_name and zip_name not in present:
                continue
            if label != zip_name and not site.is_dir():
                continue
            problems.append(f"{label}: no dated daily pages")
    built = {min(d) for d in (zip_dates, site_dates) if d}
    if len(built) > 1:
        problems.append(
            f"stale generated dates: {zip_name} is dated {min(zip_dates)}, "
            f"{rc.SITE}/ is dated {min(site_dates)}"
        )
    if expected_date and built and built != {expected_date}:
        problems.append(
            f"stale generated date: the site is dated {', '.join(sorted(built))}, "
            f"expected {expected_date}"
        )
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--changelog", type=Path, help="CHANGELOG file to check (default: the repo's)")
    ap.add_argument(
        "--skip-artifacts",
        action="store_true",
        help="do not build the wheel and sdist; the result is then never 'ready'",
    )
    ap.add_argument(
        "--candidate",
        type=Path,
        help="validate this release-candidate folder (read-only) instead of the source tree",
    )
    ap.add_argument(
        "--date",
        help="with --candidate: the date the site must carry (`git log -1 --format=%%cs`)",
    )
    args = ap.parse_args(argv)

    rc = _load_candidate()
    import hand_script

    version = hand_script.__version__
    if args.candidate is not None:
        if rc.source_version() != version:
            print(
                f"FAIL  version\n      installed hand_script is {version}, "
                f"source says {rc.source_version()}"
            )
            return 1
        problems = check_candidate(args.candidate, version, args.date)
        for problem in problems:
            print(f"FAIL  candidate: {problem}")
        if not problems:
            print(f"ok    candidate {args.candidate} is complete for {version}")
        return 1 if problems else 0
    if args.date:
        ap.error("--date needs --candidate")
    pending = licence_pending(ROOT / "pyproject.toml")
    results: list[tuple[str, list[str]]] = [
        ("version", []),
        ("changelog", check_changelog(args.changelog or ROOT / "CHANGELOG.md")),
        ("readme", check_readme(ROOT / "README.md", version)),
        ("coverage", check_coverage(ROOT / "docs" / "COVERAGE.md")),
    ]
    if rc.source_version() != version:
        results[0] = (
            "version",
            [f"installed hand_script is {version}, the source says {rc.source_version()}"],
        )
    skipped = args.skip_artifacts
    if not skipped:
        results.append(("artifacts", check_artifacts(ROOT, version)))

    failed = False
    for name, problems in results:
        if problems:
            failed = True
            print(f"FAIL  {name}")
            for problem in problems:
                print(f"      {problem}")
        else:
            print(f"ok    {name}")
    if skipped:
        failed = True
        print("SKIP  artifacts (--skip-artifacts): not checked, so not ready")

    print()
    print(f"Agent work for {version}: {'NOT done' if failed else 'done'}")
    print("Owner steps remaining (no agent takes these):")
    for n, step in enumerate(owner_steps(version, pending), 1):
        print(f"  {n}. {step}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
