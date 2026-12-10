"""`hand-script stills`: 1080 x 1350 PNG per complete script, with a sha256 manifest."""

from __future__ import annotations

import hashlib
import json
import os
import struct
from pathlib import Path

import pytest

from hand_script import cli, coverage, stills
from hand_script import scripts as alphabet_data

IDS = ["greek", "hebrew", "latin"]


def _size(png: bytes) -> tuple[int, int]:
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", png[16:24])  # type: ignore[return-value]


def _require_browser(tmp_path: Path) -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        pytest.skip("playwright is not installed")
    try:
        with sync_playwright() as pw:
            pw.chromium.launch(
                executable_path=os.environ.get("HAND_SCRIPT_CHROMIUM") or None
            ).close()
    except Exception as exc:
        if os.environ.get("HAND_SCRIPT_REQUIRE_BROWSER") == "1":
            raise
        pytest.skip(f"chromium cannot start: {str(exc).splitlines()[0]}")


def test_complete_scripts_match_coverage() -> None:
    assert set(IDS) <= set(stills.complete_scripts())
    for sid in stills.complete_scripts():
        assert coverage.gaps(sid) == {}


def test_html_uses_only_data_and_is_deterministic() -> None:
    for sid in IDS:
        script = alphabet_data.load(sid)
        html = stills.render_html(script)
        assert html == stills.render_html(script)
        source, _ = stills.source_of(script) or ("", "")
        assert source in html or source.replace("&", "&amp;") in html
        assert "<footer>Source:" in html
        assert script["letters"][0]["name"] in html


def test_script_without_a_source_is_refused() -> None:
    script = dict(alphabet_data.load("greek"), copy_lines=[{"text": "x"}])
    assert stills.source_of(script) is None
    with pytest.raises(ValueError, match="no source"):
        stills.render_html(script)


def test_render_size_manifest_and_determinism(tmp_path: Path) -> None:
    _require_browser(tmp_path)
    first = stills.render(tmp_path / "a", IDS)
    second = stills.render(tmp_path / "b", IDS)
    assert [e["script"] for e in first["images"]] == IDS
    assert first == second
    manifest = json.loads((tmp_path / "a" / stills.MANIFEST).read_text(encoding="utf-8"))
    assert manifest == first
    assert (tmp_path / "a" / stills.MANIFEST).read_bytes() == (
        tmp_path / "b" / stills.MANIFEST
    ).read_bytes()
    for entry in manifest["images"]:
        data = (tmp_path / "a" / entry["file"]).read_bytes()
        assert _size(data) == (1080, 1350)
        assert entry["sha256"] == hashlib.sha256(data).hexdigest()
        assert data == (tmp_path / "b" / entry["file"]).read_bytes()
        assert entry["source"] and entry["edition"]


def test_cli_and_unknown_script(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["stills", "nonsense", "--out", str(tmp_path)]) == 2
    assert "nonsense" in capsys.readouterr().err
