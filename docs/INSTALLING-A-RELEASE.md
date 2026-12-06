# Installing a release

You have been handed the wheel, `hand_script-<version>-py3-none-any.whl`, and nothing
else. No package index, no account, and no network are needed. Every `bash` command
below is run by `tests/test_release_install_guide.py`, and each `powershell` block is
checked to be the same commands for Windows.

## 1. Install

Install the wheel into a fresh virtual environment, so what runs is the packaged data
— not a checkout on `PYTHONPATH`. On macOS and Linux:

```bash
python3 -m venv .venv
.venv/bin/pip install --no-index --no-deps hand_script-<version>-py3-none-any.whl
```

On Windows (PowerShell; a virtual environment keeps its programs in `Scripts`, not `bin`):

```powershell
py -3 -m venv .venv
.venv\Scripts\pip install --no-index --no-deps hand_script-<version>-py3-none-any.whl
```

`--no-index` keeps pip offline and `--no-deps` is right because the package has no
dependencies. Use a version you received from a trusted source; the wheel's file name
is `hand_script-<version>-py3-none-any.whl`.

## 2. Check the installation

```bash
.venv/bin/hand-script --version
.venv/bin/hand-script doctor --json --output-dir .
.venv/bin/hand-script scripts
```

```powershell
.venv\Scripts\hand-script --version
.venv\Scripts\hand-script doctor --json --output-dir .
.venv\Scripts\hand-script scripts
```

`doctor` is read-only: it reports Python, the installed version, every packaged
registry, and whether output can be written. `--output-dir .` makes its short-lived
write probe use your own folder instead of the system temporary directory. The Noto
faces are optional — missing faces are a warning, not a failure, and nothing is
downloaded here.

## 3. Print your first sheet

```bash
.venv/bin/hand-script sheets greek --out sheets
```

```powershell
.venv\Scripts\hand-script sheets greek --out sheets
```

This writes `greek-letters.html`, `greek-copy.html`, `greek-conventions.html` and
`greek-key.html` from the packaged data, all under `sheets/`. Open
`sheets/greek-letters.html` in a browser and print at 100%.

Every command writes only under the folder you run it in (`--out`, or the `doctor`
probe, which is removed at once); nothing is written to the repository, the home
directory, the system temporary directory, or anywhere else, and no fonts are
downloaded.
