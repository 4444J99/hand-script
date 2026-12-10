"""`hand-script stills`: 1080 x 1350 PNG per complete script, with a sha256 manifest."""

from __future__ import annotations

import hashlib
import json
import os
import struct
from pathlib import Path

import pytest

from hand_script import cli, coverage, fonts, stills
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


def test_both_practice_forms_are_shown() -> None:
    script = alphabet_data.load("latin")
    html = stills.render_html(script)
    first = script["letters"][0]["practice"]
    assert " ".join(first[:2]) in html


def test_shown_notes_are_short_when_the_file_has_enough() -> None:
    for sid in stills.complete_scripts():
        script = alphabet_data.load(sid)
        shown = stills.shown_letters(script)
        assert len(shown) == min(stills.LETTERS, len(script["letters"]))
        short = [x for x in script["letters"] if len(x.get("formation", "")) <= stills.NOTE_LIMIT]
        if len(short) >= stills.LETTERS:
            assert all(len(x.get("formation", "")) <= stills.NOTE_LIMIT for x in shown)


def test_missing_fonts_are_reported_not_rendered(tmp_path: Path) -> None:
    script = alphabet_data.load("tibetan")
    with pytest.raises(fonts.FontsError, match="missing"):
        stills.faces_for(script, tmp_path)
    with pytest.raises(fonts.FontsError, match="fonts --fetch"):
        stills.render(tmp_path / "out", ["tibetan"], font_dir=tmp_path)
    assert not (tmp_path / "out" / stills.MANIFEST).exists()


def test_html_names_registered_faces_by_file_url(tmp_path: Path) -> None:
    script = alphabet_data.load("greek")
    face = tmp_path / "NotoSerif-Regular.ttf"
    html = stills.render_html(script, {"Noto Serif": face})
    assert "@font-face{font-family:'Noto Serif'" in html
    assert face.resolve().as_uri() in html


def _require_fonts() -> Path:
    directory = fonts.font_dir()
    try:
        for sid in IDS:
            stills.faces_for(alphabet_data.load(sid), directory)
    except fonts.FontsError:
        pytest.skip("faces not fetched (hand-script fonts --fetch)")
    return directory


def test_render_size_manifest_and_determinism(tmp_path: Path) -> None:
    _require_browser(tmp_path)
    _require_fonts()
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


def test_hanzi_notes_come_from_stroke_order() -> None:
    script = alphabet_data.load("hanzi")
    shown = stills.shown_letters(script)
    assert all(stills.note_of(x) == x["stroke_order"] for x in shown)
    html = stills.render_html(script)
    assert all(x["stroke_order"].split(":")[0][:1] in html for x in shown)
    assert '<div class="note"></div>' not in html


def test_text_characters_beyond_the_letters_face_get_registered_faces(tmp_path: Path) -> None:
    """The faces chosen for Ethiopic are named in the error for an empty font folder, so the
    selection is checked without the font files."""
    script = alphabet_data.load("ethiopic")
    with pytest.raises(fonts.FontsError) as err:
        stills.faces_for(script, tmp_path)
    assert "NotoSerifEthiopic-Regular.ttf" in str(err.value)
    assert "NotoSerif-Regular.ttf" in str(err.value)


def test_png_and_manifest_are_replaced_atomically(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "x.png"
    target.write_bytes(b"old")
    stills._replace(target, b"new")
    assert target.read_bytes() == b"new"
    monkeypatch.setattr(os, "replace", lambda *_: (_ for _ in ()).throw(OSError("boom")))
    with pytest.raises(OSError):
        stills._replace(target, b"newer")
    assert target.read_bytes() == b"new"
    assert [p.name for p in tmp_path.iterdir()] == ["x.png"]


def test_stills_completes_script_ids() -> None:
    from hand_script import completion

    assert completion.REGISTRY_ARGUMENTS[(("stills",), "script")][0] == "alphabets"
