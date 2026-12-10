"""Copying exercises for registry languages with no opening passage (`copying_exercises.json`).

`lexical_network.json` carries opening passages for a few languages. Every other language of
`languages.json` has one entry here: a short passage copied verbatim from a named
public-domain edition (with the URL it was read from), or the reason none is recorded.
Text is never composed or reconstructed. The passages join the opening-passages practice
sheet.
"""

from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any

from hand_script.curriculum import load_language_map
from hand_script.etymology import PracticePassage, load_lexical_network
from hand_script.scripts import load_script_catalog

EXPECTED_SCHEMA = "hand-script.copying-exercises/1"
PASSAGE_KEYS = frozenset(
    {
        "ref",
        "work",
        "script",
        "text",
        "edition",
        "url",
        "public_domain",
        "public_domain_note",
    }
)


class CopyingError(ValueError):
    """Raised when `copying_exercises.json` breaks a structural or reference invariant."""


@dataclass(frozen=True)
class CopyingEntry:
    """One language: a cited passage, or the reason it has none."""

    language: str
    passage: dict[str, str] | None
    reason: str


def _req(mapping: dict[str, Any], key: str, ctx: str) -> str:
    val = mapping.get(key)
    if not isinstance(val, str) or not val.strip():
        raise CopyingError(f"{ctx}: missing or empty string '{key}'")
    return val


def parse_copying_exercises(raw: dict[str, Any]) -> tuple[CopyingEntry, ...]:
    """Validate a decoded `copying_exercises.json` into entries.

    Every language of the registry is covered exactly once: by an opening passage in the
    lexical network, or by one entry here holding either a passage or a reason.
    """
    if raw.get("schema") != EXPECTED_SCHEMA:
        raise CopyingError(f"schema must be '{EXPECTED_SCHEMA}'")
    raw_entries = raw.get("entries")
    if not isinstance(raw_entries, list):
        raise CopyingError("entries must be a list")
    languages = {lang.id for lang in load_language_map().languages}
    with_opening = {p.language for p in load_lexical_network().passages}
    scripts = {s.id for s in load_script_catalog().scripts}
    seen: set[str] = set()
    refs: set[str] = set()
    entries: list[CopyingEntry] = []
    for idx, entry in enumerate(raw_entries):
        ctx = f"entries[{idx}]"
        if not isinstance(entry, dict):
            raise CopyingError(f"{ctx} must be an object")
        lang = _req(entry, "language", ctx)
        if lang not in languages:
            raise CopyingError(f"{ctx}: unknown language '{lang}'")
        if lang in with_opening:
            raise CopyingError(f"{ctx}: '{lang}' already has an opening passage")
        if lang in seen:
            raise CopyingError(f"{ctx}: duplicate language '{lang}'")
        seen.add(lang)
        has_passage = "passage" in entry
        has_reason = "reason" in entry
        if has_passage == has_reason:
            raise CopyingError(f"{ctx}: needs exactly one of 'passage' or 'reason'")
        if has_reason:
            if set(entry) != {"language", "reason"}:
                raise CopyingError(f"{ctx}: unknown keys in a reason entry")
            entries.append(CopyingEntry(lang, None, _req(entry, "reason", ctx)))
            continue
        if set(entry) != {"language", "passage"}:
            raise CopyingError(f"{ctx}: unknown keys")
        passage = entry["passage"]
        if not isinstance(passage, dict) or set(passage) != PASSAGE_KEYS:
            raise CopyingError(f"{ctx}: passage keys must be exactly {sorted(PASSAGE_KEYS)}")
        for key in PASSAGE_KEYS:
            _req(passage, key, f"{ctx}.passage")
        if passage["script"] not in scripts:
            raise CopyingError(f"{ctx}: unknown script '{passage['script']}'")
        if passage["public_domain"] != "public-domain":
            raise CopyingError(f"{ctx}: only public-domain editions may be recorded")
        if not passage["url"].startswith("https://"):
            raise CopyingError(f"{ctx}: url must be an https URL")
        if unicodedata.normalize("NFC", passage["text"]) != passage["text"]:
            raise CopyingError(f"{ctx}: text must be NFC")
        if passage["ref"] in refs:
            raise CopyingError(f"{ctx}: duplicate ref '{passage['ref']}'")
        refs.add(passage["ref"])
        entries.append(CopyingEntry(lang, dict(passage), ""))
    missing = sorted(languages - with_opening - seen)
    if missing:
        raise CopyingError(
            f"languages with neither an opening passage nor an entry: {', '.join(missing)}"
        )
    return tuple(entries)


def load_copying_exercises(path: Path | None = None) -> tuple[CopyingEntry, ...]:
    """Load and validate the entries from `path` or the packaged data."""
    if path is None:
        text = (
            resources.files("hand_script.data")
            .joinpath("copying_exercises.json")
            .read_text(encoding="utf-8")
        )
    else:
        text = path.read_text(encoding="utf-8")
    return parse_copying_exercises(json.loads(text))


def copying_passages() -> tuple[PracticePassage, ...]:
    """The recorded passages as practice passages, in file order."""
    out: list[PracticePassage] = []
    for entry in load_copying_exercises():
        p = entry.passage
        if p is None:
            continue
        out.append(
            PracticePassage(
                ref=p["ref"],
                work=p["work"],
                language=entry.language,
                script=p["script"],
                text=p["text"],
                transliteration="",
                gloss="",
                focus_nodes=(),
                practice_note="",
                source=f"{p['edition']}. {p['url']}",
            )
        )
    return tuple(out)


def languages_without_passage() -> tuple[str, ...]:
    """Languages with no opening passage and no recorded copying passage."""
    return tuple(e.language for e in load_copying_exercises() if e.passage is None)


def languages_without_opening() -> tuple[str, ...]:
    """Every registry language that has no opening passage in the lexical network."""
    return tuple(e.language for e in load_copying_exercises())
