"""`docs/LAUNCH.md` and `.github/workflows/pages.yml`.

The guide: every command in its fenced blocks is one of a known few programs and is
checked (``hand-script`` commands against the real parser, the release-candidate tool
against its own options, ``sha256sum`` and ``gh`` for their local arguments); the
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
    assert len(commands) >= 8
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
        elif words[:2] == [PYTHON, "-c"]:
            assert "hatchling.build.build_sdist" in words[2], line
            seen.add("sdist")
        elif words[0] == "sha256sum":
            assert words[1:] == ["--check", "--strict", "--quiet", "candidate/SHA256SUMS"] or (
                len(words) == 3 and words[1].startswith("dist/hand_script-")
            ), line
            seen.add("sha256sum")
        elif words[:3] == ["gh", "release", "create"]:
            version = (ROOT / "src" / "hand_script" / "__init__.py").read_text()
            number = re.search(r'__version__ = "([^"]+)"', version).group(1)
            assert words[3] == f"v{number}", line
            assert f"candidate/hand_script-{number}-py3-none-any.whl" in words, line
            assert f"dist/hand_script-{number}.tar.gz" in words, line
            seen.add("gh release create")
        else:
            raise AssertionError(f"unknown command in LAUNCH.md: {line}")
    assert {"fonts", "site", "release_candidate", "sdist", "sha256sum", "gh release create"} <= seen


def test_the_sdist_and_checksum_names_match_the_version():
    number = re.search(
        r'__version__ = "([^"]+)"', (ROOT / "src" / "hand_script" / "__init__.py").read_text()
    ).group(1)
    for words in guide_commands():
        for word in words:
            if word.startswith("dist/hand_script-"):
                assert word == f"dist/hand_script-{number}.tar.gz"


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
    assert [line.strip() for line in top_level_block(text, "on")] == ["workflow_dispatch:"]
    for word in ("push", "tag", "release", "pull_request", "schedule", "workflow_run"):
        assert not re.search(rf"^\s*{word}\s*:", text, re.M), word


def test_the_workflow_permissions_are_minimal():
    perms = [line.strip() for line in top_level_block(workflow_text(), "permissions")]
    assert sorted(perms) == ["contents: read", "id-token: write", "pages: write"]
    assert "permissions:" not in re.sub(r"(?m)^permissions:", "", workflow_text())


def test_every_action_is_pinned_by_full_commit_sha():
    uses = re.findall(r"^\s*-?\s*uses:\s*(\S+)", workflow_text(), re.M)
    assert len(uses) >= 5
    for ref in uses:
        assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", ref), ref
    names = {ref.split("@")[0] for ref in uses}
    assert {
        "actions/configure-pages",
        "actions/upload-pages-artifact",
        "actions/deploy-pages",
    } <= names


def test_the_workflow_builds_like_the_release_candidate_and_deploys_the_site():
    text = workflow_text()
    candidate = CANDIDATE.read_text(encoding="utf-8")
    command = "python tools/release_candidate.py --out candidate"
    assert command in text and command in candidate
    assert "sha256sum --check --strict --quiet SHA256SUMS" in text
    assert "path: candidate/site" in text
    assert "name: github-pages" in text
    assert "needs: build" in text
    for line in text.splitlines():
        assert "\t" not in line
