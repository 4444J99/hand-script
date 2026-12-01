"""The static offline site (`hand-script site`): index completeness, links, determinism."""

import contextlib
import io
import os
import re
import tempfile
import unittest
from datetime import date, timedelta
from html import escape
from pathlib import Path

from hand_script import cli, daily, hands, scripts, sheets, site, workbook
from hand_script.etymology import load_lexical_network
from hand_script.scripts import load_script_catalog

START = "2026-12-01"
HREF = re.compile(r'href="([^"#]+)"')
FONT_URL = re.compile(r"url\('([^')]+)'\)")  # the shipped fonts' @font-face sources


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
        files = sorted(p.name for p in self.out.glob("*.html") if p.name != "index.html")
        by_script = self.index.split('id="by-script"', 1)[1].split('id="by-kind"', 1)[0]
        by_kind = self.index.split('id="by-kind"', 1)[1]
        for name in files:
            with self.subTest(page=name):
                self.assertIn(f'href="{name}"', by_script)
                self.assertIn(f'href="{name}"', by_kind)

    def test_every_link_resolves_inside_the_site(self):
        for page in sorted(self.out.glob("*.html")):
            text = page.read_text(encoding="utf-8")
            for href in HREF.findall(text) + FONT_URL.findall(text):
                if href.startswith(("http://", "https://")):
                    continue
                with self.subTest(page=page.name, href=href):
                    self.assertTrue((self.out / href).is_file())

    def test_pages_load_nothing_from_the_network(self):
        external = re.compile(r'<(?:script|link|img|iframe)\b[^>]*(?:src|href)="(?:https?:)?//')
        for page in sorted(self.out.glob("*.html")):
            with self.subTest(page=page.name):
                text = page.read_text(encoding="utf-8")
                self.assertIsNone(external.search(text))
                self.assertFalse(re.search(r"url\(['\"]?(?:https?:)?//", text))

    def test_every_page_has_a_print_button_hidden_in_print(self):
        for page in sorted(self.out.glob("*.html")):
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
            site.build_site(other, date.fromisoformat(START))
            ours = sorted(str(p.relative_to(self.out)) for p in self.out.rglob("*") if p.is_file())
            theirs = sorted(str(p.relative_to(other)) for p in other.rglob("*") if p.is_file())
            self.assertEqual(theirs, ours)
            self.assertIn("fonts/NotoSerif-Regular.ttf", ours)
            self.assertIn("fonts/OFL.txt", ours)
            for name in ours:
                with self.subTest(page=name):
                    self.assertEqual((other / name).read_bytes(), (self.out / name).read_bytes())

    def test_practice_log_is_never_touched(self):
        self.assertFalse(self.log.exists())


if __name__ == "__main__":
    unittest.main()
