"""Offline check of a built site folder against its ``site-manifest.json``.

``hand-script site`` writes the manifest (sorted POSIX paths, a SHA-256 per file, the
package version and the build date) as the last file it hashes. ``verify`` reads it back
and reports every missing, changed or unlisted file, every relative ``href``/``src`` that
leaves the folder or points at nothing, and every reference to the network.
"""

from __future__ import annotations

import hashlib
import json
import posixpath
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

MANIFEST_NAME = "site-manifest.json"
# ``hand-script site --zip`` adds this checksum list to the archive; unzipping leaves it.
ARCHIVE_SUMS = "SHA256SUMS"
SCHEMA = "hand-script.site-manifest/1"
LINK_ATTRIBUTES = frozenset({"href", "src"})
# A fragment, a mail link, an inline image or a script URL never leaves the page.
LOCAL_SCHEMES = frozenset({"mailto", "tel", "data", "javascript"})


@dataclass(frozen=True)
class Problem:
    kind: str
    path: str
    detail: str

    def as_dict(self) -> dict[str, str]:
        return {"kind": self.kind, "path": self.path, "detail": self.detail}

    def __str__(self) -> str:
        return f"{self.kind}: {self.path}: {self.detail}"


@dataclass
class Report:
    folder: str
    version: str | None = None
    date: str | None = None
    files: int = 0
    problems: list[Problem] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems

    def summary(self) -> str:
        if self.ok:
            return (
                f"site ok: {self.files} files match {MANIFEST_NAME} "
                f"(hand-script {self.version}, built for {self.date})"
            )
        return f"site NOT ok: {len(self.problems)} problem(s) in {self.folder}"

    def as_dict(self) -> dict[str, object]:
        return {
            "ok": self.ok,
            "folder": self.folder,
            "version": self.version,
            "date": self.date,
            "files": self.files,
            "problems": [p.as_dict() for p in self.problems],
        }


def build_manifest(root: Path, files: list[Path], version: str, day: str) -> bytes:
    """Deterministic manifest bytes for ``files`` (all beneath ``root``)."""
    digests = {}
    for path in files:
        name = path.resolve().relative_to(root.resolve()).as_posix()
        if name != MANIFEST_NAME:
            digests[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    doc = {
        "schema": SCHEMA,
        "version": version,
        "date": day,
        "files": {name: digests[name] for name in sorted(digests)},
    }
    return (json.dumps(doc, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _css_links(css: str) -> list[str]:
    """Resource references in ``css``: ``url(...)`` and ``@import "..."``.

    Comments and ordinary string literals (``content: "url(x)"``) are skipped, so only a
    reference a browser would fetch is returned.
    """
    found: list[str] = []
    i, n = 0, len(css)

    def string(at: int) -> tuple[str, int]:
        quote, j = css[at], at + 1
        while j < n and css[j] != quote:
            j += 2 if css[j] == "\\" else 1
        return css[at + 1 : j], j + 1

    while i < n:
        ch = css[i]
        if css.startswith("/*", i):
            end = css.find("*/", i + 2)
            i = n if end < 0 else end + 2
        elif ch in "\"'":
            i = string(i)[1]
        elif css[i : i + 4].lower() == "url(":
            j = i + 4
            while j < n and css[j].isspace():
                j += 1
            if j < n and css[j] in "\"'":
                value, j = string(j)
            else:
                end = css.find(")", j)
                end = n if end < 0 else end
                value, j = css[j:end].strip(), end
            found.append(value)
            i = j
        elif css[i : i + 7].lower() == "@import":
            j = i + 7
            while j < n and css[j].isspace():
                j += 1
            if j < n and css[j] in "\"'":
                value, j = string(j)
                found.append(value)
            i = j
        else:
            i += 1
    return found


class _Links(HTMLParser):
    """Every ``href``/``src`` plus every ``url(...)`` and ``@import`` in ``<style>``/``style=``."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.found: list[str] = []
        self._in_style = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._in_style = tag == "style"
        for key, value in attrs:
            if not value:
                continue
            if key in LINK_ATTRIBUTES:
                self.found.append(value)
            elif key == "style":
                self.found.extend(_css_links(value))

    handle_startendtag = handle_starttag

    def handle_endtag(self, tag: str) -> None:
        if tag == "style":
            self._in_style = False

    def handle_data(self, data: str) -> None:
        if self._in_style:
            self.found.extend(_css_links(data))


def _links(path: Path) -> list[str]:
    parser = _Links()
    parser.feed(path.read_text(encoding="utf-8", errors="replace"))
    parser.close()
    return parser.found


def _check_link(page: str, link: str, listed: set[str]) -> Problem | None:
    try:
        parts = urlsplit(link.strip())
    except ValueError as e:
        return Problem("malformed-link", page, f"{link!r}: {e}")
    if parts.scheme in LOCAL_SCHEMES:
        return None
    if parts.scheme or parts.netloc:
        return Problem("network-reference", page, f"{link} is not inside the folder")
    if not parts.path:
        return None  # "#top" or "?x": the page itself
    target = posixpath.normpath(posixpath.join(posixpath.dirname(page), unquote(parts.path)))
    if target == ".." or target.startswith("../") or PurePosixPath(target).is_absolute():
        return Problem("outside-link", page, f"{link} points outside the folder")
    if parts.path.endswith("/") or target == ".":
        target = posixpath.join(target, "index.html") if target != "." else "index.html"
    if target not in listed:
        return Problem("broken-link", page, f"{link} points at a missing file")
    return None


def verify(folder: Path) -> Report:
    """Check ``folder`` against its manifest; every finding is a ``Problem``."""
    report = Report(str(folder))
    manifest_path = folder / MANIFEST_NAME
    if not folder.is_dir():
        report.problems.append(Problem("no-folder", str(folder), "not a folder"))
        return report
    try:
        doc = json.loads(manifest_path.read_text(encoding="utf-8"))
        listed = doc["files"]
        if doc["schema"] != SCHEMA or not isinstance(listed, dict):
            raise ValueError(f"schema is not {SCHEMA}")
        report.version, report.date = str(doc["version"]), str(doc["date"])
    except FileNotFoundError:
        report.problems.append(Problem("no-manifest", MANIFEST_NAME, "the manifest is missing"))
        return report
    except (OSError, ValueError, KeyError, TypeError) as e:
        report.problems.append(Problem("bad-manifest", MANIFEST_NAME, str(e)))
        return report

    present = {
        p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_symlink() or p.is_file()
    } - {MANIFEST_NAME, ARCHIVE_SUMS}
    report.files = len(listed)
    for name in sorted(listed):
        path = folder / name
        if name not in present:
            report.problems.append(Problem("missing", name, "listed in the manifest, not found"))
        elif path.is_symlink():
            report.problems.append(Problem("changed", name, "is a link, not the listed file"))
        else:
            try:
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
            except OSError as e:
                report.problems.append(Problem("unreadable", name, str(e)))
                continue
            if digest != listed[name]:
                report.problems.append(
                    Problem("changed", name, "contents differ from the manifest")
                )
    for name in sorted(present - set(listed)):
        report.problems.append(Problem("unlisted", name, "not in the manifest"))
    targets = set(listed) | {MANIFEST_NAME}
    for name in sorted(n for n in set(listed) & present if n.endswith((".html", ".htm"))):
        if (folder / name).is_symlink():
            continue
        try:
            links = _links(folder / name)
        except OSError:
            continue  # already reported as unreadable
        for link in links:
            problem = _check_link(name, link, targets)
            if problem:
                report.problems.append(problem)
    return report
