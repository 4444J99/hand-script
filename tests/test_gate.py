"""tools/gate.py: the one-command gate runs AGENTS.md's commands in order and stops early."""

from __future__ import annotations

import importlib.util
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("gate_tool", ROOT / "tools" / "gate.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["gate_tool"] = module
    spec.loader.exec_module(module)
    return module


gate = _load()


class Recorder:
    """A stub runner: records each command and fails the ones in ``fail`` (index -> code)."""

    def __init__(self, fail: dict[int, int] | None = None) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.fail = fail or {}

    def __call__(self, argv: Sequence[str]) -> int:
        self.calls.append(tuple(argv))
        return self.fail.get(len(self.calls) - 1, 0)


def _words(calls: list[tuple[str, ...]]) -> list[str]:
    return [" ".join(c[2:]) for c in calls]  # drop interpreter and -m


def test_runs_the_four_commands_in_order() -> None:
    rec = Recorder()
    messages: list[str] = []
    steps = gate.plan(False, False)
    assert gate.run(steps, rec, messages.append) == 0
    assert _words(rec.calls) == [
        "ruff check .",
        "ruff format --check .",
        "mypy src/hand_script tools",
        "pytest",
    ]
    assert all(c[:2] == (sys.executable, "-m") for c in rec.calls)
    assert messages[-1] == "gate: passed (4 steps)"


@pytest.mark.parametrize("failing", [0, 1, 2, 3])
def test_stops_at_the_first_failure_with_its_exit_code(failing: int) -> None:
    rec = Recorder({failing: 7})
    messages: list[str] = []
    assert gate.run(gate.plan(False, False), rec, messages.append) == 7
    assert len(rec.calls) == failing + 1
    assert any(f"FAILED at step {failing + 1}" in m for m in messages)


def test_optional_steps_run_last_when_their_prerequisites_exist() -> None:
    steps = gate.plan(True, True, fonts_check=lambda: True, browser_check=lambda: True)
    assert [s.label for s in steps][4:] == [
        "hand-script glyphs",
        "pytest -n 0 tests/test_site_browser.py",
    ]
    rec = Recorder()
    gate.run(steps, rec, lambda _m: None)
    assert _words(rec.calls)[4:] == ["hand_script glyphs", "pytest -n 0 tests/test_site_browser.py"]


def test_missing_fonts_or_browser_skip_with_a_message() -> None:
    messages: list[str] = []
    steps = gate.plan(
        True, True, fonts_check=lambda: False, browser_check=lambda: False, out=messages.append
    )
    assert len(steps) == 4
    assert any("skipping glyphs" in m and "fonts --fetch" in m for m in messages)
    assert any("skipping browser" in m and "playwright install chromium" in m for m in messages)


def test_flags_off_never_probe() -> None:
    def boom() -> bool:
        raise AssertionError("probed without the flag")

    assert len(gate.plan(False, False, fonts_check=boom, browser_check=boom)) == 4


def test_fonts_ready_needs_a_font_file(tmp_path: Path) -> None:
    assert not gate.fonts_ready(tmp_path)
    (tmp_path / "fonts").mkdir()
    assert not gate.fonts_ready(tmp_path)
    (tmp_path / "fonts" / "Noto.ttf").write_bytes(b"x")
    assert gate.fonts_ready(tmp_path)


def test_browser_ready_follows_the_probe_exit_status() -> None:
    assert gate.browser_ready(Recorder()) is True
    assert gate.browser_ready(Recorder({0: 1})) is False


def test_main_runs_the_gate_and_returns_the_exit_status() -> None:
    rec = Recorder({1: 3})
    assert gate.main([], runner=rec) == 3
    assert len(rec.calls) == 2
    assert gate.main([], runner=Recorder()) == 0


def test_the_commands_match_agents_md_and_contributing() -> None:
    documented = [
        line.strip()
        for line in (ROOT / "AGENTS.md").read_text(encoding="utf-8").splitlines()
        if line.strip().startswith(".venv/bin/") and "hand-script" not in line
    ]
    gate_lines = [".venv/bin/" + " ".join(words) for words in gate.GATE]
    assert documented[:4] == gate_lines
    for rel in ("AGENTS.md", "CONTRIBUTING.md"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "tools/gate.py" in text, rel
        assert "--glyphs" in text and "--browser" in text, rel
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "hand-script glyphs" in agents and " ".join(gate.BROWSER[1:]) in re.sub(
        r"\s+", " ", agents.replace(".venv/bin/pytest", "pytest")
    )
