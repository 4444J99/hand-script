"""Confusable letters within one script: the sets, and drills to tell them apart.

A *confusable set* is two or more letters of one alphabet data file that a learner
mixes up. Sets come from four places, each recorded as the set's `basis`:

* ``literature`` - `confusables.json` (`hand-script.confusables/1`): sets taught as
  look-alikes, each with what tells the letters apart and the cited work whose letter
  table teaches them;
* ``strokes`` - computed from the `stroke_paths` of the files whose letters fill the
  grid (all drawn files except those on writing lines, `strokes.LINED`, and those in
  `SHAPE_SKIP`):
  every letter is resampled to `SAMPLES` points spaced evenly along its strokes on the
  100 x 100 grid, and two letters are a pair when the symmetric chamfer distance
  between their point sets (the larger of the two mean nearest-point distances) is at
  most `SHAPE_LIMIT`, or at most `MIRROR_LIMIT` after one is reflected left-right or
  top-bottom (a mirror image such as ㅏ / ㅓ);
* ``marks`` - computed from Unicode canonical decomposition (UAX #15): two letters of
  the file are a pair when one is the other plus combining marks (е / ё, ড / ড়);
* ``count`` - computed from per-letter stroke counts in a group (Ogham's `strokes` in
  an `aicme`): neighbours in the group differ by one stroke, the classic miscount.

A computed pair whose letters already stand together in a literature set is not
repeated; the literature set records the computed evidence instead.

Three printable sheets per script, all pure functions of the data (and, for the review
pack, of the practice log and the date), so byte-deterministic:

* `tell_apart_sheet` - each set with its letters large, names and sounds, what tells
  them apart and the source, then practice rows writing the letters side by side;
* `minimal_pairs_sheet` - for every pair of letters in a set, a circle-the-letter
  drill; then words from the file's founding-text passages with one confusable letter
  swapped for its partner, to pick the real word from the swap;
* `review_sheet` - a review pack weighted by the practice log's errors. Log entries may
  carry `confused` (``"シ/ツ"``: the two letters mixed up in that sitting, from
  ``hand-script log add --confused``); each logged confusion adds to the weight of the
  set holding both letters (twice for one in the last `RECENT_DAYS` days), the heaviest
  sets come first and get the longest drills, and a logged pair in no set becomes a
  set of its own. The log is only read.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import math
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from functools import cache
from html import escape
from importlib import resources
from pathlib import Path
from typing import Any

from hand_script import log, scripts, sheets, strokes, vocabulary
from hand_script.study_resources import load_study_resources

EXPECTED_SCHEMA = "hand-script.confusables/1"
BASES = ("literature", "strokes", "marks", "count", "log")
BASIS_LABEL = {
    "literature": "taught as look-alikes",
    "strokes": "computed from the stroke paths",
    "marks": "computed from Unicode decomposition",
    "count": "computed from the stroke counts",
    "log": "from the practice log",
}

SAMPLES = 32  # points per letter for the shape comparison
SHAPE_LIMIT = 4.0  # chamfer distance (grid units of 100) for a same-orientation pair
MIRROR_LIMIT = 1.0  # stricter limit for a reflected pair: only near-exact mirror images
# The limits are calibrated on letters that fill the 100 x 100 cell (kana, Hangul jamo,
# Hanzi, the Brahmic letters). Small letters drawn on writing lines (`strokes.LINED`:
# Latin, Greek, Cyrillic, Old English, Armenian, Georgian) sit much closer together, so
# at these limits nearly every pair of round letters would match; their sets come from
# the literature and marks.
# Ethiopic letters fill the cell but are built from the same few legs, arches and bars
# (ሀ ለ በ ዘ ...), so at these limits letters no learner mixes up pair off; its sets come
# from the literature (the Amharic letters and their bases).
SHAPE_SKIP = frozenset({"ethiopic"})
# A lined script is compared only where a limit is calibrated for it. Georgian's
# Mkhedruli letters are single round strokes on the writing lines; at 2.0 only the three
# closest pairs (დ / ღ, მ / ძ, თ / ო) match, where the cell-filling limit of 4.0 would
# pair about half of the 38 letters. The other lined scripts keep to the literature.
LINED_LIMITS = {"georgian": 2.0}
RECENT_DAYS = 30  # a logged confusion this recent counts twice
REVIEW_SETS = 8  # sets in a review pack by default
CELLS_PER_ROW = 10
WORDS_PER_SET = 6  # word-level minimal pairs per set


class ConfusableError(ValueError):
    """Raised when `confusables.json` breaks a structural or inventory invariant."""


@dataclass(frozen=True)
class Letter:
    """One letter of a script as the drills show it."""

    glyph: str
    name: str
    sound: str

    def label(self) -> str:
        """Name and sound, e.g. ``nu (n)``; just the name when they are the same."""
        return self.name if self.name == self.sound else f"{self.name} ({self.sound})"


@dataclass(frozen=True)
class ConfusableSet:
    """Letters of one script a learner mixes up, with what tells them apart."""

    letters: tuple[Letter, ...]
    tell: str
    basis: str
    source: str  # full citation, or what the computation was
    evidence: tuple[str, ...] = field(default=())  # computed results that agree

    @property
    def glyphs(self) -> tuple[str, ...]:
        """The letters' glyphs, in set order."""
        return tuple(x.glyph for x in self.letters)

    def holds(self, a: str, b: str) -> bool:
        """Whether both glyphs are letters of this set."""
        return a in self.glyphs and b in self.glyphs


# --- the registry -------------------------------------------------------------------


def _all_letters(script: dict) -> list[dict]:
    return list(script["letters"]) + [
        x for supp in sheets.supplements(script) for x in supp["letters"]
    ]


def inventory(script: dict) -> dict[str, Letter]:
    """Every letter form of the file (letters and supplements; each practice form), by glyph.

    Glyphs are in Unicode Normalization Form C, as words are compared.
    """
    out: dict[str, Letter] = {}
    for x in _all_letters(script):
        forms = [x["upper"], x["lower"], *x.get("practice", [])]
        for f in forms:
            if f:
                g = unicodedata.normalize("NFC", f)
                out.setdefault(g, Letter(g, x["name"], x["sound"]))
    return out


def _require_str(mapping: dict[str, Any], key: str, ctx: str) -> str:
    val = mapping.get(key)
    if not isinstance(val, str) or not val.strip():
        raise ConfusableError(f"{ctx}: missing or empty string '{key}'")
    return val


def parse(raw: Any) -> dict[str, Any]:
    """Validate a decoded `confusables.json` against every alphabet data file.

    Every alphabet data file must have an entry, with at least one set or a `gap`
    saying why it has none; every set needs two or more different letters of the
    file, a `tell` note and a known source.

    Raises:
        ConfusableError: On the first broken invariant.
    """
    if not isinstance(raw, dict):
        raise ConfusableError("confusables root must be a JSON object")
    schema = _require_str(raw, "schema", "confusables")
    if schema != EXPECTED_SCHEMA:
        raise ConfusableError(f"unsupported schema '{schema}' (expected '{EXPECTED_SCHEMA}')")
    _require_str(raw, "scope", "confusables")
    sources = raw.get("sources")
    if not isinstance(sources, dict) or not sources:
        raise ConfusableError("confusables.sources must be a non-empty object")
    for k in sources:
        _require_str(sources, k, "sources")
    entries = raw.get("scripts")
    if not isinstance(entries, dict):
        raise ConfusableError("confusables.scripts must be an object")
    available = scripts.available()
    unknown = sorted(set(entries) - set(available))
    if unknown:
        raise ConfusableError(f"unknown alphabet data file(s): {', '.join(unknown)}")
    missing = sorted(set(available) - set(entries))
    if missing:
        raise ConfusableError(f"no entry for: {', '.join(missing)}")
    used: set[str] = set()
    for sid in available:
        entry = entries[sid]
        ctx = f"scripts.{sid}"
        if not isinstance(entry, dict) or not isinstance(entry.get("sets"), list):
            raise ConfusableError(f"{ctx} must be an object with a 'sets' list")
        if not entry["sets"]:
            _require_str(entry, "gap", ctx)
            continue
        if entry.get("gap"):
            raise ConfusableError(f"{ctx}: a script with sets has no gap")
        default = entry.get("source", "")
        inv = inventory(scripts.load(sid))
        seen: set[frozenset[str]] = set()
        for i, s in enumerate(entry["sets"]):
            sctx = f"{ctx}.sets[{i}]"
            if not isinstance(s, dict):
                raise ConfusableError(f"{sctx} must be an object")
            letters = s.get("letters")
            if not isinstance(letters, list) or len(letters) < 2:
                raise ConfusableError(f"{sctx}: needs two or more letters")
            if len(set(letters)) != len(letters):
                raise ConfusableError(f"{sctx}: repeats a letter")
            for g in letters:
                if not isinstance(g, str) or unicodedata.normalize("NFC", g) not in inv:
                    raise ConfusableError(f"{sctx}: {g!r} is not a letter of {sid}")
            key = frozenset(letters)
            if key in seen:
                raise ConfusableError(f"{sctx}: duplicate set {' '.join(letters)}")
            seen.add(key)
            _require_str(s, "tell", sctx)
            src = s.get("source", default)
            if src not in sources:
                raise ConfusableError(f"{sctx}: unknown source {src!r}")
            used.add(str(src))
    unused = sorted(set(sources) - used)
    if unused:
        raise ConfusableError(f"sources never cited: {', '.join(unused)}")
    return raw


@cache
def load(path: Path | None = None) -> dict[str, Any]:
    """Load and validate the registry from `path` or the packaged data."""
    if path is None:
        text = resources.files("hand_script.data").joinpath("confusables.json").read_text("utf-8")
    else:
        text = path.read_text(encoding="utf-8")
    return parse(json.loads(text))


# --- computed sets: stroke shapes -----------------------------------------------------


def _polyline(path: str, per: int = 16) -> list[tuple[float, float]]:
    """A stroke path flattened to points: `per` points along every L or Q segment."""
    segments = strokes.parse(path)
    cur = segments[0][1]
    pts = [(cur[0], cur[1])]
    for cmd, nums in segments[1:]:
        for k in range(1, per + 1):
            t = k / per
            if cmd == "L":
                pts.append((cur[0] + (nums[0] - cur[0]) * t, cur[1] + (nums[1] - cur[1]) * t))
            else:
                cx, cy, x, y = nums
                u = 1 - t
                pts.append(
                    (
                        u * u * cur[0] + 2 * u * t * cx + t * t * x,
                        u * u * cur[1] + 2 * u * t * cy + t * t * y,
                    )
                )
        cur = nums[-2:]
    return pts


def shape_points(paths: list[str] | tuple[str, ...], n: int = SAMPLES) -> list[tuple[float, float]]:
    """About `n` points spaced evenly along all of a letter's strokes (at least 2 per stroke)."""
    polys = [_polyline(p) for p in paths]
    cums = []
    for pl in polys:
        cum = [0.0]
        for a, b in itertools.pairwise(pl):
            cum.append(cum[-1] + math.dist(a, b))
        cums.append(cum)
    total = sum(c[-1] for c in cums) or 1.0
    out: list[tuple[float, float]] = []
    for pl, cum in zip(polys, cums, strict=True):
        length = cum[-1]
        k = max(2, round(n * length / total))
        j = 0
        for i in range(k):
            s = length * i / (k - 1)
            while j < len(cum) - 2 and cum[j + 1] < s:
                j += 1
            seg = (cum[j + 1] - cum[j]) or 1.0
            t = (s - cum[j]) / seg
            a, b = pl[j], pl[j + 1]
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return out


def chamfer(a: list[tuple[float, float]], b: list[tuple[float, float]]) -> float:
    """Symmetric chamfer distance: the larger of the two mean nearest-point distances."""
    ab = sum(min(math.dist(p, q) for q in b) for p in a) / len(a)
    ba = sum(min(math.dist(p, q) for q in a) for p in b) / len(b)
    return max(ab, ba)


def shape_distance(paths_a: list[str], paths_b: list[str]) -> tuple[float, str]:
    """The shape distance of two letters and how it was reached.

    Returns `(distance, relation)`; `relation` is ``same shape``, ``mirror image
    (left-right)`` or ``mirror image (top-bottom)``, whichever is closest, where a
    reflection only counts when it is within `MIRROR_LIMIT`.
    """
    a, b = shape_points(paths_a), shape_points(paths_b)
    same = chamfer(a, b)
    best = (same, "same shape")
    for label, pts in (
        ("mirror image (left-right)", [(strokes.GRID - x, y) for x, y in b]),
        ("mirror image (top-bottom)", [(x, strokes.GRID - y) for x, y in b]),
    ):
        d = chamfer(a, pts)
        if d <= MIRROR_LIMIT and d < best[0]:
            best = (d, label)
    return best


@cache
def _stroke_pairs(sid: str) -> tuple[tuple[str, str, float, str], ...]:
    script = scripts.load(sid)
    if sid in SHAPE_SKIP or not strokes.has_strokes(script):
        return ()
    if sid in strokes.LINED and sid not in LINED_LIMITS:
        return ()
    same_limit = LINED_LIMITS.get(sid, SHAPE_LIMIT)
    drawn = [
        (unicodedata.normalize("NFC", x["lower"] or x["upper"]), x["stroke_paths"])
        for x in _all_letters(script)
        if x.get("stroke_paths")
    ]
    out = []
    for (ga, pa), (gb, pb) in itertools.combinations(drawn, 2):
        d, rel = shape_distance(pa, pb)
        limit = same_limit if rel == "same shape" else MIRROR_LIMIT
        if d <= limit:
            out.append((ga, gb, round(d, 1), rel))
    return tuple(out)


def stroke_pairs(script: dict) -> tuple[tuple[str, str, float, str], ...]:
    """Letter pairs close in shape by their stroke paths: `(a, b, distance, relation)`."""
    return _stroke_pairs(script["id"])


# --- computed sets: marks and counts ------------------------------------------------------


def mark_pairs(script: dict) -> list[tuple[str, str, str]]:
    """Pairs `(base, marked, marks)` where `marked` is `base` plus combining marks (NFD).

    Each letter is compared by its main form (small letter where the file has case).
    """
    main = [unicodedata.normalize("NFC", x["lower"] or x["upper"]) for x in _all_letters(script)]
    decomposed = {g: unicodedata.normalize("NFD", g) for g in main}
    out = []
    for base, bd in decomposed.items():
        for marked, md in decomposed.items():
            if marked == base or not md.startswith(bd) or len(md) == len(bd):
                continue
            rest = md[len(bd) :]
            if all(unicodedata.category(c).startswith("M") for c in rest):
                names = ", ".join(unicodedata.name(c, f"U+{ord(c):04X}").lower() for c in rest)
                out.append((base, marked, names))
    return out


def count_pairs(script: dict) -> list[tuple[str, str, str, int]]:
    """Pairs `(a, b, group, strokes)` of letters in one group whose stroke counts differ by one."""
    by_group: dict[str, list[tuple[int, str]]] = {}
    for x in _all_letters(script):
        if isinstance(x.get("strokes"), int) and x.get("aicme"):
            g = unicodedata.normalize("NFC", x["lower"] or x["upper"])
            by_group.setdefault(x["aicme"], []).append((x["strokes"], g))
    out = []
    for group, items in by_group.items():
        items.sort()
        for (na, a), (nb, b) in itertools.pairwise(items):
            if nb - na == 1:
                out.append((a, b, group, na))
    return out


# --- all sets of a script ---------------------------------------------------------------


def sets(script: dict) -> list[ConfusableSet]:
    """Every confusable set of a script: the literature sets, then the computed ones."""
    return list(_sets(script["id"]))


@cache
def _sets(sid: str) -> tuple[ConfusableSet, ...]:
    script = scripts.load(sid)
    reg = load()
    entry = reg["scripts"][script["id"]]
    inv = inventory(script)
    out: list[ConfusableSet] = []
    computed: list[tuple[str, str, str, str, str]] = []  # (a, b, basis, tell, source)
    for a, b, d, rel in stroke_pairs(script):
        computed.append(
            (
                a,
                b,
                "strokes",
                f"{rel.capitalize()} by the stroke paths: distance {d:.1f} on the 100-unit "
                "grid. Compare the strokes one by one on the letter sheet.",
                f"Stroke paths of {script['id']}.json ({script['stroke_source']}); "
                f"symmetric chamfer distance over {SAMPLES} points, limit "
                f"{LINED_LIMITS.get(script['id'], SHAPE_LIMIT):g} "
                f"(mirror images {MIRROR_LIMIT:g}).",
            )
        )
    for base, marked, marks in mark_pairs(script):
        computed.append(
            (
                base,
                marked,
                "marks",
                f"{marked} is {base} with {marks} added.",
                "Unicode canonical decomposition (Unicode Standard Annex #15, NFD).",
            )
        )
    for a, b, group, n in count_pairs(script):
        computed.append(
            (
                a,
                b,
                "count",
                f"Both in the {group}: {a} has {n} stroke{'s' if n > 1 else ''}, "
                f"{b} has {n + 1}. Count the strokes.",
                f"Stroke counts in {script['id']}.json.",
            )
        )
    evidence: dict[int, list[str]] = {}
    lit = entry["sets"]
    for i, s in enumerate(lit):
        glyphs = [unicodedata.normalize("NFC", g) for g in s["letters"]]
        evidence[i] = [
            f"{a} / {b}: {BASIS_LABEL[basis]}"
            for a, b, basis, _, _ in computed
            if a in glyphs and b in glyphs
        ]
    for i, s in enumerate(lit):
        glyphs = [unicodedata.normalize("NFC", g) for g in s["letters"]]
        out.append(
            ConfusableSet(
                tuple(inv[g] for g in glyphs),
                s["tell"],
                "literature",
                reg["sources"][s.get("source", entry["source"])],
                tuple(evidence[i]),
            )
        )
    for a, b, basis, tell, source in computed:
        if any(x.holds(a, b) for x in out):
            continue
        out.append(ConfusableSet((inv[a], inv[b]), tell, basis, source))
    return tuple(out)


def gap(script: dict) -> str:
    """Why a script has no confusable set ("" when it has some)."""
    if sets(script):
        return ""
    return load()["scripts"][script["id"]].get("gap", "")


def audit(script: dict) -> str:
    """The recorded source audit of a script (what was checked and found), "" if none."""
    return load()["scripts"][script["id"]].get("gap", "")


def pairs(cset: ConfusableSet) -> list[tuple[Letter, Letter]]:
    """Every two-letter combination of a set, in set order."""
    return list(itertools.combinations(cset.letters, 2))


# --- deterministic order --------------------------------------------------------------


def _shuffled(items: list[Any], seed: str) -> list[Any]:
    """`items` in an order fixed by `seed` (SHA-256 of seed and position), the same every run."""
    keyed = [
        (hashlib.sha256(f"{seed}:{i}".encode()).hexdigest(), i, x) for i, x in enumerate(items)
    ]
    return [x for _, _, x in sorted(keyed, key=lambda t: (t[0], t[1]))]


# --- minimal pairs ----------------------------------------------------------------------


@dataclass(frozen=True)
class WordPair:
    """A passage word and the same word with one confusable letter swapped."""

    word: str
    gloss: str
    source: str  # the passage line it first occurs in
    original: Letter
    swapped: Letter
    partner: str  # the word with the swap
    partner_is_word: bool  # the swapped form is itself a word of the passages


_HANGUL_POS = ("CHOSEONG", "JUNGSEONG", "JONGSEONG")


def _hangul_swap(word: str, a: str, b: str) -> str | None:
    """Swap the first jamo `a` for `b` (compatibility letters) inside Hangul syllables."""
    a_name = unicodedata.name(a, "").removeprefix("HANGUL LETTER ")
    b_name = unicodedata.name(b, "").removeprefix("HANGUL LETTER ")
    if not a_name or not b_name:
        return None
    for i, syl in enumerate(word):
        jamo = unicodedata.normalize("NFD", syl)
        for j, ch in enumerate(jamo):
            name = unicodedata.name(ch, "")
            for pos in _HANGUL_POS:
                if name == f"HANGUL {pos} {a_name}":
                    try:
                        repl = unicodedata.lookup(f"HANGUL {pos} {b_name}")
                    except KeyError:
                        return None
                    new = unicodedata.normalize("NFC", jamo[:j] + repl + jamo[j + 1 :])
                    if len(new) != 1:
                        return None
                    return word[:i] + new + word[i + 1 :]
    return None


def swap(word: str, a: str, b: str, glyphs: set[str]) -> str | None:
    """`word` with its first letter `a` replaced by `b`, or None if `a` does not occur.

    An occurrence of `a` that is the start of a longer letter of the file (ড inside ড়)
    is not `a`. Hangul compatibility letters are matched inside syllable blocks.
    """
    w = unicodedata.normalize("NFC", word)
    if a[:1] and "HANGUL LETTER" in unicodedata.name(a[0], ""):
        return _hangul_swap(w, a, b)
    start = 0
    while (i := w.find(a, start)) != -1:
        after = w[i + len(a) : i + len(a) + 1]
        longer = after and any(g != a and g.startswith(a + after) for g in glyphs)
        if not longer:
            return unicodedata.normalize("NFC", w[:i] + b + w[i + len(a) :])
        start = i + 1
    return None


def word_pairs(script: dict, cset: ConfusableSet, limit: int = WORDS_PER_SET) -> list[WordPair]:
    """Passage words holding a letter of the set, each with that letter swapped for another.

    Words are taken in order of first use (`vocabulary.vocabulary`); each word gives at
    most one pair (the first letter of the set, in set order, that occurs in it, swapped
    for the first other letter of the set), up to `limit` pairs in all.
    """
    words = vocabulary.vocabulary(script)
    known = {vocabulary.key(w.form) for w in words}
    glyphs = set(inventory(script))
    out: list[WordPair] = []
    for w in words:
        for x, y in itertools.permutations(cset.letters, 2):
            partner = swap(w.form, x.glyph, y.glyph, glyphs)
            if partner is None or partner == w.form:
                continue
            out.append(
                WordPair(
                    w.form,
                    w.gloss,
                    w.occurrences[0].source,
                    x,
                    y,
                    partner,
                    vocabulary.key(partner) in known,
                )
            )
            if len(out) >= limit:
                return out
            break  # one swap per word and set keeps the drill varied
    return out


# --- the practice log -------------------------------------------------------------------


def log_scripts(sid: str) -> set[str]:
    """Script names a log entry may use for this file: its id, and its alias when the alias
    names no data file of its own (``kana`` for hiragana and katakana)."""
    names = {sid}
    alias = load_study_resources().aliases.get(sid)
    if alias and alias not in scripts.available():
        names.add(alias)
    return names


def parse_confused(value: str) -> tuple[str, str]:
    """Split one logged confusion, ``"シ/ツ"``, into its two letters (NFC).

    Raises:
        ValueError: Unless it is two different non-empty letters joined by one ``/``.
    """
    a, b = log.check_confused(value).split("/")
    return a, b


@dataclass(frozen=True)
class Logged:
    """The logged confusions of one script up to a date."""

    weights: dict[frozenset[str], int]  # pair -> weight (recent confusions count twice)
    counts: dict[frozenset[str], int]  # pair -> times logged
    ignored: tuple[str, ...]  # logged pairs that are not two letters of the file


def logged(script: dict, entries: list[dict], today: date) -> Logged:
    """Tally the `confused` pairs of the script's log entries dated on or before `today`."""
    names = log_scripts(script["id"])
    inv = inventory(script)
    weights: dict[frozenset[str], int] = {}
    counts: dict[frozenset[str], int] = {}
    ignored: list[str] = []
    for e in entries:
        if e["script"] not in names:
            continue
        day = date.fromisoformat(e["date"])
        if day > today:
            continue
        for value in e.get("confused") or []:
            a, b = parse_confused(value)
            if a not in inv or b not in inv:
                if value not in ignored:
                    ignored.append(value)
                continue
            k = frozenset({a, b})
            counts[k] = counts.get(k, 0) + 1
            weights[k] = weights.get(k, 0) + (2 if (today - day).days < RECENT_DAYS else 1)
    return Logged(weights, counts, tuple(ignored))


@dataclass(frozen=True)
class ReviewSet:
    """One set in a review pack: its weight from the log and its two drills."""

    cset: ConfusableSet
    weight: int  # 0 when the log records no confusion in the set
    times: int  # logged confusions in the set
    read: tuple[Letter, ...]  # letters to read aloud and name
    write: tuple[Letter, ...]  # letters to write from their names


def drill_length(cset: ConfusableSet, weight: int) -> int:
    """Items in each drill: two per letter (at least 6) plus two per unit of weight, up to 20."""
    return min(20, max(6, 2 * len(cset.letters)) + 2 * weight)


def _sequence(letters: tuple[Letter, ...], n: int, seed: str) -> tuple[Letter, ...]:
    base = [letters[i % len(letters)] for i in range(n)]
    return tuple(_shuffled(base, seed))


def review(
    script: dict, entries: list[dict], today: date, n_sets: int = REVIEW_SETS
) -> tuple[list[ReviewSet], Logged]:
    """The review pack: the `n_sets` heaviest sets by logged confusions, with their drills.

    Sets are ordered by weight (heaviest first), then in their usual order. A logged
    pair that is in no set becomes a set of its own (basis ``log``). The drill order is
    fixed by the script, the date and the set, so the same log and date give the same pack.

    Raises:
        ValueError: If `n_sets` is less than 1.
    """
    if n_sets < 1:
        raise ValueError("a review pack needs at least one set")
    tally = logged(script, entries, today)
    inv = inventory(script)
    all_sets = list(sets(script))
    for pair in sorted(tally.weights, key=lambda p: sorted(p)):
        a, b = sorted(pair)
        if not any(s.holds(a, b) for s in all_sets):
            all_sets.append(
                ConfusableSet(
                    (inv[a], inv[b]),
                    "Logged as confused in the practice log; no shape note is recorded for "
                    "this pair. Write the two side by side and name what differs.",
                    "log",
                    "The practice log.",
                )
            )

    def weight(s: ConfusableSet) -> tuple[int, int]:
        w = t = 0
        for pair, v in tally.weights.items():
            a, b = sorted(pair)
            if s.holds(a, b):
                w += v
                t += tally.counts[pair]
        return w, t

    scored = [(weight(s), i, s) for i, s in enumerate(all_sets)]
    scored.sort(key=lambda x: (-x[0][0], x[1]))
    out = []
    for (w, t), _i, s in scored[:n_sets]:
        n = drill_length(s, w)
        seed = f"{script['id']}|{today.isoformat()}|{'|'.join(s.glyphs)}"
        out.append(
            ReviewSet(
                s,
                w,
                t,
                _sequence(s.letters, n, seed + "|read"),
                _sequence(s.letters, n, seed + "|write"),
            )
        )
    return out, tally


# --- printable sheets -------------------------------------------------------------------

CSS_EXTRA = (
    "h2.set{font-size:11pt;margin:5mm 0 1mm;page-break-after:avoid}"
    "table.tell{width:100%;border-collapse:collapse;margin:1mm 0 1mm;page-break-inside:avoid}"
    "table.tell td{border:0.2mm solid #ddd;padding:1mm 2mm;text-align:center;vertical-align:top;"
    "font-size:8.5pt}"
    "table.tell td .big{display:block;font-size:30pt;line-height:1.25}"
    ".note{font-size:9pt;margin:1mm 0}"
    ".src{font-size:7.5pt;color:#777;margin:0 0 1mm}"
    ".ev{font-size:7.5pt;color:#777;margin:0 0 1mm}"
    "table.drill{width:100%;border-collapse:collapse;table-layout:fixed;margin:1mm 0 2mm;"
    "page-break-inside:avoid}"
    "table.drill td{border:0.2mm solid #ccc;text-align:center;vertical-align:middle;"
    "height:12mm;font-size:22pt;padding:0}"
    "table.drill td.p{font-size:7.5pt;line-height:1.2;padding:0.5mm}"
    "table.drill td.b{height:10mm}"
    "table.pick{width:100%;border-collapse:collapse;font-size:9pt;margin:1mm 0 2mm}"
    "table.pick tr{page-break-inside:avoid}"
    "table.pick th{text-align:left;font-size:8pt;color:#666;border-bottom:0.3mm solid #999;"
    "padding:1mm}"
    "table.pick td{border-bottom:0.2mm solid #ddd;padding:1mm;vertical-align:middle}"
    "table.pick td.n{width:6%;color:#888}"
    "table.pick td.g{width:16%;font-size:20pt;text-align:center}"
    "table.pick td.w{width:22%;font-size:15pt}"
    "table.pick td.blank{width:18%;border-bottom:0.35mm solid #47a}"
    "ol.key{font-size:8.5pt;line-height:1.4;margin:1mm 0 0 5mm;padding:0}"
    "ol.key li{page-break-inside:avoid}"
    ".fold{border-top:0.4mm dashed #999;margin-top:6mm;padding-top:2mm;page-break-before:always}"
    ".gap{font-size:10pt;margin:4mm 0}"
)


def _font(script: dict) -> str:
    return f' style="font-family:{escape(script["font"])}"'


def _g(script: dict, glyph: str) -> str:
    """A glyph in the script's font, isolated so right-to-left letters keep their place."""
    return f"<bdi{_font(script)}>{escape(glyph)}</bdi>"


def _set_title(script: dict, cset: ConfusableSet, n: int) -> str:
    glyphs = " ".join(_g(script, g) for g in cset.glyphs)
    return (
        f'<h2 class="set">{n}. {glyphs} <span class="src">({BASIS_LABEL[cset.basis]})</span></h2>'
    )


def _set_head(script: dict, cset: ConfusableSet, n: int) -> str:
    cells = "".join(
        f'<td><span class="big"{_font(script)}>{escape(x.glyph)}</span>{escape(x.label())}</td>'
        for x in cset.letters
    )
    ev = (
        f'<div class="ev">Also found by computation: {escape("; ".join(cset.evidence))}.</div>'
        if cset.evidence
        else ""
    )
    return (
        _set_title(script, cset, n)
        + f'<table class="tell"><tr>{cells}</tr></table>'
        + f'<div class="note">{escape(cset.tell)}</div>'
        + f'<div class="src">Source: {escape(cset.source)}</div>'
        + ev
    )


def _gap_page(script: dict, title: str) -> str:
    return sheets._page(
        title,
        f'<h1>{escape(title)}</h1><div class="gap">{escape(gap(script))}</div>',
        script["direction"],
        script["font"],
        CSS_EXTRA,
    )


def tell_apart_sheet(script: dict) -> str:
    """Each set: its letters large with names and sounds, what tells them apart, the source,
    then practice rows (model, light copy, blanks) for each letter, one after another."""
    title = f"{script['name']} confusable letters: tell them apart"
    found = sets(script)
    if not found:
        return _gap_page(script, title)
    rtl = script["direction"] == "rtl"
    parts = []
    for n, cset in enumerate(found, 1):
        parts.append(_set_head(script, cset, n))
        entries = [{"name": x.name, "sound": x.sound, "practice": [x.glyph]} for x in cset.letters]
        parts += sheets._letter_rows(entries, rtl, 1, 7)
    head = (
        f"<h1>{escape(title)}</h1>"
        f'<div class="sub">{len(found)} sets. Say what tells the letters apart, trace the '
        "model, copy the light letter, then write each letter in the blank cells, saying its "
        "name as you write it.</div>"
    )
    return sheets._page(
        title, head + "".join(parts), script["direction"], script["font"], CSS_EXTRA
    )


def _pick_rows(script: dict, found: list[ConfusableSet]) -> tuple[list[str], list[str]]:
    """Circle-the-letter rows and their answers, for every pair of every set."""
    rows, answers = [], []
    n = 0
    for k, cset in enumerate(found, 1):
        for a, b in pairs(cset):
            n += 1
            seed = f"{script['id']}|pick|{a.glyph}|{b.glyph}"
            first, second = _shuffled([a, b], seed)
            target = _shuffled([a, b], seed + "|target")[0]
            rows.append(
                f'<tr><td class="n">{n}</td><td class="g">{_g(script, first.glyph)}</td>'
                f'<td class="g">{_g(script, second.glyph)}</td>'
                f"<td>circle {escape(target.label())}</td>"
                f'<td class="blank"></td><td class="n">set {k}</td></tr>'
            )
            answers.append(f"<li>{_g(script, target.glyph)} {escape(target.label())}</li>")
    return rows, answers


def minimal_pairs_sheet(script: dict) -> str:
    """Letter pairs to tell apart, then passage words against the same word with a letter
    swapped; the answers follow, under a fold line, on their own page."""
    title = f"{script['name']} confusable letters: minimal pairs"
    found = sets(script)
    if not found:
        return _gap_page(script, title)
    rows, answers = _pick_rows(script, found)
    d = ' dir="rtl"' if script["direction"] == "rtl" else ""
    word_rows, word_answers = [], []
    n = 0
    for k, cset in enumerate(found, 1):
        for wp in word_pairs(script, cset):
            n += 1
            seed = f"{script['id']}|word|{wp.word}|{wp.partner}"
            first, second = _shuffled([wp.word, wp.partner], seed)
            word_rows.append(
                f'<tr><td class="n">{n}</td>'
                f'<td class="w"{d}{_font(script)}>{escape(first)}</td>'
                f'<td class="w"{d}{_font(script)}>{escape(second)}</td>'
                f'<td>{escape(wp.gloss)}</td><td class="blank"></td>'
                f'<td class="n">set {k}</td></tr>'
            )
            note = (
                f"the other, with {wp.swapped.label()}, is also a passage word"
                if wp.partner_is_word
                else f"the other has {wp.swapped.label()} for {wp.original.label()}"
            )
            word_answers.append(
                f"<li><bdi{d}{_font(script)}>{escape(wp.word)}</bdi> "
                f"({escape(wp.source)}); {escape(note)}</li>"
            )
    words_block = (
        '<h2 class="set">B. Which is the passage word?</h2>'
        '<div class="sub">Each row is a word from the founding-text passages and the same word '
        "with one confusable letter swapped. Circle the passage word (its meaning is given), "
        "then copy it on the blue line.</div>"
        '<table class="pick"><tr><th>#</th><th>one</th><th>other</th><th>meaning</th>'
        f"<th>write it</th><th>set</th></tr>{''.join(word_rows)}</table>"
        if word_rows
        else '<h2 class="set">B. Which is the passage word?</h2>'
        '<div class="sub">No word of the founding-text passages holds a letter of these sets, '
        "so this file has no word-level pairs yet.</div>"
    )
    body = (
        f"<h1>{escape(title)}</h1>"
        '<div class="sub">Pairs that differ in one confusable letter. Work down the page, '
        "then check your answers on the last page.</div>"
        '<h2 class="set">A. Circle the letter named</h2>'
        '<table class="pick"><tr><th>#</th><th>one</th><th>other</th><th>circle</th>'
        f"<th>write it</th><th>set</th></tr>{''.join(rows)}</table>"
        + words_block
        + '<div class="fold"><h2 class="set">Answers</h2>'
        f'<h2 class="set">A.</h2><ol class="key">{"".join(answers)}</ol>'
        + (
            f'<h2 class="set">B.</h2><ol class="key">{"".join(word_answers)}</ol>'
            if word_answers
            else ""
        )
        + _sources(script, found)
        + "</div>"
    )
    return sheets._page(title, body, script["direction"], script["font"], CSS_EXTRA)


def _sources(script: dict, found: list[ConfusableSet]) -> str:
    cited = []
    for s in found:
        if s.source not in cited:
            cited.append(s.source)
    items = "".join(f"<li>{escape(c)}</li>" for c in cited)
    return f'<h2 class="set">Sources</h2><ol class="key">{items}</ol>'


def _drill_rows(script: dict, seq: tuple[Letter, ...], show: str) -> str:
    """Rows of `CELLS_PER_ROW`: the glyphs over blanks (`read`), or names over blanks (`write`)."""
    out = []
    for start in range(0, len(seq), CELLS_PER_ROW):
        chunk = seq[start : start + CELLS_PER_ROW]
        pad = CELLS_PER_ROW - len(chunk)
        if show == "read":
            top = "".join(f"<td{_font(script)}>{escape(x.glyph)}</td>" for x in chunk)
        else:
            top = "".join(f'<td class="p">{escape(x.label())}</td>' for x in chunk)
        top += "<td></td>" * pad
        blanks = '<td class="b"></td>' * CELLS_PER_ROW
        out.append(f'<table class="drill"><tr>{top}</tr><tr>{blanks}</tr></table>')
    return "".join(out)


def review_sheet(script: dict, entries: list[dict], today: date, n_sets: int = REVIEW_SETS) -> str:
    """The review pack: the heaviest sets by the log's errors, a reading and a writing drill
    for each, and the answer key on the last page."""
    title = f"{script['name']} confusable letters: review pack {today.isoformat()}"
    if not sets(script) and not entries:
        return _gap_page(script, title)
    chosen, tally = review(script, entries, today, n_sets)
    if not chosen:
        return _gap_page(script, title)
    logged_total = sum(tally.counts.values())
    if logged_total:
        intro = (
            f"Weighted by the practice log: {logged_total} logged confusion"
            f"{'s' if logged_total != 1 else ''} up to {today.isoformat()} (those in the last "
            f"{RECENT_DAYS} days count twice). The heaviest sets come first and get the "
            "longest drills."
        )
    else:
        intro = (
            "The practice log records no confused letters for this script yet, so every set "
            "has the same weight. Log a mix-up with "
            "<code>hand-script log add SCRIPT --confused A/B</code> to weight the next pack."
        )
    ignored = (
        f'<div class="src">Logged pairs that are not two letters of this file, ignored: '
        f"{escape(', '.join(tally.ignored))}.</div>"
        if tally.ignored
        else ""
    )
    parts, key = [], []
    for n, rs in enumerate(chosen, 1):
        weight = (
            f"logged {rs.times} time{'s' if rs.times != 1 else ''}, weight {rs.weight}"
            if rs.times
            else "not logged"
        )
        parts.append(_set_head(script, rs.cset, n))
        parts.append(f'<div class="src">{escape(weight)}; {len(rs.read)} items per drill.</div>')
        parts.append(
            '<div class="note"><b>Read:</b> write each letter\'s name or sound '
            "in the box below it.</div>"
        )
        parts.append(_drill_rows(script, rs.read, "read"))
        parts.append(
            '<div class="note"><b>Write:</b> write the letter named in the box below.</div>'
        )
        parts.append(_drill_rows(script, rs.write, "write"))
        key.append(
            f"<li><b>Set {n}.</b> Read: {escape(', '.join(x.label() for x in rs.read))}. "
            f"Write: {' '.join(_g(script, x.glyph) for x in rs.write)}</li>"
        )
    body = (
        f"<h1>{escape(title)}</h1>"
        f'<div class="sub">{intro}</div>{ignored}'
        + "".join(parts)
        + '<div class="fold"><h2 class="set">Answers</h2>'
        f'<ol class="key">{"".join(key)}</ol>'
        + _sources(script, [rs.cset for rs in chosen])
        + "</div>"
    )
    return sheets._page(title, body, script["direction"], script["font"], CSS_EXTRA)


# --- text and JSON --------------------------------------------------------------------


def to_dict(script: dict) -> dict:
    """The sets as plain data, for `hand-script confusables --json`."""
    return {
        "script": script["id"],
        "gap": gap(script),
        "audit": audit(script),
        "sets": [
            {
                "letters": [
                    {"glyph": x.glyph, "name": x.name, "sound": x.sound} for x in s.letters
                ],
                "tell": s.tell,
                "basis": s.basis,
                "source": s.source,
                "evidence": list(s.evidence),
            }
            for s in sets(script)
        ],
    }


def format_sets(script: dict) -> str:
    """The sets as the text `hand-script confusables ID` prints."""
    found = sets(script)
    if not found:
        return f"{script['name']}: {gap(script)}"
    lines = [f"{script['name']}: {len(found)} confusable sets"]
    for n, s in enumerate(found, 1):
        letters = "  ".join(f"{x.glyph} {x.label()}" for x in s.letters)
        lines.append(f"{n:>3}. [{s.basis}] {letters}")
        lines.append(f"     {s.tell}")
    return "\n".join(lines)
