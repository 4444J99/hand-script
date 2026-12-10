"""Read-only installation diagnostics for :mod:`hand_script`."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import shlex
import tempfile
from collections.abc import Callable
from dataclasses import asdict, dataclass
from importlib import resources
from pathlib import Path
from typing import Any

from hand_script import __version__, alphabet_schema, confusables, fonts, scripts

# Authoritative inventory of every shipped registry.  The names are listed
# here, not discovered from the installed data directory, so a missing file
# or a missing data directory is still a required failure rather than being
# silently dropped at import.
EXPECTED_REGISTRIES: tuple[str, ...] = (
    "arabic",
    "armenian",
    "bengali",
    "cherokee",
    "confusables",
    "coptic",
    "copying_exercises",
    "cyrillic",
    "devanagari",
    "elder-futhark",
    "ethiopic",
    "font_licenses",
    "fonts",
    "founding_texts",
    "georgian",
    "greek",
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


@dataclass(frozen=True)
class Check:
    """One stable diagnostic result."""

    name: str
    status: str
    required: bool
    detail: str
    repair: str | None = None
    warning: bool = False


def _result(name: str, required: bool, action: Callable[[], object], repair: str) -> Check:
    try:
        detail = action()
    except Exception as exc:  # report the concrete exception; diagnostics must continue
        return Check(name, "FAIL", required, f"{type(exc).__name__}: {exc}", repair)
    return Check(name, "OK", required, str(detail))


# Every non-alphabet registry and the schema it must declare.  Classification is
# by file name, never by the document's own contents: a damaged alphabet file
# that lost its ``letters`` must still be validated as an alphabet.  Every
# shipped registry not named here is an alphabet registry.
REGISTRY_SCHEMAS: dict[str, str] = {
    "confusables": "hand-script.confusables/1",
    "copying_exercises": "hand-script.copying-exercises/1",
    "font_licenses": "hand-script.font-licenses/1",
    "fonts": "hand-script.fonts/1",
    "founding_texts": "hand-script.founding-texts/1",
    "hands": "hand-script.hands/1",
    "inventory_standards": "hand-script.inventory-standards/1",
    "joining": "hand-script.joining/1",
    "languages": "hand-script.languages/1",
    "lexical_network": "hand-script.lexical-network/1",
    "linguistics_canon": "hand-script.linguistics-canon/1",
    "lookalikes": "hand-script.lookalikes/1",
    "marks": "hand-script.marks/1",
    "marks_rendering": "hand-script.marks-rendering/1",
    "project_manifest": "hand-script.manifest/1",
    "reading_passages": "hand-script.reading-passages/1",
    "script_families": "hand-script.script-families/1",
    "scripts": "hand-script.scripts/1",
    "study_resources": "hand-script.study-resources/1",
    "writing_conventions": "hand-script.conventions/1",
}


def _validate_registry(name: str, raw: bytes) -> str:
    doc = json.loads(raw)
    if not isinstance(doc, dict):
        raise TypeError(f"top level is {type(doc).__name__}, expected object")
    expected = REGISTRY_SCHEMAS.get(name)
    if expected is None:
        problems = alphabet_schema.validate(doc, name)
        if problems:
            raise ValueError("; ".join(problems))
        return f"valid alphabet registry ({len(raw):,} bytes)"
    if doc.get("schema") != expected:
        raise ValueError(f"schema is {doc.get('schema')!r}, not {expected}")
    if name == "scripts":
        scripts.parse_script_catalog(doc)
    elif name == "fonts":
        problems = fonts.validate(doc)
        if problems:
            raise ValueError("; ".join(problems))
    elif name == "confusables":
        confusables.parse(doc)
    return f"valid JSON registry ({len(raw):,} bytes)"


def _fetch_command(font_dir: Path | None) -> str:
    command = ["hand-script", "fonts", "--fetch"]
    if font_dir is not None:
        command.extend(("--font-dir", str(font_dir)))
    return shlex.join(command)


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

        def validate(path: Path = path, stem: str = stem) -> object:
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
        directory = fonts.font_dir(font_dir)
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
            fetch_command = _fetch_command(font_dir)
            checks.append(
                Check(
                    "fonts.bundled-readiness",
                    "OK",
                    False,
                    f"WARNING: {ready}/{total} faces ready in {directory}",
                    f"Run: {fetch_command}",
                    True,
                )
            )
    except Exception as exc:
        fetch_command = _fetch_command(font_dir)
        checks.append(
            Check(
                "fonts.bundled-readiness",
                "FAIL",
                False,
                f"{type(exc).__name__}: {exc}",
                f"Repair the fonts registry, then run: {fetch_command}",
                True,
            )
        )
    return checks


def as_json(checks: list[Check]) -> dict[str, Any]:
    """Return the stable machine-readable report."""
    return {
        "checks": [asdict(check) for check in checks],
        "ok": not any(c.required and c.status == "FAIL" for c in checks),
        "schema": 1,
    }


def add_arguments(parser: argparse.ArgumentParser) -> None:
    """Register the doctor options on ``parser`` (shared by both entry paths)."""
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    parser.add_argument(
        "--output-dir", type=Path, help="directory in which to test temporary output"
    )
    parser.add_argument("--font-dir", type=Path, help="directory containing downloaded fonts")


def report(args: argparse.Namespace) -> int:
    """Print the report for parsed ``args``; exit status 1 on any required failure."""
    checks = run(output_dir=args.output_dir, font_dir=args.font_dir)
    if args.json:
        print(json.dumps(as_json(checks), indent=2, sort_keys=True))
    else:
        for check in checks:
            suffix = " (optional warning)" if check.warning else ""
            print(f"{check.name}: {check.status}{suffix} — {check.detail}")
            if check.repair:
                print(f"  Repair: {check.repair}")
    return int(any(check.required and check.status == "FAIL" for check in checks))


def main(argv: list[str]) -> int:
    """Run ``hand-script doctor`` without importing :mod:`hand_script.cli`.

    The full CLI imports modules that read registries at import time, so a
    broken registry would crash it before the doctor could diagnose anything.
    """
    parser = argparse.ArgumentParser(
        prog="hand-script doctor",
        description="diagnose installation, registries, output, and fonts",
    )
    add_arguments(parser)
    return report(parser.parse_args(argv))
