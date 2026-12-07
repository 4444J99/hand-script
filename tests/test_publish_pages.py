"""Tests for ``tools/publish_pages.py`` (read-only preflight, enablement, live verification)."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("publish_pages", ROOT / "tools" / "publish_pages.py")
assert _spec is not None and _spec.loader is not None
publish_pages = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(publish_pages)

SHA = "0123456789abcdef0123456789abcdef01234567"


def test_workflow_check_passes_on_repository() -> None:
    assert publish_pages.check_pages_workflow(ROOT) == []


def test_check_offline_skip_artifacts_json_on_repository(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = publish_pages.main(["--check", "--offline", "--skip-artifacts", "--json"])
    out = capsys.readouterr().out
    data = json.loads(out)
    assert code == 0, data
    assert data["ready"] is True
    assert data["offline"] is True
    assert data["pages_enabled"] is None
    assert data["problems"] == []


def test_check_with_pages_disabled_succeeds_without_mutating() -> None:
    seen: list[list[str]] = []

    def fake_gh(args: list[str]) -> tuple[int, str, str]:
        seen.append(args)
        endpoint = args[-1]
        if endpoint.endswith("/commits/main"):
            return 0, json.dumps({"sha": SHA}), ""
        if "ci.yml/runs" in endpoint or "release-candidate.yml/runs" in endpoint:
            return (
                0,
                json.dumps(
                    {
                        "workflow_runs": [
                            {"head_sha": SHA, "status": "completed", "conclusion": "success"}
                        ]
                    }
                ),
                "",
            )
        if endpoint.endswith("/pages"):
            return 1, "", "gh: Not Found (HTTP 404)"
        raise AssertionError(f"unexpected gh call: {args}")

    with (
        mock.patch.object(publish_pages, "_run_gh", side_effect=fake_gh),
        mock.patch.object(publish_pages, "check_local_release", return_value=("0.1.0", True, [])),
    ):
        report = publish_pages.run_check(ROOT, repo="4444J99/hand-script")

    assert report["ready"] is True
    assert report["pages_enabled"] is False
    assert report["licence_pending"] is True
    assert report["workflows"] == {"ci.yml": "success", "release-candidate.yml": "success"}
    assert not any(cmd[0] == "workflow" or "-X" in cmd for cmd in seen), (
        f"--check mutated state: {seen}"
    )


def test_check_reports_failing_main_ci() -> None:
    def fake_gh(args: list[str]) -> tuple[int, str, str]:
        endpoint = args[-1]
        if endpoint.endswith("/commits/main"):
            return 0, json.dumps({"sha": SHA}), ""
        if "ci.yml/runs" in endpoint:
            return (
                0,
                json.dumps(
                    {
                        "workflow_runs": [
                            {"head_sha": SHA, "status": "completed", "conclusion": "failure"}
                        ]
                    }
                ),
                "",
            )
        if "release-candidate.yml/runs" in endpoint:
            return (
                0,
                json.dumps(
                    {
                        "workflow_runs": [
                            {"head_sha": SHA, "status": "completed", "conclusion": "success"}
                        ]
                    }
                ),
                "",
            )
        if endpoint.endswith("/pages"):
            return 1, "", "gh: Not Found (HTTP 404)"
        raise AssertionError(f"unexpected gh call: {args}")

    with (
        mock.patch.object(publish_pages, "_run_gh", side_effect=fake_gh),
        mock.patch.object(publish_pages, "check_local_release", return_value=("0.1.0", True, [])),
    ):
        report = publish_pages.run_check(ROOT, repo="4444J99/hand-script")

    assert report["ready"] is False
    assert any("ci.yml" in problem and "failure" in problem for problem in report["problems"])


def test_enable_creates_pages_dispatches_and_verifies_live_digests() -> None:
    calls: list[list[str]] = []
    pages_exists = False
    dispatched = False
    ids: list[str] = []

    sample_files = {
        "index.html": b"<!doctype html><title>hand-script</title>",
        "fonts/OFL.txt": b"SIL OPEN FONT LICENSE Version 1.1",
        "contents-greek.html": b"<!doctype html><h1>Greek</h1>",
    }
    manifest = {
        "files": {name: hashlib.sha256(body).hexdigest() for name, body in sample_files.items()}
    }

    def fake_gh(args: list[str]) -> tuple[int, str, str]:
        nonlocal pages_exists, dispatched
        calls.append(args)
        if args[:2] == ["workflow", "run"]:
            dispatched = True
            ids.append(args[-1].removeprefix("dispatch_id="))
            return 0, "", ""
        if args[:3] == ["api", "-X", "POST"] and args[3].endswith("/pages"):
            pages_exists = True
            return (
                0,
                json.dumps(
                    {"build_type": "workflow", "html_url": "https://4444j99.github.io/hand-script/"}
                ),
                "",
            )
        endpoint = args[-1]
        if endpoint.endswith("/commits/main"):
            return 0, json.dumps({"sha": SHA}), ""
        if "ci.yml/runs" in endpoint or "release-candidate.yml/runs" in endpoint:
            return (
                0,
                json.dumps(
                    {
                        "workflow_runs": [
                            {"head_sha": SHA, "status": "completed", "conclusion": "success"}
                        ]
                    }
                ),
                "",
            )
        if endpoint.endswith("/pages"):
            if not pages_exists:
                return 1, "", "gh: Not Found (HTTP 404)"
            return (
                0,
                json.dumps(
                    {
                        "build_type": "workflow",
                        "html_url": "https://4444j99.github.io/hand-script/",
                    }
                ),
                "",
            )
        if "pages.yml/runs" in endpoint:
            runs = [
                {"id": 100, "head_sha": "older", "status": "completed", "conclusion": "success"}
            ]
            if dispatched:
                runs.insert(
                    0,
                    {
                        "id": 205,
                        "display_title": f"pages {ids[0]}",
                        "head_sha": SHA,
                        "status": "completed",
                        "conclusion": "success",
                    },
                )
            return 0, json.dumps({"workflow_runs": runs}), ""
        raise AssertionError(f"unexpected gh call: {args}")

    def fake_fetch(url: str) -> bytes:
        rel = url.removeprefix("https://4444j99.github.io/hand-script/")
        if rel == "site-manifest.json":
            return json.dumps(manifest).encode("utf-8")
        return sample_files[rel]

    with (
        mock.patch.object(publish_pages, "_run_gh", side_effect=fake_gh),
        mock.patch.object(publish_pages, "check_local_release", return_value=("0.1.0", True, [])),
    ):
        result = publish_pages.enable_pages(
            ROOT, repo="4444J99/hand-script", timeout=10, poll_interval=0.0, fetcher=fake_fetch
        )

    assert result["action"] == "created"
    assert result["run_id"] == 205
    assert result["html_url"] == "https://4444j99.github.io/hand-script/"
    assert set(result["verified_files"]) == set(sample_files)
    assert [
        "api",
        "-X",
        "POST",
        "repos/4444J99/hand-script/pages",
        "-f",
        "build_type=workflow",
    ] in calls
    assert [
        "workflow",
        "run",
        "pages.yml",
        "--repo",
        "4444J99/hand-script",
        "--ref",
        "main",
        "-f",
        f"expected_sha={SHA}",
        "-f",
        f"dispatch_id={ids[0]}",
    ] in calls


def test_enable_updates_legacy_pages_and_rejects_digest_mismatch() -> None:
    calls: list[list[str]] = []
    build_type = "legacy"
    dispatched = False
    ids: list[str] = []

    def fake_gh(args: list[str]) -> tuple[int, str, str]:
        nonlocal build_type, dispatched
        calls.append(args)
        if args[:2] == ["workflow", "run"]:
            dispatched = True
            ids.append(args[-1].removeprefix("dispatch_id="))
            return 0, "", ""
        if args[:3] == ["api", "-X", "PUT"] and args[3].endswith("/pages"):
            build_type = "workflow"
            return 0, "", ""
        endpoint = args[-1]
        if endpoint.endswith("/commits/main"):
            return 0, json.dumps({"sha": SHA}), ""
        if "ci.yml/runs" in endpoint or "release-candidate.yml/runs" in endpoint:
            return (
                0,
                json.dumps(
                    {
                        "workflow_runs": [
                            {"head_sha": SHA, "status": "completed", "conclusion": "success"}
                        ]
                    }
                ),
                "",
            )
        if endpoint.endswith("/pages"):
            return (
                0,
                json.dumps(
                    {
                        "build_type": build_type,
                        "html_url": "https://4444j99.github.io/hand-script/",
                    }
                ),
                "",
            )
        if "pages.yml/runs" in endpoint:
            runs = (
                [
                    {
                        "id": 301,
                        "display_title": f"pages {ids[0]}",
                        "head_sha": SHA,
                        "status": "completed",
                        "conclusion": "success",
                    }
                ]
                if dispatched
                else []
            )
            return 0, json.dumps({"workflow_runs": runs}), ""
        raise AssertionError(f"unexpected gh call: {args}")

    bad_manifest = {"files": {k: "0" * 64 for k in publish_pages.VERIFY_LIVE_FILES}}

    def bad_fetch(url: str) -> bytes:
        if url.endswith("site-manifest.json"):
            return json.dumps(bad_manifest).encode("utf-8")
        return b"corrupted"

    with (
        mock.patch.object(publish_pages, "_run_gh", side_effect=fake_gh),
        mock.patch.object(publish_pages, "check_local_release", return_value=("0.1.0", True, [])),
        pytest.raises(publish_pages.PublishError, match="SHA-256 mismatch"),
    ):
        publish_pages.enable_pages(
            ROOT, repo="4444J99/hand-script", timeout=10, poll_interval=0.0, fetcher=bad_fetch
        )

    assert [
        "api",
        "-X",
        "PUT",
        "repos/4444J99/hand-script/pages",
        "-f",
        "build_type=workflow",
    ] in calls


def test_enable_aborts_before_mutating_when_preflight_fails() -> None:
    calls: list[list[str]] = []

    def fake_gh(args: list[str]) -> tuple[int, str, str]:
        calls.append(args)
        return 1, "", "gh: auth failed"

    with (
        mock.patch.object(publish_pages, "_run_gh", side_effect=fake_gh),
        mock.patch.object(publish_pages, "check_local_release", return_value=("0.1.0", True, [])),
        pytest.raises(publish_pages.PublishError, match="preflight failed"),
    ):
        publish_pages.enable_pages(ROOT, repo="4444J99/hand-script")

    assert not any(cmd[0] == "workflow" or "-X" in cmd for cmd in calls)


def test_cli_validation_errors(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        publish_pages.main(["--enable", "--offline"])
    assert exc.value.code == 2

    assert publish_pages.main(["--check", "--offline", "--repo", "bad slug", "--json"]) == 1
    assert "invalid repository slug" in capsys.readouterr().out


def test_enable_aborts_if_main_moves_before_dispatch() -> None:
    calls: list[list[str]] = []
    commit_reads = 0
    moved_sha = "fedcba9876543210fedcba9876543210fedcba98"

    def fake_gh(args: list[str]) -> tuple[int, str, str]:
        nonlocal commit_reads
        calls.append(args)
        if args[:2] == ["workflow", "run"]:
            raise AssertionError("workflow run must not execute after main moves")
        endpoint = args[-1]
        if endpoint.endswith("/commits/main"):
            commit_reads += 1
            return 0, json.dumps({"sha": SHA if commit_reads == 1 else moved_sha}), ""
        if "ci.yml/runs" in endpoint or "release-candidate.yml/runs" in endpoint:
            return (
                0,
                json.dumps(
                    {
                        "workflow_runs": [
                            {"head_sha": SHA, "status": "completed", "conclusion": "success"}
                        ]
                    }
                ),
                "",
            )
        if endpoint.endswith("/pages"):
            return (
                0,
                json.dumps(
                    {
                        "build_type": "workflow",
                        "html_url": "https://4444j99.github.io/hand-script/",
                    }
                ),
                "",
            )
        if "pages.yml/runs" in endpoint:
            return 0, json.dumps({"workflow_runs": []}), ""
        raise AssertionError(f"unexpected gh call: {args}")

    with (
        mock.patch.object(publish_pages, "_run_gh", side_effect=fake_gh),
        mock.patch.object(publish_pages, "check_local_release", return_value=("0.1.0", True, [])),
        pytest.raises(publish_pages.PublishError, match="main moved from preflighted"),
    ):
        publish_pages.enable_pages(ROOT, repo="4444J99/hand-script", timeout=10, poll_interval=0.0)

    assert not any(cmd[:2] == ["workflow", "run"] for cmd in calls)


def test_enable_fails_immediately_if_dispatched_run_has_different_sha() -> None:
    dispatched = False
    ids: list[str] = []
    other_sha = "fedcba9876543210fedcba9876543210fedcba98"

    def fake_gh(args: list[str]) -> tuple[int, str, str]:
        nonlocal dispatched
        if args[:2] == ["workflow", "run"]:
            dispatched = True
            ids.append(args[-1].removeprefix("dispatch_id="))
            return 0, "", ""
        endpoint = args[-1]
        if endpoint.endswith("/commits/main"):
            return 0, json.dumps({"sha": SHA}), ""
        if "ci.yml/runs" in endpoint or "release-candidate.yml/runs" in endpoint:
            return (
                0,
                json.dumps(
                    {
                        "workflow_runs": [
                            {"head_sha": SHA, "status": "completed", "conclusion": "success"}
                        ]
                    }
                ),
                "",
            )
        if endpoint.endswith("/pages"):
            return (
                0,
                json.dumps(
                    {
                        "build_type": "workflow",
                        "html_url": "https://4444j99.github.io/hand-script/",
                    }
                ),
                "",
            )
        if "pages.yml/runs" in endpoint:
            runs = (
                [
                    {
                        "id": 401,
                        "display_title": f"pages {ids[0]}",
                        "head_sha": other_sha,
                        "status": "in_progress",
                        "conclusion": None,
                    }
                ]
                if dispatched
                else []
            )
            return 0, json.dumps({"workflow_runs": runs}), ""
        raise AssertionError(f"unexpected gh call: {args}")

    with (
        mock.patch.object(publish_pages, "_run_gh", side_effect=fake_gh),
        mock.patch.object(publish_pages, "check_local_release", return_value=("0.1.0", True, [])),
        pytest.raises(publish_pages.PublishError, match="checked out fedcba9 instead of"),
    ):
        publish_pages.enable_pages(ROOT, repo="4444J99/hand-script", timeout=600, poll_interval=1.0)


def test_enable_ignores_a_concurrent_run_with_another_dispatch_id() -> None:
    ids: list[str] = []

    def fake_gh(args: list[str]) -> tuple[int, str, str]:
        if args[:2] == ["workflow", "run"]:
            ids.append(args[-1].removeprefix("dispatch_id="))
            return 0, "", ""
        endpoint = args[-1]
        if endpoint.endswith("/commits/main"):
            return 0, json.dumps({"sha": SHA}), ""
        if "ci.yml/runs" in endpoint or "release-candidate.yml/runs" in endpoint:
            ok = {"head_sha": SHA, "status": "completed", "conclusion": "success"}
            return 0, json.dumps({"workflow_runs": [ok]}), ""
        if endpoint.endswith("/pages"):
            return 0, json.dumps({"build_type": "workflow", "html_url": "http://x.example/"}), ""
        if "pages.yml/runs" in endpoint:
            runs = []
            if ids:
                runs = [
                    {
                        "id": 503,
                        "display_title": "pages someone-else",
                        "head_sha": SHA,
                        "status": "completed",
                        "conclusion": "failure",
                    },
                    {
                        "id": 502,
                        "display_title": f"pages {ids[0]}",
                        "head_sha": SHA,
                        "status": "completed",
                        "conclusion": "success",
                    },
                ]
            return 0, json.dumps({"workflow_runs": runs}), ""
        raise AssertionError(f"unexpected gh call: {args}")

    with (
        mock.patch.object(publish_pages, "_run_gh", side_effect=fake_gh),
        mock.patch.object(publish_pages, "check_local_release", return_value=("0.1.0", True, [])),
        pytest.raises(publish_pages.PublishError, match="non-HTTPS"),
    ):
        # The own run (502) was selected, not 503; the plain-http URL is then refused.
        publish_pages.enable_pages(ROOT, repo="4444J99/hand-script", timeout=10, poll_interval=0.0)
