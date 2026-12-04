"""Say what is ready for the release and what only the owner can do.

Run from a checkout with the project installed (``pip install -e ".[dev]"``)::

    .venv/bin/python tools/release_check.py

Every check an agent can satisfy is run: the version in the built wheel, the
``[Unreleased]`` section of ``CHANGELOG.md``, the README "Releasing" section, the wheel
and source distribution (built into a temporary folder and compared with the allowlist
that ``tests/test_packaging.py`` also uses), and the generated block of
``docs/COVERAGE.md``. The exit status is 0 only when none of them fails. The steps
that only the owner takes are always printed afterwards. The tool is stdlib-only, writes
nothing into the checkout, and publishes, tags and uploads nothing.
"""

from __future__ import annotations

import argparse
import importlib.util
import re
import sys
import tempfile
import tomllib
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


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--changelog", type=Path, help="CHANGELOG file to check (default: the repo's)")
    ap.add_argument(
        "--skip-artifacts",
        action="store_true",
        help="do not build the wheel and sdist; the result is then never 'ready'",
    )
    args = ap.parse_args(argv)

    rc = _load_candidate()
    import hand_script

    version = hand_script.__version__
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
