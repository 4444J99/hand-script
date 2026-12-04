"""Cross-script look-alike letters (`hand-script.lookalikes/1`) and the "do not confuse" sheet."""

from __future__ import annotations

import html
import itertools
import json
import unicodedata
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any

from hand_script.scripts import ScriptCatalog, load_script_catalog

EXPECTED_SCHEMA = "hand-script.lookalikes/1"
VALID_RISKS = ("high", "medium", "low")

# Unicode character-name prefixes that every glyph of a script must carry. Used to
# catch a Latin "P" pasted where a Greek "Ρ" was meant, which no eye can see.
SCRIPT_NAME_PREFIXES: dict[str, tuple[str, ...]] = {
    "latin": ("LATIN",),
    "greek": ("GREEK",),
    "cyrillic": ("CYRILLIC",),
    "hebrew": ("HEBREW",),
    "arabic": ("ARABIC",),
    "hangul": ("HANGUL",),
    "devanagari": ("DEVANAGARI",),
    "kana": ("HIRAGANA", "KATAKANA"),
    "kanji": ("CJK UNIFIED IDEOGRAPH", "KANGXI RADICAL", "CJK COMPATIBILITY IDEOGRAPH"),
    "georgian": ("GEORGIAN",),
    "armenian": ("ARMENIAN",),
    "ethiopic": ("ETHIOPIC",),
    "cherokee": ("CHEROKEE",),
    "tifinagh": ("TIFINAGH",),
    "bengali": ("BENGALI",),
    "tamil": ("TAMIL",),
    "thai": ("THAI",),
    "tibetan": ("TIBETAN",),
    "phoenician": ("PHOENICIAN",),
    "runic": ("RUNIC",),
    "ogham": ("OGHAM",),
    "coptic": ("COPTIC",),
    "syriac": ("SYRIAC",),
}


class LookalikeError(ValueError):
    """Raised when `lookalikes.json` breaks a structural or Unicode invariant."""


@dataclass(frozen=True)
class LookalikeGlyph:
    """One side of a confusable pair: a glyph, its script, and what it stands for."""

    script: str
    glyph: str
    value: str


@dataclass(frozen=True)
class LookalikePair:
    """Two letters from different scripts that look alike but must not be confused."""

    a: LookalikeGlyph
    b: LookalikeGlyph
    risk: str
    note: str

    @property
    def scripts(self) -> frozenset[str]:
        """The unordered pair of script ids this entry belongs to."""
        return frozenset({self.a.script, self.b.script})


@dataclass(frozen=True)
class LookalikeRegistry:
    """Validated look-alike registry: confusable pairs plus script pairs judged clear."""

    schema: str
    scope: str
    risk_scale: dict[str, str]
    clear_pair_note: str
    pairs: tuple[LookalikePair, ...]
    clear_pairs: tuple[tuple[str, str], ...]

    def for_scripts(
        self, script_ids: list[str] | tuple[str, ...], *, min_risk: str = "low"
    ) -> tuple[LookalikePair, ...]:
        """Return the pairs whose two scripts are both in `script_ids`.

        Args:
            script_ids: Scripts studied together.
            min_risk: Lowest risk level to include (`high`, `medium` or `low`).

        Raises:
            LookalikeError: If `min_risk` is not a known risk level.
        """
        if min_risk not in VALID_RISKS:
            raise LookalikeError(f"unknown risk '{min_risk}' (expected {', '.join(VALID_RISKS)})")
        allowed = set(VALID_RISKS[: VALID_RISKS.index(min_risk) + 1])
        selected = set(script_ids)
        return tuple(
            p
            for p in self.pairs
            if p.a.script in selected and p.b.script in selected and p.risk in allowed
        )

    def pair_status(self, script_a: str, script_b: str) -> str:
        """Return `lookalikes`, `clear`, or `unreviewed` for one script pair."""
        key = frozenset({script_a, script_b})
        if any(p.scripts == key for p in self.pairs):
            return "lookalikes"
        if any(frozenset(c) == key for c in self.clear_pairs):
            return "clear"
        return "unreviewed"

    def coverage_gaps(self, catalog: ScriptCatalog) -> tuple[tuple[str, str], ...]:
        """Return every catalog script pair that is neither listed nor marked clear."""
        ids = [s.id for s in catalog.scripts]
        return tuple(
            (a, b)
            for a, b in itertools.combinations(ids, 2)
            if self.pair_status(a, b) == "unreviewed"
        )


def _require_str(mapping: dict[str, Any], key: str, ctx: str) -> str:
    val = mapping.get(key)
    if not isinstance(val, str) or not val.strip():
        raise LookalikeError(f"{ctx}: missing or empty string '{key}'")
    return val


def check_glyph_script(glyph: str, script_id: str) -> None:
    """Raise `LookalikeError` unless every character of `glyph` belongs to `script_id`.

    Scripts without a known Unicode-name prefix are accepted unchecked.
    """
    prefixes = SCRIPT_NAME_PREFIXES.get(script_id)
    if prefixes is None:
        return
    for ch in glyph:
        name = unicodedata.name(ch, "")
        if not name.startswith(prefixes):
            raise LookalikeError(
                f"glyph '{glyph}' is labelled {script_id} but U+{ord(ch):04X} is "
                f"'{name or 'unnamed'}'"
            )


def _parse_glyph(entry: Any, script_id: str, ctx: str) -> LookalikeGlyph:
    if not isinstance(entry, dict):
        raise LookalikeError(f"{ctx} must be an object")
    glyph = _require_str(entry, "glyph", ctx)
    try:
        check_glyph_script(glyph, script_id)
    except LookalikeError as exc:
        raise LookalikeError(f"{ctx}: {exc}") from None
    return LookalikeGlyph(script=script_id, glyph=glyph, value=_require_str(entry, "value", ctx))


def parse_lookalikes(
    raw: dict[str, Any], script_catalog: ScriptCatalog | None = None
) -> LookalikeRegistry:
    """Validate a decoded `lookalikes.json` document.

    Raises:
        LookalikeError: On an unknown script, a same-script pair, a glyph outside its
            script's Unicode range, a duplicate pair, or a pair both listed and cleared.
    """
    if not isinstance(raw, dict):
        raise LookalikeError("lookalikes root must be a JSON object")
    schema = _require_str(raw, "schema", "lookalikes")
    if schema != EXPECTED_SCHEMA:
        raise LookalikeError(
            f"lookalikes: unsupported schema '{schema}' (expected '{EXPECTED_SCHEMA}')"
        )
    catalog = script_catalog or load_script_catalog()
    known = set(catalog.by_id())

    scale_raw = raw.get("risk_scale")
    if not isinstance(scale_raw, dict) or set(scale_raw) != set(VALID_RISKS):
        raise LookalikeError(f"lookalikes.risk_scale must define exactly {', '.join(VALID_RISKS)}")
    risk_scale = {k: _require_str(scale_raw, k, "risk_scale") for k in VALID_RISKS}

    pairs_raw = raw.get("pairs")
    if not isinstance(pairs_raw, list) or not pairs_raw:
        raise LookalikeError("lookalikes.pairs must be a non-empty list")
    pairs: list[LookalikePair] = []
    seen: set[frozenset[tuple[str, str]]] = set()
    for idx, entry in enumerate(pairs_raw):
        ctx = f"pairs[{idx}]"
        if not isinstance(entry, dict):
            raise LookalikeError(f"{ctx} must be an object")
        scripts = entry.get("scripts")
        if not isinstance(scripts, list) or len(scripts) != 2:
            raise LookalikeError(f"{ctx}: scripts must list exactly two script ids")
        sa, sb = scripts
        for sid in (sa, sb):
            if sid not in known:
                raise LookalikeError(f"{ctx}: unknown script '{sid}'")
        if sa == sb:
            raise LookalikeError(f"{ctx}: a look-alike pair must join two different scripts")
        a = _parse_glyph(entry.get("a"), sa, f"{ctx}.a")
        b = _parse_glyph(entry.get("b"), sb, f"{ctx}.b")
        key = frozenset({(sa, a.glyph), (sb, b.glyph)})
        if key in seen:
            raise LookalikeError(f"{ctx}: duplicate pair {a.glyph} / {b.glyph}")
        seen.add(key)
        risk = _require_str(entry, "risk", ctx)
        if risk not in VALID_RISKS:
            raise LookalikeError(f"{ctx}: invalid risk '{risk}'")
        pairs.append(LookalikePair(a=a, b=b, risk=risk, note=_require_str(entry, "note", ctx)))

    listed = {p.scripts for p in pairs}
    clear_raw = raw.get("clear_pairs", [])
    if not isinstance(clear_raw, list):
        raise LookalikeError("lookalikes.clear_pairs must be a list")
    clear_pairs: list[tuple[str, str]] = []
    seen_clear: set[frozenset[str]] = set()
    for idx, entry in enumerate(clear_raw):
        ctx = f"clear_pairs[{idx}]"
        if not isinstance(entry, list) or len(entry) != 2 or entry[0] == entry[1]:
            raise LookalikeError(f"{ctx} must be two different script ids")
        for sid in entry:
            if sid not in known:
                raise LookalikeError(f"{ctx}: unknown script '{sid}'")
        key2 = frozenset(entry)
        if key2 in listed:
            raise LookalikeError(f"{ctx}: {entry[0]}/{entry[1]} is both cleared and listed")
        if key2 in seen_clear:
            raise LookalikeError(f"{ctx}: duplicate clear pair {entry[0]}/{entry[1]}")
        seen_clear.add(key2)
        clear_pairs.append((entry[0], entry[1]))

    return LookalikeRegistry(
        schema=schema,
        scope=_require_str(raw, "scope", "lookalikes"),
        risk_scale=risk_scale,
        clear_pair_note=_require_str(raw, "clear_pair_note", "lookalikes"),
        pairs=tuple(pairs),
        clear_pairs=tuple(clear_pairs),
    )


def load_lookalikes(
    path: Path | None = None, script_catalog: ScriptCatalog | None = None
) -> LookalikeRegistry:
    """Load and validate the look-alike registry from `path` or the packaged data."""
    if path is None:
        raw_text = (
            resources.files("hand_script.data").joinpath("lookalikes.json").read_text("utf-8")
        )
    else:
        raw_text = path.read_text(encoding="utf-8")
    return parse_lookalikes(json.loads(raw_text), script_catalog=script_catalog)


_CONFUSE_CSS = """\
table.confuse { width: 100%; border-collapse: collapse; margin: 4px 0 10px; }
table.confuse td, table.confuse th {
  border: 1px solid #dbd7cf; padding: 4px 6px; vertical-align: middle; font-size: 9pt;
}
table.confuse th { background: #f0eee8; text-align: left; font-size: 8.6pt; }
table.confuse td.big { font-size: 22pt; text-align: center; width: 11%; }
.risk-high { font-weight: 700; color: #7a1f1f; }
.risk-medium { color: #6b4a10; }
.risk-low { color: #4a4a4a; }
.write-box { width: 16%; }
h2.pair-title { font-size: 11.5pt; margin: 14px 0 4px; break-after: avoid; }
"""


def render_do_not_confuse_sheet(
    script_ids: list[str] | tuple[str, ...] | None = None,
    *,
    registry: LookalikeRegistry | None = None,
    catalog: ScriptCatalog | None = None,
) -> str:
    """Render a printable A4 "do not confuse" sheet.

    Args:
        script_ids: Scripts studied together; all catalog scripts when omitted.

    Raises:
        KeyError: If a script id is unknown.
        ValueError: If fewer than two distinct scripts are given.
    """
    from hand_script.practice import _SHEET_CSS

    cat = catalog or load_script_catalog()
    reg = registry or load_lookalikes(script_catalog=cat)
    order = [s.id for s in cat.scripts]
    if script_ids is None:
        selected = order
    else:
        for sid in script_ids:
            cat.get_script(sid)
        selected = [sid for sid in order if sid in set(script_ids)]
    if len(selected) < 2:
        raise ValueError("a do-not-confuse sheet needs at least two different scripts")
    names = {s.id: s.name for s in cat.scripts}

    sections: list[str] = []
    clear: list[str] = []
    n_pairs = 0
    for sa, sb in itertools.combinations(selected, 2):
        status = reg.pair_status(sa, sb)
        if status != "lookalikes":
            label = f"{names[sa]} / {names[sb]}"
            clear.append(label if status == "clear" else f"{label} (not yet reviewed)")
            continue
        rows: list[str] = []
        for p in reg.pairs:
            if p.scripts != frozenset({sa, sb}):
                continue
            first, second = (p.a, p.b) if p.a.script == sa else (p.b, p.a)
            n_pairs += 1
            rows.append(
                "<tr>"
                f'<td class="big"><bdi>{html.escape(first.glyph)}</bdi></td>'
                f"<td>{html.escape(first.value)}</td>"
                f'<td class="big"><bdi>{html.escape(second.glyph)}</bdi></td>'
                f"<td>{html.escape(second.value)}</td>"
                f'<td class="risk-{p.risk}">{html.escape(p.risk)}</td>'
                f"<td>{html.escape(p.note)}</td>"
                '<td class="write-box"></td>'
                "</tr>"
            )
        sections.append(
            f'<h2 class="pair-title">{html.escape(names[sa])} &harr; {html.escape(names[sb])}</h2>'
            '<table class="confuse"><thead><tr>'
            f"<th>{html.escape(sa)}</th><th>value</th><th>{html.escape(sb)}</th><th>value</th>"
            "<th>risk</th><th>how to tell them apart</th><th>write both, say both</th>"
            f"</tr></thead><tbody>{''.join(rows)}</tbody></table>"
        )

    clear_block = ""
    if clear:
        clear_block = (
            '<div class="subnote"><strong>Clear pairs:</strong> '
            f"{html.escape(reg.clear_pair_note)} {html.escape('; '.join(clear))}.</div>"
        )
    scale = " ".join(
        f"<strong>{html.escape(k)}</strong>: {html.escape(v)}" for k, v in reg.risk_scale.items()
    )
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '  <meta charset="utf-8">\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1">\n'
        "  <title>Hand-Script Do Not Confuse Sheet</title>\n"
        f"  <style>{_SHEET_CSS}{_CONFUSE_CSS}</style>\n"
        "</head>\n"
        "<body>\n"
        "<main>\n"
        '  <header class="sheet-header">\n'
        "    <h1>Do Not Confuse — Cross-Script Look-Alike Letters</h1>\n"
        '    <div class="meta-strip">\n'
        f"      <span><strong>Scripts:</strong> {html.escape(', '.join(selected))}</span>\n"
        f"      <span><strong>Look-alike pairs:</strong> {n_pairs}</span>\n"
        "    </div>\n"
        "  </header>\n"
        f'  <div class="caveat-box">{scale} Write each pair side by side in the last column '
        "and say each value aloud as you write it.</div>\n"
        f"  {''.join(sections)}\n"
        f"  {clear_block}\n"
        "</main>\n"
        "</body>\n"
        "</html>\n"
    )
