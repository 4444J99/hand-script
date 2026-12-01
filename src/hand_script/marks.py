"""Marks above and below: every combining mark drilled on every base it can take.

`data/marks.json` (`hand-script.marks/1`) has one entry per alphabet data file whose
script writes combining marks: vowel signs (Devanagari, Bengali, Tamil, Thai, Tibetan),
points (Hebrew, Arabic, Persian, Syriac), diacritics (Greek, Cyrillic, Coptic, Latin,
Old English, the kana voicing marks) and tone marks (Thai). Each mark gives its name,
kind, place, the sound it gives (`gives`, a template over the base's transliteration,
with per-base `sounds` where the rule does not hold and per-class `tones` for Thai),
its stroke order, and the bases it can take: letters of the alphabet file, or a letter
that already carries a mark of the same entry (a stack such as Greek ἀ + acute, or Thai
กิ + a tone mark).

`combinations` lists every (base, mark) pair with its name and sound; `marks_sheet`
prints them as `<id>-marks.html`: per mark its stroke order and sound, a model, trace
and blank cell for each combination, and copy lines (words from the file's founding
texts and the entry's vocalised passages that carry the mark, or a line of the drill
when no founding-text word does). The sheet closes with the font check.

The font check (`check_fonts`) runs `fontcheck.check` on every combination in the face
the sheet prints it in (`font`, first in the sheet's stack) at the sheet's size, and
records how each is drawn and which ones the font cannot draw in
`data/marks_rendering.json`. The faces are fetched by `fetch_fonts` from pinned Noto
releases (`FONT_SOURCES`, verified by SHA-256); the record names each face's version
and digest and a digest of each script's combinations, so a change to the data that
is not re-checked is caught by the tests.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
import urllib.request
from dataclasses import dataclass
from functools import cache
from html import escape
from importlib import resources
from pathlib import Path

from hand_script import fontcheck, paper, sheets

SCHEMA = "hand-script.marks/1"
RENDERING_SCHEMA = "hand-script.marks-rendering/1"
CELL_MM = 14.0  # the writing cell of the sheets (`.cell` in sheets.CSS)
DOTTED_CIRCLE = "◌"
KINDS = frozenset(
    {
        "vowel point",
        "vowel sign",
        "point inside the letter",
        "diacritic",
        "doubling sign",
        "tanwin",
        "hamza",
        "nasal sign",
        "sign",
        "tone mark",
        "breathing",
        "accent",
        "subscript",
        "subjoined letter",
        "voicing mark",
    }
)
PLACES = frozenset(
    {
        "above",
        "below",
        "inside",
        "left",
        "right",
        "above left",
        "above right",
        "both sides",
        "below (fused)",
    }
)
PLACEHOLDERS = frozenset({"t", "c", "tone"})
ENTRY_KEYS = frozenset(
    {"script", "title", "font", "size_pt", "edition", "notes", "vocalized", "marks", "extra_bases"}
)
MARK_KEYS = frozenset(
    {"mark", "name", "kind", "place", "sound", "gives", "strokes", "bases", "sounds", "tones"}
)
COPY_WORDS = 4  # words on a mark's copy line at most
COPY_CHARS = 30  # and characters (code points) on it
DRILL_LINE = 8  # combinations on a drill-made copy line

_PIN = "7a35fe3411ec512a8a0ed9f9e7ace74a24ea3444"
_NOTO = f"https://raw.githubusercontent.com/notofonts/notofonts.github.io/{_PIN}/fonts"
_CJK = (
    "https://raw.githubusercontent.com/notofonts/noto-cjk/f8d157532fbfaeda587e826d4cd5b21a49186f7c"
)


def _noto(name: str) -> str:
    return f"{_NOTO}/{name}/hinted/ttf/{name}-Regular.ttf"


# The face each script's combinations are printed in and checked against: file name,
# pinned download URL, SHA-256 of the file.
FONT_SOURCES: dict[str, tuple[str, str, str]] = {
    "Noto Serif": (
        "NotoSerif-Regular.ttf",
        _noto("NotoSerif"),
        "19e72cd8d595fae5bd74a5206f5d938512e1183d4fed7abb1ec1be1d7efa5f88",
    ),
    "Noto Serif Hebrew": (
        "NotoSerifHebrew-Regular.ttf",
        _noto("NotoSerifHebrew"),
        "dfd5a6aefe97a99f68fe43388342913d50bb9fbf6d3afc4d2c7725661bc4a2b1",
    ),
    "Noto Naskh Arabic": (
        "NotoNaskhArabic-Regular.ttf",
        _noto("NotoNaskhArabic"),
        "6f0a92031367b2f5a2078fe9d24f3433122b61a0bad57c423aad8f3c39aa2e6e",
    ),
    "Noto Sans Syriac": (
        "NotoSansSyriac-Regular.ttf",
        _noto("NotoSansSyriac"),
        "4440929bf1a47bb50179e8d8495641d208c63d607355e451f29ea2d3e5343290",
    ),
    "Noto Serif Devanagari": (
        "NotoSerifDevanagari-Regular.ttf",
        _noto("NotoSerifDevanagari"),
        "e272d11d271c61a8d5d0f65764fd368ae53b9f9dabcce244a8941aa8f32ccc70",
    ),
    "Noto Serif Bengali": (
        "NotoSerifBengali-Regular.ttf",
        _noto("NotoSerifBengali"),
        "c1743dce480147e4563e479ddc31d5ff6544372437428622a54c7c867c50f55b",
    ),
    "Noto Serif Tamil": (
        "NotoSerifTamil-Regular.ttf",
        _noto("NotoSerifTamil"),
        "8a8cb015a3afec2998e01aabcb42fb365994132d95dbc2150208b4fefd8dc2e4",
    ),
    "Noto Serif Thai": (
        "NotoSerifThai-Regular.ttf",
        _noto("NotoSerifThai"),
        "747b5bb1fdd329850ddd3218d872a3d2a96ab0dd544f51e5300c6d1b12071b62",
    ),
    "Noto Serif Tibetan": (
        "NotoSerifTibetan-Regular.ttf",
        _noto("NotoSerifTibetan"),
        "ee97bf3dc56e813651db734c9f35f8f1d41e7e31acf5f7d893e64ad22b292446",
    ),
    "Noto Sans Coptic": (
        "NotoSansCoptic-Regular.ttf",
        _noto("NotoSansCoptic"),
        "e70bd535d7e6cdf2346eab36ea76441059b18ee14d3243e85240b5e65eb0ad45",
    ),
    "Noto Serif JP": (
        "NotoSerifJP-Regular.otf",
        f"{_CJK}/Serif/SubsetOTF/JP/NotoSerifJP-Regular.otf",
        "2c9a12dbd4f2408c4610c7ee84a108b62d7236c3775baed618c64d9cb44b2f04",
    ),
}
DEFAULT_FONT_DIR = "fonts"  # git-ignored cache, or $HAND_SCRIPT_FONTS


class MarksError(ValueError):
    """Raised when `marks.json` is malformed."""


@dataclass(frozen=True)
class Combination:
    """One mark on one base: what the drill cell shows and the key answers."""

    mark: str  # the combining character
    mark_name: str
    base: str  # a letter, or a letter with marks already on it
    base_name: str
    text: str  # base + mark in NFC, as printed
    sound: str


# --- loading and the alphabet data ------------------------------------------------------


@cache
def load() -> dict:
    """The validated `marks.json` document (cached)."""
    text = resources.files("hand_script.data").joinpath("marks.json").read_text("utf-8")
    doc = json.loads(text)
    problems = validate(doc)
    if problems:
        raise MarksError("; ".join(problems))
    return doc


def covered() -> list[str]:
    """Ids of the alphabet data files with marks to drill, in file order."""
    return [e["script"] for e in load()["scripts"]]


def for_script(script_id: str) -> dict | None:
    """The marks entry for an alphabet data file, or None if its script writes none."""
    for entry in load()["scripts"]:
        if entry["script"] == script_id:
            return entry
    return None


def _letters(script: dict, entry: dict) -> dict[str, tuple[dict, bool]]:
    """Letter form -> (letter record, is capital), from the letter table, supplements and
    the entry's `extra_bases`."""
    out: dict[str, tuple[dict, bool]] = {}
    for table in (script["letters"], *(s["letters"] for s in sheets.supplements(script))):
        for letter in table:
            out.setdefault(letter["lower"], (letter, False))
            if letter.get("upper"):
                out.setdefault(letter["upper"], (letter, True))
    for extra in entry.get("extra_bases", []):
        rec = {"lower": extra["form"], "name": extra["name"], "translit": extra["translit"]}
        out.setdefault(extra["form"], (rec, False))
    return out


def _translit(letter: dict) -> str:
    """The base transliteration a sound template starts from: the first alternative,
    without notes ('w / ū' -> 'w', 'r (rh at the start of a word)' -> 'r')."""
    t = (letter.get("translit") or "").split(" / ")[0].split(" (")[0].strip()
    return "" if t.startswith("(") else t


def _consonant(t: str) -> str:
    """A transliteration without the inherent vowel a (ka -> k), for the abugidas."""
    return t[:-1] if t.endswith("a") else t


def _thai_class(letter: dict) -> str | None:
    m = re.search(r"\((mid|high|low) class\)", letter.get("sound", ""))
    return m.group(1) if m else None


def _mark_table(entry: dict) -> dict[str, dict]:
    return {mk["mark"]: mk for mk in entry["marks"]}


def _capitalise(s: str) -> str:
    for i, ch in enumerate(s):
        if ch.isalpha():
            return s[:i] + ch.upper() + s[i + 1 :]
    return s


def sound(entry: dict, script: dict, base: str, mark: dict) -> str:
    """The sound `mark` gives on `base`: its `sounds` entry for the base, else its `gives`
    template filled from the base's transliteration (or, for a stacked base, the sound
    that base already has)."""
    if base in mark.get("sounds", {}):
        return mark["sounds"][base]
    letters = _letters(script, entry)
    root = base[0]
    letter, capital = letters[root]
    if len(base) > 1:
        t = sound(entry, script, base[:-1], _mark_table(entry)[base[-1]])
        c = t
    else:
        t = _translit(letter)
        c = _consonant(t)
    values = {"t": t, "c": c, "tone": ""}
    if "{tone}" in mark["gives"]:
        values["tone"] = mark["tones"][_thai_class(letter) or ""]
    out = mark["gives"].format(**values).strip()
    return _capitalise(out) if capital and len(base) == 1 else out


def base_name(entry: dict, script: dict, base: str) -> str:
    """A base's name: the letter's name ('capital' added for a capital), and for a
    stacked base the names of the marks already on it."""
    letters = _letters(script, entry)
    letter, capital = letters[base[0]]
    name = ("capital " if capital else "") + letter["name"]
    table = _mark_table(entry)
    for ch in base[1:]:
        name += f" + {table[ch]['name']}"
    return name


def combinations(script: dict, entry: dict | None = None) -> list[Combination]:
    """Every (base, mark) combination of a script, mark by mark, bases in data order."""
    entry = entry or for_script(script["id"])
    if entry is None:
        return []
    out = []
    for mark in entry["marks"]:
        for base in mark["bases"]:
            out.append(
                Combination(
                    mark=mark["mark"],
                    mark_name=mark["name"],
                    base=base,
                    base_name=base_name(entry, script, base),
                    text=unicodedata.normalize("NFC", base + mark["mark"]),
                    sound=sound(entry, script, base, mark),
                )
            )
    return out


def digest(combos: list[Combination]) -> str:
    """SHA-256 of a script's combinations (their texts, in order): changes with the data."""
    return hashlib.sha256("\n".join(c.text for c in combos).encode("utf-8")).hexdigest()


# --- validation ------------------------------------------------------------------------


def strip_marks(text: str) -> str:
    """The text without its combining marks (and the Arabic dagger alif), in NFC."""
    nfd = unicodedata.normalize("NFD", text)
    return unicodedata.normalize(
        "NFC", "".join(ch for ch in nfd if unicodedata.category(ch) not in ("Mn", "Mc"))
    )


def validate(doc: dict) -> list[str]:
    """Every problem with a marks document; empty when it is sound.

    Checks the schema and keys; that each script is an alphabet data file, listed once;
    that every mark is a Unicode combining mark (Mn or Mc) with a name, of a known kind
    and place, with stroke steps and a sound template using only known placeholders;
    that every base is a letter of the file (or the entry's `extra_bases`) or a letter
    stacked with marks of the same entry that are themselves drilled on it, with no base
    twice; that `sounds` names only bases of the mark and `tones` covers every base's
    consonant class; that each script's face is a covering face of `paper.SCRIPT_FONTS`
    (or Noto Serif for Latin, Greek and Cyrillic) with a source in `FONT_SOURCES`; and
    that every vocalised passage is one of the file's copy lines with its marks written in.
    """
    from hand_script import scripts as alphabet_data

    problems: list[str] = []
    if doc.get("schema") != SCHEMA:
        problems.append(f"schema is {doc.get('schema')!r}, not {SCHEMA}")
    seen: set[str] = set()
    available = set(alphabet_data.available())
    for entry in doc.get("scripts", []):
        sid = entry.get("script", "?")
        ctx = f"marks[{sid}]"
        extra = set(entry) - ENTRY_KEYS
        missing = ENTRY_KEYS - {"extra_bases"} - set(entry)
        if extra or missing:
            problems.append(f"{ctx}: keys {sorted(extra)} unknown, {sorted(missing)} missing")
            continue
        if sid in seen or sid not in available:
            problems.append(f"{ctx}: not an alphabet data file, or listed twice")
            continue
        seen.add(sid)
        script = alphabet_data.load(sid)
        problems += _validate_font(entry, ctx)
        if not isinstance(entry["size_pt"], int | float) or not 8 <= entry["size_pt"] <= 40:
            problems.append(f"{ctx}: size_pt {entry['size_pt']!r} out of range")
        letters = _letters(script, entry)
        table = _mark_table(entry)
        if len(table) != len(entry["marks"]):
            problems.append(f"{ctx}: a mark is listed twice")
        for mark in entry["marks"]:
            problems += _validate_mark(entry, script, mark, letters, table, ctx)
        copy_texts = {line["text"] for line in script["copy_lines"]}
        for line in entry["vocalized"]:
            if strip_marks(line["text"]) not in copy_texts:
                problems.append(f"{ctx}: vocalised {line['source']} is not a copy line")
            if not line.get("edition") or not line.get("source"):
                problems.append(f"{ctx}: vocalised {line.get('source')} lacks a source")
            if strip_marks(line["text"]) == line["text"]:
                problems.append(f"{ctx}: vocalised {line['source']} carries no marks")
    return problems


def _validate_font(entry: dict, ctx: str) -> list[str]:
    face = entry["font"]
    if face not in FONT_SOURCES:
        return [f"{ctx}: font {face!r} has no source in FONT_SOURCES"]
    keys = set()
    for mark in entry["marks"]:
        for base in mark["bases"]:
            keys |= {k for k in map(paper.script_of, base) if k}
    for key in keys:
        if face not in paper.SCRIPT_FONTS[key]:
            return [f"{ctx}: font {face!r} does not cover {key}"]
    if not keys and face != "Noto Serif":
        return [f"{ctx}: font {face!r}: Latin, Greek and Cyrillic are set in Noto Serif"]
    return []


def _validate_mark(
    entry: dict, script: dict, mark: dict, letters: dict, table: dict, ctx: str
) -> list[str]:
    problems = []
    ch = mark.get("mark", "")
    ctx = f"{ctx}.{mark.get('name', ch)}"
    if set(mark) - MARK_KEYS or not {"mark", "name", "kind", "place", "sound"} <= set(mark):
        return [f"{ctx}: unknown or missing keys"]
    if len(ch) != 1 or unicodedata.category(ch) not in ("Mn", "Mc") or not unicodedata.name(ch, ""):
        problems.append(f"{ctx}: {ch!r} is not a named combining mark")
    if mark["kind"] not in KINDS or mark["place"] not in PLACES:
        problems.append(f"{ctx}: kind {mark['kind']!r} or place {mark['place']!r} unknown")
    if not mark.get("strokes") or not all(isinstance(s, str) and s for s in mark["strokes"]):
        problems.append(f"{ctx}: no stroke order")
    names = set(re.findall(r"{(\w+)}", mark.get("gives", "")))
    if not mark.get("gives") or names - PLACEHOLDERS:
        problems.append(f"{ctx}: gives {mark.get('gives')!r} uses unknown placeholders")
    bases = mark.get("bases") or []
    if not bases or len(set(bases)) != len(bases):
        problems.append(f"{ctx}: no bases, or a base twice")
    for base in bases:
        if not base or base[0] not in letters:
            problems.append(f"{ctx}: base {base!r} is not a letter of {script['id']}")
            continue
        for k in range(1, len(base)):
            below = table.get(base[k])
            if below is None or base[:k] not in below["bases"]:
                problems.append(f"{ctx}: stacked base {base!r} is not built from drilled marks")
                break
        if "{tone}" in mark.get("gives", ""):
            cls = _thai_class(letters[base[0]][0])
            if cls not in mark.get("tones", {}) and base not in mark.get("sounds", {}):
                problems.append(f"{ctx}: no tone for {base!r} ({cls} class)")
    for key in mark.get("sounds", {}):
        if key not in bases:
            problems.append(f"{ctx}: sounds names {key!r}, not a base of the mark")
    return problems


# --- copy lines ------------------------------------------------------------------------


TSHEG, SHAD = "\u0f0b", "\u0f0d"


def separator(script: dict) -> str:
    """What separates the words of a copy line: the tsheg between Tibetan syllables (the
    script writes no word spaces), else a space."""
    return TSHEG if script["id"] == "tibetan" else " "


def _tokens(text: str, sep: str) -> list[str]:
    if sep == TSHEG:
        text = text.replace(TSHEG, " ").replace(SHAD, " ")
    out = []
    for raw in text.split():
        word = raw.strip(".,;:!?·«»()[]\"'“”‘’،؛؟")
        if word:
            out.append(word)
    return out


def copy_line(script: dict, entry: dict, mark: dict) -> tuple[str, str]:
    """(text, where it is from) of a mark's copy line.

    The words (Tibetan: syllables) of the entry's vocalised passages and the file's copy
    lines that carry the mark, in passage order, up to `COPY_WORDS` words and
    `COPY_CHARS` code points; when none does, the first `DRILL_LINE` combinations of the
    drill.
    """
    ch = mark["mark"]
    sep = separator(script)
    sources = [(line["text"], line["source"]) for line in entry["vocalized"]]
    sources += [(line["text"], line["source"]) for line in script["copy_lines"]]
    words: list[str] = []
    used: list[str] = []
    for text, source in sources:
        for word in _tokens(text, sep):
            if ch not in unicodedata.normalize("NFD", word) or word in words:
                continue
            if len(sep.join([*words, word])) > COPY_CHARS or len(words) >= COPY_WORDS:
                continue
            words.append(word)
            if source not in used:
                used.append(source)
    if words:
        return sep.join(words), "words from " + "; ".join(used)
    combos = [unicodedata.normalize("NFC", base + ch) for base in mark["bases"][:DRILL_LINE]]
    return " ".join(combos), "from the drill (no founding-text word carries this mark)"


# --- the font check --------------------------------------------------------------------


def font_dir(path: str | Path | None = None) -> Path:
    """The folder holding the checked faces: `path`, else $HAND_SCRIPT_FONTS, else fonts/."""
    import os

    return Path(path or os.environ.get("HAND_SCRIPT_FONTS") or DEFAULT_FONT_DIR)


def font_files(directory: str | Path | None = None) -> dict[str, Path]:
    """Face -> file path for every face of `FONT_SOURCES` present in the font folder with
    the pinned SHA-256."""
    d = font_dir(directory)
    out = {}
    for face, (name, _url, sha) in FONT_SOURCES.items():
        p = d / name
        if p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest() == sha:
            out[face] = p
    return out


def fetch_fonts(directory: str | Path | None = None) -> list[str]:
    """Download every face of `FONT_SOURCES` missing from the font folder, verifying each
    file's SHA-256; returns a line per face.

    Raises:
        MarksError: If a download does not match its pinned digest.
    """
    d = font_dir(directory)
    d.mkdir(parents=True, exist_ok=True)
    have = font_files(d)
    lines = []
    for face, (name, url, sha) in FONT_SOURCES.items():
        if face in have:
            lines.append(f"{face}: {name} present")
            continue
        with urllib.request.urlopen(url, timeout=60) as resp:
            data = resp.read()
        got = hashlib.sha256(data).hexdigest()
        if got != sha:
            raise MarksError(f"{name}: SHA-256 {got} is not the pinned {sha}")
        (d / name).write_bytes(data)
        lines.append(f"{face}: {name} fetched ({len(data):,} bytes)")
    return lines


def check_script(script: dict, font: fontcheck.Font) -> dict:
    """The font check of one script: method counts, the tightest fit and every problem."""
    entry = for_script(script["id"])
    if entry is None:
        raise KeyError(script["id"])
    combos = combinations(script, entry)
    methods: dict[str, int] = {}
    problems = []
    top = bottom = -1e9
    measured = set()
    for c in combos:
        v = fontcheck.check(font, c.text, entry["size_pt"], CELL_MM)
        methods[v.method] = methods.get(v.method, 0) + 1
        if v.top_mm is not None:
            top, bottom = max(top, v.top_mm), max(bottom, v.bottom_mm or -1e9)
            measured.add(v.measured)
        if not v.ok:
            problems.append(
                {"text": c.text, "base": c.base_name, "mark": c.mark_name, "problem": v.problem}
            )
    return {
        "font": entry["font"],
        "size_pt": entry["size_pt"],
        "cell_mm": CELL_MM,
        "combinations": len(combos),
        "digest": digest(combos),
        "methods": dict(sorted(methods.items())),
        "measured": "; ".join(sorted(measured)),
        "highest_mm": round(top, 2),
        "lowest_mm": round(bottom, 2),
        "problems": problems,
    }


def check_fonts(directory: str | Path | None = None) -> dict:
    """The rendering record (`hand-script.marks-rendering/1`) of every script, checked
    against the faces in the font folder.

    Raises:
        MarksError: If a face is missing (run `hand-script marks --fetch-fonts`).
    """
    from hand_script import scripts as alphabet_data

    files = font_files(directory)
    faces = {e["font"] for e in load()["scripts"]}
    missing = sorted(faces - set(files))
    if missing:
        raise MarksError(
            f"faces missing from {font_dir(directory)}: {', '.join(missing)} "
            "(hand-script marks --fetch-fonts)"
        )
    fonts = {face: fontcheck.Font(files[face]) for face in sorted(faces)}
    record = {
        "schema": RENDERING_SCHEMA,
        "method": (
            "hand_script.fontcheck: the combination shaped with the face's GSUB default "
            "features and GPOS mark attachment, its ink measured from the glyph outlines and "
            f"placed in a {CELL_MM:g} mm writing cell at the sheet's print size"
        ),
        "fonts": {
            face: {
                "file": FONT_SOURCES[face][0],
                "version": font.version,
                "sha256": font.sha256,
                "url": FONT_SOURCES[face][1],
            }
            for face, font in fonts.items()
        },
        "scripts": {},
    }
    for entry in load()["scripts"]:
        script = alphabet_data.load(entry["script"])
        record["scripts"][entry["script"]] = check_script(script, fonts[entry["font"]])
    return record


def dump_rendering(record: dict) -> str:
    return json.dumps(record, ensure_ascii=False, indent=2) + "\n"


RENDERING_PATH = Path(__file__).parent / "data" / "marks_rendering.json"


@cache
def rendering() -> dict:
    """The committed rendering record (`data/marks_rendering.json`)."""
    text = resources.files("hand_script.data").joinpath("marks_rendering.json").read_text("utf-8")
    return json.loads(text)


def stale(record: dict | None = None) -> list[str]:
    """Scripts whose combinations or face changed since the record was made."""
    record = record or rendering()
    from hand_script import scripts as alphabet_data

    out = []
    for entry in load()["scripts"]:
        rec = record.get("scripts", {}).get(entry["script"])
        combos = combinations(alphabet_data.load(entry["script"]), entry)
        if (
            rec is None
            or rec["digest"] != digest(combos)
            or rec["font"] != entry["font"]
            or rec["size_pt"] != entry["size_pt"]
            or record["fonts"].get(entry["font"], {}).get("sha256")
            != FONT_SOURCES[entry["font"]][2]
        ):
            out.append(entry["script"])
    return out


# --- the sheet -------------------------------------------------------------------------

MARKS_CSS = """
.mh { display: flex; gap: 4mm; align-items: flex-start; margin: 1mm 0 2mm;
      page-break-inside: avoid; break-inside: avoid; page-break-after: avoid; }
.mh .glyph { width: 16mm; height: 16mm; flex: none; text-align: center; line-height: 16mm;
             border: 0.2mm solid #ccc; color: #333; }
.mh .about { font-size: 8.5pt; line-height: 1.3; }
.mh ol { margin: 0.5mm 0 0 4mm; padding: 0; }
.tiles { display: flex; flex-wrap: wrap; gap: 1.5mm 2mm; }
.tile { width: 42mm; break-inside: avoid; page-break-inside: avoid; }
.tile .cells { display: flex; flex: none; border-bottom: 0.2mm solid #ddd; }
.tile .cap { font-size: 6.5pt; line-height: 1.2; color: #555; height: 6mm; overflow: hidden;
             padding-top: 0.3mm; }
.tile .cap b { font-weight: normal; color: #222; }
.tile .cap .bad { color: #a22; }
.tile .cell.nodraw span { color: #a22; }
table.fc { border-collapse: collapse; width: 100%; font-size: 8pt; margin-top: 1mm; }
table.fc td, table.fc th { border-bottom: 0.2mm solid #ddd; padding: 0.4mm 1mm; text-align: left;
                           vertical-align: top; page-break-inside: avoid; }
table.fc th { font-weight: normal; color: #666; }
"""


def _tile(c: Combination, rtl: bool, problem: str) -> str:
    cls = " nodraw" if problem else ""
    d = ' dir="rtl"' if rtl else ""
    cells = (
        f'<div class="cell model{cls}">{sheets.GUIDES}<span>{escape(c.text)}</span></div>'
        f'<div class="cell ghost{cls}">{sheets.GUIDES}<span>{escape(c.text)}</span></div>'
        f'<div class="cell blank">{sheets.GUIDES}<span>{escape(c.text)}</span></div>'
    )
    bad = f' <span class="bad">font: {escape(problem)}</span>' if problem else ""
    return (
        f'<div class="tile"><div class="cells"{d}>{cells}</div>'
        f'<div class="cap"><b>{escape(c.base_name)}</b> · {escape(c.sound)}{bad}</div></div>'
    )


def _font_check_html(script: dict, entry: dict) -> str:
    rec = rendering().get("scripts", {}).get(script["id"])
    face = entry["font"]
    if rec is None or script["id"] in stale():
        return (
            '<h2 class="supp">Font check</h2><div class="sub">Not checked for the current '
            "data: run <code>hand-script marks --check-fonts --write</code>.</div>"
        )
    info = rendering()["fonts"][face]
    methods = ", ".join(f"{n} {k}" for k, n in rec["methods"].items())
    head = (
        f'<h2 class="supp">Font check</h2><div class="sub">Every combination above, in '
        f"{escape(face)} {escape(info['version'])} (SHA-256 {escape(info['sha256'][:12])}…) "
        f"at {rec['size_pt']:g} pt in the {rec['cell_mm']:g} mm cell: {rec['combinations']} "
        f"combinations ({escape(methods)}). Ink comes closest to the cell edge at "
        f"{-rec['highest_mm']:.1f} mm below its top and {-rec['lowest_mm']:.1f} mm above its "
        f"foot (measured from {escape(rec['measured'])}).</div>"
    )
    if not rec["problems"]:
        return head + '<div class="sub"><b>The font draws every combination.</b></div>'
    rows = "".join(
        f'<tr><td class="nat">{escape(p["text"])}</td><td>{escape(p["base"])} + '
        f"{escape(p['mark'])}</td><td>{escape(p['problem'])}</td></tr>"
        for p in rec["problems"]
    )
    return (
        head + f'<div class="sub"><b>Combinations the font cannot draw ({len(rec["problems"])})'
        "</b>, marked in red above:</div>"
        '<table class="fc"><tr><th>Form</th><th>Letter and mark</th><th>Problem</th></tr>'
        + rows
        + "</table>"
    )


def problems_by_text(script_id: str) -> dict[str, str]:
    """Combination text -> the font problem the committed record lists for it."""
    rec = rendering().get("scripts", {}).get(script_id) or {}
    return {p["text"]: p["problem"] for p in rec.get("problems", [])}


def marks_sheet(script: dict) -> str:
    """The printable marks drill (`<id>-marks.html`) of an alphabet data file.

    Raises:
        KeyError: If the script writes no combining marks.
    """
    entry = for_script(script["id"])
    if entry is None:
        raise KeyError(script["id"])
    rtl = script["direction"] == "rtl"
    combos = combinations(script, entry)
    bad = problems_by_text(script["id"])
    stack = f"'{entry['font']}', {script['font']}"
    style = ' style="direction:rtl;text-align:right"' if rtl else ""
    parts = [
        f"<h1>{escape(script['name'])}: marks above and below</h1>",
        f'<div class="sub">{escape(entry["title"])} &middot; for each mark: its strokes in '
        "order, then each letter with the mark to trace, copy, and write from memory in the "
        "blank cell; then a line to copy.</div>",
        f'<div class="copy"><div class="ed">{escape(entry["edition"])}</div></div>',
        '<ol class="notes">' + "".join(f"<li>{escape(n)}</li>" for n in entry["notes"]) + "</ol>",
    ]
    i = 0
    for mark in entry["marks"]:
        n = len(mark["bases"])
        mine = combos[i : i + n]
        i += n
        strokes = "".join(f"<li>{escape(s)}</li>" for s in mark["strokes"])
        line, where = copy_line(script, entry, mark)
        parts.append(
            f'<h2 class="supp">{escape(mark["name"])} &middot; {escape(mark["kind"])}, '
            f"{escape(mark['place'])} ({n})</h2>"
            f'<div class="mh"><div class="glyph">{escape(DOTTED_CIRCLE + mark["mark"])}</div>'
            f'<div class="about"><b>Sound:</b> {escape(mark["sound"])}. <b>Unicode:</b> '
            f"U+{ord(mark['mark']):04X} {escape(unicodedata.name(mark['mark']))}."
            f"<ol>{strokes}</ol></div></div>"
            '<div class="tiles"'
            + (' dir="rtl"' if rtl else "")
            + ">"
            + "".join(_tile(c, rtl, bad.get(c.text, "")) for c in mine)
            + "</div>"
            f'<div class="copy"><div class="src">Copy line: {escape(where)}</div>'
            f'<div class="line model dark"{style}>{escape(line)}</div>'
            f'<div class="line model"{style}>{escape(line)}</div>'
            '<div class="line"></div></div>'
        )
    parts.append(_font_check_html(script, entry))
    size = entry["size_pt"]
    css = (
        MARKS_CSS
        + f"\n.tile .cell, .mh .glyph {{ font-size: {size:g}pt; }}"
        + f"\n.line.model {{ font-size: {min(size, 26):g}pt; }}"
        + f"\ntable.fc td.nat {{ font-family: {stack}; font-size: 14pt; }}"
        + f"\n.mh .glyph {{ font-family: {stack}; }}"
    )
    return sheets._page(
        f"{script['name']} marks above and below", "".join(parts), script["direction"], stack, css
    )


def key_rows(script: dict) -> list[tuple[str, str, str]]:
    """(prompt, answer, detail) for every exercise row of the marks sheet, in sheet order:
    each combination (letter and mark, the form, its sound), then each mark's copy line."""
    entry = for_script(script["id"])
    if entry is None:
        raise KeyError(script["id"])
    combos = combinations(script, entry)
    rows = []
    i = 0
    for mark in entry["marks"]:
        n = len(mark["bases"])
        rows += [(f"{c.base_name} + {c.mark_name}", c.text, c.sound) for c in combos[i : i + n]]
        i += n
        line, where = copy_line(script, entry, mark)
        rows.append((f"Copy line: {mark['name']}", line, where))
    return rows


def format_entry(script: dict) -> str:
    """A plain-text summary of a script's marks and their combinations."""
    entry = for_script(script["id"])
    if entry is None:
        raise KeyError(script["id"])
    combos = combinations(script, entry)
    lines = [f"{script['name']}: {entry['title']} ({len(combos)} combinations)"]
    for mark in entry["marks"]:
        mine = [c for c in combos if c.mark == mark["mark"]]
        lines.append(
            f"  {DOTTED_CIRCLE}{mark['mark']} {mark['name']} ({mark['kind']}, {mark['place']}): "
            f"{mark['sound']}"
        )
        lines.append("    " + " ".join(c.text for c in mine))
    bad = problems_by_text(script["id"])
    if bad:
        lines.append(f"  font cannot draw: {' '.join(bad)}")
    return "\n".join(lines)
