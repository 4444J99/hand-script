"""CONTRIBUTING, SECURITY and the issue and PR templates exist and agree with the rules."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FENCE = re.compile(r"```[a-z]*\n(.*?)```", re.DOTALL)
GATE = (
    ".venv/bin/ruff check .",
    ".venv/bin/ruff format --check .",
    ".venv/bin/mypy src/hand_script tools",
    ".venv/bin/pytest",
)
FORMS = {
    "bug.yml": {"labels": "bug"},
    "data-correction.yml": {"labels": "data"},
    "new-script.yml": {"labels": "enhancement"},
}


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def _lines(text: str) -> set[str]:
    return {line.strip() for line in text.splitlines()}


def _gate_commands(text: str) -> list[str]:
    """The gate lines of the first fenced block that holds them all, in order."""
    for block in FENCE.findall(text):
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if all(cmd in lines for cmd in GATE):
            return [line for line in lines if line in GATE]
    raise AssertionError("no fenced block holds the whole gate")


def _form_ids_and_required(text: str) -> dict[str, bool]:
    """Map each input/textarea id to whether it is required (a restricted-YAML read)."""
    result: dict[str, bool] = {}
    for chunk in re.split(r"\n  - type: ", text)[1:]:
        kind = chunk.split("\n", 1)[0].strip()
        if kind == "markdown":
            continue
        found = re.search(r"^    id: (\S+)$", chunk, re.MULTILINE)
        assert found, f"a {kind} field has no id"
        result[found.group(1)] = bool(re.search(r"^      required: true$", chunk, re.MULTILINE))
    return result


def test_the_files_exist():
    for rel in (
        "CONTRIBUTING.md",
        "SECURITY.md",
        ".github/pull_request_template.md",
        ".github/ISSUE_TEMPLATE/config.yml",
        *(f".github/ISSUE_TEMPLATE/{name}" for name in FORMS),
    ):
        assert (ROOT / rel).is_file(), rel


def test_readme_links_resolve():
    readme = _read("README.md")
    for name in ("CONTRIBUTING.md", "SECURITY.md"):
        assert f"]({name})" in readme, name
        assert (ROOT / name).is_file()


def test_every_relative_link_in_the_new_files_resolves():
    for rel in ("CONTRIBUTING.md", "SECURITY.md"):
        for target in re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", _read(rel)):
            if "://" in target:
                continue
            assert (ROOT / target).exists(), f"{rel} links to missing {target}"


def test_contributing_gate_equals_agents_md():
    assert _gate_commands(_read("CONTRIBUTING.md")) == _gate_commands(_read("AGENTS.md"))
    text = _read("CONTRIBUTING.md")
    assert '.venv/bin/pip install -e ".[dev]"' in text
    for needle in (
        "alphabet-data-schema.md",
        "sheets/",
        "cited to",
        "CHANGELOG.md",
        "Closes #N",
        "SECURITY.md",
    ):
        assert needle in text, needle


def test_security_policy_scope_and_private_reporting():
    text = _read("SECURITY.md")
    needles = ("Path traversal", "CSV injection", "overwrite", "private vulnerability reporting")
    for needle in needles:
        assert needle in text, needle
    assert "@" not in text, "SECURITY.md must not invent a contact address"
    assert "mailto:" not in text


def test_issue_forms_have_the_issue_form_keys():
    for name, expected in FORMS.items():
        text = _read(f".github/ISSUE_TEMPLATE/{name}")
        for key in ("name", "description", "labels", "body"):
            assert re.search(rf"^{key}:", text, re.MULTILINE), f"{name}: {key}"
        assert f"labels: [{expected['labels']}]" in text, name
        assert "\t" not in text, f"{name}: tabs are not valid YAML indentation"
        fields = _form_ids_and_required(text)
        assert fields, name
        assert any(fields.values()), f"{name}: no required field"


def test_data_correction_requires_a_source():
    fields = _form_ids_and_required(_read(".github/ISSUE_TEMPLATE/data-correction.yml"))
    assert fields.get("source") is True


def test_new_script_form_points_to_the_schema():
    assert "alphabet-data-schema.md" in _read(".github/ISSUE_TEMPLATE/new-script.yml")


def test_config_keeps_blank_issues_off():
    assert "blank_issues_enabled: false" in _lines(_read(".github/ISSUE_TEMPLATE/config.yml"))


def test_pull_request_template_asks_for_the_rules():
    text = _read(".github/pull_request_template.md")
    assert text.startswith("Closes #")
    assert "verified" in text
    for cmd in GATE:
        assert cmd in text, cmd
    assert "CHANGELOG.md" in text


def test_the_form_reader_rejects_a_field_without_an_id():
    broken = "body:\n  - type: input\n    attributes:\n      label: x\n"
    try:
        _form_ids_and_required(broken)
    except AssertionError:
        return
    raise AssertionError("a field with no id was accepted")
