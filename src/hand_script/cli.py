"""Command-line interface (`hand-script`) for the script-learning workbench."""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import sys
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Any

from hand_script import (
    __version__,
    assess,
    blank_paper,
    cards,
    cheatsheet,
    completion,
    confusables,
    conventions,
    daily,
    doctor,
    family_history,
    fonts,
    glyphs,
    hands,
    joining,
    log,
    marks,
    packet,
    paper,
    plan,
    reading,
    report,
    review,
    scripts,
    sequencing,
    sheets,
    site,
    site_fonts,
    site_verify,
    stills,
    today,
    translate,
    transliterate,
    typology_atlas,
    vocabulary,
    workbook,
)
from hand_script import compare as compare_mod
from hand_script.atlas import render_atlas
from hand_script.concepts import (
    concept_view,
    format_concept_view,
    render_concept_sheet,
    render_script_roots_sheet,
)
from hand_script.curriculum import load_language_map, load_linguistics_canon
from hand_script.etymology import load_lexical_network
from hand_script.founding import (
    audit as founding_audit,
)
from hand_script.founding import (
    format_audit,
    format_founding_text,
    load_founding_texts,
)
from hand_script.lookalikes import load_lookalikes, render_do_not_confuse_sheet
from hand_script.manifest import load_manifest, verify_preserved_copies
from hand_script.notebook import (
    load_practice_log,
    plan_session,
    summarize_practice_log,
)
from hand_script.practice import render_glyph_sheet, render_practice_sheet
from hand_script.renderings import audit_rendering, load_renderings
from hand_script.scripts import check_interference, load_script_catalog
from hand_script.study_resources import check_resources, load_study_resources, local_sheets
from hand_script.unicode_inspect import inspect_text


def _write_output(content: str, output_path: Path | None, *, newline: str | None = None) -> None:
    if output_path is None:
        if newline == "":
            # Bypass text-mode translation and the locale encoding so calendar
            # output stays RFC 5545 UTF-8 with CRLF, including on Windows stdout.
            buffer = getattr(sys.stdout, "buffer", None)
            if buffer is not None:
                buffer.write(content.encode("utf-8"))
                if not content.endswith("\n"):
                    buffer.write(b"\n")
                buffer.flush()
                return
        sys.stdout.write(content)
        if not content.endswith("\n"):
            sys.stdout.write("\n")
    else:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(content, encoding="utf-8", newline=newline)


JSON_SCHEMA = 1


def _json_text(data: dict) -> str:
    """One UTF-8 JSON document: sorted keys, a `schema` integer, no wall-clock additions."""
    return json.dumps(
        {**data, "schema": JSON_SCHEMA}, indent=2, sort_keys=True, ensure_ascii=False, default=str
    )


def _sheet(html: str, args: argparse.Namespace) -> str:
    """A rendered page set for the paper chosen with --paper (A4 by default)."""
    return paper.apply(html, getattr(args, "paper", paper.DEFAULT))


def _add_paper(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--paper",
        choices=list(paper.PAPERS),
        default=paper.DEFAULT,
        help="paper size: a4 (default) or letter",
    )


def cmd_sheets(args: argparse.Namespace) -> int:
    """Write a letter sheet, a line-copy sheet and (if any) a forms sheet per script."""
    ids = scripts.available() if args.script == "all" else [args.script]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for sid in ids:
        data = scripts.load(sid)
        for kind, fn in sheets.sheet_kinds(data):
            path = out / f"{sid}-{kind}.html"
            path.write_text(_sheet(fn(data), args), encoding="utf-8")
            print(path)
    return 0


def cmd_rubric(args: argparse.Namespace) -> int:
    """Write the self-assessment rubric for one script, or for every script."""
    ids = scripts.available() if args.script == "all" else [args.script]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for sid in ids:
        path = out / f"{sid}-rubric.html"
        path.write_text(_sheet(assess.rubric_sheet(scripts.load(sid)), args), encoding="utf-8")
        print(path)
    return 0


def cmd_workbook(args: argparse.Namespace) -> int:
    """Write the print-ready workbook for one script, or for every script with --all."""
    if args.all == bool(args.script):
        raise ValueError("give one SCRIPT or --all")
    ids = workbook.available() if args.all else [args.script]
    papers = list(workbook.PAPERS) if args.paper == "both" else [args.paper]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for sid in ids:
        data = scripts.load(sid)
        for paper_id in papers:
            path = out / workbook.filename(sid, paper_id)
            path.write_text(workbook.workbook(data, paper_id), encoding="utf-8")
            print(path)
    return 0


def cmd_site(args: argparse.Namespace) -> int:
    """Write the static offline site: every sheet plus a searchable index.html."""
    start = date.fromisoformat(args.date) if args.date else date.today()
    for target in (args.out, args.zip):
        if target:
            _require_writable(Path(target))
    try:
        written = site.build_site(
            Path(args.out), start, args.paper, bundle_fonts=args.fonts, font_dir=args.font_dir
        )
        if args.zip:
            site.write_zip(Path(args.zip), Path(args.out), written, overwrite=args.overwrite)
    except (fonts.FontsError, site.SiteArchiveError) as e:
        print(f"site: {e}", file=sys.stderr)
        return 1
    bundled = [p for p in written if p.parent == Path(args.out) / site_fonts.FONTS_SUBDIR]
    print(f"{len(written) - 2 - len(bundled)} pages")
    if bundled:
        print(f"{len(bundled) - 1} fonts and {site_fonts.LICENSE_FILE} in {bundled[0].parent}")
    print(written[-1])
    if args.zip:
        print(args.zip)
    return 0


def cmd_verify_site(args: argparse.Namespace) -> int:
    """Check a built or unzipped site folder against its site-manifest.json."""
    if bool(args.dir) == bool(args.url):
        raise ValueError("verify-site takes either a folder or --url BASE, not both or neither")
    if args.url:
        report = site_verify.verify_published(args.url, font_dir=args.font_dir)
    else:
        report = site_verify.verify(Path(args.dir))
    if args.json:
        _write_output(json.dumps(report.as_dict(), indent=2, ensure_ascii=False), None)
    else:
        for problem in report.problems:
            print(problem, file=sys.stderr)
        print(report.summary())
    return 0 if report.ok else 1


def cmd_stills(args: argparse.Namespace) -> int:
    """Render one 1080 x 1350 PNG practice-sheet still per complete script, with a manifest."""
    manifest = stills.render(Path(args.out), args.script or None, args.font_dir)
    print(f"wrote {len(manifest['images'])} stills and {stills.MANIFEST} to {args.out}")
    return 0


def cmd_hands(args: argparse.Namespace) -> int:
    """List the Latin hands, or show one with the ductus of every letter."""
    doc = hands.load_hands()
    chosen = [hands.get_hand(args.hand, doc)] if args.hand else doc["hands"]
    if args.json:
        _write_output(json.dumps(chosen, indent=2, ensure_ascii=False), None)
    else:
        text = "\n\n".join(hands.format_hand(h, ductus=bool(args.hand)) for h in chosen)
        _write_output(text, None)
    return 0


def cmd_hand_sheet(args: argparse.Namespace) -> int:
    """Write the ruled exemplar sheet for one hand, or for every hand."""
    doc = hands.load_hands()
    ids = [h["id"] for h in doc["hands"]] if args.hand == "all" else [args.hand]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for hid in ids:
        path = out / f"hand-{hid}.html"
        sheet = hands.hand_sheet(hands.get_hand(hid, doc), rows=args.rows, paper_size=args.paper)
        path.write_text(_sheet(sheet, args), encoding="utf-8")
        print(path)
    return 0


def _log_path(args: argparse.Namespace) -> Path:
    return Path(args.file or os.environ.get("HAND_SCRIPT_LOG") or log.DEFAULT_PATH)


def cmd_log_add(args: argparse.Namespace) -> int:
    """Record one practice sitting in the log file chosen by `_log_path`."""
    day = date.fromisoformat(args.date) if args.date else date.today()
    known = set(load_script_catalog().by_id()) | set(scripts.available())
    _known_check("script", args.script.strip().lower(), known)
    scores = assess.parse_scores(args.score)
    assess.check_scores(args.script, scores)
    entry = log.make_entry(
        day,
        args.script,
        args.minutes,
        args.characters,
        args.lines,
        args.focus,
        args.note,
        args.confused or (),
        scores=scores or None,
    )
    log.append(_log_path(args), entry)
    scored = f" (scores: {assess.format_scores(entry['scores'])})" if "scores" in entry else ""
    print(f"logged {entry['script']} {entry['minutes']} min on {entry['date']}{scored}")
    return 0


def cmd_log_summary(args: argparse.Namespace) -> int:
    """Print totals, per-script breakdown and streaks for the practice log."""
    entries = log.read(_log_path(args))
    as_of = date.fromisoformat(args.date) if args.date else date.today()
    summary = log.summarize(entries, as_of)
    if args.json:
        print(_json_text({**summary, "as_of": as_of.isoformat()}))
    else:
        print(log.format_summary(summary))
    return 0


def _same_file(left: Path, right: Path) -> bool:
    """True when both paths name the same file, including symlink and hard-link aliases."""
    try:
        if left.exists() and right.exists() and os.path.samestat(left.stat(), right.stat()):
            return True
    except OSError:
        pass
    return left.resolve() == right.resolve()


def cmd_log_export(args: argparse.Namespace) -> int:
    """Export the selected JSONL practice log as deterministic CSV."""
    source = _log_path(args)
    try:
        content = log.export_csv(source)
    except OSError as e:
        where = e.filename if e.filename is not None else source
        return _fail(f"cannot read {where}: {e.strerror or e}", args)
    if args.output is not None and _same_file(source, args.output):
        return _fail(
            f"export output {args.output} is the same file as the source log {source}", args
        )
    try:
        if args.output is None:
            _write_stdout_verbatim(content)
            return 0
        args.output.parent.mkdir(parents=True, exist_ok=True)
        # newline="" keeps line breaks inside quoted note cells exactly as they are;
        # the default text mode would turn each "\n" into "\r\n" on Windows.
        with args.output.open("w", encoding="utf-8", newline="") as f:
            f.write(content)
    except OSError as e:
        where = "stdout" if args.output is None else str(args.output)
        return _fail(f"cannot write {where}: {e.strerror or e}", args)
    return 0


def _write_stdout_verbatim(content: str) -> None:
    """Write `content` to stdout with no newline translation.

    Text-mode stdout turns each "\\n" into "\\r\\n" on Windows, which would add
    carriage returns to line breaks inside quoted CSV cells.  Writing the UTF-8
    bytes to the underlying buffer keeps the export byte-for-byte as built.
    """
    buffer = getattr(sys.stdout, "buffer", None)
    if buffer is None:
        sys.stdout.write(content)
        return
    sys.stdout.flush()
    buffer.write(content.encode("utf-8"))
    buffer.flush()


def cmd_log_import(args: argparse.Namespace) -> int:
    """Import CSV to the explicitly named JSONL destination."""
    try:
        count = log.import_csv(args.csv, args.output, overwrite=args.overwrite)
    except FileExistsError:
        raise
    except OSError as e:
        where = e.filename if e.filename is not None else args.output
        return _fail(f"{where}: {e.strerror or e}", args)
    print(f"imported {count} entries to {args.output}")
    return 0


def cmd_log_merge(args: argparse.Namespace) -> int:
    """Join two practice logs into a new, date-ordered one."""
    try:
        result = log.merge(args.first, args.second, args.output, overwrite=args.overwrite)
    except FileExistsError:
        raise
    except OSError as e:
        where = e.filename if e.filename is not None else args.output
        return _fail(f"{where}: {e.strerror or e}", args)
    print(
        f"merged {result.total} records to {args.output}: "
        f"{result.from_first} from {args.first}, {result.from_second} from {args.second}, "
        f"{result.duplicates} duplicates dropped"
    )
    return 0


def cmd_log_undo(args: argparse.Namespace) -> int:
    """Remove the last sitting from the log, after a timestamped `.bak` of the old file."""
    path = _log_path(args)
    known = set(load_script_catalog().by_id()) | set(scripts.available())
    try:
        result = log.undo(path, known, dry_run=args.dry_run)
    except FileNotFoundError:
        _fail(f"{path} has no entries to undo (no such file)", args)
        return 1
    except LookupError as e:
        _fail(f"{e}", args)
        return 1
    except ValueError as e:
        _fail(f"{e}; run `hand-script log check` and fix it first", args)
        return 1
    except OSError as e:
        return _fail(f"{e.filename or path}: {e.strerror or e}", args)
    if args.json:
        print(
            _json_text(
                {
                    "file": str(path),
                    "removed": result.entry,
                    "backup": str(result.backup),
                    "dry_run": args.dry_run,
                    "remaining": result.remaining,
                }
            )
        )
        return 0
    removed = result.entry
    verb = "would remove" if args.dry_run else "removed"
    print(f"{verb} {removed['script']} {removed['minutes']} min on {removed['date']} from {path}")
    print(f"{result.remaining} entries remain")
    if args.dry_run:
        print(f"dry run: nothing written (backup would be {result.backup})")
    else:
        print(f"backup: {result.backup}")
    return 0


def cmd_log_check(args: argparse.Namespace) -> int:
    """Report every malformed line, unknown script, impossible or out-of-order date; read-only."""
    path = _log_path(args)
    known = set(load_script_catalog().by_id()) | set(scripts.available())
    try:
        problems = log.check(path, known)
    except OSError as e:
        return _fail(f"cannot read {e.filename or path}: {e.strerror or e}", args)
    if args.json:
        print(
            _json_text(
                {"file": str(path), "ok": not problems, "problems": [p.to_dict() for p in problems]}
            )
        )
    elif problems:
        for problem in problems:
            print(f"{path}:{problem.line}: {problem.reason}")
        print(f"{len(problems)} problem(s) in {path}")
    else:
        print(f"{path}: no problems")
    return 1 if problems else 0


def _streak_log_path(args: argparse.Namespace) -> Path:
    return Path(args.log or args.file or os.environ.get("HAND_SCRIPT_LOG") or log.DEFAULT_PATH)


def cmd_log_streak(args: argparse.Namespace) -> int:
    """Print the current and longest streak, days practised in the last 7 and 28,
    and the gap since the last entry, with the same date rules as `log summary`."""
    as_of = date.fromisoformat(args.date) if args.date else date.today()
    path = _streak_log_path(args)
    try:
        entries = log.read(path)
    except OSError as e:
        where = e.filename if e.filename is not None else path
        return _fail(f"cannot read {where}: {e.strerror or e}", args)
    except ValueError as e:
        return _fail(f"{e}", args)
    figures = log.streak_report(entries, as_of)
    if args.json:
        print(_json_text({**figures, "as_of": as_of.isoformat(), "log": str(path)}))
    else:
        print(log.format_streak(figures, as_of))
    return 0


def cmd_packet(args: argparse.Namespace) -> int:
    """Write one weekly packet HTML file per script into `args.out`."""
    ids = scripts.available() if args.script == "all" else [args.script]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    entries = log.read(_log_path(args))
    today = date.fromisoformat(args.date) if args.date else date.today()
    for sid in ids:
        path = out / f"{sid}-week-{packet.monday_of(today).isoformat()}.html"
        sheet = packet.packet(scripts.load(sid), entries, today)
        path.write_text(_sheet(sheet, args), encoding="utf-8")
        print(path)
    return 0


def cmd_plan(args: argparse.Namespace) -> int:
    """Write the 12-week study plan starting at `args.start` (or print it as JSON)."""
    start = date.fromisoformat(args.start) if args.start else date.today()
    built = plan.build_plan(start, track=args.track, stage=args.stage, cap=args.cap)
    if args.json:
        print(_json_text(plan.plan_to_dict(built)))
        return 0
    calendar = args.format == "ical" or (
        args.format == "auto" and args.output is not None and args.output.suffix.lower() == ".ics"
    )
    content = (
        plan.render_calendar(built, args.calendar_name)
        if calendar
        else _sheet(plan.render_plan(built), args)
    )
    _write_output(content, args.output, newline="" if calendar else None)
    if args.output is not None:
        sys.stdout.write(plan.format_plan(built))
        print(args.output)
    return 0


def cmd_daily(args: argparse.Namespace) -> int:
    """Write `args.days` daily copy-and-translate pages starting at `args.date`."""
    start = date.fromisoformat(args.date) if args.date else date.today()
    _write_output(_sheet(daily.daily(start, args.days), args), args.output)
    if args.output is not None:
        print(args.output)
    return 0


def cmd_review(args: argparse.Namespace) -> int:
    """Write the mixed-script review pages for `args.days` days, answer key at the back."""
    start = date.fromisoformat(args.date) if args.date else date.today()
    try:
        if args.json:
            built = review.build(start, args.days, args.seed)
            print(_json_text({"days": [asdict(d) for d in built], "seed": args.seed}))
            return 0
        html = review.review(start, args.days, args.seed)
    except ValueError as e:
        return _fail(f"{e}", args)
    _write_output(_sheet(html, args), args.output)
    if args.output is not None:
        print(args.output)
    return 0


def cmd_translate(args: argparse.Namespace) -> int:
    """Write the three-stage gloss-it-yourself sheet for one script's glossed passages."""
    html = translate.translate_sheet(scripts.load(args.script), args.passage)
    _write_output(_sheet(html, args), args.output)
    if args.output is not None:
        print(args.output)
    return 0


def cmd_transliterate(args: argparse.Namespace) -> int:
    """Write graded transliteration drills (both ways) for one script, or for every one."""
    if args.script == "all":
        out = Path(args.out)
        for sid in transliterate.scripts_with_word_lists():
            path = out / f"{sid}-transliteration.html"
            _write_output(_sheet(transliterate.sheet(sid, args.grade), args), path)
            print(path)
        return 0
    if args.script not in transliterate.STANDARDS:
        known = ", ".join(sorted(transliterate.STANDARDS))
        return _fail(f"no standard for '{args.script}' (known: {known}, or 'all')", args)
    try:
        html = transliterate.sheet(args.script, args.grade)
    except ValueError as e:
        return _fail(f"{e}", args)
    _write_output(_sheet(html, args), args.output)
    if args.output is not None:
        print(args.output)
    return 0


def cmd_vocab(args: argparse.Namespace) -> int:
    """Write a script's vocabulary word list, its fold-over self-test, or print it as JSON."""
    data = scripts.load(args.script)
    if args.json:
        print(json.dumps(vocabulary.to_dict(data), ensure_ascii=False, indent=2))
        return 0
    fn = vocabulary.self_test_sheet if args.test else vocabulary.word_list_sheet
    _write_output(_sheet(fn(data), args), args.output)
    if args.output is not None:
        print(args.output)
    return 0


def cmd_reading(args: argparse.Namespace) -> int:
    """Write a script's reading-passage sheet (or every script's), print it as JSON, or
    check the passages against the word lists."""
    if args.check:
        found = reading.audit()
        for line in found:
            print(line)
        if not found:
            n = sum(len(reading.entries(s)) for s in reading.scripts_with_word_lists())
            print(f"reading passages: {n} passages, every word in its word list or flagged new")
        return 1 if found else 0
    if args.script is None:
        return _fail("give a script id or 'all' (or --check)", args)
    ids = reading.scripts_with_word_lists() if args.script == "all" else [args.script]
    for sid in ids:
        if not reading.entries(sid):
            known = ", ".join(reading.scripts_with_word_lists())
            return _fail(f"no reading passages for '{sid}' (known: {known}, or 'all')", args)
    if args.json:
        payload = [reading.to_dict(sid) for sid in ids]
        print(
            json.dumps(
                payload if args.script == "all" else payload[0], ensure_ascii=False, indent=2
            )
        )
        return 0
    if args.script == "all":
        out = Path(args.out)
        for sid in ids:
            path = out / f"{sid}-reading.html"
            _write_output(_sheet(reading.sheet(sid), args), path)
            print(path)
        return 0
    _write_output(_sheet(reading.sheet(args.script), args), args.output)
    if args.output is not None:
        print(args.output)
    return 0


def cmd_confusables(args: argparse.Namespace) -> int:
    """List a script's confusable letters, or write one of its three drill sheets."""
    data = scripts.load(args.script)
    if args.json:
        print(json.dumps(confusables.to_dict(data), ensure_ascii=False, indent=2))
        return 0
    if args.sheet is None:
        print(confusables.format_sets(data))
        return 0
    if args.sheet == "tell-apart":
        html = confusables.tell_apart_sheet(data)
    elif args.sheet == "minimal-pairs":
        html = confusables.minimal_pairs_sheet(data)
    else:
        log_path = _log_path(args)
        today = date.fromisoformat(args.date) if args.date else date.today()
        html = confusables.review_sheet(data, log.read(log_path), today, args.sets)
        if args.output is not None:
            report.write_report(_sheet(html, args), args.output, log_path)
            print(args.output)
            return 0
    _write_output(_sheet(html, args), args.output)
    if args.output is not None:
        print(args.output)
    return 0


def cmd_family_history(args: argparse.Namespace) -> int:
    """Write the sourced history page of one script family, or of every family."""
    pages = family_history.render_all()
    if args.family == "all":
        out = Path(args.out)
        for name, html in pages.items():
            _write_output(_sheet(html, args), out / name)
            print(out / name)
        return 0
    name = f"family-{args.family}.html"
    if name not in pages:
        known = ", ".join(f.id for f in family_history.families())
        return _fail(f"unknown family {args.family!r} ({known})", args)
    _write_output(_sheet(pages[name], args), args.output)
    if args.output is not None:
        print(args.output)
    return 0


def cmd_typology_atlas(args: argparse.Namespace) -> int:
    """Write the typology atlas: the comparison matrix, then a page per script.

    With `-o`, the family history pages it links to are written beside it, so every
    link resolves.
    """
    _write_output(_sheet(typology_atlas.render(), args), args.output)
    if args.output is not None:
        print(args.output)
        for name, html in family_history.render_all().items():
            _write_output(_sheet(html, args), args.output.parent / name)
    return 0


def cmd_concept(args: argparse.Namespace) -> int:
    """List the concept groups, or show one concept across every script it is written in."""
    net = load_lexical_network()
    if args.concept is None:
        rows: list[dict[str, Any]] = []
        for cl in net.clusters:
            view = concept_view(cl.id, network=net)
            rows.append(
                {
                    "id": cl.id,
                    "title": cl.title,
                    "forms": len(view.forms),
                    "scripts": list(view.scripts),
                    "languages": len(view.languages()),
                }
            )
        if args.json:
            _write_output(json.dumps(rows, indent=2, ensure_ascii=False), None)
        else:
            lines: list[str] = [f"{len(rows)} concept groups"]
            lines += [
                f"{r['id']:20s} {r['forms']:3d} forms  {len(r['scripts']):2d} scripts  {r['title']}"
                for r in rows
            ]
            _write_output("\n".join(lines), None)
        return 0
    view = concept_view(args.concept, network=net)
    if args.json:
        _write_output(json.dumps(asdict(view), indent=2, ensure_ascii=False), None)
    else:
        _write_output(format_concept_view(view, net), None)
    return 0


def cmd_concept_sheet(args: argparse.Namespace) -> int:
    """Write one concept across its scripts, or with --script one script's roots and words."""
    if (args.concept is None) == (args.script is None):
        return _fail("give one concept ID or --script ID, not both", args)
    if args.script is None:
        doc = render_concept_sheet(args.concept)
    else:
        doc = render_script_roots_sheet(args.script)
    _write_output(_sheet(doc, args), args.output)
    return 0


def _no_founding_language(reg: Any, language: str) -> str:
    known = ", ".join(sorted({t.language for t in reg.texts}))
    return f"no founding text for language '{language}' (known: {known})"


def cmd_founding_texts(args: argparse.Namespace) -> int:
    """Show the founding text, edition and glossed opening passage per language pathway."""
    reg = load_founding_texts()
    texts = reg.needing_verification() if args.unverified else reg.texts
    if args.language:
        if not reg.for_language(args.language):
            raise KeyError(_no_founding_language(reg, args.language))
        texts = tuple(t for t in texts if t.language == args.language)
    if args.json:
        _write_output(json.dumps([asdict(t) for t in texts], indent=2, ensure_ascii=False), None)
    else:
        _write_output("\n\n".join(format_founding_text(t) for t in texts), None)
    return 0


def cmd_founding(args: argparse.Namespace) -> int:
    """Inspect founding texts, or audit their edition and verification status.

    With `--audit`, report every pathway and exit 1 when any pathway has no founding
    text; `--strict` also exits 1 while any entry still needs verification.
    """
    reg = load_founding_texts()
    if args.audit:
        if args.language and args.language not in {
            lang.id for lang in load_language_map().languages
        }:
            raise KeyError(f"unknown language '{args.language}'")
        report = founding_audit(reg, language=args.language)
        if args.json:
            _write_output(json.dumps(report, indent=2, ensure_ascii=False), None)
        else:
            _write_output(format_audit(report), None)
        failed = bool(report["coverage_gaps"]) or (
            args.strict and report["summary"]["needs_verification"] > 0
        )
        return 1 if failed else 0
    if args.language and not reg.for_language(args.language):
        raise KeyError(_no_founding_language(reg, args.language))
    texts = tuple(t for t in reg.texts if not args.language or t.language == args.language)
    if args.json:
        _write_output(json.dumps([asdict(t) for t in texts], indent=2, ensure_ascii=False), None)
    else:
        _write_output("\n\n".join(format_founding_text(t) for t in texts), None)
    return 0


def cmd_resources(args: argparse.Namespace) -> int:
    """Show digital exemplar, paper source and local printable sheets per script.

    With `--check`, verify every pairing and sheet and exit 1 on any problem.
    """
    reg = load_study_resources()
    sheets_dir = Path(args.sheets_dir) if args.sheets_dir else None
    if args.check:
        problems = check_resources(reg, sheets_dir)
        if args.json:
            report = {"ok": not problems, "problems": list(problems)}
            _write_output(json.dumps(report, indent=2, ensure_ascii=False), None)
        elif problems:
            _write_output("\n".join(problems), None)
        else:
            _write_output(f"ok: {len(reg.resources)} scripts paired, every sheet present", None)
        return 1 if problems else 0
    entries = [reg.for_script(args.script)] if args.script else list(reg.resources)
    sheets = {e.script: local_sheets(e.script, reg, sheets_dir) for e in entries}
    if args.json:
        payload = [{**asdict(e), "sheets": [asdict(x) for x in sheets[e.script]]} for e in entries]
        _write_output(json.dumps(payload, indent=2, ensure_ascii=False), None)
    else:
        lines = []
        for e in entries:
            lines.append(f"[{e.script}]")
            lines.append(f"  digital: {e.digital.citation()}")
            lines.append(f"  paper:   {e.paper.citation()}")
            for x in sheets[e.script]:
                if x.generated:
                    note = "  (generate: hand-script workbook)"
                else:
                    note = "" if x.exists else "  (MISSING)"
                lines.append(f"  sheet:   {x.kind:<16} {x.path}{note}")
        _write_output("\n".join(lines), None)
    return 0


def cmd_conventions(args: argparse.Namespace) -> int:
    """Show numerals, punctuation and dates for one alphabet data file, or for all."""
    if args.script:
        entry = conventions.for_script(args.script)
        if entry is None:
            raise KeyError(
                f"no numerals/punctuation/dates entry for '{args.script}' "
                f"(alphabet data files: {', '.join(scripts.available())})"
            )
        entries = [entry]
    else:
        entries = conventions.load()["systems"]
    if args.json:
        _write_output(json.dumps(entries, indent=2, ensure_ascii=False), None)
    else:
        _write_output("\n".join(conventions.format_entry(e) for e in entries), None)
    return 0


def cmd_joining(args: argparse.Namespace) -> int:
    """Show how letters join in one joined script, or in all of them; --audit checks the data."""
    if args.audit:
        problems = joining.audit()
        for p in problems:
            print(p)
        print(f"{len(problems)} problem(s)" if problems else "joining data: ok")
        return 1 if problems else 0
    if args.script:
        entry = joining.for_script(args.script)
        if entry is None:
            raise KeyError(
                f"no joining data for '{args.script}' "
                f"(joined scripts: {', '.join(joining.covered())})"
            )
        entries = [entry]
    else:
        entries = joining.load()["scripts"]
    if args.json:
        _write_output(json.dumps(entries, indent=2, ensure_ascii=False), None)
    else:
        _write_output("\n".join(joining.format_entry(e) for e in entries), None)
    return 0


def cmd_fonts(args: argparse.Namespace) -> int:
    """List the registered faces; fetch them; or rebuild their coverage from the files."""
    if args.fetch:
        for line in fonts.fetch(args.font_dir):
            print(line)
    if args.coverage:
        record = fonts.coverage_record(args.font_dir)
        if args.write:
            fonts.REGISTRY_PATH.write_text(fonts.dump(record), encoding="utf-8")
            print(fonts.REGISTRY_PATH)
        elif record != fonts.load():
            print("the recorded coverage differs from the font files: rerun with --write")
            return 1
        else:
            print(f"coverage of all {len(record['faces'])} faces matches the font files")
        return 0
    if args.fetch:
        return 0
    faces = fonts.load()["faces"]
    if args.json:
        _write_output(json.dumps(faces, indent=2, ensure_ascii=False), None)
        return 0
    for f in faces:
        n = sum(b - a + 1 for a, b in fonts.parse_ranges(f["covers"]))
        print(f"{f['family']} {f['version']} ({f['license']}): {f['file']}, {n:,} code points")
    return 0


def cmd_glyphs(args: argparse.Namespace) -> int:
    """Check that every glyph on every page is drawn by a registered face of its stack."""
    results = glyphs.check_all()
    if args.json:
        out = {
            r.paper: {
                "pages": r.pages,
                "problems": [asdict(p) for p in r.problems],
            }
            for r in results
        }
        _write_output(json.dumps(out, indent=2, ensure_ascii=False), None)
    else:
        for line in glyphs.summary(results):
            print(line)
    if args.write:
        path = Path(args.write)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(glyphs.render_markdown(results), encoding="utf-8")
        print(path)
    return 1 if any(r.problems for r in results) else 0


def cmd_marks(args: argparse.Namespace) -> int:
    """Marks above and below: list a script's combinations, or fetch and run the font check."""
    if args.fetch_fonts:
        for line in marks.fetch_fonts(args.font_dir):
            print(line)
        if not args.check_fonts:
            return 0
    if args.check_fonts:
        record = marks.check_fonts(args.font_dir)
        bad = 0
        for sid, rec in record["scripts"].items():
            methods = ", ".join(f"{n} {k}" for k, n in rec["methods"].items())
            print(
                f"{sid}: {rec['combinations']} combinations in {rec['font']} at "
                f"{rec['size_pt']:g} pt ({methods})"
            )
            for p in rec["problems"]:
                print(f"  cannot draw {p['text']} ({p['base']} + {p['mark']}): {p['problem']}")
            bad += len(rec["problems"])
        print(f"{bad} combination(s) the fonts cannot draw" if bad else "every combination drawn")
        if args.write:
            marks.RENDERING_PATH.write_text(marks.dump_rendering(record), encoding="utf-8")
            print(marks.RENDERING_PATH)
        elif record != marks.rendering():
            print("the committed record differs: rerun with --write to update it")
            return 1
        return 0
    if args.script and args.script != "all":
        if marks.for_script(args.script) is None:
            raise KeyError(
                f"no combining marks for '{args.script}' "
                f"(scripts with marks: {', '.join(marks.covered())})"
            )
        ids = [args.script]
    else:
        ids = marks.covered()
    if args.json:
        out = {sid: [asdict(c) for c in marks.combinations(scripts.load(sid))] for sid in ids}
        _write_output(json.dumps(out, indent=2, ensure_ascii=False), None)
    else:
        _write_output("\n".join(marks.format_entry(scripts.load(sid)) for sid in ids), None)
    return 0


def cmd_lookalikes(args: argparse.Namespace) -> int:
    """List cross-script look-alike letters among the given scripts (all if none)."""
    cat = load_script_catalog()
    ids = args.script_ids or [s.id for s in cat.scripts]
    for sid in ids:
        cat.get_script(sid)
    reg = load_lookalikes(script_catalog=cat)
    pairs = reg.for_scripts(ids, min_risk=args.risk)
    if args.json:
        _write_output(json.dumps([asdict(p) for p in pairs], indent=2, ensure_ascii=False), None)
    else:
        lines = [f"{len(pairs)} look-alike pairs (risk >= {args.risk})"]
        lines += [
            f"  {p.a.glyph} {p.a.script} {p.a.value}  vs  {p.b.glyph} {p.b.script} "
            f"{p.b.value}  [{p.risk}] {p.note}"
            for p in pairs
        ]
        _write_output("\n".join(lines), None)
    return 0


def cmd_do_not_confuse(args: argparse.Namespace) -> int:
    """Write the printable "do not confuse" sheet for the given scripts (all if none)."""
    _write_output(_sheet(render_do_not_confuse_sheet(args.script_ids or None), args), args.output)
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    """Compare two or more scripts side by side: text, `--json`, or a printable `--out` sheet."""
    cmp = compare_mod.build_comparison(args.script_ids)
    if args.out is not None:
        _write_output(_sheet(compare_mod.render_compare_sheet(cmp), args), args.out)
    if args.json:
        _write_output(compare_mod.to_json(cmp), None)
    elif args.out is None:
        _write_output(compare_mod.format_text(cmp), None)
    return 0


def cmd_paper(args: argparse.Namespace) -> int:
    """Write one page of blank ruled paper in a script's ruling geometry."""
    try:
        page = blank_paper.render_paper(args.script, lines=args.lines, paper_id=args.paper)
    except (KeyError, ValueError) as exc:
        return _fail(f"{exc.args[0] if isinstance(exc, KeyError) else exc}", args)
    spec = blank_paper.resolve(args.script)
    out = args.output or Path(f"paper-{spec.id}-{args.paper}.html")
    _write_output(_sheet(page, args), out)
    print(out)
    return 0


def cmd_cheatsheet(args: argparse.Namespace) -> int:
    """Write the one-page cheat sheet for one script."""
    try:
        page = cheatsheet.render_cheatsheet(args.script)
    except KeyError as exc:
        return _fail(f"{exc.args[0]}", args)
    out = args.output or Path(f"cheatsheet-{args.script}-{args.paper}.html")
    _write_output(_sheet(page, args), out)
    print(out)
    return 0


def cmd_cards(args: argparse.Namespace) -> int:
    """Write printable letter flashcards (fronts and backs alternating) for one script."""
    try:
        page = cards.render_cards(args.script)
    except KeyError as exc:
        return _fail(f"{exc.args[0]}", args)
    out = args.output or Path(f"cards-{args.script}-{args.paper}.html")
    _write_output(_sheet(page, args), out)
    print(out)
    return 0


def cmd_next(args: argparse.Namespace) -> int:
    """Print what to start, review and drill today; optionally write it as one page."""
    log_path = _log_path(args)
    as_of = date.fromisoformat(args.date) if args.date else date.today()
    step = sequencing.next_step(log.read(log_path), as_of, track=args.track, cap=args.cap)
    if args.output is not None:
        report.write_report(_sheet(sequencing.render_next(step), args), args.output, log_path)
    if args.json:
        print(_json_text(json.loads(json.dumps(asdict(step), default=str))))
    else:
        print(sequencing.format_next(step))
    if args.output is not None:
        print(args.output)
    return 0


def cmd_today(args: argparse.Namespace) -> int:
    """Write today's practice page and answer key from the plan, the review queue and the log."""
    log_path = _log_path(args)
    day = date.fromisoformat(args.date) if args.date else date.today()
    start = date.fromisoformat(args.start) if args.start else None
    t = today.build_today(
        log.read(log_path), day, start=start, track=args.track, stage=args.stage, cap=args.cap
    )
    out = args.output or Path("reports") / f"today-{day.isoformat()}.html"
    report.write_report(_sheet(today.render_today(t), args), out, log_path)
    if args.json:
        print(_json_text(json.loads(json.dumps(asdict(t), default=str))))
    else:
        print(today.format_today(t))
    if not args.json:
        print(out)
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    """Print the progress report and write it as a printable page; never writes the log."""
    log_path = _log_path(args)
    as_of = date.fromisoformat(args.date) if args.date else date.today()
    rep = report.build_report(log.read(log_path), as_of, focus=args.focus, paper_id=args.paper)
    out = args.output or report.default_output(as_of)
    report.write_report(report.render_report(rep), out, log_path)
    if args.json:
        print(_json_text(json.loads(json.dumps(asdict(rep), default=str))))
    else:
        print(report.format_report(rep))
        print(out)
    return 0


def cmd_completion(args: argparse.Namespace) -> int:
    """Print the completion script for one shell to stdout; installs nothing."""
    sys.stdout.write(completion.script(args.shell, build_parser()))
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the `hand-script` parser with every subcommand wired up."""
    parser = argparse.ArgumentParser(
        prog="hand-script",
        description=(
            "Handwriting-centered script-learning, writing-system typology, "
            "and relationship-labeled etymology workbench."
        ),
    )
    parser.add_argument("--version", action="version", version=f"hand-script {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_doctor = sub.add_parser("doctor", help="diagnose installation, registries, output, and fonts")
    doctor.add_arguments(p_doctor)
    p_doctor.set_defaults(fn=doctor.report)

    p_manifest = sub.add_parser("manifest", help="Inspect and verify project manifest")
    p_manifest.add_argument(
        "--repo-root",
        type=Path,
        default=None,
        help="Repository root used to verify SHA-256 hashes of docs/perplexity/* copies",
    )
    p_manifest.add_argument("--json", action="store_true", help="Emit JSON output")

    p_scripts = sub.add_parser("scripts", help="List writing systems or sequencing tracks")
    p_scripts.add_argument("--track", type=str, default=None, help="Sequencing track ID")
    p_scripts.add_argument("--json", action="store_true", help="Emit JSON output")

    p_interf = sub.add_parser(
        "check-interference",
        help="Check concurrent script selection for structural/graphic interference",
    )
    p_interf.add_argument("script_ids", nargs="+", help="Script IDs to check")
    p_interf.add_argument(
        "--cap",
        type=int,
        default=2,
        help="Conservative cap for concurrent non-baseline active scripts (default: 2)",
    )
    p_interf.add_argument("--json", action="store_true", help="Emit JSON output")

    p_inspect = sub.add_parser(
        "inspect-text", help="Inspect Unicode grapheme clusters and combining marks"
    )
    p_inspect.add_argument("text", type=str, help="Sample text to inspect")
    p_inspect.add_argument(
        "--skip-whitespace", action="store_true", help="Skip whitespace characters"
    )
    p_inspect.add_argument("--json", action="store_true", help="Emit JSON output")

    p_langs = sub.add_parser(
        "languages", help="Query the comparative language and founding-text map"
    )
    p_langs.add_argument("--family", type=str, default=None, help="Filter by family ID")
    p_langs.add_argument("--tier", type=int, default=None, help="Filter by tier (1-3)")
    p_langs.add_argument("--script", type=str, default=None, help="Filter by script ID")
    p_langs.add_argument(
        "--status",
        type=str,
        default=None,
        help="Filter by archive_status (turn6-core or archive-expansion)",
    )
    p_langs.add_argument("--json", action="store_true", help="Emit JSON output")

    p_canon = sub.add_parser("canon", help="Query the staged linguistics meta-canon")
    p_canon.add_argument(
        "--stage",
        type=str,
        default=None,
        help="Filter by stage (undergraduate, graduate, doctoral)",
    )
    p_canon.add_argument("--subfield", type=str, default=None, help="Filter by subfield")
    p_canon.add_argument("--json", action="store_true", help="Emit JSON output")

    p_net = sub.add_parser(
        "network", help="Inspect relationship-labeled lexical & translation clusters"
    )
    p_net.add_argument("--cluster", type=str, default=None, help="Concept cluster ID")
    p_net.add_argument("--relation", type=str, default=None, help="Edge relation filter")
    p_net.add_argument("--json", action="store_true", help="Emit JSON output")

    p_plan = sub.add_parser("plan-session", help="Generate a 6-step notebook practice session plan")
    p_plan.add_argument("script_id", type=str, help="Target script ID")
    p_plan.add_argument(
        "--minutes", type=int, default=20, help="Total session minutes (default: 20)"
    )
    p_plan.add_argument("--passage", type=str, default=None, help="Optional passage ref")
    p_plan.add_argument("--json", action="store_true", help="Emit JSON output")

    p_log = sub.add_parser(
        "check-log", help="Validate and summarize a JSONL handwriting practice log"
    )
    p_log.add_argument("log_path", type=Path, help="Path to JSONL practice log")
    p_log.add_argument("--json", action="store_true", help="Emit JSON output")

    p_rend = sub.add_parser(
        "check-renderings",
        help="Audit version-bound script renderings for staleness and export gates",
    )
    p_rend.add_argument("renderings_path", type=Path, help="Path to renderings JSON array")
    p_rend.add_argument(
        "--sources-json",
        type=Path,
        default=None,
        help="Optional JSON mapping {source_id: current_sha256}",
    )
    p_rend.add_argument("--json", action="store_true", help="Emit JSON output")

    p_glyph = sub.add_parser(
        "glyph-sheet", help="Render a deterministic printable HTML exemplar glyph sheet"
    )
    p_glyph.add_argument("script_id", type=str, help="Script ID")
    p_glyph.add_argument(
        "--boxes", type=int, default=10, help="Boxes per row on square-grid sheets"
    )
    p_glyph.add_argument("-o", "--output", type=Path, default=None, help="Output HTML path")
    _add_paper(p_glyph)

    p_prac = sub.add_parser(
        "practice-sheet",
        help="Render a deterministic printable HTML canonical passage practice sheet",
    )
    p_prac.add_argument(
        "--ref",
        action="append",
        default=None,
        help="Passage ref to include (repeatable; omit to include all)",
    )
    p_prac.add_argument(
        "--rows", type=int, default=2, help="Practice ruling rows per passage (1-5)"
    )
    p_prac.add_argument("-o", "--output", type=Path, default=None, help="Output HTML path")
    _add_paper(p_prac)

    p_atlas = sub.add_parser(
        "render-atlas", help="Render the standalone HTML comparative script & root atlas"
    )
    p_atlas.add_argument("-o", "--output", type=Path, default=None, help="Output HTML path")
    _add_paper(p_atlas)

    # Practice sheets / log / weekly packet (from main's sheets-log-packet layer).
    p_hands = sub.add_parser(
        "hands", help="Latin hands: pen angle, proportions and ductus (all, or one in full)"
    )
    p_hands.add_argument("hand", nargs="?", help="hand id, e.g. italic")
    p_hands.add_argument("--json", action="store_true", help="Emit JSON instead of text")
    p_hands.set_defaults(fn=cmd_hands)
    p_hs = sub.add_parser("hand-sheet", help="ruled exemplar sheet(s) for a Latin hand (HTML)")
    p_hs.add_argument("hand", help="hand id or 'all'")
    p_hs.add_argument("--out", default="sheets")
    p_hs.add_argument(
        "--rows",
        type=int,
        default=6,
        help=(
            "blank practice rows, paginated as needed "
            "(default 6; extra rows continue on further pages)"
        ),
    )

    _add_paper(p_hs)
    p_hs.set_defaults(fn=cmd_hand_sheet)
    s = sub.add_parser("sheets", help="write printable practice sheets (HTML)")
    s.add_argument("script", help="script id or 'all'")
    s.add_argument("--out", default="sheets")
    _add_paper(s)
    s.set_defaults(fn=cmd_sheets)
    rb = sub.add_parser(
        "rubric",
        help="self-assessment rubric per script: criteria, levels, drawn good and poor examples",
    )
    rb.add_argument("script", help="alphabet data id or 'all'")
    rb.add_argument("--out", default="sheets")
    _add_paper(rb)
    rb.set_defaults(fn=cmd_rubric)
    wb = sub.add_parser(
        "workbook", help="print-ready workbook per script: chart, strokes, practice, texts, test"
    )
    wb.add_argument("script", nargs="?", help="alphabet data id (or use --all)")
    wb.add_argument("--all", action="store_true", help="write a workbook for every script")
    wb.add_argument(
        "--paper", choices=["a4", "letter", "both"], default="both", help="paper size (both)"
    )
    wb.add_argument("--out", default="workbooks")
    wb.set_defaults(fn=cmd_workbook)
    st = sub.add_parser(
        "site", help="static offline site of every sheet with a searchable index (HTML)"
    )
    st.add_argument("--out", default="site", help="output directory (default: site)")
    st.add_argument("--zip", metavar="PATH", help="also package the completed site as a ZIP")
    st.add_argument(
        "--overwrite", action="store_true", help="allow --zip to replace an existing archive"
    )
    st.add_argument("--date", help="YYYY-MM-DD: first daily page and plan start (default: today)")
    st.add_argument(
        "--fonts",
        action="store_true",
        help="bundle the registered faces the pages name into OUT/fonts/ with their licence, "
        "and give every page @font-face rules for them (faces from hand-script fonts --fetch)",
    )
    st.add_argument(
        "--font-dir",
        help="with --fonts: folder of the faces (default $HAND_SCRIPT_FONTS or fonts/)",
    )
    _add_paper(st)
    st.set_defaults(fn=cmd_site)
    vs = sub.add_parser(
        "verify-site",
        help="check a site folder offline against its site-manifest.json (files, links)",
    )
    vs.add_argument(
        "dir", nargs="?", help="the folder hand-script site wrote, or an unzipped copy of it"
    )
    vs.add_argument(
        "--url",
        help="instead of a folder, read-only check of the published site at this base URL: "
        "fetch its site-manifest.json and listed files, compare with the manifest and a fresh "
        "local build, and report anything behind main",
    )
    vs.add_argument(
        "--font-dir",
        help="with --url, for a site published with bundled fonts: folder of the faces "
        "(default $HAND_SCRIPT_FONTS or fonts/)",
    )
    vs.add_argument("--json", action="store_true", help="Emit JSON output")
    vs.set_defaults(fn=cmd_verify_site)
    pk = sub.add_parser("packet", help="weekly packet: progress summary + graded daily drills")
    pk.add_argument("script", help="script id or 'all'")
    pk.add_argument("--out", default="packets")
    pk.add_argument("--file", help="log path")
    pk.add_argument("--date", help="any day in the target week, YYYY-MM-DD (default today)")
    _add_paper(pk)
    pk.set_defaults(fn=cmd_packet)
    dy = sub.add_parser(
        "daily",
        help="daily copy-and-translate page: one founding-text passage plus three recall prompts",
    )
    dy.add_argument("--date", help="first day, YYYY-MM-DD (default today)")
    dy.add_argument(
        "--days", type=int, default=1, help="consecutive days to print, one page each (default 1)"
    )
    dy.add_argument("-o", "--output", type=Path, default=None, help="Output HTML path")
    _add_paper(dy)
    dy.set_defaults(fn=cmd_daily)
    tl = sub.add_parser(
        "transliterate",
        help="graded transliteration drills both ways, from the founding-text word lists",
    )
    tl.add_argument("script", help="alphabet data file id, or 'all'")
    tl.add_argument(
        "--grade",
        type=int,
        default=transliterate.PASSAGES_GRADE,
        help="letters introduced so far: 1-3 the plan's letter groups, 4 all (default 4)",
    )
    tl.add_argument("-o", "--output", type=Path, default=None, help="Output HTML path")
    tl.add_argument("--out", default="transliteration", help="output folder for 'all'")
    _add_paper(tl)
    tl.set_defaults(fn=cmd_transliterate)
    rv = sub.add_parser(
        "review",
        help="mixed-script review pages: look-alikes, joining forms and letters, key at the back",
    )
    rv.add_argument(
        "--days",
        type=int,
        default=7,
        help=f"days to print, one page each (1-{review.MAX_DAYS}, default 7)",
    )
    rv.add_argument("--date", help="first day, YYYY-MM-DD (default today)")
    rv.add_argument(
        "--seed", type=int, default=review.DEFAULT_SEED, help="seed for the draw (default 0)"
    )
    rv.add_argument("-o", "--output", type=Path, default=None, help="Output HTML path")
    rv.add_argument(
        "--json", action="store_true", help="Emit the prompts and answers as JSON, no page"
    )
    _add_paper(rv)
    rv.set_defaults(fn=cmd_review)
    tr = sub.add_parser(
        "translate",
        help="translation practice: blank gloss, hinted gloss and answer key for each passage",
    )
    tr.add_argument("script", help="alphabet data id, e.g. greek")
    tr.add_argument(
        "--passage", type=int, default=None, help="1-based glossed passage (default: all)"
    )
    tr.add_argument("-o", "--output", type=Path, default=None, help="Output HTML path")
    _add_paper(tr)
    tr.set_defaults(fn=cmd_translate)
    vc = sub.add_parser(
        "vocab",
        help="vocabulary of a script's founding-text passages: word list or fold-over self-test",
    )
    vc.add_argument("script", help="alphabet data id, e.g. greek")
    vc.add_argument("--test", action="store_true", help="the fold-over self-test sheet instead")
    vc.add_argument("--json", action="store_true", help="print the vocabulary as JSON")
    vc.add_argument("-o", "--output", type=Path, default=None, help="Output HTML path")
    _add_paper(vc)
    vc.set_defaults(fn=cmd_vocab)
    rd = sub.add_parser(
        "reading",
        help="reading passages: founding-text excerpts with transliteration, gloss, translation",
    )
    rd.add_argument("script", nargs="?", default=None, help="alphabet data id, or 'all'")
    rd.add_argument("--json", action="store_true", help="print the passages as JSON")
    rd.add_argument(
        "--check",
        action="store_true",
        help="check every passage against its word list; exit 1 on a problem",
    )
    rd.add_argument("-o", "--output", type=Path, default=None, help="Output HTML path")
    rd.add_argument("--out", default="reading", help="output folder for 'all'")
    _add_paper(rd)
    rd.set_defaults(fn=cmd_reading)
    cf = sub.add_parser(
        "confusables",
        help="letters of one script a learner mixes up: list, tell-apart, minimal pairs, review",
    )
    cf.add_argument("script", help="alphabet data id, e.g. katakana")
    cf.add_argument(
        "--sheet",
        choices=["tell-apart", "minimal-pairs", "review"],
        default=None,
        help="write a drill sheet instead of listing the sets",
    )
    cf.add_argument("--file", help="log path for --sheet review (default data/practice-log.jsonl)")
    cf.add_argument("--date", help="review date, YYYY-MM-DD (default today)")
    cf.add_argument(
        "--sets",
        type=int,
        default=confusables.REVIEW_SETS,
        help=f"sets in the review pack (default {confusables.REVIEW_SETS})",
    )
    cf.add_argument("--json", action="store_true", help="print the sets as JSON")
    cf.add_argument("-o", "--output", type=Path, default=None, help="Output HTML path")
    _add_paper(cf)
    cf.set_defaults(fn=cmd_confusables)
    fh = sub.add_parser(
        "family-history",
        help="sourced one-page history of a script family, with its tree (HTML)",
    )
    fh.add_argument("family", help="family id (phoenician, brahmic, ...), or 'all'")
    fh.add_argument("-o", "--output", type=Path, default=None, help="Output HTML path")
    fh.add_argument("--out", default="sheets", help="output folder for 'all' (default sheets)")
    _add_paper(fh)
    fh.set_defaults(fn=cmd_family_history)
    ta = sub.add_parser(
        "typology-atlas",
        help="how each writing system works: one-page matrix, then a page per script (HTML)",
    )
    ta.add_argument("-o", "--output", type=Path, default=None, help="Output HTML path")
    _add_paper(ta)
    ta.set_defaults(fn=cmd_typology_atlas)
    pl = sub.add_parser(
        "plan",
        help="dated 12-week study plan: scripts by week, daily copy work, readings, checkpoints",
    )
    pl.add_argument("--start", help="first day of week 1, YYYY-MM-DD (default today)")
    pl.add_argument(
        "--track",
        default=plan.DEFAULT_TRACK,
        help=f"sequencing track from `scripts` (default {plan.DEFAULT_TRACK})",
    )
    pl.add_argument(
        "--stage",
        default=plan.DEFAULT_STAGE,
        help=f"canon stage for the readings, or 'all' (default {plan.DEFAULT_STAGE})",
    )
    pl.add_argument(
        "--cap", type=int, default=plan.DEFAULT_CAP, help="new scripts active at once (default 2)"
    )
    pl.add_argument("-o", "--output", type=Path, default=None, help="Output HTML or .ics path")
    pl.add_argument(
        "--format",
        choices=("auto", "html", "ical"),
        default="auto",
        help="output format; auto uses iCalendar for an .ics output path (default auto)",
    )
    pl.add_argument(
        "--calendar-name",
        default=plan.DEFAULT_CALENDAR_NAME,
        help="calendar name used by iCalendar output",
    )
    pl.add_argument("--json", action="store_true", help="Emit the plan as JSON instead of HTML")
    _add_paper(pl)
    pl.set_defaults(fn=cmd_plan)
    rp = sub.add_parser("report", help="read-only progress report from the practice log")
    rp.add_argument("--file", help="log path (default data/practice-log.jsonl or $HAND_SCRIPT_LOG)")
    rp.add_argument("--date", help="report date, YYYY-MM-DD (default today)")
    rp.add_argument(
        "-o", "--output", type=Path, default=None, help="HTML path (default reports/...)"
    )
    rp.add_argument(
        "--focus", type=int, default=report.FOCUS_SCRIPTS, help="scripts in the suggested week"
    )
    rp.add_argument("--json", action="store_true", help="Emit JSON instead of text")
    _add_paper(rp)
    rp.set_defaults(fn=cmd_report)
    nx = sub.add_parser(
        "next", help="read-only: next script or letter group, today's review, look-alikes to drill"
    )
    nx.add_argument("--file", help="log path (default data/practice-log.jsonl or $HAND_SCRIPT_LOG)")
    nx.add_argument("--date", help="day to plan for, YYYY-MM-DD (default today)")
    nx.add_argument(
        "--track",
        default=plan.DEFAULT_TRACK,
        help=f"sequencing track (default {plan.DEFAULT_TRACK})",
    )
    nx.add_argument(
        "--cap", type=int, default=plan.DEFAULT_CAP, help="scripts in progress at once (default 2)"
    )
    nx.add_argument("-o", "--output", type=Path, default=None, help="also write the page as HTML")
    nx.add_argument("--json", action="store_true", help="Emit JSON instead of text")
    _add_paper(nx)
    nx.set_defaults(fn=cmd_next)
    td = sub.add_parser(
        "today",
        help="today's page: new letters from the plan, review due, a copy-and-translate line",
    )
    td.add_argument("--file", help="log path (default data/practice-log.jsonl or $HAND_SCRIPT_LOG)")
    td.add_argument("--date", help="the day, YYYY-MM-DD (default today)")
    td.add_argument(
        "--start", help="first day of the plan, YYYY-MM-DD (default the first logged day)"
    )
    td.add_argument(
        "--track",
        default=plan.DEFAULT_TRACK,
        help=f"sequencing track (default {plan.DEFAULT_TRACK})",
    )
    td.add_argument(
        "--stage",
        default=plan.DEFAULT_STAGE,
        help=f"canon stage of the plan's readings, or 'all' (default {plan.DEFAULT_STAGE})",
    )
    td.add_argument(
        "--cap", type=int, default=plan.DEFAULT_CAP, help="new scripts active at once (default 2)"
    )
    td.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="HTML path (default reports/today-DATE.html)",
    )
    td.add_argument("--json", action="store_true", help="Emit JSON instead of text")
    _add_paper(td)
    td.set_defaults(fn=cmd_today)
    lg = sub.add_parser("log", help="practice log")
    lg.add_argument("--file", help="log path (default data/practice-log.jsonl or $HAND_SCRIPT_LOG)")
    ls = lg.add_subparsers(dest="log_cmd", required=True)
    a = ls.add_parser("add", help="record a practice sitting")
    a.add_argument("script")
    a.add_argument("--minutes", type=int, default=0)
    a.add_argument("--characters", type=int, default=0)
    a.add_argument("--lines", type=int, default=0)
    a.add_argument("--focus", default="")
    a.add_argument("--note", default="")
    a.add_argument(
        "--confused",
        action="append",
        metavar="A/B",
        help="two letters mixed up in this sitting, e.g. シ/ツ (repeatable)",
    )
    a.add_argument("--date", help="YYYY-MM-DD (default today)")
    a.add_argument(
        "--score",
        action="append",
        metavar="CRITERION=N",
        help=f"self-assessment score 0-{assess.MAX_SCORE} on the rubric, repeatable "
        f"({', '.join(assess.CRITERIA)})",
    )
    a.set_defaults(fn=cmd_log_add)
    sm = ls.add_parser("summary", help="totals, per-script, streaks")
    sm.add_argument("--date", help="count streaks as of this day, YYYY-MM-DD (default today)")
    sm.add_argument("--json", action="store_true", help="Emit JSON output")
    sm.set_defaults(fn=cmd_log_summary)
    ex = ls.add_parser("export", help="export the practice log as CSV")
    ex.add_argument("-o", "--output", type=Path, help="CSV path (default stdout)")
    ex.set_defaults(fn=cmd_log_export)
    im = ls.add_parser("import", help="import CSV into a new JSONL practice log")
    im.add_argument("csv", type=Path, help="CSV file to import")
    im.add_argument(
        "-o", "--output", type=Path, required=True, help="destination JSONL path (required)"
    )
    im.add_argument(
        "--overwrite", action="store_true", help="replace an existing destination atomically"
    )
    im.set_defaults(fn=cmd_log_import)
    mg = ls.add_parser(
        "merge", help="join two practice logs into a new one, ordered by date, duplicates dropped"
    )
    mg.add_argument("first", type=Path, help="first JSONL log")
    mg.add_argument("second", type=Path, help="second JSONL log")
    mg.add_argument(
        "-o", "--output", type=Path, required=True, help="destination JSONL path (required)"
    )
    mg.add_argument(
        "--overwrite", action="store_true", help="replace an existing destination atomically"
    )
    mg.set_defaults(fn=cmd_log_merge)
    ck = ls.add_parser(
        "check", help="report malformed lines, unknown scripts and out-of-order dates (read-only)"
    )
    # SUPPRESS: a `--file` before `check` (the log-level option) is not overwritten by a default.
    ck.add_argument(
        "--file",
        default=argparse.SUPPRESS,
        help="log path (default data/practice-log.jsonl or $HAND_SCRIPT_LOG)",
    )
    ck.add_argument("--json", action="store_true", help="Emit JSON output")
    ck.set_defaults(fn=cmd_log_check)
    un = ls.add_parser(
        "undo",
        help="remove the last sitting from the log, after writing a timestamped .bak beside it",
    )
    un.add_argument(
        "--file",
        default=argparse.SUPPRESS,
        help="log path (default data/practice-log.jsonl or $HAND_SCRIPT_LOG)",
    )
    un.add_argument(
        "--dry-run", action="store_true", help="show the sitting that would go; write nothing"
    )
    un.add_argument("--json", action="store_true", help="Emit JSON output")
    un.set_defaults(fn=cmd_log_undo)
    sk = ls.add_parser(
        "streak",
        help=(
            "current and longest streak, days practised in the last 7 and 28, "
            "gap since the last entry"
        ),
    )
    sk.add_argument("--log", help="log path (default data/practice-log.jsonl or $HAND_SCRIPT_LOG)")
    sk.add_argument("--date", help="count streaks as of this day, YYYY-MM-DD (default today)")
    sk.add_argument("--json", action="store_true", help="Emit JSON output")
    sk.set_defaults(fn=cmd_log_streak)

    # Cross-script layer: concepts, founding texts, resources, look-alikes.
    p_con = sub.add_parser("concept", help="list concept groups, or one concept in every script")
    p_con.add_argument("concept", nargs="?", default=None, help="Concept (cluster) ID")
    p_con.add_argument("--json", action="store_true", help="Emit JSON output")
    p_con.set_defaults(fn=cmd_concept)
    p_cs = sub.add_parser(
        "concept-sheet", help="printable sheet of one concept, or one script's roots and words"
    )
    p_cs.add_argument("concept", nargs="?", default=None, help="Concept (cluster) ID")
    p_cs.add_argument(
        "--script", default=None, help="Script ID: every concept word in it, under its root"
    )
    p_cs.add_argument("-o", "--output", type=Path, default=None, help="Output HTML path")
    _add_paper(p_cs)
    p_cs.set_defaults(fn=cmd_concept_sheet)
    p_ft = sub.add_parser(
        "founding-texts", help="founding text, edition and glossed opening per language"
    )
    p_ft.add_argument("--language", default=None, help="Language ID")
    p_ft.add_argument(
        "--unverified", action="store_true", help="Only entries still needing verification"
    )
    p_ft.add_argument("--json", action="store_true", help="Emit JSON output")
    p_ft.set_defaults(fn=cmd_founding_texts)
    p_fd = sub.add_parser(
        "founding", help="inspect founding texts, or --audit their edition verification"
    )
    p_fd.add_argument("--audit", action="store_true", help="Audit every pathway's status")
    p_fd.add_argument("--language", default=None, help="Language ID")
    p_fd.add_argument(
        "--strict",
        action="store_true",
        help="With --audit, also exit 1 while any entry needs verification",
    )
    p_fd.add_argument("--json", action="store_true", help="Emit JSON output")
    p_fd.set_defaults(fn=cmd_founding)
    p_res = sub.add_parser(
        "resources", help="digital exemplar, paper source and local printable sheets per script"
    )
    p_res.add_argument("script", nargs="?", default=None, help="Script ID or alphabet alias")
    p_res.add_argument("--json", action="store_true", help="Emit JSON output")
    p_res.add_argument(
        "--check",
        action="store_true",
        help="Verify every script is paired and every printable sheet exists; exit 1 if not",
    )
    p_res.add_argument(
        "--sheets-dir", default=None, help="Folder of committed sheets (default: ./sheets)"
    )
    p_res.set_defaults(fn=cmd_resources)
    p_cv = sub.add_parser(
        "conventions", help="numerals, punctuation and dates for an alphabet data file"
    )
    p_cv.add_argument("script", nargs="?", default=None, help="alphabet data id (all if omitted)")
    p_cv.add_argument("--json", action="store_true", help="Emit JSON output")
    p_cv.set_defaults(fn=cmd_conventions)
    p_jn = sub.add_parser(
        "joining", help="how letters join: connected forms, ligatures and word drills"
    )
    p_jn.add_argument("script", nargs="?", default=None, help="alphabet data id (all if omitted)")
    p_jn.add_argument("--json", action="store_true", help="Emit JSON output")
    p_jn.add_argument("--audit", action="store_true", help="check the joining data")
    p_jn.set_defaults(fn=cmd_joining)
    p_fo = sub.add_parser(
        "fonts", help="the open-licence faces the sheets name: list, fetch, check coverage"
    )
    p_fo.add_argument("--json", action="store_true", help="Emit JSON output")
    p_fo.add_argument("--fetch", action="store_true", help="download every face (pinned)")
    p_fo.add_argument(
        "--coverage",
        action="store_true",
        help="read each face's cmap; exit 1 if the recorded coverage differs",
    )
    p_fo.add_argument("--write", action="store_true", help="with --coverage: update fonts.json")
    p_fo.add_argument(
        "--font-dir",
        default=None,
        help="folder of the faces (default $HAND_SCRIPT_FONTS or fonts/)",
    )
    p_fo.set_defaults(fn=cmd_fonts)
    p_gl = sub.add_parser(
        "glyphs",
        help="check that every glyph on every page, at A4 and Letter, is drawn by a "
        "registered face of its font stack (exit 1 if not)",
    )
    p_gl.add_argument("--json", action="store_true", help="Emit JSON output")
    p_gl.add_argument(
        "--write",
        nargs="?",
        const="docs/GLYPHS.md",
        default=None,
        help="also write the report (default docs/GLYPHS.md)",
    )
    p_gl.set_defaults(fn=cmd_glyphs)
    p_mk = sub.add_parser(
        "marks",
        help="marks above and below: every vowel sign, point, diacritic and tone mark on "
        "every base, and the font check",
    )
    p_mk.add_argument("script", nargs="?", default=None, help="alphabet data id (all if omitted)")
    p_mk.add_argument("--json", action="store_true", help="Emit JSON output")
    p_mk.add_argument(
        "--fetch-fonts", action="store_true", help="download the checked Noto faces (pinned)"
    )
    p_mk.add_argument(
        "--check-fonts",
        action="store_true",
        help="check every combination in its face at print size; exit 1 if the committed "
        "record differs",
    )
    p_mk.add_argument("--write", action="store_true", help="with --check-fonts: update the record")
    p_mk.add_argument(
        "--font-dir",
        default=None,
        help="folder of the faces (default $HAND_SCRIPT_FONTS or fonts/)",
    )
    p_mk.set_defaults(fn=cmd_marks)
    p_lk = sub.add_parser("lookalikes", help="cross-script look-alike letters")
    p_lk.add_argument("script_ids", nargs="*", help="Script IDs (default: all)")
    p_lk.add_argument(
        "--risk", choices=["high", "medium", "low"], default="low", help="Lowest risk to list"
    )
    p_lk.add_argument("--json", action="store_true", help="Emit JSON output")
    p_lk.set_defaults(fn=cmd_lookalikes)
    p_dnc = sub.add_parser("do-not-confuse", help="printable look-alike letter sheet")
    p_dnc.add_argument("script_ids", nargs="*", help="Script IDs (default: all)")
    p_dnc.add_argument("-o", "--output", type=Path, default=None, help="Output HTML path")
    _add_paper(p_dnc)
    p_dnc.set_defaults(fn=cmd_do_not_confuse)
    p_cpr = sub.add_parser(
        "compare", help="compare two or more scripts side by side (text, JSON or printable sheet)"
    )
    p_cpr.add_argument("script_ids", nargs="+", help="two or more script IDs")
    p_cpr.add_argument("--out", "-o", type=Path, default=None, help="write the printable sheet")
    p_cpr.add_argument("--json", action="store_true", help="Emit JSON output")
    _add_paper(p_cpr)
    p_cpr.set_defaults(fn=cmd_compare)
    p_pap = sub.add_parser(
        "paper", help="write one page of blank ruled paper in a script's ruling geometry"
    )
    p_pap.add_argument("script", help="script id (catalog id, alphabet-file id or alias)")
    p_pap.add_argument(
        "--lines", type=int, default=None, help="ruled lines on the page (default: a full page)"
    )
    p_pap.add_argument("-o", "--output", type=Path, default=None, help="output HTML path")
    _add_paper(p_pap)
    p_pap.set_defaults(fn=cmd_paper)
    p_chs = sub.add_parser(
        "cheatsheet",
        help="write a one-page cheat sheet: letters, joining, numerals and look-alikes",
    )
    p_chs.add_argument("script", help="alphabet data file id, e.g. greek or hebrew")
    p_chs.add_argument("-o", "--output", type=Path, default=None, help="output HTML path")
    _add_paper(p_chs)
    p_chs.set_defaults(fn=cmd_cheatsheet)

    p_stl = sub.add_parser(
        "stills",
        help="render one 1080x1350 PNG practice-sheet still per complete script (headless "
        "Chromium) with a sha256 manifest",
    )
    p_stl.add_argument("script", nargs="*", help="limit to these complete scripts (default: all)")
    p_stl.add_argument("--out", metavar="DIR", default="stills", help="output folder")
    p_stl.add_argument(
        "--font-dir",
        help="folder of the registered faces (default $HAND_SCRIPT_FONTS or fonts/; "
        "fetch them with `hand-script fonts --fetch`)",
    )
    p_stl.set_defaults(fn=cmd_stills)

    p_crd = sub.add_parser(
        "cards", help="write printable letter flashcards (front: letter, back: name and sound)"
    )
    p_crd.add_argument("script", help="alphabet data file id, e.g. greek or hebrew")
    p_crd.add_argument("-o", "--output", type=Path, default=None, help="output HTML path")
    _add_paper(p_crd)
    p_crd.set_defaults(fn=cmd_cards)
    p_cmp = sub.add_parser(
        "completion", help="print a shell completion script for bash, zsh or fish"
    )
    p_cmp.add_argument("shell", choices=completion.SHELLS, help="the shell to complete for")
    p_cmp.set_defaults(fn=cmd_completion)

    return parser


# Allowed range of every integer option, as (low, high). The default covers counts such as
# `--rows`; an entry keyed by `(command, dest)` or `dest` overrides it. `--seed` is any integer.
_INT_DEFAULT_RANGE = (1, 1000)
_INT_RANGES: dict[str | tuple[str, str], tuple[int, int]] = {
    "tier": (1, 3),
    "cap": (1, 50),
    "focus": (1, 100),
    "boxes": (1, 40),
    "sets": (1, 100),
    "minutes": (0, 1440),
    "characters": (0, 100000),
    "lines": (0, 10000),
    "days": (1, 366),
    ("review", "days"): (1, review.MAX_DAYS),
    ("plan-session", "minutes"): (6, 120),
    ("practice-sheet", "rows"): (1, 5),
    ("transliterate", "grade"): (1, 4),
}
_INT_ANY = frozenset({"seed"})
# Options and arguments naming a file or folder the command reads. An explicit one that does
# not exist is an error. A practice-log path (`--file`, `--log`) is not here: a missing log
# is an empty one, and `log check` and `log undo` report it themselves.
_INPUT_PATH_DESTS = frozenset(
    {
        "log_path",
        "renderings_path",
        "sources_json",
        "csv",
        "first",
        "second",
        "repo_root",
        "sheets_dir",
    }
)


def _parser_chain(
    parser: argparse.ArgumentParser, args: argparse.Namespace
) -> list[argparse.ArgumentParser]:
    """Return the parsers the command line selected, outermost first."""
    chain = [parser]
    for dest in ("command", "log_cmd"):
        name = getattr(args, dest, None)
        for action in chain[-1]._actions:
            if (
                isinstance(action, argparse._SubParsersAction)
                and action.dest == dest
                and name in action.choices
            ):
                chain.append(action.choices[name])
    return chain


def _check_arguments(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    """Raise ValueError for an out-of-range integer or a missing input file or folder."""
    creates_log = args.command == "log" and getattr(args, "log_cmd", None) == "add"
    for sub in _parser_chain(parser, args):
        for action in sub._actions:
            value = getattr(args, action.dest, None)
            if value is None or action.dest == "help":
                continue
            flag = action.option_strings[-1] if action.option_strings else action.dest
            if action.type is int and action.dest not in _INT_ANY and isinstance(value, int):
                low, high = _INT_RANGES.get(
                    (args.command, action.dest),
                    _INT_RANGES.get(action.dest, _INT_DEFAULT_RANGE),
                )
                if not low <= value <= high:
                    raise ValueError(f"{flag} must be between {low} and {high}, not {value}")
            elif action.dest in _INPUT_PATH_DESTS and not creates_log and not Path(value).exists():
                raise ValueError(f"cannot read {value}: no such file or directory")


def _require_writable(path: Path) -> None:
    """Fail before a long build when nothing can be written at `path`.

    An existing folder is checked itself (its parent may be read-only); a path that does not
    exist yet is checked through its nearest existing ancestor, which must be a folder.
    """
    if path.exists():
        # An in-place rebuild overwrites existing files, so a folder needs no write bit here;
        # creating an entry in it fails with its own message.
        need = os.X_OK if path.is_dir() else os.W_OK
        if not os.access(path, need):
            raise PermissionError(13, "Permission denied", str(path))
        return
    parent = path.parent
    while not parent.exists() and parent != parent.parent:
        parent = parent.parent
    if not parent.is_dir():
        raise NotADirectoryError(20, "Not a directory", str(path))
    if not os.access(parent, os.W_OK | os.X_OK):
        raise PermissionError(13, "Permission denied", str(path))


def _fail(message: object, args: argparse.Namespace) -> int:
    """Print a one-line error on stderr (and a JSON error on stdout under `--json`); return 2."""
    text = " ".join(str(message).split())
    if text.startswith("error: "):
        text = text[len("error: ") :]
    print(f"error: {text}", file=sys.stderr)
    if getattr(args, "json", False) is True:
        print(_json_text({"error": text}))
    return 2


def _known_check(kind: str, value: str | None, known: set[str]) -> None:
    if value is not None and value not in known:
        raise ValueError(f"unknown {kind} '{value}' (known: {', '.join(sorted(known))})")


def _parse(parser: argparse.ArgumentParser, argv: list[str] | None) -> argparse.Namespace:
    """Parse the command line; with `--json`, a parser error also prints a JSON error."""
    words = sys.argv[1:] if argv is None else argv
    if "--json" not in words:
        return parser.parse_args(argv)
    captured = io.StringIO()
    try:
        with contextlib.redirect_stderr(captured):
            return parser.parse_args(argv)
    except SystemExit as exc:
        text = captured.getvalue()
        sys.stderr.write(text)
        if exc.code not in (0, None):
            line = next((x for x in reversed(text.splitlines()) if "error:" in x), "")
            print(_json_text({"error": " ".join(line.split("error:", 1)[-1].split())}))
        raise


def main(argv: list[str] | None = None) -> int:
    """Run the CLI and return a process exit status.

    Args:
        argv: Argument list to parse; defaults to `sys.argv[1:]`.

    Returns:
        0 on success, 2 for a user error such as an unknown script, a missing file, an
        unwritable output or a bad value. The message is one line on stderr, and `--json`
        commands also print `{"schema": 1, "error": ...}` on stdout.
    """
    parser = build_parser()
    args = _parse(parser, argv)
    try:
        _check_arguments(parser, args)
        return _dispatch(parser, args)
    except KeyError as e:
        return _fail(e.args[0] if e.args else e, args)
    except OSError as e:
        where = f"{e.filename}: " if e.filename else ""
        return _fail(f"{where}{e.strerror or e}", args)
    except ValueError as e:
        return _fail(e, args)


def _dispatch(parser: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """Run the parsed command; user errors propagate as KeyError, ValueError or OSError."""
    # Commands registered with an fn (sheets / packet / log) dispatch directly.
    fn = getattr(args, "fn", None)
    if fn is not None:
        return int(fn(args))

    if args.command == "manifest":
        mf = load_manifest()
        verified: list[tuple[str, str, str]] = []
        if args.repo_root is not None:
            verified = verify_preserved_copies(mf, args.repo_root)
        summary = mf.summary_counts()
        if verified:
            summary["verified_preserved_files"] = [
                {"id": aid, "path": rel, "sha256": digest} for aid, rel, digest in verified
            ]
        if args.json:
            _write_output(json.dumps(summary, indent=2, sort_keys=True), None)
        else:
            lines = [
                f"{mf.project} ({mf.schema}) — Space {mf.space.id}",
                f"Threads: {summary['threads']} | External exports: "
                f"{summary['external_exports']} | Imported docs: "
                f"{summary['imported_documents']}",
                f"Components ({summary['components']}): "
                + ", ".join(f"{k}={v}" for k, v in sorted(summary["components_by_status"].items())),
            ]
            if verified:
                lines.append(f"Verified SHA-256 digests: {len(verified)}/{len(verified)} OK")
            _write_output("\n".join(lines), None)
        return 0

    if args.command == "scripts":
        cat = load_script_catalog()
        if args.track:
            track = cat.get_track(args.track)
            if args.json:
                _write_output(json.dumps(asdict(track), indent=2), None)
            else:
                seq_str = " -> ".join(track.scripts)
                _write_output(
                    f"{track.id} [{track.source}]\nOrder: {seq_str}\n{track.description}",
                    None,
                )
            return 0
        if args.json:
            _write_output(
                json.dumps([asdict(s) for s in cat.scripts], indent=2, ensure_ascii=False),
                None,
            )
        else:
            lines = [
                f"{s.id:12s}  {s.typology:14s}  {s.direction:4s}  {s.ruling:11s}  {s.name}"
                for s in cat.scripts
            ]
            _write_output("\n".join(lines), None)
        return 0

    if args.command == "check-interference":
        report = check_interference(args.script_ids, recommended_active_cap=args.cap)
        if args.json:
            _write_output(json.dumps(asdict(report), indent=2), None)
        else:
            lines = [
                f"Selected scripts: {', '.join(report.selected_scripts)} "
                f"(active non-baseline: {report.active_count})"
            ]
            if report.warnings:
                for warn in report.warnings:
                    lines.append(f"WARNING: {warn}")
            else:
                lines.append("OK: no structural group collisions or concurrency cap warnings.")
            if report.lookalikes:
                lines.append(f"Look-alike letters to drill ({len(report.lookalikes)}):")
                for p in report.lookalikes:
                    lines.append(
                        f"  {p.a.glyph} ({p.a.script}, {p.a.value}) vs "
                        f"{p.b.glyph} ({p.b.script}, {p.b.value}) [{p.risk}]"
                    )
            lines.append(f"Note: {report.epistemic_note}")
            _write_output("\n".join(lines), None)
        return 0

    if args.command == "inspect-text":
        clusters = inspect_text(args.text, skip_whitespace=args.skip_whitespace)
        if args.json:
            _write_output(
                json.dumps([asdict(c) for c in clusters], indent=2, ensure_ascii=False),
                None,
            )
        else:
            lines = []
            for cl in clusters:
                marks_desc = ", ".join(f"{m.codepoint} {m.name}" for m in cl.marks)
                suffix = f" + [{marks_desc}]" if marks_desc else ""
                lines.append(
                    f"{cl.surface}\t{cl.base.codepoint} {cl.base.name} "
                    f"(cat={cl.base.category}, bidi={cl.base.bidirectional}){suffix}"
                )
            _write_output("\n".join(lines), None)
        return 0

    if args.command == "languages":
        lmap = load_language_map()
        _known_check("family", args.family, {x.family for x in lmap.languages})
        _known_check("script", args.script, {sid for x in lmap.languages for sid in x.scripts})
        _known_check("status", args.status, {x.archive_status for x in lmap.languages})
        languages = lmap.filter_languages(
            family=args.family,
            tier=args.tier,
            script=args.script,
            archive_status=args.status,
        )
        if args.json:
            payload = {
                "audit": lmap.count_audit(),
                "languages": [asdict(lang) for lang in languages],
            }
            _write_output(json.dumps(payload, indent=2, ensure_ascii=False), None)
        else:
            audit = lmap.count_audit()
            lines = [
                f"Audit: {audit['turn6_core_languages']} Turn-6 core languages + "
                f"{audit['archive_expansion_languages']} archive expansions "
                f"({len(languages)} matched)"
            ]
            for lang in languages:
                lines.append(
                    f"- {lang.id} ({lang.name}) | family={lang.family} | tier={lang.tier} | "
                    f"status={lang.archive_status} | scripts={','.join(lang.scripts)}"
                )
            _write_output("\n".join(lines), None)
        return 0

    if args.command == "canon":
        canon = load_linguistics_canon()
        works = canon.filter_works(stage=args.stage, subfield=args.subfield)
        if args.json:
            _write_output(
                json.dumps(
                    {"caveat": canon.caveat, "works": [asdict(w) for w in works]},
                    indent=2,
                ),
                None,
            )
        else:
            lines = [f"Caveat: {canon.caveat}", f"Matched works: {len(works)}"]
            for wk in works:
                lines.append(f"- [{wk.stage}/{wk.subfield}] {wk.authors} ({wk.year}), {wk.title}")
            _write_output("\n".join(lines), None)
        return 0

    if args.command == "network":
        net = load_lexical_network()
        _known_check("relation", args.relation, {e.relation for e in net.edges})
        nodes_lookup = net.nodes_by_id()
        if args.cluster:
            edges = net.get_cluster_edges(args.cluster, relation=args.relation)
        else:
            edges = tuple(
                e for e in net.edges if args.relation is None or e.relation == args.relation
            )
        if args.json:
            _write_output(
                json.dumps([asdict(edge) for edge in edges], indent=2, ensure_ascii=False),
                None,
            )
        else:
            lines = [f"Matched edges: {len(edges)}"]
            for edge in edges:
                src = nodes_lookup[edge.source]
                tgt = nodes_lookup[edge.target]
                lines.append(
                    f"- [{edge.cluster} | {edge.relation}] {src.form} ({src.language}) -> "
                    f"{tgt.form} ({tgt.language}): {edge.evidence}"
                )
            _write_output("\n".join(lines), None)
        return 0

    if args.command == "plan-session":
        plan = plan_session(args.script_id, minutes=args.minutes, passage_ref=args.passage)
        if args.json:
            _write_output(json.dumps(asdict(plan), indent=2, ensure_ascii=False), None)
        else:
            lines = [
                f"Session Plan — {plan.script_name} ({plan.total_minutes} min, "
                f"ruling={plan.ruling}, dir={plan.direction})",
                f"Focus glyphs: {' '.join(plan.focus_glyphs)}",
            ]
            if plan.passage_ref:
                lines.append(f"Passage: {plan.passage_ref}")
            for idx, st in enumerate(plan.steps, start=1):
                lines.append(f"  {idx}. {st.step_id} ({st.minutes} min): {st.instruction}")
            lines.append(f"Scope note: {plan.scope_note}")
            _write_output("\n".join(lines), None)
        return 0

    if args.command == "check-log":
        practice_entries = load_practice_log(args.log_path)
        summary = summarize_practice_log(practice_entries)
        if args.json:
            _write_output(_json_text(summary), None)
        else:
            lines = [
                f"Sessions: {summary['total_sessions']} | Total minutes: {summary['total_minutes']}"
            ]
            for sid, data in summary["scripts"].items():
                ms = ", ".join(data["milestones"]) or "none yet"
                lines.append(
                    f"- {sid}: {data['sessions']} sessions, {data['minutes']} min "
                    f"(milestones: {ms})"
                )
            _write_output("\n".join(lines), None)
        return 0

    if args.command == "check-renderings":
        records = load_renderings(args.renderings_path)
        source_hashes: dict[str, str] | None = None
        if args.sources_json is not None:
            source_hashes = json.loads(args.sources_json.read_text(encoding="utf-8"))
        results = [audit_rendering(rec, current_source_hashes=source_hashes) for rec in records]
        if args.json:
            _write_output(json.dumps([asdict(r) for r in results], indent=2), None)
        else:
            lines = []
            for r in results:
                state = "EXPORTABLE" if r.exportable_publicly else "BLOCKED"
                detail = "; ".join(r.blockers) if r.blockers else "all gates satisfied"
                lines.append(f"{r.rendering_id} ({r.source_id}): {state} — {detail}")
            _write_output("\n".join(lines), None)
        return 0

    if args.command == "glyph-sheet":
        html_doc = render_glyph_sheet(args.script_id, boxes_per_row=args.boxes)
        _write_output(_sheet(html_doc, args), args.output)
        return 0

    if args.command == "practice-sheet":
        html_doc = render_practice_sheet(args.ref, practice_rows=args.rows)
        _write_output(_sheet(html_doc, args), args.output)
        return 0

    if args.command == "render-atlas":
        html_doc = render_atlas()
        _write_output(_sheet(html_doc, args), args.output)
        return 0

    parser.error(f"unhandled command '{args.command}'")
    return 2
