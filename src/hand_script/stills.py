"""One 1080 x 1350 practice-sheet still (PNG) per complete script, for the writing lane.

Every script that `coverage.gaps` reports as complete gets one picture of its existing
practice sheet: the first letters of its data file (letterform, name, sound and the
formation note already stored) and the source and edition of its first copy line. No text
is written here; everything shown is read from the alphabet data file. A script whose
data names no source for its first copy line is skipped.

The HTML is byte-deterministic. The PNG is rendered by headless Chromium started with its
own throwaway profile directory (never the user's browser), at a device scale factor of 1.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from html import escape
from pathlib import Path

from . import coverage, fonts, site_fonts
from . import scripts as alphabet_data

WIDTH = 1080
HEIGHT = 1350
LETTERS = 6
MANIFEST = "stills-manifest.json"
SCHEMA = 1

_CSS = f"""\
* {{ box-sizing: border-box; }}
html, body {{ margin: 0; width: {WIDTH}px; height: {HEIGHT}px; overflow: hidden; }}
body {{ background: #faf8f2; color: #1c1c1c; padding: 56px 64px; display: flex;
        flex-direction: column; }}
h1 {{ font-size: 64px; margin: 0 0 28px; }}
.grid {{ display: grid; grid-template-columns: 1fr 1fr; grid-template-rows: repeat(3, 1fr);
         gap: 20px; flex: 1; min-height: 0; }}
.card {{ border: 2px solid #cfc9b8; background: #fff; padding: 14px 18px; overflow: hidden;
         display: flex; align-items: center; gap: 20px; min-height: 0; }}
.glyph {{ font-size: 96px; line-height: 1.2; flex: none; min-width: 150px;
          text-align: center; white-space: nowrap; }}
.info {{ font-size: 21px; line-height: 1.3; color: #333; min-width: 0; flex: 1; }}
.info b {{ font-size: 28px; display: block; }}
.note {{ color: #555; margin-top: 6px; font-size: 18px; }}
footer {{ border-top: 3px solid #222; margin-top: 24px; padding-top: 14px; font-size: 20px;
          line-height: 1.35; color: #333; flex: none; }}
"""

# Letters whose formation note is longer than this are passed over while enough shorter
# ones remain, so the notes can be shown whole at a readable size.
NOTE_LIMIT = 200
MIN_NOTE_PX = 12

_FIT_JS = """(min) => {
  const bad = [];
  for (const card of document.querySelectorAll('.card')) {
    const note = card.querySelector('.note');
    let px = parseFloat(getComputedStyle(note).fontSize);
    while (px > min && card.scrollHeight > card.clientHeight) {
      px -= 1; note.style.fontSize = px + 'px';
    }
    if (card.scrollHeight > card.clientHeight) bad.push(card.querySelector('b').textContent);
  }
  const page = document.documentElement;
  if (page.scrollHeight > page.clientHeight || page.scrollWidth > page.clientWidth) {
    bad.push('page');
  }
  return bad;
}"""


def source_of(script: dict) -> tuple[str, str] | None:
    """The (source, edition) of the script's first copy line, or None if it names none."""
    for line in script.get("copy_lines") or []:
        if line.get("source") and line.get("edition"):
            return str(line["source"]), str(line["edition"])
    return None


def note_of(letter: dict) -> str:
    """The letter's formation note, or its `stroke_order` where the file keeps it there."""
    return str(letter.get("formation") or letter.get("stroke_order") or "")


def shown_letters(script: dict) -> list[dict]:
    """The six letters pictured: the first ones whose formation note is short enough to
    show whole, topped up with the next in order if the file has fewer than six."""
    letters = script["letters"]
    short = [x for x in letters if len(note_of(x)) <= NOTE_LIMIT]
    chosen = short[:LETTERS]
    if len(chosen) < LETTERS:
        chosen += [x for x in letters if x not in chosen][: LETTERS - len(chosen)]
        chosen.sort(key=letters.index)
    return chosen


def _codepoints(letters: list[dict]) -> set[int]:
    return {ord(c) for x in letters for c in "".join(x["practice"][:2]) if not c.isspace()}


def _text_codepoints(script: dict) -> set[int]:
    """Every character of the words printed in the cards and the footer."""
    src = source_of(script) or ("", "")
    parts = [script["name"], *src]
    for x in shown_letters(script):
        parts += [x["name"], x.get("sound", ""), note_of(x)]
    return {ord(c) for part in parts for c in part if not c.isspace() and ord(c) > 0x7F}


def faces_for(script: dict, directory: str | Path | None = None) -> dict[str, Path]:
    """Family -> file of the registered faces the still needs: Noto Serif for the text and
    the first registered family in the script's font list that covers every pictured letter.

    Raises:
        fonts.FontsError: When a needed face is not covered by the registry or is missing
            from the font folder (run `hand-script fonts --fetch`).
    """
    probe = f"font-family: {script['font']};"
    cps = _codepoints(shown_letters(script))
    candidates = [
        f
        for f in site_fonts.named_families(f"<style>{probe}</style>")
        if all(fonts.covers(f, c) for c in cps)
    ]
    if not candidates:
        raise fonts.FontsError(
            f"{script['id']}: no registered face covers every letter shown "
            f"(font list: {script['font']})"
        )
    needed = [candidates[0], "Noto Serif"]
    # Characters of the printed words that neither face covers (the Phoenician or Ethiopic
    # examples in a formation note, say) come from other registered faces: the script's own
    # font list first, then the rest of the registry. A character no registered face
    # covers is left to the machine's own fonts.
    stack = site_fonts.named_families(f"<style>{probe}</style>")
    pool = [*stack, *(f for f in fonts.families() if f not in stack)]
    missing = {c for c in _text_codepoints(script) if not any(fonts.covers(f, c) for f in needed)}
    while missing:
        family = next((f for f in pool if any(fonts.covers(f, c) for c in missing)), None)
        if family is None:
            break
        needed.append(family)
        missing = {c for c in missing if not fonts.covers(family, c)}
    return site_fonts.verified_files(list(dict.fromkeys(needed)), directory)


def render_html(script: dict, files: dict[str, Path] | None = None) -> str:
    """The still's page for one alphabet data file (deterministic).

    `files` maps each registered family to its font file, the letters' face first (as
    `faces_for` returns it). Each becomes an `@font-face` by `file:` URL, and the letters and
    text use only those faces, so the picture does not depend on the machine's own fonts.
    """
    src = source_of(script)
    if src is None:
        raise ValueError(f"{script['id']}: the data names no source")
    rtl = script["direction"] == "rtl"
    faces = ""
    text_font, glyph_font = "serif", "serif"
    if files:
        faces = "".join(
            f"@font-face{{font-family:'{fam}';src:url('{path.resolve().as_uri()}');"
            "font-style:normal;font-weight:400}"
            for fam, path in files.items()
        )
        glyph_font = next(iter(files))
        text_font = "', '".join(
            ["Noto Serif", *(f for f in files if f != "Noto Serif")]
            if "Noto Serif" in files
            else list(files)
        )
    cards = []
    for letter in shown_letters(script):
        forms = " ".join(letter["practice"][:2])
        cards.append(
            f'<div class="card"><div class="glyph" style="font-family: \'{glyph_font}\', '
            f'serif">{escape(forms)}</div>'
            f'<div class="info"><b>{escape(letter["name"])}</b>{escape(letter.get("sound", ""))}'
            f'<div class="note">{escape(note_of(letter))}</div></div></div>'
        )
    return (
        '<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
        f"<title>{escape(script['name'])} practice sheet</title>"
        f"<style>{faces}{_CSS}body{{font-family:'{text_font}',serif}}</style></head><body>"
        f"<h1>{escape(script['name'])}</h1>"
        f'<div class="grid" dir="{"rtl" if rtl else "ltr"}">{"".join(cards)}</div>'
        f"<footer>Source: {escape(src[0])}<br>Edition: {escape(src[1])}</footer>"
        "</body></html>\n"
    )


def complete_scripts() -> list[str]:
    """Ids of the alphabet data files `coverage` marks complete, in registry order."""
    return [sid for sid in alphabet_data.available() if not coverage.gaps(sid)]


def _replace(path: Path, data: bytes) -> None:
    """Write `data` to a sibling file, then rename it over `path` (never a partial file)."""
    tmp = path.with_name(path.name + ".part")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def render(out: Path, ids: list[str] | None = None, font_dir: str | Path | None = None) -> dict:
    """Write one PNG per complete script into `out` plus `stills-manifest.json`.

    `ids` limits the run to those scripts (each must be complete); `font_dir` is the folder
    of registered faces (default $HAND_SCRIPT_FONTS or fonts/). Returns the manifest.

    Raises:
        fonts.FontsError: A needed face is missing (no image or manifest is written).
        ValueError: Chromium cannot start, or a formation note does not fit its card.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise ValueError("stills needs playwright (pip install -e '.[dev]')") from exc
    complete = complete_scripts()
    if ids:
        bad = [i for i in ids if i not in complete]
        if bad:
            raise KeyError(f"not a complete script: {', '.join(bad)}; choose from {complete}")
        complete = [i for i in complete if i in ids]
    out.mkdir(parents=True, exist_ok=True)
    (out / MANIFEST).unlink(missing_ok=True)  # no stale manifest beside half-replaced images
    needed = {sid: faces_for(alphabet_data.load(sid), font_dir) for sid in complete}
    entries, skipped = [], []
    with (
        tempfile.TemporaryDirectory(prefix="hand-script-stills-") as profile,
        sync_playwright() as pw,
    ):
        try:
            ctx = pw.chromium.launch_persistent_context(
                profile,
                headless=True,
                executable_path=os.environ.get("HAND_SCRIPT_CHROMIUM") or None,
                viewport={"width": WIDTH, "height": HEIGHT},
                device_scale_factor=1,
            )
        except Exception as exc:
            raise ValueError(
                f"chromium cannot start: {str(exc).splitlines()[0]} "
                "(playwright install chromium, or set HAND_SCRIPT_CHROMIUM)"
            ) from exc
        try:
            page = ctx.new_page()
            for sid in complete:
                script = alphabet_data.load(sid)
                src = source_of(script)
                if src is None:
                    skipped.append(sid)
                    continue
                html_path = Path(profile) / f"{sid}.html"
                html_path.write_text(render_html(script, needed[sid]), encoding="utf-8")
                page.goto(html_path.resolve().as_uri())
                page.evaluate("document.fonts.ready.then(() => true)")
                clipped = page.evaluate(_FIT_JS, MIN_NOTE_PX)
                if clipped:
                    raise ValueError(f"{sid}: formation note does not fit: {', '.join(clipped)}")
                png = page.screenshot(type="png", animations="disabled")
                name = f"{sid}.png"
                (out / name).write_bytes(png)
                entries.append(
                    {
                        "script": sid,
                        "file": name,
                        "sha256": hashlib.sha256(png).hexdigest(),
                        "source": src[0],
                        "edition": src[1],
                        "width": WIDTH,
                        "height": HEIGHT,
                    }
                )
        finally:
            ctx.close()
    manifest = {"schema": SCHEMA, "images": entries, "skipped": skipped}
    _replace(
        out / MANIFEST,
        (json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode(),
    )
    return manifest
