"""Today's page: the day's practice from the study plan, the review queue and the log.

`hand-script today` reads three things and prints one practice page, with its
answer key on a second page:

- **The study plan** (`plan.build_plan` from ``--start``, ``--track``, ``--stage``
  and ``--cap``). Its days, in order, are the *lessons*: each copy day (days 1-6
  of a week) with its letters or passage, and each checkpoint (day 7). A copy day
  with no script in play is not a lesson. A plan script the log shows stabilized
  before the plan starts (`sequencing.STABILIZE_DAYS` distinct practice days dated
  before ``--start``) is finished: its copy days are left out (and the checkpoint
  of a week that taught nothing else), so a finished script is never taught again
  and only comes back in review.
- **The practice log** (`log.read`). The lesson for a day is the one after the
  lessons already done, and one lesson is done per *practice day*: a distinct date
  on or after the plan start and before the day with at least one sitting logged.
  So a missed day rolls forward: the lesson waits for the next day you practise
  instead of being skipped, and the page says how many days the work is behind
  the plan's calendar. After a gap of `report.STALE_DAYS` days or more the page
  says so and puts the review first. When every lesson is done, the plan is
  finished and the page is review and a copy line only.
- **The spaced-review schedule** (`sequencing.next_step`): the scripts due today,
  most overdue first. Each brings `REVIEW_LETTERS` letters from the letter groups
  it has met, to write from name and sound; at most `MAX_REVIEW_SCRIPTS` scripts
  fit the page, and the rest are counted.

Plus one **copy-and-translate line**: a founding-text passage of the lesson's
script (on a checkpoint, the first script of the week), the copy line after the
number of lessons done, to copy and then translate. The answer key gives its
transliteration, translation, word-for-word gloss and edition, the letter names
of the lesson, and the answer to every review prompt.

Only log entries dated before the day are read, so the page for a day does not
change when that day's own sitting is logged: running it twice on the same day,
before or after logging, gives the same bytes. The review letters are drawn with
a generator seeded from SHA-256 of the day and the script.
"""

from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass
from datetime import date
from html import escape

from . import paper, plan, report, scripts, sequencing, sheets

MAX_REVIEW_SCRIPTS = 4
REVIEW_LETTERS = 4
COPY_BLANK_LINES = 1
TRANSLATE_LINES = 2


@dataclass(frozen=True)
class Lesson:
    """One day of the plan, as a lesson to work through."""

    index: int  # 0-based among the lessons
    week: int
    day: int  # 1-6 copy day, 7 checkpoint
    planned: date  # the plan's calendar date for it
    file: str | None  # alphabet data file id; None on a checkpoint
    copy: str  # letters (or a passage) to copy
    note: str  # letter names, or the passage source and gloss
    minutes: int
    checkpoint: tuple[str, ...] = ()  # day 7 only


@dataclass(frozen=True)
class ReviewItem:
    """One letter to write from memory, from a script due for review."""

    prompt: str  # "alpha: a"
    answer: str  # its forms


@dataclass(frozen=True)
class ReviewScript:
    """A script due today and the letters it brings."""

    script: str  # typology id
    file: str | None
    name: str
    recall: str
    due: date
    overdue: int
    weak: tuple[str, ...]
    items: tuple[ReviewItem, ...]


@dataclass(frozen=True)
class CopyLine:
    """The day's copy-and-translate line."""

    file: str
    name: str
    source: str
    text: str
    translit: str
    translation: str
    words: tuple[tuple[str, str], ...]
    edition: str


@dataclass(frozen=True)
class Today:
    """Everything on the day's page."""

    day: date
    start: date
    track: str
    stage: str
    cap: int
    lessons: int  # lessons in the plan
    done: int  # lessons done (practice days since the start)
    behind: int  # plan calendar days elapsed minus lessons done
    gap: int | None  # days since the last sitting before today; None if none
    lesson: Lesson | None  # None when the plan is finished
    finished: tuple[str, ...]  # plan scripts stabilized before the start
    review: tuple[ReviewScript, ...]
    more_review: int
    line: CopyLine | None

    @property
    def long_gap(self) -> bool:
        return self.gap is not None and self.gap >= report.STALE_DAYS


def _days_by_script(entries: list[dict], before: date) -> dict[str, set[date]]:
    out: dict[str, set[date]] = {}
    for e in entries:
        d = date.fromisoformat(e["date"])
        sid = sequencing.typology_id(e["script"])
        if d < before and sid is not None:
            out.setdefault(sid, set()).add(d)
    return out


def lessons(p: plan.Plan, finished: frozenset[str] = frozenset()) -> list[Lesson]:
    """The plan's lessons in order, leaving out copy days of `finished` data files."""
    out: list[Lesson] = []
    for wk in p.weeks:
        copy_days = [d for d in wk.days if d.number != 7 and d.script is not None]
        kept = [d for d in copy_days if d.script not in finished]
        for d in kept:
            out.append(
                Lesson(len(out), wk.number, d.number, d.date, d.script, d.copy, d.note, d.minutes)
            )
        if kept or not copy_days:  # a week taught only to a finished script has no checkpoint
            cp = wk.days[-1]
            out.append(
                Lesson(len(out), wk.number, 7, cp.date, None, "", "checkpoint", 0, wk.checkpoint)
            )
    return out


def _seed(*parts: str) -> int:
    return int.from_bytes(hashlib.sha256("|".join(parts).encode("utf-8")).digest()[:8], "big")


def _met_letters(file_id: str, days: int) -> list[dict]:
    """The letters of the letter groups a script has met after `days` practice days."""
    letters = list(scripts.load(file_id)["letters"])
    met = min(max(1, -(-days // plan.COPY_DAYS)), plan.LETTER_WEEKS)
    return letters[: met * len(letters) // plan.LETTER_WEEKS]


def _review_items(file_id: str | None, days: int, day: date) -> tuple[ReviewItem, ...]:
    if file_id is None:
        return ()
    pool = _met_letters(file_id, days)
    rng = random.Random(_seed(day.isoformat(), file_id))
    picked = sorted(rng.sample(range(len(pool)), min(REVIEW_LETTERS, len(pool))))
    return tuple(
        ReviewItem(
            f"{pool[i]['name']}: {sheets.form_sound(pool[i], 0)}", " ".join(pool[i]["practice"])
        )
        for i in picked
    )


def _line_file(p: plan.Plan, lesson: Lesson | None, all_lessons: list[Lesson]) -> str | None:
    """The data file of the copy line: the lesson's, else its week's first script."""
    if lesson is not None and lesson.file is not None:
        return lesson.file
    week = lesson.week if lesson is not None else p.weeks[-1].number
    for wk in p.weeks:
        if wk.number == week:
            for sid in [s for s, _ in wk.active] + list(wk.review):
                return p.files[sid]
    files = [x.file for x in all_lessons if x.file is not None]
    if files:
        return files[-1]
    return next(iter(p.files.values()), None)


def _copy_line(file_id: str, n: int) -> CopyLine | None:
    data = scripts.load(file_id)
    lines = data.get("copy_lines") or []
    if not lines:
        return None
    c = lines[n % len(lines)]
    return CopyLine(
        file=file_id,
        name=data["name"],
        source=c["source"],
        text=c["text"],
        translit=c.get("translit") or "",
        translation=c["gloss"],
        words=tuple((w["w"], w["g"]) for w in c.get("words") or ()),
        edition=c.get("edition") or "",
    )


def default_start(entries: list[dict], day: date) -> date:
    """The plan start when none is given: the first logged day, else `day`."""
    dates = [date.fromisoformat(e["date"]) for e in entries]
    return min(dates) if dates else day


def build_today(
    entries: list[dict],
    day: date,
    *,
    start: date | None = None,
    track: str = plan.DEFAULT_TRACK,
    stage: str = plan.DEFAULT_STAGE,
    cap: int = plan.DEFAULT_CAP,
) -> Today:
    """Work out the page for `day` from validated log entries (`log.read`).

    Raises:
        plan.PlanError: For an unknown track or stage, or a cap below 1.
    """
    start = start if start is not None else default_start(entries, day)
    p = plan.build_plan(start, track, stage, cap)
    before_start = _days_by_script(entries, start)
    finished_ids = tuple(
        sid for sid in p.files if len(before_start.get(sid, ())) >= sequencing.STABILIZE_DAYS
    )
    all_lessons = lessons(p, frozenset(p.files[s] for s in finished_ids))

    earlier = [e for e in entries if date.fromisoformat(e["date"]) < day]
    practised = {date.fromisoformat(e["date"]) for e in earlier}
    done = sum(1 for d in practised if d >= start)
    gap = (day - max(practised)).days if practised else None
    behind = max(0, (day - start).days - done)
    lesson = all_lessons[done] if done < len(all_lessons) else None

    step = sequencing.next_step(earlier, day, track=track, cap=p.cap)
    days_by = _days_by_script(entries, day)
    review = tuple(
        ReviewScript(
            script=r.script,
            file=r.file,
            name=r.name,
            recall=r.recall,
            due=r.due,
            overdue=r.overdue,
            weak=r.weak,
            items=_review_items(r.file, len(days_by.get(r.script, ())), day),
        )
        for r in step.review[:MAX_REVIEW_SCRIPTS]
    )
    file_id = _line_file(p, lesson, all_lessons)
    return Today(
        day=day,
        start=start,
        track=p.track,
        stage=stage,
        cap=p.cap,
        lessons=len(all_lessons),
        done=done,
        behind=behind,
        gap=gap,
        lesson=lesson,
        finished=finished_ids,
        review=review,
        more_review=max(0, len(step.review) - MAX_REVIEW_SCRIPTS),
        line=_copy_line(file_id, done) if file_id else None,
    )


# --- text -----------------------------------------------------------------------------


def _status(t: Today) -> list[str]:
    out = []
    if t.day < t.start:
        out.append(f"The plan starts on {t.start.isoformat()}; this is its first lesson.")
    if t.long_gap:
        out.append(
            f"Back after {t.gap} days: do the review first. The plan waited; nothing was skipped."
        )
    if t.behind:
        out.append(
            f"{t.behind} day{'s' if t.behind != 1 else ''} behind the plan's calendar: "
            "missed lessons roll forward."
        )
    if t.finished:
        out.append(f"Finished before the plan began, review only: {', '.join(t.finished)}.")
    return out


def _headline(t: Today) -> str:
    les = t.lesson
    if les is None:
        return f"The plan is finished ({t.lessons} lessons): review and copy only."
    where = f"lesson {les.index + 1} of {t.lessons}, plan week {les.week} day {les.day}"
    if les.file is None:
        return f"Checkpoint ({where}): no new letters today."
    return f"{scripts.load(les.file)['name']}, {les.minutes} min ({where})"


def format_today(t: Today) -> str:
    """The page as the plain text the CLI prints."""
    out = [
        f"Today {t.day.isoformat()} (plan from {t.start.isoformat()}, track {t.track})",
        *_status(t),
        "new letters: " + _headline(t),
    ]
    les = t.lesson
    if les is not None and les.file is not None:
        out += [f"  copy: {les.copy}", f"  {les.note}"]
    if les is not None:
        out += [f"  - {c}" for c in les.checkpoint]
    out.append("review due:" if t.review else "review due: nothing")
    for r in t.review:
        late = f", {r.overdue} d overdue" if r.overdue else ""
        rework = f"; rework {', '.join(r.weak)}" if r.weak else ""
        out.append(f"  {r.name}: {r.recall}{rework} (due {r.due.isoformat()}{late})")
        out += [f"    {i.prompt} -> {i.answer}" for i in r.items]
    if t.more_review:
        out.append(f"  ... and {t.more_review} more: hand-script next")
    if t.line is not None:
        out += [
            f"copy and translate ({t.line.name}, {t.line.source}): {t.line.text}",
            f"  answer: {t.line.translation}",
        ]
    return "\n".join(out)


# --- the page -------------------------------------------------------------------------

_CSS = """
@page { size: A4; margin: 12mm; }
* { box-sizing: border-box; }
body { font-family: Helvetica, Arial, FALLBACK_FONTS, sans-serif;
       color: #222; margin: 0; font-size: 10pt; }
section.key { break-before: page; page-break-before: always; }
h1, h2 { font-size: 15pt; margin: 0 0 1mm; }
h2 { font-size: 11.5pt; margin: 3mm 0 1mm; }
h2.title { font-size: 15pt; margin: 0 0 1mm; }
.sub { font-size: 8.5pt; color: #666; margin-bottom: 1.5mm; }
.status { font-size: 9pt; color: #8a2b2b; margin: 0 0 1mm; }
.letters { font-size: 22pt; line-height: 1.35; color: #444; }
.cp { font-size: 9pt; margin: 0.5mm 0 0 5mm; padding: 0; }
.line { position: relative; height: 15mm; border-bottom: 0.35mm solid #47a;
        break-inside: avoid; page-break-inside: avoid; }
.line::before { content: ""; position: absolute; left: 0; right: 0; top: 5.5mm;
                border-top: 0.2mm dashed #9bd; }
.line.model { font-size: 22pt; line-height: 15mm; color: #bbb;
              white-space: nowrap; overflow: hidden; }
.line.model.dark { color: #555; }
.line.tr { height: 9mm; border-bottom: 0.2mm solid #999; }
.line.tr::before { display: none; }
.rv { display: flex; border-bottom: 0.2mm solid #ccc;
      break-inside: avoid; page-break-inside: avoid; }
.rv .s { width: 34mm; flex: none; font-size: 8.5pt; padding: 1mm 1mm 1mm 0; }
.rv .s b { font-size: 9.5pt; }
.rv .c { flex: 1; height: 17mm; border-left: 0.2mm solid #ccc; padding: 0.8mm 1mm;
         font-size: 7.5pt; color: #555; overflow: hidden; }
.done { font-size: 8.5pt; color: #666; margin-top: 2mm; }
.a { display: flex; border-bottom: 0.2mm solid #ddd; padding: 0.6mm 0;
     break-inside: avoid; page-break-inside: avoid; }
.a .n { width: 34mm; flex: none; font-size: 8.5pt; color: #555; }
.a .g { flex: 1; font-size: 13pt; }
.words { font-size: 8.5pt; color: #555; margin-top: 1mm; }
.words span { display: inline-block; margin: 0 3mm 1mm 0; }
.words b { font-weight: normal; color: #222; }
.ed { font-size: 7.5pt; color: #888; }
"""
_CSS = paper.page_css(_CSS)


def _style(file_id: str) -> str:
    data = scripts.load(file_id)
    rtl = ";direction:rtl;text-align:right" if data["direction"] == "rtl" else ""
    return f' style="font-family:{escape(data["font"])}{rtl}"'


def _bdi(text: str, file_id: str | None) -> str:
    if file_id is None:
        return escape(text)
    data = scripts.load(file_id)
    return (
        f'<bdi dir="{data["direction"]}" style="font-family:{escape(data["font"])}">'
        f"{escape(text)}</bdi>"
    )


def _front(t: Today) -> str:
    les = t.lesson
    parts = [
        f"<h1>Today - {escape(t.day.strftime('%a %d %b %Y'))}</h1>",
        f'<div class="sub">From the {escape(t.track)} plan starting {t.start.isoformat()}, '
        "the spaced-review schedule and the practice log. Do the review without looking, "
        "then the new letters, then the line. The answers are on the second page.</div>",
    ]
    parts += [f'<div class="status">{escape(s)}</div>' for s in _status(t)]
    parts.append("<h2>New letters</h2>")
    parts.append(f'<div class="sub"><b>{escape(_headline(t))}</b></div>')
    if les is not None and les.file is not None:
        parts += [
            f'<div class="letters"{_style(les.file)}>{escape(les.copy)}</div>',
            f'<div class="sub">{escape(les.note)}</div>',
            '<div class="line"></div>' * 2,
        ]
    elif les is not None:
        items = "".join(f"<li>{escape(c)}</li>" for c in les.checkpoint)
        parts.append(f'<ul class="cp">{items}</ul>')

    parts.append("<h2>Review due</h2>")
    if t.review:
        for r in t.review:
            late = f", {r.overdue} d late" if r.overdue else ""
            rework = (
                f'<br><span class="status">rework {escape(", ".join(r.weak))}</span>'
                if r.weak
                else ""
            )
            cells = "".join(f'<div class="c">{escape(i.prompt)}</div>' for i in r.items)
            if not cells:
                cells = f'<div class="c">{escape(r.recall)}</div>'
            parts.append(
                f'<div class="rv"><div class="s"><b>{escape(r.name)}</b><br>'
                f"{escape(r.recall)} (due {r.due.isoformat()}{late}){rework}</div>{cells}</div>"
            )
        if t.more_review:
            parts.append(
                f'<div class="sub">{t.more_review} more due: <code>hand-script next</code></div>'
            )
    else:
        parts.append('<div class="sub">Nothing due today.</div>')

    if t.line is not None:
        ln = t.line
        style = _style(ln.file)
        parts += [
            f"<h2>Copy and translate - {escape(ln.name)}, {escape(ln.source)}</h2>",
            f'<div class="line model dark"{style}>{escape(ln.text)}</div>',
            f'<div class="line model"{style}>{escape(ln.text)}</div>',
            '<div class="line"></div>' * COPY_BLANK_LINES,
            '<div class="sub">Translate into English:</div>',
            '<div class="line tr"></div>' * TRANSLATE_LINES,
        ]
    log_id = les.file if les is not None and les.file else (t.line.file if t.line else "SCRIPT")
    parts.append(
        '<div class="done">&#9744; review &nbsp; &#9744; letters &nbsp; &#9744; line &nbsp; '
        f"minutes ____ &nbsp; log it: <code>hand-script log add {escape(log_id)} "
        "--minutes N</code></div>"
    )
    return f'<section class="today">{"".join(parts)}</section>'


def _key(t: Today) -> str:
    les = t.lesson
    parts = [
        f'<h2 class="title">Answer key - {escape(t.day.strftime("%a %d %b %Y"))}</h2>',
        f'<div class="sub">Lesson {t.done + 1 if les is not None else "-"} of {t.lessons}; '
        f"{t.done} practice day{'s' if t.done != 1 else ''} logged since "
        f"{t.start.isoformat()}.</div>",
    ]
    parts.append("<h2>New letters</h2>")
    if les is not None and les.file is not None:
        parts.append(f'<div class="sub">{escape(les.note)}</div>')
    else:
        parts.append('<div class="sub">No new letters today.</div>')
    parts.append("<h2>Review</h2>")
    rows = [
        f'<div class="a"><div class="n">{escape(r.name)}: {escape(i.prompt)}</div>'
        f'<div class="g">{_bdi(i.answer, r.file)}</div></div>'
        for r in t.review
        for i in r.items
    ]
    parts += rows or ['<div class="sub">Nothing due today.</div>']
    if t.line is not None:
        ln = t.line
        words = "".join(f"<span><b>{_bdi(w, ln.file)}</b> {escape(g)}</span>" for w, g in ln.words)
        parts += [
            f"<h2>The line - {escape(ln.name)}, {escape(ln.source)}</h2>",
            f'<div class="a"><div class="n">text</div><div class="g">{_bdi(ln.text, ln.file)}'
            "</div></div>",
            '<div class="a"><div class="n">transliteration</div><div class="g">'
            f"<i>{escape(ln.translit or 'none recorded')}</i></div></div>",
            '<div class="a"><div class="n">translation</div><div class="g">'
            f"{escape(ln.translation)}</div></div>",
        ]
        if words:
            parts.append(f'<div class="words">{words}</div>')
        parts.append(
            f'<div class="ed">{escape(ln.edition or "No edition recorded in the data file.")}</div>'
        )
    return f'<section class="key">{"".join(parts)}</section>'


def render_today(t: Today) -> str:
    """The day's page and its answer key as one printable HTML document (A4)."""
    return (
        "<!doctype html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>Today {t.day.isoformat()}</title><style>{_CSS}</style></head>"
        f"<body>{_front(t)}{_key(t)}</body></html>\n"
    )
