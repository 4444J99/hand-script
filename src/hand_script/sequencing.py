"""What to learn next, from the practice log: read-only over the log and the tracks.

`hand-script next` answers three questions for one day, and prints one page with
exactly that:

1. **Start.** The next script to start on the sequencing track, or, when it may
   not start yet, the next letter group of a script already in progress.
2. **Review today.** Which started scripts are due by spaced repetition.
3. **Look-alikes.** Which cross-script look-alike pairs to drill.

Rules (all deterministic, from the log entries dated on or before the day):

- A log entry's script is a data file id (``hiragana``) or a typology id
  (``kana``); it maps to its typology id through `study_resources.json` aliases.
  Latin (and Old English, written in it) is the baseline and is never scheduled.
- **Letter groups** follow `plan.py`: a script's letters are split into
  `plan.LETTER_WEEKS` near-equal groups in data-file order, and each group gets
  `plan.COPY_DAYS` practice days, then the passages get `plan.COPY_DAYS` more. So
  the sitting after ``d`` distinct practice days works on stage ``d // COPY_DAYS``
  (groups 1-3, then passages). After ``STABILIZE_DAYS`` (24) days the script is
  stabilized and only reviewed.
- A script is **in progress** when it is not stabilized and was practised in the
  last `report.STALE_DAYS` days; one left longer is **paused** (it keeps coming
  up in review, and does not block a new script).
- A new script **starts** only if `scripts.check_interference` passes for it with
  the scripts in progress: no shared look-alike group, no two RTL abjads, no more
  than ``cap`` active scripts - the same test `plan.py` uses. Otherwise the
  warnings are printed and the next letter group of the least-practised script
  in progress is named instead.
- **Spaced review.** After a script's ``k``-th distinct practice day it is due
  again ``REVIEW_INTERVALS[min(k, 6) - 1]`` days later: 1, 3, 7, 14, 30, then
  every 60 days. Expanding intervals are the principle of graduated-interval
  recall (P. Pimsleur, "A Memory Schedule", *The Modern Language Journal* 51(2),
  1967, 73-75); the day values are this project's heuristic, starting with the
  1-3-7 spacing the daily page already uses (`daily.RECALL_OFFSETS`) and roughly
  doubling after, not figures from that paper. A script is due when that day is
  today or past; most overdue first.
- **Self-assessment.** The latest scored sitting of a script (its `scores` in the
  log, on the rubric of `assess.py`) names the criteria at `assess.WEAK` or below.
  They are printed with the script's next letter group (``work on``), and a script
  with any is due for review today even when its interval has not run out, until a
  later scored sitting lifts them.
- **Look-alikes.** The pairs of `lookalikes.json` (risk high or medium) among
  Latin, the script to start, the scripts in progress and the scripts due for
  review (every pair joins two different scripts); high risk first, in registry
  order, at most `MAX_PAIRS`, the rest counted.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from html import escape

from hand_script import paper

from . import assess, plan, report, scripts
from .lookalikes import load_lookalikes
from .scripts import check_interference, load_script_catalog
from .study_resources import load_study_resources

REVIEW_INTERVALS = (1, 3, 7, 14, 30, 60)
STABILIZE_DAYS = plan.STABILIZE_WEEKS * plan.COPY_DAYS  # 4 x 6 = 24 practice days
MAX_PAIRS = 12
BASELINE = plan.BASELINE


@dataclass(frozen=True)
class Stage:
    """One script and the letter group (or passages) of its next sitting."""

    script: str  # typology id
    file: str  # alphabet data file id
    name: str
    days: int  # distinct practice days so far
    stage: int  # 1-3 letter groups, 4 passages
    label: str  # "letter group 2 of 3" or "passages"
    copy: str  # what to copy, in the script
    note: str  # letter names, or the passage sources
    work_on: tuple[str, ...] = ()  # self-assessed criteria at assess.WEAK or below


@dataclass(frozen=True)
class Review:
    """A started script due for review today."""

    script: str
    file: str | None
    name: str
    days: int
    last: date
    due: date
    overdue: int
    recall: str  # what to write from memory
    weak: tuple[str, ...] = ()  # self-assessed criteria at assess.WEAK or below


@dataclass(frozen=True)
class Pair:
    """One look-alike pair to drill."""

    a_script: str
    a_glyph: str
    a_value: str
    b_script: str
    b_glyph: str
    b_value: str
    risk: str
    note: str


@dataclass(frozen=True)
class NextStep:
    """Everything `hand-script next` prints for one day."""

    as_of: date
    track: str
    cap: int
    action: str  # "start", "continue" or "review-only"
    start: Stage | None
    in_progress: tuple[Stage, ...]
    paused: tuple[str, ...]
    held: tuple[str, ...]  # interference warnings for the held track script
    review: tuple[Review, ...]
    pairs: tuple[Pair, ...]
    more_pairs: int
    unknown: tuple[str, ...] = field(default=())  # log scripts with no typology id


def typology_id(log_script: str) -> str | None:
    """The typology id a log entry's script stands for, or None when it is unknown."""
    catalog = {s.id for s in load_script_catalog().scripts}
    if log_script in catalog:
        return log_script
    alias = load_study_resources().aliases.get(log_script)
    return alias if alias in catalog else None


def interval_after(k: int) -> int:
    """Days until the next review after the `k`-th distinct practice day (k >= 1)."""
    return REVIEW_INTERVALS[min(k, len(REVIEW_INTERVALS)) - 1]


def stage_for(days: int) -> int:
    """Stage of the next sitting after `days` practice days: 1-3 letter groups, 4 passages."""
    return min(days // plan.COPY_DAYS, plan.LETTER_WEEKS) + 1


def _stage(sid: str, file_id: str, days: int, work_on: tuple[str, ...] = ()) -> Stage:
    data = scripts.load(file_id)
    st = stage_for(days)
    if st <= plan.LETTER_WEEKS:
        letters = plan._chunk(list(data["letters"]), plan.LETTER_WEEKS, st - 1)
        copy = "  ".join(" ".join(letter["practice"]) for letter in letters)
        note = "letters: " + ", ".join(letter["name"] for letter in letters)
        label = f"letter group {st} of {plan.LETTER_WEEKS}"
    else:
        lines = data.get("copy_lines", [])
        copy = "  /  ".join(line["text"] for line in lines)
        note = "passages: " + "; ".join(line["source"] for line in lines)
        label = "passages"
    return Stage(sid, file_id, data["name"], days, st, label, copy, note, work_on)


def _recall(file_id: str | None, days: int) -> str:
    """What a review writes from memory: the letter groups met so far, or everything."""
    if file_id is None:
        return "everything you have written in it"
    if days >= plan.LETTER_WEEKS * plan.COPY_DAYS:
        return "the whole letter sheet and one passage"
    met = min(-(-days // plan.COPY_DAYS), plan.LETTER_WEEKS)
    return "letter group 1" if met == 1 else f"letter groups 1-{met}"


def next_step(
    entries: list[dict],
    as_of: date,
    *,
    track: str = plan.DEFAULT_TRACK,
    cap: int = plan.DEFAULT_CAP,
) -> NextStep:
    """Work out the next step for `as_of` from validated log entries (`log.read`).

    Raises:
        ValueError: If `cap` is below 1.
        KeyError: If `track` is not a sequencing track.
    """
    if cap < 1:
        raise ValueError("cap must be at least 1")
    catalog = load_script_catalog()
    trk = catalog.get_track(track)
    cap = min(cap, plan.TRACK_CAPS.get(trk.id, cap), plan.COPY_DAYS)
    entries = [e for e in entries if date.fromisoformat(e["date"]) <= as_of]

    days_by: dict[str, set[date]] = {}
    unknown: set[str] = set()
    for e in entries:
        sid = typology_id(e["script"])
        if sid is None:
            unknown.add(e["script"])
        elif sid not in BASELINE:
            days_by.setdefault(sid, set()).add(date.fromisoformat(e["date"]))
    files = {sid: plan.data_file_for(sid) for sid in days_by}
    weak = {
        sid: a.weak
        for sid, a in assess.latest(entries, as_of, key=typology_id).items()
        if sid in days_by and a.weak
    }

    in_progress: list[Stage] = []
    paused: list[str] = []
    for sid in sorted(days_by):
        n, last = len(days_by[sid]), max(days_by[sid])
        file_id = files[sid]
        if n >= STABILIZE_DAYS or file_id is None:
            continue
        if (as_of - last).days >= report.STALE_DAYS:
            paused.append(sid)
        else:
            in_progress.append(_stage(sid, file_id, n, weak.get(sid, ())))

    active = [s.script for s in in_progress]
    queue: dict[str, str] = {}
    for s in trk.scripts:
        queued_file = plan.data_file_for(s)
        if s not in BASELINE and s not in days_by and queued_file is not None:
            queue[s] = queued_file
    start: Stage | None = None
    held: tuple[str, ...] = ()
    if queue:
        cand, cand_file = next(iter(queue.items()))
        rep = check_interference([*active, cand], catalog, recommended_active_cap=cap)
        if rep.group_collisions or rep.exceeds_recommended_cap:
            held = (f"{cand} waits.", *rep.warnings)
        else:
            start = _stage(cand, cand_file, 0)
    if start is not None:
        action = "start"
    elif in_progress:
        action = "continue"
        start = min(in_progress, key=lambda s: (s.days, s.script))
    else:
        action = "review-only"

    review: list[Review] = []
    for sid, ds in days_by.items():
        last = max(ds)
        due = last + timedelta(days=interval_after(len(ds)))
        if due > as_of and sid in weak:
            due = as_of  # a weak self-assessment brings it back today
        if due <= as_of:
            fid = files[sid]
            review.append(
                Review(
                    script=sid,
                    file=fid,
                    name=scripts.load(fid)["name"] if fid else sid,
                    days=len(ds),
                    last=last,
                    due=due,
                    overdue=(as_of - due).days,
                    recall=_recall(fid, len(ds)),
                    weak=weak.get(sid, ()),
                )
            )
    review.sort(key=lambda r: (-r.overdue, r.script))

    in_play = set(BASELINE) | set(active) | {r.script for r in review}
    if start is not None:
        in_play.add(start.script)
    found = load_lookalikes(script_catalog=catalog).for_scripts(sorted(in_play), min_risk="medium")
    ranked = sorted(found, key=lambda p: 0 if p.risk == "high" else 1)
    pairs = tuple(
        Pair(p.a.script, p.a.glyph, p.a.value, p.b.script, p.b.glyph, p.b.value, p.risk, p.note)
        for p in ranked[:MAX_PAIRS]
    )
    return NextStep(
        as_of=as_of,
        track=track,
        cap=cap,
        action=action,
        start=start,
        in_progress=tuple(in_progress),
        paused=tuple(paused),
        held=held,
        review=tuple(review),
        pairs=pairs,
        more_pairs=max(0, len(ranked) - MAX_PAIRS),
        unknown=tuple(sorted(unknown)),
    )


def _days(n: int) -> str:
    return f"{n} day" if n == 1 else f"{n} days"


def _headline(n: NextStep) -> str:
    s = n.start
    if n.action == "start" and s is not None:
        return f"Start {s.name} ({s.script}): {s.label}"
    if n.action == "continue" and s is not None:
        return f"Continue {s.name} ({s.script}): {s.label} (practice day {s.days + 1})"
    return "Nothing new to start: the track is done or waiting; review only"


def format_next(n: NextStep) -> str:
    """Render the next step as the plain text the CLI prints."""
    out = [f"Next step for {n.as_of.isoformat()} (track {n.track}, cap {n.cap})", _headline(n)]
    if n.start is not None:
        out += [f"  copy: {n.start.copy}", f"  {n.start.note}"]
        if n.start.work_on:
            out.append(
                f"  work on: {', '.join(n.start.work_on)} (self-assessed {assess.WEAK} or below)"
            )
    for h in n.held:
        out.append(f"  held: {h}")
    if n.in_progress:
        out.append("in progress:")
        out += [
            f"  {s.script}: {s.label}, {_days(s.days)} so far"
            + (f"; work on {', '.join(s.work_on)}" if s.work_on else "")
            for s in n.in_progress
        ]
    if n.paused:
        out.append(f"paused (no practice in {report.STALE_DAYS}+ days): {', '.join(n.paused)}")
    out.append("review today:" if n.review else "review today: nothing due")
    for r in n.review:
        late = f", {r.overdue} d overdue" if r.overdue else ""
        rework = f"; rework {', '.join(r.weak)}" if r.weak else ""
        out.append(
            f"  {r.script}: {r.recall}{rework} (last {r.last.isoformat()}, "
            f"due {r.due.isoformat()}{late})"
        )
    out.append("look-alike pairs to drill:" if n.pairs else "look-alike pairs to drill: none")
    for p in n.pairs:
        out.append(
            f"  [{p.risk}] {p.a_script} {p.a_glyph} {p.a_value}  vs  "
            f"{p.b_script} {p.b_glyph} {p.b_value}"
        )
    if n.more_pairs:
        out.append(f"  ... and {n.more_pairs} more: hand-script do-not-confuse")
    if n.unknown:
        out.append(f"not a known script, ignored: {', '.join(n.unknown)}")
    return "\n".join(out)


_CSS = """
@page { size: A4; margin: 12mm; }
* { box-sizing: border-box; }
body { font-family: Helvetica, Arial, FALLBACK_FONTS, sans-serif;
       color: #222; margin: 0; font-size: 10pt; }
h1 { font-size: 16pt; margin: 0 0 1mm; }
h2 { font-size: 12pt; margin: 5mm 0 1.5mm; }
.sub { font-size: 8.5pt; color: #666; margin-bottom: 2mm; }
.head { font-size: 13pt; font-weight: bold; margin: 3mm 0 1mm; }
.copy { font-size: 20pt; line-height: 1.5; color: #444; }
table { width: 100%; border-collapse: collapse; }
th, td { border-bottom: 0.2mm solid #ddd; padding: 1mm 2mm; text-align: left; }
th { font-size: 8.5pt; color: #555; }
td.g { font-size: 18pt; text-align: center; width: 12mm; }
.risk-high { color: #8a2b2b; font-weight: bold; }
.box { display: inline-block; width: 4mm; height: 4mm; border: 0.3mm solid #555; }
.held { color: #8a2b2b; font-size: 9pt; }
"""
_CSS = paper.page_css(_CSS)


def render_next(n: NextStep) -> str:
    """Render the next step as one printable A4 HTML page."""
    parts = [
        f"<h1>Next step - {escape(n.as_of.isoformat())}</h1>",
        f'<div class="sub">Read-only, from the practice log and the {escape(n.track)} track '
        f"(cap {n.cap}). Log the sitting with <code>hand-script log add SCRIPT "
        "--minutes N</code>.</div>",
        "<h2>Start</h2>",
        f'<div class="head">{escape(_headline(n))}</div>',
    ]
    if n.start is not None:
        font = escape(scripts.load(n.start.file)["font"])
        parts.append(
            f'<div class="copy" style="font-family:{font}">{escape(n.start.copy)}</div>'
            f'<div class="sub">{escape(n.start.note)}</div>'
        )
        if n.start.work_on:
            parts.append(
                f'<div class="held">Work on: {escape(", ".join(n.start.work_on))} '
                f"(self-assessed {assess.WEAK} or below on the rubric)</div>"
            )
    parts += [f'<div class="held">{escape(h)}</div>' for h in n.held]
    if n.in_progress or n.paused:
        rows = "".join(
            f"<li>{escape(s.name)}: {escape(s.label)}, {_days(s.days)} so far"
            + (f"; work on {escape(', '.join(s.work_on))}" if s.work_on else "")
            + "</li>"
            for s in n.in_progress
        )
        if n.paused:
            rows += f"<li>paused: {escape(', '.join(n.paused))}</li>"
        parts.append(f'<div class="sub"><ul>{rows}</ul></div>')

    parts.append("<h2>Review today</h2>")
    if n.review:
        rows = "".join(
            f"<tr><td>{escape(r.name)}</td><td>{escape(r.recall)}"
            + (f"; rework {escape(', '.join(r.weak))}" if r.weak else "")
            + "</td>"
            f"<td>{escape(r.last.isoformat())}</td><td>{escape(r.due.isoformat())}"
            f"{f' ({r.overdue} d late)' if r.overdue else ''}</td>"
            '<td><span class="box"></span></td></tr>'
            for r in n.review
        )
        parts.append(
            "<table><thead><tr><th>script</th><th>write from memory</th><th>last</th>"
            f"<th>due</th><th>done</th></tr></thead><tbody>{rows}</tbody></table>"
        )
    else:
        parts.append("<p>Nothing due.</p>")
    intervals = ", ".join(str(d) for d in REVIEW_INTERVALS)
    parts.append(
        f'<div class="sub">Due again {intervals} days after the 1st, 2nd, 3rd ... practice '
        "day, then every 60: expanding intervals after Pimsleur's graduated-interval recall "
        "(1967); the day values are this project's heuristic. A script whose latest "
        f"self-assessment has a criterion at {assess.WEAK} or below is due today until a "
        "better score is logged.</div>"
    )

    parts.append("<h2>Look-alike pairs to drill</h2>")
    if n.pairs:
        rows = "".join(
            f'<tr><td class="g"><bdi>{escape(p.a_glyph)}</bdi></td>'
            f"<td>{escape(p.a_script)} {escape(p.a_value)}</td>"
            f'<td class="g"><bdi>{escape(p.b_glyph)}</bdi></td>'
            f"<td>{escape(p.b_script)} {escape(p.b_value)}</td>"
            f'<td class="risk-{p.risk}">{escape(p.risk)}</td><td>{escape(p.note)}</td></tr>'
            for p in n.pairs
        )
        parts.append(
            "<table><thead><tr><th></th><th></th><th></th><th></th><th>risk</th><th>note</th>"
            f"</tr></thead><tbody>{rows}</tbody></table>"
        )
        if n.more_pairs:
            parts.append(
                f'<div class="sub">{n.more_pairs} more: <code>hand-script do-not-confuse</code>'
                "</div>"
            )
    else:
        parts.append("<p>None among the scripts in play.</p>")
    return (
        "<!doctype html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>Next step {escape(n.as_of.isoformat())}</title>"
        f"<style>{_CSS}</style></head><body>{''.join(parts)}</body></html>\n"
    )
