"""Can a font draw a letter with a mark on it? A stdlib reader of the OpenType tables.

`check` shapes a combination (a base letter and its marks) with the font's own tables
and says how the font draws it:

- `precomposed`: the font maps the combination's NFC form to one glyph (ά, ā, が);
- `ligature`: the font's substitutions turn base and mark into one glyph (Tamil கு,
  Devanagari रु, a Tibetan stack);
- `anchored`: every mark left after substitution sits on its letter (or on the mark
  before it) by a GPOS mark-to-base, mark-to-ligature or mark-to-mark anchor (Hebrew
  בָ, Thai ก่, Arabic بَ);
- `spacing`: the mark has an advance of its own and is set beside the letter, so it
  needs no anchor (Devanagari ा ि, Tamil ா).

The faults (`Verdict.ok` is False) are:

- `missing`: the font has no glyph for the letter or the mark;
- `unanchored`: a mark with no advance, no anchor and no ligature for this letter: it
  prints wherever its outline happens to sit, usually over the wrong spot;
- `overflows`: drawn, but at the sheet's print size its ink runs above the writing
  cell's top or below its foot, into the next row.

Shaping is a small subset of what a browser's shaper does, enough for one letter and
its marks: the GSUB lookups of the default features of every script in the font
(`DEFAULT_FEATURES`: composition, nukta and below/above-base forms, contextual and
required ligatures, the isolated form of a joining letter) applied in lookup order,
with single, multiple and ligature substitution and contextual and chained contextual
substitution in all three formats, honouring the ignore-marks, -bases and -ligatures
lookup flags; then GPOS mark attachment. GPOS adjustments other than anchors, Indic
reordering and the features a shaper applies only to some letters of a cluster (reph,
half and pre-base forms) are not modelled: none of them changes whether one letter
and its mark are drawn, only (slightly) where.

The print-size check measures ink from the glyph outlines' bounding boxes in `glyf`,
moved by the anchors, and places it in the cell the way a browser does: the cell height
is the line box, and the font's line metrics (OS/2 typographic ones when the font sets
USE_TYPO_METRICS, else `hhea`) sit in it with the half-leading above and below. Fonts
with CFF outlines are measured by their OS/2 typographic ascent and descent (the em box
of a CJK font) instead; `Verdict.measured` says which.
"""

from __future__ import annotations

import hashlib
import struct
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import TypeAlias

PT_MM = 25.4 / 72

# GSUB features a shaper applies to a lone letter and its marks, whatever the script.
DEFAULT_FEATURES = frozenset(
    {
        "ccmp",
        "isol",
        "rlig",
        "nukt",
        "akhn",
        "rkrf",
        "abvs",
        "blws",
        "psts",
        "pres",
        "haln",
        "calt",
        "clig",
        "liga",
        "rclt",
    }
)
# Lookup flags (OpenType LookupFlag bits).
IGNORE_BASES, IGNORE_LIGATURES, IGNORE_MARKS = 0x2, 0x4, 0x8


def _u16(b: bytes, o: int) -> int:
    return struct.unpack_from(">H", b, o)[0]


def _i16(b: bytes, o: int) -> int:
    return struct.unpack_from(">h", b, o)[0]


def _u32(b: bytes, o: int) -> int:
    return struct.unpack_from(">I", b, o)[0]


def coverage(b: bytes, o: int) -> list[int]:
    """The glyph ids of a Coverage table, in coverage-index order."""
    fmt = _u16(b, o)
    if fmt == 1:
        n = _u16(b, o + 2)
        return [_u16(b, o + 4 + 2 * i) for i in range(n)]
    if fmt == 2:
        out: list[int] = []
        for i in range(_u16(b, o + 2)):
            start, end = _u16(b, o + 4 + 6 * i), _u16(b, o + 6 + 6 * i)
            out += range(start, end + 1)
        return out
    raise ValueError(f"unknown coverage format {fmt}")


def class_def(b: bytes, o: int) -> dict[int, int]:
    """Glyph -> class of a ClassDef table (glyphs not listed are class 0)."""
    fmt = _u16(b, o)
    out: dict[int, int] = {}
    if fmt == 1:
        start, n = _u16(b, o + 2), _u16(b, o + 4)
        for i in range(n):
            out[start + i] = _u16(b, o + 6 + 2 * i)
    elif fmt == 2:
        for i in range(_u16(b, o + 2)):
            r = o + 4 + 6 * i
            for g in range(_u16(b, r), _u16(b, r + 2) + 1):
                out[g] = _u16(b, r + 4)
    else:
        raise ValueError(f"unknown class definition format {fmt}")
    return out


def _anchor(b: bytes, o: int) -> tuple[int, int]:
    return (_i16(b, o + 2), _i16(b, o + 4))


_Test: TypeAlias = Callable[[int], bool]
_Maker: TypeAlias = Callable[[int], _Test]


def _class_maker(classes: dict[int, int]) -> _Maker:
    """A test factory: `maker(v)` accepts the glyphs whose class is `v` (class 0 by default)."""

    def maker(v: int) -> _Test:
        return lambda x: classes.get(x, 0) == v

    return maker


@dataclass(frozen=True)
class _Lookup:
    type: int
    flag: int
    subtables: tuple[int, ...]


class Font:
    """The tables of one OpenType font file (the first font of a collection)."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.data = self.path.read_bytes()
        b = self.data
        base = _u32(b, 12) if b[:4] == b"ttcf" else 0
        self.tables: dict[str, tuple[int, int]] = {}
        for i in range(_u16(b, base + 4)):
            rec = base + 12 + 16 * i
            tag = b[rec : rec + 4].decode("latin-1")
            self.tables[tag] = (_u32(b, rec + 8), _u32(b, rec + 12))
        head = self.tables["head"][0]
        self.units_per_em = _u16(b, head + 18)
        self._loca_long = _i16(b, head + 50) == 1
        hhea = self.tables["hhea"][0]
        self.ascent, self.descent = _i16(b, hhea + 4), _i16(b, hhea + 6)
        self._n_hmetrics = _u16(b, hhea + 34)
        self.num_glyphs = _u16(b, self.tables["maxp"][0] + 4)
        self.typo_ascent, self.typo_descent, self.use_typo = self.ascent, self.descent, False
        if "OS/2" in self.tables:
            os2 = self.tables["OS/2"][0]
            self.use_typo = bool(_u16(b, os2 + 62) & 0x80)
            self.typo_ascent, self.typo_descent = _i16(b, os2 + 68), _i16(b, os2 + 70)
        self.cmap = self._read_cmap()
        self._cov: dict[int, list[int]] = {}
        self._covset: dict[int, frozenset[int]] = {}

    @cached_property
    def sha256(self) -> str:
        return hashlib.sha256(self.data).hexdigest()

    @cached_property
    def family(self) -> str:
        """The font's family name (name id 1, Windows Unicode), or its file stem."""
        if "name" not in self.tables:
            return self.path.stem
        b, o = self.data, self.tables["name"][0]
        count, strings = _u16(b, o + 2), o + _u16(b, o + 4)
        for i in range(count):
            r = o + 6 + 12 * i
            pid, eid, nid = _u16(b, r), _u16(b, r + 2), _u16(b, r + 6)
            if pid == 3 and eid in (0, 1) and nid == 1:
                length, off = _u16(b, r + 8), _u16(b, r + 10)
                return b[strings + off : strings + off + length].decode("utf-16-be")
        return self.path.stem

    @cached_property
    def version(self) -> str:
        """The font revision from `head` (e.g. '2.013')."""
        fixed = _u32(self.data, self.tables["head"][0] + 4)
        return f"{fixed / 65536:.3f}"

    # --- cmap, metrics, outlines ---------------------------------------------------------

    def _read_cmap(self) -> dict[int, int]:
        b, o = self.data, self.tables["cmap"][0]
        subtables: dict[tuple[int, int], int] = {}
        for i in range(_u16(b, o + 2)):
            r = o + 4 + 8 * i
            subtables[(_u16(b, r), _u16(b, r + 2))] = o + _u32(b, r + 4)
        for key in ((3, 10), (0, 6), (0, 4), (3, 1), (0, 3), (0, 1), (0, 0)):
            if key in subtables:
                fmt = _u16(b, subtables[key])
                if fmt == 12:
                    return self._cmap12(subtables[key])
                if fmt == 4:
                    return self._cmap4(subtables[key])
        raise ValueError(f"{self.path.name}: no Unicode cmap of format 4 or 12")

    def _cmap4(self, o: int) -> dict[int, int]:
        b = self.data
        seg = _u16(b, o + 6) // 2
        ends, starts = o + 14, o + 16 + 2 * seg
        deltas, ranges = starts + 2 * seg, starts + 4 * seg
        out: dict[int, int] = {}
        for i in range(seg):
            end, start = _u16(b, ends + 2 * i), _u16(b, starts + 2 * i)
            delta, roff = _i16(b, deltas + 2 * i), _u16(b, ranges + 2 * i)
            for c in range(start, end + 1):
                if c == 0xFFFF:
                    continue
                if roff == 0:
                    g = (c + delta) & 0xFFFF
                else:
                    g = _u16(b, ranges + 2 * i + roff + 2 * (c - start))
                    g = (g + delta) & 0xFFFF if g else 0
                if g:
                    out[c] = g
        return out

    def _cmap12(self, o: int) -> dict[int, int]:
        b = self.data
        out: dict[int, int] = {}
        for i in range(_u32(b, o + 12)):
            r = o + 16 + 12 * i
            start, end, g = _u32(b, r), _u32(b, r + 4), _u32(b, r + 8)
            for k, c in enumerate(range(start, end + 1)):
                out[c] = g + k
        return out

    def advance(self, gid: int) -> int:
        o = self.tables["hmtx"][0]
        return _u16(self.data, o + 4 * min(gid, self._n_hmetrics - 1))

    @property
    def has_outline_boxes(self) -> bool:
        """True for TrueType outlines (`glyf`), whose glyph boxes are read; False for CFF."""
        return "glyf" in self.tables and "loca" in self.tables

    def bbox(self, gid: int) -> tuple[int, int, int, int] | None:
        """(xMin, yMin, xMax, yMax) of a glyph's outline, None for an empty glyph or CFF."""
        if not self.has_outline_boxes:
            return None
        b, loca = self.data, self.tables["loca"][0]
        if self._loca_long:
            start, end = _u32(b, loca + 4 * gid), _u32(b, loca + 4 * gid + 4)
        else:
            start, end = 2 * _u16(b, loca + 2 * gid), 2 * _u16(b, loca + 2 * gid + 2)
        if end <= start:
            return None
        g = self.tables["glyf"][0] + start
        return (_i16(b, g + 2), _i16(b, g + 4), _i16(b, g + 6), _i16(b, g + 8))

    def line_metrics(self) -> tuple[int, int]:
        """(ascent, descent), both positive, of the font's line as a browser sets it."""
        if self.use_typo:
            return self.typo_ascent, -self.typo_descent
        return self.ascent, -self.descent

    # --- GDEF ----------------------------------------------------------------------------

    @cached_property
    def glyph_classes(self) -> dict[int, int]:
        """GDEF glyph class per glyph: 1 base, 2 ligature, 3 mark, 4 component."""
        if "GDEF" not in self.tables:
            return {}
        o = self.tables["GDEF"][0]
        off = _u16(self.data, o + 4)
        return class_def(self.data, o + off) if off else {}

    def is_mark(self, gid: int) -> bool:
        cls = self.glyph_classes.get(gid)
        if cls is not None and self.glyph_classes:
            return cls == 3
        return self.advance(gid) == 0

    def _ignored(self, gid: int, flag: int) -> bool:
        cls = self.glyph_classes.get(gid, 0)
        return bool(
            (flag & IGNORE_MARKS and cls == 3)
            or (flag & IGNORE_BASES and cls == 1)
            or (flag & IGNORE_LIGATURES and cls == 2)
        )

    # --- layout tables -------------------------------------------------------------------

    def _coverage(self, o: int) -> list[int]:
        if o not in self._cov:
            self._cov[o] = coverage(self.data, o)
        return self._cov[o]

    def _covers(self, o: int, gid: int) -> bool:
        if o not in self._covset:
            self._covset[o] = frozenset(self._coverage(o))
        return gid in self._covset[o]

    def _cov_index(self, o: int, gid: int) -> int:
        return self._coverage(o).index(gid) if self._covers(o, gid) else -1

    def _lookup_list(self, tag: str, ext_type: int) -> list[_Lookup]:
        if tag not in self.tables:
            return []
        b, o = self.data, self.tables[tag][0]
        ll = o + _u16(b, o + 8)
        out = []
        for i in range(_u16(b, ll)):
            lk = ll + _u16(b, ll + 2 + 2 * i)
            ltype, flag, count = _u16(b, lk), _u16(b, lk + 2), _u16(b, lk + 4)
            subs = []
            for k in range(count):
                st = lk + _u16(b, lk + 6 + 2 * k)
                if ltype == ext_type:
                    ltype_real = _u16(b, st + 2)
                    subs.append(st + _u32(b, st + 4))
                else:
                    ltype_real = ltype
                    subs.append(st)
            out.append(_Lookup(ltype_real if count else ltype, flag, tuple(subs)))
        return out

    @cached_property
    def gsub_lookups(self) -> list[_Lookup]:
        return self._lookup_list("GSUB", 7)

    @cached_property
    def gpos_lookups(self) -> list[_Lookup]:
        return self._lookup_list("GPOS", 9)

    def feature_lookups(self, tag: str, features: frozenset[str]) -> list[int]:
        """Indices of the lookups of `features` in any script's default or language
        system of the `tag` ('GSUB' / 'GPOS') table, ascending."""
        if tag not in self.tables:
            return []
        b, o = self.data, self.tables[tag][0]
        sl, fl = o + _u16(b, o + 4), o + _u16(b, o + 6)
        wanted: set[int] = set()
        for i in range(_u16(b, sl)):
            script = sl + _u16(b, sl + 2 + 6 * i + 4)
            systems = []
            if _u16(b, script):
                systems.append(script + _u16(b, script))
            for k in range(_u16(b, script + 2)):
                systems.append(script + _u16(b, script + 4 + 6 * k + 4))
            for ls in systems:
                required = _u16(b, ls + 2)
                idx = [_u16(b, ls + 6 + 2 * j) for j in range(_u16(b, ls + 4))]
                if required != 0xFFFF:
                    idx.append(required)
                for f in idx:
                    rec = fl + 2 + 6 * f
                    ftag = b[rec : rec + 4].decode("latin-1")
                    if ftag in features:
                        feat = fl + _u16(b, rec + 4)
                        wanted.update(_u16(b, feat + 4 + 2 * j) for j in range(_u16(b, feat + 2)))
        return sorted(wanted)

    # --- GSUB ----------------------------------------------------------------------------

    def substitute(
        self, glyphs: list[int], features: frozenset[str] = DEFAULT_FEATURES
    ) -> list[int]:
        """The glyph run after the GSUB lookups of `features`, applied in lookup order."""
        run = list(glyphs)
        for i in self.feature_lookups("GSUB", features):
            run = self._apply_lookup(i, run)
        return run

    def _apply_lookup(self, index: int, run: list[int]) -> list[int]:
        lookup = self.gsub_lookups[index]
        pos = 0
        while pos < len(run):
            if self._ignored(run[pos], lookup.flag):
                pos += 1
                continue
            done = None
            for st in lookup.subtables:
                done = self._apply_at(lookup.type, lookup.flag, st, run, pos)
                if done is not None:
                    run, pos = done
                    break
            if done is None:
                pos += 1
        return run

    def _next(self, run: list[int], pos: int, flag: int, step: int = 1) -> int:
        pos += step
        while 0 <= pos < len(run) and self._ignored(run[pos], flag):
            pos += step
        return pos

    def _apply_at(
        self, ltype: int, flag: int, st: int, run: list[int], pos: int
    ) -> tuple[list[int], int] | None:
        """Apply one subtable at `pos`: (new run, position to continue at) or None."""
        b, g = self.data, run[pos]
        fmt = _u16(b, st)
        if ltype == 1:
            k = self._cov_index(st + _u16(b, st + 2), g)
            if k < 0:
                return None
            new = (g + _i16(b, st + 4)) & 0xFFFF if fmt == 1 else _u16(b, st + 6 + 2 * k)
            return [*run[:pos], new, *run[pos + 1 :]], pos + 1
        if ltype == 2:
            k = self._cov_index(st + _u16(b, st + 2), g)
            if k < 0:
                return None
            seq = st + _u16(b, st + 6 + 2 * k)
            out = [_u16(b, seq + 2 + 2 * j) for j in range(_u16(b, seq))]
            return [*run[:pos], *out, *run[pos + 1 :]], pos + len(out)
        if ltype == 4:
            k = self._cov_index(st + _u16(b, st + 2), g)
            if k < 0:
                return None
            ls = st + _u16(b, st + 6 + 2 * k)
            for j in range(_u16(b, ls)):
                lig = ls + _u16(b, ls + 2 + 2 * j)
                comps = [_u16(b, lig + 4 + 2 * c) for c in range(_u16(b, lig + 2) - 1)]
                at, matched = pos, []
                for c in comps:
                    at = self._next(run, at, flag)
                    if at >= len(run) or run[at] != c:
                        break
                    matched.append(at)
                else:
                    keep = [x for i, x in enumerate(run) if i not in matched]
                    keep[pos] = _u16(b, lig)
                    return keep, pos + 1
            return None
        if ltype in (5, 6):
            return self._contextual(ltype, fmt, flag, st, run, pos)
        return None

    def _match(
        self, run: list[int], pos: int, flag: int, tests: list[_Test], step: int
    ) -> list[int] | None:
        """Positions matching each test in turn from `pos` (exclusive), or None."""
        out, at = [], pos
        for test in tests:
            at = self._next(run, at, flag, step)
            if not 0 <= at < len(run) or not test(run[at]):
                return None
            out.append(at)
        return out

    def _contextual(
        self, ltype: int, fmt: int, flag: int, st: int, run: list[int], pos: int
    ) -> tuple[list[int], int] | None:
        b = self.data
        g = run[pos]
        # Each rule: back, input (after the first) and ahead tests, records offset, count.
        rules: list[tuple[list[_Test], list[_Test], list[_Test], int, int]] = []
        if fmt == 3:
            if ltype == 5:  # glyphCount, substCount, input coverages, records
                n_in, n_sub = _u16(b, st + 2), _u16(b, st + 4)
                groups = [[], [st + _u16(b, st + 6 + 2 * i) for i in range(n_in)], []]
                o = st + 6 + 2 * n_in
            else:  # backtrack, input and lookahead coverages, then substCount and records
                o, groups = st + 2, []
                for _ in range(3):
                    n = _u16(b, o)
                    groups.append([st + _u16(b, o + 2 + 2 * i) for i in range(n)])
                    o += 2 + 2 * n
                n_sub = _u16(b, o)
                o += 2
            back, inputs, ahead = groups
            if not inputs or not self._covers(inputs[0], g):
                return None

            def cov(off: int) -> _Test:
                return lambda x: self._covers(off, x)

            rules.append(
                (
                    [cov(c) for c in back],
                    [cov(c) for c in inputs[1:]],
                    [cov(c) for c in ahead],
                    o,
                    n_sub,
                )
            )
        elif fmt in (1, 2):
            back_c: _Maker
            in_c: _Maker
            ahead_c: _Maker
            k = self._cov_index(st + _u16(b, st + 2), g)
            if k < 0:
                return None
            if fmt == 1:
                sets_at = st + 6
                key = k

                def same(v: int) -> _Test:
                    return lambda x: x == v

                back_c = in_c = ahead_c = same
            else:
                if ltype == 5:
                    cd = class_def(b, st + _u16(b, st + 4))
                    sets_at, key = st + 8, cd.get(g, 0)
                    in_c = back_c = ahead_c = _class_maker(cd)
                else:
                    bcd = class_def(b, st + _u16(b, st + 4))
                    icd = class_def(b, st + _u16(b, st + 6))
                    acd = class_def(b, st + _u16(b, st + 8))
                    sets_at, key = st + 12, icd.get(g, 0)
                    back_c = _class_maker(bcd)
                    in_c = _class_maker(icd)
                    ahead_c = _class_maker(acd)
            n_sets = _u16(b, sets_at - 2)
            if key >= n_sets:
                return None
            set_off = _u16(b, sets_at + 2 * key)
            if not set_off:
                return None
            rs = st + set_off
            for j in range(_u16(b, rs)):
                r = rs + _u16(b, rs + 2 + 2 * j)
                if ltype == 5:
                    n_in, n_sub = _u16(b, r), _u16(b, r + 2)
                    ins = [_u16(b, r + 4 + 2 * i) for i in range(n_in - 1)]
                    rules.append(([], [in_c(v) for v in ins], [], r + 4 + 2 * (n_in - 1), n_sub))
                    continue
                n_back = _u16(b, r)
                back = [_u16(b, r + 2 + 2 * i) for i in range(n_back)]
                o = r + 2 + 2 * n_back
                n_in = _u16(b, o)
                ins = [_u16(b, o + 2 + 2 * i) for i in range(n_in - 1)]
                o += 2 + 2 * (n_in - 1)
                n_ahead = _u16(b, o)
                ahead = [_u16(b, o + 2 + 2 * i) for i in range(n_ahead)]
                o += 2 + 2 * n_ahead
                rules.append(
                    (
                        [back_c(v) for v in back],
                        [in_c(v) for v in ins],
                        [ahead_c(v) for v in ahead],
                        o + 2,
                        _u16(b, o),
                    )
                )
        for back_tests, in_tests, ahead_tests, records, n_sub in rules:
            in_pos = self._match(run, pos, flag, in_tests, 1)
            if in_pos is None:
                continue
            last = in_pos[-1] if in_pos else pos
            if self._match(run, last, flag, ahead_tests, 1) is None:
                continue
            if self._match(run, pos, flag, back_tests, -1) is None:
                continue
            positions = [pos, *in_pos]
            out = list(run)
            shift = 0
            for i in range(n_sub):
                seq_index, lookup_index = _u16(b, records + 4 * i), _u16(b, records + 4 * i + 2)
                if seq_index >= len(positions):
                    continue
                at = positions[seq_index] + shift
                nested = self.gsub_lookups[lookup_index]
                for sub in nested.subtables:
                    done = self._apply_at(nested.type, nested.flag, sub, out, at)
                    if done is not None:
                        shift += len(done[0]) - len(out)
                        out = done[0]
                        break
            return out, positions[-1] + shift + 1
        return None

    # --- GPOS mark attachment -------------------------------------------------------------

    @cached_property
    def _attachments(self) -> dict[str, tuple[dict, dict]]:
        """Anchors of the mark attachment lookups of every feature: 'base' (mark-to-base
        and mark-to-ligature) and 'mark' (mark-to-mark), each as (mark glyph -> [(class,
        anchor, lookup)], attaching glyph -> {(lookup, class): anchor})."""
        b = self.data
        kinds: dict[str, tuple[dict, dict]] = {"base": ({}, {}), "mark": ({}, {})}
        for n, lookup in enumerate(self.gpos_lookups):
            if lookup.type not in (4, 5, 6):
                continue
            marks, bases = kinds["mark" if lookup.type == 6 else "base"]
            for st in lookup.subtables:
                key = (n, st)
                mcov = self._coverage(st + _u16(b, st + 2))
                bcov = self._coverage(st + _u16(b, st + 4))
                nclass = _u16(b, st + 6)
                marray, barray = st + _u16(b, st + 8), st + _u16(b, st + 10)
                for k, g in enumerate(mcov):
                    rec = marray + 2 + 4 * k
                    marks.setdefault(g, []).append(
                        (key, _u16(b, rec), _anchor(b, marray + _u16(b, rec + 2)))
                    )
                for k, g in enumerate(bcov):
                    anchors = bases.setdefault(g, {})
                    if lookup.type == 5:  # ligature: the last component's anchors win
                        la = barray + _u16(b, barray + 2 + 2 * k)
                        for c in range(_u16(b, la)):
                            for cls in range(nclass):
                                off = _u16(b, la + 2 + 2 * (c * nclass + cls))
                                if off:
                                    anchors[(key, cls)] = _anchor(b, la + off)
                        continue
                    for cls in range(nclass):
                        off = _u16(b, barray + 2 + 2 * (k * nclass + cls))
                        if off:
                            anchors.setdefault((key, cls), _anchor(b, barray + off))
        return kinds

    def anchor_offset(self, kind: str, base: int, mark: int) -> tuple[int, int] | None:
        """How far the mark moves to sit on `base` ('base') or on a mark ('mark'), or None."""
        marks, bases = self._attachments[kind]
        targets = bases.get(base, {})
        for key, cls, (mx, my) in marks.get(mark, ()):
            anchor = targets.get((key, cls))
            if anchor is not None:
                return (anchor[0] - mx, anchor[1] - my)
        return None


@dataclass(frozen=True)
class Verdict:
    """How a font draws one combination, and whether it fits the cell at print size."""

    text: str
    method: str  # precomposed | ligature | anchored | spacing | missing | unanchored
    ok: bool
    top_mm: float | None = None  # ink above the cell top (positive = overflow)
    bottom_mm: float | None = None  # ink below the cell foot (positive = overflow)
    measured: str = "outlines"  # 'outlines' (glyf boxes) or 'em box' (CFF: typo metrics)
    note: str = ""

    @property
    def problem(self) -> str:
        """'' when the combination prints well, else a short description of the fault."""
        if self.method == "missing":
            return f"no glyph for {self.note}"
        if self.method == "unanchored":
            return f"mark not positioned: {self.note}"
        return "" if self.ok else self.note


def _codepoints(font: Font, text: str) -> tuple[list[int], str]:
    """The code points to shape (NFC when the font has them all, else NFD, else as
    given) and the form chosen."""
    for form in ("NFC", "NFD"):
        cps = [ord(c) for c in unicodedata.normalize(form, text)]
        if all(c in font.cmap for c in cps):
            return cps, form
    return [ord(c) for c in text], "as given"


def check(font: Font, text: str, size_pt: float, cell_mm: float) -> Verdict:
    """How `font` draws `text` (a letter and its marks), and its fit in a writing cell
    `cell_mm` high with the text set at `size_pt`."""
    cps, form = _codepoints(font, text)
    missing = [f"U+{c:04X} {unicodedata.name(chr(c), '')}" for c in cps if c not in font.cmap]
    if missing:
        return Verdict(text, "missing", False, note=", ".join(missing))
    before = [font.cmap[c] for c in cps]
    run = font.substitute(before)
    ink: list[tuple[int, int, int, int] | None] = []
    marks_left = [g for g in run if font.is_mark(g) and font.advance(g) == 0]
    if form == "NFC" and len(cps) == 1 and len(unicodedata.normalize("NFD", text)) > 1:
        method = "precomposed"
    elif not marks_left and len(run) < len(before):
        method = "ligature"
    elif not marks_left:
        method = "spacing"
    else:
        method = "anchored"
    base_i = 0
    prev_mark: tuple[int, tuple[int, int]] | None = None
    for i, g in enumerate(run):
        box = font.bbox(g)
        if not (font.is_mark(g) and font.advance(g) == 0):
            ink.append(box)
            base_i, prev_mark = i, None
            continue
        offset = None
        if prev_mark is not None:
            rel = font.anchor_offset("mark", prev_mark[0], g)
            if rel is not None:
                offset = (prev_mark[1][0] + rel[0], prev_mark[1][1] + rel[1])
        if offset is None:
            offset = font.anchor_offset("base", run[base_i], g)
        if offset is None:
            cp = next((c for c in cps if font.cmap[c] == g), None)
            name = unicodedata.name(chr(cp), f"glyph {g}") if cp is not None else f"glyph {g}"
            return Verdict(text, "unanchored", False, note=f"{name} has no anchor on this letter")
        if box is not None:
            ink.append((box[0], box[1] + offset[1], box[2], box[3] + offset[1]))
        prev_mark = (g, offset)
    top, bottom = _fit(font, ink, size_pt, cell_mm)
    measured = "outlines" if font.has_outline_boxes else "em box"
    over = [f"{v:.1f} mm {w}" for v, w in ((top, "above"), (bottom, "below")) if v > 0.05]
    note = (
        f"ink runs {' and '.join(over)} the {cell_mm:g} mm cell at {size_pt:g} pt" if over else ""
    )
    return Verdict(text, method, not over, round(top, 2), round(bottom, 2), measured, note)


def _fit(
    font: Font, ink: list[tuple[int, int, int, int] | None], size_pt: float, cell_mm: float
) -> tuple[float, float]:
    """How far (mm) the ink runs above the cell top and below its foot (negative = inside)."""
    scale = size_pt * PT_MM / font.units_per_em
    asc, desc = font.line_metrics()
    ys = [(bx[1], bx[3]) for bx in ink if bx is not None]
    if font.has_outline_boxes and ys:
        span = (min(y[0] for y in ys), max(y[1] for y in ys))
    else:
        span = (font.typo_descent, font.typo_ascent)
    baseline = (cell_mm - (asc + desc) * scale) / 2 + asc * scale  # from the cell top
    return span[1] * scale - baseline, baseline - span[0] * scale - cell_mm
