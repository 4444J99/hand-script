"""Self-assessment: a printable scoring rubric per script, and the scores the log records.

`rubric_sheet(script)` renders `<id>-rubric.html`: one row per criterion the learner
scores a written page against, each with what to look for in this script, the four
levels of the scale, a drawn good example, a drawn poor example and a box for the
score. The criteria are `log.SCORE_CRITERIA`:

- **proportion**: letters keep the script's frame (a square cell, a headline, or one
  body height on the baseline);
- **slant**: one axis through the page;
- **spacing**: even gaps between letters (and between words, where the script
  divides them);
- **stroke-order**: strokes in the recorded order and direction;
- **joins**: only for the scripts `joining.json` covers (written joined, or, for the
  Old English insular hand, written apart with its ligatures).

The examples are drawn, not photographed. Where the data file carries stroke data
(`stroke_paths`, see `strokes.py`) they are drawn from it: the same strokes placed
evenly, or distorted (scaled, sheared, crowded), and for stroke order the letter's
numbered diagram beside the same strokes run in reverse order and direction. Where a
file has no stroke data, the letters are drawn from the exemplar glyphs in the file's
font with the same distortions, and the stroke-order row shows the recorded
formation instead of a diagram (no order is drawn until it is well established, as on
the letter sheets). The joins example sets a drill word from `joining.json` whole
beside the same word cut into separate letters (aksharas for Devanagari), so the
joins or the headline break.

Scores go into the practice log (`log add ID --score proportion=2 ...`, stored as an
entry's `scores`), on the scale `SCALE`: 0 not yet, 1 emerging, 2 secure, 3
consistent. `latest` reads them back per script; `report` shows them and `next`
brings a script with a criterion at `WEAK` or below back for review.

Every number on the page is fixed here, so the output is deterministic.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from html import escape

from hand_script import paper

from . import joining, log, strokes
from .study_resources import load_study_resources

CRITERIA = log.SCORE_CRITERIA
MAX_SCORE = log.MAX_SCORE
SCALE = ("not yet", "emerging", "secure", "consistent")
WEAK = 1  # a criterion scored at this or below is worked on next
TALLY_ROWS = 6

LABEL = {
    "proportion": "Proportion",
    "slant": "Slant",
    "spacing": "Spacing",
    "stroke-order": "Stroke order",
    "joins": "Joins",
}

# The frame proportion is judged against, per alphabet data file.
SQUARE = frozenset({"hanzi", "kangxi-radicals", "hiragana", "katakana", "hangul"})
HEADLINE = frozenset({"devanagari", "bengali", "tibetan"})

# The distortions of the poor examples, one per letter of the four drawn.
_N = 4
_CELL = 100.0
_GAP = 12.0
_POOR_SCALE = ((1.0, 1.0), (1.25, 0.66), (0.8, 1.2), (1.1, 0.84))  # (x, y)
_POOR_SKEW = (-14.0, 9.0, -3.0, 16.0)  # degrees
_POOR_STEP = (0.0, 76.0, 252.0, 326.0)  # left edges of the cells: crowded, then loose
_BASE = 90.0  # baseline of a cell
# Stroke paths of the files in strokes.LINED are drawn on writing lines rather than
# filling the cell: they are scaled by _LINED_SCALE about their own baseline and set on
# the cell's baseline, so the descenders still fit.
_LINED_BASE = strokes.LINED_BASELINE
_LINED_SCALE = 0.7
_LINED_BELOW = 16.0  # extra room under a lined row's cells
_TOP = 10.0  # top guide line of a cell
_JOIN_STEP = 64.0  # advance of one letter in the cut-apart joins example
_JOIN_SIZE = 54.0
_MM_PER_UNIT = 0.15  # drawing scale of the examples, capped at _EX_MAX_MM wide
_EX_MAX_MM = 43.0

_ZWJ = "‍"
_VIRAMA = "्"


@dataclass(frozen=True)
class Assessment:
    """A script's latest scored sitting in the log, and what changed since the one before."""

    script: str
    date: date
    scores: dict[str, int]
    mean: float
    previous_mean: float | None
    weak: tuple[str, ...]  # criteria at WEAK or below, in CRITERIA order
    sittings: int  # scored sittings so far


# --- the criteria for one script -------------------------------------------------------


def criteria_for(script_id: str) -> tuple[str, ...]:
    """The criteria scored for an alphabet data file: joins only where it is written joined."""
    if joining.for_script(script_id) is not None:
        return CRITERIA
    return tuple(c for c in CRITERIA if c != "joins")


def parse_scores(items: list[str] | None) -> dict[str, int]:
    """Turn `--score CRITERION=N` arguments into a scores mapping, in CRITERIA order.

    Raises:
        ValueError: On a malformed item, an unknown criterion, a repeated criterion
            or a score outside 0..MAX_SCORE.
    """
    out: dict[str, int] = {}
    for item in items or []:
        name, sep, value = item.partition("=")
        name = name.strip().lower()
        if not sep or not value.strip():
            raise ValueError(f"--score takes CRITERION=N, got {item!r}")
        if name not in CRITERIA:
            raise ValueError(f"unknown criterion {name!r}; choose from {', '.join(CRITERIA)}")
        if name in out:
            raise ValueError(f"criterion {name!r} scored twice")
        try:
            n = int(value.strip())
        except ValueError:
            raise ValueError(f"score for {name!r} must be a whole number, got {value!r}") from None
        if not 0 <= n <= MAX_SCORE:
            raise ValueError(f"score for {name!r} must be 0-{MAX_SCORE}, got {n}")
        out[name] = n
    return {c: out[c] for c in CRITERIA if c in out}


def check_scores(script_id: str, scores: dict[str, int]) -> None:
    """Refuse a joins score for an alphabet data file that is not written joined.

    A log script that is not an alphabet data file (a typology id such as `kana`)
    is not checked: it may stand for several files.

    Raises:
        ValueError: If `joins` is scored for a known file without a joining entry.
    """
    from . import scripts

    sid = script_id.strip().lower()
    if "joins" in scores and sid in scripts.available() and "joins" not in criteria_for(sid):
        raise ValueError(f"{sid} is not written joined: score joins only for joined scripts")


# --- reading scores back from the log --------------------------------------------------


def _mean(scores: dict[str, int]) -> float:
    return round(sum(scores.values()) / len(scores), 2)


def latest(
    entries: list[dict], as_of: date, key: Callable[[str], str | None] = lambda script: script
) -> dict[str, Assessment]:
    """The latest scored sitting per script, as of `as_of`.

    Args:
        entries: Validated log entries (`log.read`), in file order.
        as_of: Entries dated after it are ignored.
        key: Maps an entry's script to the script it is reported under (the
            sequencing layer passes its typology mapping); an entry mapped to None is
            skipped.

    Of two scored sittings on the same day the later line of the log wins.
    """
    by: dict[str, list[tuple[date, int, dict[str, int]]]] = {}
    for i, e in enumerate(entries):
        day = date.fromisoformat(e["date"])
        if not e.get("scores") or day > as_of:
            continue
        k = key(e["script"])
        if k is not None:
            by.setdefault(k, []).append((day, i, e["scores"]))
    out: dict[str, Assessment] = {}
    for k in sorted(by):
        rows = sorted(by[k], key=lambda r: (r[0], r[1]))
        day, _, scores = rows[-1]
        ordered = {c: scores[c] for c in CRITERIA if c in scores}
        prev = _mean(rows[-2][2]) if len(rows) > 1 else None
        out[k] = Assessment(
            script=k,
            date=day,
            scores=ordered,
            mean=_mean(ordered),
            previous_mean=prev,
            weak=tuple(c for c, v in ordered.items() if v <= WEAK),
            sittings=len(rows),
        )
    return out


def format_scores(scores: dict[str, int]) -> str:
    """`proportion 2, slant 3` for a scores mapping."""
    return ", ".join(f"{c} {v}" for c, v in scores.items())


# --- what to look for, per script ------------------------------------------------------


def _frame(script: dict) -> str:
    sid = script["id"]
    if sid in SQUARE:
        return "square"
    if sid in HEADLINE:
        return "headline"
    return "baseline"


def _divides_words(script: dict) -> bool:
    return script.get("word_division") != "none"


def _sample(script: dict) -> list[dict]:
    """Four letters spread through the inventory; only drawn letters where strokes exist."""
    letters = [x for x in script["letters"] if x.get("lower")]
    if strokes.has_strokes(script):
        letters = [x for x in letters if x.get("stroke_paths")] or letters
    n = len(letters)
    picks = sorted({i * n // _N for i in range(_N)})
    return [letters[i] for i in picks]


def _order_letter(script: dict) -> dict:
    """The letter the stroke-order row shows: the first with two strokes or more."""
    letters = [x for x in script["letters"] if x.get("lower")]
    for x in letters:
        if len(x.get("stroke_paths") or []) >= 2:
            return x
    for x in letters:
        if x.get("stroke_order") or x.get("formation"):
            return x
    return letters[0]


def look_for(script: dict, criterion: str) -> str:
    """What to look for on the page for one criterion, in this script."""
    frame = _frame(script)
    if criterion == "proportion":
        return {
            "square": "Each character fills the same square cell, its parts in balance "
            "inside it: none spills out or shrinks into a corner.",
            "headline": "Letters hang from one headline at one depth below it; marks above "
            "and below reach the same height each time.",
            "baseline": "Letters share one body height on the baseline; tall and deep "
            "strokes reach the same guide lines each time.",
        }[frame]
    if criterion == "slant":
        return (
            "One axis for every letter: upright like the exemplars on the letter sheet, or "
            "one steady slant if you write a slanted hand."
        )
    if criterion == "spacing":
        if _divides_words(script):
            return "Even gaps between the letters of a word, and one clear, even gap between words."
        return (
            "Even gaps from one character to the next; the script writes no space between "
            "words, so no gap should open inside a line."
        )
    if criterion == "stroke-order":
        if strokes.has_strokes(script):
            return (
                "Strokes in the numbered order and direction of the letter sheet's "
                f"diagrams (source: {script['stroke_source']})."
            )
        res = load_study_resources().for_script(script["id"])
        return (
            "Strokes in one settled order and direction each time, as the letter sheet's "
            f"formation notes give them; check doubtful letters in {res.paper.citation()}"
        )
    if criterion == "joins":
        entry = joining.for_script(script["id"])
        if entry is None:
            raise KeyError(f"{script['id']} is not written joined")
        return {
            "positional": "Each letter joins as its class requires: dual-joining letters on "
            "both sides, right-joining letters only to the letter before; the right form "
            "(initial, medial, final) in every position.",
            "headline": "The headline runs unbroken across each word; half forms and "
            "conjuncts where the word has them, and the headline breaks only where a letter "
            "breaks it.",
            "cursive": "The pen stays down through each word: entries and exits as on the "
            "joining sheet, dots and bars added after the word.",
            "separate": "Each letter stands apart with even spacing; letters are joined only "
            "in the ligatures the joining sheet lists, and written there in one stroke.",
        }[entry["model"]]
    raise KeyError(f"unknown criterion {criterion!r}")


def descriptors(script: dict, criterion: str) -> tuple[str, str, str, str]:
    """What a page at 0, 1, 2 and 3 looks like for one criterion."""
    words = _divides_words(script)
    table = {
        "proportion": (
            "Size and shape change from letter to letter; the frame is not kept.",
            "Some letters keep the frame; many are too tall, short, wide or narrow.",
            "Most letters keep the frame; a few stray in height or width.",
            "Every letter keeps the frame, from the first line to the last.",
        ),
        "slant": (
            "Axes lean every way.",
            "A common axis in places; it drifts within a line.",
            "One axis through most of the page; a few letters lean off it.",
            "One axis through the whole page.",
        ),
        "spacing": (
            "Letters collide or drift apart"
            + ("; words run together or break up." if words else "."),
            "Even in places; gaps vary within a line.",
            "Even gaps"
            + (", with a clear word gap" if words else "")
            + "; a few crowded or loose spots.",
            "Even letter gaps" + (" and even word gaps" if words else "") + " through the page.",
        ),
        "stroke-order": (
            "Strokes in no settled order or direction.",
            "Right order for some letters; directions often reversed.",
            "Right order and direction for most letters; slips on a few.",
            "Every letter in order and direction, without stopping to check.",
        ),
        "joins": (
            "The pen lifts or the forms break wherever the script joins.",
            "Joins made in places; wrong forms or breaks within words.",
            "Most joins made, with the right forms; a few breaks.",
            "Every join made with the right form; breaks only where the script breaks.",
        ),
    }
    return table[criterion]


# --- drawing ---------------------------------------------------------------------------


def _n(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".")


def _glyph(letter: dict, lined: bool = False) -> str:
    """One letter in a 100 x 100 cell: its strokes, or its exemplar glyph.

    With `lined`, the paths are on writing lines (`_LINED_BASE`) and are moved so that
    their baseline sits on the cell's baseline.
    """
    paths = letter.get("stroke_paths")
    if paths:
        d = " ".join(
            " ".join(f"{cmd} {' '.join(_n(v) for v in nums)}" for cmd, nums in strokes.parse(p))
            for p in paths
        )
        width, move = 6.0, ""
        if lined:
            width = 6 / _LINED_SCALE
            move = (
                f' transform="translate(50 {_n(_BASE)}) scale({_n(_LINED_SCALE)}) '
                f'translate(-50 -{_n(_LINED_BASE)})"'
            )
        return (
            f'<path d="{d}"{move} fill="none" stroke="#222" stroke-width="{_n(width)}" '
            'stroke-linecap="round" stroke-linejoin="round"/>'
        )
    return (
        f'<text x="50" y="{_n(_BASE - 6)}" font-size="76" text-anchor="middle" '
        f'fill="#222">{escape(letter["lower"])}</text>'
    )


def _guides(width: float) -> str:
    """The top and base guide lines of a row of cells."""
    return (
        f'<line x1="0" y1="{_n(_TOP)}" x2="{_n(width)}" y2="{_n(_TOP)}" stroke="#ccd" '
        'stroke-width="0.8" stroke-dasharray="4 3"/>'
        f'<line x1="0" y1="{_n(_BASE)}" x2="{_n(width)}" y2="{_n(_BASE)}" stroke="#9ab" '
        'stroke-width="1.2"/>'
    )


def _svg(
    width: float, body: str, font: str, label: str, rtl: bool = False, below: float = 0.0
) -> str:
    """An example row as SVG; `below` adds room under the cells for descenders."""
    height = 108 + below
    w_mm = min(width * _MM_PER_UNIT, _EX_MAX_MM)
    h_mm = w_mm * height / (width + 8)
    direction = ' direction="rtl"' if rtl else ""
    return (
        f'<svg class="ex" xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="-4 -4 {_n(width + 8)} {_n(height)}" '
        f'width="{_n(w_mm)}mm" height="{_n(h_mm)}mm" role="img" '
        f'font-family="{escape(font)}"{direction}>'
        f"<title>{escape(label)}</title>{body}</svg>"
    )


def _row(script: dict, letters: list[dict], kind: str) -> str:
    """Four letters on guide lines: evenly (`good`) or with one criterion's distortion."""
    rtl = script["direction"] == "rtl"
    lined = script["id"] in strokes.LINED
    width = _N * _CELL + (_N - 1) * _GAP
    parts = [_guides(width)]
    for i, letter in enumerate(letters):
        x = i * (_CELL + _GAP)
        sx = sy = 1.0
        skew = 0.0
        if kind == "proportion":
            sx, sy = _POOR_SCALE[i]
        elif kind == "slant":
            skew = _POOR_SKEW[i]
        elif kind == "spacing":
            x = _POOR_STEP[i]
        if rtl:
            x = width - _CELL - x
        transform = (
            f"translate({_n(x + 50)} {_n(_BASE)}) skewX({_n(skew)}) scale({_n(sx)} {_n(sy)}) "
            f"translate(-50 -{_n(_BASE)})"
        )
        parts.append(f'<g transform="{transform}">{_glyph(letter, lined)}</g>')
    # A lined descender (92) lands at most (92 - 72) * _LINED_SCALE * 1.2 below the baseline,
    # plus half a stroke: _LINED_BELOW keeps it inside the drawing.
    below = _LINED_BELOW if lined else 0.0
    label = f"{kind}: {len(letters)} letters"
    return _svg(width, "".join(parts), script["font"], label, rtl, below)


def reverse_path(path: str) -> str:
    """The same stroke run the other way: from its end back to its start."""
    segments = strokes.parse(path)
    points = [segments[0][1]]
    for _cmd, nums in segments[1:]:
        points.append(nums)
    end = points[-1][-2:]
    out = [f"M {_n(end[0])} {_n(end[1])}"]
    for i in range(len(segments) - 1, 0, -1):
        cmd, nums = segments[i]
        prev = points[i - 1][-2:]
        if cmd == "Q":
            out.append(f"Q {_n(nums[0])} {_n(nums[1])} {_n(prev[0])} {_n(prev[1])}")
        else:
            out.append(f"L {_n(prev[0])} {_n(prev[1])}")
    return " ".join(out)


def wrong_order(paths: list[str]) -> list[str]:
    """A letter's strokes in reverse order, each run backwards: the poor stroke-order example."""
    return [reverse_path(p) for p in reversed(paths)]


def clusters(word: str) -> list[str]:
    """A word cut into the units written apart in the poor joins example.

    A combining mark stays with its base, and a consonant after a virama (or a
    zero-width joiner) stays in its conjunct, so Devanagari is cut into aksharas.
    """
    out: list[str] = []
    for ch in word:
        if out and (
            unicodedata.category(ch).startswith("M")
            or ch == _ZWJ
            or out[-1].endswith((_VIRAMA, _ZWJ))
        ):
            out[-1] += ch
        else:
            out.append(ch)
    return out


def _join_word(entry: dict) -> str:
    """The joins example word: the shortest drill word of three letters or more."""
    words = [d["word"] for d in entry["drills"]]
    long_enough = [w for w in words if len(clusters(w)) >= 3] or words
    return min(long_enough, key=lambda w: (len(clusters(w)), words.index(w)))


def _join_font(script: dict, entry: dict) -> str:
    return entry.get("font") or script["font"]


def _joins_examples(script: dict) -> tuple[str, str]:
    entry = joining.for_script(script["id"])
    if entry is None:
        raise KeyError(f"{script['id']} is not written joined")
    word = _join_word(entry)
    units = clusters(word)
    rtl = script["direction"] == "rtl"
    font = _join_font(script, entry)
    width = len(units) * _JOIN_STEP + 2 * _GAP
    guides = _guides(width)

    def spaced(step: float) -> str:
        start = (width - len(units) * step) / 2
        out = []
        for i, unit in enumerate(units):
            x = start + (i + 0.5) * step
            if rtl:
                x = width - x
            out.append(
                f'<text x="{_n(x)}" y="{_n(_BASE - 8)}" font-size="{_n(_JOIN_SIZE)}" '
                f'text-anchor="middle" fill="#222">{escape(unit)}</text>'
            )
        return "".join(out)

    if entry["model"] == "separate":
        good_apart = (
            f'<text x="{_n(width / 2)}" y="{_n(_BASE - 8)}" font-size="{_n(_JOIN_SIZE)}" '
            f'letter-spacing="{_n(_JOIN_SIZE / 3)}" text-anchor="middle" fill="#222">'
            f"{escape(word)}</text>"
        )
        # A hand written apart: the good page keeps each letter whole and evenly spaced;
        # the poor one crowds the letters into each other.
        return (
            _svg(width, guides + good_apart, font, f"joins: {word} written apart", rtl),
            _svg(width, guides + spaced(_JOIN_STEP * 0.4), font, f"joins: {word} crowded", rtl),
        )
    good = (
        f'<text x="{_n(width / 2)}" y="{_n(_BASE - 8)}" font-size="{_n(_JOIN_SIZE)}" '
        f'text-anchor="middle" fill="#222">{escape(word)}</text>'
    )
    poor = [spaced(_JOIN_STEP)]
    return (
        _svg(width, guides + good, font, f"joins: {word} written joined", rtl),
        _svg(width, guides + "".join(poor), font, f"joins: {word} cut apart", rtl),
    )


def examples(script: dict, criterion: str) -> tuple[str, str]:
    """The drawn (good, poor) example of one criterion, as inline SVG or a not-drawn note."""
    if criterion == "joins":
        return _joins_examples(script)
    if criterion == "stroke-order":
        letter = _order_letter(script)
        paths = letter.get("stroke_paths")
        if paths:
            return (
                strokes.diagram(paths, f"{letter['lower']}: recorded order", 16.0),
                strokes.diagram(wrong_order(paths), f"{letter['lower']}: reversed", 16.0),
            )
        note = letter.get("stroke_order") or letter.get("formation") or ""
        glyph = (
            f'<span class="g" style="font-family:{escape(script["font"])}">'
            f"<bdi>{escape(letter['lower'])}</bdi></span>"
        )
        return (
            f'<div class="nd">{glyph} {escape(note)}</div>',
            f'<div class="nd">{escape(strokes.NOT_DRAWN)}: no stroke data recorded for '
            "this script.</div>",
        )
    letters = _sample(script)
    return _row(script, letters, "good"), _row(script, letters, criterion)


def drawn_from(script: dict) -> str:
    """Where the examples come from, said on the sheet."""
    if strokes.has_strokes(script):
        return f"Examples drawn from the stroke data ({script['stroke_source']})."
    return (
        "Examples drawn from the exemplar glyphs in the sheet's font: this file has no "
        "stroke data, so stroke order is described, not drawn."
    )


# --- the sheet ---------------------------------------------------------------------------


_CSS = """
@page { size: A4; margin: 12mm; }
* { box-sizing: border-box; }
body { font-family: Helvetica, Arial, FALLBACK_FONTS, sans-serif;
       color: #222; margin: 0; font-size: 8.5pt; }
h1 { font-size: 15pt; margin: 0 0 1mm; }
h2 { font-size: 11pt; margin: 4mm 0 1.5mm; }
.sub { font-size: 8pt; color: #555; margin-bottom: 2mm; }
code { font-size: 7.5pt; }
table { width: 100%; border-collapse: collapse; }
th, td { border: 0.2mm solid #ccc; padding: 1mm 1.5mm; vertical-align: top; text-align: left; }
th { font-size: 7.5pt; color: #555; background: #f4f4f4; }
tr { break-inside: avoid; }
td.crit { width: 34mm; }
td.crit b { display: block; font-size: 10pt; margin-bottom: 0.8mm; }
td.crit .look { font-size: 7.5pt; color: #444; }
td.lv { font-size: 7.3pt; }
td.lv div { margin-bottom: 0.6mm; }
td.lv i { font-style: normal; font-weight: bold; }
td.ex { width: 45mm; text-align: center; }
td.ex .cap { font-size: 7pt; color: #666; display: block; }
td.ex.poor .cap { color: #8a2b2b; }
td.sc { width: 14mm; text-align: center; }
.box { display: inline-block; width: 8mm; height: 8mm; border: 0.3mm solid #555; }
.nd { font-size: 7pt; color: #555; text-align: left; }
.nd .g { font-size: 16pt; color: #222; }
.tally td { height: 7mm; }
.tally td.d { width: 26mm; }
"""
_CSS = paper.page_css(_CSS)


def _criterion_row(script: dict, criterion: str) -> str:
    good, poor = examples(script, criterion)
    levels = "".join(
        f"<div><i>{i}</i> {escape(SCALE[i])}: {escape(text)}</div>"
        for i, text in enumerate(descriptors(script, criterion))
    )
    return (
        f'<tr><td class="crit"><b>{escape(LABEL[criterion])}</b>'
        f'<span class="look">{escape(look_for(script, criterion))}</span></td>'
        f'<td class="lv">{levels}</td>'
        f'<td class="ex good">{good}<span class="cap">good</span></td>'
        f'<td class="ex poor">{poor}<span class="cap">poor</span></td>'
        f'<td class="sc"><span class="box"></span></td></tr>'
    )


def log_command(script: dict) -> str:
    """The `log add` line that records a scored sitting of this script."""
    scores = " ".join(f"--score {c}=N" for c in criteria_for(script["id"]))
    return f"hand-script log add {script['id']} --minutes M {scores}"


def rubric_sheet(script: dict) -> str:
    """The printable self-assessment rubric of one alphabet data file (A4 by default)."""
    crits = criteria_for(script["id"])
    rows = "".join(_criterion_row(script, c) for c in crits)
    heads = "".join(f"<th>{escape(LABEL[c])}</th>" for c in crits)
    blank = "".join("<td></td>" for _ in crits)
    tally = "".join(f'<tr><td class="d"></td>{blank}<td></td></tr>' for _ in range(TALLY_ROWS))
    scale = ", ".join(f"{i} {name}" for i, name in enumerate(SCALE))
    body = (
        f"<h1>{escape(script['name'])}: self-assessment rubric</h1>"
        '<div class="sub">Write a page (the letter sheet or the copy sheet), let it rest, '
        f"then score it on each row: {escape(scale)}. Score the page as written, not as "
        f"meant. {escape(drawn_from(script))}</div>"
        '<table class="rubric"><thead><tr><th>criterion</th><th>levels</th>'
        "<th>good</th><th>poor</th><th>score</th></tr></thead>"
        f"<tbody>{rows}</tbody></table>"
        "<h2>Scores by sitting</h2>"
        f'<div class="sub">Log each scored page with <code>{escape(log_command(script))}'
        "</code>. <code>hand-script report</code> shows the latest scores and their change; "
        f"<code>hand-script next</code> brings the script back for review while any "
        f"criterion is at {WEAK} or below.</div>"
        f'<table class="tally"><thead><tr><th>date</th>{heads}<th>mean</th></tr></thead>'
        f"<tbody>{tally}</tbody></table>"
    )
    page = (
        "<!doctype html>\n"
        f'<html lang="en"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{escape(script['name'])} self-assessment rubric</title>"
        f"<style>{_CSS}</style></head><body>{body}</body></html>\n"
    )
    return page
