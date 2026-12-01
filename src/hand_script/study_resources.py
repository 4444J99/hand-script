"""One digital exemplar and one paper source per script (`hand-script.study-resources/1`)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any

from hand_script.scripts import ScriptCatalog, load_script_catalog

EXPECTED_SCHEMA = "hand-script.study-resources/1"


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
