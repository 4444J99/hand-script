#!/usr/bin/env python3
"""Check readiness for, or enable and verify, GitHub Pages for ``hand-script``.

    python tools/publish_pages.py --check [--repo OWNER/REPO] [--offline] [--json]
    python tools/publish_pages.py --enable [--repo OWNER/REPO] [--timeout 600] [--json]

``--check`` (the default) is read-only: it validates ``.github/workflows/pages.yml``, runs
``tools/release_check.py`` checks on the checkout, and (unless ``--offline`` is set) checks
``main`` workflow runs and ``repos/{repo}/pages`` via ``gh api``. It exits 0 when preflight
passes even while Pages is disabled (HTTP 404), so one command finishes deployment when the
owner says yes.

``--enable`` mutates GitHub Pages only when explicitly requested: it re-runs full preflight,
enables or updates Pages to ``build_type=workflow``, dispatches ``pages.yml`` on ``main``, waits
for the deploy run to succeed, and verifies the live site over HTTPS against ``site-manifest.json``.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any, cast

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REPO = "4444J99/hand-script"
REPO_RE = re.compile(r"^[\w.-]+/[\w.-]+$")
VERIFY_LIVE_FILES = ("index.html", "fonts/OFL.txt", "contents-greek.html")


class PublishError(Exception):
    """Raised when Pages preflight, enablement, or live verification fails."""


def _load_tool(name: str) -> ModuleType:
    """Load a sibling script from ``tools/`` by file path."""
    path = Path(__file__).with_name(f"{name}.py")
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def validate_repo(repo: str) -> str:
    """Validate an ``OWNER/REPO`` slug."""
    if not REPO_RE.fullmatch(repo):
        raise PublishError(f"invalid repository slug {repo!r}; expected OWNER/REPO")
    return repo


def check_pages_workflow(root: Path = ROOT) -> list[str]:
    """Validate that ``.github/workflows/pages.yml`` is manual, main-only, and font-bundled."""
    wf = root / ".github" / "workflows" / "pages.yml"
    if not wf.is_file():
        return [f"{wf}: workflow file is missing"]
    text = wf.read_text(encoding="utf-8")
    problems: list[str] = []
    if not re.search(r"^on:\s*\n\s+workflow_dispatch:\s*$", text, re.M):
        problems.append("pages.yml: expected `on: workflow_dispatch:`")
    for forbidden in ("push", "tag", "release", "pull_request", "schedule"):
        if re.search(rf"^\s*{forbidden}\s*:", text, re.M):
            problems.append(f"pages.yml: forbidden automatic trigger `{forbidden}:`")
    for needle in (
        "expected_sha:",
        "EXPECTED_SHA: ${{ inputs.expected_sha }}",
        "if: github.ref == 'refs/heads/main'",
        "python tools/release_candidate.py --out candidate --fonts",
        "python tools/checksums.py verify candidate",
        "actions/upload-pages-artifact@",
        "actions/deploy-pages@",
    ):
        if needle not in text:
            problems.append(f"pages.yml: missing `{needle}`")
    return problems


def check_local_release(
    root: Path = ROOT, *, skip_artifacts: bool = False
) -> tuple[str, bool, list[str]]:
    """Run ``release_check`` checks without treating ``--skip-artifacts`` as an error."""
    rc = _load_tool("release_candidate")
    rcheck = _load_tool("release_check")
    import hand_script

    installed_version = str(hand_script.__version__)
    source_ver = str(rc.source_version(root / "src" / "hand_script" / "__init__.py"))
    problems: list[str] = []
    if source_ver != installed_version:
        problems.append(
            f"version: installed hand_script is {installed_version}, source says {source_ver}"
        )

    check_changelog = cast(Callable[[Path], list[str]], rcheck.check_changelog)
    check_readme = cast(Callable[[Path, str], list[str]], rcheck.check_readme)
    check_coverage = cast(Callable[[Path], list[str]], rcheck.check_coverage)
    check_artifacts = cast(Callable[[Path, str], list[str]], rcheck.check_artifacts)
    licence_pending = cast(Callable[[Path], bool], rcheck.licence_pending)

    problems += check_changelog(root / "CHANGELOG.md")
    problems += check_readme(root / "README.md", installed_version)
    problems += check_coverage(root / "docs" / "COVERAGE.md")
    if not skip_artifacts:
        problems += check_artifacts(root, installed_version)
    pending = licence_pending(root / "pyproject.toml")
    return installed_version, pending, problems


def _run_gh(args: list[str]) -> tuple[int, str, str]:
    """Run ``gh`` and return ``(returncode, stdout, stderr)``."""
    proc = subprocess.run(["gh", *args], capture_output=True, text=True, check=False)
    return proc.returncode, proc.stdout, proc.stderr


def _gh_api_json(
    endpoint: str, *, method: str = "GET", fields: dict[str, str] | None = None
) -> Any:
    """Call ``gh api`` and decode its JSON response."""
    cmd = ["api"]
    if method != "GET":
        cmd.extend(["-X", method])
    cmd.append(endpoint)
    for key, value in (fields or {}).items():
        cmd.extend(["-f", f"{key}={value}"])
    code, stdout, stderr = _run_gh(cmd)
    if code != 0:
        detail = (stderr or stdout).strip() or f"gh api {endpoint} exited {code}"
        raise PublishError(detail)
    if not stdout.strip():
        return {}
    try:
        return json.loads(stdout)
    except json.JSONDecodeError as exc:
        raise PublishError(f"gh api {endpoint}: invalid JSON: {exc}") from exc


def _is_not_found(err_text: str) -> bool:
    return "404" in err_text or "Not Found" in err_text


def _get_pages_info(repo: str) -> dict[str, Any] | None:
    """Return the GitHub Pages resource dict, or ``None`` if Pages is disabled (HTTP 404)."""
    try:
        data = _gh_api_json(f"repos/{repo}/pages")
    except PublishError as exc:
        if _is_not_found(str(exc)):
            return None
        raise
    if not isinstance(data, dict):
        raise PublishError(f"repos/{repo}/pages: expected JSON object")
    return data


def _check_workflow_on_head(
    repo: str, workflow: str, main_sha: str
) -> tuple[str | None, list[str]]:
    """Verify the latest ``main`` run for ``workflow`` matches ``main_sha`` and succeeded."""
    data = _gh_api_json(f"repos/{repo}/actions/workflows/{workflow}/runs?branch=main&per_page=10")
    runs = data.get("workflow_runs") if isinstance(data, dict) else None
    if not isinstance(runs, list):
        return None, [f"{workflow}: unexpected runs payload"]
    matching = [r for r in runs if isinstance(r, dict) and r.get("head_sha") == main_sha]
    if not matching:
        return None, [f"{workflow}: no run recorded on main HEAD {main_sha[:7]}"]
    latest = matching[0]
    status = str(latest.get("status") or "")
    conclusion = str(latest.get("conclusion") or "")
    if status != "completed":
        return status, [f"{workflow}: run on {main_sha[:7]} is {status}"]
    if conclusion != "success":
        return conclusion, [f"{workflow}: run on {main_sha[:7]} concluded {conclusion}"]
    return conclusion, []


def inspect_github_state(repo: str) -> dict[str, Any]:
    """Read-only inspection of ``main``, CI workflows, and Pages state on GitHub."""
    problems: list[str] = []
    commit = _gh_api_json(f"repos/{repo}/commits/main")
    main_sha = str(commit.get("sha") or "") if isinstance(commit, dict) else ""
    if not main_sha:
        raise PublishError(f"repos/{repo}/commits/main: missing commit SHA")

    workflows: dict[str, str | None] = {}
    for wf in ("ci.yml", "release-candidate.yml"):
        verdict, wf_problems = _check_workflow_on_head(repo, wf, main_sha)
        workflows[wf] = verdict
        problems += wf_problems

    pages = _get_pages_info(repo)
    if pages is None:
        pages_enabled = False
        build_type: str | None = None
        html_url: str | None = None
    else:
        pages_enabled = True
        raw_build = pages.get("build_type")
        build_type = str(raw_build) if raw_build is not None else None
        raw_url = pages.get("html_url")
        html_url = str(raw_url) if raw_url is not None else None
        if build_type != "workflow":
            problems.append(
                f"pages: build_type is {build_type!r}, expected 'workflow' (enable will switch it)"
            )

    return {
        "main_sha": main_sha,
        "workflows": workflows,
        "pages_enabled": pages_enabled,
        "build_type": build_type,
        "html_url": html_url,
        "problems": problems,
    }


def run_check(
    root: Path = ROOT,
    *,
    repo: str = DEFAULT_REPO,
    offline: bool = False,
    skip_artifacts: bool = False,
) -> dict[str, Any]:
    """Run full read-only readiness checks for ``hand-script`` GitHub Pages."""
    validate_repo(repo)
    problems = check_pages_workflow(root)
    version, pending, local_problems = check_local_release(root, skip_artifacts=skip_artifacts)
    problems += local_problems

    gh_state: dict[str, Any] = {
        "main_sha": None,
        "workflows": {},
        "pages_enabled": None,
        "build_type": None,
        "html_url": None,
    }
    if not offline:
        try:
            checked = inspect_github_state(repo)
            gh_problems = cast(list[str], checked.pop("problems"))
            gh_state = checked
            # A legacy build_type does not block running --enable (which switches it to workflow).
            problems += [p for p in gh_problems if not p.startswith("pages: build_type")]
        except PublishError as exc:
            problems.append(f"github: {exc}")

    return {
        "repo": repo,
        "version": version,
        "offline": offline,
        "skip_artifacts": skip_artifacts,
        "licence_pending": pending,
        "ready": not problems,
        "problems": problems,
        **gh_state,
        "next_command": f".venv/bin/python tools/publish_pages.py --enable --repo {repo}",
    }


def _fetch_url(url: str) -> bytes:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in {"https", "http"} or not parsed.netloc:
        raise PublishError(f"refusing invalid site URL {url!r}")
    req = urllib.request.Request(url, headers={"User-Agent": "hand-script-publish-pages/1"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            status = getattr(resp, "status", 200)
            if status != 200:
                raise PublishError(f"{url}: HTTP {status}")
            return cast(bytes, resp.read())
    except urllib.error.URLError as exc:
        raise PublishError(f"{url}: {exc}") from exc


def verify_live_site(
    base_url: str,
    *,
    fetcher: Callable[[str], bytes] = _fetch_url,
    files: tuple[str, ...] = VERIFY_LIVE_FILES,
) -> dict[str, str]:
    """Verify live Pages files over HTTP(S) against the deployed ``site-manifest.json``."""
    base = base_url.rstrip("/") + "/"
    manifest_raw = fetcher(base + "site-manifest.json")
    try:
        manifest = json.loads(manifest_raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PublishError(f"site-manifest.json: invalid JSON ({exc})") from exc
    manifest_files = manifest.get("files") if isinstance(manifest, dict) else None
    if not isinstance(manifest_files, dict) or "index.html" not in manifest_files:
        raise PublishError("site-manifest.json: missing `files` map or `index.html`")

    verified: dict[str, str] = {}
    for rel in files:
        expected = manifest_files.get(rel)
        if not isinstance(expected, str) or len(expected) != 64:
            raise PublishError(f"site-manifest.json: missing digest for `{rel}`")
        body = fetcher(base + rel)
        actual = hashlib.sha256(body).hexdigest()
        if actual != expected:
            raise PublishError(f"{rel}: SHA-256 mismatch (live {actual}, manifest {expected})")
        verified[rel] = actual
    return verified


def _dispatch_and_wait(
    repo: str,
    main_sha: str,
    *,
    timeout: int,
    poll_interval: float,
) -> dict[str, Any]:
    """Pin ``pages.yml`` to ``main_sha``, dispatch on ``main``, and wait for completion."""
    if not re.fullmatch(r"[0-9a-f]{40}", main_sha):
        raise PublishError(f"preflighted main SHA is not a 40-char hex commit: {main_sha!r}")

    before = _gh_api_json(
        f"repos/{repo}/actions/workflows/pages.yml/runs?branch=main&event=workflow_dispatch&per_page=10"
    )
    raw_before = before.get("workflow_runs") if isinstance(before, dict) else []
    before_runs = raw_before if isinstance(raw_before, list) else []
    seen_ids = {
        int(r["id"]) for r in before_runs if isinstance(r, dict) and r.get("id") is not None
    }

    latest_commit = _gh_api_json(f"repos/{repo}/commits/main")
    current_sha = str(latest_commit.get("sha") or "") if isinstance(latest_commit, dict) else ""
    if current_sha != main_sha:
        raise PublishError(
            f"main moved from preflighted {main_sha[:7]} to {current_sha[:7] or 'unknown'} "
            "before dispatch; rerun --enable"
        )

    code, stdout, stderr = _run_gh(
        [
            "workflow",
            "run",
            "pages.yml",
            "--repo",
            repo,
            "--ref",
            "main",
            "-f",
            f"expected_sha={main_sha}",
        ]
    )
    if code != 0:
        detail = (stderr or stdout).strip() or f"gh workflow run exited {code}"
        raise PublishError(f"failed to dispatch pages.yml: {detail}")

    deadline = time.monotonic() + timeout
    target_id: int | None = None
    while True:
        listing = _gh_api_json(
            f"repos/{repo}/actions/workflows/pages.yml/runs?branch=main&event=workflow_dispatch&per_page=10"
        )
        raw_runs = listing.get("workflow_runs") if isinstance(listing, dict) else []
        runs = raw_runs if isinstance(raw_runs, list) else []
        candidates = [
            r
            for r in runs
            if isinstance(r, dict)
            and r.get("id") is not None
            and (
                (target_id is not None and int(r["id"]) == target_id)
                or (target_id is None and int(r["id"]) not in seen_ids)
            )
        ]
        if candidates:
            run = candidates[0]
            target_id = int(run["id"])
            run_sha = str(run.get("head_sha") or "")
            if run_sha != main_sha:
                raise PublishError(
                    f"pages.yml run {target_id} checked out {run_sha[:7] or 'unknown'} "
                    f"instead of preflighted {main_sha[:7]}"
                )
            if run.get("status") == "completed":
                if run.get("conclusion") != "success":
                    raise PublishError(
                        f"pages.yml run {target_id} concluded {run.get('conclusion')!r}"
                    )
                return run
        if time.monotonic() >= deadline:
            raise PublishError(
                f"timed out after {timeout}s waiting for pages.yml on {main_sha[:7]}"
            )
        if poll_interval > 0:
            time.sleep(poll_interval)


def enable_pages(
    root: Path = ROOT,
    *,
    repo: str = DEFAULT_REPO,
    timeout: int = 600,
    poll_interval: float = 5.0,
    fetcher: Callable[[str], bytes] = _fetch_url,
) -> dict[str, Any]:
    """Run preflight, enable workflow-mode Pages if needed, deploy ``main``, and verify live."""
    preflight = run_check(root, repo=repo, offline=False, skip_artifacts=False)
    if not preflight["ready"]:
        joined = "; ".join(cast(list[str], preflight["problems"]))
        raise PublishError(f"preflight failed: {joined}")

    pages = _get_pages_info(repo)
    action = "unchanged"
    if pages is None:
        pages = cast(
            dict[str, Any],
            _gh_api_json(f"repos/{repo}/pages", method="POST", fields={"build_type": "workflow"}),
        )
        action = "created"
    elif pages.get("build_type") != "workflow":
        _gh_api_json(f"repos/{repo}/pages", method="PUT", fields={"build_type": "workflow"})
        pages = _get_pages_info(repo) or pages
        action = "updated"

    main_sha = str(preflight["main_sha"])
    run = _dispatch_and_wait(repo, main_sha, timeout=timeout, poll_interval=poll_interval)

    refreshed = _get_pages_info(repo) or pages
    html_url = str(refreshed.get("html_url") or "")
    if not html_url:
        raise PublishError(f"repos/{repo}/pages returned no html_url after deploy")

    verified = verify_live_site(html_url, fetcher=fetcher)
    return {
        "repo": repo,
        "action": action,
        "main_sha": main_sha,
        "run_id": run.get("id"),
        "html_url": html_url,
        "verified_files": verified,
        "licence_pending": preflight["licence_pending"],
    }


def _print_check(report: dict[str, Any]) -> None:
    print(f"repo     {report['repo']} (version {report['version']})")
    if report["main_sha"]:
        print(f"main     {report['main_sha']}")
    for wf, verdict in cast(dict[str, str | None], report["workflows"]).items():
        print(f"ci       {wf}: {verdict or 'missing'}")
    if report["pages_enabled"] is None:
        print("pages    not checked (--offline)")
    elif report["pages_enabled"]:
        print(f"pages    enabled (build_type={report['build_type']}, url={report['html_url']})")
    else:
        print("pages    disabled (404; ready for owner decision)")
    if report["licence_pending"]:
        print("note     pyproject.toml licence is still 'owner decision pending'")
    if report["problems"]:
        for problem in cast(list[str], report["problems"]):
            print(f"FAIL     {problem}")
    else:
        print("ok       preflight passed")
        print(f"next     {report['next_command']}")


def _build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument(
        "--check",
        action="store_true",
        help="read-only preflight check (default)",
    )
    mode.add_argument(
        "--enable",
        action="store_true",
        help="enable GitHub Pages in workflow mode, run pages.yml on main, and verify live URLs",
    )
    ap.add_argument(
        "--repo", default=DEFAULT_REPO, help=f"GitHub OWNER/REPO (default: {DEFAULT_REPO})"
    )
    ap.add_argument(
        "--offline",
        action="store_true",
        help="with --check: skip gh api checks and verify local workflow and release checks only",
    )
    ap.add_argument(
        "--skip-artifacts",
        action="store_true",
        help="with --check: skip building the wheel and sdist",
    )
    ap.add_argument(
        "--timeout",
        type=int,
        default=600,
        help="with --enable: seconds to wait for pages.yml completion (default: 600)",
    )
    ap.add_argument(
        "--poll-interval",
        type=float,
        default=5.0,
        help="with --enable: seconds between workflow status polls (default: 5.0)",
    )
    ap.add_argument("--json", action="store_true", help="print result as JSON")
    return ap


def main(argv: list[str] | None = None) -> int:
    ap = _build_parser()
    args = ap.parse_args(argv)
    if args.enable and (args.offline or args.skip_artifacts):
        ap.error("--enable cannot be combined with --offline or --skip-artifacts")
    if args.timeout <= 0:
        ap.error("--timeout must be positive")
    if args.poll_interval < 0:
        ap.error("--poll-interval must be non-negative")

    try:
        if args.enable:
            result = enable_pages(
                ROOT,
                repo=args.repo,
                timeout=args.timeout,
                poll_interval=args.poll_interval,
            )
            if args.json:
                print(json.dumps(result, indent=2, sort_keys=True))
            else:
                print(f"pages    {result['action']} ({result['html_url']})")
                print(f"run      {result['run_id']} on {result['main_sha']}")
                count = len(result["verified_files"])
                print(f"verified {count} live file(s) match site-manifest.json")
            return 0

        report = run_check(
            ROOT,
            repo=args.repo,
            offline=args.offline,
            skip_artifacts=args.skip_artifacts,
        )
    except PublishError as exc:
        if args.json:
            print(json.dumps({"error": str(exc)}, indent=2, sort_keys=True))
        else:
            print(f"publish_pages: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        _print_check(report)
    return 0 if report["ready"] else 1


if __name__ == "__main__":
    sys.exit(main())
