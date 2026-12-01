"""Numbered stroke-order diagrams drawn as inline SVG from a letter's `stroke_paths`.

A letter may carry `stroke_paths`: one path per stroke, in writing order, on a
100 x 100 grid with y running down. Each path starts with `M x y` (the start point)
and continues with straight `L x y` or curved `Q cx cy x y` segments in the direction
the pen moves. Only scripts whose standard stroke order is well established carry
paths, and the file names its source in `stroke_source`; every other letter is
marked as not yet drawn.

The diagram draws every stroke, a dot at its start, an arrowhead at its end, and its
number beside the start. Output is plain text built from the data, so it is
deterministic.
"""

from __future__ import annotations

import math
import re
from html import escape

GRID = 100
_TOKEN = re.compile(r"[MLQ]|-?\d+(?:\.\d+)?")
_ARGS = {"M": 2, "L": 2, "Q": 4}
NOT_DRAWN = "Stroke order: not yet drawn"
LABEL_FONT = "Helvetica, Arial, 'Noto Serif', sans-serif"  # the stroke numbers


class StrokeError(ValueError):
    """Raised for a stroke path that is not `M x y` followed by L / Q segments on the grid."""


def parse(path: str) -> list[tuple[str, tuple[float, ...]]]:
    """Split one stroke path into `(command, numbers)` segments, checking its form.

    Raises:
        StrokeError: If the path has a stray token, does not start with a single
            `M`, has no segment after it, or leaves the 0..100 grid.
    """
    tokens = _TOKEN.findall(path)
    if "".join(tokens) != re.sub(r"[\s,]+", "", path):
        raise StrokeError(f"stray characters in stroke path {path!r}")
    segments: list[tuple[str, tuple[float, ...]]] = []
    i = 0
    while i < len(tokens):
        cmd = tokens[i]
        if cmd not in _ARGS:
            raise StrokeError(f"expected a command in {path!r}, got {cmd!r}")
        nums = tokens[i + 1 : i + 1 + _ARGS[cmd]]
        if len(nums) != _ARGS[cmd] or any(n in _ARGS for n in nums):
            raise StrokeError(f"command {cmd} needs {_ARGS[cmd]} numbers in {path!r}")
        values = tuple(float(n) for n in nums)
        if any(v < 0 or v > GRID for v in values):
            raise StrokeError(f"stroke path {path!r} leaves the 0..{GRID} grid")
        segments.append((cmd, values))
        i += 1 + _ARGS[cmd]
    if not segments or segments[0][0] != "M" or any(c == "M" for c, _ in segments[1:]):
        raise StrokeError(f"stroke path {path!r} must be one M followed by L or Q segments")
    if len(segments) < 2:
        raise StrokeError(f"stroke path {path!r} has no segment after its start point")
    return segments


def start_point(path: str) -> tuple[float, float]:
    """Where the pen goes down."""
    x, y = parse(path)[0][1]
    return x, y


def end_direction(path: str) -> tuple[tuple[float, float], tuple[float, float]]:
    """The end point of a stroke and the unit vector of the pen's last movement."""
    segments = parse(path)
    prev = segments[-2][1][-2:]
    cmd, nums = segments[-1]
    end = nums[-2:]
    origin = nums[:2] if cmd == "Q" else prev
    dx, dy = end[0] - origin[0], end[1] - origin[1]
    length = math.hypot(dx, dy)
    if length == 0:  # a Q whose control point is its end: fall back to the chord
        dx, dy = end[0] - prev[0], end[1] - prev[1]
        length = math.hypot(dx, dy) or 1.0
    return (end[0], end[1]), (dx / length, dy / length)


def _n(v: float) -> str:
    return f"{v:.1f}".rstrip("0").rstrip(".")


def _arrow(path: str, size: float = 7.0) -> str:
    (x, y), (ux, uy) = end_direction(path)
    bx, by = x - ux * size, y - uy * size
    px, py = -uy * size * 0.5, ux * size * 0.5
    pts = [(x, y), (bx + px, by + py), (bx - px, by - py)]
    return " ".join(f"{_n(a)},{_n(b)}" for a, b in pts)


def _label(path: str, index: int) -> tuple[float, float]:
    """A spot for the stroke number: just behind the start, against the first movement."""
    segments = parse(path)
    sx, sy = segments[0][1]
    nx, ny = segments[1][1][:2]
    dx, dy = sx - nx, sy - ny
    length = math.hypot(dx, dy) or 1.0
    x, y = sx + dx / length * 9, sy + dy / length * 9 + 3.5
    if y < 8 or y > GRID + 2 or x < 2 or x > GRID - 2:  # no room behind the start: go beside it
        x, y = (sx - 8, sy + 4) if sx >= 12 else (sx + 8, sy + 4)
    return min(max(x, 2), GRID - 2), min(max(y, 8), GRID + 2)


def diagram(paths: list[str], label: str = "", size_mm: float = 20.0) -> str:
    """The numbered stroke-order diagram of one letter as an inline SVG element."""
    parts = []
    for path in paths:
        d = " ".join(f"{cmd} {' '.join(_n(v) for v in nums)}" for cmd, nums in parse(path))
        parts.append(f'<path d="{d}"/>')
    marks = []
    for i, path in enumerate(paths, start=1):
        sx, sy = start_point(path)
        lx, ly = _label(path, i)
        marks.append(
            f'<circle cx="{_n(sx)}" cy="{_n(sy)}" r="2.6"/>'
            f'<polygon points="{_arrow(path)}"/>'
            f'<text x="{_n(lx)}" y="{_n(ly)}">{i}</text>'
        )
    title = f"<title>{escape(label)}: {len(paths)} strokes</title>" if label else ""
    return (
        f'<svg class="strokes" xmlns="http://www.w3.org/2000/svg" viewBox="-6 -6 112 112" '
        f'width="{_n(size_mm)}mm" height="{_n(size_mm)}mm" role="img">{title}'
        '<rect x="-6" y="-6" width="112" height="112" fill="#fff" stroke="#ccc" '
        'stroke-width="0.8"/>'
        '<path d="M 50 -6 L 50 106 M -6 50 L 106 50" stroke="#e3e3e3" stroke-width="0.6" '
        'stroke-dasharray="3 3" fill="none"/>'
        '<g fill="none" stroke="#9a9a9a" stroke-width="5" stroke-linecap="round" '
        f'stroke-linejoin="round">{"".join(parts)}</g>'
        f'<g fill="#c0392b" stroke="none" font-family="{LABEL_FONT}" '
        f'font-size="11" font-weight="bold" text-anchor="middle">{"".join(marks)}</g>'
        "</svg>"
    )


def has_strokes(script: dict) -> bool:
    """Whether a script file carries stroke data (a `stroke_source`)."""
    return bool(script.get("stroke_source"))


def letter_diagram_html(letter: dict) -> str:
    """The diagram block printed above a letter's practice rows, or the not-drawn mark."""
    paths = letter.get("stroke_paths")
    if not paths:
        return f'<div class="diagram none">{NOT_DRAWN}</div>'
    n = len(paths)
    return (
        f'<div class="diagram">{diagram(paths, letter["lower"])}'
        f'<span class="dcap">{n} stroke{"s" if n > 1 else ""}</span></div>'
    )


def script_note_html(script: dict) -> str:
    """The sheet-head note on stroke diagrams: their source, or that none are drawn yet."""
    if has_strokes(script):
        return (
            '<div class="sub">Stroke-order diagrams above each letter: numbers mark where each '
            "stroke starts, arrows the way it runs. Source: "
            f"{escape(script['stroke_source'])}.</div>"
        )
    return (
        '<div class="sub">Stroke-order diagrams: not yet drawn for this script (no stroke '
        "data recorded; the standard order is not drawn until it is well established).</div>"
    )
