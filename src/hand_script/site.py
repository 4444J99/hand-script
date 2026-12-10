"""Static offline site: every generated sheet in one folder with a searchable index.

`build_site(out, start)` writes, flat into `out`, every page the other commands
generate from the committed data (the letter, copy, forms, family-tree and
numerals/punctuation/dates sheets, the self-assessment rubrics,
the vocabulary list and fold-over vocabulary self-test, the reading passages,
the confusable-letter tell-apart sheet, minimal pairs and an unweighted review pack
(dated `start`; the log-weighted pack comes from `hand-script confusables`),
both workbooks per script, one daily page per script, the exemplar glyph sheets,
the Latin hand sheets, the concept sheets, the look-alike sheet, the atlas, the typology atlas, the
opening-passages sheet and the 12-week plan), one printable contents page per
script, and an `index.html` listing them by script and by kind of sheet, with a
"find a sheet" list that names every page exactly once and filters it by script,
letter, exercise type and study-plan stage. The pages are kept flat because the
atlas and the family tree link to sibling sheets by bare file name.

Every page is tagged from the same data its sheet is drawn from (`tags`): the
scripts it is listed under, the letters of each script's data file it covers,
its exercise type, and the stages of the 12-week plan (`plan.py`) it serves. A
sheet that drills the whole inventory (letters, answer key, workbook, family
tree) covers every letter; any other sheet covers the inventory letters that
occur in the script text it is built from (its passages, forms, joins, mark bases, numerals
and marks, confusable sets, exemplar glyphs or hand letters); a reference page
covers none.

Nothing is fetched: the index's CSS and search script are inline, and the pages are
the same self-contained HTML the commands write, with a small screen-only bar added
(a link back to the index and a print button) that is hidden in print. The output
depends only on the data and `start`, so a build with the same `start` is
byte-identical. The practice log is never read: the packet and the progress report,
which are built from it, are not part of the site.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
import zipfile
from dataclasses import dataclass
from datetime import date, timedelta
from html import escape
from pathlib import Path, PurePosixPath

from hand_script import (
    __version__,
    assess,
    cheatsheet,
    confusables,
    daily,
    family_history,
    fonts,
    hands,
    paper,
    plan,
    reading,
    scripts,
    sheets,
    site_fonts,
    site_verify,
    typology_atlas,
    vocabulary,
    workbook,
)
from hand_script.atlas import render_atlas
from hand_script.concepts import (
    INDEX_FILENAME,
    concept_filename,
    concept_view,
    render_concept_sheet,
    render_concepts_index,
)
from hand_script.etymology import load_lexical_network
from hand_script.lookalikes import render_do_not_confuse_sheet
from hand_script.practice import render_glyph_sheet, render_practice_sheet
from hand_script.scripts import load_script_catalog
from hand_script.study_resources import load_study_resources

CROSS = "cross-script"  # group key for pages that cover many scripts at once
ZIP_MANIFEST = "SHA256SUMS"
ZIP_TIMESTAMP = (1980, 1, 1, 0, 0, 0)


class SiteArchiveError(ValueError):
    """A site archive is unsafe, incomplete, or fails its checksum manifest."""


def _safe_archive_name(name: str) -> str:
    """Return a relative POSIX archive name, rejecting traversal and ambiguity."""
    path = PurePosixPath(name)
    if (
        not name
        or path.is_absolute()
        or ".." in path.parts
        or "\\" in name
        or "\n" in name
        or "\r" in name
    ):
        raise SiteArchiveError(f"unsafe archive member name: {name!r}")
    normalized = path.as_posix()
    if normalized != name or normalized == ZIP_MANIFEST:
        raise SiteArchiveError(f"unsafe archive member name: {name!r}")
    return normalized


def write_zip(
    destination: Path, site_root: Path, files: list[Path], *, overwrite: bool = False
) -> Path:
    """Package exactly ``files`` beneath ``site_root`` as a deterministic ZIP.

    Members are sorted relative POSIX paths with fixed timestamps and regular-file
    permissions. ``SHA256SUMS`` authenticates every other member and is itself generated
    from the bytes placed in the archive.
    """
    root = site_root.resolve()
    payloads: dict[str, bytes] = {}
    for file in files:
        resolved = file.resolve()
        try:
            relative = resolved.relative_to(root)
        except ValueError as e:
            raise SiteArchiveError(f"site file escapes output directory: {file}") from e
        name = _safe_archive_name(relative.as_posix())
        if name in payloads:
            raise SiteArchiveError(f"duplicate archive member: {name}")
        if not resolved.is_file():
            raise SiteArchiveError(f"site payload is not a regular file: {file}")
        payloads[name] = resolved.read_bytes()

    manifest = "".join(
        f"{hashlib.sha256(payloads[name]).hexdigest()}  {name}\n" for name in sorted(payloads)
    ).encode("utf-8")
    members = {**payloads, ZIP_MANIFEST: manifest}
    destination.parent.mkdir(parents=True, exist_ok=True)
    mode = "w" if overwrite else "x"
    try:
        stream = destination.open(mode + "b")
    except FileExistsError as e:
        raise SiteArchiveError(
            f"archive already exists: {destination} (use --overwrite to replace it)"
        ) from e
    try:
        with stream, zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name in sorted(members):
                info = zipfile.ZipInfo(name, ZIP_TIMESTAMP)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                archive.writestr(info, members[name])
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    return destination


def verify_zip(path: Path) -> list[str]:
    """Verify safe unique names and every payload digest; return sorted payload names."""
    try:
        with zipfile.ZipFile(path) as archive:
            infos = archive.infolist()
            names = [info.filename for info in infos]
            if len(names) != len(set(names)):
                raise SiteArchiveError("duplicate archive member names")
            for name in names:
                if name != ZIP_MANIFEST:
                    _safe_archive_name(name)
            if names.count(ZIP_MANIFEST) != 1:
                raise SiteArchiveError(f"archive must contain exactly one {ZIP_MANIFEST}")
            payload_names = sorted(name for name in names if name != ZIP_MANIFEST)
            expected: dict[str, str] = {}
            for line in archive.read(ZIP_MANIFEST).decode("utf-8").splitlines():
                digest, separator, name = line.partition("  ")
                if separator != "  " or len(digest) != 64 or name in expected:
                    raise SiteArchiveError("malformed checksum manifest")
                _safe_archive_name(name)
                expected[name] = digest
            if sorted(expected) != payload_names:
                raise SiteArchiveError("checksum manifest does not match archive payload members")
            for name in payload_names:
                actual = hashlib.sha256(archive.read(name)).hexdigest()
                if actual != expected[name]:
                    raise SiteArchiveError(f"checksum mismatch: {name}")
            return payload_names
    except (UnicodeDecodeError, zipfile.BadZipFile) as e:
        raise SiteArchiveError(f"invalid site archive: {path}") from e


# Kinds of sheet, in index order: (kind, heading).
KINDS: tuple[tuple[str, str], ...] = (
    ("letters", "Letter sheets"),
    ("cheatsheet", "One-page cheat sheets"),
    ("copy", "Line-copy sheets"),
    ("forms", "Forms sheets"),
    ("family-tree", "Family tree"),
    ("joining", "Joining sheets"),
    ("marks", "Marks above and below"),
    ("conventions", "Numerals, punctuation and dates sheets"),
    ("key", "Answer keys"),
    ("rubric", "Self-assessment rubrics"),
    ("vocabulary", "Vocabulary lists"),
    ("vocab-test", "Vocabulary self-tests"),
    ("reading", "Reading passages"),
    ("confusables", "Confusable letters: tell-apart sheets"),
    ("minimal-pairs", "Confusable letters: minimal pairs"),
    ("confusables-review", "Confusable letters: review packs (unweighted)"),
    ("workbook-a4", "Workbooks, A4"),
    ("workbook-letter", "Workbooks, US Letter"),
    ("daily", "Daily copy-and-translate pages"),
    ("glyph", "Exemplar glyph sheets"),
    ("hand", "Latin hand exemplar sheets"),
    ("concept", "Concept sheets (one concept in every script)"),
    ("reference", "Reference charts"),
    ("plan", "12-week study plan"),
    ("contents", "Contents pages (one per script, printable)"),
)
KIND_LABEL = dict(KINDS)

# Exercise types, in filter order: (key, label).
EXERCISES: tuple[tuple[str, str], ...] = (
    ("copy-letters", "Copy letters"),
    ("letter-forms", "Letter forms (vowel signs, positions, conjuncts)"),
    ("copy-lines", "Copy lines of a passage"),
    ("joining", "Write joined"),
    ("marks", "Marks above and below"),
    ("numerals", "Numerals, punctuation and dates"),
    ("copy-translate", "Copy and translate"),
    ("vocabulary", "Vocabulary"),
    ("recall", "Recall self-test"),
    ("reading", "Read a passage with its gloss"),
    ("lookalikes", "Tell look-alike letters apart"),
    ("answer-key", "Answer key"),
    ("self-assessment", "Self-assessment"),
    ("workbook", "Workbook (every exercise)"),
    ("reference", "Reference (read, no writing)"),
    ("plan", "Study plan"),
    ("contents", "Contents"),
)
EXERCISE_LABEL = dict(EXERCISES)

# The exercise type of each kind of sheet.
KIND_EXERCISE: dict[str, str] = {
    "letters": "copy-letters",
    "cheatsheet": "reference",
    "copy": "copy-lines",
    "forms": "letter-forms",
    "family-tree": "reference",
    "joining": "joining",
    "marks": "marks",
    "conventions": "numerals",
    "key": "answer-key",
    "rubric": "self-assessment",
    "vocabulary": "vocabulary",
    "vocab-test": "recall",
    "reading": "reading",
    "confusables": "lookalikes",
    "minimal-pairs": "lookalikes",
    "confusables-review": "lookalikes",
    "workbook-a4": "workbook",
    "workbook-letter": "workbook",
    "daily": "copy-translate",
    "glyph": "copy-letters",
    "hand": "copy-letters",
    "concept": "reference",
    "reference": "reference",
    "plan": "plan",
    "contents": "contents",
}

# Stages of a script in the 12-week plan (`plan.py`), in plan order: (key, label).
# Weeks 1-3 copy the letters a group at a time, week 4 copies the passages, day 7
# of every week is the checkpoint, and after week 4 the script is in review.
STAGES: tuple[tuple[str, str], ...] = (
    ("letters", f"Weeks 1-{plan.LETTER_WEEKS}: letter groups"),
    ("passages", f"Week {plan.STABILIZE_WEEKS}: passages"),
    ("checkpoint", f"Day {plan.COPY_DAYS + 1} of each week: checkpoint"),
    ("review", f"After week {plan.STABILIZE_WEEKS}: spaced review"),
    ("any", "Any time: reference and planning"),
)
STAGE_LABEL = dict(STAGES)

# The plan stages each kind of sheet serves.
KIND_STAGES: dict[str, tuple[str, ...]] = {
    "letters": ("letters",),
    "forms": ("letters",),
    "marks": ("letters",),
    "family-tree": ("letters",),
    "glyph": ("letters",),
    "hand": ("letters",),
    "copy": ("passages", "review"),
    "joining": ("passages",),
    "conventions": ("passages",),
    "vocabulary": ("passages",),
    "reading": ("passages", "review"),
    "daily": ("passages",),
    "key": ("checkpoint",),
    "rubric": ("checkpoint",),
    "vocab-test": ("checkpoint",),
    "confusables": ("review",),
    "minimal-pairs": ("review",),
    "confusables-review": ("review",),
    "workbook-a4": ("letters", "passages", "checkpoint"),
    "workbook-letter": ("letters", "passages", "checkpoint"),
    "cheatsheet": ("any",),
    "concept": ("any",),
    "reference": ("any",),
    "plan": ("any",),
    "contents": ("any",),
}

# Pages filed under another exercise and stages than their kind's: the "do not
# confuse" chart is a reference page, but its rows are written (write both, say both).
PAGE_EXERCISE: dict[str, str] = {"do-not-confuse.html": "lookalikes"}
PAGE_STAGES: dict[str, tuple[str, ...]] = {"do-not-confuse.html": ("review",)}

# Kinds of sheet that drill a script's whole letter inventory.
WHOLE_INVENTORY = frozenset({"letters", "key", "family-tree", "workbook-a4", "workbook-letter"})

BAR_CSS = (
    "<style>.hs-site-bar{position:fixed;top:6px;right:6px;z-index:1000;display:flex;gap:6px;"
    "font:13px/1.2 system-ui,'Noto Sans',sans-serif}"
    ".hs-site-bar a,.hs-site-bar button{background:#fff;color:#111;border:1px solid #888;"
    "border-radius:4px;padding:4px 8px;text-decoration:none;"
    "cursor:pointer;font:inherit}@media print{.hs-site-bar{display:none!important}}</style>"
)
BAR = (
    '<nav class="hs-site-bar" dir="ltr"><a href="index.html">Index</a>'
    '<button type="button" onclick="window.print()">Print</button></nav>'
)


@dataclass(frozen=True)
class Page:
    """One page of the site: its file name, title, kind and the script groups it is listed under."""

    filename: str
    title: str
    kind: str
    groups: tuple[str, ...]
    html: str
    source: str = ""  # the script text the sheet is built from, for its letters


@dataclass(frozen=True)
class Letter:
    """One letter of an alphabet data file, as the index shows and searches it."""

    script: str  # alphabet data file id
    glyph: str  # display form: upper and lower case, or the first practice form
    tokens: tuple[str, ...]  # what a letter search matches: forms, name, transliteration


@dataclass(frozen=True)
class Tags:
    """What the index files a page under."""

    scripts: tuple[str, ...]  # script group keys
    letters: tuple[Letter, ...]
    exercise: str  # an `EXERCISES` key
    stages: tuple[str, ...]  # `STAGES` keys


@dataclass(frozen=True)
class Group:
    """A script as listed in the index: its key, display name and search terms."""

    key: str
    name: str
    terms: tuple[str, ...]


def add_bar(page_html: str) -> str:
    """Add the screen-only index link and print button to a page; print output is unchanged."""
    page_html = page_html.replace("</head>", BAR_CSS + "</head>", 1)
    match = re.search(r"<body[^>]*>", page_html)
    if match is None:
        raise ValueError("page has no <body> tag")
    return page_html[: match.end()] + BAR + page_html[match.end() :]


def groups() -> list[Group]:
    """Script groups: one per alphabet data file, then catalog scripts with no data file."""
    cat = load_script_catalog()
    aliases = load_study_resources().aliases
    catalog_names = {s.id: s.name for s in cat.scripts}
    out = []
    covered = set()
    for sid in scripts.available():
        data = scripts.load(sid)
        cid = aliases.get(sid, sid)
        covered.add(cid)
        terms = {sid, data.get("name", sid), cid}
        if cid in catalog_names:
            terms.add(catalog_names[cid])
        out.append(Group(sid, data.get("name", sid), tuple(sorted(terms))))
    for s in cat.scripts:
        if s.id not in covered:
            out.append(Group(s.id, s.name, tuple(sorted({s.id, s.name}))))
    out.append(Group(CROSS, "Cross-script", ("cross-script", "all scripts")))
    return out


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def _fold(text: str) -> str:
    """The form a search compares: NFC, lower case (as JavaScript's toLowerCase)."""
    return _nfc(text).lower()


def _word_token(text: str) -> str:
    """A letter name or transliteration as one search token: the text before any
    parenthesised note, folded, with each run of spaces as `_` (as the index script
    folds what is typed), e.g. `ko kai (chicken)` -> `ko_kai`, `r (rh at the start
    of a word)` -> `r`."""
    core = text.split("(", 1)[0]
    return "_".join(_fold(core).split())


_INVENTORY: dict[str, tuple[tuple[Letter, tuple[str, ...]], ...]] = {}


def inventory(sid: str) -> tuple[tuple[Letter, tuple[str, ...]], ...]:
    """Each letter of an alphabet data file with the forms that count as writing it."""
    if sid not in _INVENTORY:
        out = []
        data = scripts.load(sid)
        entries = [data["letters"], *(s["letters"] for s in sheets.supplements(data))]
        for entry in (letter for table in entries for letter in table):
            forms = tuple(
                dict.fromkeys(
                    _nfc(f)
                    for f in (*entry.get("practice", ()), entry.get("upper"), entry.get("lower"))
                    if f
                )
            )
            cases = [_nfc(c) for c in (entry.get("upper"), entry.get("lower")) if c]
            glyph = " ".join(dict.fromkeys(cases)) if cases else forms[0]
            words = [_word_token(entry.get(k, "")) for k in ("name", "translit")]
            tokens = dict.fromkeys([_fold(f) for f in forms] + [w for w in words if w])
            tokens = {t: None for t in tokens if t and not any(c.isspace() for c in t)}
            out.append((Letter(sid, glyph, tuple(tokens)), forms))
        _INVENTORY[sid] = tuple(out)
    return _INVENTORY[sid]


def tags(page: Page) -> Tags:
    """The scripts, letters, exercise type and plan stages a page is filed under.

    Raises:
        KeyError: For a kind of page with no exercise type or stage.
    """
    data_files = set(scripts.available())
    source = _nfc(page.source)
    letters: list[Letter] = []
    for g in page.groups:
        if g not in data_files:
            continue
        source_nfd = unicodedata.normalize("NFD", source)
        for letter, forms in inventory(g):
            matches = any(f in source for f in forms)
            if g == "hangul" and not matches:
                # Compatibility letters decompose to a single initial jamo.  Match that
                # component and its final-position counterpart, but never decompose a
                # complete syllable entry (아 must not match the start of 안).
                components: list[str] = []
                for form in forms:
                    component = unicodedata.normalize("NFKD", form)
                    if len(component) == 1 and "HANGUL" in unicodedata.name(component, ""):
                        components.extend(_hangul_positions(component))
                matches = any(component in source_nfd for component in components)
            if page.kind in WHOLE_INVENTORY or matches:
                letters.append(letter)
    return Tags(
        page.groups,
        tuple(letters),
        PAGE_EXERCISE.get(page.filename, KIND_EXERCISE[page.kind]),
        PAGE_STAGES.get(page.filename, KIND_STAGES[page.kind]),
    )


def _hangul_positions(component: str) -> tuple[str, ...]:
    """The initial and final jamo encoded for one compatibility-jamo component."""
    name = unicodedata.name(component, "")
    stem = re.sub(r"^HANGUL (?:LETTER|CHOSEONG|JONGSEONG) ", "", name)
    found = [component]
    for start, end in ((0x1100, 0x115F), (0x11A8, 0x11FF)):
        for codepoint in range(start, end + 1):
            candidate = chr(codepoint)
            if unicodedata.name(candidate, "").endswith(" " + stem):
                found.append(candidate)
    return tuple(dict.fromkeys(found))


def _strings(node: object, keys: frozenset[str]) -> list[str]:
    """Every string value under one of `keys`, anywhere in a JSON tree, in document order."""
    out: list[str] = []
    if isinstance(node, dict):
        for k, v in node.items():
            if k in keys and isinstance(v, str):
                out.append(v)
            else:
                out.extend(_strings(v, keys))
    elif isinstance(node, list):
        for v in node:
            out.extend(_strings(v, keys))
    return out


def _passages(data: dict) -> str:
    return "\n".join(line["text"] for line in data.get("copy_lines", []))


def kind_source(kind: str, data: dict, start: date | None = None) -> str:
    """The script text a per-script sheet of `kind` is built from ('' when none).

    `start` dates the unweighted review pack, whose sets are the ones `confusables.review`
    picks for that date.
    """
    from hand_script import conventions, joining

    if kind in ("copy", "vocabulary", "vocab-test"):
        return _passages(data)
    if kind == "reading":
        return "\n".join(e["text"] for e in reading.entries(data["id"]))
    if kind == "forms":
        return "\n".join(_strings(data.get("forms", {}), frozenset({"form"})))
    if kind == "joining":
        entry = joining.for_script(data["id"]) or {}
        return "\n".join(_strings(entry, frozenset({"letter", "form", "word"})))
    if kind == "marks":
        from hand_script import marks

        entry = marks.for_script(data["id"]) or {}
        bases = [c.base for c in marks.combinations(data)]
        lines = [marks.copy_line(data, entry, mark)[0] for mark in entry.get("marks", [])]
        return "\n".join([*bases, *(marks.strip_marks(b) for b in bases), *lines])
    if kind == "conventions":
        entry = conventions.for_script(data["id"]) or {}
        return "\n".join(_strings(entry, frozenset({"glyph", "written", "mark", "text"})))
    if kind == "cheatsheet":
        return cheatsheet.source_text(data)
    if kind == "confusables-review":
        chosen, _tally = confusables.review(data, [], start or date.today())
        return "\n".join(letter.glyph for rs in chosen for letter in rs.cset.letters)
    if kind in ("confusables", "minimal-pairs"):
        csets = confusables.sets(data)
        out = [letter.glyph for cset in csets for letter in cset.letters]
        if kind == "minimal-pairs":
            for cset in csets:
                out += [
                    t for wp in confusables.word_pairs(data, cset) for t in (wp.word, wp.partner)
                ]
        return "\n".join(out)
    return ""


def files_for_catalog(catalog_id: str) -> tuple[str, ...]:
    """The script groups a catalog script id is listed under (its alphabet files, or itself)."""
    aliases = load_study_resources().aliases
    files = [sid for sid in scripts.available() if aliases.get(sid, sid) == catalog_id]
    return tuple(files) if files else (catalog_id,)


def pages(start: date) -> list[Page]:
    """Every page of the site, rendered; `start` fixes the daily pages and the plan."""
    result: list[Page] = []
    for sid in scripts.available():
        data = scripts.load(sid)
        name = data.get("name", sid)
        for kind, fn in sheets.sheet_kinds(data):
            title = f"{name}: {KIND_LABEL[kind].rstrip('s').lower()}"
            if kind == "family-tree":
                title = f"{name}: family tree"
            result.append(
                Page(f"{sid}-{kind}.html", title, kind, (sid,), fn(data), kind_source(kind, data))
            )
        result.append(
            Page(
                f"{sid}-cheatsheet.html",
                f"{name}: one-page cheat sheet",
                "cheatsheet",
                (sid,),
                cheatsheet.render_cheatsheet(sid),
                kind_source("cheatsheet", data),
            )
        )
        result.append(
            Page(
                f"{sid}-rubric.html",
                f"{name}: self-assessment rubric",
                "rubric",
                (sid,),
                assess.rubric_sheet(data),
            )
        )
        if vocabulary.vocabulary(data):
            result.append(
                Page(
                    f"{sid}-vocabulary.html",
                    f"{name}: vocabulary list",
                    "vocabulary",
                    (sid,),
                    vocabulary.word_list_sheet(data),
                    kind_source("vocabulary", data),
                )
            )
            result.append(
                Page(
                    f"{sid}-vocab-test.html",
                    f"{name}: vocabulary self-test",
                    "vocab-test",
                    (sid,),
                    vocabulary.self_test_sheet(data),
                    kind_source("vocab-test", data),
                )
            )
        if reading.entries(sid):
            result.append(
                Page(
                    f"{sid}-reading.html",
                    f"{name}: reading passages",
                    "reading",
                    (sid,),
                    reading.sheet(sid),
                    kind_source("reading", data),
                )
            )
        result.append(
            Page(
                f"{sid}-confusables.html",
                f"{name}: confusable letters, tell them apart",
                "confusables",
                (sid,),
                confusables.tell_apart_sheet(data),
                kind_source("confusables", data),
            )
        )
        result.append(
            Page(
                f"{sid}-minimal-pairs.html",
                f"{name}: confusable letters, minimal pairs",
                "minimal-pairs",
                (sid,),
                confusables.minimal_pairs_sheet(data),
                kind_source("minimal-pairs", data),
            )
        )
        result.append(
            Page(
                f"{sid}-confusables-review.html",
                f"{name}: confusable letters, review pack (no log read)",
                "confusables-review",
                (sid,),
                confusables.review_sheet(data, [], start),
                kind_source("confusables-review", data, start),
            )
        )
        for paper_id in workbook.PAPERS:
            result.append(
                Page(
                    workbook.filename(sid, paper_id),
                    f"{name}: workbook ({workbook.PAPERS[paper_id].name})",
                    f"workbook-{paper_id}",
                    (sid,),
                    workbook.workbook(data, paper_id),
                )
            )

    rot = daily.rotation()
    for i in range(len(rot)):
        day = start + timedelta(days=i)
        picked = daily.pick(day, rot)
        script = picked["script"]
        result.append(
            Page(
                f"daily-{day.isoformat()}.html",
                f"Daily page {day.isoformat()}: {script['name']}",
                "daily",
                (script["id"],),
                daily.daily(day, 1),
                picked["passage"]["text"],
            )
        )

    cat = load_script_catalog()
    for spec in cat.scripts:
        result.append(
            Page(
                f"glyph-{spec.id}.html",
                f"{spec.name}: exemplar glyph sheet",
                "glyph",
                files_for_catalog(spec.id),
                render_glyph_sheet(spec.id, catalog=cat),
                "\n".join(g.glyph for g in spec.exemplars),
            )
        )

    doc = hands.load_hands()
    for hand in doc["hands"]:
        result.append(
            Page(
                f"hand-{hand['id']}.html",
                f"Latin hand: {hand['name']}",
                "hand",
                ("latin",),
                hands.hand_sheet(hand),
                "\n".join([*(x["letter"] for x in hand["letters"]), hand["copy"]["text"]]),
            )
        )

    net = load_lexical_network()
    every_group: set[str] = set()
    for cluster in net.clusters:
        view = concept_view(cluster.id, network=net)
        groups_of = sorted({g for c in view.scripts for g in files_for_catalog(c)})
        every_group.update(groups_of)
        result.append(
            Page(
                concept_filename(cluster.id),
                f"Concept: {cluster.title}",
                "concept",
                (CROSS, *groups_of),
                render_concept_sheet(cluster.id, network=net),
            )
        )

    result.append(
        Page(
            INDEX_FILENAME,
            "Concepts: one meaning across the scripts (index)",
            "concept",
            (CROSS, *sorted(every_group)),
            render_concepts_index(network=net),
        )
    )
    result.append(
        Page(
            "do-not-confuse.html",
            "Do not confuse: look-alike letters across scripts",
            "reference",
            (CROSS,),
            render_do_not_confuse_sheet(None),
        )
    )
    result.append(
        Page(
            "atlas.html",
            "Comparative script, root and canon atlas",
            "reference",
            (CROSS,),
            render_atlas(),
        )
    )
    result.append(
        Page(
            "typology-atlas.html",
            "Typology atlas: how each writing system works",
            "reference",
            (CROSS, *scripts.available()),
            typology_atlas.render(),
        )
    )
    for fam in family_history.families():
        files = [g for cid in family_history.members(fam) for g in files_for_catalog(cid)]
        result.append(
            Page(
                family_history.page_name(fam),
                f"History: {fam.name}",
                "reference",
                (CROSS, *files),
                family_history.render(fam),
            )
        )
    result.append(
        Page(
            "opening-passages.html",
            "Opening passages: multi-script practice sheet",
            "reference",
            (CROSS,),
            render_practice_sheet(),
        )
    )
    built = plan.build_plan(start)
    result.append(
        Page(
            f"plan-{start.isoformat()}.html",
            f"12-week study plan from {start.isoformat()} ({built.track})",
            "plan",
            (CROSS,),
            plan.render_plan(built),
        )
    )
    result.extend(contents_pages(result, start))
    return result


CONTENTS_CSS = """
body { font: 10pt/1.35 "Noto Sans", FALLBACK_FONTS, sans-serif; color: #111;
  background: #fff; margin: 0; }
h1 { font-size: 16pt; margin: 0 0 2mm; }
p.sub { margin: 0 0 4mm; color: #444; }
table.contents { width: 100%; border-collapse: collapse; table-layout: fixed; }
table.contents th, table.contents td { border-bottom: 0.3mm solid #bbb; padding: 1mm 1.5mm;
  text-align: left; vertical-align: top; overflow-wrap: anywhere; }
table.contents th { border-bottom: 0.5mm solid #111; font-size: 9pt; }
table.contents tr { break-inside: avoid; }
table.contents thead { display: table-header-group; }
col.n { width: 7%; } col.t { width: 33%; } col.e { width: 18%; } col.s { width: 17%; }
col.l { width: 25%; }
td.n { text-align: right; font-variant-numeric: tabular-nums; }
.file { display: block; color: #555; font-size: 8pt; }
a { color: inherit; text-decoration: none; }
.none { color: #777; }
"""


def contents_filename(group: str) -> str:
    """The file name of a script's contents page."""
    return f"contents-{group}.html"


def _letters_text(letters: tuple[Letter, ...], group: str) -> tuple[str, bool]:
    """The letters cell of a contents row: (text, whether it is in the script)."""
    own = [letter for letter in letters if letter.script == group]
    if not own:
        return "none", False
    total = len(inventory(group))
    if len(own) == total:
        return f"all {total} letters", False
    return " ".join(letter.glyph for letter in own), True


def render_contents(group: Group, listed: list[Page], start: date) -> str:
    """A script's printable contents page: every page filed under it, once each."""
    font = scripts.load(group.key)["font"] if group.key in scripts.available() else None
    rows = []
    for n, p in enumerate(listed, 1):
        t = tags(p)
        text, in_script = _letters_text(t.letters, group.key)
        if in_script and font:
            cell = f'<span style="font-family:{escape(font)}">{escape(text)}</span>'
        else:
            cell = f'<span class="none">{escape(text)}</span>' if text == "none" else escape(text)
        stages = "; ".join(STAGE_LABEL[s] for s in t.stages)
        rows.append(
            f'<tr><td class="n">{n}</td><td><a href="{escape(p.filename)}">{escape(p.title)}</a>'
            f'<span class="file">{escape(p.filename)}</span></td>'
            f"<td>{escape(EXERCISE_LABEL[t.exercise])}</td><td>{escape(stages)}</td>"
            f"<td>{cell}</td></tr>"
        )
    return (
        "<!doctype html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{escape(group.name)}: contents</title>"
        f"<style>{paper.get(paper.DEFAULT).page_rule()}\n{paper.page_css(CONTENTS_CSS)}</style>"
        "</head><body>"
        f"<h1>{escape(group.name)}: contents</h1>"
        f'<p class="sub">{len(listed)} pages of the hand-script sheets for '
        f"{escape(group.name)}, each listed once, in the order of the index. Daily pages "
        f"and the plan start {start.isoformat()}. Stages are those of the 12-week plan.</p>"
        '<table class="contents"><colgroup><col class="n"><col class="t"><col class="e">'
        '<col class="s"><col class="l"></colgroup>'
        "<thead><tr><th>#</th><th>Sheet (file)</th><th>Exercise</th><th>Stage</th>"
        "<th>Letters</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></body></html>\n"
    )


def contents_pages(sheet_pages: list[Page], start: date) -> list[Page]:
    """One contents page per script group that has pages (cross-script pages have none)."""
    out = []
    for g in groups():
        if g.key == CROSS:
            continue
        listed = [p for p in sheet_pages if g.key in p.groups]
        if not listed:
            continue
        out.append(
            Page(
                contents_filename(g.key),
                f"{g.name}: contents",
                "contents",
                (g.key,),
                render_contents(g, listed, start),
            )
        )
    return out


INDEX_CSS = """
:root { color-scheme: light; }
body { font: 1rem/1.45 system-ui, -apple-system, "Segoe UI", "Noto Sans", sans-serif;
  margin: 0 auto; max-width: 980px; padding: 16px; color: #111; background: #fff; }
h1 { font-size: 1.6rem; margin: 0 0 4px; }
h2 { font-size: 1.25rem; border-bottom: 1px solid #ccc; padding-bottom: 4px; margin-top: 28px; }
h3 { font-size: 1.05rem; margin: 18px 0 4px; }
p.lede { color: #444; margin: 0 0 12px; }
.search { position: sticky; top: 0; background: #fff; padding: 8px 0; z-index: 1; }
.search input { width: 100%; box-sizing: border-box; font: inherit; padding: 8px 10px;
  border: 1px solid #888; border-radius: 4px; }
nav.toc a { margin-right: 12px; }
ul { margin: 0; padding-left: 20px; }
li { margin: 2px 0; }
.kind { color: #666; font-size: 0.9em; }
.facets { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 8px;
  margin: 8px 0; }
.facets label { display: block; font-size: 0.9em; color: #444; }
.facets select, .facets input { width: 100%; box-sizing: border-box; font: inherit;
  padding: 6px 8px; border: 1px solid #888; border-radius: 4px; background: #fff; }
.tags { display: block; color: #555; font-size: 0.85em; }
.tags .letters { color: #222; overflow-wrap: anywhere;
  font-family: "Noto Sans", FALLBACK_FONTS, sans-serif; }
#shown { color: #444; font-size: 0.9em; }
.count { color: #666; font-weight: normal; font-size: 0.9em; }
[hidden] { display: none !important; }
.skip-link { position: absolute; left: -10000px; top: auto; width: 1px; height: 1px;
  margin: -1px; padding: 0; overflow: hidden; border: 0; }
.skip-link:focus { position: fixed; top: 6px; left: 16px; z-index: 10000;
  width: auto; height: auto; margin: 0; padding: 6px 10px;
  border: 1px solid #888; border-radius: 4px; background: #fff; color: #111;
  text-decoration: none; font: inherit; }
:focus-visible { outline: 3px solid #0b57d0; outline-offset: 2px; }
@media screen and (prefers-color-scheme: dark) {
  :root { color-scheme: dark; }
  :focus-visible { outline-color: #ffd23c; }
  .facets label, #shown { color: #aaa; }
  body { color: #e5e5e5; background: #111; }
  .search { background: #111; }
  .search input { background: #1a1a1a; border-color: #555; color: #e5e5e5; }
  .facets select, .facets input { background: #1a1a1a; border-color: #555; color: #e5e5e5; }
  h2 { border-bottom-color: #555; }
  p.lede, .kind, .count, nav.toc a { color: #aaa; }
  .tags { color: #888; }
  .tags .letters { color: #e5e5e5; }
  a { color: #8ab4f8; }
  .skip-link:focus { background: #1a1a1a; border-color: #555; color: #e5e5e5; }
  .hs-site-bar a, .hs-site-bar button { background: #1a1a1a; border-color: #555; color: #e5e5e5; }
}
@media print { .search, .facets, nav.toc, .skip-link { display: none !important; }
  :focus-visible { outline: none !important; }
  body { color: #111 !important; background: #fff !important; }
  .search input, .facets select, .facets input { color: #111 !important;
    background: #fff !important; border-color: #888 !important; }
  h2 { border-bottom-color: #ccc !important; }
  p.lede, .kind, .count, nav.toc a, .tags { color: #444 !important; }
  .tags .letters { color: #222 !important; }
  a { color: #111 !important; }
  .hs-site-bar a, .hs-site-bar button { color: #111 !important; background: #fff !important;
    border-color: #888 !important; }
}
"""

INDEX_JS = """
(function () {
  var box = document.getElementById('q');
  var facets = {
    script: document.getElementById('f-script'),
    letter: document.getElementById('f-letter'),
    exercise: document.getElementById('f-exercise'),
    stage: document.getElementById('f-stage')
  };
  var items = Array.prototype.slice.call(document.querySelectorAll('[data-search]'));
  var sections = Array.prototype.slice.call(document.querySelectorAll('[data-section]'));
  var listings = Array.prototype.slice.call(document.querySelectorAll('[data-listing]'));
  var empty = document.getElementById('none');
  var count = document.getElementById('shown');
  function fold(s) {
    s = s.trim();
    if (s.normalize) { s = s.normalize('NFC'); }
    return s.toLowerCase();
  }
  function word(s) {
    s = fold(s);
    var i = s.indexOf('(');
    if (i >= 0) { s = s.slice(0, i).trim(); }
    return s.split(/\s+/).join('_');
  }
  function has(el, attr, value) {
    return (' ' + (el.getAttribute(attr) || '') + ' ').indexOf(' ' + value + ' ') !== -1;
  }
  function apply() {
    var q = fold(box.value);
    var f = {
      script: facets.script.value,
      letter: word(facets.letter.value),
      exercise: facets.exercise.value,
      stage: facets.stage.value
    };
    var faceted = !!(f.script || f.letter || f.exercise || f.stage);
    var shown = 0;
    var found = 0;
    items.forEach(function (el) {
      var hit = !q || el.getAttribute('data-search').indexOf(q) !== -1;
      if (el.hasAttribute('data-file')) {
        hit = hit && (!f.script || has(el, 'data-scripts', f.script));
        hit = hit && (!f.letter || has(el, 'data-letters', f.letter));
        hit = hit && (!f.exercise || el.getAttribute('data-exercise') === f.exercise);
        hit = hit && (!f.stage || has(el, 'data-stages', f.stage));
        if (hit) { found++; }
      } else if (faceted) {
        hit = false;
      }
      el.hidden = !hit;
      if (hit) { shown++; }
    });
    sections.forEach(function (sec) {
      sec.hidden = !sec.querySelector('[data-search]:not([hidden])');
    });
    listings.forEach(function (el) { el.hidden = faceted; });
    count.textContent = found + (found === 1 ? ' sheet' : ' sheets');
    empty.hidden = shown > 0;
  }
  if (location.hash.length > 1) {
    var params = location.hash.slice(1).split('&');
    params.forEach(function (pair) {
      var i = pair.indexOf('=');
      if (i < 0) { return; }
      var key = pair.slice(0, i);
      var value = decodeURIComponent(pair.slice(i + 1));
      if (key === 'q') { box.value = value; }
      if (facets[key]) { facets[key].value = value; }
    });
  }
  box.addEventListener('input', apply);
  Object.keys(facets).forEach(function (k) {
    facets[k].addEventListener(k === 'letter' ? 'input' : 'change', apply);
  });
  apply();
})();
"""


def _search_terms(page: Page, by_key: dict[str, Group]) -> str:
    terms: list[str] = []
    for g in page.groups:
        terms.extend(by_key[g].terms)
    terms.append(page.title)
    return escape(" ".join(terms).lower())


def _letter_tokens(letters: tuple[Letter, ...]) -> str:
    return " ".join(dict.fromkeys(t for letter in letters for t in letter.tokens))


def _catalog_entry(p: Page, by_key: dict[str, Group]) -> str:
    """One row of the "find a sheet" list: the page with its tags as filter attributes."""
    t = tags(p)
    names = ", ".join(by_key[g].name for g in t.scripts)
    stages = "; ".join(STAGE_LABEL[s] for s in t.stages)
    letters_shown = ""
    if t.letters:
        parts = []
        for g in t.scripts:
            own = [letter for letter in t.letters if letter.script == g]
            if not own:
                continue
            if len(own) == len(inventory(g)):
                parts.append(f"{by_key[g].name}: all {len(own)} letters")
            else:
                parts.append(f"{by_key[g].name}: " + " ".join(letter.glyph for letter in own))
        letters_shown = f' · <span class="letters">{escape(" | ".join(parts))}</span>'
    return (
        f'<li data-file data-search="{_search_terms(p, by_key)}" '
        f'data-scripts="{escape(" ".join(t.scripts))}" '
        f'data-letters="{escape(_letter_tokens(t.letters))}" '
        f'data-exercise="{escape(t.exercise)}" data-stages="{escape(" ".join(t.stages))}">'
        f'<a href="{escape(p.filename)}">{escape(p.title)}</a>'
        f'<span class="tags">{escape(names)} · {escape(EXERCISE_LABEL[t.exercise])} · '
        f"{escape(stages)}{letters_shown}</span></li>"
    )


def _options(label: str, pairs: list[tuple[str, str]]) -> str:
    opts = "".join(f'<option value="{escape(k)}">{escape(v)}</option>' for k, v in pairs)
    return f'<option value="">{escape(label)}</option>{opts}'


def render_index(all_pages: list[Page], start: date) -> str:
    """The index: every page once in a filterable list, then by script and by kind."""
    grps = groups()
    by_key = {g.key: g for g in grps}
    for p in all_pages:
        for g in p.groups:
            if g not in by_key:
                raise ValueError(f"page {p.filename} lists unknown script group {g!r}")
        tags(p)  # every kind has an exercise type and stages

    catalog = "".join(_catalog_entry(p, by_key) for p in all_pages)
    used = {g for p in all_pages for g in p.groups}
    script_opts = [(g.key, g.name) for g in grps if g.key in used]
    kinds_used = {p.kind for p in all_pages}
    exercise_opts = [
        (k, v) for k, v in EXERCISES if any(KIND_EXERCISE[kind] == k for kind in kinds_used)
    ]
    stage_opts = [(k, v) for k, v in STAGES if any(k in KIND_STAGES[kind] for kind in kinds_used)]
    contents_links = " ".join(
        f'<a href="{escape(p.filename)}">{escape(by_key[p.groups[0]].name)}</a>'
        for p in all_pages
        if p.kind == "contents"
    )

    script_parts = []
    for grp in grps:
        listed = [p for p in all_pages if grp.key in p.groups]
        if not listed:
            continue
        terms = escape(" ".join(grp.terms).lower())
        rows = "".join(
            f'<li data-search="{terms} {escape(p.title.lower())}"><a href="{escape(p.filename)}">'
            f'{escape(p.title)}</a> <span class="kind">({escape(KIND_LABEL[p.kind])})</span></li>'
            for p in listed
        )
        script_parts.append(
            f'<section data-section id="script-{escape(grp.key)}"><h3>{escape(grp.name)} '
            f'<span class="count">{len(listed)} pages</span></h3><ul>{rows}</ul></section>'
        )

    kind_parts = []
    for kind, label in KINDS:
        listed = [p for p in all_pages if p.kind == kind]
        if not listed:
            continue
        rows = "".join(
            f'<li data-search="{_search_terms(p, by_key)}"><a href="{escape(p.filename)}">'
            f"{escape(p.title)}</a></li>"
            for p in listed
        )
        kind_parts.append(
            f'<section data-section id="kind-{escape(kind)}"><h3>{escape(label)} '
            f'<span class="count">{len(listed)}</span></h3><ul>{rows}</ul></section>'
        )

    return (
        "<!doctype html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        "<title>hand-script sheets</title>"
        f"<style>{INDEX_CSS.replace('FALLBACK_FONTS', paper.FALLBACK_FONTS)}</style></head><body>"
        '<a href="#content" class="skip-link">Skip to content</a>'
        '<h1 id="content" tabindex="-1">hand-script sheets</h1>'
        f'<p class="lede">{len(all_pages)} printable pages, generated from the data files. '
        f"Daily pages and the plan start {start.isoformat()}. Open any page and use its "
        "<em>Print</em> button (top right; it is not printed). Workbooks print on the paper "
        "named in their title, scale 100%, headers and footers off.</p>"
        '<div class="search"><label for="q">Search by script name or title</label> '
        '<input id="q" type="search" placeholder="e.g. Greek, Devanagari, runes" '
        'autocomplete="off"></div>'
        '<div class="facets">'
        f'<div><label for="f-script">Script</label><select id="f-script">'
        f"{_options('Any script', script_opts)}</select></div>"
        '<div><label for="f-letter">Letter (type it, its name or transliteration)</label>'
        '<input id="f-letter" type="search" placeholder="e.g. ж, alef, ka" autocomplete="off">'
        "</div>"
        f'<div><label for="f-exercise">Exercise type</label><select id="f-exercise">'
        f"{_options('Any exercise', exercise_opts)}</select></div>"
        f'<div><label for="f-stage">Study-plan stage</label><select id="f-stage">'
        f"{_options('Any stage', stage_opts)}</select></div>"
        "</div>"
        '<p id="none" hidden>No page matches.</p>'
        '<nav class="toc"><a href="#find">Find a sheet</a><a href="#by-script">By script</a>'
        '<a href="#by-kind">By kind of sheet</a></nav>'
        f'<p class="contents-links">Printable contents per script: {contents_links}</p>'
        '<section id="find"><h2>Find a sheet <span class="count" id="shown">'
        f"{len(all_pages)} sheets</span></h2>"
        f'<ul id="catalog">{catalog}</ul></section>'
        f'<div data-listing><h2 id="by-script">By script</h2>{"".join(script_parts)}</div>'
        f'<div data-listing><h2 id="by-kind">By kind of sheet</h2>{"".join(kind_parts)}</div>'
        f"<script>{INDEX_JS}</script></body></html>\n"
    )


def build_site(
    out: Path,
    start: date,
    paper_id: str = paper.DEFAULT,
    *,
    bundle_fonts: bool = False,
    font_dir: str | Path | None = None,
    registry: dict | None = None,
) -> list[Path]:
    """Write every page and `index.html` into `out`; return the written paths, index last.

    Every sheet is set for `paper_id` ('a4' or 'letter'); the workbooks, which come
    in both sizes, keep their own. With `bundle_fonts`, the registered faces the pages
    name are checked in `font_dir` (default `$HAND_SCRIPT_FONTS` or `fonts/`) against
    `registry` (default `fonts.json`) before anything is written, copied into
    `out/fonts/` with their licence text, and every page gets `@font-face` rules for
    the families its CSS names (`site_fonts`); the fonts' paths come before the index.

    Raises:
        fonts.FontsError: With `bundle_fonts`, if a face is missing or differs.
    """
    paper.get(paper_id)
    all_pages = pages(start)
    names = [p.filename for p in all_pages]
    dupes = sorted({n for n in names if names.count(n) > 1})
    if dupes or "index.html" in names:
        raise ValueError(f"duplicate page file names: {dupes or ['index.html']}")
    rendered = []
    for p in all_pages:
        html = p.html if p.kind.startswith("workbook") else paper.apply(p.html, paper_id)
        rendered.append((out / p.filename, add_bar(html)))
    rendered.append((out / "index.html", render_index(all_pages, start)))
    font_paths: list[Path] = []
    families: list[str] = []
    if bundle_fonts:
        named = {f for _p, html in rendered for f in site_fonts.named_families(html, registry)}
        faces = (registry or fonts.load())["faces"]
        families = [f["family"] for f in faces if f["family"] in named]
        site_fonts.verified_files(families, font_dir, registry)
        rendered = [(path, site_fonts.add_font_faces(html, registry)) for path, html in rendered]
    out.mkdir(parents=True, exist_ok=True)
    if bundle_fonts:
        font_paths = site_fonts.bundle(out, families, font_dir, registry)
    written = []
    for path, html in rendered[:-1]:
        path.write_text(html, encoding="utf-8")
        written.append(path)
    written.extend(font_paths)
    index, html = rendered[-1]
    index.write_text(html, encoding="utf-8")
    manifest = out / site_verify.MANIFEST_NAME
    manifest.write_bytes(
        site_verify.build_manifest(out, [*written, index], __version__, start.isoformat())
    )
    written.extend([manifest, index])
    return written
