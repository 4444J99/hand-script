# AGENTS.md

Rules for any agent or worker changing this repository. Read this file, then
[README.md](README.md), before you start. `CLAUDE.md` points here.

## Set up and the gate

```bash
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
```

The gate every change must pass (CI runs the same checks):

```bash
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/mypy src/hand_script tools
.venv/bin/pytest
```

One command runs the four gate commands above in order and stops at the first failure
(`--glyphs` and `--browser` add the extra checks below, each skipping with a message when
the fonts or a browser are missing):

```bash
.venv/bin/python tools/gate.py [--glyphs] [--browser]
```

If you touch fonts or glyph code, also run the glyph check (it needs the open-licence
faces; see README, "Verification"):

```bash
.venv/bin/hand-script fonts --fetch
.venv/bin/hand-script glyphs
```

If you touch the site's index, inline script or print CSS, also run the browser smoke
check (`.venv/bin/playwright install chromium` once, then
`.venv/bin/pytest -n 0 tests/test_site_browser.py`; it skips when no browser is installed).

`pytest` runs in parallel (`-n auto`); use `.venv/bin/pytest -n 0` for one process or
`--pdb`. `tests/test_packaging.py` and `tests/test_release_candidate.py` need `hatchling`
(in the `dev` extra).

## Layout

- `src/hand_script/`: the package; `cli.py` holds the parser and every subcommand.
- `src/hand_script/data/*.json`: the packaged data (alphabet data files, registries,
  fonts, licences in `data/licenses/`).
- `tests/`: pytest suite, one file per area.
- `tools/`: scripts that are not part of the package (the release candidate build).
- `sheets/`: committed, byte-deterministic HTML generated from the data. Tests compare it
  with the generators' output, so regenerate it (README, "sheets/") when data or
  templates change; never edit it by hand.
- `docs/`: `alphabet-data-schema.md`, `COVERAGE.md`, `GLYPHS.md`, `GETTING-STARTED.md`.
- Git-ignored, generated on demand: `site/`, `workbooks/`, `reports/`, `candidate/`,
  `transliteration/`, `fonts/`, `.venv/`.

## Data files

- Every alphabet data file follows `docs/alphabet-data-schema.md`; unknown keys fail the
  tests. Validate with `hand_script.alphabet_schema.validate` (run by
  `tests/test_data_quality.py`).
- Every letter, passage and claim is cited to a source the file names. Do not add an
  uncited letter, reading or translation.
- Do not put poem or passage text in code comments, issues or PR text beyond what the
  data files already hold.
- `dependencies = []` in `pyproject.toml` stays empty: no new runtime dependencies.

## Agent work and the owner's steps

Agents do the work an issue asks, completely: no stubs, no TODOs.

Only the owner takes these (README, "The owner's steps"): choosing a licence, dating a
version's section in `CHANGELOG.md`, tagging a release (`v0.1.0`), publishing, posting,
translations, and confirming a line of a poem. If a task needs one, say so in the PR and
stop short of it.

## Review rules

- A pull request is never merged on its author's word. It merges only after another
  vendor's review of the current head commit has no unresolved findings (Codex for
  Claude's PRs, Claude or CodeRabbit for `codex/` branches).
- Fix review findings on the pull request's own branch. Do not open a second PR for the
  same change set.
- Before starting, check that open and recently closed issues and PRs do not already
  cover the work, and do not duplicate a fix that is on `main`.
- Never merge a PR marked do-not-merge, diagnostic or WIP.
- Read the issue in full; the gate it names must pass, and the PR body says
  `Closes #N` and lists what you verified.

## CHANGELOG convention

Add an entry under `## [Unreleased]` in `CHANGELOG.md`, in the matching subsection
(`Added`, `Changed`, `Fixed`), ending with the pull request number in parentheses, for
example `(#141)`. Do not date a version's section.
