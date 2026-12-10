"""Offline check of a built site folder against its ``site-manifest.json``.

``hand-script site`` writes the manifest (sorted POSIX paths, a SHA-256 per file, the
package version and the build date) as the last file it hashes. ``verify`` reads it back
and reports every missing, changed or unlisted file, every relative ``href``/``src`` that
leaves the folder or points at nothing, and every reference to the network.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import posixpath
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import date
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import quote, unquote, urlsplit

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
    published: bool = False  # a published site (``--url``), not a folder

    @property
    def ok(self) -> bool:
        return not self.problems

    def summary(self) -> str:
        if self.published:
            if self.ok:
                return (
                    f"published site ok: {self.files} files match the published manifest "
                    f"and a fresh build (hand-script {self.version}, built for {self.date})"
                )
            return f"published site NOT ok: {len(self.problems)} problem(s) at {self.folder}"
        if self.ok:
            return (
                f"site ok: {self.files} files match {MANIFEST_NAME} "
                f"(hand-script {self.version}, built for {self.date})"
            )
        return f"site NOT ok: {len(self.problems)} problem(s) in {self.folder}"

    def as_dict(self) -> dict[str, object]:
        return {
            "ok": self.ok,
            ("url" if self.published else "folder"): self.folder,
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


# Bounds for the published check: it is sequential and reads at most this much.
MAX_PUBLISHED_FILES = 2000
MAX_FILE_BYTES = 32 * 1024 * 1024
FETCH_TIMEOUT = 15.0


class _FetchError(Exception):
    def __init__(self, kind: str, detail: str) -> None:
        super().__init__(detail)
        self.kind = kind
        self.detail = detail


def _fetch(url: str, timeout: float, limit: int) -> bytes:
    """GET ``url`` (http or https only) and return at most ``limit`` bytes of body."""
    if urlsplit(url).scheme not in ("http", "https"):
        raise _FetchError("unreachable", f"{url} is not an http or https URL")
    request = urllib.request.Request(url, headers={"User-Agent": "hand-script verify-site"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body: bytes = response.read(limit + 1)
    except urllib.error.HTTPError as e:
        kind = "missing" if e.code in (404, 410) else "unreachable"
        raise _FetchError(kind, f"HTTP {e.code}") from None
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as e:
        reason = getattr(e, "reason", e)
        raise _FetchError("unreachable", str(reason)) from None
    if len(body) > limit:
        raise _FetchError("too-large", f"more than {limit} bytes")
    return body


def _parse_manifest(raw: bytes) -> tuple[dict[str, str], str, str]:
    doc = json.loads(raw.decode("utf-8"))
    listed = doc["files"]
    if doc["schema"] != SCHEMA or not isinstance(listed, dict):
        raise ValueError(f"schema is not {SCHEMA}")
    for name, digest in listed.items():
        parts = PurePosixPath(name).parts
        if not isinstance(digest, str) or not parts or ".." in parts or name.startswith("/"):
            raise ValueError(f"bad entry {name!r}")
    return listed, str(doc["version"]), str(doc["date"])


def verify_published(
    base_url: str,
    *,
    timeout: float = FETCH_TIMEOUT,
    max_files: int = MAX_PUBLISHED_FILES,
    max_bytes: int = MAX_FILE_BYTES,
    font_dir: str | Path | None = None,
) -> Report:
    """Check a published site against its own manifest and against a fresh local build.

    Read-only: it only issues GET requests, one at a time, for ``site-manifest.json`` and
    every file it lists (at most ``max_files``, each at most ``max_bytes``). A file that
    is absent or whose SHA-256 differs from the published manifest is ``missing`` or
    ``changed``. The local build is made with the published manifest's date; any
    difference from it (another version, a file main has that the site lacks, a file the
    site has that main no longer builds, other contents) is ``behind``.
    """
    from . import fonts, site, site_fonts  # local import: site imports this module

    base = base_url if base_url.endswith("/") else base_url + "/"
    report = Report(base, published=True)
    try:
        raw = _fetch(base + MANIFEST_NAME, timeout, max_bytes)
        listed, report.version, report.date = _parse_manifest(raw)
        day = date.fromisoformat(report.date)
    except _FetchError as e:
        report.problems.append(Problem(e.kind, MANIFEST_NAME, e.detail))
        return report
    except (ValueError, KeyError, TypeError) as e:
        report.problems.append(Problem("bad-manifest", MANIFEST_NAME, str(e)))
        return report
    report.files = len(listed)
    if len(listed) > max_files:
        detail = f"lists {len(listed)} files, more than the limit of {max_files}"
        report.problems.append(Problem("too-large", MANIFEST_NAME, detail))
        return report

    for name in sorted(listed):
        try:
            body = _fetch(base + quote(name), timeout, max_bytes)
        except _FetchError as e:
            report.problems.append(Problem(e.kind, name, e.detail))
            continue
        if hashlib.sha256(body).hexdigest() != listed[name]:
            report.problems.append(
                Problem("changed", name, "published contents differ from the published manifest")
            )

    with tempfile.TemporaryDirectory(prefix="hand-script-verify-") as tmp:
        root = Path(tmp) / "site"
        bundled = any(name.startswith(f"{site_fonts.FONTS_SUBDIR}/") for name in listed)
        try:
            site.build_site(root, day, bundle_fonts=bundled, font_dir=font_dir)
        except OverflowError:
            report.problems.append(
                Problem("bad-manifest", MANIFEST_NAME, f"date {day} is too late")
            )
            return report
        except fonts.FontsError as e:
            first = str(e).splitlines()[0] if str(e) else "faces unavailable"
            detail = (
                f"the published site bundles fonts, so the comparison needs them: {first} "
                "(run hand-script fonts --fetch, or pass --font-dir)"
            )
            report.problems.append(Problem("not-compared", MANIFEST_NAME, detail))
            return report
        local, local_version, _ = _parse_manifest((root / MANIFEST_NAME).read_bytes())
    if local_version != report.version:
        detail = f"published hand-script {report.version}, main builds {local_version}"
        report.problems.append(Problem("behind", MANIFEST_NAME, detail))
    for name in sorted(set(local) | set(listed)):
        if name not in listed:
            report.problems.append(Problem("behind", name, "main builds it; not published"))
        elif name not in local:
            report.problems.append(Problem("behind", name, "published; main no longer builds it"))
        elif local[name] != listed[name]:
            report.problems.append(Problem("behind", name, "main builds other contents"))
    return report
