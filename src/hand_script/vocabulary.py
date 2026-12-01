"""Per-script vocabulary from the founding-text passages: word list, self-test, recall drills.

The passages are the `copy_lines` of an alphabet data file (the same lines the copy
sheets, workbook, daily page and packet use as founding texts). Each line's
word-for-word gloss (`words`) is the only source of words and meanings: nothing is
added here. A *word* is one glossed form; two forms are the same word when they are
equal after Unicode Normalization Form C (UAX #15) and full case folding (The Unicode
Standard, section 3.13, "Default Case Folding"), so ``Μῆνιν`` and ``μῆνιν`` are one
word while ``μῆνιν`` and the unaccented ``μηνιν`` stay two.

A word's *root* comes from `lexical_network.json` only, and only where the map has
one: the word must equal (after the same normalization) the `form` of a node in the
script and language that the alphabet file is mapped to in `LEXICAL_SOURCES`, and
that node must be linked to a `root` node by a `cognate` edge (or be derived from a
base by a `word_formation` edge). `comparison`, `translation`, `interpretation` and
`borrowing` edges never make a root: the map uses them precisely where there is no
inherited link.

Three outputs, all pure functions of the data, so byte-deterministic:

* `word_list_sheet` - every distinct word with its gloss(es), root and the passage
  lines it occurs in, with the lines, editions and standards cited at the end;
* `self_test_sheet` - a fold-over sheet: word to meaning, then meaning to word, with
  the answers in a right-hand column folded under along a dashed line;
* `week_words` - recall items for the weekly packet, drawn only from the words of
  passage lines the packet has already shown (see `met_lines`).
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from functools import cache
from html import escape

from . import sheets
from .etymology import LexicalNetwork, LexicalNode, load_lexical_network
from .founding import load_founding_texts

NORMALIZATION = (
    "Unicode Normalization Form C (Unicode Standard Annex #15) and full case folding "
    "(The Unicode Standard, section 3.13, Default Case Folding)"
)

# Alphabet data file id -> (lexical-network script, lexical-network language) whose
# nodes may supply a root for its words. Files not listed have no nodes in the map.
LEXICAL_SOURCES: dict[str, tuple[str, str]] = {
    "arabic": ("arabic", "arabic"),
    "cyrillic": ("cyrillic", "russian"),
    "devanagari": ("devanagari", "sanskrit"),
    "greek": ("greek", "ancient-greek"),
    "hangul": ("hangul", "korean"),
    "hanzi": ("kanji", "classical-chinese"),
    "hebrew": ("hebrew", "hebrew"),
    "hiragana": ("kana", "japanese"),
    "kangxi-radicals": ("kanji", "classical-chinese"),
    "katakana": ("kana", "japanese"),
    "latin": ("latin", "latin"),
    "old-english": ("latin", "old-english"),
}

VOCAB_PER_DAY = 3  # words recalled per packet day, once any have been met
NO_ROOT = "-"


def key(form: str) -> str:
    """The comparison key of a written form: NFC, then full case folding."""
    return unicodedata.normalize("NFC", form).casefold()


@dataclass(frozen=True)
class Root:
    """A root (or derivational base) of a word, as recorded in the lexical map."""

    form: str
    language: str
    gloss: str
    relation: str
    via: str  # the lexical-map node the word matched, e.g. "ru-name"

    def label(self) -> str:
        """Short printable label, e.g. ``*h₁nómn̥ (proto-indo-european) 'name'``."""
        kind = "from" if self.relation == "word_formation" else "root"
        return f"{kind} {self.form} ({self.language}) '{self.gloss}'"


@dataclass(frozen=True)
class Occurrence:
    """One passage line a word occurs in: 1-based line number, source, times in the line."""

    line: int
    source: str
    count: int


@dataclass(frozen=True)
class Word:
    """One distinct word of a script's passages."""

    form: str  # as first written in the passages
    glosses: tuple[str, ...]  # distinct glosses, in order of first occurrence
    roots: tuple[Root, ...]
    occurrences: tuple[Occurrence, ...]

    @property
    def gloss(self) -> str:
        """All glosses of the word, joined with "; "."""
        return "; ".join(self.glosses)

    def lines(self) -> str:
        """The passage lines as printable text, e.g. ``1 Iliad 1.1; 3 Odyssey 1.1 (x2)``."""
        return "; ".join(
            f"{o.line} {o.source}" + (f" (x{o.count})" if o.count > 1 else "")
            for o in self.occurrences
        )


@cache
def _network() -> LexicalNetwork:
    return load_lexical_network()


def roots_for(script_id: str, form: str, network: LexicalNetwork | None = None) -> tuple[Root, ...]:
    """The roots the lexical map records for `form` in the script `script_id`; () if none."""
    source = LEXICAL_SOURCES.get(script_id)
    if source is None:
        return ()
    net = network or _network()
    by_id = net.nodes_by_id()
    k = key(form)
    matches = [n for n in net.nodes if (n.script, n.language) == source and key(n.form) == k]
    out: list[Root] = []
    seen: set[tuple[str, str]] = set()

    def add(node: LexicalNode, relation: str, via: str) -> None:
        if (node.id, relation) not in seen:
            seen.add((node.id, relation))
            out.append(Root(node.form, node.language, node.gloss, relation, via))

    for node in matches:
        if node.kind == "root":
            add(node, "cognate", node.id)
        for e in net.edges:
            if e.relation == "cognate" and node.id in (e.source, e.target):
                other = by_id[e.target if e.source == node.id else e.source]
                if other.kind == "root":
                    add(other, "cognate", node.id)
            elif e.relation == "word_formation" and e.target == node.id:
                add(by_id[e.source], "word_formation", node.id)
    return tuple(out)


def vocabulary(script: dict, network: LexicalNetwork | None = None) -> list[Word]:
    """Every distinct word of the script's glossed passage lines, in order of first use."""
    order: list[str] = []
    forms: dict[str, str] = {}
    glosses: dict[str, list[str]] = {}
    occ: dict[str, dict[int, list]] = {}
    for n, line in enumerate(script.get("copy_lines", []), 1):
        for w in line.get("words") or []:
            k = key(w["w"])
            if k not in forms:
                order.append(k)
                forms[k] = w["w"]
                glosses[k] = []
                occ[k] = {}
            if w["g"] not in glosses[k]:
                glosses[k].append(w["g"])
            slot = occ[k].setdefault(n, [line["source"], 0])
            slot[1] += 1
    return [
        Word(
            forms[k],
            tuple(glosses[k]),
            roots_for(script["id"], forms[k], network),
            tuple(Occurrence(n, src, c) for n, (src, c) in occ[k].items()),
        )
        for k in order
    ]


# --- the weekly packet ------------------------------------------------------------


def met_lines(script: dict, week_index: int, day: int) -> set[int]:
    """0-based passage lines the packet has shown before `day` (0-6) of week `week_index`.

    The packet shows line ``d % len(copy_lines)`` on day ``d`` of every week, so after
    the first week every line it uses has been met; in the first week only the lines
    of the days before `day` have.
    """
    n = len(script.get("copy_lines", []))
    if n == 0:
        return set()
    days = range(7) if week_index > 0 else range(day)
    return {d % n for d in days}


def week_words(script: dict, week_index: int) -> list[list[Word]]:
    """Seven days of up to VOCAB_PER_DAY words from lines already met, one list per day.

    The pool for a day is every word occurring in a line of `met_lines`; the choice
    advances through it day by day and week by week. A day with no line met yet
    (the first day of the first week) gets an empty list.
    """
    words = vocabulary(script)
    days: list[list[Word]] = []
    for d in range(7):
        met = met_lines(script, week_index, d)
        pool = [w for w in words if any(o.line - 1 in met for o in w.occurrences)]
        if not pool:
            days.append([])
            continue
        n = min(VOCAB_PER_DAY, len(pool))
        start = ((week_index * 7 + d) * n) % len(pool)
        days.append([pool[(start + i) % len(pool)] for i in range(n)])
    return days


def prompt(word: Word) -> str:
    """The recall prompt for a word: its meaning and the first line it occurs in."""
    return f"{word.gloss} ({word.occurrences[0].source})"


# --- printable sheets -------------------------------------------------------------


@cache
def _founding_editions() -> dict[str, str]:
    return {
        t.passage.text.strip().casefold(): t.edition
        for t in load_founding_texts().texts
        if t.passage is not None
    }


def edition(line: dict) -> str:
    """A passage line's cited edition: its own `edition`, else that of the founding-texts
    entry with the same passage (as in the workbook); "" when neither records one."""
    return line.get("edition") or _founding_editions().get(line["text"].strip().casefold(), "")


def _sources(script: dict) -> str:
    """The passage lines, editions and standards the sheet draws on."""
    items = []
    for n, line in enumerate(script.get("copy_lines", []), 1):
        ed = edition(line)
        tr = line.get("translit")
        items.append(
            f"<li><b>{n}</b> {escape(line['source'])}: "
            f'<span class="w">{escape(line["text"])}</span>'
            + (f" <i>{escape(tr)}</i>" if tr else "")
            + f" - {escape(line['gloss'])}"
            + (f'<div class="ed">Edition: {escape(ed)}</div>' if ed else "")
            + "</li>"
        )
    standard = script.get("translit_system") or "not recorded in the data file"
    return (
        '<h2 class="supp">Passage lines</h2>'
        f'<ol class="src-lines">{"".join(items)}</ol>'
        '<div class="cite">'
        f"<div>Transliteration standard: {escape(standard)}.</div>"
        f"<div>Words are compared after {escape(NORMALIZATION)}.</div>"
        "<div>Roots: <code>lexical_network.json</code> (hand-script.lexical-network/1), "
        "cognate and word-formation edges only; a dash means the map records none.</div>"
        "</div>"
    )


CSS_EXTRA = (
    "h2.supp{page-break-after:avoid}"
    "table.vocab{width:100%;border-collapse:collapse;font-size:9pt}"
    "table.vocab th{text-align:left;font-size:8pt;color:#666;border-bottom:0.3mm solid #999;"
    "padding:1mm}"
    "table.vocab td{vertical-align:top;border-bottom:0.2mm solid #ddd;padding:1mm}"
    "table.vocab tr{page-break-inside:avoid}"
    "table.vocab td.n{width:7%;color:#888}"
    "table.vocab td.w{width:22%;font-size:15pt;line-height:1.3}"
    "table.vocab td.g{width:27%}"
    "table.vocab td.r{width:22%;font-size:8pt;color:#555}"
    "table.vocab td.l{width:22%;font-size:8pt;color:#666}"
    "ol.src-lines{font-size:8.5pt;line-height:1.4;margin:1mm 0 0 5mm;padding:0}"
    "ol.src-lines li{page-break-inside:avoid;margin-bottom:1mm}"
    "ol.src-lines .ed{font-size:7pt;color:#999}"
    ".cite{font-size:7.5pt;color:#777;margin-top:3mm;line-height:1.4}"
    "table.fold{width:100%;border-collapse:collapse;font-size:9pt;margin-bottom:4mm}"
    "table.fold th{text-align:left;font-size:8pt;color:#666;padding:1mm;"
    "border-bottom:0.3mm solid #999}"
    "table.fold tr{page-break-inside:avoid}"
    "table.fold td{vertical-align:bottom;padding:1mm;border-bottom:0.2mm solid #ddd}"
    "table.fold td.n{width:6%;color:#888}"
    "table.fold td.q{width:30%}"
    "table.fold td.q.w,table.fold td.a.w{font-size:15pt;line-height:1.3}"
    "table.fold td.blank{width:32%;border-bottom:0.35mm solid #47a}"
    "table.fold td.a{width:32%;border-left:0.4mm dashed #999;color:#555}"
    "table.fold th.a{border-left:0.4mm dashed #999}"
)


def _font(script: dict) -> str:
    return f'style="font-family:{escape(script["font"])}"'


def _dir(script: dict) -> str:
    return ' dir="rtl"' if script["direction"] == "rtl" else ""


def word_list_sheet(script: dict) -> str:
    """Printable word list: every distinct word, gloss, root and the lines it occurs in."""
    words = vocabulary(script)
    if not words:
        raise ValueError(f"{script['id']} has no glossed passage line")
    f, d = _font(script), _dir(script)
    rows = "".join(
        f'<tr><td class="n">{i}</td><td class="w"{d} {f}>{escape(w.form)}</td>'
        f'<td class="g">{escape(w.gloss)}</td>'
        f'<td class="r">{escape("; ".join(r.label() for r in w.roots) or NO_ROOT)}</td>'
        f'<td class="l">{escape(w.lines())}</td></tr>'
        for i, w in enumerate(words, 1)
    )
    with_root = sum(1 for w in words if w.roots)
    head = (
        f"<h1>{escape(script['name'])} vocabulary</h1>"
        f'<div class="sub">{len(words)} distinct words from '
        f"{len(script['copy_lines'])} founding-text lines, in order of first use; "
        f"{with_root} with a root in the lexical map. Say each word aloud with its "
        "meaning, then write it twice.</div>"
        '<table class="vocab"><tr><th>#</th><th>word</th><th>gloss</th><th>root</th>'
        f"<th>passage lines</th></tr>{rows}</table>"
    )
    return sheets._page(
        f"{script['name']} vocabulary",
        head + _sources(script),
        script["direction"],
        script["font"],
        CSS_EXTRA,
    )


def self_test_sheet(script: dict) -> str:
    """Fold-over self-test: word to meaning, then meaning to word, answers folded under."""
    words = vocabulary(script)
    if not words:
        raise ValueError(f"{script['id']} has no glossed passage line")
    f, d = _font(script), _dir(script)
    part_a = "".join(
        f'<tr><td class="n">{i}</td><td class="q w"{d} {f}>{escape(w.form)}</td>'
        '<td class="blank"></td>'
        f'<td class="a">{escape(w.gloss)}</td></tr>'
        for i, w in enumerate(words, 1)
    )
    part_b = "".join(
        f'<tr><td class="n">{i}</td><td class="q">{escape(prompt(w))}</td>'
        '<td class="blank"></td>'
        f'<td class="a w"{d} {f}>{escape(w.form)}</td></tr>'
        for i, w in enumerate(words, 1)
    )
    body = (
        f"<h1>{escape(script['name'])} vocabulary self-test</h1>"
        '<div class="sub">Fold the page back along the dashed line so the answer column is '
        "hidden. Write each answer on the blue line, then unfold and mark it. Practise the "
        "misses from the word list and test again tomorrow.</div>"
        '<h2 class="supp">A. Word to meaning</h2>'
        '<table class="fold"><tr><th>#</th><th>word</th><th>meaning</th>'
        f'<th class="a">answer (fold under)</th></tr>{part_a}</table>'
        '<h2 class="supp">B. Meaning to word</h2>'
        '<table class="fold"><tr><th>#</th><th>meaning (first line)</th><th>word</th>'
        f'<th class="a">answer (fold under)</th></tr>{part_b}</table>'
    )
    return sheets._page(
        f"{script['name']} vocabulary self-test",
        body,
        script["direction"],
        script["font"],
        CSS_EXTRA,
    )


def to_dict(script: dict) -> dict:
    """The vocabulary as plain data, for `hand-script vocab --json`."""
    return {
        "script": script["id"],
        "normalization": NORMALIZATION,
        "words": [
            {
                "form": w.form,
                "glosses": list(w.glosses),
                "roots": [
                    {
                        "form": r.form,
                        "language": r.language,
                        "gloss": r.gloss,
                        "relation": r.relation,
                        "via": r.via,
                    }
                    for r in w.roots
                ],
                "lines": [
                    {"line": o.line, "source": o.source, "count": o.count} for o in w.occurrences
                ],
            }
            for w in vocabulary(script)
        ],
    }
