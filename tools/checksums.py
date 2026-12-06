"""Write and verify the repository's ``SHA256SUMS`` manifest with the standard library.

Same on Linux, macOS and Windows, with no ``sha256sum`` program and no shell quoting::

    python tools/checksums.py write DIR [FILE ...]
    python tools/checksums.py verify DIR

``write`` lists every regular file under ``DIR`` (or just the named ``FILE`` paths, which
are relative to ``DIR``) in ``DIR/SHA256SUMS``: one ``<64 hex digits>  <path>`` line per
file, the path POSIX-style and relative to ``DIR``, sorted by code point, UTF-8, ``\\n``
line ends on every system. That is the simple format ``sha256sum -c`` also reads, so the
bytes do not depend on the operating system. Files are hashed in binary mode.

``verify`` reads ``DIR/SHA256SUMS`` and reports, per file, every digest that differs, every
listed file that is missing, every file in ``DIR`` that the list omits, every malformed line,
duplicate path and unsafe path. It exits 1 if anything is wrong, 0 if the list is complete
and right. A path that is absolute, climbs out with ``..``, contains a colon (a drive), uses a
backslash or a control character, or resolves through a symbolic link is refused, never opened.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path

SUMS = "SHA256SUMS"
_LINE = re.compile(r"([0-9a-f]{64})  (.+)")


class ChecksumError(Exception):
    """A manifest could not be written, or verification found problems (``problems``)."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


def unsafe_path(name: str) -> str | None:
    """Why ``name`` cannot be a manifest path, or None if it is a safe relative POSIX path."""
    if not name:
        return "empty path"
    if "\\" in name:
        return "contains a backslash"
    if any(ord(c) < 32 or ord(c) == 127 for c in name):
        return "contains a control character"
    if name.startswith("/"):
        return "is absolute"
    if ":" in name:
        return "contains a colon (a Windows drive or stream)"
    parts = name.split("/")
    if ".." in parts:
        return "climbs out of the folder"
    if "." in parts or "" in parts:
        return "is not a normalised relative path"
    return None


def digest(path: Path) -> str:
    """SHA-256 of the file's bytes, read in binary mode."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _regular(root: Path, name: str) -> str | None:
    """Why ``root/name`` is not a regular file inside ``root`` (no symlink on the way)."""
    current = root
    for part in name.split("/"):
        current = current / part
        if current.is_symlink():
            return "is or passes through a symbolic link"
    if not current.is_file():
        return "is not a regular file"
    return None


def _walk(root: Path, sums_name: str = SUMS) -> list[str]:
    """Every file under ``root`` (not following links), as sorted POSIX names, minus the list."""
    found: list[str] = []
    stack = [root]
    while stack:
        folder = stack.pop()
        for entry in folder.iterdir():
            rel = entry.relative_to(root).as_posix()
            if entry.is_symlink():
                found.append(rel)
            elif entry.is_dir():
                stack.append(entry)
            elif entry.is_file() and rel != sums_name:
                found.append(rel)
    return sorted(found)


def write_manifest(root: Path, files: list[str] | None = None) -> Path:
    """Write ``root/SHA256SUMS`` for ``files`` (default: every file under ``root``)."""
    root = Path(root)
    if (root / SUMS).is_symlink():
        raise ChecksumError([f"{SUMS}: is a symbolic link; refusing to write through it"])
    names = _walk(root) if files is None else sorted(files)
    problems: list[str] = []
    seen: set[str] = set()
    for name in names:
        why = unsafe_path(name) or (_regular(root, name) if name != SUMS else "is the list itself")
        if why is None and name in seen:
            why = "is listed twice"
        if why is not None:
            problems.append(f"{name}: {why}")
        seen.add(name)
    if problems:
        raise ChecksumError(problems)
    text = "".join(f"{digest(root / name)}  {name}\n" for name in names)
    sums = root / SUMS
    sums.write_bytes(text.encode("utf-8"))  # bytes: no newline translation on Windows
    return sums


def check_manifest(root: Path) -> tuple[int, list[str]]:
    """Check ``root/SHA256SUMS``; return (lines listed, one message per problem found)."""
    root = Path(root)
    sums = root / SUMS
    if sums.is_symlink():
        return 0, [f"{SUMS}: is a symbolic link"]
    try:
        raw = sums.read_bytes()
        text = raw.decode("utf-8")
    except OSError as e:
        return 0, [f"{SUMS}: cannot read: {e.strerror or e}"]
    except UnicodeDecodeError:
        return 0, [f"{SUMS}: not valid UTF-8"]
    problems: list[str] = []
    listed: dict[str, str] = {}
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    elif lines:
        problems.append(f"{SUMS}: does not end with a newline")
    for number, line in enumerate(lines, 1):
        match = _LINE.fullmatch(line)
        if match is None:
            problems.append(f"{SUMS}:{number}: malformed line")
            continue
        value, name = match.groups()
        why = unsafe_path(name)
        if why is None and name == SUMS:
            why = "is the list itself"
        if why is not None:
            problems.append(f"{SUMS}:{number}: unsafe path {name!r}: {why}")
        elif name in listed:
            problems.append(f"{SUMS}:{number}: {name} is listed twice")
        else:
            listed[name] = value
    present = set(_walk(root))
    for name in sorted(present - set(listed)):
        problems.append(f"{SUMS} omits {name}")
    for name in sorted(listed):
        if (why := _regular(root, name)) is not None:
            if name in present or why != "is not a regular file":
                problems.append(f"{name}: {why}")
            else:
                problems.append(f"{SUMS} lists {name}, which is missing")
        elif digest(root / name) != listed[name]:
            problems.append(f"{name}: checksum differs from {SUMS}")
    return len(listed), problems


def verify_manifest(root: Path) -> int:
    """Number of files listed; raises ``ChecksumError`` naming every problem."""
    count, problems = check_manifest(root)
    if problems:
        raise ChecksumError(problems)
    return count


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    w = sub.add_parser("write", help="write DIR/SHA256SUMS")
    w.add_argument("directory", type=Path)
    w.add_argument("files", nargs="*", help="paths relative to DIR (default: every file)")
    v = sub.add_parser("verify", help="check DIR/SHA256SUMS against DIR")
    v.add_argument("directory", type=Path)
    args = parser.parse_args(argv)
    if not args.directory.is_dir():
        print(f"checksums: {args.directory} is not a folder", file=sys.stderr)
        return 1
    try:
        if args.command == "write":
            sums = write_manifest(args.directory, args.files or None)
            print(f"wrote {sums}")
        else:
            count = verify_manifest(args.directory)
            print(f"{SUMS}: {count} files OK")
    except ChecksumError as e:
        for problem in e.problems:
            print(f"checksums: {problem}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
