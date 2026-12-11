"""README/CONTRIBUTING/SECURITY/AGENTS/CHANGELOG and docs/*.md links resolve.

Covered by tools/doc_links.py: it parses those markdown files and fails on any
relative link whose target file is missing or whose #anchor names no heading of
the target page. Relative links only; nothing reaches the network.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "doc_links.py"

_spec = importlib.util.spec_from_file_location("doc_links", TOOL)
doc_links = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(doc_links)


def _all_files() -> list[Path]:
    files = [ROOT / name for name in doc_links.MARKDOWN]
    files.extend(sorted((ROOT / "docs").glob("*.md")))
    return files


def test_every_relative_link_in_the_markdown_files_resolves():
    problems = doc_links.iter_problems(_all_files())
    assert not problems, "\n".join(sorted(problems))


def test_missing_target_file_is_reported(tmp_path: Path):
    (tmp_path / "from.md").write_text("read [the other one](no-such-file.md)\n", encoding="utf-8")
    problems = doc_links.iter_problems([tmp_path / "from.md"])
    assert any("no-such-file.md" in p and "target file not found" in p for p in problems)


def test_missing_anchor_is_reported(tmp_path: Path):
    (tmp_path / "target.md").write_text("# The heading\n", encoding="utf-8")
    (tmp_path / "from.md").write_text(
        "read [the other one](target.md#absent-heading)\n", encoding="utf-8"
    )
    problems = doc_links.iter_problems([tmp_path / "from.md"])
    assert any("#absent-heading" in p and "matches no heading" in p for p in problems)


def test_same_page_anchor_and_existing_file_pass(tmp_path: Path):
    (tmp_path / "target.md").write_text("# The heading\n## second\n", encoding="utf-8")
    (tmp_path / "from.md").write_text(
        "see [there](target.md#the-heading) and [again](target.md#second)\n",
        encoding="utf-8",
    )
    assert doc_links.iter_problems([tmp_path / "from.md"]) == []


def test_http_and_mailto_links_are_skipped(tmp_path: Path):
    (tmp_path / "from.md").write_text(
        "see [elsewhere](https://example.com/) and [write](mailto:a@example.com)\n",
        encoding="utf-8",
    )
    assert doc_links.iter_problems([tmp_path / "from.md"]) == []
