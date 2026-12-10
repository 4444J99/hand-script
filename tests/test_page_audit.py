"""Page audit: every generated page is a well-formed, offline, accessible HTML document.

Loads every page the static site builds (`site.pages`, built once per process by
`conftest.py`) and the output of the packet, report, next, review and today generators, and
checks each with `html.parser`: `<html lang>`, a non-empty `<title>`, a viewport meta, one
`<h1>`, heading levels that never skip down, balanced and nested tags, `<svg role="img">`
titles, `<img alt>`, unique ids and no network reference (so the site works offline).
A failure names the page, the rule and the element.
"""

from __future__ import annotations

import re
from datetime import date
from functools import cache
from html.parser import HTMLParser
from pathlib import Path

from hand_script import log, packet, report, review, scripts, sequencing, site, today

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_LOG = ROOT / "tests" / "fixtures" / "practice-log.jsonl"
START = date(2026, 12, 1)

VOID = frozenset(
    {
        *("area", "base", "br", "col", "embed", "hr", "img", "input"),
        *("link", "meta", "source", "track", "wbr", "param", "keygen"),
    }
)
# Elements whose end tag may be left out in HTML; none are exempted here, the generators
# write every end tag. SVG and MathML children are checked like any other element.
NETWORK = re.compile(r"""^\s*(?:https?:)?//""", re.IGNORECASE)
CSS_URL = re.compile(r"""url\(\s*['"]?\s*((?:https?:)?//[^'")\s]*)""", re.IGNORECASE)
CSS_IMPORT = re.compile(r"""@import\s+['"]?\s*((?:https?:)?//[^'";\s]*)""", re.IGNORECASE)

# Anchors that cite a source are links to the web on purpose, not resources the page loads:
# `<a href>` with a network URL is allowed (the rule covers src, link href and CSS url()).
LOADED_ATTRS = ("src", "srcset", "data", "poster", "action", "formaction")


class Audit(HTMLParser):
    """Collects the audit problems of one page, each naming the rule and the element."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.problems: list[str] = []
        self.stack: list[tuple[str, tuple[int, int]]] = []
        self.lang = ""
        self.title = ""
        self.viewport = False
        self.h1 = 0
        self.last_level = 0
        self.ids: dict[str, int] = {}
        self.in_title = False
        self.in_style = False
        self.svg: list[dict] = []
        self.has_html = False

    def fail(self, rule: str, element: str) -> None:
        line, col = self.getpos()
        self.problems.append(f"{rule}: {element} (line {line}, col {col})")

    # -- tags ------------------------------------------------------------------------

    def handle_startendtag(self, tag, attrs) -> None:
        self._open(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_starttag(self, tag, attrs) -> None:
        self._open(tag, attrs)

    def _open(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k: (v if v is not None else "") for k, v in attrs}
        shown = f"<{tag}" + "".join(f' {k}="{v[:40]}"' for k, v in a.items() if k == "id") + ">"
        if tag == "html":
            self.has_html = True
            self.lang = a.get("lang", "").strip()
        elif tag == "title" and not self.svg:
            self.in_title = True
        elif tag == "meta" and a.get("name", "").lower() == "viewport":
            self.viewport = bool(a.get("content", "").strip())
        elif tag == "style":
            self.in_style = True
        elif re.fullmatch(r"h[1-6]", tag):
            level = int(tag[1])
            if tag == "h1":
                self.h1 += 1
            if self.last_level and level > self.last_level + 1:
                self.fail("heading level skips", f"<{tag}> after <h{self.last_level}>")
            self.last_level = level
        elif tag == "img":
            if "alt" not in a:
                self.fail("img without alt", f"<img src={a.get('src', '')[:40]!r}>")
        elif tag == "svg":
            self.svg.append({"role": a.get("role", ""), "title": False, "depth": len(self.stack)})
        elif tag == "title" and self.svg:
            self.svg[-1]["title"] = True
        if "id" in a:
            self.ids[a["id"]] = self.ids.get(a["id"], 0) + 1
        for name in LOADED_ATTRS:
            if name in a and NETWORK.match(a[name]):
                self.fail("network reference", f'{shown} {name}="{a[name][:60]}"')
        if tag == "link" and NETWORK.match(a.get("href", "")):
            self.fail("network reference", f'<link href="{a["href"][:60]}">')
        for m in CSS_URL.finditer(a.get("style", "")):
            self.fail("network reference", f"{shown} style url({m.group(1)[:60]})")
        if tag not in VOID:
            self.stack.append((tag, self.getpos()))

    def handle_endtag(self, tag: str) -> None:
        if tag in VOID:
            return
        if not self.stack:
            self.fail("unbalanced tag", f"</{tag}> with nothing open")
            return
        top, pos = self.stack[-1]
        if top != tag:
            self.fail("tags not nested", f"</{tag}> closes <{top}> opened at line {pos[0]}")
            if any(t == tag for t, _ in self.stack):
                while self.stack and self.stack[-1][0] != tag:
                    self.stack.pop()
                self.stack.pop()
            return
        self.stack.pop()
        if tag == "title":
            self.in_title = False
        elif tag == "style":
            self.in_style = False
        elif tag == "svg":
            s = self.svg.pop()
            if s["role"] == "img" and not s["title"]:
                self.fail("svg role=img without title", '<svg role="img">')

    # -- text ------------------------------------------------------------------------

    def handle_data(self, data: str) -> None:
        if self.in_title and not self.svg:
            self.title += data
        if self.in_style:
            for m in CSS_URL.finditer(data):
                self.fail("network reference", f"<style> url({m.group(1)[:60]})")
            for m in CSS_IMPORT.finditer(data):
                self.fail("network reference", f"<style> @import {m.group(1)[:60]}")


def audit(html: str) -> list[str]:
    a = Audit()
    a.feed(html)
    a.close()
    out = list(a.problems)
    if not a.has_html:
        out.append("no <html> element: document")
    if not a.lang:
        out.append("html lang missing: <html>")
    if not a.title.strip():
        out.append("title empty or missing: <title>")
    if not a.viewport:
        out.append('viewport meta missing: <meta name="viewport">')
    if a.h1 != 1:
        out.append(f"h1 count is {a.h1}, expected 1: <h1>")
    for tag, pos in a.stack:
        out.append(f"unclosed tag: <{tag}> opened at line {pos[0]}")
    out += [f"duplicate id: id={i!r} used {n} times" for i, n in a.ids.items() if n > 1]
    return out


@cache
def pages() -> tuple[tuple[str, str], ...]:
    """(name, html) of every page the site builds and every other generator's page."""
    out = [(p.filename, p.html) for p in site.pages(START)]
    entries = log.read(FIXTURE_LOG)
    for sid in ("greek", "arabic", "hanzi"):
        out.append((f"packet-{sid}", packet.packet(scripts.load(sid), entries, START)))
    out.append(("report", report.render_report(report.build_report(entries, START))))
    out.append(("next", sequencing.render_next(sequencing.next_step(entries, START))))
    out.append(("review", review.review(START, 7)))
    out.append(("today", today.render_today(today.build_today(entries, START))))
    return tuple(out)


def test_every_generated_page_passes_the_audit() -> None:
    failures = [f"{name}: {p}" for name, html in pages() for p in audit(html)]
    assert failures == [], "\n".join(failures[:60]) + f"\n({len(failures)} problems)"


def test_the_audit_covers_the_site_and_every_other_generator() -> None:
    names = [n for n, _ in pages()]
    assert len(names) > 100
    assert {"report", "next", "review", "today", "packet-greek"} <= set(names)
    assert any(n.startswith("workbook") or "workbook" in n for n in names)


def _index_html() -> str:
    """The generated index page as text, from the same render the site build writes."""
    return site.render_index(site.pages(START), START)


def _css(html: str) -> str:
    match = re.search(r"<style>(.*?)</style>", html, re.S)
    assert match is not None, "page has no inline stylesheet"
    return match.group(1)


def _block(css: str, open_at: int) -> str:
    """The text inside the braces that open at ``open_at`` (index of "{"), brace-balanced."""
    depth = 0
    i = open_at
    while i < len(css):
        if css[i] == "{":
            depth += 1
        elif css[i] == "}":
            depth -= 1
            if depth == 0:
                return css[open_at + 1 : i]
        i += 1
    return ""


def _media_block(css: str, prelude: str) -> str:
    start = css.find(prelude + " {")
    assert start >= 0, f"no {prelude} block in the stylesheet"
    brace = css.find("{", start)
    return _block(css, brace)


def _decls(block: str, selector: str) -> str:
    start = block.find(selector + " {")
    assert start >= 0, f"no {selector!r} rule in the block"
    brace = block.find("{", start)
    return _block(block, brace)


def _prop(decls: str, name: str) -> str:
    match = re.search(rf"(?:^|;)\s*{name}:\s*([^;}}]+)", decls)
    assert match is not None, f"no {name} property in {decls!r}"
    return match.group(1).split("!")[0].strip()


def _luminance(hex_color: str) -> float:
    """Relative luminance of an sRGB colour (#fff or #111 style)."""
    hex_color = hex_color.lstrip("#").strip()
    if len(hex_color) == 3:
        hex_color = "".join(c * 2 for c in hex_color)
    channels = [int(hex_color[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(fg: str, bg: str) -> float:
    """WCAG contrast ratio of foreground text on a background."""
    darker, lighter = sorted((_luminance(fg), _luminance(bg)))
    return (lighter + 0.05) / (darker + 0.05)


DARK = "@media screen and (prefers-color-scheme: dark)"


def test_index_has_a_dark_screen_style() -> None:
    css = _css(_index_html())
    assert DARK in css
    dark_body = _decls(_media_block(css, DARK), "body")
    assert _prop(dark_body, "color") == "#e5e5e5"
    assert _prop(dark_body, "background") == "#111"


def test_index_dark_style_is_absent_from_print_media() -> None:
    css = _css(_index_html())
    print_body = _decls(_media_block(css, "@media print"), "body")
    assert _prop(print_body, "color") == "#111"
    assert _prop(print_body, "background") == "#fff"


def test_index_text_meets_wcag_aa_in_both_colour_schemes() -> None:
    css = _css(_index_html())
    light_body = _decls(css, "body")
    dark_body = _decls(_media_block(css, DARK), "body")
    for scheme, decls in (("light", light_body), ("dark", dark_body)):
        ratio = _contrast(_prop(decls, "color"), _prop(decls, "background"))
        assert ratio >= 4.5, f"{scheme} scheme body contrast {ratio:.2f}:1 is below 4.5:1"


def test_index_has_a_visible_focus_outline() -> None:
    css = _css(_index_html())
    assert ":focus-visible" in css
    focus = _decls(css, ":focus-visible")
    assert "outline" in focus
    # Light theme: the outline must reach 3:1 against the white page (WCAG 1.4.11).
    outline_colour = re.search(r"#[0-9a-fA-F]{6}", _prop(focus, "outline"))
    assert outline_colour is not None
    assert _contrast(outline_colour.group(0), "#fff") >= 3.0
    dark = _media_block(css, DARK)
    dark_outline = _prop(_decls(dark, ":focus-visible"), "outline-color")
    assert _contrast(dark_outline, "#111") >= 3.0


def test_index_dark_mode_recolours_filter_labels_and_result_count() -> None:
    css = _css(_index_html())
    dark = _media_block(css, DARK)
    colour = _prop(_decls(dark, ".facets label, #shown"), "color")
    assert _contrast(colour, "#111") >= 4.5


def test_every_sheet_dark_style_is_screen_only_and_inverts_the_whole_page() -> None:
    from hand_script import paper

    css = paper.page_css("body { color: #222; }")
    dark = _media_block(css, DARK)
    assert "filter: invert(1)" in _decls(dark, "html")
    assert "@media (prefers-color-scheme: dark)" not in css
    focus = _decls(css, ":focus-visible")
    outline_colour = re.search(r"#[0-9a-fA-F]{6}", _prop(focus, "outline"))
    assert outline_colour is not None
    assert _contrast(outline_colour.group(0), "#fff") >= 3.0
    assert "outline: none" in _decls(_media_block(css, "@media print"), ":focus-visible")
    # Applying the helper twice does not stack the rules.
    assert paper.page_css(css).count(DARK) == 1


def test_index_has_a_skip_to_content_link() -> None:
    html = _index_html()
    assert '<a href="#content" class="skip-link">Skip to content</a>' in html
    assert html.count('id="content"') == 1
    # Every page keeps unique ids; the audit runs on all pages, so this also
    # guards a second copy of the target slipping in elsewhere.
    for name, page_html in pages():
        assert page_html.count('id="content"') <= 1, name


# --- the audit itself: each rule fails on a page built to break it ---------------------

GOOD = (
    '<!doctype html><html lang="en"><head><meta charset="utf-8">'
    '<meta name="viewport" content="width=device-width,initial-scale=1">'
    "<title>T</title></head><body><h1>A</h1><h2>B</h2>{}</body></html>"
)


def _rules(body: str) -> list[str]:
    return audit(GOOD.format(body))


def test_audit_accepts_a_good_page() -> None:
    assert _rules('<p id="a">x</p><img src="a.png" alt=""><br>') == []


def test_audit_reports_each_rule() -> None:
    assert any("heading level skips" in p for p in _rules("<h4>x</h4>"))
    assert any("h1 count" in p for p in _rules("<h1>again</h1>"))
    assert any("without alt" in p for p in _rules('<img src="a.png">'))
    assert any("duplicate id" in p for p in _rules('<p id="a"></p><p id="a"></p>'))
    assert any("without title" in p for p in _rules('<svg role="img"><g></g></svg>'))
    assert _rules('<svg role="img"><title>t</title></svg>') == []
    assert any("network reference" in p for p in _rules('<img src="https://x.test/a.png" alt="">'))
    assert any(
        "network reference" in p for p in _rules('<link rel="stylesheet" href="//x.test/a.css">')
    )
    assert any(
        "network reference" in p
        for p in _rules("<style>a{background:url(http://x.test/a)}</style>")
    )
    assert any(
        "network reference" in p
        for p in _rules('<p style="background:url(https://x.test/a)">x</p>')
    )
    assert any("not nested" in p for p in _rules("<b><i>x</b></i>"))
    assert any("not nested" in p for p in _rules("<div>x"))
    assert any("unclosed" in p for p in audit('<html lang="en"><body><div>'))
    assert any("unbalanced" in p for p in audit("</div>"))
    # A cited-source link to the web is allowed: it is text for a person, not a load.
    assert _rules('<a href="https://example.org/source">source</a>') == []


def test_audit_reports_a_missing_document_head() -> None:
    bare = "<html><body><p>x</p></body></html>"
    found = " | ".join(audit(bare))
    assert "html lang missing" in found
    assert "title empty or missing" in found
    assert "viewport meta missing" in found
    assert "h1 count is 0" in found
