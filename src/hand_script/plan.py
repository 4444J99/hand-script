"""Twelve-week study plan: scripts, daily copy work, readings and checkpoints.

Everything is a pure function of the start date, the sequencing track, the
reading stage and the concurrency cap:

- **Scripts.** The track's scripts are taken in order (Latin is the baseline the
  learner already writes, and scripts without an alphabet data file are left
  out and listed). A script is *active* for `STABILIZE_WEEKS` selected weeks:
  stages 1-3 copy its letters a third at a time, and stage 4 copies its passages
  and recalls the whole inventory. Skipped rotation weeks do not advance its
  stage. Then it moves to *review*. A new script starts at the head of
  a week only if `scripts.check_interference` passes for it together with the
  scripts still active: no shared look-alike group, no two RTL abjads, and no
  more than `cap` active scripts. Otherwise it waits, and the scripts behind it
  wait too, so the track order is kept.
- **Days.** Days 1-6 of each week are copy days. The active scripts take turns
  (15 minutes), and one review script gets a 5-minute copy line. Day 7 is the
  checkpoint.
- **Readings.** The works of the chosen stage in `linguistics_canon.json`,
  writing-systems works first, are spread evenly over the twelve weeks, each
  cited with its edition.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from functools import cache
from html import escape
from uuid import NAMESPACE_URL, uuid5

from . import scripts, sheets
from .curriculum import CanonWork, load_linguistics_canon
from .scripts import ScriptCatalog, check_interference, load_script_catalog
from .study_resources import load_study_resources

PLAN_WEEKS = 12
STABILIZE_WEEKS = 4
LETTER_WEEKS = 3  # active weeks 1-3 copy letters; the last active week copies passages
COPY_DAYS = 6  # day 7 is the checkpoint
ACTIVE_MINUTES = 15
REVIEW_MINUTES = 5
DEFAULT_TRACK = "greek-first-protocol"
DEFAULT_STAGE = "undergraduate"
DEFAULT_CAP = 2
BASELINE = frozenset({"latin"})
REPORT_WEEKS = (4, 8, 12)

# Typology ids whose letters live in a differently named data file. The radicals
# come before the Hanzi, and hiragana before katakana, as in the archive's tracks.
PRIMARY_FILE = {"kana": "hiragana", "kanji": "kangxi-radicals", "runic": "elder-futhark"}

# Reading order within a stage: the writing-systems works first, since this is a
# script-learning plan, then from the foundations outward.
READING_SUBFIELDS = (
    "writing_systems",
    "foundations_structuralism",
    "historical_comparative",
    "functional_typology",
    "phonology",
    "morphology",
    "generative_syntax",
    "formal_semantics",
    "pragmatics",
    "sociolinguistics_anthropology",
    "cognitive_usage",
)

# Tracks whose own description limits concurrency below the general cap.
# brahmic-branch (scripts.json): "taken one at a time after Devanagari".
TRACK_CAPS = {"brahmic-branch": 1}

WEEKDAY = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
DEFAULT_CALENDAR_NAME = "Hand Script — 12-week study plan"


class PlanError(ValueError):
    """Raised for an unknown track or stage, or a bad concurrency cap."""


@dataclass(frozen=True)
class Reading:
    """One canon work and the plan weeks it is read in."""

    work: CanonWork
    first_week: int
    last_week: int

    def citation(self) -> str:
        """Authors (year). Title. Edition."""
        w = self.work
        ed = f" {w.edition}" if w.edition else ""
        return f"{w.authors} ({w.year}). {w.title}.{ed}"


@dataclass(frozen=True)
class Day:
    """One day of the plan: what to copy and for how long."""

    date: date
    number: int  # 1-7 within the week
    script: str | None  # alphabet data file id, None on the checkpoint day
    copy: str  # what to copy, in the script
    note: str  # what the copy is: letters and their names, or a passage source
    minutes: int
    review_script: str | None
    review_copy: str
    review_note: str
    editions: tuple[str, ...] = ()  # cited editions of the passages copied this day


@dataclass(frozen=True)
class Week:
    """One week: the scripts in play, the days, the reading and the checkpoint."""

    number: int
    start: date
    introduced: tuple[str, ...]
    active: tuple[tuple[str, int], ...]  # (typology id, week of its stabilization)
    review: tuple[str, ...]
    held: tuple[str, ...]  # why the next script did not start this week
    days: tuple[Day, ...]
    readings: tuple[Reading, ...]
    checkpoint: tuple[str, ...]

    @property
    def end(self) -> date:
        return self.start + timedelta(days=6)


@dataclass(frozen=True)
class Plan:
    """A full twelve-week plan."""

    start: date
    track: str
    track_source: str
    stage: str
    cap: int
    weeks: tuple[Week, ...]
    baseline: tuple[str, ...]
    no_data: tuple[str, ...]
    after: tuple[str, ...]  # track scripts not reached within the twelve weeks
    files: dict[str, str]  # typology id -> alphabet data file id
    readings: tuple[Reading, ...]


@cache
def _alphabet(file_id: str) -> dict:
    return scripts.load(file_id)


def data_file_for(script_id: str) -> str | None:
    """The alphabet data file that holds a typology script's letters, if any."""
    avail = set(scripts.available())
    if script_id in PRIMARY_FILE and PRIMARY_FILE[script_id] in avail:
        return PRIMARY_FILE[script_id]
    if script_id in avail:
        return script_id
    aliases = load_study_resources().aliases
    for file_id in sorted(aliases):
        if aliases[file_id] == script_id and file_id in avail:
            return file_id
    return None


def reading_list(stage: str) -> tuple[Reading, ...]:
    """The stage's canon works in reading order, spread over `PLAN_WEEKS` weeks.

    `stage` is a canon stage or ``"all"``. With n works, work i is read in weeks
    floor(i*12/n)+1 to floor((i+1)*12/n); fewer than twelve works means each
    spans one or more weeks, more than twelve means some weeks have two.
    """
    canon = load_linguistics_canon()
    if stage != "all" and stage not in canon.stages:
        raise PlanError(f"unknown stage '{stage}' (expected one of {', '.join(canon.stages)}, all)")
    works = canon.filter_works(stage=None if stage == "all" else stage)
    order = {s: i for i, s in enumerate(READING_SUBFIELDS)}
    ranked = sorted(works, key=lambda w: (order.get(w.subfield, len(order)), w.year, w.id))
    n = len(ranked)
    out = []
    for i, work in enumerate(ranked):
        first = i * PLAN_WEEKS // n + 1
        last = max(first, (i + 1) * PLAN_WEEKS // n)
        out.append(Reading(work, first, last))
    return tuple(out)


def _chunk(items: list, parts: int, index: int) -> list:
    """The `index`-th of `parts` near-equal consecutive slices of `items`."""
    size = len(items)
    return items[index * size // parts : (index + 1) * size // parts]


def _letters_copy(file_id: str, week_of_script: int, part: int, parts: int) -> tuple[str, str]:
    data = _alphabet(file_id)
    letters = _chunk(_chunk(list(data["letters"]), LETTER_WEEKS, week_of_script - 1), parts, part)
    copy = "  ".join(" ".join(letter["practice"]) for letter in letters)
    names = ", ".join(letter["name"] for letter in letters)
    return copy, f"letters: {names}"


def _letter_groups_copy(
    file_id: str, first_group: int, last_group: int, part: int, parts: int
) -> tuple[str, str]:
    """Copy a share of consecutive teaching groups, catching up after an omitted week."""
    data = _alphabet(file_id)
    letters = []
    for group in range(first_group, last_group + 1):
        letters.extend(_chunk(list(data["letters"]), LETTER_WEEKS, group - 1))
    letters = _chunk(letters, parts, part)
    copy = "  ".join(" ".join(letter["practice"]) for letter in letters)
    names = ", ".join(letter["name"] for letter in letters)
    return copy, f"letters: {names}"


def _passage(file_id: str, index: int) -> tuple[str, str, str]:
    """(text, "source: gloss", "source - edition") of a copy line; no edition gives ""."""
    lines = _alphabet(file_id)["copy_lines"]
    line = lines[index % len(lines)]
    edition = f"{line['source']} - {line['edition']}" if line.get("edition") else ""
    return line["text"], f"{line['source']}: {line['gloss']}", edition


def _schedule(
    track_scripts: tuple[str, ...], files: dict[str, str], catalog: ScriptCatalog, cap: int
) -> tuple[list[tuple[tuple[str, ...], list[tuple[str, int]], list[str], list[str]]], list[str]]:
    """Week by week: (introduced, active with learning stage, review, held), and remainder."""
    queue = [s for s in track_scripts if s not in BASELINE and s in files]
    # The second value is the next learning stage, not an elapsed-week count.
    # A script advances only in a week in which the copy-day rotation selects it.
    active: list[tuple[str, int]] = []
    review: list[str] = []
    weeks = []
    for w in range(1, PLAN_WEEKS + 1):
        for sid, learning_stage in list(active):
            if learning_stage > STABILIZE_WEEKS:
                active.remove((sid, learning_stage))
                review.append(sid)
        introduced: list[str] = []
        held: list[str] = []
        while queue:
            cand = queue[0]
            report = check_interference(
                [s for s, _ in active] + [cand], catalog, recommended_active_cap=cap
            )
            if report.group_collisions or report.exceeds_recommended_cap:
                held = list(report.warnings)
                break
            active.append((cand, 1))
            introduced.append(cand)
            queue.pop(0)
        weeks.append((tuple(introduced), list(active), list(review), held))
        turn = [sid for sid, _ in active] or list(review)
        selected = (
            {turn[((w - 1) * COPY_DAYS + i) % len(turn)] for i in range(COPY_DAYS)}
            if turn
            else set()
        )
        active = [(sid, learning_stage + (sid in selected)) for sid, learning_stage in active]
    return weeks, queue


def build_plan(
    start: date,
    track: str = DEFAULT_TRACK,
    stage: str = DEFAULT_STAGE,
    cap: int = DEFAULT_CAP,
) -> Plan:
    """Build the twelve-week plan starting on `start`.

    Raises:
        PlanError: For an unknown track or stage, or a cap below 1.
    """
    if cap < 1:
        raise PlanError(f"cap must be at least 1, got {cap}")
    catalog = load_script_catalog()
    try:
        trk = catalog.get_track(track)
    except KeyError as exc:
        raise PlanError(exc.args[0]) from exc
    cap = min(cap, TRACK_CAPS.get(trk.id, cap))
    files = {s: f for s in trk.scripts if (f := data_file_for(s)) is not None}
    no_data = tuple(s for s in trk.scripts if s not in files and s not in BASELINE)
    baseline = tuple(s for s in trk.scripts if s in BASELINE)
    readings = reading_list(stage)
    sched, left = _schedule(trk.scripts, files, catalog, cap)
    names = {s.id: s.name for s in catalog.scripts}
    copy_counts: dict[str, int] = {}
    letter_groups: dict[str, int] = {}
    delayed_letters: set[str] = set()

    weeks: list[Week] = []
    for w, (introduced, active, review, held) in enumerate(sched, 1):
        wk_start = start + timedelta(weeks=w - 1)
        active_k = tuple(active)
        turn = [sid for sid, _ in active_k] or list(review)
        selected = (
            [turn[((w - 1) * COPY_DAYS + i) % len(turn)] for i in range(COPY_DAYS)] if turn else []
        )
        days: list[Day] = []
        week_turn = (
            sorted(turn, key=lambda sid: (copy_counts.get(sid, 0), turn.index(sid)))[:COPY_DAYS]
            if len(turn) > COPY_DAYS
            else turn
        )
        week_letter_groups: dict[str, tuple[int, int]] = {}
        for sid in week_turn:
            k = dict(active_k).get(sid)
            completed = letter_groups.get(sid, 0)
            if k is not None and completed < LETTER_WEEKS:
                due = min(k, LETTER_WEEKS)
                if completed < k - 1:
                    delayed_letters.add(sid)
                week_letter_groups[sid] = (completed + 1, due)
        for d in range(1, COPY_DAYS + 1):
            day_date = wk_start + timedelta(days=d - 1)
<<<<<<< HEAD
            sid = week_turn[(d - 1) % len(week_turn)] if week_turn else None
||||||| 209f380
            sid = turn[(d - 1) % len(turn)] if turn else None
=======
            # Carry the rotation forward between weeks.  Restarting at zero
            # permanently starves entries beyond the six copy days when a
            # caller deliberately chooses a large concurrency cap.
            sid = selected[d - 1] if selected else None
>>>>>>> origin/main
            copy = note = ""
            minutes = 0
            editions: list[str] = []
            if sid is not None:
<<<<<<< HEAD
                mine = [i for i in range(COPY_DAYS) if week_turn[i % len(week_turn)] == sid]
||||||| 209f380
                mine = [i for i in range(COPY_DAYS) if turn[i % len(turn)] == sid]
=======
                mine = [i for i, chosen in enumerate(selected) if chosen == sid]
>>>>>>> origin/main
                part = mine.index(d - 1)
                k = dict(active_k).get(sid)
                if sid in week_letter_groups:
                    first_group, last_group = week_letter_groups[sid]
                    copy, note = _letter_groups_copy(
                        files[sid], first_group, last_group, part, len(mine)
                    )
                    if (
                        last_group == LETTER_WEEKS
                        and sid in delayed_letters
                        and part == len(mine) - 1
                    ):
                        p_copy, p_note, ed = _passage(files[sid], copy_counts.get(sid, 0))
                        copy = f"{copy}  {p_copy}"
                        note = f"{note}; passage: {p_note}"
                        editions.append(ed)
                else:
                    copy, note, ed = _passage(files[sid], (w - 1) * len(mine) + part)
                    editions.append(ed)
                minutes = ACTIVE_MINUTES
                copy_counts[sid] = copy_counts.get(sid, 0) + 1
            rv = review[(w + d) % len(review)] if review and active_k else None
            r_copy = r_note = ""
            if rv is not None:
                r_copy, r_note, ed = _passage(files[rv], w + d)
                editions.append(ed)
            days.append(
                Day(
                    day_date,
                    d,
                    files[sid] if sid else None,
                    copy,
                    note,
                    minutes,
                    files[rv] if rv else None,
                    r_copy,
                    r_note,
                    tuple(e for e in editions if e),
                )
            )
        for sid, (_, last_group) in week_letter_groups.items():
            letter_groups[sid] = last_group
        days.append(Day(wk_start + timedelta(days=6), 7, None, "", "checkpoint", 0, None, "", ""))
        week_readings = tuple(r for r in readings if r.first_week <= w <= r.last_week)
        next_intro = sched[w][0] if w < PLAN_WEEKS else ()
        checkpoint = _checkpoint(
            w, active_k, next_intro, [s for s, _ in active_k], week_readings, files, names, cap
        )
        weeks.append(
            Week(
                w,
                wk_start,
                introduced,
                active_k,
                tuple(review),
                tuple(held),
                tuple(days),
                week_readings,
                checkpoint,
            )
        )
    return Plan(
        start=start,
        track=trk.id,
        track_source=trk.source,
        stage=stage,
        cap=cap,
        weeks=tuple(weeks),
        baseline=baseline,
        no_data=no_data,
        after=tuple(left),
        files=files,
        readings=readings,
    )


def _checkpoint(
    w: int,
    active_k: tuple[tuple[str, int], ...],
    next_intro: tuple[str, ...],
    active_ids: list[str],
    week_readings: tuple[Reading, ...],
    files: dict[str, str],
    names: dict[str, str],
    cap: int,
) -> tuple[str, ...]:
    items: list[str] = []
    for sid, k in active_k:
        data = _alphabet(files[sid])
        if k <= LETTER_WEEKS:
            items.append(
                f"{names[sid]} (week {k} of {STABILIZE_WEEKS}): write this week's letters "
                "from memory, say each name, and check every form against the exemplar."
            )
        else:
            items.append(
                f"{names[sid]} stabilization: write all {len(data['letters'])} letters in order "
                "from memory, then one of this week's passages from its gloss. Move it to "
                "review only if every form is right; otherwise repeat this week."
            )
    staying = [s for s, k in active_k if k < STABILIZE_WEEKS]
    if next_intro:
        cmd = " ".join(staying + list(next_intro))
        items.append(
            f"Before week {w + 1}: run `hand-script check-interference {cmd} --cap {cap}` "
            f"and print the sheets for {', '.join(names[s] for s in next_intro)} "
            f"(`hand-script sheets {files[next_intro[0]]}`)."
        )
    for r in week_readings:
        if r.last_week == w:
            items.append(
                f"Reading: write one paragraph on {r.work.authors} ({r.work.year}) - {r.work.focus}"
            )
    if w in REPORT_WEEKS:
        items.append(
            "Run `hand-script report` and compare the minutes logged with the minutes planned."
        )
    if not active_ids and not items:
        items.append("Review week: copy one passage of each review script from memory.")
    return tuple(items)


def plan_to_dict(plan: Plan) -> dict:
    """The plan as plain JSON-ready data."""
    return {
        "start": plan.start.isoformat(),
        "track": plan.track,
        "stage": plan.stage,
        "cap": plan.cap,
        "baseline": list(plan.baseline),
        "no_data": list(plan.no_data),
        "after_week_12": list(plan.after),
        "files": plan.files,
        "readings": [
            {
                "id": r.work.id,
                "weeks": [r.first_week, r.last_week],
                "citation": r.citation(),
            }
            for r in plan.readings
        ],
        "weeks": [
            {
                "week": wk.number,
                "start": wk.start.isoformat(),
                "end": wk.end.isoformat(),
                "introduced": list(wk.introduced),
                "active": [{"script": s, "week_of_script": k} for s, k in wk.active],
                "review": list(wk.review),
                "held": list(wk.held),
                "readings": [r.work.id for r in wk.readings],
                "checkpoint": list(wk.checkpoint),
                "days": [
                    {
                        "date": d.date.isoformat(),
                        "day": d.number,
                        "script": d.script,
                        "copy": d.copy,
                        "note": d.note,
                        "minutes": d.minutes,
                        "review_script": d.review_script,
                        "review_copy": d.review_copy,
                        "review_note": d.review_note,
                        "editions": list(d.editions),
                    }
                    for d in wk.days
                ],
            }
            for wk in plan.weeks
        ],
    }


def format_plan(plan: Plan) -> str:
    """A plain-text summary: one line per week."""
    out = [
        f"12-week plan from {plan.start.isoformat()} - track {plan.track}, "
        f"readings {plan.stage}, cap {plan.cap}"
    ]
    for wk in plan.weeks:
        active = ", ".join(f"{s} {k}/{STABILIZE_WEEKS}" for s, k in wk.active) or "-"
        reading = "; ".join(f"{r.work.authors} {r.work.year}" for r in wk.readings)
        out.append(
            f"W{wk.number:>2} {wk.start.isoformat()}  active: {active}  "
            f"review: {', '.join(wk.review) or '-'}  reading: {reading}"
        )
    if plan.after:
        out.append(f"After week 12: {', '.join(plan.after)}")
    if plan.no_data:
        out.append(f"No data file yet (not scheduled): {', '.join(plan.no_data)}")
    return "\n".join(out) + "\n"


# --- iCalendar --------------------------------------------------------------


def _ical_escape(value: str) -> str:
    """Escape an RFC 5545 TEXT value."""
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace(";", "\\;").replace(",", "\\,")


def _ical_fold(line: str) -> list[str]:
    """Fold one content line at 75 UTF-8 octets without splitting a character."""
    folded: list[str] = []
    current = ""
    limit = 75
    for char in line:
        if current and len((current + char).encode("utf-8")) > limit:
            folded.append(current)
            current = " " + char
            limit = 75
        else:
            current += char
    folded.append(current)
    return folded


def _calendar_activity(day: Day) -> str:
    """Describe a lesson without reproducing source or passage text."""
    if day.number == 7:
        return "Complete the weekly checkpoint"
    if day.note.startswith("letters: "):
        return f"Practise the scheduled letters for {day.minutes} minutes"
    if day.script:
        return f"Practise the scheduled passage for {day.minutes} minutes"
    return "Review the scheduled material"


def render_calendar(plan: Plan, name: str = DEFAULT_CALENDAR_NAME) -> str:
    """Render the plan as a deterministic RFC 5545 all-day calendar.

    Each ``VEVENT`` includes ``DTSTAMP``, required by RFC 5545 §3.6.1. The value
    is the plan start date at 00:00:00 UTC, so the same plan always renders
    identical bytes. Alarms are omitted: reminders and practice timing stay
    with the learner.
    """
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//hand-script//Twelve-week study plan//EN",
        "CALSCALE:GREGORIAN",
        f"X-WR-CALNAME:{_ical_escape(name)}",
    ]
    identity = f"{plan.start.isoformat()}|{plan.track}|{plan.stage}|{plan.cap}"
    for week in plan.weeks:
        for day in week.days:
            checkpoint = day.number == 7
            script = day.script or "weekly checkpoint"
            activity = _calendar_activity(day)
            summary = f"Hand Script: {'checkpoint' if checkpoint else script}"
            hint = "hand-script report" if checkpoint else f"hand-script sheets {day.script}"
            description = (
                f"Script: {script}\nActivity: {activity}\n"
                f"Checkpoint: {'yes' if checkpoint else 'no'}\nCommand: {hint}"
            )
            if day.review_script:
                description += f"\nReview: {day.review_script}"
            uid = uuid5(NAMESPACE_URL, f"hand-script-plan|{identity}|{day.date.isoformat()}")
            lines.extend(
                [
                    "BEGIN:VEVENT",
                    f"UID:{uid}@hand-script",
                    f"DTSTAMP:{plan.start:%Y%m%d}T000000Z",
                    f"DTSTART;VALUE=DATE:{day.date:%Y%m%d}",
                    f"DTEND;VALUE=DATE:{day.date + timedelta(days=1):%Y%m%d}",
                    f"SUMMARY:{_ical_escape(summary)}",
                    f"DESCRIPTION:{_ical_escape(description)}",
                    "END:VEVENT",
                ]
            )
    lines.append("END:VCALENDAR")
    return "\r\n".join(part for line in lines for part in _ical_fold(line)) + "\r\n"


# --- HTML -------------------------------------------------------------------


def _span(text: str, file_id: str | None) -> str:
    if not file_id or not text:
        return escape(text)
    data = _alphabet(file_id)
    return (
        f'<span class="scr" dir="{data["direction"]}" '
        f'style="font-family:{escape(data["font"])}">{escape(text)}</span>'
    )


def _dates(wk: Week) -> str:
    return f"{wk.start.strftime('%d %b')} - {wk.end.strftime('%d %b %Y')}"


def _wall_chart(plan: Plan, names: dict[str, str]) -> str:
    rows = []
    for wk in plan.weeks:
        active = "<br>".join(
            f"{'<b>new</b> ' if s in wk.introduced else ''}{escape(names[s])} "
            f'<span class="k">{k}/{STABILIZE_WEEKS}</span>'
            for s, k in wk.active
        )
        review = ", ".join(escape(names[s]) for s in wk.review)
        reading = "<br>".join(
            f"{escape(r.work.authors)} {r.work.year}"
            + (
                f' <span class="k">wk {r.first_week}-{r.last_week}</span>'
                if r.last_week > r.first_week
                else ""
            )
            for r in wk.readings
        )
        rows.append(
            f"<tr><td><b>{wk.number}</b></td><td>{_dates(wk)}</td><td>{active or '-'}</td>"
            f"<td>{review or '-'}</td><td>{reading}</td><td>&#9744;</td></tr>"
        )
    notes = [
        f"Track <b>{escape(plan.track)}</b> ({escape(plan.track_source)}); readings: "
        f"<b>{escape(plan.stage)}</b>; at most {plan.cap} new scripts active at once. "
        f"A script is active {STABILIZE_WEEKS} weeks (letters in weeks 1-{LETTER_WEEKS}, "
        "passages and full recall in the last), then moves to review. A script starts only "
        "when <code>check-interference</code> passes with the scripts still active."
    ]
    if plan.baseline:
        notes.append(
            f"Baseline, already written: {', '.join(escape(names[s]) for s in plan.baseline)}."
        )
    if plan.after:
        notes.append(
            f"Next on the track after week 12: {', '.join(escape(names[s]) for s in plan.after)}."
        )
    if plan.no_data:
        notes.append(
            "On the track but with no alphabet data file yet, so not scheduled: "
            f"{', '.join(escape(names[s]) for s in plan.no_data)}."
        )
    return (
        '<section class="plan wall">'
        f"<h1>12-week plan - {plan.start.isoformat()} to "
        f"{plan.weeks[-1].end.isoformat()}</h1>"
        f'<div class="sub">{" ".join(notes)}</div>'
        '<table class="chart"><thead><tr><th>Wk</th><th>Dates</th><th>Active scripts</th>'
        "<th>Review</th><th>Reading</th><th>Done</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>"
        f'<div class="sub">Daily: {ACTIVE_MINUTES} min copying the active script of the day, '
        f"{REVIEW_MINUTES} min on a review line once a script is in review; day 7 is the "
        "checkpoint. Log each sitting with <code>hand-script log add ID --minutes N</code>."
        "</div></section>"
    )


def _week_page(wk: Week, names: dict[str, str]) -> str:
    resources = load_study_resources()
    head = ", ".join(f"{escape(names[s])} (week {k} of {STABILIZE_WEEKS})" for s, k in wk.active)
    parts = [
        f"<h1>Week {wk.number} - {_dates(wk)}</h1>",
        f'<div class="sub">Active: {head or "none"}'
        + (
            f" &middot; Review: {escape(', '.join(names[s] for s in wk.review))}"
            if wk.review
            else ""
        )
        + "</div>",
    ]
    if wk.held:
        parts.append(
            '<div class="sub">Held back this week: '
            + " ".join(escape(h) for h in wk.held)
            + "</div>"
        )
    rows = []
    for d in wk.days:
        label = f"{WEEKDAY[d.date.weekday()]} {d.date.strftime('%d %b')}"
        if d.number == 7:
            rows.append(
                f'<tr><td>{label}</td><td colspan="3"><b>Checkpoint</b> - see below</td>'
                "<td>&#9744;</td></tr>"
            )
            continue
        main = (
            f'{_span(d.copy, d.script)}<div class="note">{escape(d.note)}</div>'
            if d.script
            else "rest"
        )
        rev = (
            f'<div class="rev">{_span(d.review_copy, d.review_script)}</div>'
            f'<div class="note">{escape(_alphabet(d.review_script)["name"])}: '
            f"{escape(d.review_note)}</div>"
            if d.review_script
            else "-"
        )
        script = escape(_alphabet(d.script)["name"]) if d.script else "-"
        mins = d.minutes + (REVIEW_MINUTES if d.review_script else 0)
        rows.append(
            f"<tr><td>{label}</td><td>{script}</td><td>{main}</td><td>{rev}</td>"
            f"<td>{mins} min &#9744;</td></tr>"
        )
    parts.append(
        '<table class="days"><thead><tr><th>Day</th><th>Script</th><th>Copy</th>'
        "<th>Review line</th><th>Time</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>"
    )
    if wk.readings:
        parts.append("<h2>Reading</h2><ul>")
        for r in wk.readings:
            span = f" (weeks {r.first_week}-{r.last_week})" if r.last_week > r.first_week else ""
            parts.append(
                f"<li>{escape(r.citation())}{span}"
                f'<div class="note">{escape(r.work.focus)}</div></li>'
            )
        parts.append("</ul>")
    parts.append("<h2>Checkpoint (day 7)</h2><ul>")
    parts.extend(f"<li>&#9744; {escape(c)}</li>" for c in wk.checkpoint)
    parts.append("</ul>")
    editions = list(dict.fromkeys(e for d in wk.days for e in d.editions))
    if editions:
        parts.append(
            '<div class="sub cite"><b>Passage editions.</b> '
            + "; ".join(escape(e) for e in editions)
            + ".</div>"
        )
    cited = [s for s, _ in wk.active] or list(wk.review)
    if cited:
        parts.append('<div class="sub cite"><b>Exemplars.</b> ')
        for sid in cited:
            res = resources.for_script(sid)
            parts.append(
                f"{escape(names[sid])}: {escape(res.digital.citation())}; "
                f"{escape(res.paper.citation())}. "
            )
        parts.append("</div>")
    return f'<section class="plan week">{"".join(parts)}</section>'


CSS_EXTRA = (
    "<style>"
    ".plan{page-break-after:always}.plan:last-child{page-break-after:auto}"
    "h2{font-size:10.5pt;margin:2.5mm 0 1mm}.week h1{font-size:14pt}.week .sub{margin-bottom:2mm}"
    "table{border-collapse:collapse;width:100%;font-size:8.5pt}"
    "th,td{border:0.2mm solid #bbb;padding:0.9mm;vertical-align:top;text-align:left}"
    "th{background:#eee}.chart td{height:15mm}"
    ".k{color:#888;font-size:8pt}.note{font-size:7pt;color:#777;margin-top:0.6mm}"
    ".days td:nth-child(3),.days td:nth-child(4){width:38%}"
    ".scr{font-size:12pt;line-height:1.3}.rev .scr{font-size:10pt}"
    "ul{font-size:8.5pt;margin:0 0 0 5mm;padding:0}li{margin-bottom:0.8mm}"
    ".cite{margin:1.5mm 0 0;font-size:6.5pt}"
    "</style>"
)


def render_plan(plan: Plan) -> str:
    """The printable plan: a one-page wall chart, then one detail page per week."""
    names = {s.id: s.name for s in load_script_catalog().scripts}
    body = _wall_chart(plan, names) + "".join(_week_page(wk, names) for wk in plan.weeks)
    title = f"12-week plan {plan.start.isoformat()} ({plan.track})"
    page = sheets._page(title, body, "ltr", "serif")
    return page.replace("</head>", CSS_EXTRA + "</head>", 1)
