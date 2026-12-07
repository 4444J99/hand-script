"""One immutable-reference policy for every workflow in ``.github/workflows``.

Policy (workflows are read as text; the project has no YAML parser):

* every ``uses:`` is ``owner/repo@<40 hex commit SHA>`` followed by a ``# vX.Y.Z``
  comment naming the upstream release;
* every ``pip install`` requirement is pinned with ``==`` (no ranges, wildcards or
  lower bounds), and installing the project itself requires the workflow to export
  ``PIP_CONSTRAINT`` and ``PIP_BUILD_CONSTRAINT`` (pip >= 26.2 applies the latter to
  isolated builds) at workflow level, pointing at ``.github/constraints.txt``, so build
  backends and
  transitive dependencies are fixed too;
* ``.github/constraints.txt`` holds only exact ``name==version`` lines.

Updating a pin
--------------
1. Pick the new upstream release tag on the official repository and resolve it to its
   full commit SHA (``git ls-remote --tags https://github.com/OWNER/REPO 'vX.Y.Z*'``;
   for an annotated tag use the peeled ``^{}`` commit).
2. Replace the SHA and the version comment together in every workflow that uses it.
3. For Python packages, install the new versions in a fresh venv, run the gate, and copy
   ``pip freeze`` versions into ``.github/constraints.txt``; the versions must install on
   Python 3.11, 3.12 and 3.13.
4. Run ``pytest tests/test_workflow_pins.py``; add a CHANGELOG entry.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
CONSTRAINTS = ROOT / ".github" / "constraints.txt"

USES = re.compile(r"^\s*(?:-\s*)?uses:\s*(\S+)(.*)$")
SHA_REF = re.compile(r"^[\w.-]+/[\w.-]+(?:/[\w./-]+)?@[0-9a-f]{40}$")
VERSION_COMMENT = re.compile(r"^\s*#\s*v\d+(\.\d+)*\s*$")
EXACT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*(\[[A-Za-z0-9,_-]+\])?==\d[A-Za-z0-9.+!_-]*$")
# The constraint exports must sit in the workflow-level ``env:`` block so they apply to
# every install step. PIP_BUILD_CONSTRAINT is what pip >= 26.2 reads for isolated builds.
TOP_ENV = re.compile(r"^env:\n((?:[ ]{2}.*\n)+)", re.M)
EXPORT = r"^[ ]{2}%s:\s*.*\.github/constraints\.txt\s*$"


def workflow_env(text: str) -> str:
    m = TOP_ENV.search(text)
    return m.group(1) if m else ""


def action_problems(text: str) -> list[str]:
    problems = []
    for line in text.splitlines():
        m = USES.match(line)
        if not m:
            continue
        ref, rest = m.groups()
        if ref.startswith("./"):
            continue
        if not SHA_REF.match(ref):
            problems.append(f"not pinned by a full commit SHA: {ref}")
        elif not VERSION_COMMENT.match(rest):
            problems.append(f"no upstream version comment: {ref}")
    return problems


def install_problems(text: str) -> list[str]:
    problems = []
    installs_project = False
    for line in text.splitlines():
        for segment in re.split(r"&&|;|\|\|", line):
            tokens = segment.split()
            if "pip" not in tokens:
                continue
            rest = tokens[tokens.index("pip") + 1 :]
            if "install" not in rest:
                continue
            if rest[0] != "install":
                problems.append(f"unsupported pip form (options before install): {segment.strip()}")
                continue
            for arg in rest[1:]:
                if arg == "-e":
                    continue
                if arg.startswith("-"):
                    problems.append(f"unexpected pip option {arg}")
                    continue
                req = arg.strip("\"'")
                if req == "." or re.fullmatch(r"\.\[[\w,-]+\]", req):
                    installs_project = True
                elif not EXACT.match(req):
                    problems.append(f"requirement not pinned with ==: {req}")
    if installs_project:
        env = workflow_env(text)
        for name in ("PIP_CONSTRAINT", "PIP_BUILD_CONSTRAINT"):
            if not re.search(EXPORT % name, env, re.M):
                problems.append(f"installs the project without a workflow-level {name}")
    return problems


def constraint_problems(text: str) -> list[str]:
    problems = []
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith("#") and not EXACT.match(line):
            problems.append(f"constraint not exact: {line}")
    return problems


def test_there_are_four_workflows() -> None:
    assert {p.name for p in WORKFLOWS} == {
        "ci.yml",
        "pages.yml",
        "release-candidate.yml",
        "release.yml",
    }


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_workflow_references_are_immutable(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    assert action_problems(text) == []
    assert install_problems(text) == []


def test_every_workflow_uses_at_least_one_pinned_action() -> None:
    for path in WORKFLOWS:
        assert "uses:" in path.read_text(encoding="utf-8"), path.name


def test_constraints_are_exact_and_cover_the_build_backend() -> None:
    text = CONSTRAINTS.read_text(encoding="utf-8")
    assert constraint_problems(text) == []
    names = {ln.split("==")[0].lower() for ln in text.splitlines() if "==" in ln}
    assert {"hatchling", "editables", "pip", "pytest", "ruff", "mypy", "pytest-xdist"} <= names


@pytest.mark.parametrize(
    ("line", "needle"),
    [
        ("      - uses: actions/checkout@v4", "full commit SHA"),
        ("      - uses: actions/checkout@" + "a" * 7 + " # v4.2.2", "full commit SHA"),
        ("      - uses: actions/checkout@" + "g" * 40 + " # v4.2.2", "full commit SHA"),
        ("      - uses: actions/checkout@" + "a" * 40, "version comment"),
        ("      - uses: actions/checkout@main # v4", "full commit SHA"),
    ],
)
def test_action_policy_rejects_floating_refs(line: str, needle: str) -> None:
    assert any(needle in p for p in action_problems(line))


def test_action_policy_accepts_a_pinned_ref() -> None:
    assert action_problems("      - uses: actions/checkout@" + "a" * 40 + " # v4.2.2") == []


ENV = (
    "env:\n"
    "  PIP_CONSTRAINT: ${{ github.workspace }}/.github/constraints.txt\n"
    "  PIP_BUILD_CONSTRAINT: ${{ github.workspace }}/.github/constraints.txt\n"
)


@pytest.mark.parametrize(
    "requirement", ['"hatchling>=1.24"', '"hatchling~=1.27"', '"hatchling==1.*"', "hatchling"]
)
def test_install_policy_rejects_unbounded_requirements(requirement: str) -> None:
    problems = install_problems(f"run: python -m pip install {requirement} .\n{ENV}")
    assert any("not pinned with ==" in p for p in problems)


def test_install_policy_rejects_global_options_before_install() -> None:
    line = "run: python -m pip --disable-pip-version-check install ruff"
    assert any("unsupported pip form" in p for p in install_problems(line))


def test_install_policy_checks_every_command_in_a_chain() -> None:
    line = 'run: python -m pip install "pip==26.2.2" && python -m pip install ruff'
    assert any("ruff" in p for p in install_problems(line))


@pytest.mark.parametrize("missing", ["PIP_CONSTRAINT", "PIP_BUILD_CONSTRAINT"])
def test_install_policy_requires_both_workflow_level_exports(missing: str) -> None:
    install = 'run: python -m pip install -e ".[dev]"\n'
    assert install_problems(install + ENV) == []
    partial = "".join(ln + "\n" for ln in ENV.splitlines() if not ln.lstrip().startswith(missing))
    assert any(missing in p for p in install_problems(install + partial))
    assert any(missing in p for p in install_problems(install))


def test_install_policy_ignores_exports_on_an_unrelated_step() -> None:
    text = (
        "jobs:\n  a:\n    steps:\n      - uses: x\n        env:\n"
        "          PIP_CONSTRAINT: .github/constraints.txt\n"
        "          PIP_BUILD_CONSTRAINT: .github/constraints.txt\n"
        '      - run: python -m pip install -e ".[dev]"\n'
    )
    assert any("workflow-level" in p for p in install_problems(text))


def test_constraint_policy_rejects_lower_bounds_and_wildcards() -> None:
    for bad in ("ruff>=0.6", "ruff==0.*", "ruff", "ruff~=0.6"):
        assert constraint_problems(bad), bad
    assert constraint_problems("# comment\nruff==0.6.1") == []


# The draft-release workflow ---------------------------------------------------------------

RELEASE = ROOT / ".github" / "workflows" / "release.yml"


def release_text() -> str:
    return RELEASE.read_text(encoding="utf-8")


def block(text: str, key: str) -> list[str]:
    """Stripped, non-comment lines under a top-level ``key:`` of a workflow."""
    lines = text.splitlines()
    out = []
    for line in lines[lines.index(f"{key}:") + 1 :]:
        if line and not line.startswith(" "):
            break
        if line.strip() and not line.strip().startswith("#"):
            out.append(line.strip())
    return out


def test_release_runs_only_on_manual_dispatch_with_a_tag_input() -> None:
    text = release_text()
    assert block(text, "on")[0] == "workflow_dispatch:"
    assert [ln for ln in block(text, "on") if ln.endswith(":") and ln != "inputs:"] == [
        "workflow_dispatch:",
        "tag:",
    ]
    for word in ("push", "tags", "release", "pull_request", "schedule", "workflow_run"):
        assert not re.search(rf"^\s*{word}\s*:", text, re.M), word
    assert "required: true" in text


def test_release_write_permission_is_on_the_one_job_only() -> None:
    text = release_text()
    assert block(text, "permissions") == ["contents: read"]
    assert text.count("contents: write") == 1
    jobs = block(text, "jobs")
    assert next(ln for ln in jobs if re.fullmatch(r"[\w-]+:", ln) and ln != "steps:") == "draft:"
    job = text[text.index("\n  draft:") :]
    assert "    permissions:\n      contents: write\n" in job
    assert not re.search(r"id-token|pages: write|packages: write", text)


def test_release_only_drafts_and_never_tags_or_publishes() -> None:
    text = release_text()
    creates = [ln for ln in text.splitlines() if "gh release create" in ln]
    assert len(creates) == 1 and " --draft " in creates[0] and "--target" in creates[0]
    for forbidden in ("--latest", "--prerelease=false", "git tag", "git push", "gh release edit"):
        assert forbidden not in text, forbidden
    assert "if: github.ref == 'refs/heads/main'" in text


def test_release_passes_the_tag_through_the_environment_not_the_script() -> None:
    text = release_text()
    assert "TAG: ${{ inputs.tag }}" in text
    assert text.count("inputs.tag") == 1
    assert 'test "$TAG" = "v${{ steps.build.outputs.version }}"' in text


def test_release_builds_checks_and_describes_with_the_repository_tools() -> None:
    text = release_text()
    order = [
        "python tools/release_candidate.py --out candidate",
        "python tools/checksums.py verify candidate",
        "python tools/release_check.py --candidate candidate --date",
        "python tools/release_notes.py",
        "python tools/checksums.py write release",
        "python tools/checksums.py verify release",
        "gh release create",
    ]
    positions = [text.index(item) for item in order]
    assert positions == sorted(positions)
    assert "sha256sum" not in text
    assert "--notes-file release-notes.md" in text


def test_release_refuses_an_existing_release_or_tag() -> None:
    text = release_text()
    assert 'gh release view "$TAG"' in text
    assert "git ls-remote --exit-code --tags origin" in text
