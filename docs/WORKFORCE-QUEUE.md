# Workforce queue proposed by issue 128

This ledger records the eight self-contained issues selected after reviewing the repository
documentation, all open issues, and the titles of the last sixty merged pull requests on
2026-12-02. It intentionally contains no source-text or poem excerpts. Each item is ready to
copy into GitHub with the `workforce` label.

## 1. `[workforce] Build and smoke-test the source distribution`

### What to build

Extend the packaging test and release documentation to build an sdist as well as the wheel,
inspect its contents, install it in a fresh virtual environment outside the checkout, and run
the console script against packaged data. Require reproducible sdist contents and fail when
required data, licences, the README, or package modules are absent.

### Why

The release checklist says to "build and inspect the wheel" and then "publish the wheel", while
the project metadata selects a standards-based build backend. A normal Python release should
also give downstream packagers a tested source artifact rather than making the first published
sdist an untested artifact.

### Done when

- the gate builds both wheel and sdist without network access after build requirements exist;
- a test inspects the sdist allowlist and rejects generated sheets, caches, logs, and fonts;
- a fresh environment installs the sdist and successfully runs `hand-script --help` plus one
  data-backed command; and
- `README.md` documents how to inspect both release artifacts.

### Rules

Keep one version source, include only redistributable repository files, do not choose or alter
the pending project licence, and use temporary directories rather than a learner's real log.

**Gate:** `ruff check . && ruff format --check . && pytest`

## 2. `[workforce] Add a hand-script doctor command for installation diagnostics`

### What to build

Add `hand-script doctor`, a read-only diagnostic that reports the Python and package versions,
loads and validates every shipped registry, confirms that a temporary output directory can be
written, and reports bundled-font readiness separately. Give every check a stable name and an
OK/FAIL result, exit nonzero on required failures, and provide actionable repair text.

### Why

The README describes a workbench that "turns ... archives into inspectable JSON registries,
validators, and deterministic printable HTML" and several commands can otherwise fail late on
missing package data or fonts. A single preflight lets a new learner distinguish a broken
installation from optional fonts before starting the getting-started loop.

### Done when

- the command succeeds from an installed wheel without relying on the checkout;
- corrupt or absent registry data and an unwritable output location are named and fail;
- absent optional downloaded fonts are a clearly marked warning with the exact fetch command;
- output ordering is deterministic and `--json` exposes the same stable checks; and
- tests cover success, required failure, warning-only, JSON output, and CLI exit codes.

### Rules

Use only the standard library at runtime, never mutate registries or the practice log, never
download during diagnosis, and do not hide exceptions behind a generic failure message.

**Gate:** `ruff check . && ruff format --check . && pytest`

## 3. `[workforce] Import and export practice logs as lossless CSV`

### What to build

Add explicit CLI subcommands that export the append-only JSONL practice log to CSV and import
that CSV into a new JSONL file. Define columns for every current entry field, including scores
and confused letters, with a documented encoding for nested values. Validate all imported rows
through the existing log validator and refuse to overwrite an existing destination unless the
user passes an explicit flag.

### Why

The repository calls the log "append-only JSONL" and makes reports, plans, review, and
self-assessment depend on it. Learners need a spreadsheet-readable backup and a checked path
back without hand-editing the canonical log.

### Done when

- JSONL to CSV to JSONL preserves every supported value and entry order;
- imports are atomic and leave no partial destination after any invalid row;
- dates, minutes, optional notes, scores, and confusion data receive precise row/column errors;
- stdout can be used for export but import never silently writes to the real default log; and
- tests cover round trips, Unicode, empty logs, malformed CSV, overwrite refusal, and CLI use.

### Rules

Do not change the JSONL format, do not normalize user notes or script text, keep exports
deterministic, and use fixture logs rather than a learner's data.

**Gate:** `ruff check . && ruff format --check . && pytest`

## 4. `[workforce] Give report and next stable JSON output`

### What to build

Add `--format json` to `hand-script report` and `hand-script next`. Serialize the same computed
model used by the HTML/text view, with a documented schema identifier, ISO dates, stable key and
list ordering, explicit empty arrays, and no presentation-only HTML. Keep existing output as the
default.

### Why

The README calls the progress report "read-only" and says `next` chooses what to "start, review
and drill, from the log". Stable structured output lets learners back up summaries and connect
those recommendations to their own calendar or notebook tooling without scraping HTML.

### Done when

- both commands expose every fact and recommendation shown by their existing view;
- JSON for the same date and log is byte-identical across runs;
- missing and empty logs work and are not created;
- invalid combinations of output flags receive a useful CLI error; and
- schema, examples, and parity tests are included.

### Rules

Compute results once and render two formats, preserve all current scheduling semantics, read the
log only through its public reader, and never include absolute local paths in deterministic
output.

**Gate:** `ruff check . && ruff format --check . && pytest`

## 5. `[workforce] Export the twelve-week study plan as an iCalendar file`

### What to build

Add an iCalendar output mode to `hand-script plan` that emits one all-day event per planned day,
including the script, activity, checkpoint status, and a short command hint. Implement RFC 5545
escaping and line folding in the standard library, give events deterministic UIDs, and expose a
calendar name without adding alarms.

### Why

The plan is described as a "dated 12-week study plan" with deterministic lessons and "a
checkpoint every seventh day". A calendar artifact makes that dated plan usable where learners
actually schedule practice while leaving all choices and timing under their control.

### Done when

- all 84 plan days appear exactly once with correct dates and checkpoint markers;
- output has valid CRLF lines, escaped text, folded long lines, stable UIDs, and no current
  timestamp that breaks determinism;
- tracks, stages, and start dates produce the same lesson sequence as HTML;
- the CLI writes a `.ics` file without changing existing plan outputs; and
- tests parse the emitted structure and cover non-ASCII names and long descriptions.

### Rules

Use no third-party runtime dependency, do not add notifications or assume a timezone, do not
send or publish the calendar, and keep source or passage text out of event descriptions.

**Gate:** `ruff check . && ruff format --check . && pytest`

## 6. `[workforce] Produce a deterministic zip bundle of the offline site`

### What to build

Add `hand-script site --zip PATH` to package the completed offline site into a deterministic ZIP
with relative POSIX paths, normalized timestamps and permissions, sorted members, and no parent
directory traversal. Include a SHA-256 manifest inside the archive and verify it in tests, for
both ordinary and `--fonts` builds.

### Why

The README promises a "static offline site ... in one folder" and release readiness depends on
making that learner-facing result easy to move between devices. A verified archive is the
smallest shippable form of the existing site and avoids asking learners to reconstruct a large
directory tree correctly.

### Done when

- two builds from identical inputs are byte-for-byte equal;
- every site file appears once and the internal manifest verifies every payload member;
- archive names cannot be absolute, contain `..`, or escape the chosen root;
- an existing destination is not silently replaced without an explicit overwrite option; and
- tests cover plain, font-bundled, Unicode-name, tamper, and overwrite cases.

### Rules

Use `zipfile` from the standard library, keep the unpacked site behavior unchanged, never fetch
fonts implicitly, and include only files generated into the requested site directory.

**Gate:** `ruff check . && ruff format --check . && pytest`

## 7. `[workforce] Make generated HTML accessible by language and writing direction`

### What to build

Audit every HTML generator and add the correct document language, per-run `lang` attributes for
non-English script content, and `dir=rtl`/`dir=ltr` at the narrowest correct container. Add a
shared descriptive title pattern, a skip link where site navigation precedes content, and text
alternatives or accessible names for instructional SVG diagrams. Add a stdlib structural audit
that runs over every page made by `site`.

### Why

The workbench generates material for 28 alphabet files, including "right-aligned `abjad-rtl`"
pages, and the site is the primary learner-facing index. Correct language and direction metadata
lets browsers and assistive technology pronounce and navigate the multilingual material instead
of inferring from glyph shape.

### Done when

- every generated document has a nonempty unique title and an English document language;
- Arabic, Persian, Hebrew, and Syriac runs carry correct direction without reversing controls;
- instructional SVGs have useful accessible names while decorative SVGs are hidden;
- keyboard users can bypass repeated site navigation; and
- all generated pages pass the new audit at A4 and US Letter without changing print layout.

### Rules

Do not alter source passages or transliterations, do not rely on JavaScript for semantics, keep
print output deterministic, and centralize audit rules rather than duplicating assertions per
generator.

**Gate:** `ruff check . && ruff format --check . && pytest`

## 8. `[workforce] Add shell completion generation for the hand-script CLI`

### What to build

Add `hand-script completion bash|zsh|fish` that emits a completion script derived from the CLI's
actual parser. Complete subcommands and static option choices (paper sizes, sequencing tracks,
stages, script IDs, and output formats) while leaving paths to each shell's native file
completion. Document per-user installation and a one-session trial that requires no root access.

### Why

The README's command table now spans the full learning loop and many generators, while the
getting-started guide asks a new learner to run those commands directly. Discoverable completion
reduces mistyped script IDs and options without changing any learning content or command default.

### Done when

- Bash, Zsh, and Fish scripts are deterministic and contain every public subcommand;
- completions for parser choices stay in sync automatically when choices change;
- hidden/internal parser details and deprecated aliases are not suggested;
- generation works from an installed wheel and writes only to stdout; and
- tests check each shell's syntax shape, command coverage, choice coverage, and CLI errors.

### Rules

Add no shell-framework or Python runtime dependency, never edit a user's shell configuration,
derive values from authoritative registries/parser choices, and keep installation opt-in.

**Gate:** `ruff check . && ruff format --check . && pytest`

## Owner-only next actions

1. Choose the repository's licence; the project metadata explicitly leaves that decision pending.
2. After the worker fixes and this queue land, approve the release commit, create the version tag,
   and publish the artifacts under the owner's account.
3. Supply or approve authoritative numbered-stroke sources for Phoenician, Tifinagh, and Cherokee
   if those deliberately open coverage gaps should be closed.
