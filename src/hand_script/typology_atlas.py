"""Typology atlas: how each writing system works, as a printable comparison.

For every writing system in the registry (`scripts.json`) the atlas gives seven
properties: its type, its direction, how vowels are written, case, joining,
numerals and descent. Each property has a one-line worked example taken from the
data. A one-page matrix compares all of them, and each script then gets a page of
its own.

The properties come from the existing registries; this module does not supply any:

* type and direction: `scripts.json` (`typology`, `encoded_unit`, `direction`);
* vowels: `scripts.json` `vowels` (`kind`, `note`);
* case: computed from the script's alphabet data file. A letter with a non-empty
  `upper` makes the script bicameral;
* joining: `joining.json` where it covers the script, otherwise `scripts.json` `joining`;
* numerals: `writing_conventions.json`. Every worked example's value is recomputed
  from its signs (`conventions.number_value`);
* descent: the family tree in `phoenician.json` (after Naveh) where the script is
  in it, otherwise `scripts.json` `descent` with its cited source.

A worked example is always taken from the data files: a letter, a form, a copy-line
word, a joining drill or a numeral example. A script with no alphabet data file
(Tifinagh) gets its examples from its `scripts.json` exemplars, and the atlas says
so wherever a property can only be read from a data file.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from html import escape
from importlib import resources

from . import conventions, family_history, joining, paper, sheets
from . import scripts as alphabet_data
from .atlas import PRACTICE_TO_CATALOG
from .scripts import ScriptCatalog, ScriptSpec, load_script_catalog

PROPERTIES = ("Type", "Direction", "Vowels", "Case", "Joining", "Numerals", "Descent")

VOWEL_KINDS = {
    "letters": "letters",
    "optional-points": "optional points",
    "not-written": "not written",
    "inherent": "inherent + signs",
    "signs": "signs round the consonant",
    "vowel-orders": "seven vowel orders",
    "syllable": "inside the syllable sign",
    "not-separate": "not written apart",
}
JOINING_KINDS = {
    "positional": "joined: positional forms",
    "headline": "joined by the head-line",
    "cursive": "joined in the cursive hand",
    "separate": "written apart",
    "blocks": "syllable blocks",
    "stacks": "syllable stacks",
    "stem-line": "on a stem line",
}
DIRECTIONS = {"ltr": "left to right", "rtl": "right to left"}
NO_FILE = "no alphabet data file"
NO_EXAMPLE = "- (the data holds no example of this)"
TREE_FILE = "phoenician"
# Phrases with which a letter's `formation` note names where the letter came from.
_DESCENT_WORDS = re.compile(
    r"\bFrom (the )?[A-Z]|[Dd]escended from|[Dd]escends, through|Proto-Sinaitic|"
    r"man'yōgana|devised|Hunminjeongeum"
)
_PLAIN_VOWELS = frozenset("aeiou")
_CV = re.compile(r"^[^aeiouv\s/]+[aeiouv]$")


@dataclass(frozen=True)
class Row:
    """One property of one script: short label (for the matrix), full value, example."""

    prop: str
    short: str
    value: str
    example: str


@dataclass(frozen=True)
class Profile:
    """A writing system with its data files, seven property rows and the sources cited."""

    spec: ScriptSpec
    files: tuple[str, ...]
    rows: tuple[Row, ...]
    sources: tuple[str, ...]

    def row(self, prop: str) -> Row:
        """The row for `prop` (one of PROPERTIES)."""
        return next(r for r in self.rows if r.prop == prop)


# --- data lookup ------------------------------------------------------------------


def files_for(catalog_id: str) -> tuple[str, ...]:
    """Alphabet data files of a registry script: the one with its id first, then the rest."""
    files = [
        sid for sid in alphabet_data.available() if PRACTICE_TO_CATALOG.get(sid, sid) == catalog_id
    ]
    files.sort(key=lambda sid: (sid != catalog_id, sid))
    return tuple(files)


def _plain(s: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c)
    ).casefold()


def _translit(letter: dict) -> str:
    return letter.get("translit") or letter.get("reading") or ""


def _tree_path(node: dict, target: str, path: tuple = ()) -> tuple[dict, ...] | None:
    path = (*path, node)
    if node.get("script") == target:
        return path
    for child in node.get("children", []):
        found = _tree_path(child, target, path)
        if found:
            return found
    return None


def tree_route(file_id: str) -> tuple[dict, ...] | None:
    """The nodes from Phoenician down to `file_id` in the family tree, or None."""
    return _tree_path(alphabet_data.load(TREE_FILE)["descent"]["tree"], file_id)


def _first_word(data: dict) -> tuple[str, str, str]:
    """(word, its gloss, the copy line's source) of the first copy line."""
    line = data["copy_lines"][0]
    w = line["words"][0]
    return w["w"], w["g"], line["source"]


def _first_translit_token(data: dict) -> str:
    return data["copy_lines"][0]["translit"].split()[0]


# --- the seven rows -------------------------------------------------------------


def _type_row(spec: ScriptSpec) -> Row:
    ex = spec.exemplars[0]
    return Row(
        "Type",
        spec.typology,
        f"{spec.typology}: the unit written is the {spec.encoded_unit}",
        f"{ex.glyph}  {ex.value} ({ex.name})",
    )


def _direction_row(spec: ScriptSpec, data: dict | None) -> Row:
    way = DIRECTIONS[spec.direction]
    if data is None:
        ex = spec.exemplars[0]
        return Row("Direction", spec.direction, way, f"{ex.glyph} (registry exemplar)")
    word, gloss, source = _first_word(data)
    return Row(
        "Direction",
        spec.direction,
        way,
        f"{word} '{gloss}', the first word of {source}, read {way}",
    )


def _vowel_example(kind: str, spec: ScriptSpec, data: dict | None) -> str:
    if data is None:
        ex = spec.exemplars[0]
        return f"{ex.glyph}  {ex.value} (registry exemplar)"
    for section in (data.get("forms") or {}).get("sections", []):
        if section["title"].startswith("Vowel"):
            item = section["items"][0]
            return f"{item['form']} = {item['name']}: {item['sound']}"
    letters = data["letters"]
    if kind == "letters":
        for letter in letters:
            if _plain(_translit(letter)) in _PLAIN_VOWELS:
                glyph = " ".join(g for g in (letter["upper"], letter["lower"]) if g)
                return f"{glyph} = {_translit(letter)} ({letter['name']}), a letter of its own"
    if kind == "vowel-orders":
        letter = next(lt for lt in letters if lt.get("labels"))
        return f"{' '.join(letter['practice'])} = {' '.join(letter['labels'])}"
    if kind == "syllable":
        for letter in letters:
            if _CV.match(_translit(letter)):
                return f"{letter['lower']} = {_translit(letter)}, one sign for the syllable"
    if kind == "not-separate":
        letter = letters[0]
        return f"{letter['lower']} = {_translit(letter)}, one character for the syllable"
    # abjads with no vowel forms: a copy-line word against its transliteration
    word, gloss, source = _first_word(data)
    return (
        f"{word} = {_first_translit_token(data)} '{gloss}' ({source}): the vowels are read, "
        "not written"
    )


def _vowels_row(spec: ScriptSpec, data: dict | None, raw: dict) -> Row:
    v = raw["vowels"]
    return Row("Vowels", VOWEL_KINDS[v["kind"]], v["note"], _vowel_example(v["kind"], spec, data))


def _case_row(data: dict | None) -> Row:
    if data is None:
        return Row("Case", "-", f"not recorded: {NO_FILE}", "-")
    pair = next((lt for lt in data["letters"] if lt["upper"]), None)
    if pair is not None:
        return Row(
            "Case",
            "two cases",
            "bicameral: capital and small letters",
            f"{pair['upper']} {pair['lower']} ({pair['name']})",
        )
    first = data["letters"][0]
    value = "unicameral in the letter table: one form of each letter"
    note = next(
        (
            item
            for item in (data.get("notes") or {}).get("items", [])
            if re.search(r"capital|unicameral", item, re.IGNORECASE)
        ),
        None,
    )
    if note:
        value += f". {note}"
    return Row(
        "Case",
        "one case",
        value,
        f"{first['lower']} ({first['name']}): the one form drilled",
    )


def _joining_row(spec: ScriptSpec, file_id: str | None, data: dict | None, raw: dict) -> Row:
    entry = joining.for_script(file_id) if file_id else None
    if entry is not None:
        drill = entry["drills"][0]
        notes = joining.drill_notes(drill["word"], entry)
        how = f": {notes[0]}" if notes else ""
        return Row(
            "Joining",
            JOINING_KINDS[entry["model"]],
            f"{entry['notes'][0]} ({entry['hand']})",
            f"{drill['word']} ({drill['source']}){how}",
        )
    j = raw["joining"]
    if data is None:
        example = f"{spec.exemplars[0].glyph} (registry exemplar)"
    elif data.get("blocks"):
        b = data["blocks"][0]
        example = f"{b['block']} = {' + '.join(b['jamo'])} ({b['layout']})"
    else:
        word, gloss, source = _first_word(data)
        example = f"{word} '{gloss}' ({source})"
    return Row(
        "Joining",
        JOINING_KINDS[j["kind"]],
        j["note"],
        example,
    )


def _numerals_row(file_id: str | None) -> tuple[Row, list[str]]:
    entry = conventions.for_script(file_id) if file_id else None
    if entry is None:
        return Row("Numerals", "-", "not recorded in writing_conventions.json", "-"), []
    systems = entry["numerals"]
    if not systems:
        return (
            Row("Numerals", "none", entry.get("numerals_note", "no numeral signs"), "-"),
            list(entry["sources"]),
        )
    ns = systems[0]
    ex = ns["examples"][0]
    value = conventions.number_value(ns, ex["written"])
    if value != ex["value"]:
        raise ValueError(f"{file_id}: {ex['written']} computes to {value}, not {ex['value']}")
    return (
        Row(
            "Numerals",
            ns["system"],
            "; ".join(f"{n['system']} ({n['kind']})" for n in systems),
            f"{ex['written']} = {value} ({ex['how']})",
        ),
        list(entry["sources"]),
    )


def _k_letter(file_id: str) -> str | None:
    """The file's first main-table letter for the sound k (with or without a vowel)."""
    for letter in alphabet_data.load(file_id)["letters"]:
        if _plain(_translit(letter)) in ("k", "ka"):
            return f"{letter['lower']} {_translit(letter)}"
    return None


def _named_scripts(text: str) -> list[str]:
    """Registry script names (their first word, e.g. "Latin") that `text` mentions."""
    names = {spec.name.split()[0] for spec in load_script_catalog().scripts}
    return sorted(n for n in names if re.search(rf"\b{re.escape(n)}\b", text))


def _evidence_naming(data: dict, names: list[str]) -> str | None:
    """The first note, or copy line with its source, of `data` that mentions one of `names`."""
    if not names:
        return None
    pattern = re.compile(r"\b(" + "|".join(map(re.escape, names)) + r")\b")
    for item in (data.get("notes") or {}).get("items", []):
        if pattern.search(item):
            return item.rstrip(".")
    for line in data.get("copy_lines", []):
        if pattern.search(line["source"]):
            return f"{line['text']} ({line['source']})"
    return None


def _descent_example(
    spec: ScriptSpec,
    file_id: str | None,
    data: dict | None,
    raw: dict[str, dict],
    note: str = "",
) -> str:
    """A worked example of the script's descent, from the data; "-" when there is none.

    In order: the Phoenician letter table's descent column for the file; a letter
    whose formation note names its source; a note or copy line of the file naming a
    script that the descent `note` names (Cherokee's Latin look-alikes, Ogham's
    bilingual stones); the k letters of the registry scripts whose recorded route
    starts from the same ancestor (the Brahmi family).
    """
    if file_id is not None:
        phoen = alphabet_data.load(TREE_FILE)
        for letter in phoen["letters"]:
            forms = (letter.get("descent") or {}).get(file_id)
            if forms:
                return f"{letter['lower']} {letter['name']} → {' '.join(forms)}"
    if data is not None:
        for letter in data["letters"]:
            formation = letter.get("formation") or ""
            for sentence in re.split(r"(?<=[.;])\s+", formation):
                if _DESCENT_WORDS.search(sentence):
                    return f"{letter['lower']}: {sentence.rstrip('.;')}"
        found = _evidence_naming(
            data, [n for n in _named_scripts(note) if n != spec.name.split()[0]]
        )
        if found:
            return found
    route = (raw[spec.id].get("descent") or {}).get("route")
    if route:
        kin = [
            sid
            for sid, e in raw.items()
            if (e.get("descent") or {}).get("route", [None])[0] == route[0]
        ]
        if len(kin) > 1:
            shown = []
            for sid in kin:
                files = files_for(sid)
                k = _k_letter(files[0]) if files else None
                if k:
                    shown.append(k)
            if len(shown) > 1:
                return f"{' · '.join(shown)}: the k letter in the scripts from {route[0]}"
    return "-"


def _descent_row(
    spec: ScriptSpec, file_id: str | None, data: dict | None, raw: dict[str, dict]
) -> tuple[Row, str]:
    path = tree_route(file_id) if file_id else None
    note = path[-1]["note"] if path else raw[spec.id]["descent"]["note"]
    example = _descent_example(spec, file_id, data, raw, note)
    if path is not None:
        names = [n["name"] for n in path]
        node = path[-1]
        short = f"from {names[-2]}" if len(names) > 1 else "root of the tree"
        value = f"{' → '.join(names)} ({node['date']}). {node['note']}"
        return Row("Descent", short, value, example), alphabet_data.load(TREE_FILE)["descent"][
            "edition"
        ]
    d = raw[spec.id]["descent"]
    route = d["route"]
    short = route[-2] if route[-2].startswith("Devised") else f"from {route[-2]}"
    return Row("Descent", short, f"{' → '.join(route)}. {d['note']}", example), d["source"]


# --- profiles ---------------------------------------------------------------------


def _raw_entries() -> dict[str, dict]:
    """The `scripts.json` entries as plain dicts, by id (the typology fields included)."""
    raw = json.loads(
        resources.files("hand_script.data").joinpath("scripts.json").read_text(encoding="utf-8")
    )
    return {e["id"]: e for e in raw["scripts"]}


def validate(catalog: ScriptCatalog | None = None) -> list[str]:
    """Problems with the typology fields of `scripts.json`; empty when every script is covered.

    Every script needs `vowels` with a known kind; `joining` unless `joining.json`
    covers its data file; `descent` exactly when it is not in the family tree.
    """
    cat = catalog or load_script_catalog()
    raw = _raw_entries()
    problems = []
    for spec in cat.scripts:
        entry = raw[spec.id]
        files = files_for(spec.id)
        main = files[0] if files else None
        v = entry.get("vowels")
        if not v or v.get("kind") not in VOWEL_KINDS or not v.get("note"):
            problems.append(f"{spec.id}: vowels needs a kind from {sorted(VOWEL_KINDS)} and a note")
        joined = main is not None and joining.for_script(main) is not None
        j = entry.get("joining")
        if joined and j:
            problems.append(f"{spec.id}: joining is given by joining.json; drop it here")
        if not joined and (not j or j.get("kind") not in JOINING_KINDS or not j.get("note")):
            problems.append(f"{spec.id}: joining needs a kind and a note")
        in_tree = main is not None and tree_route(main) is not None
        d = entry.get("descent")
        if in_tree and d:
            problems.append(f"{spec.id}: descent is given by the family tree; drop it here")
        if not in_tree and (
            not d or len(d.get("route", [])) < 2 or not d.get("note") or not d.get("source")
        ):
            problems.append(f"{spec.id}: descent needs a route of 2+ steps, a note and a source")
    return problems


def profiles(catalog: ScriptCatalog | None = None) -> list[Profile]:
    """One profile per registry script, in registry order.

    Raises:
        ValueError: If `validate` reports a problem.
    """
    cat = catalog or load_script_catalog()
    problems = validate(cat)
    if problems:
        raise ValueError("; ".join(problems))
    raw = _raw_entries()
    out = []
    for spec in cat.scripts:
        entry = raw[spec.id]
        files = files_for(spec.id)
        main = files[0] if files else None
        data = alphabet_data.load(main) if main else None
        numerals, num_sources = _numerals_row(main)
        descent, descent_source = _descent_row(spec, main, data, raw)
        rows = (
            _type_row(spec),
            _direction_row(spec, data),
            _vowels_row(spec, data, entry),
            _case_row(data),
            _joining_row(spec, main, data, entry),
            numerals,
            descent,
        )
        sources = [f"Typology: {cat.typology_authority}"]
        for fid in files:
            sources.append(f"Transliteration ({fid}): {alphabet_data.load(fid)['translit_system']}")
        j = joining.for_script(main) if main else None
        if j is not None:
            sources += [f"Joining: {s}" for s in j["sources"]]
        sources += [f"Numerals: {s}" for s in num_sources]
        sources.append(f"Descent: {descent_source}")
        sources.append("Unicode blocks: " + ", ".join(spec.unicode_blocks))
        out.append(Profile(spec, files, rows, tuple(dict.fromkeys(sources))))
    return out


# --- rendering -------------------------------------------------------------------

CSS_EXTRA = (
    ".page{page-break-before:always}"
    "table.mx{width:100%;border-collapse:collapse;font-size:7pt;line-height:1.25}"
    "table.mx th,table.mx td{border:0.2mm solid #ccc;padding:0.8mm 1mm;vertical-align:top;"
    "text-align:left}"
    "table.mx th{background:#f1efe9;font-size:7pt}"
    "table.mx tr{page-break-inside:avoid}"
    "table.mx td.s{font-weight:bold;white-space:nowrap}"
    "table.pr{width:100%;border-collapse:collapse;font-size:9pt;line-height:1.35;margin-top:2mm}"
    "table.pr th,table.pr td{border-bottom:0.2mm solid #ddd;padding:1.5mm 1mm;"
    "vertical-align:top;text-align:left}"
    "table.pr tr{page-break-inside:avoid}"
    "table.pr td.p{width:18%;font-weight:bold}"
    "table.pr td.v{width:44%}"
    "table.pr td.x{width:38%}"
    "table.pr td.x .e{font-size:11pt}"
    ".none{color:#888;font-style:italic}"
    ".files{font-size:9pt;color:#555;margin-bottom:1mm}"
    "ol.cite{font-size:7.5pt;color:#666;line-height:1.35;margin:3mm 0 0 4mm;padding:0}"
    "ol.cite li{page-break-inside:avoid}"
)


_RTL_RUN = re.compile(
    r"[\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufefc\U00010900-\U0001091f\u0700-\u074f]"
    r"(?:[\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufefc\U00010900-\U0001091f\u0700-\u074f\u0300-\u036f ]*"
    r"[\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufefc\U00010900-\U0001091f\u0700-\u074f])?"
)


def isolate_rtl(text: str) -> str:
    """Escape `text` and wrap each right-to-left run in ``<bdi dir="rtl">`` so an English
    sentence that quotes Arabic, Hebrew, Syriac or Phoenician keeps its own order."""
    out, last = [], 0
    for m in _RTL_RUN.finditer(text):
        out.append(escape(text[last : m.start()]))
        out.append(f'<bdi dir="rtl">{escape(m.group(0))}</bdi>')
        last = m.end()
    out.append(escape(text[last:]))
    return "".join(out)


def _example_html(row: Row) -> str:
    if row.example == "-":
        return f'<span class="none">{NO_EXAMPLE}</span>'
    return f'<span class="e">{isolate_rtl(row.example)}</span>'


def matrix_html(profs: list[Profile]) -> str:
    """The one-page comparison: one row per script, one column per property."""
    head = "".join(f"<th>{p}</th>" for p in PROPERTIES)
    rows = "".join(
        f'<tr><td class="s">{escape(p.spec.name)}</td>'
        + "".join(f"<td>{escape(p.row(prop).short)}</td>" for prop in PROPERTIES)
        + "</tr>"
        for p in profs
    )
    return (
        "<h1>Typology atlas: how each writing system works</h1>"
        f'<div class="sub">{len(profs)} writing systems of the registry (scripts.json). '
        "Type after Daniels &amp; Bright; vowels, joining and descent as recorded in the data; "
        "case from the letter tables; numerals from writing_conventions.json. Each script "
        "has its own page after this one, with the full value and a worked example of every "
        "property.</div>"
        f'<table class="mx"><tr><th>Script</th>{head}</tr>{rows}</table>'
    )


def _history_link(catalog_id: str) -> str:
    """The link to the script's family history page (`family_history`)."""
    fam = family_history.family_of(catalog_id)
    if fam is None:
        return ""
    return (
        f'<div class="files">Where it came from: <a href="{family_history.page_name(fam)}">'
        f"{escape(fam.name)}</a>, a sourced one-page history of the family.</div>"
    )


def script_page_html(p: Profile) -> str:
    """One script's page: every property with its value and a worked example, then sources."""
    files = ", ".join(p.files) if p.files else f"none ({NO_FILE}; examples from the registry)"
    rows = "".join(
        f'<tr><td class="p">{escape(r.prop)}</td><td class="v">{isolate_rtl(r.value)}</td>'
        f'<td class="x">{_example_html(r)}</td></tr>'
        for r in p.rows
    )
    cites = "".join(f"<li>{escape(s)}</li>" for s in p.sources)
    return (
        f'<section class="page"><h2>{escape(p.spec.name)}</h2>'
        f'<div class="files">Alphabet data files: {escape(files)}. '
        f"{isolate_rtl(p.spec.inventory_summary)}.</div>"
        f"{_history_link(p.spec.id)}"
        '<table class="pr"><tr><th>Property</th><th>How it works</th>'
        f"<th>Worked example</th></tr>{rows}</table>"
        f'<ol class="cite">{cites}</ol></section>'
    )


def render(catalog: ScriptCatalog | None = None) -> str:
    """The whole atlas: the matrix page, then one page per script."""
    profs = profiles(catalog)
    fonts = paper.FALLBACK_FONTS
    body = matrix_html(profs) + "".join(script_page_html(p) for p in profs)
    css = CSS_EXTRA + f"table.pr td.x,table.mx td{{font-family:{fonts},serif}}"
    return sheets._page("Typology atlas", body, "ltr", f"{fonts},serif", css)
