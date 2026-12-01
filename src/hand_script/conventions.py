"""Numerals, punctuation and dates for every alphabet data file.

`data/writing_conventions.json` (`hand-script.conventions/1`) holds one entry per
writing system, each covering one or more alphabet data files (Japanese covers
hiragana and katakana; Chinese covers the Hanzi and the Kangxi radicals). An entry
gives:

- ``numerals``: the native numeral system(s). Each one has signs with values, the
  rule for composing numbers, and worked examples. `number_value` recomputes every
  example from its signs, so an example whose written form does not add up fails
  `audit`.
- ``punctuation``: the marks, each with its Unicode character name(s), plus the
  spacing conventions and examples.
- ``dates``: how a date is written, with examples.
- ``sources``: the grammars, standards and editions the entry rests on.

This module also renders the printable sheet (`conventions_sheet`) and builds the
recall items the weekly packet drills (`drill_items`).
"""

from __future__ import annotations

import json
import unicodedata
from functools import cache
from html import escape
from importlib import resources
from typing import Any

EXPECTED_SCHEMA = "hand-script.conventions/1"
KINDS = frozenset({"positional", "additive", "multiplicative", "roman", "words"})
MARK_ROLES = frozenset({"marker", "thousands"})
BIG_UNIT = 10000  # multiplicative systems group by ten thousands (万, ፼)


class ConventionsError(ValueError):
    """Raised when `writing_conventions.json` is malformed or an example does not compute."""


def _str(d: dict, key: str, ctx: str) -> str:
    v = d.get(key)
    if not isinstance(v, str) or not v.strip():
        raise ConventionsError(f"{ctx}: missing or empty string '{key}'")
    return v


def _list(d: dict, key: str, ctx: str, *, empty_ok: bool = False) -> list:
    v = d.get(key)
    if not isinstance(v, list) or (not v and not empty_ok):
        raise ConventionsError(f"{ctx}: '{key}' must be a non-empty list")
    return v


def _validate_numeral_system(ns: dict, ctx: str) -> None:
    _str(ns, "system", ctx)
    kind = _str(ns, "kind", ctx)
    if kind not in KINDS:
        raise ConventionsError(f"{ctx}: unknown kind '{kind}'")
    _str(ns, "composition", ctx)
    glyphs = set()
    for i, s in enumerate(_list(ns, "signs", ctx)):
        sctx = f"{ctx}.signs[{i}]"
        g = _str(s, "glyph", sctx)
        if g in glyphs:
            raise ConventionsError(f"{sctx}: duplicate sign '{g}'")
        glyphs.add(g)
        if not isinstance(s.get("value"), int) or s["value"] < 0:
            raise ConventionsError(f"{sctx}: value must be a non-negative integer")
        _str(s, "name", sctx)
    for i, m in enumerate(ns.get("marks", [])):
        mctx = f"{ctx}.marks[{i}]"
        _str(m, "glyph", mctx)
        _str(m, "name", mctx)
        _str(m, "use", mctx)
        if m.get("role") not in MARK_ROLES:
            raise ConventionsError(f"{mctx}: role must be one of {sorted(MARK_ROLES)}")
    for i, ex in enumerate(_list(ns, "examples", ctx)):
        ectx = f"{ctx}.examples[{i}]"
        _str(ex, "written", ectx)
        _str(ex, "how", ectx)
        if not isinstance(ex.get("value"), int):
            raise ConventionsError(f"{ectx}: value must be an integer")


def parse(raw: dict[str, Any]) -> dict:
    """Validate the decoded registry and return it.

    Raises:
        ConventionsError: On a missing field, an unknown numeral kind or mark role,
            a duplicate script, or an entry without examples.
    """
    if not isinstance(raw, dict) or raw.get("schema") != EXPECTED_SCHEMA:
        raise ConventionsError(f"conventions: schema must be '{EXPECTED_SCHEMA}'")
    seen: dict[str, str] = {}
    ids: set[str] = set()
    for i, sys_ in enumerate(_list(raw, "systems", "conventions")):
        ctx = f"systems[{i}]"
        sid = _str(sys_, "id", ctx)
        if sid in ids:
            raise ConventionsError(f"{ctx}: duplicate id '{sid}'")
        ids.add(sid)
        _str(sys_, "title", ctx)
        for script in _list(sys_, "scripts", ctx):
            if script in seen:
                raise ConventionsError(f"{ctx}: script '{script}' already in '{seen[script]}'")
            seen[script] = sid
        numerals = _list(sys_, "numerals", ctx, empty_ok=True)
        if not numerals:
            _str(sys_, "numerals_note", ctx)
        for j, ns in enumerate(numerals):
            _validate_numeral_system(ns, f"{ctx}.numerals[{j}]")
        punct = sys_.get("punctuation")
        if not isinstance(punct, dict):
            raise ConventionsError(f"{ctx}: punctuation must be an object")
        for j, m in enumerate(_list(punct, "marks", f"{ctx}.punctuation")):
            mctx = f"{ctx}.punctuation.marks[{j}]"
            if not isinstance(m.get("mark"), str) or not m["mark"]:
                raise ConventionsError(f"{mctx}: missing mark")  # U+1680 is whitespace
            _str(m, "use", mctx)
            _list(m, "unicode", mctx)
        _str(punct, "spacing", f"{ctx}.punctuation")
        for j, ex in enumerate(_list(punct, "examples", f"{ctx}.punctuation")):
            _str(ex, "text", f"{ctx}.punctuation.examples[{j}]")
            _str(ex, "gloss", f"{ctx}.punctuation.examples[{j}]")
        dates = sys_.get("dates")
        if not isinstance(dates, dict):
            raise ConventionsError(f"{ctx}: dates must be an object")
        _str(dates, "conventions", f"{ctx}.dates")
        for j, ex in enumerate(_list(dates, "examples", f"{ctx}.dates")):
            for key in ("written", "reading", "gloss"):
                _str(ex, key, f"{ctx}.dates.examples[{j}]")
        _list(sys_, "sources", ctx)
    return raw


@cache
def load() -> dict:
    """The packaged, validated registry."""
    text = resources.files("hand_script.data").joinpath("writing_conventions.json")
    return parse(json.loads(text.read_text(encoding="utf-8")))


def for_script(script_id: str) -> dict | None:
    """The conventions entry covering an alphabet data file, or None."""
    for sys_ in load()["systems"]:
        if script_id in sys_["scripts"]:
            return sys_
    return None


def number_value(ns: dict, written: str) -> int:
    """Compute the value of `written` from the signs of numeral system `ns`.

    Spaces and `marker` marks are skipped; a `thousands` mark multiplies the next
    sign by 1000. Kinds:

    - ``positional``: decimal place value.
    - ``additive``: the sum of the signs.
    - ``roman``: additive, but a smaller sign before a larger one is subtracted.
    - ``multiplicative``: a sign flagged ``multiplier`` multiplies the count before it
      (one when there is none); 10,000 and above close a group (万, ፼). A run of
      single digits (0-9) with no multiplier (二〇二六) is read by place value.
    - ``words``: the written form is one whole sign.

    Raises:
        ConventionsError: If `written` contains a character that is not a sign or mark.
    """
    if ns["kind"] == "words":
        for s in ns["signs"]:
            if s["glyph"] == written:
                return s["value"]
        raise ConventionsError(f"{ns['system']}: '{written}' is not one of its number words")
    signs = {s["glyph"]: s for s in ns["signs"]}
    roles = {m["glyph"]: m["role"] for m in ns.get("marks", [])}
    seq: list[tuple[int, bool]] = []
    thousands = False
    for ch in written:
        if ch.isspace() or roles.get(ch) == "marker":
            continue
        if roles.get(ch) == "thousands":
            thousands = True
            continue
        if ch not in signs:
            raise ConventionsError(f"{ns['system']}: '{ch}' in '{written}' is not a sign")
        s = signs[ch]
        seq.append((s["value"] * (1000 if thousands else 1), bool(s.get("multiplier"))))
        thousands = False
    kind = ns["kind"]
    if kind == "positional":
        total = 0
        for v, _ in seq:
            total = total * 10 + v
        return total
    if kind == "additive":
        return sum(v for v, _ in seq)
    if kind == "roman":
        total = 0
        for i, (v, _) in enumerate(seq):
            total += -v if i + 1 < len(seq) and seq[i + 1][0] > v else v
        return total
    if len(seq) > 1 and all(v <= 9 and not mult for v, mult in seq):
        # Digit-by-digit notation (二〇二六): only single digits, so read by place value.
        total = 0
        for v, _ in seq:
            total = total * 10 + v
        return total
    total = section = current = 0
    for v, mult in seq:
        if not mult:
            current += v
        elif v >= BIG_UNIT:
            total += (section + current or 1) * v
            section = current = 0
        else:
            section += (current or 1) * v
            current = 0
    return total + section + current


def audit() -> list[str]:
    """Every problem in the registry: coverage, example values and Unicode names.

    Returns an empty list when every alphabet data file is covered, every numeral
    example computes to its stated value, every sign with a Unicode numeric value
    has that value, and every punctuation mark has the stated character names.
    """
    from hand_script import scripts

    problems = []
    covered = {s for sys_ in load()["systems"] for s in sys_["scripts"]}
    for sid in scripts.available():
        if sid not in covered:
            problems.append(f"{sid}: no conventions entry")
    for sid in sorted(covered - set(scripts.available())):
        problems.append(f"{sid}: conventions entry for a script with no data file")
    for sys_ in load()["systems"]:
        for ns in sys_["numerals"]:
            for ex in ns["examples"]:
                try:
                    got = number_value(ns, ex["written"])
                except ConventionsError as exc:
                    problems.append(f"{sys_['id']}: {exc}")
                    continue
                if got != ex["value"]:
                    problems.append(
                        f"{sys_['id']}: {ex['written']} computes to {got}, not {ex['value']}"
                    )
            for s in ns["signs"]:
                if len(s["glyph"]) == 1:
                    num = unicodedata.numeric(s["glyph"], None)
                    if num is not None and num != s["value"]:
                        problems.append(f"{sys_['id']}: {s['glyph']} has Unicode value {num}")
            for m in ns.get("marks", []):
                if unicodedata.name(m["glyph"], "") != m["name"]:
                    problems.append(f"{sys_['id']}: numeral mark {m['glyph']!r} is not {m['name']}")
        for m in sys_["punctuation"]["marks"]:
            chars = [c for c in m["mark"] if not c.isspace() or c == " "]
            names = [unicodedata.name(c, "") for c in chars]
            if names != m["unicode"]:
                problems.append(f"{sys_['id']}: mark {m['mark']!r} is {names}, not {m['unicode']}")
    return problems


# --- recall drill items (weekly packet) ----------------------------------------


def drill_items(script_id: str) -> list[dict]:
    """Recall prompts with answers: numbers, dates, punctuation marks, numeral signs.

    Each item is ``{"prompt", "answer"}``; the answer is written in the script.
    Numbers and dates come first, then punctuation, then the individual signs.
    """
    entry = for_script(script_id)
    if entry is None:
        return []
    out = []
    for ns in entry["numerals"]:
        for ex in ns["examples"]:
            out.append(
                {
                    "prompt": f"Write {ex['value']} in {ns['system']}",
                    "answer": ex["written"],
                }
            )
    for ex in entry["dates"]["examples"]:
        out.append({"prompt": f"Write the date: {ex['gloss']}", "answer": ex["written"]})
    for m in entry["punctuation"]["marks"]:
        out.append({"prompt": f"Write the mark: {m['use']}", "answer": mark_label(m)})
    for ns in entry["numerals"]:
        for s in ns["signs"]:
            out.append(
                {
                    "prompt": f"Write {s['value']} as a single sign ({ns['system']})",
                    "answer": s["glyph"],
                }
            )
    return out


def mark_label(m: dict) -> str:
    """How a punctuation mark is shown: its `display` name when it is invisible."""
    return m.get("display") or m["mark"]


# --- printable sheet ------------------------------------------------------------

SHEET_CSS = """
table.conv { border-collapse: collapse; width: 100%; margin: 1mm 0 2mm; }
table.conv th { font-size: 8pt; font-weight: normal; color: #666; text-align: left;
                border-bottom: 0.3mm solid #47a; padding: 0.5mm 1.5mm; }
table.conv td { border-bottom: 0.2mm solid #ddd; padding: 0.6mm 1.5mm; font-size: 8.5pt;
                vertical-align: middle; page-break-inside: avoid; }
table.conv td.g { font-size: 18pt; text-align: center; width: 22mm; white-space: nowrap; }
table.conv td.v { width: 16mm; font-weight: bold; }
table.conv td.w { width: 22mm; border-left: 0.2mm solid #ccc; }
.signs { display: flex; flex-wrap: wrap; gap: 0; margin: 1mm 0 2mm; }
.sign { width: 15mm; border: 0.2mm solid #ccc; margin: 0 -0.2mm -0.2mm 0; text-align: center;
        page-break-inside: avoid; }
.sign .g { font-size: 18pt; line-height: 11mm; height: 11mm; overflow: hidden; }
.sign .v { font-size: 7.5pt; color: #444; }
.sign .n { font-size: 6.5pt; color: #888; height: 3mm; overflow: hidden; }
.sign .w { height: 11mm; border-top: 0.2mm dashed #9bd; }
.ex { margin-bottom: 1.5mm; page-break-inside: avoid; }
.ex .line { height: 13mm; }
.ex .line.model { font-size: 20pt; line-height: 13mm; }
.ex .how { font-size: 8pt; color: #666; }
p.rule { font-size: 9pt; line-height: 1.35; margin: 0 0 1.5mm; }
"""


def _isolate_rtl(text: str) -> str:
    """Escape `text`, wrapping each right-to-left phrase in ``<bdi>``.

    Without it, a caption such as "ي 10 + د 4" is reordered by the bidi algorithm
    and the numbers land on the wrong letters. A phrase is a run of right-to-left
    letters (with their combining marks) and the spaces between them, so a
    multi-word phrase such as كانون الأول keeps its word order.
    """

    def strong_rtl(ch: str) -> bool:
        return unicodedata.bidirectional(ch) in ("R", "AL")

    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        if not strong_rtl(text[i]):
            out.append(escape(text[i]))
            i += 1
            continue
        j = i
        while j < n:
            ch = text[j]
            if strong_rtl(ch) or unicodedata.bidirectional(ch) == "NSM":
                j += 1
                continue
            k = j
            while k < n and text[k] == " ":
                k += 1
            if k > j and k < n and strong_rtl(text[k]):
                j = k
                continue
            break
        out.append(f"<bdi>{escape(text[i:j])}</bdi>")
        i = j
    return "".join(out)


def _script_span(text: str, script: dict) -> str:
    return f'<span dir="{script["direction"]}">{escape(text)}</span>'


def _example(written: str, script: dict, caption: str) -> str:
    rtl = ' style="direction:rtl;text-align:right"' if script["direction"] == "rtl" else ""
    return (
        '<div class="ex">'
        f'<div class="line model dark"{rtl}>{escape(written)}</div>'
        '<div class="line"></div>'
        f'<div class="how">{caption}</div></div>'
    )


def conventions_sheet(script: dict) -> str:
    """The printable numerals, punctuation and dates sheet for one alphabet data file.

    Raises:
        KeyError: If no conventions entry covers the script.
    """
    from hand_script import sheets

    entry = for_script(script["id"])
    if entry is None:
        raise KeyError(f"no numerals/punctuation/dates entry for '{script['id']}'")
    parts = [
        f"<h1>{escape(script['name'])}: numerals, punctuation and dates</h1>",
        f'<div class="sub">{escape(entry["title"])}. Copy each sign in the cell under it, '
        "then each worked example on the ruled line, and say its value aloud.</div>",
        '<h2 class="supp">Numerals</h2>',
    ]
    if not entry["numerals"]:
        parts.append(f'<p class="rule">{escape(entry["numerals_note"])}</p>')
    for ns in entry["numerals"]:
        parts.append(f'<h2 class="supp">{escape(ns["system"])}</h2>')
        parts.append(f'<p class="rule">{_isolate_rtl(ns["composition"])}</p>')
        cells = "".join(
            f'<div class="sign"><div class="g">{_script_span(s["glyph"], script)}</div>'
            f'<div class="v">{s["value"]:,}</div><div class="n">{escape(s["name"])}</div>'
            '<div class="w"></div></div>'
            for s in ns["signs"]
        )
        parts.append(f'<div class="signs">{cells}</div>')
        if ns.get("marks"):
            parts.append(
                '<table class="conv">'
                + "".join(
                    f'<tr><td class="g">{escape(m["glyph"])}</td><td>{escape(m["name"])}</td>'
                    f'<td>{escape(m["use"])}</td><td class="w"></td></tr>'
                    for m in ns["marks"]
                )
                + "</table>"
            )
        for ex in ns["examples"]:
            parts.append(
                _example(
                    ex["written"], script, f"<b>{ex['value']:,}</b> = {_isolate_rtl(ex['how'])}"
                )
            )
        if ns.get("modern"):
            parts.append(f'<p class="rule"><i>Today:</i> {escape(ns["modern"])}</p>')
    punct = entry["punctuation"]
    parts.append('<h2 class="supp">Punctuation and spacing</h2>')
    parts.append(
        '<table class="conv"><tr><th>Mark</th><th>Unicode name</th><th>Use</th>'
        "<th>Write</th></tr>"
        + "".join(
            f'<tr><td class="g">{_script_span(mark_label(m), script)}</td>'
            f"<td>{escape(', '.join(m['unicode']))}</td><td>{_isolate_rtl(m['use'])}</td>"
            '<td class="w"></td></tr>'
            for m in punct["marks"]
        )
        + "</table>"
    )
    parts.append(f'<p class="rule">{_isolate_rtl(punct["spacing"])}</p>')
    for ex in punct["examples"]:
        parts.append(_example(ex["text"], script, _isolate_rtl(ex["gloss"])))
    dates = entry["dates"]
    parts.append('<h2 class="supp">Dates</h2>')
    parts.append(f'<p class="rule">{_isolate_rtl(dates["conventions"])}</p>')
    for ex in dates["examples"]:
        parts.append(
            _example(
                ex["written"],
                script,
                f"{_isolate_rtl(ex['gloss'])} &middot; {_isolate_rtl(ex['reading'])}",
            )
        )
    parts.append(
        '<div class="copy"><div class="ed">Sources: '
        + "; ".join(escape(s) for s in entry["sources"])
        + ".</div></div>"
    )
    return sheets._page(
        f"{script['name']} numerals, punctuation and dates",
        "".join(parts),
        script["direction"],
        script["font"],
        extra_css=SHEET_CSS + f"\n.sign .g, table.conv td.g {{ font-family: {script['font']}; }}",
    )


def format_entry(entry: dict) -> str:
    """Plain-text view of one conventions entry, for the CLI."""
    out = [f"{entry['title']} ({', '.join(entry['scripts'])})"]
    if not entry["numerals"]:
        out.append(f"  Numerals: {entry['numerals_note']}")
    for ns in entry["numerals"]:
        out.append(f"  Numerals - {ns['system']} [{ns['kind']}]")
        out.append(f"    {ns['composition']}")
        out.append("    " + "  ".join(f"{s['glyph']}={s['value']}" for s in ns["signs"]))
        out.extend(f"    {m['glyph']}  {m['name']}: {m['use']}" for m in ns.get("marks", []))
        out.extend(f"    {ex['written']} = {ex['value']}: {ex['how']}" for ex in ns["examples"])
    out.append("  Punctuation")
    out.extend(
        f"    {mark_label(m)}  {', '.join(m['unicode'])}: {m['use']}"
        for m in entry["punctuation"]["marks"]
    )
    out.append(f"    Spacing: {entry['punctuation']['spacing']}")
    out.append("  Dates")
    out.extend(
        f"    {ex['written']}  ({ex['reading']}) = {ex['gloss']}"
        for ex in entry["dates"]["examples"]
    )
    out.append("  Sources: " + "; ".join(entry["sources"]))
    return "\n".join(out) + "\n"
