"""One digital exemplar and one paper source per script (`hand-script.study-resources/1`)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any

from hand_script.scripts import ScriptCatalog, load_script_catalog

EXPECTED_SCHEMA = "hand-script.study-resources/1"

# Sheets every alphabet data file must have committed in `sheets/` (`<file>-<kind>.html`).
REQUIRED_SHEET_KINDS = ("letters", "copy", "conventions", "key", "rubric")
# Sheets that exist only for files with the matching data (forms table, joining, marks).
OPTIONAL_SHEET_KINDS = ("forms", "joining", "marks")
# Committed exemplar glyph sheets, keyed by catalog script id.
GLYPH_SHEETS = {
    "greek": "greek_alphabet.glyph.html",
    "kanji": "kanji_radicals.glyph.html",
    "arabic": "arabic_abjad.glyph.html",
    "devanagari": "devanagari_abugida.glyph.html",
}
WORKBOOK_PAPERS = ("a4", "letter")


class StudyResourceError(ValueError):
    """Raised when `study_resources.json` breaks a structural or reference invariant."""


@dataclass(frozen=True)
class DigitalExemplar:
    """An established online reference for a script."""

    title: str
    publisher: str
    url: str
    license: str
    use: str

    def citation(self) -> str:
        """Return a one-line citation: publisher, title, URL, licence."""
        return f"{self.publisher}, {self.title}. {self.url} ({self.license})."


@dataclass(frozen=True)
class PaperSource:
    """A printed book for a script, fully cited."""

    author: str
    title: str
    place: str
    publisher: str
    year: int
    use: str

    def citation(self) -> str:
        """Return the citation as Author, Title (Place: Publisher, Year)."""
        return f"{self.author}, {self.title} ({self.place}: {self.publisher}, {self.year})."


@dataclass(frozen=True)
class ScriptResources:
    """The digital and paper pairing for one script."""

    script: str
    digital: DigitalExemplar
    paper: PaperSource


@dataclass(frozen=True)
class StudyResources:
    """Validated study-resource registry."""

    schema: str
    scope: str
    aliases: dict[str, str]
    resources: tuple[ScriptResources, ...]

    def for_script(self, script_id: str) -> ScriptResources:
        """Return the pairing for a catalog id or an alphabet-file alias (e.g. `persian`).

        Raises:
            KeyError: If neither a script nor an alias has that id.
        """
        target = self.aliases.get(script_id, script_id)
        for res in self.resources:
            if res.script == target:
                return res
        known = ", ".join(sorted([r.script for r in self.resources] + list(self.aliases)))
        raise KeyError(f"no study resources for '{script_id}' (known: {known})")

    def coverage_gaps(self, catalog: ScriptCatalog) -> tuple[str, ...]:
        """Return catalog script ids that have no resource pairing."""
        covered = {r.script for r in self.resources}
        return tuple(s.id for s in catalog.scripts if s.id not in covered)


def _require_str(mapping: dict[str, Any], key: str, ctx: str) -> str:
    val = mapping.get(key)
    if not isinstance(val, str) or not val.strip():
        raise StudyResourceError(f"{ctx}: missing or empty string '{key}'")
    return val


def parse_study_resources(
    raw: dict[str, Any], script_catalog: ScriptCatalog | None = None
) -> StudyResources:
    """Validate a decoded `study_resources.json` document.

    Raises:
        StudyResourceError: On an unknown or duplicate script, a non-HTTPS URL, a
            missing citation field, an implausible year, or an alias to an unknown script.
    """
    if not isinstance(raw, dict):
        raise StudyResourceError("study resources root must be a JSON object")
    schema = _require_str(raw, "schema", "study-resources")
    if schema != EXPECTED_SCHEMA:
        raise StudyResourceError(
            f"study-resources: unsupported schema '{schema}' (expected '{EXPECTED_SCHEMA}')"
        )
    catalog = script_catalog or load_script_catalog()
    known = set(catalog.by_id())

    aliases_raw = raw.get("aliases", {})
    if not isinstance(aliases_raw, dict):
        raise StudyResourceError("study-resources.aliases must be an object")
    for alias, target in aliases_raw.items():
        if target not in known:
            raise StudyResourceError(f"alias '{alias}' points to unknown script '{target}'")

    entries = raw.get("resources")
    if not isinstance(entries, list) or not entries:
        raise StudyResourceError("study-resources.resources must be a non-empty list")
    out: list[ScriptResources] = []
    seen: set[str] = set()
    for idx, entry in enumerate(entries):
        ctx = f"resources[{idx}]"
        if not isinstance(entry, dict):
            raise StudyResourceError(f"{ctx} must be an object")
        sid = _require_str(entry, "script", ctx)
        if sid not in known:
            raise StudyResourceError(f"{ctx}: unknown script '{sid}'")
        if sid in seen:
            raise StudyResourceError(f"{ctx}: duplicate script '{sid}'")
        seen.add(sid)
        d = entry.get("digital")
        p = entry.get("paper")
        if not isinstance(d, dict) or not isinstance(p, dict):
            raise StudyResourceError(f"{ctx}: needs both a 'digital' and a 'paper' object")
        url = _require_str(d, "url", f"{ctx}.digital")
        if not url.startswith("https://"):
            raise StudyResourceError(f"{ctx}.digital: url must use https")
        year = p.get("year")
        if not isinstance(year, int) or isinstance(year, bool) or not 1450 <= year <= 2100:
            raise StudyResourceError(f"{ctx}.paper: year must be an integer publication year")
        out.append(
            ScriptResources(
                script=sid,
                digital=DigitalExemplar(
                    title=_require_str(d, "title", f"{ctx}.digital"),
                    publisher=_require_str(d, "publisher", f"{ctx}.digital"),
                    url=url,
                    license=_require_str(d, "license", f"{ctx}.digital"),
                    use=_require_str(d, "use", f"{ctx}.digital"),
                ),
                paper=PaperSource(
                    author=_require_str(p, "author", f"{ctx}.paper"),
                    title=_require_str(p, "title", f"{ctx}.paper"),
                    place=_require_str(p, "place", f"{ctx}.paper"),
                    publisher=_require_str(p, "publisher", f"{ctx}.paper"),
                    year=year,
                    use=_require_str(p, "use", f"{ctx}.paper"),
                ),
            )
        )
    return StudyResources(
        schema=schema,
        scope=_require_str(raw, "scope", "study-resources"),
        aliases=dict(aliases_raw),
        resources=tuple(out),
    )


def load_study_resources(
    path: Path | None = None, script_catalog: ScriptCatalog | None = None
) -> StudyResources:
    """Load and validate the study-resource registry from `path` or the packaged data."""
    if path is None:
        raw_text = (
            resources.files("hand_script.data")
            .joinpath("study_resources.json")
            .read_text(encoding="utf-8")
        )
    else:
        raw_text = path.read_text(encoding="utf-8")
    return parse_study_resources(json.loads(raw_text), script_catalog=script_catalog)


@dataclass(frozen=True)
class LocalSheet:
    """One local printable resource of a script: a committed sheet or a generated workbook."""

    kind: str
    file: str
    path: str
    generated: bool
    exists: bool


def default_sheets_dir() -> Path:
    """Return `./sheets` when it exists, else the `sheets/` of the source checkout."""
    cwd = Path("sheets")
    if cwd.is_dir():
        return cwd
    return Path(__file__).resolve().parents[2] / "sheets"


def alphabet_files(
    registry: StudyResources, catalog: ScriptCatalog, files: list[str], script_id: str
) -> tuple[str, ...]:
    """Return the alphabet data files of a catalog script: its own id, plus its aliases."""
    own = [f for f in files if f == script_id and script_id in catalog.by_id()]
    via_alias = [f for f in files if registry.aliases.get(f) == script_id]
    return tuple(sorted(set(own + via_alias)))


def local_sheets(
    script_id: str,
    registry: StudyResources | None = None,
    sheets_dir: Path | None = None,
    catalog: ScriptCatalog | None = None,
    files: list[str] | None = None,
) -> tuple[LocalSheet, ...]:
    """Return the local printable resources for a catalog script id or alias.

    Each alphabet data file of the script contributes its letter sheet, copy lines,
    numerals/punctuation/dates sheet, answer key and rubric, plus the forms, joining and
    marks sheets where the file has them, and its generated workbooks (A4 and Letter).
    A script with an exemplar glyph sheet lists it too. `exists` is checked against
    `sheets_dir` for committed sheets; workbooks are generated on demand, so they are
    listed with `generated=True` and `exists=False`.

    Raises:
        KeyError: If the id is neither a script nor an alias.
    """
    from hand_script import scripts as alphabet_scripts

    reg = registry or load_study_resources()
    cat = catalog or load_script_catalog()
    base = sheets_dir if sheets_dir is not None else default_sheets_dir()
    available = files if files is not None else alphabet_scripts.available()
    sid = reg.for_script(script_id).script
    out: list[LocalSheet] = []

    def committed(kind: str, file: str, name: str) -> LocalSheet:
        return LocalSheet(kind, file, f"sheets/{name}", False, (base / name).is_file())

    for file in alphabet_files(reg, cat, available, sid):
        for kind in REQUIRED_SHEET_KINDS:
            out.append(committed(kind, file, f"{file}-{kind}.html"))
        for kind in OPTIONAL_SHEET_KINDS:
            name = f"{file}-{kind}.html"
            if (base / name).is_file():
                out.append(committed(kind, file, name))
        for paper in WORKBOOK_PAPERS:
            out.append(
                LocalSheet(
                    f"workbook-{paper}",
                    file,
                    f"workbooks/{file}-workbook-{paper}.html",
                    True,
                    False,
                )
            )
    if sid in GLYPH_SHEETS:
        out.append(committed("glyph", sid, GLYPH_SHEETS[sid]))
    return tuple(out)


def check_resources(
    registry: StudyResources | None = None,
    sheets_dir: Path | None = None,
    catalog: ScriptCatalog | None = None,
    files: list[str] | None = None,
) -> tuple[str, ...]:
    """Return every problem found in the pairings; an empty tuple means complete.

    Checks that each catalog script has a digital and a paper pairing, that every
    alphabet data file resolves to a catalog script, that each script has at least one
    alphabet file, and that every committed sheet it lists exists.
    """
    from hand_script import scripts as alphabet_scripts

    reg = registry or load_study_resources()
    cat = catalog or load_script_catalog()
    available = files if files is not None else alphabet_scripts.available()
    problems = [f"script '{g}' has no digital and paper pairing" for g in reg.coverage_gaps(cat)]
    known = set(cat.by_id())
    for file in available:
        if reg.aliases.get(file, file) not in known:
            problems.append(f"alphabet file '{file}' maps to no catalog script")
    for res in reg.resources:
        if not alphabet_files(reg, cat, available, res.script):
            problems.append(f"script '{res.script}' has no alphabet data file")
            continue
        for sheet in local_sheets(res.script, reg, sheets_dir, cat, available):
            if not sheet.generated and not sheet.exists:
                problems.append(f"script '{res.script}': missing {sheet.kind} sheet {sheet.path}")
    return tuple(problems)
