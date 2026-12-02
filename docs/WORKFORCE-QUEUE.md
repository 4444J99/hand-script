# Workforce queue proposed by issue 128

This ledger records the eight self-contained issues selected for issue 128 after reviewing the
repository documentation, all open issues, and the titles of the last sixty merged pull requests
on 2026-12-02. It contains no source-text or poem excerpts. Each section was filed on GitHub as
an issue labelled `workforce`; the issue number is given under each title. The GitHub issue is
the authoritative copy; this file is the planner's record and may be deleted once they close.

## 1. `[workforce] Build and smoke-test the source distribution`

Filed as issue #139.

### What to build

Extend the packaging test and release documentation to build an sdist as well as the wheel,
inspect its contents, install it in a fresh virtual environment outside the checkout, and run
the console script against packaged data. Require reproducible sdist contents and fail when
required data, licences, the README, or package modules are absent.

### Why

README's "Releasing" section tests only the wheel ("the wheel is built from the working tree
with hatchling", "runs `--version`, `sheets greek` and `reading all` from a folder outside the
repository") and ends with the owner's step "publish the wheel". A source distribution is the
other standard release artifact; if one is published it should be as tested as the wheel.

### Done when

- the gate builds both wheel and sdist without network access after build requirements exist;
- a test inspects the sdist allowlist and rejects generated sheets, caches, logs, and fonts;
- a fresh environment installs the sdist and successfully runs `hand-script --help` plus one
  data-backed command; and
- `README.md` documents how to inspect both release artifacts.

### Rules

Keep one version source, include only redistributable repository files, do not choose or alter
the pending project licence, and use temporary directories rather than a learner's real log.

**Gate:** `.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/pytest` passes,
and `.venv/bin/hand-script glyphs` exits 0 (README, "Releasing", step 1).

## 2. `[workforce] Add a hand-script doctor command for installation diagnostics`

Filed as issue #140.

### What to build

Add `hand-script doctor`, a read-only diagnostic that reports the Python and package versions,
loads and validates every shipped registry, confirms that a temporary output directory can be
written, and reports bundled-font readiness separately. Give every check a stable name and an
OK/FAIL result, exit nonzero on required failures, and provide actionable repair text.

### Why

The README describes a workbench that "turns the surviving Perplexity Space and imported
ChatGPT archive into inspectable JSON registries, validators, and deterministic printable HTML
handwriting sheets", and several commands can otherwise fail late on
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

**Gate:** `.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/pytest` passes,
and `.venv/bin/hand-script glyphs` exits 0 (README, "Releasing", step 1).

## 3. `[workforce] Import and export practice logs as lossless CSV`

Filed as issue #141.

### What to build

Add explicit CLI subcommands that export the append-only JSONL practice log to CSV and import
that CSV into a new JSONL file. Define columns for every current entry field, including scores
and confused letters, with a documented encoding for nested values. Validate all imported rows
through the existing log validator and refuse to overwrite an existing destination unless the
user passes an explicit flag.

### Why

README's module list calls `log.py` an "Append-only JSONL practice log" and the project makes reports, plans, review, and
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

**Gate:** `.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/pytest` passes,
and `.venv/bin/hand-script glyphs` exits 0 (README, "Releasing", step 1).

## 4. `[workforce] Run the release gate's glyph check in CI with the open-licence faces`

Filed as issue #142.

### What to build

Add a job to `.github/workflows/ci.yml` that installs the package, fetches the registered
open-licence faces with `hand-script fonts --fetch` into a cached folder (an `actions/cache`
key derived from the font registry's file hashes, so a registry change refetches), and then runs
`hand-script glyphs` and the test modules that skip when the faces are absent
(`tests/test_glyphs.py`, `tests/test_marks.py`, `tests/test_getting_started.py`) with the faces
present, failing if any of those tests is skipped.

### Why

README's release gate (step 1 of "Releasing") requires that "`.venv/bin/hand-script glyphs`
exits 0", but CI runs only `ruff check .`, `ruff format --check .` and `pytest`, and without the
faces `pytest` skips the glyph and marks font checks ("faces not fetched (hand-script fonts
--fetch)"). Today the release gate's font half is verified only by hand.

### Done when

- the new job runs on pull requests and pushes to `main`, next to the existing test matrix;
- it fails when `hand-script glyphs` exits nonzero or when a face-dependent test is skipped;
- a second run with an unchanged registry restores the faces from cache rather than refetching;
- the existing jobs are unchanged and still need no network beyond package installation; and
- README's "Verification" section says what CI covers and what still needs a local run.

### Rules

Keep the faces out of the repository, use only the registry's own download URLs and hashes, pin
every action to a released major version, and do not weaken or skip any existing test.

## 5. `[workforce] Export the twelve-week study plan as an iCalendar file`

Filed as issue #143.

### What to build

Add an iCalendar output mode to `hand-script plan` that emits one all-day event per planned day,
including the script, activity, checkpoint status, and a short command hint. Implement RFC 5545
escaping and line folding in the standard library, give events deterministic UIDs, and expose a
calendar name without adding alarms.

### Why

README describes `plan.py` as a "Dated 12-week study plan" that "is deterministic from the start
date" and "sets a checkpoint every seventh day". A calendar artifact makes that dated plan usable where learners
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

**Gate:** `.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/pytest` passes,
and `.venv/bin/hand-script glyphs` exits 0 (README, "Releasing", step 1).

## 6. `[workforce] Produce a deterministic zip bundle of the offline site`

Filed as issue #144.

### What to build

Add `hand-script site --zip PATH` to package the completed offline site into a deterministic ZIP
with relative POSIX paths, normalized timestamps and permissions, sorted members, and no parent
directory traversal. Include a SHA-256 manifest inside the archive and verify it in tests, for
both ordinary and `--fonts` builds.

### Why

README describes `site.py` as a "Static offline site" and `site` as writing "every sheet,
workbook, daily page and reference chart into one folder", and release readiness depends on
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

**Gate:** `.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/pytest` passes,
and `.venv/bin/hand-script glyphs` exits 0 (README, "Releasing", step 1).

## 7. `[workforce] Build the release candidate wheel and offline site as CI artifacts`

Filed as issue #145.

### What to build

Add a workflow (a new file under `.github/workflows/`, so it does not conflict with task 4) that,
on every push to `main` and on manual dispatch, builds the wheel with hatchling, builds the
offline site with `hand-script site --out site --date <the commit date>`, writes a SHA-256 list of
both, and uploads the wheel, the site folder and the list as workflow artifacts.

### Why

README's "Releasing" section ends with owner steps that include "tag the release commit
(`v0.1.0`), and publish the wheel", and describes the wheel as built "from the working tree with
hatchling" and two builds as "byte-identical". Today the owner has to build locally to see the
artifact they would publish; a CI-built candidate from `main` lets them inspect exactly what
the tag will contain.

### Done when

- the workflow builds the wheel and the site from a clean checkout of the pushed commit;
- the site is dated from the commit, not the wall clock, so reruns produce identical files;
- the uploaded SHA-256 list matches the uploaded files, and the job fails if the wheel's
  version differs from `hand_script.__version__`;
- nothing is published, tagged or released; and
- README's "Releasing" section says where to download the candidate.

### Rules

Do not publish to any package index or create releases or tags, add no secrets, keep runtime
dependencies at none, and leave the existing `ci.yml` jobs unchanged.

## 8. `[workforce] Add shell completion generation for the hand-script CLI`

Filed as issue #146.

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

**Gate:** `.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/pytest` passes,
and `.venv/bin/hand-script glyphs` exits 0 (README, "Releasing", step 1).

## Owner-only next actions

1. Choose the repository's licence; the project metadata explicitly leaves that decision pending.
2. After the worker fixes and this queue land, approve the release commit, create the version tag,
   and publish the artifacts under the owner's account.
3. Supply or approve authoritative numbered-stroke sources for Phoenician, Tifinagh, and Cherokee
   if those deliberately open coverage gaps should be closed.
