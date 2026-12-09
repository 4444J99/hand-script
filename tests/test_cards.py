"""`hand-script cards`: flashcards whose fronts and backs land in matching cells."""

from __future__ import annotations

import html
import re
from pathlib import Path

import pytest

from hand_script import cards, cli, paper, scripts

IDS = scripts.available()
CARD = re.compile(
    r'<div class="card card-(front|back)[^"]*" data-card="(\d+)" data-side="\w+" '
    r'data-row="(\d+)" data-col="(\d+)" style="grid-row: (\d+); grid-column: (\d+)">'
)


def _pages(page: str) -> list[list[tuple[str, int, int, int, int, int]]]:
    out = []
    for section in page.split('<section class="cards-page">')[1:]:
        out.append(
            [
                (side, int(n), int(r), int(c), int(gr), int(gc))
                for side, n, r, c, gr, gc in CARD.findall(section)
            ]
        )
    return out


def test_28_alphabet_files_render() -> None:
    assert len(IDS) == 28


@pytest.mark.parametrize("paper_id", list(paper.PAPERS))
@pytest.mark.parametrize("script_id", IDS)
def test_every_file_renders_and_passes_the_audit(script_id: str, paper_id: str) -> None:
    page = paper.apply(cards.render_cards(script_id), paper_id)
    assert paper.audit(page, paper_id) == []
    total = len(scripts.load(script_id)["letters"])
    flat = [cell for pg in _pages(page) for cell in pg]
    assert sum(1 for c in flat if c[0] == "front") == total
    assert sum(1 for c in flat if c[0] == "back") == total


@pytest.mark.parametrize("paper_id", list(paper.PAPERS))
@pytest.mark.parametrize("script_id", IDS)
def test_back_is_behind_front_in_the_mirrored_cell(script_id: str, paper_id: str) -> None:
    page = paper.apply(cards.render_cards(script_id), paper_id)
    pages = _pages(page)
    assert len(pages) % 2 == 0
    for fronts, backs in zip(pages[0::2], pages[1::2], strict=True):
        assert {c[0] for c in fronts} == {"front"} and {c[0] for c in backs} == {"back"}
        by_card = {c[1]: c for c in backs}
        assert sorted(by_card) == sorted(c[1] for c in fronts)
        for _, number, row, col, grow, gcol in fronts:
            _, _, brow, bcol, bgrow, bgcol = by_card[number]
            assert brow == row and bgrow == grow  # same row
            assert bcol == cards.COLUMNS - 1 - col  # flipping the sheet mirrors the columns
            assert bgcol == cards.COLUMNS - col  # and the grid placement says the same
            assert gcol == col + 1


@pytest.mark.parametrize("script_id", ["arabic", "hebrew"])
def test_right_to_left_scripts_fill_fronts_from_the_right(script_id: str) -> None:
    fronts, backs = _pages(cards.render_cards(script_id))[:2]
    assert (fronts[0][2], fronts[0][3]) == (0, cards.COLUMNS - 1)  # card 1: row 0, rightmost
    assert (fronts[1][2], fronts[1][3]) == (0, cards.COLUMNS - 2)
    assert backs[0][3] == 0  # and its back is mirrored to the left
    assert 'dir="rtl"' in cards.render_cards(script_id)


def test_left_to_right_script_fills_fronts_from_the_left() -> None:
    fronts, backs = _pages(cards.render_cards("greek"))[:2]
    assert [c[3] for c in fronts[:2]] == [0, 1]
    assert [c[3] for c in backs[:2]] == [1, 0]


def test_the_cell_grid_is_the_same_on_both_papers() -> None:
    page = cards.render_cards("greek")
    assert _pages(paper.apply(page, "a4")) == _pages(paper.apply(page, "letter"))
    assert (
        paper.get("letter").content_height >= cards.CAPTION_MM + cards.ROWS * cards.CARD_HEIGHT_MM
    )


def test_a_card_carries_the_data_files_fields() -> None:
    data = scripts.load("greek")["letters"][0]
    page = cards.render_cards("greek")
    first_back = page.split('data-side="back"', 1)[1].split("</div>", 1)[0]
    assert f'card-name">{data["name"]}<' in first_back
    plain = html.unescape(re.sub(r"<[^>]+>", "", first_back))
    assert data["sound"] in plain and data["formation"] in plain
    assert f"{data['upper']} {data['lower']}" in page.split('data-side="front"', 1)[1]


def test_output_is_byte_deterministic() -> None:
    assert cards.render_cards("hebrew") == cards.render_cards("hebrew")


def test_unknown_script_raises() -> None:
    with pytest.raises(KeyError):
        cards.render_cards("klingon")


def test_cli_writes_the_file_and_exits_2_on_an_unknown_script(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "c.html"
    assert cli.main(["cards", "hebrew", "--paper", "letter", "-o", str(out)]) == 0
    assert "size: letter" in out.read_text(encoding="utf-8")
    assert cli.main(["cards", "klingon"]) == 2
    assert "unknown script" in capsys.readouterr().err
