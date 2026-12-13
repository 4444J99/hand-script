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
# Whatever opens first wins: a fence shown in a comment is not a fence, and a
# "<!--" shown in code is not a comment. A code span never crosses a blank line, a
# list item, a heading or a fence, so a stray backtick cannot hide later links.
TOKEN_RE = re.compile(
    r"(?P<fenced>^ {0,3}(?:(?P<ticks>`{3,})[^`\n]*|(?P<tildes>~{3,})[^\n]*)$"
    r"(?s:.*?)(?:^ {0,3}(?:(?P=ticks)`*|(?P=tildes)~*)[ \t]*$|\Z))"
    r"|(?P<escape>\\[\\`<\[])"
    r"|(?P<comment><!--(?s:.*?)-->)"
    r"|(?P<span>(?<!`)(?P<run>`+)(?!`)"
    r"(?P<code>(?:(?!\n[ \t]*(?:\n|[-*+] |\d+[.)] |#{1,6} |```|~~~))(?s:.))+?)"
    r"(?<!`)(?P=run)(?!`))",
    re.M,
)
FRONT_MATTER_RE = re.compile(r"\A---\n(?s:.*?)\n---[ \t]*$", re.M)
LINK_END_RE = re.compile(r"(?:\s+" + _TITLE + r")?\s*\)")
HTML_ID_RE = re.compile(r"""<[a-zA-Z][^<>]*?\s(?:id|name)=["']([^"']+)["']""")
SCHEME_RE = re.compile(r"^(?:[a-zA-Z][a-zA-Z0-9+.-]*:|//)")


def _visible(markdown: str, spans: str | None = None) -> str:
    """``markdown`` without fenced code and comments. Code spans stay as written, or
    are replaced by ``spans``."""

    def replace(m: re.Match[str]) -> str:
        if m["fenced"] is not None or m["comment"] is not None:
            return ""
        if m["span"] is not None and spans is not None:
            return spans
        return m[0]

    return TOKEN_RE.sub(replace, markdown)


def _plain_heading(text: str) -> str:
    """The text a reader sees in a heading: link and emphasis markup removed, the
    contents of code spans kept as written."""
    parts: list[str] = []
    end = 0
    for m in TOKEN_RE.finditer(text):
        if m["span"] is not None:
            parts += [text[end : m.start()], m["code"]]
            end = m.end()
    parts.append(text[end:])  # prose and code alternate, starting and ending in prose
    for i in range(0, len(parts), 2):
        prose = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", parts[i])
        prose = re.sub(r"\[([^\]]*)\](?:\([^)]*\)|\[[^\]]*\])", r"\1", prose)
        prose = re.sub(r"</?[a-zA-Z][^<>]*>", "", prose)
        prose = re.sub(r"(?<!\w)(_{1,3})(?=\S)(.+?)(?<=\S)\1(?!\w)", r"\2", prose)
        parts[i] = html.unescape(prose)
    return "".join(parts)


def slug(text: str) -> str:
    """The heading id GitHub gives ``text``: lower case; letters, combining marks,
    numbers, hyphens and underscores kept; each space a hyphen. Combining marks
    matter here: without them a Devanagari or Tamil heading loses its vowels."""
    return "".join(
        "-" if c == " " else c
        for c in text.lower()
        if c in " -" or unicodedata.category(c)[0] in "LMN" or unicodedata.category(c) == "Pc"
    )


def _heading_titles(text: str) -> list[str]:
    """The source text of every heading: ``#`` headings, and paragraphs of one or
    more lines underlined with ``=`` or ``-``."""
    titles: list[str] = []
    paragraph: list[str] = []
    in_block = False  # a list, quote or table, whose lazy lines are not a paragraph
    for line in text.splitlines():
        atx = ATX_RE.match(line)
        if atx:
            titles.append(atx[1] or "")
        elif paragraph and SETEXT_RE.match(line):
            titles.append(" ".join(paragraph))
        elif line.strip() and (paragraph and line.startswith("    ")):
            paragraph.append(line.strip())
            continue
        elif line.strip() and not NOT_PARAGRAPH_RE.match(line):
            if not in_block:
                paragraph.append(line.strip())
            continue
        else:
            in_block = bool(line.strip()) and not line.startswith("    ")
            paragraph = []
            continue
        paragraph, in_block = [], False
    return titles


def anchors(markdown: str) -> set[str]:
    """Every fragment that resolves on a page: one per heading (``-1``, ``-2`` ... on
    repeats, as GitHub numbers them) and every explicit HTML id or name."""
    text = _visible(FRONT_MATTER_RE.sub("", markdown))
    seen: dict[str, int] = {}
    for title in _heading_titles(text):
        base = name = slug(_plain_heading(title.strip()))
        while name in seen:
            seen[base] += 1
            name = f"{base}-{seen[base]}"
        seen[name] = 0
    return set(seen) | set(HTML_ID_RE.findall(_visible(markdown, spans="")))


def _inline_destination(text: str, start: int) -> str | None:
    """The destination of the link whose ``](`` ends at ``start``, with any depth of
    balanced parentheses, or None if what follows is not a link."""
    i = start
    while i < len(text) and text[i] in " \t\n":
        i += 1
    if text.startswith("<", i):
        end = text.find(">", i)
        if end < 0 or "\n" in text[i:end]:
            return None
        destination, i = text[i + 1 : end], end + 1
    else:
        first, depth = i, 0
        while i < len(text) and not text[i].isspace() and (depth or text[i] != ")"):
            depth += {"(": 1, ")": -1}.get(text[i], 0)
            i += 2 if text[i] == "\\" else 1
        if depth:
            return None
        destination = text[first:i]
    return destination if LINK_END_RE.match(text, i) else None


def destinations(markdown: str) -> list[str]:
    """The destination of every link a reader could follow, titles left off. Inline
    links and images are found by their ``](`` so that a badge nested in a link,
    ``[![alt](image)](page)``, yields both."""
    text = _visible(markdown, spans="code")
    inline = (_inline_destination(text, m.end()) for m in re.finditer(r"\]\(", text))
    references = (d[1:-1] if d.startswith("<") else d for d in REF_RE.findall(text))
    return [d for d in inline if d is not None] + list(references)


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
