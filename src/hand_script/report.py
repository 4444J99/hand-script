"""Read-only progress report from the practice log, with a suggested next week.

The report only ever reads the log (through `log.read`); nothing here opens the log
for writing. It covers streaks, minutes and pages per script, scripts left
unpractised for `STALE_DAYS`, and a seven-day plan built from the least-practised
scripts.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from html import escape
from pathlib import Path

from hand_script import paper

from . import assess, log, review, scripts

STALE_DAYS = 14  # a script not written in this many days is flagged
FOCUS_SCRIPTS = 2  # scripts in the suggested week: the conservative concurrency cap

# Pages are estimated from the counters the log records, at the capacity of the
# printed sheets (`paper.lines_per_page`, `paper.cells_per_page`). A4 with 12 mm
# margins leaves 273 mm of height; US Letter with 12.7 mm margins leaves 254 mm:
#   copy sheet:   16 mm ruled lines        -> A4 17, Letter 15 lines per page
#   letter sheet: 14 mm rows of 10 written -> A4 19 x 10 = 190, Letter 18 x 10 = 180
LINES_PER_PAGE = paper.lines_per_page("a4")
CHARACTERS_PER_PAGE = paper.cells_per_page("a4")


@dataclass(frozen=True)
class ScriptProgress:
    """Totals for one script, and when it was last practised."""

    script: str
    sittings: int
    minutes: int
    characters: int
    lines: int
    pages: float
    days: int
    last_practised: date | None
    days_since: int | None


@dataclass(frozen=True)
class PlanDay:
    """One day of the suggested week."""

    day: date
    script: str
    minutes: int
    activity: str


@dataclass(frozen=True)
class Report:
    """Everything the printable progress report shows."""

    as_of: date
    sittings: int
    practice_days: int
    minutes: int
    pages: float
    current_streak: int
    longest_streak: int
    today_minutes: int
    daily_minimum_met: bool
    scripts: tuple[ScriptProgress, ...]
    stale: tuple[str, ...]
    plan: tuple[PlanDay, ...]
    plan_minutes: int
    paper: str = paper.DEFAULT
    assessments: tuple[assess.Assessment, ...] = ()
    # The practice card: streak rhythm and today's next review items, computed
    # from the log alone and printed on every report page.
    practised_last_7: int = 0
    practised_last_28: int = 0
    days_since_last_entry: int | None = None
    last_entry: date | None = None
    review_items: tuple[review.Item, ...] = ()


def pages_for(characters: int, lines: int, paper_id: str = paper.DEFAULT) -> float:
    """Estimate printed pages on `paper_id` from characters and lines written."""
    per_line = paper.lines_per_page(paper_id)
    per_cell = paper.cells_per_page(paper_id)
    return round(lines / per_line + characters / per_cell, 1)


def _round_up_to_5(minutes: float) -> int:
    return int(-(-minutes // 5) * 5)


def build_report(
    entries: list[dict],
    as_of: date,
    *,
    known_scripts: list[str] | None = None,
    focus: int = FOCUS_SCRIPTS,
    paper_id: str = paper.DEFAULT,
) -> Report:
    """Aggregate log entries into a report as of `as_of`.

    Entries dated after `as_of` are ignored, so a report for a past date shows the
    log as it stood then.

    Args:
        entries: Validated log entries (`log.read`).
        as_of: The report date.
        known_scripts: Scripts to account for even if never practised; defaults to
            the alphabet data files (`scripts.available()`).
        focus: How many scripts the suggested week rotates through.
        paper_id: The paper ('a4' or 'letter') pages are estimated on.

    Raises:
        ValueError: If `focus` is less than 1.
    """
    if focus < 1:
        raise ValueError("focus must be at least 1")
    paper.get(paper_id)
    entries = [e for e in entries if date.fromisoformat(e["date"]) <= as_of]
    summary = log.summarize(entries, as_of)
    streak = log.streak_report(entries, as_of)
    known = list(scripts.available() if known_scripts is None else known_scripts)

    names = sorted(set(known) | {e["script"] for e in entries})
    progress: list[ScriptProgress] = []
    for name in names:
        mine = [e for e in entries if e["script"] == name]
        chars = sum(e["characters"] for e in mine)
        lines = sum(e["lines"] for e in mine)
        last = max((date.fromisoformat(e["date"]) for e in mine), default=None)
        progress.append(
            ScriptProgress(
                script=name,
                sittings=len(mine),
                minutes=sum(e["minutes"] for e in mine),
                characters=chars,
                lines=lines,
                pages=pages_for(chars, lines, paper_id),
                days=len({e["date"] for e in mine}),
                last_practised=last,
                days_since=(as_of - last).days if last else None,
            )
        )

    stale = tuple(p.script for p in progress if p.days_since is None or p.days_since >= STALE_DAYS)

    # Least practised first: fewest minutes, then longest unpractised (never counts
    # as longest), then name for a stable order.
    def neglect(p: ScriptProgress) -> tuple[int, int, str]:
        since = p.days_since if p.days_since is not None else 10**6
        return (p.minutes, -since, p.script)

    chosen = [p.script for p in sorted(progress, key=neglect)[:focus]]

    window_start = as_of - timedelta(days=STALE_DAYS - 1)
    recent: dict[str, int] = {}
    for e in entries:
        if date.fromisoformat(e["date"]) >= window_start:
            recent[e["date"]] = recent.get(e["date"], 0) + e["minutes"]
    average = sum(recent.values()) / len(recent) if recent else 0
    per_day = max(log.DAILY_MINIMUM_MINUTES, _round_up_to_5(average))

    scored = assess.latest(entries, as_of)

    plan: list[PlanDay] = []
    if chosen:
        monday = as_of + timedelta(days=7 - as_of.weekday())
        for d in range(7):
            day = monday + timedelta(days=d)
            if d == 6:
                plan.append(
                    PlanDay(day, " + ".join(chosen), per_day, "review: letter sheet from memory")
                )
                continue
            sid = chosen[d % len(chosen)]
            mins = next(p.minutes for p in progress if p.script == sid)
            activity = (
                "trace and copy the letter sheet"
                if mins < 60
                else "copy sheet: one founding-text line, then translate it"
            )
            if sid in scored and scored[sid].weak:
                activity += "; work on " + ", ".join(scored[sid].weak)
            plan.append(PlanDay(day, sid, per_day, activity))

    return Report(
        as_of=as_of,
        sittings=summary["sittings"],
        practice_days=summary["days"],
        minutes=summary["minutes"],
        pages=round(sum(p.pages for p in progress), 1),
        current_streak=summary["current_streak"],
        longest_streak=summary["longest_streak"],
        today_minutes=summary["today_minutes"],
        daily_minimum_met=summary["daily_minimum_met"],
        scripts=tuple(progress),
        stale=stale,
        plan=tuple(plan),
        plan_minutes=sum(d.minutes for d in plan),
        paper=paper_id,
        assessments=tuple(scored.values()),
        practised_last_7=streak["practised_last_7"],
        practised_last_28=streak["practised_last_28"],
        days_since_last_entry=streak["days_since_last_entry"],
        last_entry=(date.fromisoformat(streak["last_entry"]) if streak["last_entry"] else None),
        review_items=tuple(review.build_day(as_of).items),
    )


def _since(p: ScriptProgress) -> str:
    if p.days_since is None:
        return "never"
    return "today" if p.days_since == 0 else f"{p.days_since} d ago"


def _change(a: assess.Assessment) -> str:
    if a.previous_mean is None:
        return "first"
    diff = round(a.mean - a.previous_mean, 2)
    return f"{diff:+.2f}" if diff else "same"


def format_report(r: Report) -> str:
    """Render a report as the plain text the CLI prints."""
    out = [
        f"Practice report as of {r.as_of.isoformat()}",
        f"{r.sittings} sittings on {r.practice_days} days: {r.minutes} min, ~{r.pages} pages",
        f"streak: current {r.current_streak}, longest {r.longest_streak}; today "
        f"{r.today_minutes}/{log.DAILY_MINIMUM_MINUTES} min "
        f"({'met' if r.daily_minimum_met else 'not yet'})",
        "per script:",
    ]
    for p in r.scripts:
        out.append(
            f"  {p.script:16s} {p.minutes:5d} min  {p.pages:5.1f} pages  "
            f"{p.days:3d} days  last {_since(p)}"
        )
    stale = ", ".join(r.stale) if r.stale else "none"
    out.append(f"not practised in the last {STALE_DAYS} days: {stale}")
    if r.assessments:
        out.append(f"self-assessment (latest scores, 0-{assess.MAX_SCORE}):")
        for a in r.assessments:
            weak = f"; work on {', '.join(a.weak)}" if a.weak else ""
            out.append(
                f"  {a.script:16s} {a.date.isoformat()}  {assess.format_scores(a.scores)}  "
                f"mean {a.mean:.2f} ({_change(a)}){weak}"
            )
    else:
        out.append("self-assessment: no scored sittings yet")
    out.append(f"suggested next week ({r.plan_minutes} min):")
    for d in r.plan:
        out.append(f"  {d.day.strftime('%a %Y-%m-%d')}  {d.script}  {d.minutes} min  {d.activity}")
    out.append("")
    out.append("practice card:")
    out.append(
        f"  streak: current {r.current_streak}, longest {r.longest_streak}; "
        f"practised {r.practised_last_7} of the last 7 days, "
        f"{r.practised_last_28} of the last 28 days"
    )
    if r.last_entry is None:
        out.append("  no entries yet")
    else:
        when = "today" if r.days_since_last_entry == 0 else f"{r.days_since_last_entry} days ago"
        out.append(f"  last entry {r.last_entry.isoformat()} ({when})")
    out.append(f"  next review ({len(r.review_items)} items):")
    for it in r.review_items:
        out.append(f"    {it.kind} · {it.script}: {it.prompt}")
    return "\n".join(out)


_CSS = """
@page { size: A4; margin: 12mm; }
* { box-sizing: border-box; }
body { font-family: Helvetica, Arial, FALLBACK_FONTS, sans-serif;
       color: #222; margin: 0; font-size: 10pt; }
h1 { font-size: 16pt; margin: 0 0 1mm; }
h2 { font-size: 12pt; margin: 6mm 0 2mm; }
.sub { font-size: 9pt; color: #666; margin-bottom: 3mm; }
.stats { display: flex; flex-wrap: wrap; gap: 3mm; }
.stat { border: 0.3mm solid #ccc; padding: 2mm 3mm; min-width: 30mm; }
.stat b { display: block; font-size: 15pt; }
table { width: 100%; border-collapse: collapse; }
th, td { border-bottom: 0.2mm solid #ddd; padding: 1.2mm 2mm; text-align: left; }
th { font-size: 8.5pt; color: #555; }
td.num, th.num { text-align: right; }
tr.stale td { color: #8a2b2b; }
td.weak { color: #8a2b2b; font-weight: bold; }
.bar { height: 2.5mm; background: #47a; break-inside: avoid; }
.box { display: inline-block; width: 4mm; height: 4mm; border: 0.3mm solid #555; }
.card { border: 0.4mm solid #222; padding: 3mm; margin: 2mm 0; break-inside: avoid;
        page-break-inside: avoid; }
.card p { margin: 1mm 0; }
table.review td, table.review th { font-size: 8.5pt; padding: 0.6mm 1.5mm; }
table.review th { background: #f5f5f5; }
"""
_CSS = paper.page_css(_CSS)


def render_report(r: Report) -> str:
    """Render a report as a printable HTML page for the paper it was built for."""
    sheet = paper.get(r.paper)
    top = max((p.minutes for p in r.scripts), default=0) or 1
    rows = []
    stale = set(r.stale)
    for p in r.scripts:
        width = round(100 * p.minutes / top)
        rows.append(
            f"<tr{' class=stale' if p.script in stale else ''}>"
            f"<td>{escape(p.script)}</td>"
            f'<td class="num">{p.sittings}</td><td class="num">{p.minutes}</td>'
            f'<td class="num">{p.pages}</td><td class="num">{p.days}</td>'
            f"<td>{escape(p.last_practised.isoformat() if p.last_practised else '-')}"
            f" ({escape(_since(p))})</td>"
            f'<td style="width:30%"><div class="bar" style="width:{width}%"></div></td></tr>'
        )
    plan_rows = "".join(
        f"<tr><td>{escape(d.day.strftime('%a %d %b'))}</td><td>{escape(d.script)}</td>"
        f'<td class="num">{d.minutes}</td><td>{escape(d.activity)}</td>'
        '<td><span class="box"></span> &nbsp; ____ min</td></tr>'
        for d in r.plan
    )
    stale_text = ", ".join(r.stale) if r.stale else "none - every script was written recently"
    crits = [c for c in assess.CRITERIA if any(c in a.scores for a in r.assessments)]
    score_rows = "".join(
        f"<tr><td>{escape(a.script)}</td><td>{escape(a.date.isoformat())}</td>"
        + "".join(
            f'<td class="num{" weak" if c in a.weak else ""}">'
            f"{escape(str(a.scores[c])) if c in a.scores else '-'}</td>"
            for c in crits
        )
        + f'<td class="num">{a.mean:.2f}</td><td class="num">{escape(_change(a))}</td>'
        f"<td>{escape(', '.join(a.weak) or '-')}</td></tr>"
        for a in r.assessments
    )
    if r.assessments:
        score_heads = "".join(f'<th class="num">{escape(assess.LABEL[c])}</th>' for c in crits)
        scores_html = (
            f'<div class="sub">The latest scored sitting of each script, on the rubric scale '
            f"0-{assess.MAX_SCORE} ({escape(', '.join(assess.SCALE))}); change is the mean "
            "against the scored sitting before it. A criterion at "
            f"{assess.WEAK} or below is worked on in the suggested week.</div>"
            f"<table><thead><tr><th>script</th><th>scored</th>{score_heads}"
            '<th class="num">mean</th><th class="num">change</th><th>work on</th></tr>'
            f"</thead><tbody>{score_rows}</tbody></table>"
        )
    else:
        scores_html = (
            "<p>No scored sittings yet: score a page on the script's rubric "
            "(<code>SCRIPT-rubric.html</code>) and log it with "
            "<code>hand-script log add SCRIPT --score proportion=N ...</code>.</p>"
        )
    stats = [
        ("current streak", f"{r.current_streak} d"),
        ("longest streak", f"{r.longest_streak} d"),
        ("minutes", str(r.minutes)),
        ("pages (est.)", str(r.pages)),
        ("sittings", str(r.sittings)),
        ("today", f"{r.today_minutes}/{log.DAILY_MINIMUM_MINUTES} min"),
    ]
    stat_html = "".join(f'<div class="stat"><b>{escape(v)}</b>{escape(k)}</div>' for k, v in stats)
    body = (
        f"<h1>Practice report - {r.as_of.isoformat()}</h1>"
        f'<div class="sub">Read-only summary of the practice log. Pages are estimated at '
        f"{paper.lines_per_page(sheet)} ruled lines or {paper.cells_per_page(sheet)} letter "
        f"cells per {sheet.name} page.</div>"
        f'<div class="stats">{stat_html}</div>'
        "<h2>Per script</h2>"
        '<table><thead><tr><th>script</th><th class="num">sittings</th>'
        '<th class="num">minutes</th><th class="num">pages</th><th class="num">days</th>'
        f"<th>last practised</th><th></th></tr></thead><tbody>{''.join(rows)}</tbody></table>"
        f"<h2>Not practised in the last {STALE_DAYS} days</h2>"
        f"<p>{escape(stale_text)}</p>"
        "<h2>Self-assessment</h2>"
        f"{scores_html}"
        f"<h2>Suggested next week ({r.plan_minutes} min)</h2>"
        f'<div class="sub">Built from the {len({d.script for d in r.plan[:-1]})} '
        "least-practised scripts (fewest minutes, then longest gap), at the larger of the "
        f"daily minimum and your recent daily average. Log each sitting with "
        "<code>hand-script log add SCRIPT --minutes N</code>.</div>"
        "<table><thead><tr><th>day</th><th>script</th><th class=num>min</th>"
        f"<th>activity</th><th>done</th></tr></thead><tbody>{plan_rows}</tbody></table>"
    )
    if r.last_entry is None:
        last_text = "no entries yet"
    else:
        when = "today" if r.days_since_last_entry == 0 else f"{r.days_since_last_entry} days ago"
        last_text = f"{escape(r.last_entry.isoformat())} ({when})"
    item_rows = "".join(
        f"<tr><td>{escape(it.kind)}</td><td>{escape(it.script)}</td>"
        f"<td>{review._prompt_html(it)}</td><td class='a'>{review._glyph(it.answer, it)}</td></tr>"
        for it in r.review_items
    )
    body += (
        f"<h2>Practice card</h2>"
        '<div class="card">'
        f"<p><b>streak:</b> current {r.current_streak} d, longest {r.longest_streak} d</p>"
        f"<p><b>practised:</b> {r.practised_last_7} of the last 7 days, "
        f"{r.practised_last_28} of the last 28 days</p>"
        f"<p><b>last entry:</b> {last_text}</p>"
        "</div>"
        f"<h2>Next review ({len(r.review_items)} items)</h2>"
        "<p>Write each prompt from memory in its script, then check the answer. "
        "Drawn from the date alone, so the same date always gives the same items.</p>"
        '<table class="review"><thead><tr><th>kind</th><th>script</th>'
        "<th>write from memory</th><th>answer</th></tr></thead><tbody>"
        f"{item_rows}</tbody></table>"
    )
    page = (
        "<!doctype html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>Practice report {escape(r.as_of.isoformat())}</title>"
        f"<style>{_CSS}</style></head><body>{body}</body></html>\n"
    )
    return paper.apply(page, sheet)


def default_output(as_of: date) -> Path:
    """Where `hand-script report` writes its page when no output path is given."""
    return Path("reports") / f"practice-report-{as_of.isoformat()}.html"


def write_report(html: str, output: Path, log_path: Path) -> Path:
    """Write the report page, refusing any path that is the log itself.

    Raises:
        ValueError: If `output` resolves to the same file as `log_path`.
    """
    same = output.resolve() == log_path.resolve()
    if not same and output.exists() and log_path.exists():
        same = output.samefile(log_path)
    if same:
        raise ValueError(f"refusing to write the report over the practice log {log_path}")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8")
    return output
