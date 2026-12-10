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

from . import coverage
from . import scripts as alphabet_data

WIDTH = 1080
HEIGHT = 1350
LETTERS = 6
MANIFEST = "stills-manifest.json"
SCHEMA = 1

_CSS = f"""\
* {{ box-sizing: border-box; }}
html, body {{ margin: 0; width: {WIDTH}px; height: {HEIGHT}px; overflow: hidden; }}
body {{ background: #faf8f2; color: #1c1c1c; font-family: Helvetica, Arial, sans-serif;
        padding: 56px 64px; display: flex; flex-direction: column; }}
h1 {{ font-size: 64px; margin: 0 0 8px; }}
.sub {{ font-size: 26px; color: #555; margin-bottom: 28px; line-height: 1.3;
        max-height: 70px; overflow: hidden; }}
.grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 20px; flex: 1;
         min-height: 0; }}
.card {{ border: 2px solid #cfc9b8; background: #fff; padding: 16px 20px; overflow: hidden;
         display: flex; align-items: center; gap: 24px; }}
.glyph {{ font-size: 120px; line-height: 1.1; flex: none; min-width: 140px;
          text-align: center; }}
.info {{ font-size: 21px; line-height: 1.3; color: #333; min-width: 0; }}
.info b {{ font-size: 28px; display: block; }}
.note {{ color: #666; margin-top: 6px; font-size: 18px; max-height: 110px;
         overflow: hidden; }}
footer {{ border-top: 3px solid #222; margin-top: 24px; padding-top: 14px; font-size: 20px;
          line-height: 1.35; color: #333; max-height: 130px; overflow: hidden; }}
"""


def source_of(script: dict) -> tuple[str, str] | None:
    """The (source, edition) of the script's first copy line, or None if it names none."""
    for line in script.get("copy_lines") or []:
        if line.get("source") and line.get("edition"):
            return str(line["source"]), str(line["edition"])
    return None


def render_html(script: dict) -> str:
    """The still's page for one alphabet data file (deterministic)."""
    src = source_of(script)
    if src is None:
        raise ValueError(f"{script['id']}: the data names no source")
    rtl = script["direction"] == "rtl"
    font = script["font"]
    cards = []
    for letter in script["letters"][:LETTERS]:
        sound = letter.get("sound", "")
        note = letter.get("formation", "")
        cards.append(
            f'<div class="card"><div class="glyph" style="font-family: {escape(font)}">'
            f"{escape(letter['practice'][0])}</div>"
            f'<div class="info"><b>{escape(letter["name"])}</b>{escape(sound)}'
            f'<div class="note">{escape(note)}</div></div></div>'
        )
    return (
        '<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
        f"<title>{escape(script['name'])} practice sheet</title>"
        f"<style>{_CSS}</style></head><body>"
        f"<h1>{escape(script['name'])}</h1>"
        f'<div class="sub">{escape(script["reason"])}</div>'
        f'<div class="grid" dir="{"rtl" if rtl else "ltr"}">{"".join(cards)}</div>'
        f"<footer>Source: {escape(src[0])}<br>Edition: {escape(src[1])}</footer>"
        "</body></html>\n"
    )


def complete_scripts() -> list[str]:
    """Ids of the alphabet data files `coverage` marks complete, in registry order."""
    return [sid for sid in alphabet_data.available() if not coverage.gaps(sid)]


def render(out: Path, ids: list[str] | None = None) -> dict:
    """Write one PNG per complete script into `out` plus `stills-manifest.json`.

    `ids` limits the run to those scripts (each must be complete). Returns the manifest.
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
                page.set_content(render_html(script))
                page.evaluate("document.fonts.ready.then(() => true)")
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
    (out / MANIFEST).write_text(
        json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return manifest
