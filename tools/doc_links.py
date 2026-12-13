"""Check every relative link in the repository's markdown pages.

Parses README.md, CONTRIBUTING.md, SECURITY.md, AGENTS.md, CHANGELOG.md and
docs/*.md with a CommonMark parser and reports every relative link whose target
file is missing or whose ``#anchor`` names no heading of the target page. Links
with a URL scheme (http:, mailto:, ...) are skipped, and so is anything a reader
only sees as code or does not see at all (a comment). Nothing touches the network.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

from markdown_it import MarkdownIt
from markdown_it.token import Token
from mdit_py_plugins.footnote import footnote_plugin

MARKDOWN = ("README.md", "CONTRIBUTING.md", "SECURITY.md", "AGENTS.md", "CHANGELOG.md")

# Tables are enabled so that a "---|---" row is not read as a heading underline.
# Footnotes match GitHub; CommonMark alone reads [^1] as a reference link.
PARSER = MarkdownIt("commonmark").enable("table").use(footnote_plugin)
FRONT_MATTER_RE = re.compile(r"\A---\n(?s:.*?)\n---[ \t]*$", re.M)
# "[^1]: note" is a GitHub footnote, which CommonMark would read as a link definition.
FOOTNOTE_DEF_RE = re.compile(r"^( {0,3})\[\^[^\]\n]+\]:")
SCHEME_RE = re.compile(r"^(?:[a-zA-Z][a-zA-Z0-9+.-]*:|//)")


def _unwrap_footnotes(body: str) -> str:
    """Dedent GitHub footnote continuation paragraphs; skip lines inside fenced code."""
    lines = body.splitlines()
    out: list[str] = []
    i = 0
    fence: str | None = None
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if fence is None and (stripped.startswith("```") or stripped.startswith("~~~")):
            fence = stripped[:3]
            out.append(line)
            i += 1
            continue
        if fence is not None:
            if stripped.startswith(fence) and len(stripped) >= len(fence):
                fence = None
            out.append(line)
            i += 1
            continue
        match = FOOTNOTE_DEF_RE.match(line)
        if not match:
            out.append(line)
            i += 1
            continue
        out.append(line)
        i += 1
        while i < len(lines):
            cont = lines[i]
            if not cont.strip():
                out.append(cont)
                i += 1
                continue
            if re.match(r"^ {4,}", cont):
                out.append(cont[4:])
                i += 1
                continue
            break
    return "\n".join(out)


def _body_for_parser(markdown: str) -> str:
    return _unwrap_footnotes(FRONT_MATTER_RE.sub("", markdown))


def _tokens(markdown: str) -> Iterator[Token]:
    """Every token of a page, block and inline, in reading order."""
    body = _body_for_parser(markdown)
    for token in PARSER.parse(body):
        yield token
        yield from token.children or []


class _Attributes(HTMLParser):
    """The attributes of every tag in a piece of inline HTML; comments hold none."""

    def __init__(self) -> None:
        super().__init__()
        self.found: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.found.extend((name, value) for name, value in attrs if value is not None)


def _html_attributes(node: Token) -> list[tuple[str, str]]:
    if node.type not in ("html_block", "html_inline"):
        return []
    parser = _Attributes()
    parser.feed(node.content)
    return parser.found


def slug(text: str) -> str:
    """The heading id GitHub gives ``text``: lower case; letters, combining marks,
    numbers, hyphens and underscores kept; each space a hyphen. Combining marks
    matter here: without them a Devanagari or Tamil heading loses its vowels."""
    return "".join(
        "-" if c == " " else c
        for c in text.lower()
        if c in " -" or unicodedata.category(c)[0] in "LMN" or unicodedata.category(c) == "Pc"
    )


def _heading_text(inline: Token) -> str:
    """The words a reader sees in a heading: no markup, images or HTML tags."""
    words = []
    for child in inline.children or []:
        if child.type in ("text", "code_inline", "text_special"):
            words.append(child.content)
        elif child.type in ("softbreak", "hardbreak"):
            words.append(" ")
    return "".join(words)


def anchors(markdown: str) -> set[str]:
    """Every fragment that resolves on a page: one per heading (``-1``, ``-2`` ... on
    repeats, as GitHub numbers them) and every explicit HTML id or name."""
    seen: dict[str, int] = {}
    explicit: set[str] = set()
    in_heading = False
    for token in _tokens(markdown):
        if in_heading and token.type == "inline":
            base = name = slug(_heading_text(token).strip())
            while name in seen:
                seen[base] += 1
                name = f"{base}-{seen[base]}"
            seen[name] = 0
        explicit.update(v for name, v in _html_attributes(token) if name in ("id", "name"))
        in_heading = token.type == "heading_open"
    return set(seen) | explicit


def destinations(markdown: str) -> list[str]:
    """The destination of every link and image a reader could follow, written in
    Markdown or in HTML."""
    attributes = {"link_open": "href", "image": "src"}
    found: list[str] = []
    for token in _tokens(markdown):
        if token.type in attributes:
            href = token.attrGet(attributes[token.type])
            if href is not None:
                found.append(str(href).strip())
        found.extend(
            v.strip() for name, v in _html_attributes(token) if name in ("href", "src")
        )
    return found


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
            shown = unquote(link)
            if not target_path.exists():
                problems.append(f"{path}: ({shown}) — target file not found")
                continue
            line_number = "plain=1" in query and re.fullmatch(r"L\d+(?:-L\d+)?", fragment)
            page = target_path.is_file() and target_path.suffix.lower() in (".md", ".markdown")
            if line_number or not fragment or not page:
                continue
            if target_path not in cached:
                cached[target_path] = anchors(target_path.read_text(encoding="utf-8"))
            if fragment not in cached[target_path]:
                problems.append(f"{path}: ({shown}) — anchor #{fragment} matches no heading")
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
