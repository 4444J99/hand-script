"""The faces the sheets name and the repository may ship: a registry of open-licence fonts.

`data/fonts.json` (`hand-script.fonts/1`) lists every face the sheets' font stacks rely
on to draw their text: the Noto faces, one or more per script, plus Noto Sans, Noto Sans
Mono and the Noto symbol and mathematics faces for the signs between the letters. Each
face records:

- `family`, the CSS family name the stacks use, and `file`;
- `url`, a download pinned to one commit of the Noto repositories, and the file's
  `sha256`;
- `version` (the font revision in its `head` table);
- `license` and `license_url`: every face is under the SIL Open Font License 1.1, which
  lets the repository and its users copy, bundle and redistribute the fonts with the
  sheets (not sell them alone), so each one may lawfully ship with the site;
- `covers`: the Unicode code points the face's `cmap` maps, as hex ranges
  ("20-7E A0-17F ..."), so the glyph check (`glyphs`) runs without the font files.

The files themselves are not committed (they add up to some 30 MB): `fetch` downloads them
into `fonts/` (git-ignored) or `$HAND_SCRIPT_FONTS`, verifying each SHA-256, and
`coverage_record` rebuilds the registry from them so the committed `covers` can be checked.
"""

from __future__ import annotations

import bisect
import hashlib
import json
import os
import re
import urllib.request
from collections.abc import Iterable
from functools import cache
from importlib import resources
from pathlib import Path

from hand_script import fontcheck

SCHEMA = "hand-script.fonts/1"
LICENSES = {
    "OFL-1.1": "SIL Open Font License, Version 1.1 (free to use, bundle and redistribute "
    "with other software; the fonts may not be sold by themselves)",
}
DEFAULT_DIR = "fonts"
REGISTRY_PATH = Path(__file__).parent / "data" / "fonts.json"
_RANGE = re.compile(r"^([0-9A-F]{1,6})(?:-([0-9A-F]{1,6}))?$")
FACE_KEYS = frozenset(
    {"family", "file", "url", "sha256", "version", "license", "license_url", "covers"}
)


class FontsError(ValueError):
    """Raised when `fonts.json` is malformed or a download does not match its digest."""


def parse_ranges(text: str) -> list[tuple[int, int]]:
    """'20-7E A0' -> [(0x20, 0x7E), (0xA0, 0xA0)].

    Raises:
        FontsError: For a malformed range.
    """
    out = []
    for token in text.split():
        m = _RANGE.match(token)
        if not m:
            raise FontsError(f"bad range {token!r}")
        start = int(m.group(1), 16)
        end = int(m.group(2), 16) if m.group(2) else start
        out.append((start, end))
    return out


def format_ranges(codepoints: Iterable[int]) -> str:
    """Sorted code points as compact hex ranges: {0x20, 0x21, 0x41} -> '20-21 41'."""
    cps = sorted(set(codepoints))
    parts = []
    i = 0
    while i < len(cps):
        j = i
        while j + 1 < len(cps) and cps[j + 1] == cps[j] + 1:
            j += 1
        parts.append(f"{cps[i]:X}" if i == j else f"{cps[i]:X}-{cps[j]:X}")
        i = j + 1
    return " ".join(parts)


def validate(doc: dict) -> list[str]:
    """Every problem with a fonts registry; empty when it is sound.

    Checks the schema, that families and files are unique, that every face has exactly
    the known keys, an https URL pinned to a commit (40 hex digits), a SHA-256, a known
    open licence with its licence URL, and well-formed, ascending, non-overlapping
    coverage ranges.
    """
    problems = []
    if doc.get("schema") != SCHEMA:
        problems.append(f"schema is {doc.get('schema')!r}, not {SCHEMA}")
    seen_family, seen_file = set(), set()
    for face in doc.get("faces", []):
        fam = face.get("family", "?")
        if set(face) != FACE_KEYS:
            problems.append(f"{fam}: keys {sorted(set(face) ^ FACE_KEYS)} wrong")
            continue
        if fam in seen_family or face["file"] in seen_file:
            problems.append(f"{fam}: family or file listed twice")
        seen_family.add(fam)
        seen_file.add(face["file"])
        for key in ("url", "license_url"):
            if not re.match(r"^https://\S+/[0-9a-f]{40}/\S+$", face[key]):
                problems.append(f"{fam}: {key} is not pinned to a commit")
        if not re.fullmatch(r"[0-9a-f]{64}", face["sha256"]):
            problems.append(f"{fam}: sha256 malformed")
        if face["license"] not in LICENSES:
            problems.append(f"{fam}: licence {face['license']!r} is not an open licence")
        try:
            ranges = parse_ranges(face["covers"])
        except FontsError as e:
            problems.append(f"{fam}: {e}")
            continue
        if not ranges or any(a > b for a, b in ranges):
            problems.append(f"{fam}: no coverage, or a range backwards")
        if any(ranges[k][0] <= ranges[k - 1][1] + 1 for k in range(1, len(ranges))):
            problems.append(f"{fam}: ranges overlap, touch or are out of order")
    return problems


@cache
def load() -> dict:
    """The validated registry (cached)."""
    text = resources.files("hand_script.data").joinpath("fonts.json").read_text("utf-8")
    doc = json.loads(text)
    problems = validate(doc)
    if problems:
        raise FontsError("; ".join(problems))
    return doc


def families() -> list[str]:
    """Every registered family, in registry order."""
    return [f["family"] for f in load()["faces"]]


def face(family: str) -> dict:
    """The registry entry of a family.

    Raises:
        KeyError: For a family not in the registry.
    """
    for f in load()["faces"]:
        if f["family"] == family:
            return f
    raise KeyError(f"font {family!r} is not in the registry")


@cache
def _ranges(family: str) -> tuple[tuple[int, ...], tuple[int, ...]]:
    ranges = parse_ranges(face(family)["covers"])
    return tuple(a for a, _ in ranges), tuple(b for _, b in ranges)


def covers(family: str, codepoint: int) -> bool:
    """Whether a registered face has a glyph for the code point (from its recorded cmap)."""
    starts, ends = _ranges(family)
    k = bisect.bisect_right(starts, codepoint) - 1
    return k >= 0 and codepoint <= ends[k]


# --- the files ---------------------------------------------------------------------------


def font_dir(path: str | Path | None = None) -> Path:
    """The folder of the face files: `path`, else $HAND_SCRIPT_FONTS, else fonts/."""
    return Path(path or os.environ.get("HAND_SCRIPT_FONTS") or DEFAULT_DIR)


def font_files(directory: str | Path | None = None) -> dict[str, Path]:
    """Family -> path for every registered face present in the folder with its SHA-256."""
    d = font_dir(directory)
    out = {}
    for f in load()["faces"]:
        p = d / f["file"]
        if p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest() == f["sha256"]:
            out[f["family"]] = p
    return out


def fetch(directory: str | Path | None = None, only: list[str] | None = None) -> list[str]:
    """Download the registered faces (or `only` those families) missing from the folder,
    verifying each SHA-256; returns a line per face.

    Raises:
        FontsError: If a download does not match its pinned digest.
    """
    d = font_dir(directory)
    d.mkdir(parents=True, exist_ok=True)
    have = font_files(d)
    lines = []
    for f in load()["faces"]:
        if only is not None and f["family"] not in only:
            continue
        if f["family"] in have:
            lines.append(f"{f['family']}: {f['file']} present")
            continue
        with urllib.request.urlopen(f["url"], timeout=120) as resp:
            data = resp.read()
        got = hashlib.sha256(data).hexdigest()
        if got != f["sha256"]:
            raise FontsError(f"{f['file']}: SHA-256 {got} is not the pinned {f['sha256']}")
        (d / f["file"]).write_bytes(data)
        lines.append(f"{f['family']}: {f['file']} fetched ({len(data):,} bytes)")
    return lines


def coverage_record(directory: str | Path | None = None) -> dict:
    """The registry with every face's `version` and `covers` read from its file.

    Raises:
        FontsError: If a face is missing from the folder (run `hand-script fonts --fetch`).
    """
    files = font_files(directory)
    doc = json.loads(json.dumps(load()))
    missing = [f["family"] for f in doc["faces"] if f["family"] not in files]
    if missing:
        raise FontsError(
            f"faces missing from {font_dir(directory)}: {', '.join(missing)} "
            "(hand-script fonts --fetch)"
        )
    for f in doc["faces"]:
        font = fontcheck.Font(files[f["family"]])
        if font.family != f["family"]:
            raise FontsError(f"{f['file']} names its family {font.family!r}, not {f['family']!r}")
        f["version"] = font.version
        f["covers"] = format_ranges(font.cmap)
    return doc


def dump(doc: dict) -> str:
    """The registry as committed: two-space JSON, one face per block, keys in order."""
    return json.dumps(doc, ensure_ascii=False, indent=2) + "\n"
