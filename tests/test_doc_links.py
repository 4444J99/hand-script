"""README/CONTRIBUTING/SECURITY/AGENTS/CHANGELOG and docs/*.md links resolve.

Covered by tools/doc_links.py: it parses those markdown files and fails on any
relative link whose target file is missing or whose #anchor names no heading of
the target page. Relative links only; nothing reaches the network.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "doc_links.py"

_spec = importlib.util.spec_from_file_location("doc_links", TOOL)
doc_links = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(doc_links)


def test_every_relative_link_in_the_markdown_files_resolves():
    problems = doc_links.audit(ROOT)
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


def _problems(tmp_path: Path, page: str, **others: str) -> list[str]:
    """The findings for ``page``, beside the files named in ``others`` (``_`` is ``.``)."""
    for name, text in others.items():
        (tmp_path / name.replace("_", ".")).write_text(text, encoding="utf-8")
    (tmp_path / "target(one(two)).md").write_text("", encoding="utf-8")
    (tmp_path / "from.md").write_text(page, encoding="utf-8")
    return doc_links.iter_problems([tmp_path / "from.md"], tmp_path)


@pytest.mark.parametrize(
    ("page", "target"),
    [
        ('[a](target.md "Example page")', "# Head\n"),
        ("[a](target.md 'Title') [b](<target.md>) [c](target%2Emd)", "# Head\n"),
        ('[a][r]\n\n  [r]: target.md#head "Title"\n', "# Head\n"),
        ("[a](target.md#the%2Dhead)", "# The head\n"),
        ("[a](target.md#install) [b](target.md#install-1)", "## Install\n## Install\n"),
        ("[a](target.md#install)", "# _Install_\n"),
        ("[a](target.md#the-my_tool-and-_x_)", "# The my_tool and `_x_`\n"),
        ("[a](target.md#c)", "# C#\n"),
        ("[a](target.md#see-the-guide)", "# See [the guide](x.md)\n"),
        ("[a](target.md#हिन्दी)", "# हिन्दी\n"),
        ("[a](target.md#title)", "Title\n=====\n"),
        ("[a](target.md#spaced)", '<a name = "spaced"></a>\n'),
        ("Text[^1].\n\n[^1]: Explanation.\n", ""),
        ('<a href=" target.md ">x</a> <img src=" target.md ">', "# H\n"),
        ('<a href="target.md#h">x</a> <!-- <img src="missing.png"> -->', "# H\n"),
        (
            "Text[^1].\n\n[^1]: First paragraph.\n\n    [details](target.md)\n",
            "# Head\n",
        ),
        ("[a](target.md#quoted) [b](target.md#listed)", "> # Quoted\n\n- # Listed\n"),
        ("[a](target\\(one\\(two\\)\\).md) [b][r]\n\n[r]: target\\(one\\(two\\)\\).md\n", ""),
        ("[a](target.md#kept)", '<a name="kept"></a>\n'),
        ("[a](target.md#first-line-second-line)", "First line\nsecond line\n===========\n"),
        ("[a](target(one(two)).md) `<!--` [b](target.md) `-->`", ""),
        ("<!--\n[a](missing.md)\n```\n-->\n", ""),
        ("`[a](missing.md)` and ``[b](`missing.md)``", ""),
        ("```md\n[a](missing.md)\n```\n", ""),
        ("~~~\n[a](missing.md)\n~~~\n", ""),
        ("````\n```\n[a](missing.md)\n````\n", ""),
        ("<!-- [a](missing.md) -->", ""),
        ("[^1]: a footnote\n\n[Note]: prose, not a link\n", ""),
        ("Text[^1].\n\n[^1]: Note.\n\n        [example](missing.md)\n", ""),
        ("[a](/target.md) [b](target.md?plain=1#L3) [c](.) [d](tel:0)", "# Head\n"),
    ],
)
def test_valid_markdown_passes(tmp_path: Path, page: str, target: str):
    assert _problems(tmp_path, page, target_md=target) == []


@pytest.mark.parametrize(
    ("page", "target"),
    [
        ("[a](target.md#Real-heading)", "# Real heading\n"),
        ('see <a href="missing.md">guide</a>', ""),
        ('<p><img src="missing.png"></p>\n', ""),
        ("Text[^1].\n\n[^1]: See [this](missing.md).\n", ""),
        ("Text[^1].\n\n[^1]: First.\n\n    [details](missing.md)\n", ""),
        ("[a](target.md#real-heading!)", "# Real heading\n"),
        ("[a](target.md#fake)", "~~~\n# Fake\n~~~\n"),
        ("[a](target.md#fake)", "````\n```\n# Fake\n````\n"),
        ("[a](target.md#fake)", "<!--\n# Fake\n-->\n"),
        ("[a](target.md#fake)", "> ```\n> # Fake\n> ```\n"),
        ("[a](target.md#install-2)", "## Install\n## Install\n"),
        ("<!--\n```\n-->\n[a](missing.md)\n", ""),
        ("<!-- ` -->\n[a](missing.md)\n<!-- ` -->\n", ""),
        ("`<!--` [a](missing.md) `-->`", ""),
        ("[a](missing(foo(bar)).md)", ""),
        ("[a](target.md#second-line)", "First line\nsecond line\n===========\n"),
        ("[a](target.md#item-more)", "- item\nmore\n---\n"),
        ("[a](target.md#key-v)", "---\nkey: v\n---\n"),
        ("[a][r]\n\n  [r]: missing.md\n", ""),
        ("[![badge](missing.svg)](target.md)", ""),
        ("[![badge](target.md)](missing.md)", ""),
        ("- a stray ` mark\n- [a](missing.md)\n- another ` mark\n", ""),
        ("````\n```md\n[^1]: ```\n````\n[a](missing.md)\n", ""),
    ],
)
def test_broken_links_are_reported(tmp_path: Path, page: str, target: str):
    assert len(_problems(tmp_path, page, target_md=target)) == 1


def test_anchor_on_a_folder_named_like_a_page_is_not_read(tmp_path: Path):
    (tmp_path / "notes.md").mkdir()
    assert _problems(tmp_path, "[a](notes.md#intro)") == []
