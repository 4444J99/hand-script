"""Read-only installation diagnostics for :mod:`hand_script`."""

from __future__ import annotations

import hashlib
import json
import platform
import tempfile
from dataclasses import asdict, dataclass
from importlib import resources
from pathlib import Path
from typing import Any

from hand_script import __version__, alphabet_schema

EXPECTED_REGISTRIES = (
    "arabic",
    "armenian",
    "bengali",
    "cherokee",
    "confusables",
    "coptic",
    "cyrillic",
    "devanagari",
    "elder-futhark",
    "ethiopic",
    "font_licenses",
    "fonts",
    "founding_texts",
    "georgian",
    "hands",
    "hangul",
    "hanzi",
    "hebrew",
    "hiragana",
    "inventory_standards",
    "italian",
    "joining",
    "kangxi-radicals",
    "katakana",
    "languages",
    "latin",
    "lexical_network",
    "linguistics_canon",
    "lookalikes",
    "marks",
    "marks_rendering",
    "ogham",
    "old-english",
    "persian",
    "phoenician",
    "project_manifest",
    "reading_passages",
    "script_families",
    "scripts",
    "study_resources",
    "syriac",
    "tamil",
    "thai",
    "tibetan",
    "tifinagh",
    "writing_conventions",
)
MIN_PYTHON = (3, 11)
FETCH_COMMAND = "hand-script fonts --fetch"


@dataclass(frozen=True)
class Check:
    """One stable diagnostic result."""

    name: str
    status: str
    required: bool
    detail: str
    repair: str | None = None
    warning: bool = False


def _result(name: str, required: bool, action, repair: str) -> Check:
    try:
        detail = action()
    except Exception as exc:  # report the concrete exception; diagnostics must continue
        return Check(name, "FAIL", required, f"{type(exc).__name__}: {exc}", repair)
    return Check(name, "OK", required, str(detail))


def _validate_registry(name: str, raw: bytes) -> str:
    doc = json.loads(raw)
    if not isinstance(doc, dict):
        raise TypeError(f"top level is {type(doc).__name__}, expected object")
    if "letters" in doc:
        problems = alphabet_schema.validate(doc, name)
        if problems:
            raise ValueError("; ".join(problems))
    else:
        schema = doc.get("schema")
        if not isinstance(schema, str) or not schema.startswith("hand-script."):
            raise ValueError(f"missing or invalid schema: {schema!r}")
    return f"valid JSON registry ({len(raw):,} bytes)"


def run(
    *, data_dir: Path | None = None, output_dir: Path | None = None, font_dir: Path | None = None
) -> list[Check]:
    """Run diagnostics without changing package data, fonts, or the practice log."""
    checks = [
        Check(
            "python.version",
            "OK" if tuple(__import__("sys").version_info[:2]) >= MIN_PYTHON else "FAIL",
            True,
            platform.python_version(),
            None
            if tuple(__import__("sys").version_info[:2]) >= MIN_PYTHON
            else "Install Python 3.11 or newer.",
        ),
        Check("package.version", "OK", True, f"hand-script {__version__}"),
    ]
    root: Any = (
        data_dir if data_dir is not None else resources.files("hand_script").joinpath("data")
    )
    for stem in EXPECTED_REGISTRIES:
        name = f"registry.{stem}"
        filename = f"{stem}.json"
        path = root.joinpath(filename)

        def validate(path=path, stem=stem):
            return _validate_registry(stem, path.read_bytes())

        checks.append(
            _result(
                name,
                True,
                validate,
                "Reinstall hand-script from a complete, trusted wheel.",
            )
        )

    target = output_dir

    def writable() -> str:
        with tempfile.TemporaryDirectory(dir=target, prefix="hand-script-doctor-") as made:
            probe = Path(made) / "probe"
            probe.write_bytes(b"hand-script\n")
            if probe.read_bytes() != b"hand-script\n":
                raise OSError("temporary probe could not be read back")
        return f"temporary files can be created in {target or tempfile.gettempdir()}"

    checks.append(
        _result(
            "output.temporary-directory",
            True,
            writable,
            "Choose a writable directory with --output-dir or repair its permissions.",
        )
    )

    def font_readiness() -> tuple[int, int, str]:
        raw = root.joinpath("fonts.json").read_bytes()
        doc = json.loads(raw)
        faces = doc["faces"]
        directory = font_dir or Path(__import__("os").environ.get("HAND_SCRIPT_FONTS", "fonts"))
        ready = 0
        for face in faces:
            path = directory / face["file"]
            if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == face["sha256"]:
                ready += 1
        return ready, len(faces), str(directory)

    try:
        ready, total, directory = font_readiness()
        if ready == total:
            checks.append(
                Check(
                    "fonts.bundled-readiness",
                    "OK",
                    False,
                    f"{ready}/{total} faces ready in {directory}",
                )
            )
        else:
            checks.append(
                Check(
                    "fonts.bundled-readiness",
                    "OK",
                    False,
                    f"WARNING: {ready}/{total} faces ready in {directory}",
                    f"Run: {FETCH_COMMAND}",
                    True,
                )
            )
    except Exception as exc:
        checks.append(
            Check(
                "fonts.bundled-readiness",
                "FAIL",
                False,
                f"{type(exc).__name__}: {exc}",
                f"Repair the fonts registry, then run: {FETCH_COMMAND}",
                True,
            )
        )
    return checks


def as_json(checks: list[Check]) -> dict[str, Any]:
    """Return the stable machine-readable report."""
    return {
        "checks": [asdict(check) for check in checks],
        "ok": not any(c.required and c.status == "FAIL" for c in checks),
    }
