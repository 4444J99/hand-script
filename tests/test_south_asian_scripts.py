"""Bengali, Tamil, Thai, Tibetan and the Cherokee syllabary: inventories, forms, copy lines."""

import unicodedata
from datetime import date

from hand_script import atlas, packet, scripts, sheets
from hand_script.lookalikes import load_lookalikes
from hand_script.scripts import check_interference, load_script_catalog
from hand_script.study_resources import load_study_resources

NEW = ("bengali", "tamil", "thai", "tibetan", "cherokee")
# Unicode character-name prefix every letter, form and copy-line letter must carry.
PREFIX = {
    "bengali": "BENGALI",
    "tamil": "TAMIL",
    "thai": "THAI",
    "tibetan": "TIBETAN",
    "cherokee": "CHEROKEE",
}


def _items(sid: str, section: int) -> list[dict]:
    return scripts.load(sid)["forms"]["sections"][section]["items"]


def _script_chars(text: str) -> list[str]:
    return [ch for ch in text if unicodedata.category(ch)[0] in "LM"]


def test_every_new_script_is_complete_cited_and_in_its_unicode_block() -> None:
    for sid in NEW:
        d = scripts.load(sid)
        assert d["id"] == sid and d["direction"] == "ltr"
        letters = d["letters"] + [x for s in sheets.supplements(d) for x in s["letters"]]
        lowers = [x["lower"] for x in letters]
        assert len(lowers) == len(set(lowers)), f"{sid} duplicate letters"
        for x in letters:
            assert x["name"] and x["sound"] and x["practice"], (sid, x)
            assert not x["upper"], f"{sid} is unicameral"
            for ch in _script_chars(x["lower"]):
                assert unicodedata.name(ch).startswith(PREFIX[sid]), (sid, ch)
        for item in sheets.form_items(d):
            for ch in item["form"]:
                assert unicodedata.name(ch).startswith(PREFIX[sid]), (sid, item)
            assert unicodedata.is_normalized("NFC", item["form"]), item
        assert d["notes"]["items"]
        assert len(d["copy_lines"]) >= 2
        for c in d["copy_lines"]:
            assert c["source"] and c["edition"] and c["gloss"] and c["translit"], (sid, c)
            assert "public domain" in c["edition"], (sid, c["source"])
            for ch in _script_chars(c["text"]):
                assert unicodedata.name(ch).startswith(PREFIX[sid]), (sid, ch)
            for w in c["words"]:
                assert w["w"] in c["text"] and w["g"], (sid, w)


def test_bengali_letters_signs_and_conjuncts() -> None:
    d = scripts.load("bengali")
    lowers = "".join(x["lower"] for x in d["letters"])
    assert lowers == "অআইঈউঊঋএঐওঔকখগঘঙচছজঝঞটঠডঢণতথদধনপফবভমযরলশষসহ"
    supp = [x["lower"] for x in d["supplement"]["letters"]]
    # The nukta letters are stored in NFC: base letter + U+09BC, never U+09DC/09DD/09DF.
    assert supp[:3] == ["ড়", "ঢ়", "য়"]
    assert set(supp[3:]) == set("ৎংঃঁ")
    signs = {unicodedata.name(i["form"][1]) for i in _items("bengali", 0) if i["form"][0] == "ক"}
    for v in ("AA", "I", "II", "U", "UU", "VOCALIC R", "E", "AI", "O", "AU"):
        assert f"BENGALI VOWEL SIGN {v}" in signs, v
    assert "BENGALI SIGN VIRAMA" in signs
    for i in _items("bengali", 1):
        a, b = i["form"].split("্")
        assert len(a) == len(b) == 1, i
    phala = {i["form"]: i["name"] for i in _items("bengali", 2)}
    assert phala["র্ক"].startswith("reph") and "ra-phalā" in phala["প্র"]
    texts = [c["text"] for c in d["copy_lines"]]
    assert "আমার মাথা নত করে দাও হে তোমার চরণধুলার তলে" in texts
    assert "1910" in d["copy_lines"][0]["edition"]


def test_tamil_uyir_mey_and_fused_u_forms() -> None:
    d = scripts.load("tamil")
    lowers = [x["lower"] for x in d["letters"]]
    assert "".join(lowers[:12]) == "அஆஇஈஉஊஎஏஐஒஓஔ"
    assert "".join(lowers[12:]) == "கஙசஞடணதநபமயரலவழளறன"
    assert "ஃ" in {x["lower"] for x in d["supplement"]["letters"]}
    consonants = lowers[12:]
    u_forms = [i["form"] for i in _items("tamil", 1)]
    uu_forms = [i["form"] for i in _items("tamil", 2)]
    assert u_forms == [c + "ு" for c in consonants]
    assert uu_forms == [c + "ூ" for c in consonants]
    pulli = [i["form"] for i in _items("tamil", 3)]
    assert all(f.endswith("்") for f in pulli)
    # Two-part vowels are kept as the precomposed NFC sign (U+0BCA ... U+0BCC).
    two_part = {i["form"] for i in _items("tamil", 0)}
    assert {"கொ", "கோ", "கௌ"} <= two_part
    texts = [c["text"] for c in d["copy_lines"]]
    assert "அகர முதல எழுத்தெல்லாம் ஆதி பகவன் முதற்றே உலகு" in texts


def test_thai_44_consonants_classes_vowels_and_tones() -> None:
    d = scripts.load("thai")
    lowers = [x["lower"] for x in d["letters"]]
    # Unicode order, less the vowel letters ฤ and ฦ that Unicode files among them.
    assert lowers == [chr(c) for c in range(0x0E01, 0x0E2F) if chr(c) not in "ฤฦ"]
    classes = {"mid": 0, "high": 0, "low": 0}
    for x in d["letters"]:
        cls = x["sound"].rsplit("(", 1)[1].split()[0]
        classes[cls] += 1
    assert classes == {"mid": 9, "high": 11, "low": 24}
    assert d["letters"][0]["name"] == "ko kai (chicken)"
    vowels = {i["form"] for i in _items("thai", 0)}
    # Preposed vowels are stored before the consonant (Thai visual order).
    assert {"เก", "แก", "โก", "ไก", "ใก", "เกีย", "เกือ"} <= vowels
    tones = {i["form"]: i["sound"] for i in _items("thai", 1)}
    assert tones["ก่า"].endswith("low tone") and tones["ค่า"].endswith("falling tone")
    assert tones["ข้า"].endswith("falling tone") and tones["ค้า"].endswith("high tone")
    texts = [c["text"] for c in d["copy_lines"]]
    assert "เมืองสุโขทัยนี้ดี ในน้ำมีปลา ในนามีข้าว" in texts
    assert "RTGS" in d["copy_lines"][0]["translit_note"]


def test_tibetan_thirty_letters_and_stacks() -> None:
    d = scripts.load("tibetan")
    lowers = [x["lower"] for x in d["letters"]]
    assert len(lowers) == 30
    assert "".join(lowers) == "ཀཁགངཅཆཇཉཏཐདནཔཕབམཙཚཛཝཞཟའཡརལཤསཧཨ"
    for section in (1, 2):
        for i in _items("tibetan", section):
            first, *rest = i["form"]
            assert unicodedata.name(first).startswith("TIBETAN LETTER"), i
            assert rest and all(
                unicodedata.name(ch).startswith("TIBETAN SUBJOINED LETTER") for ch in rest
            ), i
    names = {i["form"]: i["sound"] for i in _items("tibetan", 2)}
    assert names["རྒྱ"] == "rgya (Wylie)"
    refuge = d["copy_lines"][0]
    syllables = refuge["text"].replace("།", "").replace(" ", "་").split("་")
    wylie = refuge["translit"].replace("/", "").split()
    assert len([s for s in syllables if s]) == len(wylie) == 18
    assert refuge["text"].startswith("སངས་རྒྱས་ཆོས་")


def test_cherokee_85_signs_in_unicode_order() -> None:
    d = scripts.load("cherokee")
    assert [x["lower"] for x in d["letters"]] == [chr(c) for c in range(0x13A0, 0x13F5)]
    for x in d["letters"]:
        assert unicodedata.name(x["lower"]) == "CHEROKEE LETTER " + x["name"].upper()
    assert d["supplement"]["letters"][0]["lower"] == "Ᏽ"  # MV, obsolete
    texts = [c["text"] for c in d["copy_lines"]]
    assert "ᏣᎳᎩ ᏧᎴᎯᏌᏅᎯ" in texts
    assert "ᎣᎩᏙᏓ ᎦᎸᎳᏗ ᎮᎯ" in texts  # Matthew 6:9, ogidoda "our father"
    assert sheets.letter_sheet(d).count('class="row"') == 86


def test_new_scripts_in_catalog_resources_lookalikes_and_tracks() -> None:
    cat = load_script_catalog()
    for sid in NEW:
        spec = cat.get_script(sid)
        assert spec.typology == ("syllabary" if sid == "cherokee" else "abugida")
    assert cat.get_script("bengali").ruling == "head-line"
    assert cat.get_script("thai").ruling == "four-line"
    track = cat.get_track("brahmic-branch")
    assert track.scripts[0] == "devanagari" and set(NEW[:4]) <= set(track.scripts)
    report = check_interference(["devanagari", "bengali"])
    assert "brahmic-headline-abugida" in report.group_collisions
    assert {"ব", "ক"} <= {p.b.glyph for p in report.lookalikes}
    assert not check_interference(["tamil"]).warnings
    assert check_interference(["tamil", "thai", "tibetan"]).exceeds_recommended_cap
    looks = load_lookalikes()
    assert looks.coverage_gaps(cat) == ()
    assert looks.pair_status("hebrew", "thai") == "lookalikes"
    assert looks.pair_status("tibetan", "thai") == "clear"
    res = load_study_resources()
    assert res.for_script("thai").paper.author == "Mary R. Haas"


def test_new_scripts_in_sheets_packets_and_atlas() -> None:
    today = date(2026, 12, 1)
    for sid in NEW:
        d = scripts.load(sid)
        kinds = [k for k, _ in sheets.sheet_kinds(d)]
        base = ["letters", "copy"] if sid == "cherokee" else ["letters", "copy", "forms"]
        marks = [] if sid == "cherokee" else ["marks"]
        assert kinds == [*base, *marks, "conventions", "key"]
        html = packet.packet(d, [], today)
        assert html.count("<section") == 8, sid  # seven days and the answer key
        assert d["copy_lines"][0]["gloss"].split()[0] in html
    rows = "".join(atlas.practice_rows(load_script_catalog()))
    for sid in NEW:
        assert f">{sid}<" in rows
    assert 'href="tibetan-forms.html"' in rows
    assert 'href="cherokee-forms.html"' not in rows
