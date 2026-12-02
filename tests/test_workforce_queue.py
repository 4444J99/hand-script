import re
from pathlib import Path

QUEUE = Path(__file__).parents[1] / "docs" / "WORKFORCE-QUEUE.md"


def test_queue_has_eight_complete_issue_specs() -> None:
    text = QUEUE.read_text(encoding="utf-8")
    sections = re.split(r"(?m)^## \d+\. `", text)[1:]
    assert len(sections) == 8
    for section in sections:
        title, body = section.split("`\n", 1)
        assert title.startswith("[workforce] ")
        for heading in ("### What to build", "### Why", "### Done when", "### Rules"):
            assert heading in body
        assert "**Gate:** `ruff check . && ruff format --check . && pytest`" in body


def test_queue_obeys_planner_content_constraints() -> None:
    text = QUEUE.read_text(encoding="utf-8")
    assert "## Owner-only next actions" in text
    owner_actions = text.split("## Owner-only next actions", 1)[1]
    assert len(re.findall(r"(?m)^\d+\. ", owner_actions)) == 3
    assert "TODO" not in text
