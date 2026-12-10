# Launch: putting the offline site on the web

How the owner turns the release candidate into something a learner can open in a
browser. GitHub Pages is enabled for this repository (source: GitHub Actions): the
`pages` workflow ran on 2026-12-08 (run 48033605952, main 1f37f25) and the site is
published at https://4444j99.github.io/hand-script/ (answers 200; byte-identical to a
fresh `hand-script site --date 2026-12-01 --fonts` build). No release exists yet: tagging
`v0.1.0` and creating the release are the owner's. Every step below is the owner's
(README, "The owner's steps"); an agent only keeps this page and its checks true.
Every command in the fenced blocks is checked by `tests/test_launch.py`.

## What the site contains

`tests/test_launch.py` compares the figures between the markers with the pages
`hand-script site` generates, so a change to the data that moves a number fails the test
until the numbers here are updated.

<!-- site-facts:begin -->
- 549 pages, plus `index.html`, in one flat folder.
- 28 scripts, each with a printable contents page (`contents-<id>.html`).
- 56 workbooks: one A4 and one US Letter for each of the 28 scripts.
- 23 exemplar glyph sheets, one for each writing system in `scripts.json`.
- 28 daily copy-and-translate pages, one for each script.
- 25 bundled open-licence faces, with `fonts/OFL.txt`, when built with `--fonts`.
<!-- site-facts:end -->

The pages carry their CSS and search script inline and link only to files in the same
folder, so the site needs no server and no network. Build it from a given date (`--date`)
and two builds are byte-identical. The practice log, packet and progress report are not in
it: they are built from the owner's own log, which `site` never reads.

## What a first-time visitor sees

`index.html` opens with *Find a sheet*: every page listed once, tagged with its script,
the letters it covers, its exercise type and its stage in the 12-week plan, with four
filters (script, letter, exercise, stage). A link such as `index.html#script=greek`
opens already filtered. Below it, the pages are listed by script and by kind, and a box
filters them by name. Each page has an *Index* link and a *Print* button in its top-right
corner, hidden when printed. A learner picks a script, opens its contents page, and prints
the letter sheet, the copy lines and the workbook on A4 or US Letter. The site holds sheets
to print and write on; it records nothing.

### Browser smoke check

`tests/test_site_browser.py` opens a freshly generated site (fixed date 2026-12-01) from
`file:` in headless Chromium and does what a visitor does: it types in the search box, uses
each of the four filters (script, letter, exercise, stage) and clears them, opens a
`#script=...&stage=...` link, follows a contents-page link, and checks that the *Index* link
and *Print* button disappear in print media. Any HTTP(S) request, or any file read from
outside the site folder, fails it. The `browser` job of the `ci` and `release-candidate`
workflows runs it with the browser download pinned by the `playwright` version in
`.github/constraints.txt` and cached. Locally:

```bash
.venv/bin/playwright install chromium        # once
.venv/bin/pytest -n 0 tests/test_site_browser.py
```

Set `HAND_SCRIPT_CHROMIUM` to use a Chromium you already have. Without the browser the tests
skip; `HAND_SCRIPT_REQUIRE_BROWSER=1` (set in CI) makes a missing browser a failure. This
replaces the manual "open the site and try one filter" step of the Pages checklist.

## Option 1: GitHub Pages, from the workflow

Pages is enabled for this repository: **Settings > Pages** has source **GitHub Actions**
and the live address is https://4444j99.github.io/hand-script/. The deployed tree is what
run 48033605952 of the `pages` workflow built on 2026-12-08 from main commit 1f37f25.

`.github/workflows/pages.yml` still runs only when the owner starts it by hand
(`workflow_dispatch`); it does not run on push, tag or release. Keep it manual: never
dispatch it on a schedule and never add a push or release trigger. Like the
`release-candidate` workflow, it builds the release candidate with
`tools/release_candidate.py`, and Pages adds
`--fonts` so that `candidate/site` includes the registered faces. It checks
`SHA256SUMS` and deploys that site with the official Pages actions, each pinned by full
commit SHA. Before building, it restores a cache keyed by `fonts.json` and the font
licence registry. On a
cache miss it runs `hand-script fonts --fetch`, which downloads only the registry's
commit-pinned URLs and refuses a SHA-256 mismatch; on a hit it downloads nothing. The
`site --fonts` build verifies the cached files again before they can enter the artifact.
Its permissions are `contents: read`, `pages: write` and `id-token: write`. <!-- allow-secret: documents workflow permissions, not a secret -->

To refresh the published site, open the **Actions** tab, choose **pages**, and choose
**Run workflow** on `main`. The deploy job prints the address (`https://<owner>.github.io/<repository>/`). Open it
and check the index loads, a filter works, and one contents page prints.

A read-only preflight check verifies the workflow, the release-candidate tooling, the
`main` CI runs and the GitHub Pages metadata; it does not fetch the live site. Only
`--enable` compares the live files' SHA-256 digests with `site-manifest.json`, after it
dispatches a deployment:

```bash
.venv/bin/python tools/publish_pages.py --check
```

To take the site down, open **Settings > Pages**, change **Source** away from **GitHub
Actions**, then choose **None** in the branch dropdown and save (or use **Unpublish
site** to remove the current deployment and keep the settings): the deployment is removed
and the github.io address stops serving.
The `pages` workflow stays in the repository and deploys nothing until it is started by
hand again and Pages source points back at GitHub Actions.

The deployed tree contains every registered face its pages name and `fonts/OFL.txt`;
its generated `@font-face` rules point only to those local files. Thus Tibetan, Ethiopic,
Ogham, Runic, Coptic and Tifinagh do not depend on faces installed on a visitor's
machine.

## Option 2: any static host, with the bundled faces

Fetch the faces once (pinned, SHA-256 checked), then build the site with them:

```bash
.venv/bin/hand-script fonts --fetch
rm -rf site
.venv/bin/hand-script site --out site --fonts
```

`site/` is now a folder of plain files (the `rm -rf` clears pages an earlier build left behind, so nothing stale is copied to the host). Copy it to any static host (an object store, a web
server's document root, a branch served by Pages); no server-side code, redirects or
headers are needed. To keep a copy for a release as well, add `--zip`:

```bash
.venv/bin/hand-script site --out site --fonts --zip hand-script-site.zip --overwrite --date "$(git log -1 --format=%cs)"
```

Every build writes `site-manifest.json` into the folder (sorted paths, a SHA-256 for every other file,
the version and the build date), and the ZIP contains it. To check that a copy is whole,
for instance after unzipping on a USB stick or a school computer, run
`hand-script verify-site DIR` (add `--json` for data). It needs no network and reports every
missing, changed or unlisted file, every relative link or `src` that points outside the folder
or at a missing file (in `href`, `src`, CSS `url()` and `@import`), and any `http://` or
`https://` reference there; it exits 1 on any problem
and prints a one-line summary otherwise.

To see whether the published site matches `main`, run `hand-script verify-site --url BASE`
(the Pages address, with or without the trailing slash). It only issues GET requests, one at a
time and with limits on the number of files and their size; it fetches `site-manifest.json` and
every file it lists, and reports a file that is missing or differs from that manifest, and every
difference between the published manifest and a fresh local build for the same date (`behind`: a
different version, a page `main` builds that is not published, a published page `main` no longer
builds, or other contents). It does not publish or dispatch anything; refreshing the site is
still the manual dispatch described above.

## Attaching the candidate to a release

Every push to `main` builds the candidate (`.github/workflows/release-candidate.yml`).
Take it from the **Actions** tab, in the run for the commit to release: the artifact
`hand-script-<version>-<commit sha>`. Unzip it into an empty folder named `candidate`. It
holds the wheel, source distribution, deterministic `hand-script-site.zip`, expanded
`site/` and `SHA256SUMS`, which lists all three publishable archives and every file of the
site. The ZIP bundles the checked open-licence faces and `fonts/OFL.txt`; the expanded
`site/` is fontless unless the build is given `--fonts` (the Pages workflow does). Check it with the stdlib checksum tool, which works the same on Linux, macOS and Windows
(the list's paths are relative to the folder you name; every missing, changed or
unlisted file is reported and the exit status is nonzero):

```bash
.venv/bin/python tools/checksums.py verify candidate
```

Then validate the whole folder in one read-only step (set `--date` to the committer date
of the candidate's commit; it extracts nothing and changes nothing):

```bash
.venv/bin/python tools/release_check.py --candidate candidate --date YYYY-MM-DD
```

It exits 0 only for a complete candidate of the current version: right file names and
versions, readable archives, a `SHA256SUMS` that lists every file with the right digest,
matching wheel and sdist metadata, the site's `index.html` and `fonts/OFL.txt`, and
current generated dates. A failure names the exact member, checksum or version at fault.

To rebuild the same folder instead of downloading it, run this from a clean checkout
(`candidate` must be absent or empty, so do not also unzip the artifact into it):

```bash
.venv/bin/hand-script fonts --fetch
.venv/bin/python tools/release_candidate.py --out candidate
```

The three release archives are already complete and deterministic; do not rebuild either
package or the site zip. Put those exact assets in one folder under their published names,
and write a release-only checksum list there, so a recipient can check exactly what they
download (the candidate manifest also covers the expanded site used by Pages):

```bash
mkdir release
cp candidate/hand_script-0.1.0-py3-none-any.whl candidate/hand_script-0.1.0.tar.gz candidate/hand-script-site.zip release/
.venv/bin/python tools/checksums.py write release hand_script-0.1.0-py3-none-any.whl hand_script-0.1.0.tar.gz hand-script-site.zip
.venv/bin/python tools/checksums.py verify release
```

The candidate's own `SHA256SUMS` (all three archives and the expanded site's files) stays
in the workflow artifact; the one in `release/` lists the three files attached. Then create the release
at the candidate's commit with those four files. Set `COMMIT` to the `<commit sha>` in the
downloaded artifact's `hand-script-<version>-<commit sha>` name:

```bash
set -e
COMMIT=<commit-sha-from-artifact-name>
git show "$COMMIT:CHANGELOG.md" > candidate-changelog.md
.venv/bin/python tools/release_notes.py 0.1.0 --changelog candidate-changelog.md > release-notes.md
gh release create v0.1.0 release/hand_script-0.1.0-py3-none-any.whl release/hand_script-0.1.0.tar.gz release/hand-script-site.zip release/SHA256SUMS --target "$COMMIT" --notes-file release-notes.md
```

The release text comes from the changelog: `tools/release_notes.py` (stdlib only,
byte-deterministic) prints a short header naming the version and the four attached files,
then the body of `## [0.1.0]` in the candidate commit's `CHANGELOG.md` (or `## [Unreleased]` while the version is
not dated). It exits nonzero if the section is missing or empty, and `set -e` then stops the
block before `gh release create` runs, so no release is made without notes. The notes file is kept
outside `release/` (as is `candidate-changelog.md`), so neither is attached or listed in `SHA256SUMS`.

Tagging `v0.1.0` and creating the release are the owner's. `tools/release_check.py` says
what is still open before that.

## Drafting the release from Actions

Instead of attaching the files by hand, the owner can start `.github/workflows/release.yml`
from the **Actions** tab (**Run workflow**, on `main`, with the `tag` input, for example
`v0.1.0`), or from a terminal:

```bash
gh workflow run release.yml --ref main -f tag=v0.1.0
```

The workflow runs only when started by hand, and only on `main`. It refuses a tag that is
not `v` plus the package version, and a tag or release that already exists. It builds the
candidate with `tools/release_candidate.py`, then runs `tools/checksums.py verify` and
`tools/release_check.py --candidate` on it, writes the release text with
`tools/release_notes.py`, and creates a **draft** release at the built commit with four
files attached: the wheel, the sdist, `hand-script-site.zip` and a `SHA256SUMS` that lists
those three. Only that one job has `contents: write`. The workflow never publishes, never
pushes a tag (the tag is created when the draft is published) and never runs on push.

Open the draft under **Releases**, read the notes and the file list, and press **Publish**.
Pressing Publish is the owner's step, as are the licence, the dated changelog section and
the announcement below. Delete the draft to discard it.

## Owner decisions before announcing

- [ ] **Licence.** Choose one, set the `license` field in `pyproject.toml` and add a
  `LICENSE` file. Until then the package says "owner decision pending" and the site should
  not be announced as free to copy. The bundled faces are under the SIL Open Font License
  1.1 whatever the owner chooses; `fonts/OFL.txt` travels with them. The sdist's file list
  (`[tool.hatch.build.targets.sdist]` in `pyproject.toml`, and the allowlist in
  `tests/test_packaging.py` and `tools/release_check.py`) does not yet include a root
  `LICENSE`; add it to all three when the file is added, so the sdist carries the licence.
- [ ] **Name.** The repository was `chaucer` until 2026-11-15 and is `hand-script` now;
  decide the public name and the address the site will sit at.
- [ ] **Date the changelog.** Date the version's section in `CHANGELOG.md`.
- [ ] **Poem text.** Confirm every line of a poem or passage the site prints.
- [ ] **Host.** Pages (option 1) or another static host (option 2).
- [ ] **Tag and release.** Tag `v0.1.0` and attach the files above.
- [ ] **Announce.** Where and when to post; nothing is posted by an agent.
