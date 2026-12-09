# Contributing to hand-script

hand-script is an offline, standard-library handwriting-practice tool. Read
[README.md](README.md) first, then [AGENTS.md](AGENTS.md), which holds the rules every
worker (human or agent) follows here.

## Set up

```bash
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
```

## The gate

Every change must pass the same checks CI runs:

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

`pytest` runs in parallel; use `.venv/bin/pytest -n 0` for one process or `--pdb`. If you
touch fonts, glyph code, or the site's index, inline script or print CSS, AGENTS.md lists
the extra checks to run.

## Data files and the citation rule

Every letter, passage, reading and translation in `src/hand_script/data/*.json` is cited to
a source the file names. A change that adds or corrects data without a source will not be
merged. Data files follow [docs/alphabet-data-schema.md](docs/alphabet-data-schema.md);
unknown keys fail the tests. Do not put poem or passage text in code comments, issues or
pull request text beyond what the data files already hold.

## Regenerating `sheets/`

`sheets/` holds committed, byte-deterministic HTML generated from the data. Tests compare
it with the generators' output, so regenerate it when data or templates change and never
edit it by hand. The commands are in the README under "Practice sheets" and "Self-assessment
rubrics" (for example `.venv/bin/hand-script rubric all --out sheets`,
`.venv/bin/hand-script sheets all --out sheets` and
`.venv/bin/hand-script hand-sheet all --out sheets`).

## Proposing a new script

Open a "New script request" issue first. A script is an alphabet data file that follows
[docs/alphabet-data-schema.md](docs/alphabet-data-schema.md): letters, copy lines, a cited
transliteration standard, and a source for every claim. `dependencies = []` in
`pyproject.toml` stays empty: no runtime dependencies.

## Pull requests

- Say `Closes #N` in the description, list what you verified, and paste the gate output.
- Add an entry under `## [Unreleased]` in `CHANGELOG.md`, ending with the pull request
  number in parentheses. Do not date a version's section.
- A pull request merges only after an independent review of its current head commit has no
  unresolved findings.

Choosing a licence, tagging a release and publishing are the owner's steps (README, "The
owner's steps").

## Reporting a security problem

Do not open a public issue; see [SECURITY.md](SECURITY.md).
