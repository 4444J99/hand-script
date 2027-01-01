# Changelog

All notable changes to hand-script are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html). Each item names the
pull request that brought it in.

## [Unreleased]

### Added

- Terminal comparisons include each script’s digital exemplar, print reference and practice guidance. (#297)

- `hand-script concept-sheet --script ID` renders one script's roots and words: its opening passages from `lexical_network.json`, then every concept word written in the script, listed under a root only where the network's edges record descent. No new data. (#286)
- `scripts.json` adds two supplemental sequencing tracks (`additional-scripts-a` and `additional-scripts-b`) so every complete non-baseline script appears in active 12-week plan weeks without interference collisions, and `tests/test_manifest_and_registries.py` fails on missing, duplicate or orphan `study_resources.json` rows, complete scripts absent from active plan weeks, or plan weeks exceeding interference rules (#281, #283).
- `tests/test_doc_links.py` and `tools/doc_links.py`: check every relative link in README.md, CONTRIBUTING.md, SECURITY.md, AGENTS.md, CHANGELOG.md and docs/*.md and fail on a link whose target file is missing or whose #anchor names no heading of the target page; external links are skipped and nothing touches the network, and the fixtures prove each failure kind is detected; pages are read with markdown-it-py and footnotes with mdit-py-plugins, both added to the `dev` extra and pinned (#280).
- `copying_exercises.json` (`hand-script.copying-exercises/1`, `src/hand_script/copying.py`): one entry for each of the 10 registry languages with no opening passage in `lexical_network.json`: all ten now carry a passage copied verbatim from a named public-domain edition with its URL (Beowulf 1-2 from Wyatt 1894, Canterbury Tales General Prologue 1-2 from Skeat 1894, Kalevala 1.1-2 from the 1849 edition, and the Kojiki opening read from the page image of the 1915 Yūhōdō Bunko edition, and Puṟanāṉūṟu 192.1 read from the page image of Cāminātaiyar's 1894 edition, and Genesis 1:1 in Ge'ez read from the page image of Dillmann's 1853 edition, and the Classical Nahuatl hymn of Huitzilopochtli read from the page image of Brinton's 1890 edition, and the first stanza of the Swahili Utenzi wa Shufaka read from the page image of Büttner's 1894 anthology, and the opening clause of the Classical Malay Hikayat Raja-Raja Pasai read from the page image of the 1914 romanised printing, and the first quatrain of a Turkish koşma by Erzurumlu Emrah read from the page image of Köprülü's 1929 book) and join `opening_passages.practice.html`; an entry with no citable source records why instead. `tests/test_copying.py` fails when a language has neither a passage nor a reason, or a passage lacks its edition, URL or public-domain status (#276).
- Turkish has a passage to copy, four lines of a koşma by Erzurumlu Emrah read from the page image of Köprülü's 1929 Istanbul book; no language carries only a reason now (#294).
- Opening-passages sheet: a passage too long for one ruled line is traced over further lines, broken between words, so the guided trace is no longer cut off at the right edge (#294).
- Classical Malay has a passage to copy, the opening clause of the Hikayat Raja-Raja Pasai read from the page image of the 1914 romanised printing in the Journal of the Straits Branch of the Royal Asiatic Society; one language still carries only a reason (#293).
- Swahili has a passage to copy, the first stanza of the Utenzi wa Shufaka read from the page image of Büttner's 1894 anthology; two languages still carry only a reason (#291, #292).
- Classical Nahuatl has a passage to copy, the first clause of the hymn of Huitzilopochtli read from the page image of Brinton's 1890 edition of Sahagún's Nahuatl text; three languages still carry only a reason (#290).
- Ge'ez has a passage to copy, Genesis 1:1 read from the page image of Dillmann's 1853 edition; the Ge'ez founding text gains the opening preposition the same page shows it had dropped, and is marked collated (#289).
- `hand-script stills [SCRIPT...] [--out DIR]` (`src/hand_script/stills.py`) renders one 1080 x 1350 PNG practice-sheet still for every script `coverage` marks complete (25 today) into `DIR` (default `stills/`), with `stills-manifest.json` naming each script, file, size, the cited source and edition, and the image's sha256. Each still shows only data the alphabet file already holds: six letters (the first with a short formation note) with both practice forms, name, sound and the whole formation note, and the source and edition of its first copy line; a script whose data names no source is skipped. Headless Chromium runs with its own throwaway profile and draws with the registered faces from `fonts/` (`--font-dir`; a missing face is an error naming `hand-script fonts --fetch`), so the picture does not depend on system fonts; `tests/test_stills.py` checks the PNG size, the manifest, hashes and byte-identical re-renders on three scripts (#278).
- `hand-script verify-site --url BASE [--json]` (`site_verify.verify_published`) checks the published site read-only: it fetches `site-manifest.json` and the listed files (stdlib `urllib`, sequential, at most 2000 files of 32 MiB each, 15 s per request), reports `missing` and `changed` files against the published manifest and `behind` for any difference from a fresh local build for the manifest's date (version, unpublished, retired or different pages); `tests/test_verify_site.py` uses a local `http.server` fixture, no network (#277); a site published with bundled fonts is compared with a local build that bundles the faces (`--font-dir`), or reported `not-compared` when they are missing, and an interrupted download is an `unreachable` problem.
- `tests/test_cli_errors.py` builds its cases from the parser, so a new subcommand or option is covered automatically: for each subcommand argument of those kinds (a script, hand, family, language, cluster, relation, track, stage or similar name; an input file or folder, except `verify-site`'s folder, which reports problems in its own format; an output path; an integer, except `--seed`) it runs an unknown name, a missing input, an output path that cannot be created and an out-of-range number, and asserts a non-zero exit, one `error:` line on stderr that names the bad value (and the valid choices for a name, the range for a number) and no traceback; with `--json` the error is also printed on stdout as `{"schema": 1, "error": ...}` (#272).
- `hand-script cheatsheet SCRIPT [--paper a4|letter] [-o FILE]` (`src/hand_script/cheatsheet.py`) writes a one-page, byte-deterministic cheat sheet for all 28 alphabet files from existing data only: the letter grid (name, transliteration, stroke count), the `joining.json` summary, the numeral signs and the confusable sets, with their sources; scripts with more than 60 letters (Cherokee, Hanzi, Kangxi radicals) print the first 60 and name the omitted count and `hand-script cards`. `site` writes `ID-cheatsheet.html` for every script, so the index, contents pages and manifest (`verify-site`) include it; `tests/test_cheatsheet.py` checks `paper.audit` on both papers, field values against the data, RTL order and the site (#269).
- `tools/gate.py [--glyphs] [--browser]` runs the four gate commands of AGENTS.md in order with the current interpreter, stops at the first failure with its output and exit status, and adds the glyph check and the Chromium smoke test on request (each skipped with a message when the fonts or a browser are missing); `tests/test_gate.py` stubs the commands to check order, early stop and exit codes, and that AGENTS.md and CONTRIBUTING.md document it (#268).
- `hand-script log undo [--file PATH] [--dry-run] [--json]` (`log.undo`) removes the last sitting from the practice log after printing it: it refuses a damaged log (the `log check` rules), writes the old bytes to a timestamped `.bak` beside the log, and replaces the log atomically; `tests/test_log_undo.py` covers a normal undo, an empty log, a damaged log, `--dry-run` and the backup bytes (#267).
- `hand-script cards SCRIPT [--paper a4|letter] [-o FILE]` (`src/hand_script/cards.py`) writes printable letter flashcards from the alphabet data file for all 28 files, with no new data: front the letter, back its name, transliteration, sound and formation note, 8 cards per page with fronts and backs alternating so one duplex print (flip on the long edge) puts each back behind its front, the back columns mirrored and a right-to-left script's fronts filled from the right; the pages pass `paper.audit` at A4 and US Letter and `tests/test_cards.py` checks that each front and back land in matching cells on both papers, Arabic and Hebrew included (#266).
- `hand-script paper SCRIPT [--lines N] [--paper a4|letter] [-o FILE]` (`src/hand_script/blank_paper.py`) writes one byte-deterministic page of blank ruled paper in the ruling geometry `scripts.json` records for the script (`four-line`, `abjad-rtl`, `head-line`, `square-grid`), for all 23 writing systems, with no model text and a right-to-left page for `abjad-rtl`; it passes `paper.audit` at A4 and US Letter and exits 2 on an unknown script or a line count that does not fit one page; `compare.resolve_script_id` is the shared id lookup (#264, #265).
- `hand-script log streak` prints the current and longest run of consecutive practice days, the days practised in the last 7 and 28, and the gap since the last entry, computed from the existing log with the same date rules as `log summary`; `--json` emits the same figures sorted and keyed (`log.py.streak_report`, `log.format_streak`) (#253).
- `hand-script report` now prints and renders a practice card: the streak figures, the last entry and its gap, plus today's next review items drawn from `review`; tests cover an empty log, one day, a gap, a run across a month boundary, a run across a DST boundary, duplicate same-day entries, `--json` schema and byte-determinism of the card (`tests/test_log_streak.py`) (#253).

- Georgian now has computed confusable sets (დ / ღ, მ / ძ, თ / ო) from its Mkhedruli stroke paths at a calibrated limit of 2 (`confusables.LINED_LIMITS`); the registry records that no taught set was verified for Georgian or Cherokee, `confusables --json` carries an `audit` note, and Cherokee's sheets state their audit outcome; `tests/test_confusables_audit.py` covers both (#252).
- `hand-script founding [--audit] [--language ID] [--json] [--strict]` and `hand_script.founding.audit()` report, for every pathway in `languages.json`, the work, edition and its status, public-domain status, verification and note, whether a passage exists and its word count, with counts of certain and needs-verification entries and coverage gaps (exit 1 on a coverage gap; `--strict` also exits 1 while any entry needs verification). The nine unverified entries in `founding_texts.json` stay `needs-verification`: none of their printed witnesses could be consulted, and each note now names the witness still to check (#251).
- `hand-script site` now writes `concepts-index.html`, a printable landing sheet of the 25 cross-script concept clusters (scripts spanned and edge counts by relation type), beside the 25 `concept-<id>.html` sheets; it is in the index's find list and on every spanned script's contents page, and `tests/test_concepts_site.py` checks it, the links and the A4 and US Letter print audit (#250).
- `hand-script compare ID ID...` (`src/hand_script/compare.py`) puts two or more scripts side by side (catalog or alphabet-file IDs; exit 2 on an unknown script or fewer than two): typology, direction, vowels, case, joining and ruling, the interference warnings, every look-alike pair with how to tell it apart, and the concept clusters of the lexical network that reach the scripts. Text on stdout or `--json`; `--out FILE --paper a4|letter` writes a deterministic offline sheet with ruled trace cells for each look-alike pair (#249).
- The 2026-11-16 plan file now records the shipped gloss, stroke-order, source-audit and study-resource slices instead of a stale "Next slice (open)" line, and states what is still open (Phoenician, Cherokee and Tifinagh stroke orders, learner progress tooling, the owner's launch steps); `tests/test_plan.py` fails when the plan says a script lacks a feature that `hand_script.coverage` reports as complete (#239).
- `hand-script resources` now lists each script's local printable sheets (letters, copy lines, conventions, answer key, rubric, forms/joining/marks where present, exemplar glyph sheet, and the generated A4/Letter workbooks) beside its digital exemplar and paper source, and `resources --check [--json] [--sheets-dir DIR]` exits nonzero unless every script is paired, every alphabet data file maps to a script and every committed sheet exists (#238).
- `log import` without `--overwrite` now publishes atomically even where hard links are unavailable: the staged file is renamed into place with a non-replacing rename (`renameat2` `RENAME_NOREPLACE` on Linux, `renamex_np` `RENAME_EXCL` on macOS via `ctypes`, `os.rename` on Windows), so a reader never sees an empty or partial destination; the exclusive-create copy remains only where no such rename exists (#242).
- `docs/COVERAGE.md` "Left open, and why" now records the Tifinagh stroke-order source audit (no per-letter order verified, none drawn), and `tests/test_coverage.py` fails when a script that `coverage.render_block()` lists as incomplete is not named there (#241).
- `tools/publish_pages.py` (`--check` read-only preflight over `.github/workflows/pages.yml`,
  `tools/release_check.py`, `main` CI runs and `repos/{repo}/pages`; `--enable` to configure
  workflow mode, dispatch `pages.yml` on `main` and verify live SHA-256 digests against
  `site-manifest.json`), documented in `docs/LAUNCH.md` and covered by
  `tests/test_publish_pages.py` (#240).
- `tests/test_site_browser.py` prints a fixed sample (a contents page, and for Arabic, Devanagari and Tibetan a letter sheet, a copy-lines sheet and the workbook) to PDF in Chromium at A4 and US Letter and checks page counts against the generator's (or `tests/fixtures/print-page-counts.json`), blank pages and clipped text (#235).
- The mypy type gate now also checks `tools/` (`.venv/bin/mypy src/hand_script tools`; `ruff` already covers it), with per-file overrides in `[tool.mypy]` only with a stated reason: `AGENTS.md`, README "Verification" and the CI `test` job name the new command, and `tests/test_agent_docs.py` fails when AGENTS.md and ci.yml name different targets (#223).
- `CONTRIBUTING.md`, `SECURITY.md`, issue forms (bug, data correction with a mandatory source, new script) and a pull request template; `tests/test_community_files.py` checks them against README and AGENTS.md (#232).
- `hand-script verify-site DIR [--json]` and a `site-manifest.json` that `hand-script site`
  now writes (and `--zip` includes): an offline check of a site folder for missing, changed
  and unlisted files, broken or outside-the-folder links and network references (#230).
- A `portable` CI job runs the checksum, practice-log and site-zip tests plus the wheel smoke
  check on `macos-latest` and `windows-latest` (newest supported Python); the `policy` job
  now also outputs `newest` (#221).
- `.github/workflows/release.yml`: a manual-only (`workflow_dispatch`, input `tag`) workflow
  that builds the candidate, runs `tools/checksums.py verify` and
  `tools/release_check.py --candidate`, writes the notes with `tools/release_notes.py` and
  creates a draft GitHub release with the wheel, sdist, site zip and a `SHA256SUMS` of
  them. It never publishes or pushes a tag, refuses a tag that is not `v` plus the package
  version or already exists, gives `contents: write` to its one job, and pins every action
  by commit SHA. `docs/LAUNCH.md` documents it and `tests/test_workflow_pins.py` checks its
  triggers, permissions, pins and step order (#228).
- `tools/release_notes.py VERSION [--changelog PATH]`: a stdlib-only, byte-deterministic
  builder of the GitHub release body (a fixed header naming the version and the wheel, sdist,
  `hand-script-site.zip` and `SHA256SUMS`, then the `## [VERSION]` section of `CHANGELOG.md`,
  or `## [Unreleased]` while the version is undated); it exits nonzero when the section is
  missing or empty. `docs/LAUNCH.md` and README "Releasing" use it with
  `gh release create --notes-file`, and `tests/test_release_notes.py` covers it (#227).
- Python support policy `.github/python-support.json` (one source for the supported versions),
  a CI `compat` job that builds the wheel and sdist once and installs both offline on every
  supported interpreter, running `tools/python_support.py smoke` (`--version`, `doctor --json`,
  registry validation, deterministic sheet generation) from outside the checkout with
  failures labelled build, install, metadata or runtime, and `tests/test_python_support.py`,
  which fails when `requires-python`, the Ruff/Mypy targets, the README and the workflow
  matrix drift apart (#217).
- `tools/checksums.py write DIR [FILE ...]` / `verify DIR`: a stdlib writer and verifier for
  `SHA256SUMS` that behaves the same on Linux, macOS and Windows (sorted POSIX paths, UTF-8,
  `\n` ends, binary hashing; rejects duplicates, traversal, links and malformed lines, and
  names every bad file). The release-candidate build and check, both workflows, README and
  `docs/LAUNCH.md` use it instead of `sha256sum` (#216).
- `tools/release_check.py --candidate DIR [--date YYYY-MM-DD]`: a read-only validator for
  the candidate folder (file names and versions, archive readability, traversal, duplicate
  and link members, `SHA256SUMS` completeness and digests, wheel/sdist metadata, the site's
  `index.html` and `fonts/OFL.txt`, stale generated dates); README and `docs/LAUNCH.md`
  use it in their release steps, and the default source-only mode is unchanged (#215).
- A hermetic browser smoke check of the generated site (`tests/test_site_browser.py`, headless
  Chromium over `file:`): the search box, each of the four Find-a-sheet filters and clearing
  them, a URL-hash deep link, a contents-page link, the Print controls hidden in print media,
  and failure on any HTTP(S) request or read outside the site folder; broken-script and leak
  fault cases prove it fails clearly. `playwright` is pinned in the `dev` extra and
  `.github/constraints.txt` (test tooling only, no runtime dependency); a `browser` job in
  the `ci` and `release-candidate` workflows caches the pinned browser (#213).

- The release-candidate artifact now contains the deterministic source distribution and
  `hand-script-site.zip` beside the wheel and expanded site; its single `SHA256SUMS`
  covers all three publishable archives and every expanded site file (#204).

- The manual, main-only GitHub Pages workflow caches the registered faces, fetches them
  only on a cache miss with their pinned URLs and SHA-256 checks, and builds the deployed
  site with `--fonts`, so its local CSS, every named face and `fonts/OFL.txt` travel in the
  Pages artifact (#197).

- `hand-script log merge A.jsonl B.jsonl -o OUT.jsonl` joins two practice logs, validating both
  as every log command does, dropping records identical in every field, ordering by date and
  then first appearance, refusing an existing `OUT` without `--overwrite`, and printing the
  records from each side and the duplicates; `hand-script log check` is a read-only check that
  lists each malformed line, unknown script ID, impossible date and out-of-order date with its
  line number, exits 1 if any (`--json` supported). The log format is unchanged (#194)
- A static type check gate: `mypy` in the `dev` extra, a `[tool.mypy]` section (Python 3.11,
  `strict`, `warn_unused_ignores`, `check_untyped_defs`), a `Type check` step in the CI `test`
  job, and the command in the README "Verification" section, the release gate and
  `AGENTS.md`. `mypy src/hand_script` exits 0; the annotations and narrowing it asked for
  change no behaviour (#193)

- `--json` for `log summary` (with `--date`, so streaks need no wall clock) and `review` (the
  prompts and answers of each day). The JSON of `report`, `next`, `today`, `plan`, `doctor`
  and `check-log` is now one UTF-8 document with sorted keys and a `schema` integer, and
  `tests/test_cli_json.py` runs each on a fixture log for valid JSON, the `schema` field,
  identical output on two runs and an unchanged text form (#192)
- `tests/test_page_audit.py` audits every page the site builds and the packet, report, next,
  review and today pages with `html.parser`: `<html lang>`, a non-empty title, a viewport
  meta, exactly one `<h1>`, heading levels that never skip down, balanced and nested tags,
  a `<title>` in every `<svg role="img">`, `alt` on every `<img>`, unique ids, and no network
  reference in `src`, `<link href>` or CSS `url()`/`@import`; a failure names the page, rule
  and element. The generators it flagged are fixed: a viewport meta on every page (the sheets,
  workbooks, packets, reports, review and today pages lacked one), titles on the ruling,
  family-tree, hand-sheet and stroke SVGs, and one `<h1>` per document (the workbook cover,
  the first review day, today's front page, the plan and the typology atlas; later page
  titles are `<h2>`); committed `sheets/` regenerated (#191).
- `docs/LAUNCH.md` (how the owner publishes the offline site, attaches the candidate's
  wheel, sdist, `SHA256SUMS` and site zip to a release, what the site holds and what a
  first visitor sees, and the owner's decisions before announcing) and
  `.github/workflows/pages.yml` (`workflow_dispatch` only, builds the candidate with
  `tools/release_candidate.py` and deploys the site with the official Pages actions pinned
  by commit SHA; Pages is not enabled and it has not run). `tests/test_launch.py` checks
  every command in the guide, its site figures against the generated site, and the
  workflow's triggers, permissions and pins (#190).
- `tools/release_check.py` (stdlib only): one command that exits 0 only when everything an
  agent can do for the release is done (wheel version equals `__version__`; the
  `[Unreleased]` changelog items each cite a PR, none is empty, sections in Keep a
  Changelog order; README "Releasing" lists the owner's steps; wheel and sdist pass the
  packaging allowlist, now shared with `tests/test_packaging.py`; the coverage block is
  current) and always prints the owner-only steps left, with the licence reported as
  pending rather than as a failure. `tests/test_release_check.py` covers it (#188).
- `tests/test_cli_docs.py` keeps the manual and the parser together: every public
  subcommand (hidden, deprecated and alias entries excluded, as `completion.py` does) must
  be named in README.md or docs/, and every `hand-script ...` line in a fenced shell block
  of those files must parse with the real parser (parsed, never run). A failure names the
  file, line and command. The first run found no drift (#186).

- `AGENTS.md` (the gate, layout, data-file rules, the owner's steps, review rules and the
  changelog convention) and a one-line `CLAUDE.md` pointing to it; `tests/test_agent_docs.py`
  fails if a command in a fenced block of AGENTS.md names a `hand-script` subcommand the
  parser lacks, or if CLAUDE.md does not point to AGENTS.md (#185).
- Lossless, deterministic CSV backups for the append-only practice log, with explicit
  export and atomic, validated import commands that refuse accidental overwrites (#141).
  An `omitted` column keeps absent `focus`/`note` apart from empty ones, imports keep the
  `log add` key order, notes of any length restore, and a missing source or a directory
  destination is an `error:` with exit 2 rather than a traceback. An unreadable source
  log on export is an `error:` too, export to stdout writes bytes with no newline
  translation, imports keep `log add`'s newline policy, and an import without
  `--overwrite` publishes with a no-clobber hard link, so a destination created while
  the import runs is never replaced.
- `hand-script completion bash|zsh|fish` prints a tab-completion script to stdout,
  generated from the CLI's parser (every public subcommand and option, every
  `choices` list) and the packaged registries (script IDs, alphabet-data IDs,
  tracks, stages, hands, families, concepts); hidden and deprecated parser entries
  and aliases are left out, paths go to the shell's file completion, and nothing is
  installed. README, "Shell completion", gives a one-session trial and per-user
  installation (#146).
- A release candidate built in CI: `.github/workflows/release-candidate.yml` runs on
  every push to `main` and on manual dispatch, builds the wheel and the offline site
  (dated from the commit) with `tools/release_candidate.py`, writes `SHA256SUMS` over
  both, fails if the wheel's version is not `hand_script.__version__`, and uploads all
  three as one workflow artifact; nothing is published, tagged or released (#145).
- Deterministic iCalendar output for all 84 days of `hand-script plan`, with all-day
  lessons, weekly checkpoints, RFC 5545 escaping and folding, stable event UIDs, and
  a required ``DTSTAMP`` fixed to the plan start at 00:00:00 UTC. Calendar output,
  including redirected stdout, is written as UTF-8 without newline translation so
  Windows keeps the required CRLF (#143).
- A tested wheel: `tests/test_packaging.py` builds the wheel with hatchling, checks that
  every data file and licence is in it, that the `hand-script` console script is declared
  and that its version is the package's, then installs it into a fresh virtual environment
  and runs `--version`, `sheets` and `reading all` outside the repository (#115).
- This changelog and a "Releasing" section in the README (#115).
- `docs/INSTALLING-A-RELEASE.md` and `tests/test_release_install_guide.py`: a tested,
  offline path from a downloaded wheel to a first printable sheet — fresh virtual
  environment, no index, no dependencies, every documented command run and executed
  outside the repository, Windows equivalents, nothing written or observed written outside the learner's directory, no fonts
  downloaded; linked from README and `docs/GETTING-STARTED.md` (#199).
- `hand-script site` gains an accessible screen style: `prefers-color-scheme: dark` on the index and every sheet (never applied in print), a visible `:focus-visible` outline, and a skip-to-content link on the index; `tests/test_page_audit.py` checks print keeps light output and WCAG AA contrast in both schemes, and `tests/test_site_browser.py` verifies the dark style, focus outline and skip link headless (#273).

### Changed

- `docs/LAUNCH.md` and `.github/workflows/pages.yml` now say GitHub Pages is enabled
  (source: GitHub Actions): run 48033605952 deployed the site on 2026-12-08 from main
  1f37f25 and https://4444j99.github.io/hand-script/ answers 200. Refresh is a manual
  workflow dispatch only, never on push, tag or release, and the guide explains how to
  take the site down; `tests/test_launch.py` covers the text (#274).
- All three workflows now pin every action by full commit SHA with a version comment, and
  install Python packages only at exact versions from `.github/constraints.txt` (exported
  as `PIP_CONSTRAINT` and `PIP_BUILD_CONSTRAINT`, so build backends are fixed too); `tests/test_workflow_pins.py`
  enforces this and documents the update procedure (#209).

- The version has one source, `hand_script.__version__`; `pyproject.toml` reads it through
  hatch's dynamic version, and `hatchling` is part of the `dev` extra (#115).
- The test gate runs in under four minutes on four cores instead of about seventeen:
  `tests/conftest.py` computes the site's pages once per test process, and `pytest` runs
  on one pytest-xdist worker per core (`-n auto --dist loadscope`); no test is dropped,
  skipped or loosened (#116).

### Fixed
- Persian letter sheet and answer key (`persian.json`) now state that three dots replace the single dot for پ and چ (below) and ژ (above), instead of `+ 3 dots` (#296).
- The Turkish passage's edition note cites leaf n24 of the scan, the position that shows printed page 19 (it gave n25, which shows page 20); the text and page number were already right (#295).
- Bad input now ends every subcommand with exit 2 and a one-line `error:` message on stderr instead of a traceback or a message on stdout: an unknown script, track, cluster, stage, language, family, relation or `log add` script (the message lists the valid ones), a missing input file or folder named with `--repo-root`, `--sheets-dir`, `--sources-json` or as an argument (a missing practice log named with `--file` or `--log` stays an empty log for the reading commands; `log check` and `log undo` report it themselves, `log undo` with exit 1), an output path that cannot be created (`site` checks it before the long build), and an out-of-range integer (`--rows`, `--boxes`, `--days`, `--cap`, `--focus`, `--sets`, `--tier`, `--minutes`, `--characters`, `--lines`), which used to be accepted and could run for minutes or exhaust memory (#272).

- Workbook drill rows grow to fit a long name and sound and practice cells are 22 pt so clusters fit; workbook letter tiles wrap long names and sounds (and the tile row grows by the wrapped lines) instead of cutting them off with an ellipsis; a long source line on a copy page wraps to two lines, and a long cover glyph row shows each letter's first form (#235).
- `build_plan` and `next_step` cap active scripts at the number of weekly copy days, so a
  seventh script is never started with no day to copy letters or a passage (#147).
- `hand-sheet --paper letter` writes a Letter `@page` rule, paginates practice rows to the
  page with room for the heading, and prints the letter labels and passage text as neutral
  labels, never copying models (#147).
- A trailing jamo after a precomposed Hangul syllable stays in that square-grid cell (#147).

## [0.1.0] - unreleased

The first version. Its date is set when the owner releases it.

### Foundation

- Workbench: writing-system registry and sequencing tracks, interference check, Unicode
  inspection, comparative language map, linguistics canon, typed lexical network,
  six-step notebook practice plan, rendering-record gate, SHA-256 manifest of preserved
  files, glyph and practice sheets and the comparative atlas, with the `hand-script`
  console script (#1).
- Project plan and the first printable Greek and Hebrew practice sheets (#2).
- Planning notes: the PR and issue evolution report (#7); generated sheets are not
  committed (#13).

### Alphabet data and practice sheets

- Arabic, Devanagari and Hiragana sheets (#4).
- Latin, with copy lines from the founding texts (#11).
- Old English insular letters (#12).
- Persian (#14).
- Cyrillic, Katakana and the 214 Kangxi radicals (#19).
- Devanagari conjuncts and vowel signs, Arabic positional forms and Hebrew niqqud: the
  `forms` tables and their drills (#24).
- Hangul, Georgian, Armenian, Ge'ez and the first 100 Hanzi (#26).
- Bengali, Tamil, Thai, Tibetan and the Cherokee syllabary (#30).
- Phoenician, Elder Futhark, Ogham, Coptic and Syriac, with the family tree of the
  alphabet (#31).
- Corrections to the Cherokee copy line and the Thai live/dead syllable rule (#33).
- Italian: accented vowels, conventions, reading passages and its italic-hand link (#104).
- The remaining non-stroke coverage gaps: Old English joining, the Masnavi edition and
  Tifinagh (#107).

### Data quality and coverage

- Data-quality suite and a schema for every alphabet file (#45).
- Second data-quality pass: cited standard inventories, complete numerals and
  punctuation, every letter drawn (#88).
- Per-script coverage list, kept identical to `docs/COVERAGE.md`, with the certain gaps
  filled (#61).

### Stroke-order diagrams

- Numbered SVG stroke-order diagrams on the letter sheets (#46).
- Devanagari, Bengali and Tamil (#99); all 107 Hanzi (#100); Greek, Latin, Cyrillic and
  Old English (#101); Hebrew, Arabic, Persian and Syriac (#105); Thai and Tibetan (#117);
  Elder Futhark, Ogham and Coptic, with Phoenician left open (#118); Armenian, Georgian
  and Ethiopic (#119); all 245 Kangxi radical entries (#120); Italian corsivo, with its
  joining data (#125).
- Cherokee recorded as open: no cited numbered-stroke source (#121).

### Practice log, packets and progress

- Append-only practice log with summaries and streaks (`log`) (#3).
- Weekly practice packet with a progress summary and graded drills (`packet`) (#5), and
  the answer key for its level-3 recall drills (#6, #19).
- Read-only progress report from the log (`report`) (#25).
- What to start, review and drill next, from the log (`next`) (#50).
- Today's page from the plan, the review queue and the log (`today`) (#75).
- Self-assessment rubric per script; its scores feed `report` and `next` (`rubric`,
  `log add --score`) (#73).

### Plans, daily pages and workbooks

- Daily copy-and-translate page (`daily`) (#18).
- Dated 12-week study plan (`plan`) (#37).
- Print-ready workbook per script for A4 and US Letter (`workbook`) (#38).
- Mixed-script review pages (`review --days N`) (#62).

### Reading, translation and vocabulary

- Glossed founding texts (#19).
- Three-stage gloss-it-yourself translation sheets (`translate`) (#49).
- Vocabulary from the founding texts: a word list per script (`vocab`) (#57).
- Reading passages: founding-text excerpts with a line-by-line gloss (`reading`) (#89).
- Transliteration both ways: graded drills from the founding texts (`transliterate`)
  (#67).

### Writing conventions and letter shapes

- Numerals, punctuation and dates in every script (`conventions`) (#41), with fixes to the
  Coptic era offsets and digit-by-digit CJK years (#43).
- Latin hands: italic, uncial, Carolingian, secretary and modern cursive (`hands`,
  `hand-sheet`) (#32).
- Cursive and connected forms: how letters join (`joining`) (#53).
- Marks above and below: every combining mark on every base, with a font check (`marks`)
  (#76).
- Confusable letters: tell-apart, minimal pairs and a log-weighted review per script
  (`confusables`) (#68).

### Cross-script layer and typology

- Founding texts, the 25-concept roots map, study resources and look-alike letters
  (`founding-texts`, `concept`, `resources`, `lookalikes`, `do-not-confuse`) (#23).
- Typology atlas: how each writing system works, as a printable comparison
  (`typology-atlas`) (#58).
- A sourced one-page history per script family (`family-history`) (#72).

### Printing, fonts and the static site

- Print quality: every sheet checked at US Letter and A4, and `--paper` on every sheet
  command (#54).
- Answer keys: a self-check sheet for every exercise (#66).
- Static offline site of every sheet (`site`) (#42), with an index to find any sheet by
  script, letter, exercise type or plan stage (#80) and its tag fixes (#84).
- Glyph check: every glyph on every sheet is drawn by a shippable, open-licence face
  (`glyphs`, `fonts`) (#81).
- The open-licence fonts bundled with the static site (`site --fonts`) (#102).

### Documentation and tests

- README usage aligned with the code (#8).
- Unit tests for the triage-corpus ranking (#9).
- Docstrings on every public function and class (#10).
- Getting-started guide for a new learner, every command tested (#106).

[Unreleased]: https://github.com/4444J99/hand-script/commits/main
[0.1.0]: https://github.com/4444J99/hand-script/commits/main
