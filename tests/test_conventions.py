import io
import json
import unicodedata
from contextlib import redirect_stdout
from datetime import date

import pytest

from hand_script import cli, conventions, packet, scripts, sheets


def test_registry_audit_is_clean():
    assert conventions.audit() == []


def test_every_script_with_a_data_file_is_covered_once():
    systems = conventions.load()["systems"]
    covered = [s for sys_ in systems for s in sys_["scripts"]]
    assert sorted(covered) == scripts.available()
    assert conventions.for_script("katakana")["id"] == "japanese"
    assert conventions.for_script("kangxi-radicals")["id"] == "chinese"
    assert conventions.for_script("nope") is None


def test_every_entry_has_numerals_punctuation_dates_and_sources():
    for sys_ in conventions.load()["systems"]:
        assert sys_["numerals"] or sys_["numerals_note"], sys_["id"]
        for ns in sys_["numerals"]:
            assert ns["examples"] and ns["signs"] and ns["composition"], sys_["id"]
        assert sys_["punctuation"]["marks"] and sys_["punctuation"]["examples"], sys_["id"]
        assert sys_["dates"]["examples"], sys_["id"]
        assert sys_["sources"], sys_["id"]


@pytest.mark.parametrize(
    ("system", "written", "value"),
    [
        ("latin", "MCMLXXXIV", 1984),
        ("latin", "MMXXVI", 2026),
        ("old-english", "·iiii·", 4),
        ("italian", "MCCC", 1300),
        ("italian", "1321", 1321),
        ("greek", "͵βκϛʹ", 2026),
        ("cyrillic", "҂вкѕ", 2026),
        ("hebrew", "ט״ו", 15),
        ("hebrew", "תשפ״ז", 787),
        ("arabic", "٢٠٢٦", 2026),
        ("persian", "۱۴۰۵", 1405),
        ("armenian", "ՍԻԶ", 2026),
        ("georgian", "ცკვ", 2026),
        ("ethiopic", "፳፻፳፮", 2026),
        ("tamil", "௨௲௨௰௬", 2026),
        ("japanese", "二千二十六", 2026),
        ("chinese", "二千零二十六", 2026),
        ("chinese", "二〇二六", 2026),
        ("japanese", "二〇二六", 2026),
        ("hangul", "이천이십육", 2026),
        ("phoenician", "𐤘𐤗𐤛", 33),
    ],
)
def test_worked_examples_compute(system, written, value):
    entry = next(s for s in conventions.load()["systems"] if s["id"] == system)
    values = []
    for ns in entry["numerals"]:
        try:
            values.append(conventions.number_value(ns, written))
        except conventions.ConventionsError:
            continue
    assert value in values


def test_number_value_kinds_and_errors():
    roman = {
        "system": "r",
        "kind": "roman",
        "signs": [
            {"glyph": "I", "value": 1},
            {"glyph": "V", "value": 5},
            {"glyph": "X", "value": 10},
        ],
    }
    assert conventions.number_value(roman, "XIV") == 14
    assert conventions.number_value(roman, "IX") == 9
    mult = {
        "system": "m",
        "kind": "multiplicative",
        "signs": [
            {"glyph": "一", "value": 1},
            {"glyph": "二", "value": 2},
            {"glyph": "十", "value": 10, "multiplier": True},
            {"glyph": "万", "value": 10000, "multiplier": True},
        ],
    }
    assert conventions.number_value(mult, "十二") == 12
    assert conventions.number_value(mult, "二十一万") == 210000
    with pytest.raises(conventions.ConventionsError):
        conventions.number_value(roman, "XQ")


def test_audit_catches_a_wrong_example(monkeypatch):
    data = json.loads(json.dumps(conventions.load()))
    data["systems"][0]["numerals"][0]["examples"][0]["value"] += 1
    monkeypatch.setattr(conventions, "load", lambda: data)
    assert any("computes to" in p for p in conventions.audit())


def test_parse_rejects_malformed_entries():
    good = json.loads(json.dumps(conventions.load()))
    bad = json.loads(json.dumps(good))
    bad["systems"][0]["numerals"][0]["kind"] = "abacus"
    with pytest.raises(conventions.ConventionsError):
        conventions.parse(bad)
    dup = json.loads(json.dumps(good))
    dup["systems"][1]["scripts"].append(dup["systems"][0]["scripts"][0])
    with pytest.raises(conventions.ConventionsError):
        conventions.parse(dup)
    nodates = json.loads(json.dumps(good))
    nodates["systems"][0]["dates"]["examples"] = []
    with pytest.raises(conventions.ConventionsError):
        conventions.parse(nodates)


def test_unicode_digits_match_their_values():
    for sys_ in conventions.load()["systems"]:
        for ns in sys_["numerals"]:
            if ns["kind"] != "positional":
                continue
            for s in ns["signs"]:
                assert unicodedata.digit(s["glyph"]) == s["value"], (sys_["id"], s)


def test_sheet_for_every_script():
    for sid in scripts.available():
        data = scripts.load(sid)
        assert ("conventions", conventions.conventions_sheet) in sheets.sheet_kinds(data)
        html = conventions.conventions_sheet(data)
        entry = conventions.for_script(sid)
        assert "numerals, punctuation and dates" in html
        assert html.count('class="sign"') == sum(len(ns["signs"]) for ns in entry["numerals"])
        assert "Sources:" in html and "<script" not in html.lower()
    arabic = conventions.conventions_sheet(scripts.load("arabic"))
    assert "<bdi>ي</bdi> 10" in arabic  # numbers stay on their letters in captions


def test_packet_drills_numbers_punctuation_and_dates():
    d = scripts.load("greek")
    week = packet.week_conventions(d, 0)
    assert len(week) == 7
    assert all(len(day) == packet.CONVENTIONS_PER_DAY for day in week[:6])
    assert week[6] == [i for day in week[:6] for i in day]
    assert packet.week_conventions(d, 1)[0] != week[0]
    html = packet.packet(d, [], date(2026, 12, 1))
    assert html.count("Numbers, punctuation and dates") == 14  # 7 drills + 7 key lines
    assert week[0][0]["prompt"] in html and week[0][0]["answer"] in html
    assert html.count("<section") == 8


def test_cli_conventions():
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert cli.main(["conventions", "hebrew"]) == 0
    assert "ט״ו = 15" in buf.getvalue()
    assert "thousands" in buf.getvalue()  # the composition rule is printed
    assert "HEBREW PUNCTUATION GERSHAYIM: Before the last letter" in buf.getvalue()
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert cli.main(["conventions", "--json"]) == 0
    assert len(json.loads(buf.getvalue())) == len(conventions.load()["systems"])
    with redirect_stdout(io.StringIO()):
        assert cli.main(["conventions", "nope"]) == 2


def test_coptic_era_offsets_match_the_example():
    dates = conventions.for_script("coptic")["dates"]
    assert "AD - 283 from 1 Thout" in dates["conventions"]
    assert "AD - 284 before that" in dates["conventions"]
    assert dates["examples"][0]["written"] == "AM 1743"  # 2026 - 283, from 11 Sept 2026
