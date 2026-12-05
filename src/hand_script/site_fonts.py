"""The registered faces bundled with the static site (`hand-script site --fonts`).

Every page of the site draws its text in the Noto faces of the font registry
(`fonts.json`), which are all under the SIL Open Font License 1.1 and so may travel with
the pages. Without them a browser falls back to whatever the machine has, and most
machines have no Tibetan, Ethiopic, Ogham, Runic, Coptic or Tifinagh face. With
`--fonts`, `build_site` calls `bundle`, which:

- reads the families each page's CSS names (`named_families`: its `<style>` blocks,
  `style` attributes and SVG `font-family` attributes, the `font` shorthand included)
  and keeps those in the registry;
- checks that every one of those faces is in the font folder (`$HAND_SCRIPT_FONTS` or
  `fonts/`, as `hand-script fonts --fetch` writes them) with the SHA-256 the registry
  pins, and stops with a message naming `hand-script fonts --fetch` if one is missing or
  differs;
- copies the faces into `<out>/fonts/` with `OFL.txt`, the licence text of every face
  copied (`font_licenses.json`: the LICENSE file at each face's pinned `license_url`);
- gives every page a `<style>` of `@font-face` rules, one per family its CSS names, each
  with a relative `url(fonts/<file>)` source, so the pages draw the same on any machine,
  offline.

The rules and the licence file are built in registry order from the committed data, so
two builds with the same date are byte-identical.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from html import unescape
from html.parser import HTMLParser
from importlib import resources
from pathlib import Path

from hand_script import fonts, glyphs, paper

FONTS_SUBDIR = "fonts"
LICENSE_FILE = "OFL.txt"
LICENSES_SCHEMA = "hand-script.font-licenses/1"
FORMATS = {".ttf": "truetype", ".otf": "opentype", ".woff": "woff", ".woff2": "woff2"}
FETCH_HINT = (
    "run `hand-script fonts --fetch` (or set $HAND_SCRIPT_FONTS to the folder of the faces)"
)

_FAMILY_DECL = re.compile(r"(?<![\w-])font-family\s*:\s*([^;{}]+)", re.IGNORECASE)
_FONT_DECL = re.compile(r"(?<![\w-])font\s*:\s*([^;{}]+)", re.IGNORECASE)


class _CSSCollector(HTMLParser):
    """The CSS text of a page: its `<style>` blocks, `style` attributes and SVG
    `font-family` attributes (each as a declaration), in document order."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._in_style = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for name, value in attrs:
            if value is None:
                continue
            if name == "style":
                self.parts.append(value)
            elif name == "font-family":
                self.parts.append(f"font-family:{value}")
        if tag == "style":
            self._in_style = True

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        self._in_style = False

    def handle_endtag(self, tag: str) -> None:
        if tag == "style":
            self._in_style = False

    def handle_data(self, data: str) -> None:
        if self._in_style:
            self.parts.append(data)


def css_text(html: str) -> str:
    """Every piece of CSS on a page, each ended by `;` and a new line."""
    collector = _CSSCollector()
    collector.feed(html)
    collector.close()
    return "".join(f"{unescape(p)};\n" for p in collector.parts)


def stacks(html: str) -> list[str]:
    """Every font-family list a page's CSS gives: `font-family` values and the family list
    of each `font` shorthand, in document order."""
    css = css_text(html)
    out = [m.group(1).strip() for m in _FAMILY_DECL.finditer(css)]
    for m in _FONT_DECL.finditer(css):
        short = glyphs._shorthand_families(m.group(1))
        if short:
            out.append(short)
    return out


def named_families(html: str, registry: dict | None = None) -> list[str]:
    """The registered families a page's CSS names, in registry order."""
    named = {f for stack in stacks(html) for f in paper.families(stack)}
    return [f["family"] for f in _faces(registry) if f["family"] in named]


def _faces(registry: dict | None) -> list[dict]:
    return (registry or fonts.load())["faces"]


def _face(family: str, registry: dict | None) -> dict:
    for f in _faces(registry):
        if f["family"] == family:
            return f
    raise KeyError(f"font {family!r} is not in the registry")


def font_face_css(families: list[str], registry: dict | None = None) -> str:
    """`@font-face` rules, one per family, each pointing at `fonts/<file>` beside the page."""
    rules = []
    for family in families:
        face = _face(family, registry)
        fmt = FORMATS.get(Path(face["file"]).suffix.lower())
        src = f"url({FONTS_SUBDIR}/{face['file']})" + (f" format('{fmt}')" if fmt else "")
        rules.append(
            f"@font-face{{font-family:'{family}';src:{src};"
            "font-style:normal;font-weight:400;font-display:swap}"
        )
    return "".join(rules)


def add_font_faces(html: str, registry: dict | None = None) -> str:
    """The page with a `<style>` of `@font-face` rules for every registered family its CSS
    names, placed before `</head>`; unchanged when it names none."""
    families = named_families(html, registry)
    if not families:
        return html
    if "</head>" not in html:
        raise ValueError("page has no </head> tag")
    style = f"<style>{font_face_css(families, registry)}</style>"
    return html.replace("</head>", style + "</head>", 1)


# --- the licence texts -------------------------------------------------------------------


def load_licenses() -> dict:
    """The committed licence texts (`font_licenses.json`), each checked against its SHA-256.

    Raises:
        fonts.FontsError: If the file is malformed or a text differs from its digest.
    """
    data = resources.files("hand_script.data")
    doc = json.loads(data.joinpath("font_licenses.json").read_text("utf-8"))
    if doc.get("schema") != LICENSES_SCHEMA:
        raise fonts.FontsError(f"font_licenses.json schema is {doc.get('schema')!r}")
    if not doc.get("source"):
        raise fonts.FontsError("font_licenses.json names no source")
    texts = {}
    for entry in doc["licenses"]:
        raw = data.joinpath(entry["file"]).read_bytes()
        if hashlib.sha256(raw).hexdigest() != entry["sha256"]:
            raise fonts.FontsError(f"{entry['file']} differs from its pinned SHA-256")
        texts[entry["url"]] = raw.decode("utf-8")
    return texts


def license_text(families: list[str], registry: dict | None = None) -> str:
    """`OFL.txt`: for each licence the bundled faces are under, the faces it covers, where
    the text comes from, and the text itself.

    Raises:
        fonts.FontsError: If a face's licence is not open or its text is not committed.
    """
    texts = load_licenses()
    by_url: dict[str, list[dict]] = {}
    for family in families:
        face = _face(family, registry)
        if face["license"] not in fonts.LICENSES:
            raise fonts.FontsError(f"{family}: licence {face['license']!r} is not an open licence")
        if face["license_url"] not in texts:
            raise fonts.FontsError(f"{family}: no committed text for {face['license_url']}")
        by_url.setdefault(face["license_url"], []).append(face)
    parts = [
        "The fonts in this folder are bundled with the hand-script sheets under the licences "
        "below.\n"
    ]
    for url, faces in by_url.items():
        names = "\n".join(f"  {f['file']} ({f['family']}, version {f['version']})" for f in faces)
        parts.append(
            f"{'=' * 78}\n{fonts.LICENSES[faces[0]['license']]}\n\nFaces:\n{names}\n\n"
            f"Licence text from {url}:\n\n{texts[url]}"
        )
    return "\n".join(parts)


# --- the files ---------------------------------------------------------------------------


def verified_files(
    families: list[str], directory: str | Path | None = None, registry: dict | None = None
) -> dict[str, Path]:
    """Family -> file in the font folder, for every family, each checked against its SHA-256.

    Raises:
        fonts.FontsError: Naming every face missing from the folder or differing from the
            registry, and how to fetch them.
    """
    d = fonts.font_dir(directory)
    found, missing, differ = {}, [], []
    for family in families:
        face = _face(family, registry)
        p = d / face["file"]
        if not p.is_file():
            missing.append(face["file"])
        elif hashlib.sha256(p.read_bytes()).hexdigest() != face["sha256"]:
            differ.append(face["file"])
        else:
            found[family] = p
    if missing or differ:
        lines = [f"cannot bundle the fonts from {d}:"]
        if missing:
            lines.append(f"  missing: {', '.join(missing)}")
        if differ:
            lines.append(f"  SHA-256 differs from fonts.json: {', '.join(differ)}")
        lines.append(f"  {FETCH_HINT}")
        raise fonts.FontsError("\n".join(lines))
    return found


def bundle(
    out: Path,
    families: list[str],
    directory: str | Path | None = None,
    registry: dict | None = None,
) -> list[Path]:
    """Copy the faces of `families` and `OFL.txt` into `<out>/fonts/`; return the paths.

    Raises:
        fonts.FontsError: If a face is missing or differs (see `verified_files`).
    """
    files = verified_files(families, directory, registry)
    text = license_text(families, registry)
    dest = out / FONTS_SUBDIR
    dest.mkdir(parents=True, exist_ok=True)
    written = []
    for family in families:
        target = dest / files[family].name
        if not target.exists() or not files[family].samefile(target):
            shutil.copyfile(files[family], target)
        written.append(target)
    lic = dest / LICENSE_FILE
    lic.write_text(text, encoding="utf-8")
    written.append(lic)
    return written
