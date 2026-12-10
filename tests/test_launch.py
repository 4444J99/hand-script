"""`docs/LAUNCH.md` and `.github/workflows/pages.yml`.

The guide: every command in its fenced blocks is one of a known few programs and is
checked (``hand-script`` commands against the real parser, the release-candidate tool
against its own options, ``tools/checksums.py`` and ``gh`` for their local arguments); the
``site --fonts`` build it describes is run for real, on stand-in faces, into a temporary
folder; the figures between its ``site-facts`` markers equal what the generated site holds.

The workflow is read as text (the project has no runtime dependencies, so no YAML parser):
its only trigger is ``workflow_dispatch``, its permissions are exactly the three Pages
needs, every ``uses:`` is pinned by a full commit SHA, and it builds with the same tool as
the release-candidate workflow.
"""

from __future__ import annotations

import contextlib
import io
import os
import re
import shlex
import tempfile
from datetime import date
from pathlib import Path
from unittest import mock

from hand_script import cli, fonts, site
from test_getting_started import bash_blocks, snapshot
from test_site_fonts import fixture_fonts

ROOT = Path(__file__).resolve().parent.parent
GUIDE = ROOT / "docs" / "LAUNCH.md"
README = ROOT / "README.md"
WORKFLOW = ROOT / ".github" / "workflows" / "pages.yml"
CANDIDATE = ROOT / ".github" / "workflows" / "release-candidate.yml"
START = date(2026, 12, 1)
PREFIX = ".venv/bin/hand-script"
PYTHON = ".venv/bin/python"


def guide_commands() -> list[list[str]]:
    """Every command of the guide's bash blocks as words, redirections cut off."""
    out = []
    for block in bash_blocks(GUIDE.read_text(encoding="utf-8")):
        for line in block.replace("\\\n", " ").splitlines():
            words = shlex.split(line, comments=True)
            if ">" in words:
                words = words[: words.index(">")]
            if words:
                out.append(words)
    return out


def parse(args: list[str]) -> None:
    """Parse ``hand-script`` arguments with the real parser; fail on any error."""
    with contextlib.redirect_stderr(io.StringIO()) as err:
        try:
            cli.build_parser().parse_args(args)
        except SystemExit as e:
            raise AssertionError(f"does not parse: {args}: {err.getvalue()}") from e


def test_guide_exists_and_readme_links_to_it():
    assert GUIDE.is_file()
    assert "(docs/LAUNCH.md)" in README.read_text(encoding="utf-8")
    assert "no Pages workflow is included" not in README.read_text(encoding="utf-8")


def test_every_command_is_known_and_valid():
    commands = guide_commands()
    assert len(commands) >= 12
    version = re.search(
        r'__version__ = "([^"]+)"', (ROOT / "src" / "hand_script" / "__init__.py").read_text()
    ).group(1)
    wheel = f"hand_script-{version}-py3-none-any.whl"
    sdist = f"hand_script-{version}.tar.gz"
    seen = set()
    for words in commands:
        line = shlex.join(words)
        if words[0] == PREFIX:
            parse(words[1:])
            seen.add(words[1])
        elif words[:2] == [PYTHON, "tools/release_candidate.py"]:
            assert (ROOT / "tools" / "release_candidate.py").is_file()
            assert words[2:] == ["--out", "candidate"], line
            seen.add("release_candidate")
        elif words[:3] == [PYTHON, "tools/release_check.py", "--candidate"]:
            assert (ROOT / "tools" / "release_check.py").is_file()
            assert words[3] == "candidate" and words[4] == "--date", line
            seen.add("release_check")
        elif words[:2] == [PYTHON, "tools/release_notes.py"]:
            assert (ROOT / "tools" / "release_notes.py").is_file()
            assert words[2:] == [version, "--changelog", "candidate-changelog.md"], line
            seen.add("release_notes")
        elif words[:2] == [PYTHON, "tools/publish_pages.py"]:
            assert (ROOT / "tools" / "publish_pages.py").is_file()
            assert words[2:] in (["--check"], ["--enable"]), line
            seen.add("publish_pages")
        elif words[:2] == [PYTHON, "tools/checksums.py"]:
            assert (ROOT / "tools" / "checksums.py").is_file()
            if words[2] == "verify":
                assert words[3:] in (["candidate"], ["release"]), line
            else:
                assert words[2:] == ["write", "release", wheel, sdist, "hand-script-site.zip"], line
            seen.add("checksums")
        elif words[0] == "cd":
            assert words[1] in {"candidate", "release", ".."}, line
        elif words == [".venv/bin/playwright", "install", "chromium"]:
            seen.add("playwright")
        elif words == [".venv/bin/pytest", "-n", "0", "tests/test_site_browser.py"]:
            assert (ROOT / words[3]).is_file()
            seen.add("browser test")
        elif words == ["rm", "-rf", "site"]:
            seen.add("rm")
        elif words == ["mkdir", "release"]:
            seen.add("mkdir")
        elif words == ["COMMIT=<commit-sha-from-artifact-name>"]:
            seen.add("COMMIT")
        elif words == [
            "gh",
            "workflow",
            "run",
            "release.yml",
            "--ref",
            "main",
            "-f",
            "tag=v" + version,
        ]:
            assert (ROOT / ".github" / "workflows" / "release.yml").is_file()
            seen.add("gh workflow run")
        elif words == ["set", "-e"]:
            seen.add("set -e")
        elif words[:2] == ["git", "show"]:
            assert words[2:] == ["$COMMIT:CHANGELOG.md"], line
            seen.add("git show")
        elif words[:2] == ["git", "checkout"]:
            assert words[2] == "$COMMIT", line
        elif words[0] == "cp":
            assert words[1:] == [
                f"candidate/{wheel}",
                f"candidate/{sdist}",
                "candidate/hand-script-site.zip",
                "release/",
            ], line
            seen.add("cp")
        elif words[:3] == ["gh", "release", "create"]:
            assert words[3] == f"v{version}", line
            assert words[4:8] == [
                f"release/{wheel}",
                f"release/{sdist}",
                "release/hand-script-site.zip",
                "release/SHA256SUMS",
            ], line
            assert words[8:] == [
                "--target",
                "$COMMIT",
                "--notes-file",
                "release-notes.md",
            ], line
            seen.add("gh release create")
        else:
            raise AssertionError(f"unknown command in LAUNCH.md: {line}")
    assert {
        "fonts",
        "site",
        "release_candidate",
        "checksums",
        "mkdir",
        "cp",
        "COMMIT",
        "gh release create",
        "release_notes",
        "publish_pages",
        "set -e",
        "git show",
        "gh workflow run",
    } <= seen


def test_release_notes_command_runs_and_matches_the_changelog():
    """The guide's `release_notes.py` line is run for real and builds the body."""
    import subprocess
    import sys

    version = re.search(
        r'__version__ = "([^"]+)"', (ROOT / "src" / "hand_script" / "__init__.py").read_text()
    ).group(1)
    lines = [w for w in guide_commands() if w[:2] == [PYTHON, "tools/release_notes.py"]]
    assert len(lines) == 1
    done = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "release_notes.py"), lines[0][2]],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.startswith(f"hand-script {version}\n")


def test_checksums_use_the_stdlib_tool_not_sha256sum():
    """Candidate, then release folder: written (release only) and verified, never `sha256sum`."""
    checked = []
    for words in guide_commands():
        assert words[0] != "sha256sum", shlex.join(words)
        if words[:2] == [PYTHON, "tools/checksums.py"]:
            checked.append((words[2], words[3]))
    assert checked == [("verify", "candidate"), ("write", "release"), ("verify", "release")]
    assert "sha256sum" not in GUIDE.read_text(encoding="utf-8")
    assert "sha256sum" not in README.read_text(encoding="utf-8")


def test_the_site_build_it_describes_runs():
    """`site --out site --fonts` and the same with `--zip`, in a temporary folder."""
    site_lines = [w[1:] for w in guide_commands() if w[:2] == [PREFIX, "site"]]
    assert ["site", "--out", "site", "--fonts"] in site_lines
    assert any("--zip" in w for w in site_lines)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp).resolve()
        registry = fixture_fonts(tmp / "faces")
        work = tmp / "work"
        work.mkdir()
        before = snapshot(ROOT)
        old = os.getcwd()
        os.chdir(work)
        try:
            with (
                mock.patch.dict(os.environ, {"HAND_SCRIPT_FONTS": str(tmp / "faces")}),
                mock.patch.object(fonts, "load", return_value=registry),
            ):
                for args in site_lines:
                    out = io.StringIO()
                    with contextlib.redirect_stdout(out):
                        rc = cli.main([*args, "--date", START.isoformat(), "--overwrite"])
                    assert rc == 0, (args, out.getvalue())
        finally:
            os.chdir(old)
        assert (work / "site" / "index.html").is_file()
        assert (work / "site" / "fonts" / "OFL.txt").is_file()
        assert (work / "hand-script-site.zip").is_file()
        assert snapshot(ROOT) == before


def facts() -> list[str]:
    """The lines the guide must carry between its markers, from the generated site."""
    pages = site.pages(START)
    by_kind: dict[str, int] = {}
    for page in pages:
        by_kind[page.kind] = by_kind.get(page.kind, 0) + 1
    scripts = by_kind["contents"]
    workbooks = by_kind["workbook-a4"] + by_kind["workbook-letter"]
    return [
        f"- {len(pages)} pages, plus `index.html`, in one flat folder.",
        f"- {scripts} scripts, each with a printable contents page (`contents-<id>.html`).",
        f"- {workbooks} workbooks: one A4 and one US Letter for each of the {scripts} scripts.",
        f"- {by_kind['glyph']} exemplar glyph sheets, one for each writing system in "
        "`scripts.json`.",
        f"- {by_kind['daily']} daily copy-and-translate pages, one for each script.",
        f"- {len(fonts.load()['faces'])} bundled open-licence faces, with `fonts/OFL.txt`, "
        "when built with `--fonts`.",
    ]


def test_site_figures_match_the_generated_site():
    text = GUIDE.read_text(encoding="utf-8")
    block = re.search(r"<!-- site-facts:begin -->\n(.*?)<!-- site-facts:end -->", text, re.S)
    assert block, "LAUNCH.md has no site-facts block"
    assert block.group(1).splitlines() == facts()


def test_the_guide_covers_what_the_issue_asks():
    text = GUIDE.read_text(encoding="utf-8")
    for needle in (
        "SHA256SUMS",
        "wheel",
        "sdist",
        "site zip",
        "first-time visitor",
        "Licence",
        "Name",
        "Announce",
        "workflow_dispatch",
        ".github/workflows/pages.yml",
    ):
        assert needle.lower() in text.lower(), needle


def test_the_guide_states_that_pages_is_enabled_and_how_it_is_refreshed_and_taken_down():
    text = GUIDE.read_text(encoding="utf-8")
    for needle in (
        "GitHub Pages is enabled",
        "https://4444j99.github.io/hand-script/",
        "workflow_dispatch",
        "manual",
        "take the site down",
        "Settings > Pages",
    ):
        assert needle.lower() in text.lower(), needle
    workflow = WORKFLOW.read_text(encoding="utf-8")
    for needle in (
        "never runs on push, tag or release",
        "https://4444j99.github.io/hand-script/",
        "manual dispatch",
    ):
        assert needle.lower() in workflow.lower(), needle


def test_every_relative_link_resolves():
    text = GUIDE.read_text(encoding="utf-8")
    for target in re.findall(r"\]\((?!https?:)([^)#]+)", text):
        assert (GUIDE.parent / target).exists(), target


# The workflow ---------------------------------------------------------------------------


def workflow_text() -> str:
    return WORKFLOW.read_text(encoding="utf-8")


def top_level_block(text: str, key: str) -> list[str]:
    """The indented lines under a top-level ``key:`` of the workflow."""
    lines = text.splitlines()
    start = lines.index(f"{key}:")
    body = []
    for line in lines[start + 1 :]:
        if line and not line.startswith(" "):
            break
        if line.strip() and not line.strip().startswith("#"):
            body.append(line)
    return body


def test_the_workflow_runs_only_on_dispatch():
    text = workflow_text()
    raw_on = top_level_block(text, "on")
    on_block = [line.strip() for line in raw_on]
    assert on_block[0] == "workflow_dispatch:"
    # Only one trigger: every direct child of `on` (two-space indent) is workflow_dispatch.
    assert [ln.strip() for ln in raw_on if ln.startswith("  ") and not ln.startswith("   ")] == [
        "workflow_dispatch:"
    ]
    assert [ln for ln in on_block if ln.endswith(":") and ln != "inputs:"] == [
        "workflow_dispatch:",
        "expected_sha:",
        "dispatch_id:",
    ]
    for word in ("push", "tag", "release", "pull_request", "schedule", "workflow_run"):
        assert not re.search(rf"^\s*{word}\s*:", text, re.M), word


def job_block(text: str, job: str) -> str:
    """The text of one job of the workflow (from its key to the next job)."""
    m = re.search(rf"^  {job}:\n(.*?)(?=^  \w[\w-]*:\n|\Z)", text, re.S | re.M)
    assert m, job
    return m.group(1)


def test_the_workflow_permissions_are_minimal():
    text = workflow_text()
    assert [line.strip() for line in top_level_block(text, "permissions")] == ["contents: read"]
    # Only the deploy job may write Pages or ask for an OIDC token; the build job runs the
    # repository's build code and gets nothing beyond read access.
    assert "permissions:" not in job_block(text, "build")
    deploy = job_block(text, "deploy")
    perms = re.search(r"    permissions:\n((?:      .*\n)+)", deploy)
    assert perms
    assert sorted(line.strip() for line in perms.group(1).splitlines()) == [
        "contents: read",
        "id-token: write",
        "pages: write",
    ]
    assert not re.search(r"pages: write|id-token: write", text.replace(deploy, ""))


def test_only_the_main_branch_is_built_and_deployed():
    text = workflow_text()
    for job in ("build", "deploy"):
        assert "if: github.ref == 'refs/heads/main'" in job_block(text, job), job


def test_the_builder_is_pinned_to_one_version():
    assert re.search(r'pip install "hatchling==\d+\.\d+\.\d+" \.', workflow_text())


def test_every_action_is_pinned_by_full_commit_sha():
    uses = re.findall(r"^\s*-?\s*uses:\s*(\S+)", workflow_text(), re.M)
    assert len(uses) >= 4
    for ref in uses:
        assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", ref), ref
    names = {ref.split("@")[0] for ref in uses}
    assert {"actions/upload-pages-artifact", "actions/deploy-pages"} <= names


def test_the_workflow_builds_like_the_release_candidate_and_deploys_the_site():
    text = workflow_text()
    candidate = CANDIDATE.read_text(encoding="utf-8")
    command = "python tools/release_candidate.py --out candidate"
    assert f"{command} --fonts" in text and command in candidate
    assert "pip install" in text
    assert "python tools/checksums.py verify candidate" in text and "sha256sum" not in text
    assert "path: candidate/site" in text
    assert "name: github-pages" in text
    assert "needs: build" in text
    for line in text.splitlines():
        assert "\t" not in line


def test_pages_fetches_only_on_a_cache_miss_and_builds_with_verified_fonts():
    text = workflow_text()
    assert "HAND_SCRIPT_FONTS: ${{ github.workspace }}/.cache/hand-script/fonts" in text
    assert "uses: actions/cache@0400d5f644dc74513175e3cd8d07132dd4860809 # v4.2.4" in text
    assert "hashFiles('src/hand_script/data/fonts.json', " in text
    assert "'src/hand_script/data/font_licenses.json')" in text
    fetch = re.search(
        r"- name: Fetch registered faces\n"
        r"\s+if: steps\.font-cache\.outputs\.cache-hit != 'true'\n"
        r"\s+run: hand-script fonts --fetch",
        text,
    )
    assert fetch, "the registered fetch must run only after a cache miss"
    assert "python tools/release_candidate.py --out candidate --fonts" in text
    assert "path: candidate/site" in text


def test_guide_distinguishes_the_pages_and_release_candidate_site_builds():
    text = GUIDE.read_text(encoding="utf-8")
    assert "Pages adds\n`--fonts`" in text
    assert "`candidate/site` includes the registered faces" in text


def test_the_guide_describes_check_and_takedown_exactly():
    text = GUIDE.read_text(encoding="utf-8")
    assert "site --date 2026-12-01 --fonts" in text
    assert "does not fetch the live site" in text
    assert "**None**" in text and "Unpublish" in text
    workflow = WORKFLOW.read_text(encoding="utf-8")
    assert "choose None" in workflow
