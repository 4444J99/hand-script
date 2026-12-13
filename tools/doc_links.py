"""Check every relative link in the repository's markdown pages.

Parses README.md, CONTRIBUTING.md, SECURITY.md, AGENTS.md, CHANGELOG.md and
docs/*.md and reports every relative link whose target file is missing or whose
``#anchor`` names no heading of the target page. Links with a URL scheme
(http:, mailto:, ...) are skipped, and so is anything shown inside a code block,
a code span or an HTML comment. Nothing touches the network.
"""

from __future__ import annotations

import html
import re
import unicodedata
from pathlib import Path
from urllib.parse import unquote

MARKDOWN = ("README.md", "CONTRIBUTING.md", "SECURITY.md", "AGENTS.md", "CHANGELOG.md")

_TITLE = r"""(?:"[^"\n]*"|'[^'\n]*'|\([^()\n]*\))"""
# An inline link or image is found by its "](destination)" tail, so that a badge
# nested in a link, "[![alt](image)](page)", yields both destinations.
INLINE_RE = re.compile(r"\]\(\s*(<[^<>\n]*>|(?:[^()\s]|\([^()\s]*\))*)(?:\s+" + _TITLE + r")?\s*\)")
# A reference definition: up to three spaces of indent, and nothing after the
# destination but an optional title. "[^1]: ..." is a footnote, not a link.
REF_RE = re.compile(
    r"^ {0,3}\[(?!\^)[^\]\n]+\]:[ \t]*(?:\n[ \t]*)?(<[^<>\n]*>|\S+)"
    r"(?:[ \t]+" + _TITLE + r")?[ \t]*$",
    re.M,
)
ATX_RE = re.compile(r"^ {0,3}#{1,6}(?:[ \t]+(.*?))??(?:[ \t]+#+)?[ \t]*$")
SETEXT_RE = re.compile(r"^ {0,3}(?:=+|-+)[ \t]*$")
NOT_PARAGRAPH_RE = re.compile(r"^(?: {4}| {0,3}(?:[#>|]|[-*+][ \t]|\d+[.)][ \t]|[-=_*]{3}))")
FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
# A code span never crosses a blank line, a list item or a heading, so a stray
# backtick cannot hide the links that follow it.
CODE_SPAN_RE = re.compile(
    r"(?<!`)(`+)(?!`)((?:(?!\n[ \t]*(?:\n|[-*+] |\d+[.)] |#{1,6} )).)+?)(?<!`)\1(?!`)", re.S
)
COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
HTML_ID_RE = re.compile(r"""<[a-zA-Z][^<>]*?\s(?:id|name)=["']([^"']+)["']""")
SCHEME_RE = re.compile(r"^(?:[a-zA-Z][a-zA-Z0-9+.-]*:|//)")


def _without_fences(markdown: str) -> str:
    """``markdown`` with fenced code blocks blanked. A fence closes only on a run of
    its own character at least as long as the one that opened it."""
    kept: list[str] = []
    fence = ""
    for line in markdown.splitlines():
        m = FENCE_RE.match(line)
        if fence:
            if m and m[1].startswith(fence) and not m[2].strip():
                fence = ""
            kept.append("")
        elif m and not (m[1][0] == "`" and "`" in m[2]):
            fence = m[1]
            kept.append("")
        else:
            kept.append(line)
    return "\n".join(kept)


def _plain_heading(text: str) -> str:
    """The text a reader sees in a heading: link and emphasis markup removed, the
    contents of code spans kept as written."""
    parts = CODE_SPAN_RE.split(text)  # [prose, ticks, code, prose, ticks, code, ...]
    for i in range(0, len(parts), 3):
        prose = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", parts[i])
        prose = re.sub(r"\[([^\]]*)\](?:\([^)]*\)|\[[^\]]*\])", r"\1", prose)
        prose = re.sub(r"</?[a-zA-Z][^<>]*>", "", prose)
        prose = re.sub(r"(?<!\w)(_{1,3})(?=\S)(.+?)(?<=\S)\1(?!\w)", r"\2", prose)
        parts[i] = html.unescape(prose)
    return "".join(part for i, part in enumerate(parts) if i % 3 != 1)


def slug(text: str) -> str:
    """The heading id GitHub gives ``text``: lower case; letters, combining marks,
    numbers, hyphens and underscores kept; each space a hyphen. Combining marks
    matter here: without them a Devanagari or Tamil heading loses its vowels."""
    return "".join(
        "-" if c == " " else c
        for c in text.lower()
        if c in " -" or unicodedata.category(c)[0] in "LMN" or unicodedata.category(c) == "Pc"
    )


def anchors(markdown: str) -> set[str]:
    """Every fragment that resolves on a page: one per heading (``-1``, ``-2`` ... on
    repeats, as GitHub numbers them) and every explicit HTML id or name."""
    text = COMMENT_RE.sub("", _without_fences(markdown))
    seen: dict[str, int] = {}
    previous = ""
    for line in text.splitlines():
        atx = ATX_RE.match(line)
        if atx:
            title = atx[1] or ""
        elif SETEXT_RE.match(line) and previous.strip() and not NOT_PARAGRAPH_RE.match(previous):
            title = previous.strip()
        else:
            previous = line
            continue
        previous = ""
        base = name = slug(_plain_heading(title.strip()))
        while name in seen:
            seen[base] += 1
            name = f"{base}-{seen[base]}"
        seen[name] = 0
    return set(seen) | set(HTML_ID_RE.findall(CODE_SPAN_RE.sub("", text)))


def destinations(markdown: str) -> list[str]:
    """The destination of every link a reader could follow, titles left off."""
    text = CODE_SPAN_RE.sub("code", _without_fences(markdown))
    text = COMMENT_RE.sub("", text)
    found = INLINE_RE.findall(text) + REF_RE.findall(text)
    return [d[1:-1] if d.startswith("<") and d.endswith(">") else d for d in found]


def iter_problems(files: list[Path], root: Path | None = None) -> list[str]:
    """One finding per broken relative link: missing target file or missing anchor.

    A destination that starts with ``/`` is read from ``root``, as GitHub does;
    without a ``root`` it is read from the linking page's folder."""
    problems: list[str] = []
    cached: dict[Path, set[str]] = {}
    for path in files:
        for link in destinations(path.read_text(encoding="utf-8")):
            if SCHEME_RE.match(link):
                continue
            target, _, fragment = link.partition("#")
            target, _, query = target.partition("?")
            target, fragment = unquote(target), unquote(fragment)
            if not target:
                target_path = path.resolve()
            elif target.startswith("/"):
                target_path = ((root or path.parent) / target.lstrip("/")).resolve()
            else:
                target_path = (path.parent / target).resolve()
            if not target_path.exists():
                problems.append(f"{path}: ({link}) — target file not found")
                continue
            line_number = "plain=1" in query and re.fullmatch(r"L\d+(?:-L\d+)?", fragment)
            if (
                line_number
                or not fragment
                or target_path.suffix.lower() not in (".md", ".markdown")
            ):
                continue
            if target_path not in cached:
                cached[target_path] = anchors(target_path.read_text(encoding="utf-8"))
            if fragment not in cached[target_path]:
                problems.append(f"{path}: ({link}) — anchor #{fragment} matches no heading")
    return problems


def default_files(root: Path) -> list[Path]:
    files = [root / name for name in MARKDOWN]
    files.extend(sorted((root / "docs").glob("*.md")))
    return files


def audit(root: Path = Path(".")) -> list[str]:
    return iter_problems(default_files(root), root)


if __name__ == "__main__":
    problems = audit()
    if problems:
        print("\n".join(sorted(problems)))
        raise SystemExit(1)
    print(f"doc links: {len(default_files(Path('.')))} markdown files, no broken links")
