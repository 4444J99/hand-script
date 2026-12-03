"""The static offline site (`hand-script site`): index completeness, links, determinism."""

import contextlib
import io
import os
import re
import tempfile
import unicodedata
import unittest
from datetime import date, timedelta
from html import escape, unescape
from pathlib import Path

from conftest import uncached_site_pages
from hand_script import cli, confusables, daily, hands, paper, scripts, sheets, site, workbook
from hand_script.etymology import load_lexical_network
from hand_script.scripts import load_script_catalog

START = "2026-12-01"
HREF = re.compile(r'href="([^"#]+)"')


class SiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        root = Path(cls._tmp.name)
        cls.out = root / "site"
        cls.log = root / "practice-log.jsonl"
        old = os.environ.get("HAND_SCRIPT_LOG")
        os.environ["HAND_SCRIPT_LOG"] = str(cls.log)
        try:
            with contextlib.redirect_stdout(io.StringIO()) as buf:
                cls.rc = cli.main(["site", "--out", str(cls.out), "--date", START])
        finally:
            if old is None:
                del os.environ["HAND_SCRIPT_LOG"]
            else:
                os.environ["HAND_SCRIPT_LOG"] = old
        cls.stdout = buf.getvalue()
        cls.index = (cls.out / "index.html").read_text(encoding="utf-8")
        cls.linked = HREF.findall(cls.index)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_command_succeeds_and_reports_the_index(self):
        self.assertEqual(self.rc, 0)
        self.assertIn(str(self.out / "index.html"), self.stdout)

    def test_every_data_files_sheets_appear_in_the_index(self):
        for sid in scripts.available():
            data = scripts.load(sid)
            expected = [f"{sid}-{kind}.html" for kind, _ in sheets.sheet_kinds(data)]
            expected += [workbook.filename(sid, paper) for paper in workbook.PAPERS]
            self.assertIn("letters", {k for k, _ in sheets.sheet_kinds(data)})
            for name in expected:
                with self.subTest(script=sid, page=name):
                    self.assertIn(name, self.linked)
                    self.assertTrue((self.out / name).is_file())
            with self.subTest(script=sid, section="by script"):
                self.assertIn(f'id="script-{sid}"', self.index)
                section = self.index.split(f'id="script-{sid}"', 1)[1].split("</section>", 1)[0]
                for name in expected:
                    self.assertIn(f'href="{name}"', section)
                self.assertIn(escape(data["name"]), section)

    def test_one_daily_page_per_data_file(self):
        start = date.fromisoformat(START)
        rot = daily.rotation()
        seen = set()
        for i in range(len(rot)):
            day = start + timedelta(days=i)
            name = f"daily-{day.isoformat()}.html"
            self.assertIn(name, self.linked)
            sid = daily.pick(day, rot)["script"]["id"]
            section = self.index.split(f'id="script-{sid}"', 1)[1].split("</section>", 1)[0]
            self.assertIn(f'href="{name}"', section)
            seen.add(sid)
        self.assertEqual(seen, {s["id"] for s in rot})

    def test_reference_glyph_hand_and_concept_sheets_appear(self):
        expected = [f"glyph-{s.id}.html" for s in load_script_catalog().scripts]
        expected += [f"hand-{h['id']}.html" for h in hands.load_hands()["hands"]]
        expected += [f"concept-{c.id}.html" for c in load_lexical_network().clusters]
        expected += [
            "do-not-confuse.html",
            "atlas.html",
            "opening-passages.html",
            f"plan-{START}.html",
        ]
        for name in expected:
            with self.subTest(page=name):
                self.assertIn(name, self.linked)
                self.assertTrue((self.out / name).is_file())

    def test_every_written_page_is_indexed_under_a_script_and_a_kind(self):
        files = sorted(p.name for p in self.out.iterdir() if p.name != "index.html")
        by_script = self.index.split('id="by-script"', 1)[1].split('id="by-kind"', 1)[0]
        by_kind = self.index.split('id="by-kind"', 1)[1]
        for name in files:
            with self.subTest(page=name):
                self.assertIn(f'href="{name}"', by_script)
                self.assertIn(f'href="{name}"', by_kind)

    def test_every_link_resolves_inside_the_site(self):
        for page in sorted(self.out.iterdir()):
            for href in HREF.findall(page.read_text(encoding="utf-8")):
                if href.startswith(("http://", "https://")):
                    continue
                with self.subTest(page=page.name, href=href):
                    self.assertTrue((self.out / href).is_file())

    def test_pages_load_nothing_from_the_network(self):
        external = re.compile(r'<(?:script|link|img|iframe)\b[^>]*(?:src|href)="(?:https?:)?//')
        for page in sorted(self.out.iterdir()):
            with self.subTest(page=page.name):
                self.assertIsNone(external.search(page.read_text(encoding="utf-8")))

    def test_every_page_has_a_print_button_hidden_in_print(self):
        for page in sorted(self.out.iterdir()):
            if page.name == "index.html":
                continue
            text = page.read_text(encoding="utf-8")
            with self.subTest(page=page.name):
                self.assertEqual(text.count('onclick="window.print()"'), 1)
                self.assertIn('<a href="index.html">Index</a>', text)
                self.assertIn("@media print{.hs-site-bar{display:none!important}}", text)

    def test_page_is_the_command_output_plus_the_bar(self):
        greek = scripts.load("greek")
        page = (self.out / "greek-letters.html").read_text(encoding="utf-8")
        stripped = page.replace(site.BAR_CSS, "", 1).replace(site.BAR, "", 1)
        self.assertEqual(stripped, sheets.letter_sheet(greek))

    def test_index_is_searchable_by_script_name(self):
        self.assertIn('<input id="q" type="search"', self.index)
        self.assertIn("addEventListener('input'", self.index)
        for sid in scripts.available():
            name = escape(scripts.load(sid)["name"].lower())
            section = self.index.split(f'id="script-{sid}"', 1)[1].split("</section>", 1)[0]
            terms = re.findall(r'data-search="([^"]*)"', section)
            with self.subTest(script=sid):
                self.assertTrue(terms)
                for t in terms:
                    self.assertIn(name, t)
                    self.assertIn(sid, t)

    def test_build_is_deterministic(self):
        with tempfile.TemporaryDirectory() as tmp:
            other = Path(tmp)
            with uncached_site_pages():  # a second, independent computation of every page
                site.build_site(other, date.fromisoformat(START))
            ours = sorted(p.name for p in self.out.iterdir())
            self.assertEqual(sorted(p.name for p in other.iterdir()), ours)
            for name in ours:
                with self.subTest(page=name):
                    self.assertEqual((other / name).read_bytes(), (self.out / name).read_bytes())

    def test_practice_log_is_never_touched(self):
        self.assertFalse(self.log.exists())

    # --- the "find a sheet" list and the contents pages --------------------------------

    def catalog(self) -> str:
        return self.index.split('<ul id="catalog">', 1)[1].split("</ul>", 1)[0]

    def test_every_sheet_appears_exactly_once_in_the_find_list(self):
        files = sorted(p.name for p in self.out.iterdir() if p.name != "index.html")
        entries = HREF.findall(self.catalog())
        self.assertEqual(len(entries), len(files))
        self.assertEqual(sorted(entries), files)
        self.assertEqual(self.catalog().count("<li data-file "), len(files))

    def test_every_kind_has_an_exercise_type_and_stages(self):
        kinds = {k for k, _ in site.KINDS}
        self.assertEqual(set(site.KIND_EXERCISE), kinds)
        self.assertEqual(set(site.KIND_STAGES), kinds)
        self.assertLessEqual(set(site.KIND_EXERCISE.values()), set(site.EXERCISE_LABEL))
        for stages in site.KIND_STAGES.values():
            self.assertTrue(stages)
            self.assertLessEqual(set(stages), set(site.STAGE_LABEL))

    def entries(self) -> dict[str, dict[str, str]]:
        """The find list's rows: file name -> the row's filter attributes."""
        out = {}
        for attrs, href in re.findall(r'<li data-file ([^>]*)><a href="([^"]+)"', self.catalog()):
            out[unescape(href)] = {
                k: unescape(v) for k, v in re.findall(r'([\w-]+)="([^"]*)"', attrs)
            }
        return out

    def test_find_list_tags_match_the_pages(self):
        entries = self.entries()
        for page in site.pages(date.fromisoformat(START)):
            t = site.tags(page)
            e = entries[page.filename]
            with self.subTest(page=page.filename):
                self.assertEqual(e["data-scripts"].split(), list(page.groups))
                self.assertEqual(e["data-exercise"], t.exercise)
                self.assertEqual(e["data-stages"].split(), list(t.stages))
                tokens = set(e["data-letters"].split())
                for letter in t.letters:
                    self.assertLessEqual(set(letter.tokens), tokens)

    def test_whole_inventory_sheets_cover_every_letter(self):
        pages = {p.filename: p for p in site.pages(date.fromisoformat(START))}
        for sid in scripts.available():
            data = scripts.load(sid)
            n = len(data["letters"]) + sum(len(s["letters"]) for s in sheets.supplements(data))
            for name in (f"{sid}-letters.html", f"{sid}-key.html", workbook.filename(sid, "a4")):
                with self.subTest(page=name):
                    self.assertEqual(len(site.tags(pages[name]).letters), n)

    def test_other_sheets_cover_the_letters_of_their_script_text(self):
        pages = {p.filename: p for p in site.pages(date.fromisoformat(START))}
        greek = scripts.load("greek")
        copy = site.tags(pages["greek-copy.html"])
        text = " ".join(line["text"] for line in greek["copy_lines"])
        expected = [
            f"{e['upper']} {e['lower']}"
            for e in greek["letters"]
            if e["upper"] in text or e["lower"] in text
        ]
        self.assertEqual([letter.glyph for letter in copy.letters], expected)
        self.assertEqual(site.tags(pages["greek-rubric.html"]).letters, ())
        self.assertEqual(site.tags(pages["atlas.html"]).letters, ())
        day = date.fromisoformat(START)
        picked = daily.pick(day)
        passage = unicodedata.normalize("NFC", picked["passage"]["text"])
        forms = dict(site.inventory(picked["script"]["id"]))  # final ς is a form of Σ σ
        for letter in site.tags(pages[f"daily-{START}.html"]).letters:
            self.assertTrue(any(f in passage for f in forms[letter]), letter.glyph)
<<<<<<< HEAD
        hangul = site.tags(pages["hangul-copy.html"])
        self.assertTrue(any(letter.glyph == "ㄴ" for letter in hangul.letters))
        self.assertTrue(any(letter.glyph == "ㆁ" for letter in hangul.letters))
        reading = site.tags(pages["hangul-reading.html"])
        self.assertTrue(any(letter.glyph == "ㄴ" for letter in reading.letters))
        self.assertFalse(any(letter.glyph == "아" for letter in reading.letters))
||||||| 209f380
=======
        hangul = site.tags(pages["hangul-copy.html"])
        self.assertTrue(any(letter.glyph == "ㄴ" for letter in hangul.letters))
        self.assertTrue(any(letter.glyph == "ㆁ" for letter in hangul.letters))
        components = site.tags(
            site.Page("hangul-test.html", "Hangul test", "copy", ("hangul",), "", "안 ᄆᆡᇰᄀᆞ노니")
        )
        self.assertTrue(any(letter.glyph == "ㄴ" for letter in components.letters))
        self.assertTrue(any(letter.glyph == "ㆁ" for letter in components.letters))
        self.assertFalse(any(letter.glyph == "아" for letter in components.letters))
>>>>>>> origin/main

    def test_letter_search_finds_sheets_by_letter_name_or_transliteration(self):
        entries = self.entries()

        def having(token):
            return {n for n, e in entries.items() if token in e["data-letters"].split()}

        self.assertIn("cyrillic-letters.html", having("ж"))
        self.assertIn("hebrew-letters.html", having("alef"))
        self.assertNotIn("greek-letters.html", having("ж"))
        # A capital typed into the box is folded to the lower case the tokens hold.
        self.assertIn("greek-letters.html", having("Σ".lower()))

    def test_multiword_names_and_noted_transliterations_are_searchable(self):
        def tokens(sid, name):
            entry = next(e for e in site.inventory(sid) if e[0].glyph.split()[0] == name)
            return entry[0].tokens

        thai = next(e for e in scripts.load("thai")["letters"] if e["name"].startswith("ko kai"))
        self.assertIn("ko_kai", tokens("thai", thai["practice"][0]))
        self.assertIn("r", tokens("greek", "Ρ"))
        self.assertIn("y", tokens("greek", "Υ"))
        self.assertEqual(site._word_token("fehu (wealth, cattle)"), "fehu")
        self.assertIn("split(/\\s+/).join('_')", self.index)

    def test_sheet_specific_sources(self):
        pages = {p.filename: p for p in site.pages(date.fromisoformat(START))}
        arabic = scripts.load("arabic")
        chosen, _ = confusables.review(arabic, [], date.fromisoformat(START))
        allowed = {letter.glyph for rs in chosen for letter in rs.cset.letters}
        for letter in site.tags(pages["arabic-confusables-review.html"]).letters:
            self.assertTrue(set(letter.glyph.split()) & allowed, letter.glyph)
        pairs = site.tags(pages["arabic-minimal-pairs.html"]).letters
        words = " ".join(
            wp.word
            for cset in confusables.sets(arabic)
            for wp in confusables.word_pairs(arabic, cset)
        )
        self.assertIn("م", words)
        self.assertIn("م", [letter.glyph for letter in pairs])
        latin_marks = [letter.glyph for letter in site.tags(pages["latin-marks.html"]).letters]
        self.assertIn("R r", latin_marks)
        dnc = site.tags(pages["do-not-confuse.html"])
        self.assertEqual((dnc.exercise, dnc.stages), ("lookalikes", ("review",)))
        self.assertEqual(site.tags(pages["atlas.html"]).exercise, "reference")
        self.assertIn("review", site.tags(pages["greek-copy.html"]).stages)

    def test_filters_are_in_the_index(self):
        for fid in ("f-script", "f-letter", "f-exercise", "f-stage"):
            self.assertIn(f'id="{fid}"', self.index)
        for key, _ in site.STAGES:
            self.assertIn(f'<option value="{key}">', self.index)
        for sid in scripts.available():
            self.assertIn(f'<option value="{sid}">', self.index)

    def test_one_contents_page_per_script_listing_each_sheet_once(self):
        start = date.fromisoformat(START)
        all_pages = site.pages(start)
        contents = [p for p in all_pages if p.kind == "contents"]
        expected = [
            g.key
            for g in site.groups()
            if g.key != site.CROSS
            and any(g.key in p.groups for p in all_pages if p not in contents)
        ]
        self.assertEqual([p.groups[0] for p in contents], expected)
        self.assertLessEqual(set(scripts.available()), set(expected))
        for page in contents:
            g = page.groups[0]
            listed = [p.filename for p in all_pages if g in p.groups and p.kind != "contents"]
            body = page.html.split("<tbody>", 1)[1]
            with self.subTest(script=g):
                self.assertEqual(HREF.findall(body), listed)
                self.assertIn(f'href="{page.filename}"', self.catalog())
                self.assertTrue((self.out / page.filename).is_file())

    def test_contents_page_prints_on_both_papers(self):
        page = next(
            p for p in site.pages(date.fromisoformat(START)) if p.filename == "contents-greek.html"
        )
        self.assertEqual(page.html.count("@page"), 1)
        for paper_id in paper.PAPERS:
            with self.subTest(paper=paper_id):
                self.assertEqual(paper.audit(paper.apply(page.html, paper_id), paper_id), [])


if __name__ == "__main__":
    unittest.main()
