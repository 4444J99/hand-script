"""Paper sizes for the printable sheets, and a static print-quality check.

Every sheet is written for A4 by default. `apply` rewrites a rendered page's
`@page` rule for US Letter (or back to A4), so each sheet command can take
`--paper letter|a4`. The workbook lays out its own pages per paper and is left
alone by `apply`.

`audit` checks a rendered page against a paper without a browser, from its CSS
and HTML structure:

- the `@page` rule: one rule, the paper's size, margins of at least `MIN_MARGIN`;
- widths: no element, SVG or non-wrapping flex row wider than the printable width;
- heights: no element taller than the printable height, and every fixed-height
  block kept whole at a page break (`break-inside: avoid` on it or an ancestor);
- fonts: every `font-family` ends in a generic family, and every run of text in a
  script outside Latin, Greek and Cyrillic is set in a stack that names a font
  covering that script (`SCRIPT_FONTS`), so it falls back to a real face rather
  than to whatever the system finds.

`lines_per_page` and `cells_per_page` give the capacity of the ruled copy sheet
and the letter sheet on each paper.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from html.parser import HTMLParser

MIN_MARGIN = 10.0  # mm: clear of the unprintable edge of common printers
GENERIC = frozenset(
    {"serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui", "ui-serif"}
)


@dataclass(frozen=True)
class Paper:
    """A sheet paper size with equal margins, in millimetres."""

    id: str
    name: str
    css: str  # the CSS `size` keyword
    width: float
    height: float
    margin: float

    @property
    def content_width(self) -> float:
        return self.width - 2 * self.margin

    @property
    def content_height(self) -> float:
        return self.height - 2 * self.margin

    def page_rule(self) -> str:
        return f"@page {{ size: {self.css}; margin: {_num(self.margin)}mm; }}"


PAPERS: dict[str, Paper] = {
    "a4": Paper("a4", "A4", "A4", 210.0, 297.0, 12.0),
    "letter": Paper("letter", "US Letter", "letter", 215.9, 279.4, 12.7),
}
DEFAULT = "a4"
SIZE_KEYWORDS = {"a4": (210.0, 297.0), "letter": (215.9, 279.4)}


def _num(v: float) -> str:
    return f"{v:g}"


def get(paper: str | Paper) -> Paper:
    """The `Paper` for an id ('a4', 'letter') or a `Paper`.

    Raises:
        KeyError: For an unknown paper id.
    """
    if isinstance(paper, Paper):
        return paper
    try:
        return PAPERS[paper]
    except KeyError:
        raise KeyError(f"unknown paper {paper!r}; choose from {', '.join(PAPERS)}") from None


def lines_per_page(paper: str | Paper, line_mm: float = 16.0) -> int:
    """Ruled lines of `line_mm` that fit on one printed page."""
    return int(get(paper).content_height // line_mm)


def cells_per_page(paper: str | Paper, row_mm: float = 14.0, per_row: int = 10) -> int:
    """Written letter cells per page: rows of `row_mm`, `per_row` written cells each."""
    return int(get(paper).content_height // row_mm) * per_row


_PAGE_RULE = re.compile(r"@page\s*\{[^{}]*\}")


def apply(html: str, paper: str | Paper) -> str:
    """The page with its plain `@page` rule set to `paper` (added if missing).

    `@page :left` / `:right` rules (the workbook's mirrored margins) are left as
    they are: the workbook renders each paper itself.
    """
    p = get(paper)
    if "@page :left" in html or "@page :right" in html:
        return html
    if _PAGE_RULE.search(html):
        return _PAGE_RULE.sub(lambda _m: p.page_rule(), html, count=1)
    return html.replace("<style>", f"<style>{p.page_rule()}\n", 1)


# --- fonts ----------------------------------------------------------------------------

# Font families known to cover each script, by the script key `script_of` returns.
# Noto first (installable everywhere), then the system faces the data files name.
SCRIPT_FONTS: dict[str, tuple[str, ...]] = {
    "arabic": ("Noto Naskh Arabic", "Noto Sans Arabic", "Geeza Pro", "Al Bayan"),
    "hebrew": ("Noto Serif Hebrew", "Noto Sans Hebrew", "Arial Hebrew"),
    "syriac": ("Noto Sans Syriac", "Noto Sans Syriac Estrangela", "Estrangelo Edessa"),
    "devanagari": (
        "Noto Serif Devanagari",
        "Noto Sans Devanagari",
        "Devanagari MT",
        "Kohinoor Devanagari",
    ),
    "bengali": ("Noto Serif Bengali", "Noto Sans Bengali", "Kohinoor Bangla", "Vrinda"),
    "tamil": ("Noto Serif Tamil", "Noto Sans Tamil", "Tamil Sangam MN", "Latha"),
    "thai": ("Noto Serif Thai", "Noto Sans Thai", "Thonburi", "Tahoma"),
    "tibetan": ("Noto Serif Tibetan", "Noto Sans Tibetan", "Jomolhari", "Microsoft Himalaya"),
    "ethiopic": ("Noto Serif Ethiopic", "Noto Sans Ethiopic", "Abyssinica SIL", "Nyala"),
    "georgian": ("Noto Serif Georgian", "Noto Sans Georgian", "Sylfaen"),
    "armenian": ("Noto Serif Armenian", "Noto Sans Armenian", "Sylfaen"),
    "cherokee": ("Noto Sans Cherokee", "Plantagenet Cherokee"),
    "phoenician": ("Noto Sans Phoenician", "Segoe UI Historic"),
    "runic": ("Noto Sans Runic", "Segoe UI Historic"),
    "ogham": ("Noto Sans Ogham", "Segoe UI Historic"),
    "coptic": ("Noto Sans Coptic", "Antinoou"),
    "han": (
        "Noto Serif CJK SC",
        "Noto Serif CJK JP",
        "Noto Sans CJK SC",
        "Noto Sans CJK JP",
        "Noto Serif SC",
        "Songti SC",
        "SimSun",
        "Hiragino Mincho ProN",
    ),
    "kana": (
        "Noto Serif CJK JP",
        "Noto Sans CJK JP",
        "Noto Serif JP",
        "Hiragino Mincho ProN",
        "Hiragino Sans",
    ),
    "hangul": (
        "Noto Serif CJK KR",
        "Noto Sans CJK KR",
        "Noto Serif KR",
        "Nanum Myeongjo",
        "Batang",
        "Apple SD Gothic Neo",
    ),
}

# One family per script, in a fixed order: appended to a page's body font so that
# text in any script falls back to a face that has it.
FALLBACK_FONTS = (
    "'Noto Serif','Noto Naskh Arabic','Noto Serif Hebrew','Noto Sans Syriac',"
    "'Noto Serif Devanagari','Noto Serif Bengali','Noto Serif Tamil','Noto Serif Thai',"
    "'Noto Serif Tibetan','Noto Serif Ethiopic','Noto Serif Georgian','Noto Serif Armenian',"
    "'Noto Sans Cherokee','Noto Sans Phoenician','Noto Sans Runic','Noto Sans Ogham',"
    "'Noto Sans Coptic','Noto Serif CJK JP','Noto Serif CJK SC','Noto Serif CJK KR',"
    "'Noto Serif JP','Noto Serif SC','Noto Serif KR','Noto Sans Symbols 2','Noto Sans Tifinagh',"
    "'Noto Sans Glagolitic'"
)

# The browser sets code, kbd, samp and pre in its own `monospace`, which no shipped face
# answers to: every page sets them in a monospace stack ending in Noto Sans Mono.
MONO_FONTS = '"SFMono-Regular", Consolas, "Liberation Mono", "Noto Sans Mono", monospace'
MONO_RULE = f"code, kbd, samp, pre, tt {{ font-family: {MONO_FONTS}; }}"


def page_css(css: str) -> str:
    """A page stylesheet with `FALLBACK_FONTS` filled in and the monospace rule added."""
    return css.replace("FALLBACK_FONTS", FALLBACK_FONTS) + "\n" + MONO_RULE + "\n"


_PREFIX_SCRIPT = (
    ("ARABIC", "arabic"),
    ("HEBREW", "hebrew"),
    ("SYRIAC", "syriac"),
    ("DEVANAGARI", "devanagari"),
    ("VEDIC", "devanagari"),
    ("BENGALI", "bengali"),
    ("TAMIL", "tamil"),
    ("THAI", "thai"),
    ("TIBETAN", "tibetan"),
    ("ETHIOPIC", "ethiopic"),
    ("GEORGIAN", "georgian"),
    ("ARMENIAN", "armenian"),
    ("CHEROKEE", "cherokee"),
    ("PHOENICIAN", "phoenician"),
    ("RUNIC", "runic"),
    ("OGHAM", "ogham"),
    ("COPTIC", "coptic"),
    ("CJK", "han"),
    ("KANGXI", "han"),
    ("IDEOGRAPHIC", "han"),
    ("HIRAGANA", "kana"),
    ("KATAKANA", "kana"),
    ("HANGUL", "hangul"),
)


# Shared by several scripts (Unicode Script=Common with script extensions): the tatweel
# joins Syriac as well as Arabic; the dandas end sentences in Bengali as in Devanagari.
SHARED = frozenset("\u0640\u0964\u0965")


def script_of(ch: str) -> str | None:
    """The `SCRIPT_FONTS` key of a character, or None (Latin, Greek, Cyrillic, shared)."""
    if ch in SHARED:
        return None
    name = unicodedata.name(ch, "")
    for prefix, key in _PREFIX_SCRIPT:
        if name.startswith(prefix):
            return key
    return None


def families(stack: str) -> list[str]:
    """The family names of a CSS `font-family` value, unquoted."""
    return [f.strip().strip("'\"").strip() for f in stack.split(",") if f.strip()]


# --- CSS and HTML parsing for the audit -----------------------------------------------

_UNITS = {"mm": 1.0, "cm": 10.0, "in": 25.4, "pt": 25.4 / 72, "px": 25.4 / 96, "pc": 25.4 / 6}


def length_mm(value: str) -> float | None:
    """A CSS length in millimetres, or None if it is not an absolute length."""
    m = re.fullmatch(r"\s*(-?[\d.]+)(mm|cm|in|pt|px|pc)\s*", value or "")
    return float(m.group(1)) * _UNITS[m.group(2)] if m else None


def _decls(body: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for part in body.split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
<<<<<<< HEAD
            key = k.strip().lower()
            if key == "font":
                out.pop("font-family", None)
            out[key] = v.strip()
||||||| 209f380
            out[k.strip().lower()] = v.strip()
=======
            key = k.strip().lower()
            value = v.strip()
            out[key] = value
            if key == "font":
                # `font: inherit` (or `unset`, which inherits for fonts) resets the
                # family as well: the parent's stack applies, not an earlier value.
                if value.lower() in ("inherit", "unset"):
                    out["font-family"] = "inherit"
                    continue
                family = _font_shorthand_family(value)
                if family is not None:
                    out["font-family"] = family
>>>>>>> origin/main
    return out


def _font_shorthand_family(value: str) -> str | None:
    """Return the family portion of a CSS ``font`` shorthand.

    The family begins after the required size and optional ``/ line-height``.
    Global and system-font keywords have no family list to expose.
    """
    keywords = "xx-small|x-small|small|medium|large|x-large|xx-large|xxx-large|larger|smaller"
    size = rf"(?:{keywords}|[\d.]+(?:%|[a-zA-Z]+))"
    match = re.search(rf"(?:^|\s){size}(?:\s*/\s*[^\s]+)?\s+(.+)$", value, re.I)
    return match.group(1).strip() if match else None


_Compound = tuple[str | None, frozenset[str], frozenset[str], tuple[str, ...]]


def _compound(text: str) -> _Compound | None:
    m = _COMPOUND.match(text)
    if not m or not text:
        return None
    tag = m.group(1) if m.group(1) not in (None, "*") else None
    parts = re.findall(r"([.#])([\w-]+)", m.group(2))
    classes = frozenset(n for k, n in parts if k == ".")
    ids = frozenset(n for k, n in parts if k == "#")
    attrs = tuple(a.strip() for a in re.findall(r"\[([^\]=]+)", m.group(2)))
    return (tag, classes, ids, attrs)


def _compound_matches(node: _Node, c: _Compound) -> bool:
    tag, cls, ids, attrs = c
    if tag is not None and tag != node.tag:
        return False
    if not cls <= node.classes:
        return False
    if ids and node.attrs.get("id") not in ids:
        return False
    return all(a in node.attrs for a in attrs)


@dataclass
class _Rule:
    selectors: list[str]
    decls: dict[str, str]
    # Each selector as its compounds right to left, each with the combinator that
    # links it to the next one leftwards (" " descendant, ">" child).
    compiled: list[list[tuple[_Compound, str]]] | None = None

    def compile(self) -> None:
        """Pre-parse each selector; pseudo-classes and sibling combinators never match."""
        self.compiled = []
        for selector in self.selectors:
            sel = re.sub(r"\s*>\s*", " > ", selector.strip())
            if ":" in sel or "+" in sel or "~" in sel:
                continue
            tokens = sel.split()
            chain: list[tuple[_Compound, str]] = []
            combinator = " "
            ok = True
            for tok in reversed(tokens):
                if tok == ">":
                    combinator = ">"
                    continue
                c = _compound(tok)
                if c is None:
                    ok = False
                    break
                if chain:
                    chain[-1] = (chain[-1][0], combinator)
                chain.append((c, " "))
                combinator = " "
            if ok and chain:
                self.compiled.append(chain)

    def matches(self, node: _Node) -> bool:
        if self.compiled is None:
            self.compile()
        return any(_chain_matches(node, chain) for chain in self.compiled or ())

<<<<<<< HEAD
    def specificity(self, node: _Node) -> tuple[int, int, int] | None:
        """The greatest specificity among this rule's selectors matching ``node``."""
        if self.compiled is None:
            self.compile()
        matching = [chain for chain in self.compiled or () if _chain_matches(node, chain)]
        if not matching:
            return None
        return max(
            (
                sum(len(compound[2]) for compound, _ in chain),
                sum(len(compound[1]) + len(compound[3]) for compound, _ in chain),
                sum(compound[0] is not None for compound, _ in chain),
            )
            for chain in matching
        )

||||||| 209f380
=======
    def specificity(self, node: _Node) -> tuple[int, int, int] | None:
        """Highest specificity among this rule's selectors that match ``node``."""
        if self.compiled is None:
            self.compile()
        matches = [chain for chain in self.compiled or () if _chain_matches(node, chain)]
        if not matches:
            return None
        return max(
            (
                sum(len(compound[2]) for compound, _ in chain),
                sum(len(compound[1]) + len(compound[3]) for compound, _ in chain),
                sum(compound[0] is not None for compound, _ in chain),
            )
            for chain in matches
        )

>>>>>>> origin/main

def _chain_matches(node: _Node, chain: list[tuple[_Compound, str]]) -> bool:
    """Whether `node` matches a selector chain (right-most compound first)."""
    (first, combinator), rest = chain[0], chain[1:]
    if not _compound_matches(node, first):
        return False
    if not rest:
        return True
    cur = node.parent
    if combinator == ">":
        return cur is not None and cur.tag != "#root" and _chain_matches(cur, rest)
    while cur is not None and cur.tag != "#root":
        if _chain_matches(cur, rest):
            return True
        cur = cur.parent
    return False


def _parse_css(css: str) -> tuple[list[_Rule], list[tuple[str, dict[str, str]]]]:
    """Style rules and `@page` rules (`(prelude, decls)`) of a stylesheet."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    rules: list[_Rule] = []
    pages: list[tuple[str, dict[str, str]]] = []
    i = 0
    while i < len(css):
        open_ = css.find("{", i)
        if open_ < 0:
            break
        prelude = css[i:open_].strip()
        if prelude.startswith("@media") or prelude.startswith("@supports"):
            depth, j = 1, open_ + 1
            while j < len(css) and depth:
                depth += {"{": 1, "}": -1}.get(css[j], 0)
                j += 1
            if "print" in prelude or "@supports" in prelude:
                inner, inner_pages = _parse_css(css[open_ + 1 : j - 1])
                rules += inner
                pages += inner_pages
            i = j
            continue
        close = css.find("}", open_)
        body = css[open_ + 1 : close]
        if prelude.startswith("@page"):
            pages.append((prelude, _decls(body)))
        elif not prelude.startswith("@"):
            rules.append(_Rule([s.strip() for s in prelude.split(",")], _decls(body)))
        i = close + 1
    return rules, pages


@dataclass
class _Node:
    tag: str
    attrs: dict[str, str]
    parent: _Node | None
    children: list[_Node]
    text: str = ""
    style: dict[str, str] | None = None

    @property
    def classes(self) -> set[str]:
        return set(self.attrs.get("class", "").split())


_VOID = frozenset({"meta", "br", "img", "input", "link", "hr", "col", "wbr", "source"})


class _Tree(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = _Node("#root", {}, None, [])
        self.cur = self.root
        self.css: list[str] = []
        self._in_style = False

    def handle_starttag(self, tag, attrs) -> None:
        node = _Node(tag, {k: v or "" for k, v in attrs}, self.cur, [])
        self.cur.children.append(node)
        if tag == "style":
            self._in_style = True
        if tag not in _VOID:
            self.cur = node

    def handle_startendtag(self, tag, attrs) -> None:
        self.cur.children.append(_Node(tag, {k: v or "" for k, v in attrs}, self.cur, []))

    def handle_endtag(self, tag) -> None:
        if tag == "style":
            self._in_style = False
        node = self.cur
        while node is not self.root and node.tag != tag:
            node = node.parent  # type: ignore[assignment]
        if node is not self.root:
            self.cur = node.parent  # type: ignore[assignment]

    def handle_data(self, data) -> None:
        if self._in_style:
            self.css.append(data)
        elif data.strip():
            self.cur.children.append(_Node("#text", {}, self.cur, [], text=data))


_COMPOUND = re.compile(r"^([a-zA-Z][\w-]*|\*)?((?:[.#][\w-]+|\[[^\]]+\])*)$")


def _style_tree(root: _Node, rules: list[_Rule]) -> None:
    stack = list(root.children)
    while stack:
        node = stack.pop()
        if node.tag == "#text":
            continue
        style: dict[str, str] = {}
<<<<<<< HEAD
        priorities: dict[str, tuple[tuple[int, int, int], int]] = {}
        for order, rule in enumerate(rules):
            specificity = rule.specificity(node)
            if specificity is None:
                continue
            priority = (specificity, order)
            if "font" in rule.decls and priority >= priorities.get(
                "font-family", ((-1, -1, -1), -1)
            ):
                style.pop("font-family", None)
                priorities["font-family"] = priority
            for prop, value in rule.decls.items():
                if priority >= priorities.get(prop, ((-1, -1, -1), -1)):
                    style[prop] = value
                    priorities[prop] = priority
||||||| 209f380
        for rule in rules:
            if rule.matches(node):
                style.update(rule.decls)
=======
        priority: dict[str, tuple[tuple[int, int, int], int]] = {}
        for order, rule in enumerate(rules):
            specificity = rule.specificity(node)
            if specificity is None:
                continue
            for prop, value in rule.decls.items():
                candidate = (specificity, order)
                if candidate >= priority.get(prop, ((-1, -1, -1), -1)):
                    style[prop] = value
                    priority[prop] = candidate
>>>>>>> origin/main
        if "font-family" in node.attrs:  # SVG presentation attribute
<<<<<<< HEAD
            style["font-family"] = node.attrs["font-family"]
        inline = _decls(node.attrs.get("style", ""))
        if "font" in inline:
            style.pop("font-family", None)
        style.update(inline)
||||||| 209f380
            style["font-family"] = node.attrs["font-family"]
        style.update(_decls(node.attrs.get("style", "")))
=======
            candidate = ((0, 0, 0), len(rules))
            if candidate >= priority.get("font-family", ((-1, -1, -1), -1)):
                style["font-family"] = node.attrs["font-family"]
        inline = _decls(node.attrs.get("style", ""))
        for prop, value in inline.items():
            style[prop] = value
>>>>>>> origin/main
        node.style = style
        stack.extend(node.children)


def _walk(node: _Node):
    yield node
    for child in node.children:
        yield from _walk(child)


def _inherited(node: _Node, prop: str) -> str | None:
    cur: _Node | None = node
    while cur is not None:
        if cur.style and prop in cur.style and cur.style[prop].strip().lower() != "inherit":
            return cur.style[prop]
        cur = cur.parent
    return None


def _avoids_break(node: _Node, height: float) -> bool:
    """Whether the node or an ancestor is kept whole: it avoids breaks inside, or it is a
    page box (a fixed height that fits the page, with a forced page break after it)."""
    cur: _Node | None = node
    while cur is not None:
        s = cur.style or {}
        if "avoid" in s.get("break-inside", "") or "avoid" in s.get("page-break-inside", ""):
            return True
        forced = s.get("break-after", "") in ("page", "always") or s.get(
            "page-break-after", ""
        ) in ("always",)
        h = length_mm(s.get("height", ""))
        if forced and h is not None and h <= height + 0.05:
            return True
        cur = cur.parent
    return False


_MONOLITHIC = frozenset({"svg", "img", "td", "th", "tr", "span", "b", "i", "a", "bdi"})


def _intrinsic_width(node: _Node) -> float | None:
    s = node.style or {}
    for key in ("width", "min-width", "flex-basis"):
        w = length_mm(s.get(key, ""))
        if w is not None:
            return w
    if node.tag == "svg":
        return length_mm(node.attrs.get("width", ""))
    if _is_flex_row(s):
        items = [c for c in node.children if c.tag != "#text"]
        known = [w for w in map(_intrinsic_width, items) if w is not None]
        if not known:
            return None
        gap_value = s.get("column-gap") or (s.get("gap", "").split() or [""])[-1]
        gap = length_mm(gap_value) or 0.0
        return sum(known) + gap * max(len(items) - 1, 0)
    return None


def _is_flex_row(style: dict[str, str]) -> bool:
    return (
        style.get("display") == "flex"
        and "column" not in style.get("flex-direction", "")
        and "wrap" not in style.get("flex-wrap", "")
        and "wrap" not in style.get("flex-flow", "")
    )


def _page_problems(pages: list[tuple[str, dict[str, str]]], p: Paper) -> list[str]:
    plain = [d for prelude, d in pages if prelude.strip() == "@page"]
    if len(plain) != 1:
        return [f"expected one @page rule, found {len(plain)}"]
    problems = []
    size = plain[0].get("size", "").lower().split()
    want = (p.width, p.height)
    got = None
    if size and size[0] in SIZE_KEYWORDS:
        got = SIZE_KEYWORDS[size[0]]
    elif len(size) >= 2:
        w, h = length_mm(size[0]), length_mm(size[1])
        got = (w, h) if w is not None and h is not None else None
    if got is None or abs(got[0] - want[0]) > 0.5 or abs(got[1] - want[1]) > 0.5:
        problems.append(f"@page size {' '.join(size) or '(none)'} is not {p.name}")
    for prelude, d in pages:
        if not d.get("margin") or min(_margins(d)) < MIN_MARGIN:
            problems.append(f"{prelude} margin {d.get('margin', '(none)')!r} under {MIN_MARGIN}mm")
    return problems


def _margins(decls: dict[str, str]) -> tuple[float, float, float, float]:
    """Top, right, bottom and left margins of an `@page` rule, in mm (0 if unknown)."""
    vals = [length_mm(x) or 0.0 for x in decls.get("margin", "").split()][:4]
    if not vals:
        vals = [0.0]
    top, right, bottom, left = {
        1: lambda v: (v[0], v[0], v[0], v[0]),
        2: lambda v: (v[0], v[1], v[0], v[1]),
        3: lambda v: (v[0], v[1], v[2], v[1]),
        4: lambda v: (v[0], v[1], v[2], v[3]),
    }[len(vals)](vals)
    sides = []
    for side, value in zip(
        ("top", "right", "bottom", "left"), (top, right, bottom, left), strict=True
    ):
        own = length_mm(decls.get(f"margin-{side}", ""))
        sides.append(own if own is not None else value)
    return (sides[0], sides[1], sides[2], sides[3])


def audit(html: str, paper: str | Paper) -> list[str]:
    """Every print-layout problem of a rendered page on `paper`; empty when it is sound."""
    p = get(paper)
    tree = _Tree()
    tree.feed(html)
    rules, pages = _parse_css("\n".join(tree.css))
    problems = _page_problems(pages, p)
    # The printable area left by the declared margins (the workbook's mirrored
    # :left / :right rules included): the largest margins limit it.
    width, height = p.content_width, p.content_height
    for _prelude, d in pages:
        top, right, bottom, left = _margins(d)
        width = min(width, p.width - left - right)
        height = min(height, p.height - top - bottom)
    _style_tree(tree.root, rules)
    seen: set[str] = set()

    def report(msg: str) -> None:
        if msg not in seen:
            seen.add(msg)
            problems.append(msg)

    for node in _walk(tree.root):
        if node.tag in ("#root", "#text", "style", "head", "title", "meta", "script"):
            if node.tag == "#text":
                _check_text(node, report)
            continue
        s = node.style or {}
        label = node.tag + "".join(f".{c}" for c in sorted(node.classes))
        if "font-family" in s:
            family = _inherited(node, "font-family")
            if family is not None:
                fams = families(family)
                if not fams or fams[-1].lower() not in GENERIC:
                    report(f"{label}: font-family {family!r} ends without a generic family")
        w = _intrinsic_width(node)
        if w is not None and w > width + 0.05:
            report(f"{label}: {w:.1f}mm wide, over the {width:.1f}mm printable width")
        h = length_mm(s.get("height", "")) if node.tag != "svg" else None
        if node.tag == "svg":
            h = length_mm(node.attrs.get("height", ""))
        if h is not None and h > height + 0.05:
            report(f"{label}: {h:.1f}mm tall, over the {height:.1f}mm printable height")
        if (
            h is not None
            and node.tag not in _MONOLITHIC
            and "inline" not in s.get("display", "")
            and not _avoids_break(node, height)
        ):
            report(f"{label}: fixed-height block can be cut at a page break")
    return problems


def _check_text(node: _Node, report) -> None:
    parent = node.parent
    needed = {k for k in map(script_of, node.text) if k}
    if not needed or parent is None:
        return
    stack = _inherited(parent, "font-family") or ""
    have = {f.lower() for f in families(stack)}
    for key in sorted(needed):
        if not have & {f.lower() for f in SCRIPT_FONTS[key]}:
            label = parent.tag + "".join(f".{c}" for c in sorted(parent.classes))
            report(f"{label}: {key} text in a font stack with no {key} font")
