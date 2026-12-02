"""Shared test infrastructure: the expensive generation is done once per test process.

`site.pages(start)` renders every page the static site holds (every sheet of every
script, the workbooks, the daily pages, the reference charts): tens of seconds of work
that a few dozen tests across many files only read. It is a pure function of `start`
(the data files are read, nothing is written and nothing depends on the clock, the
environment or the working directory), so its result is kept here per `start` for the
whole test process (each pytest-xdist worker keeps its own), and every caller, inside
`hand_script` (`site.build_site`, `glyphs.check`, the `site` command) or in a test, gets
a fresh list of the same frozen `Page` objects.

Nothing in `src/` changes: the cache wraps the module attribute from the test side.
Tests that check determinism ("same input, same bytes") must still build twice, so
their second build is an independent computation made with the original function
(`uncached_site_pages`, also reachable as `site.pages.__wrapped__`).
"""

from __future__ import annotations

import contextlib
import functools
from collections.abc import Iterator
from datetime import date

from hand_script import site

_ORIGINAL_PAGES = site.pages
_PAGES: dict[date, tuple[site.Page, ...]] = {}


@functools.wraps(_ORIGINAL_PAGES)
def _cached_pages(start: date) -> list[site.Page]:
    if start not in _PAGES:
        _PAGES[start] = tuple(_ORIGINAL_PAGES(start))
    return list(_PAGES[start])


site.pages = _cached_pages


@contextlib.contextmanager
def uncached_site_pages() -> Iterator[None]:
    """Within the block, `site.pages` computes afresh (for the build-twice tests)."""
    cached = site.pages
    site.pages = _ORIGINAL_PAGES
    try:
        yield
    finally:
        site.pages = cached
