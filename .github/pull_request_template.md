Closes #

## What changed

## What I verified

## Gate output

```
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/mypy src/hand_script tools
.venv/bin/pytest
```

- [ ] `CHANGELOG.md` `[Unreleased]` entry names this pull request
- [ ] Every new or changed datum cites a source
- [ ] `sheets/` regenerated, not hand-edited, if data or templates changed
