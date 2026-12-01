"""Printable weekly practice packet: progress summary + graded daily drills."""

from __future__ import annotations

from datetime import date, timedelta
from html import escape

from . import conventions, log, sheets, vocabulary

PER_DAY = 4  # letters per day; day 7 is review
FORMS_PER_DAY = 3  # entries of the `forms` table recalled per day, when a script has one
CONVENTIONS_PER_DAY = 2  # numeral / punctuation / date recall prompts per day
LEVELS = {
    1: "Level 1 - trace: dark model, light ghosts, then copy",
    2: "Level 2 - copy: look at the model, write it in the blank cells",
    3: "Level 3 - recall: read the name and sound, write from memory, then check",
}


def level_for(minutes: int) -> int:
    """Graded by total logged minutes in this script."""
    return 1 if minutes < 60 else 2 if minutes < 180 else 3


def forms(script: dict) -> list[dict]:
    """Flatten a script's letters into one dict per written form."""
    out = []
    for letter in script["letters"]:
        for i, f in enumerate(letter["practice"]):
            out.append({"form": f, "name": letter["name"], "sound": sheets.form_sound(letter, i)})
    return out


def week_letters(script: dict, week_index: int) -> list[list[dict]]:
    """Six days of PER_DAY forms advancing through the alphabet by week, then a review day."""
    fs = forms(script)
    start = (week_index * 6 * PER_DAY) % len(fs)
    days = [[fs[(start + d * PER_DAY + i) % len(fs)] for i in range(PER_DAY)] for d in range(6)]
    days.append([f for day in days for f in day])  # day 7: review of the week
    return days


def week_forms(script: dict, week_index: int) -> list[list[dict]]:
    """Six days of FORMS_PER_DAY recall items from the `forms` table, then a review day.

    Advances through the table week by week like `week_letters`; empty when the
    script has no `forms` table.
    """
    fs = sheets.form_items(script)
    if not fs:
        return []
    n = min(FORMS_PER_DAY, len(fs))
    start = (week_index * 6 * n) % len(fs)
    days = [[fs[(start + d * n + i) % len(fs)] for i in range(n)] for d in range(6)]
    days.append([f for day in days for f in day])
    return days


def _forms_recall(items: list[dict], rtl: bool) -> str:
    """Recall drill: name and sound shown, every cell blank; answers on the key page."""
    rows = "".join(_drill_row(i, 3, rtl) for i in items)
    return (
        f'<div class="src">Forms recall: write each from its name, then check the key</div>{rows}'
    )


def week_conventions(script: dict, week_index: int) -> list[list[dict]]:
    """Six days of CONVENTIONS_PER_DAY numeral, date and punctuation prompts, then review.

    Drawn from `conventions.drill_items` and advancing week by week like
    `week_letters`; day 7 reviews the week. Empty when the script has no entry.
    """
    items = conventions.drill_items(script["id"])
    if not items:
        return []
    n = min(CONVENTIONS_PER_DAY, len(items))
    start = (week_index * 6 * n) % len(items)
    days = [[items[(start + d * n + i) % len(items)] for i in range(n)] for d in range(6)]
    days.append([f for day in days for f in day])
    return days


def _conventions_recall(items: list[dict], rtl: bool) -> str:
    """Numbers, dates and punctuation from a prompt, a ruled line each; answers on the key."""
    style = ' style="direction:rtl;text-align:right"' if rtl else ""
    rows = "".join(
        f'<div class="src">{escape(i["prompt"])}</div><div class="line conv"{style}></div>'
        for i in items
    )
    return (
        '<div class="copy"><div class="src"><b>Numbers, punctuation and dates</b>: write each '
        f"from its prompt, then check the key</div>{rows}</div>"
    )


def _vocab_recall(items: list, rtl: bool) -> str:
    """Words met in earlier passages: write each from its meaning; answers on the key."""
    style = ' style="direction:rtl;text-align:right"' if rtl else ""
    rows = "".join(
        f'<div class="src">{escape(vocabulary.prompt(w))}</div><div class="line conv"{style}></div>'
        for w in items
    )
    return (
        '<div class="copy"><div class="src"><b>Words already met</b>: write each word from '
        f"its meaning, then check the key</div>{rows}</div>"
    )


def week_index(first_day: date, monday: date) -> int:
    """Weeks elapsed from `first_day` to `monday`, never negative."""
    return max(0, (monday - first_day).days // 7)


def monday_of(day: date) -> date:
    """Return the Monday of the week containing `day`."""
    return day - timedelta(days=day.weekday())


def _drill_row(item: dict, level: int, rtl: bool) -> str:
    kinds = {
        1: ["model", "ghost", "ghost"] + ["blank"] * 5,
        2: ["model"] + ["blank"] * 7,
        3: ["blank"] * 8,
    }[level]
    cells = "".join(sheets._cell(item["form"], k) for k in kinds)
    meta = f"<b>{escape(item['name'])}</b><br>{escape(item['sound'])}"
    return (
        f'<div class="row"><div class="meta">{meta}</div>'
        f'<div class="cells{" rtl" if rtl else ""}">{cells}</div></div>'
    )


def _answer_key(items: list[dict], rtl: bool) -> str:
    """Level 3 hides the models, so print a small key to check against afterwards."""
    chars = " &nbsp; ".join(escape(i["form"]) for i in items)
    d = ' style="direction:rtl;text-align:right"' if rtl else ""
    return f'<div class="sub"{d}>Check against: <span class="key">{chars}</span></div>'


def answer_key(
    script: dict,
    days: list[list[dict]],
    extra: list[list[dict]] | None = None,
    conv: list[list[dict]] | None = None,
    vocab: list[list] | None = None,
) -> str:
    """Final page: each day's forms with names, and each copy line's translation.

    Printed for every script at every level, so the copy-and-translate line on each
    day can be checked against the gloss and the word-for-word gloss afterwards.
    `extra` holds each day's forms-recall items (see `week_forms`), keyed by day;
    `conv` each day's numbers, punctuation and dates prompts (see `week_conventions`);
    `vocab` each day's word-recall items (see `vocabulary.week_words`).
    """
    rtl = script["direction"] == "rtl"
    d = ' style="direction:rtl;text-align:right"' if rtl else ""
    copies = script["copy_lines"]
    parts = ['<section class="day answers"><h2>Answer key</h2>']
    for n, items in enumerate(days):
        c = copies[n % len(copies)]
        forms_ = " &nbsp; ".join(
            f'<span class="key">{escape(i["form"])}</span> {escape(i["name"])}' for i in items
        )
        recall = ""
        if extra:
            recall = (
                '<div class="sub">Forms recall: '
                + " &nbsp; ".join(
                    f'<span class="key">{escape(i["form"])}</span> {escape(i["name"])}'
                    for i in extra[n]
                )
                + "</div>"
            )
        if conv:
            recall += (
                '<div class="sub">Numbers, punctuation and dates: '
                + " &nbsp; ".join(
                    f'<span class="key"{d}>{escape(i["answer"])}</span>' for i in conv[n]
                )
                + "</div>"
            )
        if vocab and vocab[n]:
            recall += (
                '<div class="sub">Words: '
                + " &nbsp; ".join(
                    f'<span class="key"{d}>{escape(w.form)}</span> {escape(w.gloss)}'
                    for w in vocab[n]
                )
                + "</div>"
            )
        parts.append(
            f'<div class="copy"><div class="src">Day {n + 1}</div>'
            f'<div class="sub"{d}>{forms_}</div>{recall}'
            f'<div class="src">{escape(c["source"])}: <span{d}>{escape(c["text"])}</span></div>'
            f'<div class="gloss">{escape(c["gloss"])}</div>{sheets.word_gloss(c)}</div>'
        )
    parts.append("</section>")
    return "".join(parts)


def packet(script: dict, entries: list[dict], today: date) -> str:
    """Render one week's printable packet for a script.

    Args:
        script: Alphabet data as returned by `scripts.load`.
        entries: Practice log entries used for the progress summary and drill level.
        today: Any day in the target week.

    Returns:
        A complete HTML document.
    """
    sid = script["id"]
    mine = [e for e in entries if e["script"] == sid]
    minutes = sum(e["minutes"] for e in mine)
    level = level_for(minutes)
    first = min((date.fromisoformat(e["date"]) for e in mine), default=today)
    monday = monday_of(today)
    wi = week_index(monday_of(first), monday)
    rtl = script["direction"] == "rtl"
    summary = escape(log.format_summary(log.summarize(entries, today)))
    copies = script["copy_lines"]
    parts = [
        f"<h1>{escape(script['name'])} - week of {monday.isoformat()}</h1>"
        f'<div class="sub">{escape(LEVELS[level])} &middot; {minutes} min logged in '
        f"{escape(sid)} &middot; daily minimum {log.DAILY_MINIMUM_MINUTES} min.</div>"
        f'<pre class="sum">{summary}</pre>'
        '<div class="sub">Log each sitting: <code>hand-script log add '
        f'{escape(sid)} --minutes N --characters N --focus "..."</code></div>'
    ]
    days = week_letters(script, wi)
    extra = week_forms(script, wi)
    conv = week_conventions(script, wi)
    vocab = vocabulary.week_words(script, wi)
    for d, items in enumerate(days):
        day = monday + timedelta(days=d)
        title = f"Day {d + 1} - {day.strftime('%a %d %b')}" + (" - review" if d == 6 else "")
        c = copies[d % len(copies)]
        text = escape(c["text"])
        style = ' style="direction:rtl;text-align:right"' if rtl else ""
        parts.append(
            f'<section class="day"><h2>{title}</h2>'
            + "".join(_drill_row(i, level, rtl) for i in items)
            + (_answer_key(items, rtl) if level == 3 else "")
            + (_forms_recall(extra[d], rtl) if extra else "")
            + (_conventions_recall(conv[d], rtl) if conv else "")
            + (_vocab_recall(vocab[d], rtl) if vocab[d] else "")
            + f'<div class="copy"><div class="src">Copy line: {escape(c["source"])}</div>'
            f'<div class="line model dark"{style}>{text}</div><div class="line"></div>'
            '<div class="src">Translate:</div><div class="line"></div></div>'
            '<div class="sub">&#9744; done &nbsp; minutes ____</div></section>'
        )
    parts.append(answer_key(script, days, extra, conv, vocab))
    css_extra = (
        "<style>.key{font-size:16pt;color:#555}.sum{font-size:9pt;background:#f4f4f4;padding:2mm}"
        ".day{page-break-before:always}.day h2{font-size:13pt;margin:0 0 2mm}"
        ".line.conv{height:12mm}</style>"
    )
    page = sheets._page(
        f"{script['name']} weekly packet", "".join(parts), script["direction"], script["font"]
    )
    return page.replace("</head>", css_extra + "</head>", 1)
