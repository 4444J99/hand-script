"""The fonts the sheets ship with, and which characters each one can draw.

`data/fonts/` holds one Noto face per script (and two symbol faces), every one
under the SIL Open Font License 1.1, listed in `data/fonts/fonts.json` with its
version, copyright, licence file, upstream source and SHA-256. The three CJK faces
are subsets (see `tools/build_fonts.py`, which rebuilds the whole directory).

Every page names these faces in `@font-face` rules (`FONT_FACES`): the shipped
file first, from `fonts/` beside the page, then the same face if it is installed.
`install` copies the files and licences into `<dir>/fonts/`; every command that
writes pages into a directory calls it, so a written page draws with the faces
the glyph check (`hand_script.glyphs`) verified.

`cmap` reads a TrueType or OpenType font's character map with the standard
library alone (cmap subtable formats 0, 4, 6, 12 and 13).
"""

from __future__ import annotations

import hashlib
import json
import shutil
import struct
from dataclasses import dataclass
from functools import cache
from pathlib import Path

FONT_DIR = Path(__file__).resolve().parent / "data" / "fonts"
MANIFEST = FONT_DIR / "fonts.json"
URL_DIR = "fonts"  # the fonts' directory, relative to a written page


@dataclass(frozen=True)
class Font:
    """One shipped font file and its licence record."""

    family: str  # the CSS family name the pages use
    file: str
    serves: tuple[str, ...]  # script keys it is the face for (`paper.SCRIPT_FONTS`)
    version: str
    copyright: str
    licence: str
    licence_file: str
    source: str
    source_sha256: str
    subset: str | None
    sha256: str
    codepoints: int
    local: tuple[str, ...]

    @property
    def path(self) -> Path:
        return FONT_DIR / self.file


@cache
def load() -> tuple[Font, ...]:
    """The shipped fonts, in the order `fonts.json` lists them."""
    doc = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if doc.get("schema") != "hand-script.fonts/1":
        raise ValueError(f"{MANIFEST}: schema must be hand-script.fonts/1")
    return tuple(
        Font(
            family=f["family"],
            file=f["file"],
            serves=tuple(f["serves"]),
            version=f["version"],
            copyright=f["copyright"],
            licence=f["licence"],
            licence_file=f["licence_file"],
            source=f["source"],
            source_sha256=f["source_sha256"],
            subset=f.get("subset"),
            sha256=f["sha256"],
            codepoints=f["codepoints"],
            local=tuple(f["local"]),
        )
        for f in doc["fonts"]
    )


def by_family() -> dict[str, Font]:
    """The shipped fonts keyed by lower-case CSS family name."""
    return {f.family.lower(): f for f in load()}


def licence_files() -> tuple[str, ...]:
    return tuple(sorted({f.licence_file for f in load()}))


def validate() -> list[str]:
    """Problems with the shipped fonts: missing files, wrong digests, unlicensed faces."""
    problems = []
    seen: set[str] = set()
    for f in load():
        if f.family.lower() in seen:
            problems.append(f"{f.family}: listed twice")
        seen.add(f.family.lower())
        if f.licence != "OFL-1.1":
            problems.append(f"{f.family}: licence {f.licence!r} is not one the repo may ship")
        if not (FONT_DIR / f.licence_file).is_file():
            problems.append(f"{f.family}: licence file {f.licence_file} missing")
        if not f.copyright:
            problems.append(f"{f.family}: no copyright notice recorded")
        if not f.path.is_file():
            problems.append(f"{f.family}: {f.file} missing")
            continue
        digest = hashlib.sha256(f.path.read_bytes()).hexdigest()
        if digest != f.sha256:
            problems.append(f"{f.family}: {f.file} sha256 {digest} != recorded {f.sha256}")
        n = len(cmap(f.path))
        if n != f.codepoints:
            problems.append(f"{f.family}: {n} code points mapped, {f.codepoints} recorded")
    for name in sorted({p.name for p in FONT_DIR.iterdir()}):
        if name.endswith((".ttf", ".otf")) and name not in {f.file for f in load()}:
            problems.append(f"{name}: font file not listed in fonts.json")
    return problems


# --- the character map ----------------------------------------------------------------


def _tables(data: bytes) -> dict[str, tuple[int, int]]:
    tag = data[:4]
    if tag not in (b"\x00\x01\x00\x00", b"OTTO", b"true"):
        raise ValueError("not a TrueType or OpenType font")
    (num,) = struct.unpack_from(">H", data, 4)
    out = {}
    for i in range(num):
        name, _sum, off, length = struct.unpack_from(">4sLLL", data, 12 + 16 * i)
        out[name.decode("latin-1")] = (off, length)
    return out


def _format4(data: bytes, at: int) -> set[int]:
    (seg2,) = struct.unpack_from(">H", data, at + 6)
    seg = seg2 // 2
    ends = struct.unpack_from(f">{seg}H", data, at + 14)
    starts = struct.unpack_from(f">{seg}H", data, at + 16 + seg2)
    deltas = struct.unpack_from(f">{seg}h", data, at + 16 + 2 * seg2)
    ro_at = at + 16 + 3 * seg2
    offsets = struct.unpack_from(f">{seg}H", data, ro_at)
    out = set()
    for i in range(seg):
        start, end, delta, ro = starts[i], ends[i], deltas[i], offsets[i]
        if start == 0xFFFF:
            continue
        for c in range(start, end + 1):
            if ro == 0:
                g = (c + delta) & 0xFFFF
            else:
                (g,) = struct.unpack_from(">H", data, ro_at + 2 * i + ro + 2 * (c - start))
                if g:
                    g = (g + delta) & 0xFFFF
            if g:
                out.add(c)
    return out


def _subtable(data: bytes, at: int) -> set[int]:
    (fmt,) = struct.unpack_from(">H", data, at)
    if fmt == 0:
        glyphs = data[at + 6 : at + 6 + 256]
        return {c for c, g in enumerate(glyphs) if g}
    if fmt == 4:
        return _format4(data, at)
    if fmt == 6:
        first, count = struct.unpack_from(">HH", data, at + 6)
        glyphs = struct.unpack_from(f">{count}H", data, at + 10)
        return {first + i for i, g in enumerate(glyphs) if g}
    if fmt in (12, 13):
        (groups,) = struct.unpack_from(">L", data, at + 12)
        out = set()
        for i in range(groups):
            start, end, glyph = struct.unpack_from(">LLL", data, at + 16 + 12 * i)
            if fmt == 13:
                if glyph:
                    out.update(range(start, end + 1))
            else:
                out.update(c for c in range(start, end + 1) if glyph + c - start)
        return out
    return set()  # format 2 (CJK legacy encodings), 8, 10, 14: not Unicode maps


def _is_unicode(platform: int, encoding: int) -> bool:
    return platform == 0 or (platform == 3 and encoding in (1, 10))


def cmap_bytes(data: bytes) -> frozenset[int]:
    """The code points a font's Unicode character maps send to a real glyph."""
    tables = _tables(data)
    if "cmap" not in tables:
        raise ValueError("font has no cmap table")
    base = tables["cmap"][0]
    _version, num = struct.unpack_from(">HH", data, base)
    out: set[int] = set()
    for i in range(num):
        platform, encoding, off = struct.unpack_from(">HHL", data, base + 4 + 8 * i)
        if _is_unicode(platform, encoding):
            out |= _subtable(data, base + off)
    return frozenset(out)


@cache
def cmap(path: Path) -> frozenset[int]:
    """The code points the font file at `path` can draw."""
    return cmap_bytes(Path(path).read_bytes())


def coverage(family: str) -> frozenset[int]:
    """The code points a shipped family can draw (empty for a family not shipped)."""
    f = by_family().get(family.lower())
    return cmap(f.path) if f else frozenset()


# --- the pages' @font-face rules and the written copies -------------------------------


def _quote(name: str) -> str:
    return "'" + name.replace("\\", "\\\\").replace("'", "\\'") + "'"


def font_faces_css() -> str:
    """One `@font-face` rule per shipped font: its file beside the page, then local."""
    rules = []
    for f in load():
        fmt = "opentype" if f.file.endswith(".otf") else "truetype"
        srcs = [f"url('{URL_DIR}/{f.file}') format('{fmt}')"]
        srcs += [f"local({_quote(n)})" for n in dict.fromkeys(f.local) if n]
        rules.append(
            f"@font-face {{ font-family: {_quote(f.family)}; src: {', '.join(srcs)}; "
            "font-display: block; }"
        )
    return "\n".join(rules) + "\n"


def install(out: Path) -> list[Path]:
    """Copy every shipped font and licence into `out/fonts/`; return the files there.

    A file already there with the same bytes is left alone, so writing pages again
    into the same directory changes nothing.
    """
    target = Path(out) / URL_DIR
    target.mkdir(parents=True, exist_ok=True)
    written = []
    for name in [f.file for f in load()] + list(licence_files()):
        src, dst = FONT_DIR / name, target / name
        if not dst.exists() or dst.read_bytes() != src.read_bytes():
            shutil.copyfile(src, dst)
        written.append(dst)
    return written
