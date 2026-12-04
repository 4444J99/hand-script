"""Latin hands: data invariants, proportions of the ruled sheets, CLI."""

import copy
import json
import math
import re
import string
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from hand_script import hands, scripts
from hand_script.cli import main

SHEETS = Path(__file__).resolve().parents[1] / "sheets"
IDS = ["italic", "uncial", "carolingian", "secretary", "modern-cursive"]


def _letters(hid: str) -> list[str]:
    return [x["letter"] for x in hands.get_hand(hid)["letters"]]


def test_five_hands_each_with_cited_proportions_and_copy() -> None:
    doc = hands.load_hands()
    assert [h["id"] for h in doc["hands"]] == IDS
    assert "hands" not in scripts.available()  # not an alphabet data file
    for h in doc["hands"]:
        assert h["sources"] and h["copy"]["edition"] and h["copy"]["gloss"], h["id"]
        for x in h["letters"]:
            assert x["form"] and x["strokes"], (h["id"], x["letter"])
            for ch in x["letter"]:
                assert unicodedata.name(ch).startswith("LATIN SMALL LETTER"), ch
    broad = [h["id"] for h in doc["hands"] if h["unit"] == "nib widths"]
    assert broad == IDS[:4]
    assert hands.get_hand("modern-cursive")["pen_angle_deg"] is None


def test_letter_inventories_match_each_hand() -> None:
    full = list(string.ascii_lowercase)
    assert _letters("italic") == full
    assert _letters("modern-cursive") == full
    # Carolingian: no j, v, w; u serves for v; long s beside round s.
    caro = _letters("carolingian")
    assert not {"j", "v", "w"} & set(caro) and {"ſ", "s", "u"} <= set(caro)
    assert not {"j", "v", "w"} & set(_letters("uncial"))
    sec = _letters("secretary")
    assert set(full) <= set(sec) and {"ſ", "ꝛ"} <= set(sec)
    sec_forms = {x["letter"]: x["form"] for x in hands.get_hand("secretary")["letters"]}
    assert "reversed e" in sec_forms["e"] and "horned" in sec_forms["c"]
    assert "below the baseline" in sec_forms["h"]


def test_pen_angles_and_proportions() -> None:
    it = hands.get_hand("italic")
    assert it["pen_angle_deg"]["nominal"] == 45 and it["x_height"]["nominal"] == 5
    unc = hands.get_hand("uncial")
    assert unc["pen_angle_deg"]["nominal"] < it["pen_angle_deg"]["nominal"]
    assert unc["ascender"]["nominal"] < unc["x_height"]["nominal"] / 2  # barely breaks the lines
    caro = hands.get_hand("carolingian")
    assert caro["ascender"]["nominal"] >= caro["x_height"]["nominal"]
    assert hands.get_hand("modern-cursive")["slant_deg"]["nominal"] > it["slant_deg"]["nominal"]


def test_validate_rejects_bad_documents() -> None:
    raw = json.loads(json.dumps(hands.load_hands()))
    cases = []
    bad = copy.deepcopy(raw)
    bad["hands"][0]["x_height"]["nominal"] = 9
    cases.append((bad, "outside range"))
    bad = copy.deepcopy(raw)
    bad["hands"][0]["pen_angle_deg"] = None
    cases.append((bad, "needs a pen angle"))
    bad = copy.deepcopy(raw)
    bad["hands"][4]["pen_angle_deg"] = {"nominal": 0, "range": [0, 0]}
    cases.append((bad, "no pen angle"))
    bad = copy.deepcopy(raw)
    bad["hands"][1]["letters"].append(copy.deepcopy(bad["hands"][1]["letters"][0]))
    cases.append((bad, "duplicate letters"))
    bad = copy.deepcopy(raw)
    bad["hands"][2]["letters"][0]["strokes"] = []
    cases.append((bad, "needs a form and strokes"))
    bad = copy.deepcopy(raw)
    bad["hands"].append(copy.deepcopy(bad["hands"][0]))
    cases.append((bad, "duplicate id"))
    bad = copy.deepcopy(raw)
    del bad["hands"][3]["copy"]["edition"]
    cases.append((bad, "missing edition"))
    bad = copy.deepcopy(raw)
    bad["hands"][1]["scripts"] = ["italian"]
    cases.append((bad, "already written in 'italic'"))
    bad = copy.deepcopy(raw)
    bad["hands"][1]["scripts"] = "latin"
    cases.append((bad, "scripts must be a list"))
    for doc, msg in cases:
        with pytest.raises(hands.HandError, match=msg):
            hands.validate(doc)
    with pytest.raises(KeyError, match="unknown hand"):
        hands.get_hand("rustic")


def test_hands_link_the_alphabet_files_written_in_them() -> None:
    linked = {sid: h["id"] for h in hands.load_hands()["hands"] for sid in h.get("scripts", [])}
    assert linked == {"latin": "italic", "italian": "italic"}
    assert set(linked) <= set(scripts.available())
    assert hands.for_script("italian")["name"] == "Italic (chancery cursive)"
    assert hands.for_script("latin")["id"] == hands.for_script("italian")["id"] == "italic"
    assert hands.for_script("greek") is None
    # Every letter of the Italian main and loan tables has its italic ductus.
    ductus = set(_letters("italic"))
    doc = scripts.load("italian")
    plain = [x["lower"] for x in doc["letters"] + doc["supplement"][0]["letters"]]
    assert set(plain) <= ductus


def test_guide_lines_are_drawn_to_the_hand_proportions() -> None:
    for hid in IDS:
        h = hands.get_hand(hid)
        u = h["scale_mm"]
        off = hands.line_offsets(h)
        assert off["base"] - off["waist"] == pytest.approx(h["x_height"]["nominal"] * u)
        assert off["waist"] == pytest.approx(h["ascender"]["nominal"] * u)
        assert off["descender"] - off["base"] == pytest.approx(h["descender"]["nominal"] * u)
        svg = hands.ruled_rows(h, 2)
        ET.fromstring(svg)
        waist = [float(v) for v in re.findall(r'class="g-waist" x1="0" y1="([\d.]+)"', svg)]
        base = [float(v) for v in re.findall(r'class="g-base" x1="0" y1="([\d.]+)"', svg)]
        assert len(waist) == len(base) == 2
        assert base[0] - waist[0] == pytest.approx(h["x_height"]["nominal"] * u, abs=0.01)
        # Slant guides lean at the nominal slant.
        m = re.search(
            r'class="g-slant" x1="([\d.]+)" y1="([\d.]+)" x2="([\d.]+)" y2="([\d.]+)"', svg
        )
        x1, y1, x2, y2 = map(float, m.groups())
        lean = math.degrees(math.atan2(x2 - x1, y1 - y2))
        assert lean == pytest.approx(h["slant_deg"]["nominal"], abs=0.1)
        pens = re.findall(
            r'class="g-pen" x1="([\d.]+)" y1="([\d.]+)" x2="([\d.]+)" y2="([\d.]+)"', svg
        )
        if h["pen_angle_deg"] is None:
            assert not pens and hands.nib_ladder(h) == ""
        else:
            px1, py1, px2, py2 = map(float, pens[0])
            angle = math.degrees(math.atan2(py1 - py2, px2 - px1))
            assert angle == pytest.approx(h["pen_angle_deg"]["nominal"], abs=0.1)
            ladder = hands.nib_ladder(h)
            ET.fromstring(ladder)
            heights = [float(v) for v in re.findall(r'<rect [^>]*height="([\d.]+)"', ladder)]
            total = sum(h[k]["nominal"] for k in ("ascender", "x_height", "descender"))
            assert sum(heights) == pytest.approx(total * u, abs=0.01)


def test_copy_wraps_into_model_rows() -> None:
    sec = hands.get_hand("secretary")
    rows = hands.wrap(sec, sec["copy"]["text"])
    assert " ".join(rows) == sec["copy"]["text"].replace(" / ", " ")
    assert any(r.startswith("The droghte") for r in rows)  # verse break starts a row
<<<<<<< HEAD


def test_hand_sheet_paginates_unprintable_row_count_and_labels_fallbacks() -> None:
    hand = next(h for h in hands.load_hands()["hands"] if h["id"] == "italic")
    assert hands.hand_sheet(hand, 20).count('<section class="rows">') >= 3
    letter = hands.hand_sheet(hand, 12, paper_size="letter")
    assert letter.count('<section class="rows">') >= 3
    assert "@page { size: letter; margin: 12.7mm; }" in letter
    html = hands.hand_sheet(hand, 2)
    assert "not copying models" in html
    assert 'fill="#bbb"' not in html
||||||| e4eb9e1
=======


def test_copy_rows_fit_the_ruled_width() -> None:
>>>>>>> origin/main
    for hid in IDS:
        h = hands.get_hand(hid)
        per_row = int((hands.PAGE_W - 10) / (hands.font_size(h) * 0.5))
        assert all(len(r) <= per_row for r in hands.wrap(h, h["copy"]["text"]))


@pytest.mark.parametrize("size", ["a4", "letter"])
@pytest.mark.parametrize("hid", IDS)
def test_many_practice_rows_paginate_into_printable_blocks(hid: str, size: str) -> None:
    hand = hands.get_hand(hid)
    page = hands.paper.get(size)
    per_page = hands.rows_per_page(hand, size)
    assert per_page >= 1
    html = hands.hand_sheet(hand, per_page * 2 + 1, paper_size=size)
    svgs = re.findall(r"<svg\b.*?</svg>", html, flags=re.DOTALL)
    for svg in svgs:
        ET.fromstring(svg)
        assert float(re.search(r'height="([\d.]+)mm"', svg).group(1)) <= page.content_height
    counts = [v.count('class="g-base"') for v in svgs[-3:]]
    assert counts == [per_page, per_page, 1]
    assert html.count('class="page-break"') >= 2


def test_ductus_letters_are_neutral_labels_not_models() -> None:
    hand = next(h for h in hands.load_hands()["hands"] if h["id"] == "italic")
    html = hands.hand_sheet(hand, 2)
    assert "never as copying models" in html
    assert 'class="label"' in html
    assert f"font-family:{hand['font']}" not in html
    assert 'fill="#bbb"' not in html


def test_hand_sheet_contents_and_committed_copies() -> None:
    for hid in IDS:
        h = hands.get_hand(hid)
        page = hands.hand_sheet(h)
        assert page.count("<ol>") == len(h["letters"])
        assert page.count("<li>") == sum(len(x["strokes"]) for x in h["letters"])
        for svg in re.findall(r"<svg\b.*?</svg>", page, flags=re.DOTALL):
            ET.fromstring(svg)
        assert "<script" not in page
        committed = SHEETS / f"hand-{hid}.html"
        assert committed.read_text(encoding="utf-8") == page, f"regenerate {committed.name}"
    assert "roote" in hands.hand_sheet(hands.get_hand("secretary"))


def test_large_row_request_is_paginated_and_fallbacks_are_not_copy_models() -> None:
    html = hands.hand_sheet(hands.get_hand("secretary"), rows=30)
    assert html.count('<section class="rows">') >= 3
    assert "Letter labels are not copying models" in html
    copy = html.split("Copy:", 1)[1]
    assert "<text " not in copy


def test_practice_chunks_reserve_room_for_the_heading() -> None:
    hand = hands.get_hand("modern-cursive")
    html = hands.hand_sheet(hand, rows=30)
    row_height = hands.line_offsets(hand)["descender"] + hands.ROW_GAP
    capacity = int((hands.paper.get("a4").content_height - hands.PRACTICE_HEADING_MM) / row_height)
    assert capacity == 12
    assert "Practice rows 1-12</h2>" in html
    assert f'height="{capacity * row_height:g}mm"' in html


def test_cli_hands_and_hand_sheet(capsys, tmp_path: Path) -> None:
    assert main(["hands"]) == 0
    out = capsys.readouterr().out
    assert "Uncial [uncial]" in out and "Pen angle: none (monoline)" in out
    assert main(["hands", "italic"]) == 0
    out = capsys.readouterr().out
    assert "1. from just below the waistline" in out
    assert main(["hands", "carolingian", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data[0]["id"] == "carolingian"
    assert main(["hands", "nope"]) == 2
    capsys.readouterr()
    assert main(["hand-sheet", "all", "--out", str(tmp_path), "--rows", "3"]) == 0
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(f"hand-{i}.html" for i in IDS)
<<<<<<< HEAD
    assert (
        main(["hand-sheet", "italic", "--out", str(tmp_path), "--rows", "12", "--paper", "letter"])
        == 0
    )
    with pytest.raises(SystemExit, match="0"):
        main(["hand-sheet", "--help"])
    assert "paginated as needed" in capsys.readouterr().out
||||||| e4eb9e1
=======


def test_letter_paper_paginates_rows_that_only_fit_a4(tmp_path: Path) -> None:
    rc = main(["hand-sheet", "italic", "--out", str(tmp_path), "--rows", "9", "--paper", "letter"])
    assert rc == 0
    html = (tmp_path / "hand-italic.html").read_text(encoding="utf-8")
    assert html.count('class="page-break"') >= 1
    page = hands.paper.get("letter")
    for svg in re.findall(r"<svg\b.*?</svg>", html, flags=re.DOTALL):
        assert float(re.search(r'height="([\d.]+)mm"', svg).group(1)) <= page.content_height
>>>>>>> origin/main
