"""Daily copy-and-translate page: one founding-text passage a day, plus spaced recall.

Everything is a pure function of the calendar date. Day number ``n`` is the
count of days since `EPOCH`; the script for day ``n`` is ``n mod S`` through the
alphabet data files (`scripts.available()`), and the passage is the next one in
that script's pool each time the rotation comes back round. Recall prompts look
back `RECALL_OFFSETS` days, so a passage returns after one, three and seven days.
"""

from __future__ import annotations

<<<<<<< HEAD
import unicodedata
||||||| e4eb9e1
=======
import math
import unicodedata
>>>>>>> origin/main
from datetime import date, timedelta
from functools import cache
from html import escape

from . import scripts, sheets
from .etymology import load_lexical_network

EPOCH = date(2026, 1, 1)
RECALL_OFFSETS = (1, 3, 7)
COPY_LINES = 4  # blank ruled lines under the model and ghost lines
MAX_DAYS = 366
NO_TRANSLIT = "(no transliteration recorded for this line)"
MODEL_WIDTH_PT = 186 / 25.4 * 72

# Each recall kind: (prompt template, which passage field is the cue, which is the answer).
RECALL_KINDS = (
    ("Write in {script} from memory - the line that means:", "gloss", "text"),
    ("Translate into English:", "text", "gloss"),
    ("Write in {script} script:", "translit", "text"),
)


def day_number(day: date) -> int:
    """Days elapsed since `EPOCH` (negative before it); the rotation index for `day`."""
    return (day - EPOCH).days


@cache
def _network_passages() -> tuple:
    return load_lexical_network().passages


def passages(script: dict) -> list[dict]:
    """A script's founding-text pool: its `copy_lines`, then matching lexical-network passages.

    Each entry is ``{"source", "text", "translit", "gloss"}``. Lexical-network
    passages whose text duplicates a copy line (ignoring case) are skipped.
    """
    pool = [
        {
            "source": c["source"],
            "text": c["text"],
            "translit": c.get("translit") or NO_TRANSLIT,
            "gloss": c["gloss"],
        }
        for c in script.get("copy_lines", [])
    ]
    seen = {p["text"].casefold() for p in pool}
    for p in _network_passages():
        if p.script != script["id"] or p.text.casefold() in seen:
            continue
        seen.add(p.text.casefold())
        pool.append(
            {
                "source": p.work,
                "text": p.text,
                "translit": p.transliteration or NO_TRANSLIT,
                "gloss": p.gloss,
            }
        )
    return pool


def rotation() -> list[dict]:
    """Alphabet data files that have at least one passage, in id order."""
    out = []
    for sid in scripts.available():
        data = scripts.load(sid)
        if passages(data):
            out.append(data)
    if not out:
        raise ValueError("no script data file has any copy_lines to draw from")
    return out


def pick(day: date, rot: list[dict] | None = None) -> dict:
    """The script and passage assigned to `day`.

    Returns:
        ``{"date", "n", "script", "passage"}`` where `script` is the alphabet data.
    """
    rot = rot if rot is not None else rotation()
    n = day_number(day)
    script = rot[n % len(rot)]
    pool = passages(script)
    return {
        "date": day,
        "n": n,
        "script": script,
        "passage": pool[(n // len(rot)) % len(pool)],
    }


def recall_prompts(day: date, rot: list[dict] | None = None) -> list[dict]:
    """Three prompts drawn from earlier days' passages (`RECALL_OFFSETS` days back).

    The prompt kind rotates with the source day, so the same passage is met as a
    write-from-gloss, a translation, and a write-from-transliteration over time.
    A transliteration cue is swapped for the gloss when none is recorded.
    """
    rot = rot if rot is not None else rotation()
    out = []
    for back in RECALL_OFFSETS:
        earlier = pick(day - timedelta(days=back), rot)
        p = earlier["passage"]
        template, cue, answer = RECALL_KINDS[earlier["n"] % len(RECALL_KINDS)]
        if cue == "translit" and p["translit"] == NO_TRANSLIT:
            template, cue, answer = RECALL_KINDS[0]
        out.append(
            {
                "from": earlier["date"],
                "script": earlier["script"],
                "source": p["source"],
                "prompt": template.format(script=earlier["script"]["name"]),
                "cue": p[cue],
                "cue_is_script": cue == "text",
                "answer": p[answer],
                "answer_is_script": answer == "text",
            }
        )
    return out


def _span(text: str, script: dict | None) -> str:
    """Escape `text`; when it is in `script`, set that script's font and direction."""
    if script is None:
        return escape(text)
    d = script["direction"]
    return f'<span dir="{d}" style="font-family:{escape(script["font"])}">{escape(text)}</span>'


def _line_style(script: dict) -> str:
<<<<<<< HEAD
    text = script.get("_text", "")
    em_width = sum(
        0.0
        if unicodedata.combining(ch)
        else 1.0
        if unicodedata.east_asian_width(ch) in {"W", "F"}
        else 0.55
        for ch in text
    )
    # The copy line is 186 mm wide.  Estimate proportional Latin-like glyphs
    # at 0.55 em and full-width scripts at 1 em, retaining a safety margin for
    # font metrics so nowrap/overflow cannot clip a complete passage.
    fit_pt = 186.0 * 72 / 25.4 * 0.9 / max(1.0, em_width)
    size = min(26.0, max(10.0, fit_pt))
||||||| e4eb9e1
=======
    text = script.get("_text", "")
    # Full-width glyphs occupy about one em.  Do not use the Latin average for
    # every other script: Georgian and Armenian glyphs in the registered faces
    # are substantially wider and that estimate clipped real bundled passages.
    # 0.75 em is a deliberately conservative cross-script advance; spaces are
    # narrower and combining marks have no independent advance.
    units = sum(
        0.0
        if unicodedata.combining(ch)
        else 0.35
        if ch.isspace()
        else 1.0
        if unicodedata.east_asian_width(ch) in "WF"
        else 0.75
        for ch in text
    )
    size = min(26.0, max(10.0, MODEL_WIDTH_PT * 0.95 / max(1.0, units)))
    size = math.floor(size * 10) / 10
>>>>>>> origin/main
    rtl = ";direction:rtl;text-align:right" if script["direction"] == "rtl" else ""
    return f' style="font-family:{escape(script["font"])};font-size:{size:.1f}pt{rtl}"'


def day_section(day: date, rot: list[dict] | None = None) -> str:
    """One printable page (as an HTML ``<section>``) for `day`."""
    rot = rot if rot is not None else rotation()
    today = pick(day, rot)
    script, p = today["script"], today["passage"]
    style = _line_style({**script, "_text": p["text"]})
    text = escape(p["text"])
    parts = [
        f"<h1>{escape(script['name'])} - {day.strftime('%a %d %b %Y')}</h1>",
        f'<div class="sub">Rotation day {today["n"]} &middot; {escape(p["source"])} &middot; '
        "copy the dark line, trace the light one, then write it on the ruled lines. "
        "Read it aloud as you go. Do the recall below before you unfold the answers.</div>",
        f'<div class="line model dark"{style}>{text}</div>',
        f'<div class="line model"{style}>{text}</div>',
        '<div class="line"></div>' * COPY_LINES,
        "<h2>Recall from earlier days</h2>",
    ]
    prompts = recall_prompts(day, rot)
    for i, r in enumerate(prompts, 1):
        cue = _span(r["cue"], r["script"] if r["cue_is_script"] else None)
        parts.append(
            f'<div class="recall"><div class="q"><b>{i}.</b> {escape(r["prompt"])} '
            f'<span class="cue">{cue}</span> <span class="from">({escape(r["source"])}, '
            f"{r['from'].isoformat()})</span></div>"
            f'<div class="line"{_line_style(r["script"]) if r["answer_is_script"] else ""}>'
            "</div></div>"
        )
    answers = "".join(
        f"<li>{_span(r['answer'], r['script'] if r['answer_is_script'] else None)}</li>"
        for r in prompts
    )
    parts.append(
        '<div class="fold">fold under along this line before you start</div>'
        '<div class="answers"><h2>Answer side</h2>'
        f'<div><b>Transliteration:</b> <span class="tr">{escape(p["translit"])}</span></div>'
        f"<div><b>Gloss:</b> {escape(p['gloss'])}</div>"
        f"<div><b>Recall answers:</b><ol>{answers}</ol></div>"
        '<div class="sub">&#9744; copied &nbsp; &#9744; recalled &nbsp; minutes ____ &nbsp; '
        f"log it: <code>hand-script log add {escape(script['id'])} --minutes N</code></div>"
        "</div>"
    )
    return f'<section class="daily">{"".join(parts)}</section>'


CSS_EXTRA = (
    "<style>"
    ".daily{page-break-after:always}.daily:last-child{page-break-after:auto}"
    ".daily .line.model{white-space:normal;overflow:visible;height:auto;min-height:15mm;"
    "line-height:1.25;padding:1.5mm 0}"
    ".daily .line.model::before{top:6mm;bottom:0;border:0;"
    "background:repeating-linear-gradient(to bottom,#9bd 0,#9bd .2mm,"
    "transparent .2mm,transparent 1.25em)}"
    "h2{font-size:12pt;margin:4mm 0 1mm}"
    ".recall{page-break-inside:avoid}.recall .q{font-size:10pt;margin-top:2mm}"
    ".recall .cue{font-size:13pt}.recall .from{font-size:8pt;color:#888}"
    ".recall .line{height:13mm}"
    ".fold{margin-top:5mm;border-top:0.4mm dashed #999;font-size:8pt;color:#999;"
    "text-align:center;padding-top:1mm}"
    ".answers{font-size:10pt;padding:2mm 0}"
    ".answers ol{margin:1mm 0 2mm 6mm;padding:0}.tr{font-style:italic}"
    "</style>"
)


def daily(start: date, days: int = 1) -> str:
    """Render `days` consecutive daily pages starting at `start` as one HTML document.

    Raises:
        ValueError: If `days` is outside 1..`MAX_DAYS`.
    """
    if not 1 <= days <= MAX_DAYS:
        raise ValueError(f"--days must be between 1 and {MAX_DAYS}, got {days}")
    rot = rotation()
    body = "".join(day_section(start + timedelta(days=i), rot) for i in range(days))
    title = f"Daily copy-and-translate {start.isoformat()}"
    if days > 1:
        title += f" to {(start + timedelta(days=days - 1)).isoformat()}"
    page = sheets._page(title, body, "ltr", "serif")
    return page.replace("</head>", CSS_EXTRA + "</head>", 1)
