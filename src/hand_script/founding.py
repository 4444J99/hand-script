"""Founding texts per language pathway (`hand-script.founding-texts/1`)."""

from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any

from hand_script.curriculum import LanguageMap, load_language_map

EXPECTED_SCHEMA = "hand-script.founding-texts/1"
VALID_VERIFICATION = frozenset({"certain", "needs-verification"})
VALID_PUBLIC_DOMAIN = frozenset({"public-domain", "not-public-domain", "needs-verification"})
VALID_EDITION_STATUS = frozenset({"confident", "needs-verification"})
# `surface`: each glossed form appears verbatim in the text. `sandhi-resolved`: forms are
# the underlying words before sandhi joins them (Sanskrit pada-pāṭha), so they need not.
VALID_GLOSS_BASIS = frozenset({"surface", "sandhi-resolved"})


class FoundingTextError(ValueError):
    """Raised when `founding_texts.json` breaks a structural or reference invariant."""


@dataclass(frozen=True)
class GlossedWord:
    """One word of a passage with its transliteration and word-level gloss."""

    form: str
    transliteration: str
    gloss: str


@dataclass(frozen=True)
class FoundingPassage:
    """The opening (or a representative) passage of a founding text."""

    ref: str
    unicode_scripts: tuple[str, ...]
    text: str
    transliteration: str
    translation: str
    word_gloss_basis: str
    word_gloss: tuple[GlossedWord, ...]


@dataclass(frozen=True)
class FoundingText:
    """The founding text tied to one historical pathway of one language."""

    language: str
    pathway: str
    work: str
    edition: str
    edition_status: str
    public_domain: str
    public_domain_note: str
    verification: str
    verification_note: str | None
    passage: FoundingPassage | None


@dataclass(frozen=True)
class FoundingTexts:
    """Validated founding-text registry."""

    schema: str
    scope: str
    texts: tuple[FoundingText, ...]

    def for_language(self, language_id: str) -> tuple[FoundingText, ...]:
        """Return the founding texts of one language, in registry order."""
        return tuple(t for t in self.texts if t.language == language_id)

    def needing_verification(self) -> tuple[FoundingText, ...]:
        """Return the entries whose passage or edition still needs checking."""
        return tuple(
            t
            for t in self.texts
            if t.verification == "needs-verification" or t.edition_status == "needs-verification"
        )

    def coverage_gaps(self, language_map: LanguageMap) -> tuple[tuple[str, str], ...]:
        """Return (language, pathway) pairs in `languages.json` with no founding text."""
        covered = {(t.language, t.pathway) for t in self.texts}
        return tuple(
            (lang.id, pw.id)
            for lang in language_map.languages
            for pw in lang.pathways
            if (lang.id, pw.id) not in covered
        )


def _require_str(mapping: dict[str, Any], key: str, ctx: str) -> str:
    val = mapping.get(key)
    if not isinstance(val, str) or not val.strip():
        raise FoundingTextError(f"{ctx}: missing or empty string '{key}'")
    return val


def _squash(text: str) -> str:
    return "".join(ch for ch in text if not ch.isspace())


def _parse_passage(raw: Any, ctx: str) -> FoundingPassage:
    if not isinstance(raw, dict):
        raise FoundingTextError(f"{ctx} must be an object")
    scripts_raw = raw.get("unicode_scripts")
    if (
        not isinstance(scripts_raw, list)
        or not scripts_raw
        or not all(isinstance(s, str) and s.strip() for s in scripts_raw)
    ):
        raise FoundingTextError(f"{ctx}: unicode_scripts must be a non-empty list of strings")
    prefixes = tuple(scripts_raw)
    text = _require_str(raw, "text", ctx)
    for ch in text:
        if ch.isalpha() and not unicodedata.name(ch, "").startswith(prefixes):
            raise FoundingTextError(
                f"{ctx}: character U+{ord(ch):04X} ({unicodedata.name(ch, 'unnamed')}) "
                f"is outside {', '.join(prefixes)}"
            )
    basis = _require_str(raw, "word_gloss_basis", ctx)
    if basis not in VALID_GLOSS_BASIS:
        raise FoundingTextError(f"{ctx}: invalid word_gloss_basis '{basis}'")
    words_raw = raw.get("word_gloss")
    if not isinstance(words_raw, list) or not words_raw:
        raise FoundingTextError(f"{ctx}: word_gloss must be a non-empty list")
    words: list[GlossedWord] = []
    squashed = _squash(text)
    for w_idx, w in enumerate(words_raw):
        w_ctx = f"{ctx}.word_gloss[{w_idx}]"
        if not isinstance(w, dict):
            raise FoundingTextError(f"{w_ctx} must be an object")
        word = GlossedWord(
            form=_require_str(w, "form", w_ctx),
            transliteration=_require_str(w, "transliteration", w_ctx),
            gloss=_require_str(w, "gloss", w_ctx),
        )
        if basis == "surface" and _squash(word.form) not in squashed:
            raise FoundingTextError(f"{w_ctx}: form '{word.form}' does not occur in the text")
        words.append(word)
    return FoundingPassage(
        ref=_require_str(raw, "ref", ctx),
        unicode_scripts=prefixes,
        text=text,
        transliteration=_require_str(raw, "transliteration", ctx),
        translation=_require_str(raw, "translation", ctx),
        word_gloss_basis=basis,
        word_gloss=tuple(words),
    )


def parse_founding_texts(
    raw: dict[str, Any], language_map: LanguageMap | None = None
) -> FoundingTexts:
    """Validate a decoded `founding_texts.json` document.

    Raises:
        FoundingTextError: On an unknown language or pathway, a duplicate pathway, a
            status outside the allowed sets, a `certain` entry without a glossed
            passage, or a `needs-verification` entry without a note.
    """
    if not isinstance(raw, dict):
        raise FoundingTextError("founding texts root must be a JSON object")
    schema = _require_str(raw, "schema", "founding-texts")
    if schema != EXPECTED_SCHEMA:
        raise FoundingTextError(
            f"founding-texts: unsupported schema '{schema}' (expected '{EXPECTED_SCHEMA}')"
        )
    lmap = language_map or load_language_map()
    pathways = {lang.id: {pw.id for pw in lang.pathways} for lang in lmap.languages}

    texts_raw = raw.get("texts")
    if not isinstance(texts_raw, list) or not texts_raw:
        raise FoundingTextError("founding-texts.texts must be a non-empty list")
    texts: list[FoundingText] = []
    seen: set[tuple[str, str]] = set()
    refs: set[str] = set()
    for idx, entry in enumerate(texts_raw):
        ctx = f"texts[{idx}]"
        if not isinstance(entry, dict):
            raise FoundingTextError(f"{ctx} must be an object")
        language = _require_str(entry, "language", ctx)
        if language not in pathways:
            raise FoundingTextError(f"{ctx}: unknown language '{language}'")
        pathway = _require_str(entry, "pathway", ctx)
        if pathway not in pathways[language]:
            raise FoundingTextError(f"{ctx}: unknown pathway '{pathway}' for '{language}'")
        if (language, pathway) in seen:
            raise FoundingTextError(f"{ctx}: duplicate entry for {language}/{pathway}")
        seen.add((language, pathway))

        edition_status = _require_str(entry, "edition_status", ctx)
        if edition_status not in VALID_EDITION_STATUS:
            raise FoundingTextError(f"{ctx}: invalid edition_status '{edition_status}'")
        public_domain = _require_str(entry, "public_domain", ctx)
        if public_domain not in VALID_PUBLIC_DOMAIN:
            raise FoundingTextError(f"{ctx}: invalid public_domain '{public_domain}'")
        verification = _require_str(entry, "verification", ctx)
        if verification not in VALID_VERIFICATION:
            raise FoundingTextError(f"{ctx}: invalid verification '{verification}'")

        note = entry.get("verification_note")
        if note is not None and (not isinstance(note, str) or not note.strip()):
            raise FoundingTextError(f"{ctx}: verification_note must be a non-empty string")
        needs_note = verification == "needs-verification" or edition_status != "confident"
        if needs_note and note is None:
            raise FoundingTextError(f"{ctx}: unverified entries must say what to check")

        passage = None
        if "passage" in entry:
            passage = _parse_passage(entry["passage"], f"{ctx}.passage")
            if passage.ref in refs:
                raise FoundingTextError(f"{ctx}: duplicate passage ref '{passage.ref}'")
            refs.add(passage.ref)
        elif verification == "certain":
            raise FoundingTextError(f"{ctx}: a 'certain' entry must carry a glossed passage")

        texts.append(
            FoundingText(
                language=language,
                pathway=pathway,
                work=_require_str(entry, "work", ctx),
                edition=_require_str(entry, "edition", ctx),
                edition_status=edition_status,
                public_domain=public_domain,
                public_domain_note=_require_str(entry, "public_domain_note", ctx),
                verification=verification,
                verification_note=note,
                passage=passage,
            )
        )
    return FoundingTexts(
        schema=schema, scope=_require_str(raw, "scope", "founding-texts"), texts=tuple(texts)
    )


def load_founding_texts(
    path: Path | None = None, language_map: LanguageMap | None = None
) -> FoundingTexts:
    """Load and validate the founding-text registry from `path` or the packaged data."""
    if path is None:
        raw_text = (
            resources.files("hand_script.data").joinpath("founding_texts.json").read_text("utf-8")
        )
    else:
        raw_text = path.read_text(encoding="utf-8")
    return parse_founding_texts(json.loads(raw_text), language_map=language_map)


def format_founding_text(text: FoundingText) -> str:
    """Render one founding text, its edition and its glossed passage as plain text."""
    lines = [
        f"{text.language} / {text.pathway}: {text.work}",
        f"  Edition: {text.edition}"
        + (" [edition needs verification]" if text.edition_status != "confident" else ""),
        f"  Public domain: {text.public_domain} — {text.public_domain_note}",
        f"  Status: {text.verification}",
    ]
    if text.verification_note:
        lines.append(f"  Check: {text.verification_note}")
    if text.passage is not None:
        p = text.passage
        lines.append(f"  {p.ref}: {p.text}")
        lines.append(f"    {p.transliteration}")
        lines.append(f"    '{p.translation}'")
        for w in p.word_gloss:
            lines.append(f"      {w.form} = {w.transliteration} = {w.gloss}")
    return "\n".join(lines)


def audit(
    founding_texts: FoundingTexts | None = None,
    language_map: LanguageMap | None = None,
    language: str | None = None,
) -> dict[str, Any]:
    """Audit every pathway's founding text: edition, verification and passage status.

    Returns a JSON-ready dict with one row per registry entry (`entries`), the
    `(language, pathway)` pairs of `languages.json` with no entry (`coverage_gaps`), and
    `summary` counts; `language` restricts all three to one language.
    An entry counts as `needs-verification` when either its passage
    verification or its edition status is unverified.
    """
    lmap = language_map or load_language_map()
    reg = founding_texts or load_founding_texts(language_map=lmap)
    langs = [lang for lang in lmap.languages if language is None or lang.id == language]
    rows: list[dict[str, Any]] = []
    for t in reg.texts:
        if language is not None and t.language != language:
            continue
        rows.append(
            {
                "language": t.language,
                "pathway": t.pathway,
                "work": t.work,
                "edition": t.edition,
                "edition_status": t.edition_status,
                "public_domain": t.public_domain,
                "verification": t.verification,
                "verification_note": t.verification_note,
                "has_passage": t.passage is not None,
                "word_count": len(t.passage.word_gloss) if t.passage else 0,
            }
        )
    gaps = [
        {"language": lang, "pathway": pw}
        for lang, pw in reg.coverage_gaps(lmap)
        if language is None or lang == language
    ]
    unverified = sum(
        1
        for r in rows
        if r["verification"] == "needs-verification" or r["edition_status"] == "needs-verification"
    )
    return {
        "schema": "hand-script.founding-audit/1",
        "summary": {
            "pathways": sum(len(lang.pathways) for lang in langs),
            "entries": len(rows),
            "certain": len(rows) - unverified,
            "needs_verification": unverified,
            "without_passage": sum(1 for r in rows if not r["has_passage"]),
            "coverage_gaps": len(gaps),
        },
        "entries": rows,
        "coverage_gaps": gaps,
    }


def format_audit(report: dict[str, Any]) -> str:
    """Render an `audit` report as plain text."""
    s = report["summary"]
    lines = [
        f"Founding texts: {s['entries']} of {s['pathways']} pathways; "
        f"{s['certain']} certain, {s['needs_verification']} needs-verification, "
        f"{s['without_passage']} without a passage, {s['coverage_gaps']} coverage gaps"
    ]
    for r in report["entries"]:
        flag = (
            "certain"
            if r["verification"] == "certain" and r["edition_status"] == "confident"
            else "needs-verification"
        )
        words = f"{r['word_count']} words" if r["has_passage"] else "no passage"
        lines.append(
            f"  {r['language']}/{r['pathway']}: {flag} (edition {r['edition_status']}, "
            f"{r['public_domain']}, {words})"
        )
        if r["verification_note"]:
            lines.append(f"      check: {r['verification_note']}")
    for g in report["coverage_gaps"]:
        lines.append(f"  GAP: {g['language']}/{g['pathway']} has no founding text")
    return "\n".join(lines)
