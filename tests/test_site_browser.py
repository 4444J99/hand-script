"""Browser smoke check of the generated static site, run in a real (headless) Chromium.

`test_site.py` and `test_page_audit.py` read the generated HTML as text; this file runs
it. It builds the site from a fixed date into a temporary folder, opens `index.html` over
`file:` and checks what a first-time visitor uses (docs/LAUNCH.md, "What a first-time
visitor sees"): the search box and each of the four Find-a-sheet filters narrow the list
and clearing them restores it, a URL hash sets the filters on load, a contents-page link
resolves, the Print controls are absent in print media, and no HTTP(S) request leaves the
site folder. Expected counts come from `site.tags` in Python, not from the page's script.

The check itself is `smoke(site_dir)`, which returns a list of failure messages; a test
that deliberately breaks the inline search script proves it fails clearly.

Tooling: `playwright` is a development dependency only (the `dev` extra, pinned in
`.github/constraints.txt`); the package keeps `dependencies = []`. Install the browser
once with `.venv/bin/playwright install chromium`, or point `HAND_SCRIPT_CHROMIUM` at an
existing Chromium binary. Without the module or the browser the
tests skip, unless `HAND_SCRIPT_REQUIRE_BROWSER=1` (set in CI), which makes that a failure.
"""

from __future__ import annotations

import functools
import json
import os
import re
import shutil
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from hand_script import site

START = date(2026, 12, 1)
REQUIRE = os.environ.get("HAND_SCRIPT_REQUIRE_BROWSER") == "1"
ALLOWED_SCHEMES = ("file:", "data:", "about:", "blob:")


def _missing(reason: str) -> None:
    if REQUIRE:
        pytest.fail(f"browser smoke check required but unavailable: {reason}")
    pytest.skip(reason)


@pytest.fixture(scope="module")
def browser() -> Iterator[Any]:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        _missing("playwright is not installed (pip install -e '.[dev]')")
    with sync_playwright() as pw:
        try:
            br = pw.chromium.launch(executable_path=os.environ.get("HAND_SCRIPT_CHROMIUM") or None)
        except Exception as exc:  # no browser binary: `playwright install chromium`
            _missing(f"chromium cannot start: {str(exc).splitlines()[0]}")
        yield br
        br.close()


@pytest.fixture(scope="module")
def site_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("browser-site") / "site"
    site.build_site(out, START)
    return out


@functools.cache
def _tags() -> tuple[site.Tags, ...]:
    return tuple(site.tags(p) for p in site.pages(START))


def _expected(script: str = "", exercise: str = "", stage: str = "") -> int:
    return sum(
        1
        for t in _tags()
        if (not script or script in t.scripts)
        and (not exercise or t.exercise == exercise)
        and (not stage or stage in t.stages)
    )


def _count_text(n: int) -> str:
    return f"{n} {'sheet' if n == 1 else 'sheets'}"


def _visible(page: Any) -> int:
    return int(page.eval_on_selector_all("li[data-file]:not([hidden])", "els => els.length"))


def _first_option(page: Any, select_id: str) -> str:
    values = page.eval_on_selector_all(
        f"#{select_id} option", "os => os.map(o => o.value).filter(Boolean)"
    )
    return str(values[0])


def _state(page: Any, expect: int, label: str, problems: list[str]) -> None:
    """The list shows `expect` sheets: the visible rows and the counter both say so."""
    seen, text = _visible(page), page.inner_text("#shown").strip()
    if seen != expect or text != _count_text(expect):
        problems.append(f"{label}: expected {expect} sheets, {seen} visible, counter {text!r}")


def smoke(site_dir: Path, browser: Any) -> list[str]:
    """Run every check against `site_dir/index.html`; return what failed (empty if none)."""
    problems: list[str] = []
    requests: list[str] = []
    errors: list[str] = []
    total = len(_tags())
    index = (site_dir / "index.html").as_uri()
    ctx = browser.new_context()
    ctx.route(re.compile(r"^https?://"), lambda route: route.abort())
    page = ctx.new_page()
    page.on("request", lambda r: requests.append(r.url))
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        page.goto(index)
        _state(page, total, "initial list", problems)

        def body_styles() -> dict[str, str]:
            return page.evaluate(
                "() => ({ bg: getComputedStyle(document.body).backgroundColor,"
                " fg: getComputedStyle(document.body).color })"
            )

        # A dark screen style exists and print never shows it.
        page.emulate_media(color_scheme="dark")
        dark = body_styles()
        if dark["bg"] != "rgb(17, 17, 17)" or dark["fg"] != "rgb(229, 229, 229)":
            problems.append(
                f"dark scheme body: {dark}, expected rgb(17, 17, 17) on rgb(229, 229, 229)"
            )
        page.emulate_media(color_scheme="light")
        light = body_styles()
        if light["bg"] != "rgb(255, 255, 255)" or light["fg"] != "rgb(17, 17, 17)":
            problems.append(
                f"light scheme body: {light}, expected rgb(255, 255, 255) on rgb(17, 17, 17)"
            )
        page.emulate_media(media="print", color_scheme="dark")
        printed = body_styles()
        if printed["bg"] != "rgb(255, 255, 255)" or printed["fg"] != "rgb(17, 17, 17)":
            problems.append(f"dark style shows in print media: {printed}")
        page.emulate_media(media="screen", color_scheme="light")

        # Keyboard focus: Tab reaches the skip link and it shows a visible outline.
        page.keyboard.press("Tab")
        skip = page.locator(".skip-link").first
        if not skip.is_visible():
            problems.append("skip link is not visible when focused")
        outline = page.evaluate(
            "(el) => getComputedStyle(el).outlineStyle + ' ' + getComputedStyle(el).outlineWidth",
            skip.element_handle(),
        )
        if "0px" in outline or outline.startswith("none"):
            problems.append(f"focused skip link has no visible outline: {outline}")
        # Activating the skip link moves focus to #content.
        page.keyboard.press("Enter")
        target = page.evaluate("document.activeElement ? document.activeElement.id : null")
        if target != "content":
            problems.append(f"skip link did not move focus to #content ({target!r})")

        # The search box narrows the list and clearing it restores it.
        page.fill("#q", "greek")
        narrowed = _visible(page)
        if not 0 < narrowed < total:
            problems.append(f"search 'greek': {narrowed} of {total} visible, expected a subset")
        page.fill("#q", "")
        _state(page, total, "search cleared", problems)

        # Each Find-a-sheet filter, alone: narrows to the expected sheets, then clears.
        script = _first_option(page, "f-script")
        exercise = _first_option(page, "f-exercise")
        stage = _first_option(page, "f-stage")
        for select_id, kwargs in (
            ("f-script", {"script": script}),
            ("f-exercise", {"exercise": exercise}),
            ("f-stage", {"stage": stage}),
        ):
            value = next(iter(kwargs.values()))
            page.select_option(f"#{select_id}", value)
            want = _expected(**kwargs)
            if not 0 < want < total:
                problems.append(f"{select_id}={value}: fixture expects {want} of {total}")
            _state(page, want, f"filter {select_id}={value}", problems)
            page.select_option(f"#{select_id}", "")
            _state(page, total, f"filter {select_id} cleared", problems)

        # The letter filter: a token of one sheet's letters, matched exactly as a word.
        letter = next((tok for t in _tags() for tok in _tokens(t)), "")
        if not letter:
            problems.append("no sheet has letter tokens to filter by")
        else:
            page.fill("#f-letter", letter)
            want_letter = sum(1 for t in _tags() if letter in _tokens(t))
            _state(page, want_letter, f"letter filter {letter!r}", problems)
            if not 0 < want_letter < total:
                problems.append(f"letter {letter!r}: fixture expects {want_letter} of {total}")
            page.fill("#f-letter", "")
            _state(page, total, "letter filter cleared", problems)

        # Filters combine, and a faceted view hides the by-script and by-kind listings.
        page.select_option("#f-script", script)
        page.select_option("#f-stage", stage)
        _state(page, _expected(script=script, stage=stage), "script + stage", problems)
        if page.is_visible("[data-listing]"):
            problems.append("faceted view still shows the by-script listings")
        page.select_option("#f-script", "")
        page.select_option("#f-stage", "")
        _state(page, total, "combined filters cleared", problems)

        # A deep link: the hash sets the filters before the first paint of the list.
        deep = ctx.new_page()
        deep.on("request", lambda r: requests.append(r.url))
        deep.goto(f"{index}#script={script}&stage={stage}")
        _state(deep, _expected(script=script, stage=stage), "hash filter", problems)
        got = (deep.input_value("#f-script"), deep.input_value("#f-stage"))
        if got != (script, stage):
            problems.append(f"hash filter: selects hold {got}, expected {(script, stage)}")
        deep.close()
        deep = ctx.new_page()
        deep.goto(f"{index}#q=greek")
        if deep.input_value("#q") != "greek" or not 0 < _visible(deep) < total:
            problems.append("hash q=greek did not set the search box and narrow the list")
        deep.close()

        # A contents-page link resolves to a real page that links back to the index.
        link = page.locator(".contents-links a").first
        target = link.get_attribute("href") or ""
        link.click()
        page.wait_for_load_state()
        if not page.url.endswith("/" + target) or not (site_dir / target).is_file():
            problems.append(f"contents link {target!r} landed on {page.url}")
        elif not page.inner_text("h1").strip():
            problems.append(f"contents page {target} has no heading")
        elif not page.is_visible(".hs-site-bar a[href='index.html']"):
            problems.append(f"contents page {target} has no visible Index link on screen")
        else:
            # Print controls: shown on screen, absent in print media.
            if not page.is_visible(".hs-site-bar button"):
                problems.append("Print button is not visible on screen")
            page.emulate_media(media="print")
            if page.is_visible(".hs-site-bar") or page.is_visible(".hs-site-bar button"):
                problems.append("Print controls are visible in print media")
            page.emulate_media(media="screen")
            page.goto(index)
            page.emulate_media(media="print")
            for sel in (".search", ".facets", "nav.toc"):
                if page.is_visible(sel):
                    problems.append(f"index {sel} is visible in print media")
    except Exception as exc:  # a missing element or a timeout is a failure, with its reason
        problems.append(f"browser check aborted: {str(exc).splitlines()[0]}")
    finally:
        ctx.close()
    problems += [f"page error: {e}" for e in errors]
    problems += [
        f"network request left the site folder: {u}"
        for u in requests
        if not u.startswith(ALLOWED_SCHEMES) or (u.startswith("file:") and not _inside(u, site_dir))
    ]
    return problems


def _tokens(t: site.Tags) -> list[str]:
    """Letter tokens usable as an exact filter word: single words, as the page matches them."""
    return [tok for letter in t.letters for tok in letter.tokens if tok and " " not in tok][:1]


def _inside(url: str, folder: Path) -> bool:
    from urllib.parse import unquote, urlparse

    path = Path(unquote(urlparse(url).path)).resolve()
    return path == folder.resolve() or folder.resolve() in path.parents


def test_site_works_in_a_real_browser(browser: Any, site_dir: Path) -> None:
    assert smoke(site_dir, browser) == []


def test_broken_inline_search_script_fails_clearly(
    browser: Any, site_dir: Path, tmp_path: Path
) -> None:
    broken = tmp_path / "site"
    shutil.copytree(site_dir, broken)
    index = broken / "index.html"
    html = index.read_text(encoding="utf-8")
    assert "el.hidden = !hit;" in html
    index.write_text(html.replace("el.hidden = !hit;", "el.hidden = false;"), encoding="utf-8")
    problems = smoke(broken, browser)
    assert problems, "a search script that hides nothing must fail the smoke check"
    assert any("search 'greek'" in p or "filter f-" in p for p in problems), problems


def test_script_error_and_syntax_error_are_reported(
    browser: Any, site_dir: Path, tmp_path: Path
) -> None:
    broken = tmp_path / "site"
    shutil.copytree(site_dir, broken)
    index = broken / "index.html"
    html = index.read_text(encoding="utf-8")
    index.write_text(html.replace("(function () {", "(function () { nope();", 1), encoding="utf-8")
    problems = smoke(broken, browser)
    assert any(p.startswith("page error:") for p in problems), problems


def test_a_network_request_fails_the_check(browser: Any, site_dir: Path, tmp_path: Path) -> None:
    leaky = tmp_path / "site"
    shutil.copytree(site_dir, leaky)
    index = leaky / "index.html"
    html = index.read_text(encoding="utf-8")
    index.write_text(
        html.replace("</body>", '<img src="https://example.invalid/x.png" alt=""></body>', 1),
        encoding="utf-8",
    )
    problems = smoke(leaky, browser)
    assert any(
        "network request left the site folder: https://example.invalid" in p for p in problems
    )


def test_print_controls_missing_from_the_stylesheet_fail(
    browser: Any, site_dir: Path, tmp_path: Path
) -> None:
    broken = tmp_path / "site"
    shutil.copytree(site_dir, broken)
    for path in broken.glob("*.html"):
        text = path.read_text(encoding="utf-8")
        path.write_text(
            text.replace("@media print{.hs-site-bar{display:none!important}}", ""), encoding="utf-8"
        )
    problems = smoke(broken, browser)
    assert any("Print controls are visible in print media" in p for p in problems), problems


# --- print to PDF: one sheet per page ------------------------------------------------
#
# The product is paper. `test_print_quality.py` checks the CSS by text; these tests print a
# fixed sample with Chromium (`page.pdf`, A4 and US Letter) and check what comes out: the
# page count, that no page is blank and that no text is clipped by a box too narrow for it.
# A workbook declares its own page count (`len(workbook.build(...))`); the loose sheets and
# the contents page declare none, so `fixtures/print-page-counts.json` holds the counts the
# browser prints, per paper (regenerate it with `PRINT_COUNTS_WRITE=1`, then review it).

PRINT_COUNTS = Path(__file__).parent / "fixtures" / "print-page-counts.json"
PRINT_SCRIPTS = ("arabic", "devanagari", "tibetan")  # right to left, and two with tall marks
PRINT_PAPERS = ("a4", "letter")
CLIP_TOLERANCE_PX = 2  # sub-pixel rounding and a glyph's side bearing, not clipped text

# Boxes whose content must not be larger than the box: any element with layout whose content
# is wider than itself, or taller than itself where its overflow is hidden (a box that
# scrolls on screen simply grows on paper). Hidden overflow is what clips the printed page.
_CLIPPED_JS = """() => [...document.querySelectorAll('body, body *')]
  .filter(e => e.clientWidth > 0 && (
    e.scrollWidth > e.clientWidth + %d ||
    (['hidden', 'clip'].includes(getComputedStyle(e).overflowY) &&
     e.scrollHeight > e.clientHeight + %d)))
  .map(e => `${e.tagName.toLowerCase()}.${e.className} ` +
    `${e.scrollWidth}x${e.scrollHeight}>${e.clientWidth}x${e.clientHeight}`)"""


def _print_sample() -> dict[str, dict[str, str]]:
    """The fixed sample, by paper: name -> HTML of one contents page, and per script the
    letter sheet, the copy-lines sheet and the workbook."""
    from hand_script import paper as paper_mod
    from hand_script import scripts, sheets, workbook

    pages = site.pages(START)
    contents = site.contents_pages(pages, START)
    first = next(p for p in contents if p.filename == "contents-arabic.html")
    sample: dict[str, dict[str, str]] = {}
    for paper in PRINT_PAPERS:
        one = {"contents": paper_mod.apply(first.html, paper)}
        for sid in PRINT_SCRIPTS:
            script = scripts.load(sid)
            one[f"letters-{sid}"] = paper_mod.apply(sheets.letter_sheet(script), paper)
            one[f"copy-{sid}"] = paper_mod.apply(sheets.copy_sheet(script), paper)
            one[f"workbook-{sid}"] = workbook.workbook(script, paper)
        sample[paper] = one
    return sample


def _declared(paper: str) -> dict[str, int]:
    """Page counts the generators declare: the workbooks'."""
    from hand_script import scripts, workbook

    return {
        f"workbook-{sid}": len(workbook.build(scripts.load(sid), workbook.PAPERS[paper]))
        for sid in PRINT_SCRIPTS
    }


def _pdf_pages(pdf: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page(?![a-z])", pdf))


def print_problems(browser: Any, name: str, html: str, tmp: Path, expect: int) -> list[str]:
    """Print `html` to PDF; return what is wrong with the result (empty if nothing)."""
    problems: list[str] = []
    file = tmp / f"{name}.html"
    file.write_text(html, encoding="utf-8")
    ctx = browser.new_context()
    ctx.route(re.compile(r"^https?://"), lambda route: route.abort())
    page = ctx.new_page()
    try:
        page.goto(file.as_uri())
        page.emulate_media(media="print")
        pdf = page.pdf(prefer_css_page_size=True, print_background=True)
        got = _pdf_pages(pdf)
        if got != expect:
            problems.append(f"{name}: printed {got} pages, expected {expect}")
        # A blank page prints as a page with no marks; a page with marks is larger than the
        # same page printed empty. Print each page alone and compare with an empty one.
        blank = _pdf_pages(page.pdf(prefer_css_page_size=True, page_ranges="1"))
        if blank != 1:
            problems.append(f"{name}: page_ranges=1 printed {blank} pages")
        sizes = [
            len(page.pdf(prefer_css_page_size=True, print_background=True, page_ranges=str(n)))
            for n in range(1, got + 1)
        ]
        empty = len(_empty_pdf(browser, html, tmp))
        for n, size in enumerate(sizes, 1):
            if size <= empty + 200:
                problems.append(f"{name}: page {n} of {got} is blank")
        for item in page.evaluate(_CLIPPED_JS % (CLIP_TOLERANCE_PX, CLIP_TOLERANCE_PX)):
            problems.append(f"{name}: text clipped: {item}")
    except Exception as exc:
        problems.append(f"{name}: print check aborted: {str(exc).splitlines()[0]}")
    finally:
        ctx.close()
    return problems


def _empty_pdf(browser: Any, html: str, tmp: Path) -> bytes:
    """One page printed with the same `@page` rules and no content at all."""
    head = html.split("</head>", 1)[0] + "</head><body></body></html>"
    file = tmp / "empty.html"
    file.write_text(head, encoding="utf-8")
    ctx = browser.new_context()
    try:
        page = ctx.new_page()
        page.goto(file.as_uri())
        page.emulate_media(media="print")
        return bytes(page.pdf(prefer_css_page_size=True, print_background=True))
    finally:
        ctx.close()


def _print_all(browser: Any, tmp: Path) -> tuple[list[str], dict[str, dict[str, int]]]:
    counts = json.loads(PRINT_COUNTS.read_text(encoding="utf-8")) if PRINT_COUNTS.is_file() else {}
    problems: list[str] = []
    printed: dict[str, dict[str, int]] = {}
    for paper, sample in _print_sample().items():
        declared = _declared(paper)
        printed[paper] = {}
        for name, html in sample.items():
            expect = declared.get(name, counts.get(paper, {}).get(name, 0))
            found = print_problems(browser, f"{name}-{paper}", html, tmp, expect)
            problems += found
            for p in found:
                m = re.search(r"printed (\d+) pages", p)
                if m:
                    printed[paper][name] = int(m.group(1))
            printed[paper].setdefault(name, expect)
    return problems, printed


def test_printed_pages_match_the_expected_count_and_nothing_is_clipped(
    browser: Any, tmp_path: Path
) -> None:
    problems, printed = _print_all(browser, tmp_path)
    if os.environ.get("PRINT_COUNTS_WRITE") == "1":
        loose = {
            paper: {k: v for k, v in sorted(names.items()) if not k.startswith("workbook-")}
            for paper, names in printed.items()
        }
        PRINT_COUNTS.write_text(json.dumps(loose, indent=2) + "\n", encoding="utf-8")
        pytest.skip("page counts written")
    assert problems == []


def test_fixture_counts_cover_every_loose_sheet_of_the_sample() -> None:
    counts = json.loads(PRINT_COUNTS.read_text(encoding="utf-8"))
    for paper, sample in _print_sample().items():
        loose = {k for k in sample if not k.startswith("workbook-")}
        assert set(counts[paper]) == loose
        assert all(isinstance(v, int) and v >= 1 for v in counts[paper].values())


def test_an_overflowing_box_and_a_wrong_count_fail_clearly(browser: Any, tmp_path: Path) -> None:
    html = (
        "<!doctype html><html><head><style>@page{size:A4;margin:12mm}"
        ".sheet{width:30mm;overflow:hidden;white-space:nowrap}</style></head>"
        '<body><div class="sheet">a long line of text that cannot fit in thirty millimetres'
        "</div></body></html>"
    )
    problems = print_problems(browser, "overflow", html, tmp_path, expect=2)
    assert any("printed 1 pages, expected 2" in p for p in problems), problems
    assert any("text clipped: div.sheet" in p for p in problems), problems


def test_a_vertically_overflowing_box_fails_clearly(browser: Any, tmp_path: Path) -> None:
    html = (
        "<!doctype html><html><head><style>@page{size:A4;margin:12mm}"
        ".tile{width:30mm;height:5mm;overflow:hidden}</style></head>"
        '<body><div class="tile">one two three four five six seven eight nine ten eleven'
        "</div></body></html>"
    )
    problems = print_problems(browser, "tall", html, tmp_path, expect=1)
    assert any("text clipped: div.tile" in p for p in problems), problems


def test_a_blank_page_is_reported(browser: Any, tmp_path: Path) -> None:
    html = (
        "<!doctype html><html><head><style>@page{size:A4;margin:12mm}"
        "p{break-after:page}</style></head><body><p>one</p><p></p><p>three</p></body></html>"
    )
    problems = print_problems(browser, "blank", html, tmp_path, expect=3)
    assert any("page 2 of 3 is blank" in p for p in problems), problems
