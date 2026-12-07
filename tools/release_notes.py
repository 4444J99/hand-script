"""Print the GitHub release body for a version from ``CHANGELOG.md``, stdlib only.

    python tools/release_notes.py VERSION [--changelog PATH]

The body is a short fixed header (the version and the four files attached to the release:
the wheel, the sdist, ``hand-script-site.zip`` and ``SHA256SUMS``) followed by the text of
the version's section of the changelog. A section dated as ``## [VERSION] - YYYY-MM-DD`` is
used as it stands. A version whose heading is not yet dated (``## [VERSION] - unreleased``)
takes the ``## [Unreleased]`` section instead. The output is byte-deterministic: UTF-8,
``\\n`` line ends, one final newline, and nothing that depends on the clock or the machine.

The tool exits 1 with a message on standard error when the changelog has no section for the
version, or the section it would use is empty.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


class NotesError(Exception):
    """The changelog cannot give release notes for the version."""


def _sections(text: str) -> list[tuple[str, str, list[str]]]:
    """Each ``## [name] rest`` section as ``(name, rest, body lines)``."""
    out: list[tuple[str, str, list[str]]] = []
    for line in text.replace("\r\n", "\n").split("\n"):
        m = re.match(r"## \[([^\]]+)\]\s*(.*?)\s*$", line)
        if m:
            out.append((m.group(1), m.group(2), []))
        elif line.startswith("## "):
            out.append(("", line, []))
        elif out:
            out[-1][2].append(line)
    return out


def _body(lines: list[str]) -> str:
    return "\n".join(lines).strip("\n").rstrip()


def section_for(text: str, version: str) -> str:
    """The changelog text the release of ``version`` carries (never empty)."""
    sections = _sections(text)
    found = next((s for s in sections if s[0] == version), None)
    if found is None:
        raise NotesError(f"CHANGELOG.md has no `## [{version}]` section")
    rest, lines = found[1], found[2]
    label = f"## [{version}]"
    if not _DATE.search(rest):
        unreleased = next((s for s in sections if s[0] == "Unreleased"), None)
        if unreleased is None:
            raise NotesError(f"{label} is not dated and there is no `## [Unreleased]` section")
        label, lines = "## [Unreleased]", unreleased[2]
    body = _body(lines)
    if not body:
        raise NotesError(f"the {label} section is empty")
    return body


def header(version: str) -> str:
    return (
        f"hand-script {version}\n"
        "\n"
        "Attached to this release:\n"
        "\n"
        f"- `hand_script-{version}-py3-none-any.whl`: the wheel\n"
        f"- `hand_script-{version}.tar.gz`: the sdist (source distribution)\n"
        "- `hand-script-site.zip`: the printable site, with the open-licence fonts\n"
        "- `SHA256SUMS`: the SHA-256 digest of each of the three archives above\n"
        "\n"
        "## Changes\n"
    )


def notes(text: str, version: str) -> str:
    return f"{header(version)}\n{section_for(text, version)}\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("version", help="the version, for example 0.1.0 (no leading v)")
    parser.add_argument(
        "--changelog", type=Path, default=ROOT / "CHANGELOG.md", help="default: CHANGELOG.md"
    )
    args = parser.parse_args(argv)
    try:
        text = args.changelog.read_text(encoding="utf-8")
    except OSError as e:
        print(f"release_notes: cannot read {args.changelog}: {e.strerror or e}", file=sys.stderr)
        return 1
    try:
        out = notes(text, args.version)
    except NotesError as e:
        print(f"release_notes: {e}", file=sys.stderr)
        return 1
    sys.stdout.buffer.write(out.encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
