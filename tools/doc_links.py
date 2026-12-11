"""Check every relative link in the repository's markdown pages.

Parses README.md, CONTRIBUTING.md, SECURITY.md, AGENTS.md, CHANGELOG.md and
docs/*.md and reports every relative link whose target file is missing or whose
``#anchor`` names no heading of the target page. Only relative links are
checked; http(s):// and mailto: links are skipped. Nothing touches the network.
"""

from __future__ import annotations

import re
from pathlib import Path

LINK_RE = re.compile(r"!?\[([^\]]*)\]\(([^)]+)\)")
REF_RE = re.compile(r"^\[([^\]]+)\]:\s*(.+)", re.M)
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")

MARKDOWN = ("README.md", "CONTRIBUTING.md", "SECURITY.md", "AGENTS.md", "CHANGELOG.md")


def slug(text: str) -> str:
    """The heading id a markdown renderer gives ``text`` (GitHub style): lower
    case, punctuation dropped (hyphens and underscores kept), each space a
    hyphen. Mirrors ``github_anchors`` in tests/test_getting_started.py so the
    check agrees with how GitHub itself numbers repeated headings.
    """
    return re.sub(r"[^\w\- ]", "", text.lower()).replace(" ", "-")


def headings(path: Path) -> list[str]:
    found: list[str] = []
    in_fence = False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = HEADING_RE.match(line)
        if m:
            found.append(slug(m.group(2)))
    return found


def _clean_target(target: str) -> str:
    target = target.strip()
    if target.startswith("<") and target.endswith(">"):
        target = target[1:-1]
    return target.strip(' "')


def iter_problems(files: list[Path]) -> list[str]:
    """One finding per broken relative link: missing target file or missing anchor."""
    problems: list[str] = []
    cached: dict[Path, list[str]] = {}
    for path in files:
        text = path.read_text(encoding="utf-8")
        links = LINK_RE.findall(text) + REF_RE.findall(text)
        for label, target in links:
            target = _clean_target(target)
            if target.startswith(("http://", "https://", "mailto:")):
                continue
            target, _, anchor = target.partition("#")
            if not target:
                # A same-page anchor link: only the anchor can break.
                if anchor and slug(anchor) not in headings(path):
                    problems.append(
                        f"{path}: [{label}](#{anchor}) — anchor #{anchor} matches no heading"
                    )
                continue
            target_path = (path.parent / target).resolve()
            if not target_path.is_file():
                problems.append(f"{path}: [{label}]({target}) — target file not found")
                continue
            if anchor and slug(anchor) not in cached.setdefault(target_path, headings(target_path)):
                problems.append(
                    f"{path}: [{label}]({target}) — anchor #{anchor} matches no heading"
                )
    return problems


def default_files(root: Path) -> list[Path]:
    files = [root / name for name in MARKDOWN]
    files.extend(sorted((root / "docs").glob("*.md")))
    return files


def audit(root: Path = Path(".")) -> list[str]:
    return iter_problems(default_files(root))


if __name__ == "__main__":
    problems = audit()
    if problems:
        print("\n".join(sorted(problems)))
        raise SystemExit(1)
    print(f"doc links: {len(default_files(Path('.')))} markdown files, no broken links")
