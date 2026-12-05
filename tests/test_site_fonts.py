"""`hand-script site --fonts`: the registered faces bundled with the site, offline.

The faces are stood in for by small fixture files, with a fixture registry (a copy of
`fonts.json` with each face's SHA-256 replaced by its fixture's), so nothing is fetched.
"""

import contextlib
import copy
import hashlib
import io
import os
import re
import tempfile
import unittest
from datetime import date
from pathlib import Path

from conftest import uncached_site_pages
from hand_script import cli, fonts, glyphs, paper, site, site_fonts

START = "2026-12-01"
FONT_FACE = re.compile(r"@font-face\{([^}]*)\}")
FACE_FAMILY = re.compile(r"font-family:'([^']+)'")
FACE_SRC = re.compile(r"url\(([^)]+)\)")


def fixture_fonts(directory: Path) -> dict:
    """Write a small stand-in file for every registered face; return the fixture registry."""
    directory.mkdir(parents=True, exist_ok=True)
    registry = copy.deepcopy(fonts.load())
    for face in registry["faces"]:
        data = f"fixture face standing in for {face['family']}\n".encode()
        (directory / face["file"]).write_bytes(data)
        face["sha256"] = hashlib.sha256(data).hexdigest()
    return registry


def build(out: Path, font_dir: Path, registry: dict) -> list[Path]:
    return site.build_site(
        out, date.fromisoformat(START), bundle_fonts=True, font_dir=font_dir, registry=registry
    )


def page_rules(html: str) -> dict[str, list[str]]:
    """Family -> the `url()` sources of its `@font-face` rules on a page."""
    out: dict[str, list[str]] = {}
    for body in FONT_FACE.findall(html):
        family = FACE_FAMILY.search(body)
        assert family, body
        out.setdefault(family.group(1), []).extend(FACE_SRC.findall(body))
    return out


def quoted_families(html: str, registered: list[str]) -> set[str]:
    """Registered families a page names, read independently of `site_fonts`: every family
    name quoted in the page (as CSS writes it in a style block or, escaped, an attribute),
    outside the `@font-face` rules."""
    text = FONT_FACE.sub("", html).replace("&#x27;", "'").replace("&quot;", '"')
    return {f for f in registered if f"'{f}'" in text or f'"{f}"' in text}


class BundledSiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        root = Path(cls._tmp.name)
        cls.font_dir = root / "faces"
        cls.registry = fixture_fonts(cls.font_dir)
        cls.out = root / "site"
        cls.written = build(cls.out, cls.font_dir, cls.registry)
        cls.pages = sorted(cls.out.glob("*.html"))
        cls.registered = [f["family"] for f in cls.registry["faces"]]

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_every_page_names_only_bundled_faces(self):
        """Every `@font-face` source exists in the site's fonts folder, and every registered
        family a page names has a rule there."""
        self.assertGreater(len(self.pages), 100)
        for page in self.pages:
            html = page.read_text(encoding="utf-8")
            rules = page_rules(html)
            with self.subTest(page=page.name):
                self.assertTrue(rules, "no @font-face rule")
                for family, srcs in rules.items():
                    self.assertIn(family, self.registered)
                    self.assertEqual(len(srcs), 1)
                    self.assertTrue(srcs[0].startswith("fonts/"), srcs[0])
                    self.assertTrue((self.out / srcs[0]).is_file(), srcs[0])
                named = quoted_families(html, self.registered)
                self.assertEqual(named - set(rules), set(), "named without a rule")
                self.assertEqual(set(rules) - named, set(), "a rule for a family not named")

    def test_every_drawn_stack_resolves_to_bundled_files(self):
        """The stacks the glyph check reads (as a browser does) name only bundled faces."""
        for name in ("index.html", "greek-letters.html", "tibetan-copy.html", "atlas.html"):
            html = (self.out / name).read_text(encoding="utf-8")
            rules = page_rules(html)
            with self.subTest(page=name):
                for stack, _text in glyphs.text_runs(html):
                    for family in paper.families(stack):
                        if family in self.registered:
                            self.assertIn(family, rules)

    def test_bundled_files_are_the_faces_and_the_licence(self):
        fonts_dir = self.out / site_fonts.FONTS_SUBDIR
        used = {
            src for p in self.pages for s in page_rules(p.read_text("utf-8")).values() for src in s
        }
        on_disk = {f"fonts/{p.name}" for p in fonts_dir.iterdir()}
        self.assertEqual(on_disk, used | {f"fonts/{site_fonts.LICENSE_FILE}"})
        self.assertEqual(
            on_disk,
            {f"fonts/{face['file']}" for face in self.registry["faces"]}
            | {f"fonts/{site_fonts.LICENSE_FILE}"},
        )
        for face in self.registry["faces"]:
            path = fonts_dir / face["file"]
            self.assertEqual(path.read_bytes(), (self.font_dir / face["file"]).read_bytes())
        # The fonts are listed before the index, which stays last.
        self.assertEqual(self.written[-1].name, "index.html")
        self.assertIn(fonts_dir / site_fonts.LICENSE_FILE, self.written)

    def test_font_bundled_site_archive_manifest_verifies_every_file(self):
        archive = Path(self._tmp.name) / "font-site.zip"
        site.write_zip(archive, self.out, self.written)
        self.assertEqual(
            site.verify_zip(archive),
            sorted(path.relative_to(self.out).as_posix() for path in self.written),
        )

    def test_licence_file_carries_the_ofl_text_for_every_face(self):
        text = (self.out / "fonts" / site_fonts.LICENSE_FILE).read_text(encoding="utf-8")
        self.assertIn("SIL OPEN FONT LICENSE Version 1.1", text)
        self.assertIn("Copyright 2022 The Noto Project Authors", text)
        for face in self.registry["faces"]:
            if (self.out / "fonts" / face["file"]).exists():
                self.assertIn(f"  {face['file']} ({face['family']}", text)
                self.assertIn(f"Licence text from {face['license_url']}", text)
        for url, body in site_fonts.load_licenses().items():
            self.assertTrue(body.startswith(("Copyright", "This Font Software")), url)

    def test_formats_follow_the_file_type(self):
        index = (self.out / "index.html").read_text(encoding="utf-8")
        self.assertIn("url(fonts/NotoSans-Regular.ttf) format('truetype')", index)
        cjk = (self.out / "hiragana-letters.html").read_text(encoding="utf-8")
        self.assertIn("url(fonts/NotoSerifJP-Regular.otf) format('opentype')", cjk)

    def test_two_builds_are_byte_identical(self):
        with tempfile.TemporaryDirectory() as tmp:
            other = Path(tmp) / "site"
            with uncached_site_pages():  # a second, independent computation of every page
                build(other, self.font_dir, self.registry)
            ours = sorted(str(p.relative_to(self.out)) for p in self.out.rglob("*"))
            theirs = sorted(str(p.relative_to(other)) for p in other.rglob("*"))
            self.assertEqual(theirs, ours)
            for name in ours:
                if (self.out / name).is_file():
                    with self.subTest(file=name):
                        self.assertEqual(
                            (other / name).read_bytes(), (self.out / name).read_bytes()
                        )

    def test_without_the_option_a_page_is_the_plain_page(self):
        """Stripping the added rules gives back exactly the page built without `--fonts`."""
        plain_pages = {p.filename: p for p in site.pages(date.fromisoformat(START))}
        greek = (self.out / "greek-letters.html").read_text(encoding="utf-8")
        style = re.search(r"<style>(?:@font-face\{[^}]*\})+</style>", greek)
        self.assertIsNotNone(style)
        stripped = greek.replace(style.group(0), "", 1)
        expected = site.add_bar(paper.apply(plain_pages["greek-letters.html"].html, paper.DEFAULT))
        self.assertEqual(stripped, expected)


class BundleFailureTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.font_dir = self.root / "faces"
        self.registry = fixture_fonts(self.font_dir)

    def tearDown(self):
        self._tmp.cleanup()

    def run_cli(self, *extra: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = cli.main(["site", "--out", str(self.root / "site"), "--date", START, *extra])
        return rc, out.getvalue(), err.getvalue()

    def test_verified_files_accepts_matching_faces(self):
        families = [f["family"] for f in self.registry["faces"]]
        found = site_fonts.verified_files(families, self.font_dir, self.registry)
        self.assertEqual(list(found), families)

    def test_a_missing_face_is_named_with_the_fetch_command(self):
        (self.font_dir / "NotoSansOgham-Regular.ttf").unlink()
        with self.assertRaises(fonts.FontsError) as cm:
            site_fonts.verified_files(
                ["Noto Sans Ogham", "Noto Serif"], self.font_dir, self.registry
            )
        msg = str(cm.exception)
        self.assertIn("missing: NotoSansOgham-Regular.ttf", msg)
        self.assertNotIn("NotoSerif-Regular.ttf", msg)
        self.assertIn("hand-script fonts --fetch", msg)

    def test_a_face_that_differs_from_the_registry_is_refused(self):
        (self.font_dir / "NotoSansRunic-Regular.ttf").write_bytes(b"not the pinned face\n")
        with self.assertRaises(fonts.FontsError) as cm:
            site_fonts.verified_files(["Noto Sans Runic"], self.font_dir, self.registry)
        self.assertIn(
            "SHA-256 differs from fonts.json: NotoSansRunic-Regular.ttf", str(cm.exception)
        )
        self.assertIn("hand-script fonts --fetch", str(cm.exception))

    def test_against_the_real_registry_the_fixtures_are_refused(self):
        """The fixture files are not the pinned faces, so the committed registry rejects them."""
        with self.assertRaises(fonts.FontsError) as cm:
            site_fonts.verified_files(["Noto Serif"], self.font_dir)
        self.assertIn("SHA-256 differs", str(cm.exception))

    def test_command_fails_with_a_clear_message(self):
        rc, _out, err = self.run_cli("--fonts", "--font-dir", str(self.root / "nowhere"))
        self.assertEqual(rc, 1)
        self.assertIn("missing: NotoSerif-Regular.ttf", err)
        self.assertIn("hand-script fonts --fetch", err)
        self.assertFalse((self.root / "site").exists())

    def test_command_reads_hand_script_fonts_by_default(self):
        old = os.environ.get("HAND_SCRIPT_FONTS")
        os.environ["HAND_SCRIPT_FONTS"] = str(self.root / "elsewhere")
        try:
            rc, _out, err = self.run_cli("--fonts")
        finally:
            if old is None:
                del os.environ["HAND_SCRIPT_FONTS"]
            else:
                os.environ["HAND_SCRIPT_FONTS"] = old
        self.assertEqual(rc, 1)
        self.assertIn(str(self.root / "elsewhere"), err)


class FontFaceRuleTests(unittest.TestCase):
    def test_bundle_accepts_its_own_destination_as_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "site"
            source = Path(tmp) / "source"
            registry = fixture_fonts(source)
            families = [registry["faces"][0]["family"]]
            first = site_fonts.bundle(out, families, source, registry)
            second = site_fonts.bundle(out, families, out / "fonts", registry)
            self.assertEqual(first, second)

    def test_families_come_from_style_blocks_attributes_and_shorthand(self):
        html = (
            '<html><head><style>body{font:10pt/1.3 "Noto Sans", serif}'
            "h1{font-family:'Noto Serif Tibetan', serif}</style></head><body>"
            '<p style="font-family:&#x27;Noto Sans Ogham&#x27;">x</p>'
            "<svg><text font-family=\"'Noto Sans Runic', sans-serif\">y</text></svg>"
            "<p>Noto Serif Thai is mentioned in prose only</p></body></html>"
        )
        self.assertEqual(
            site_fonts.named_families(html),
            ["Noto Sans", "Noto Serif Tibetan", "Noto Sans Runic", "Noto Sans Ogham"],
        )

    def test_a_page_naming_no_registered_family_is_unchanged(self):
        html = "<html><head><style>body{font-family:serif}</style></head><body></body></html>"
        self.assertEqual(site_fonts.add_font_faces(html), html)

    def test_rules_go_before_the_head_closes(self):
        html = "<html><head><style>p{font-family:'Noto Serif'}</style></head><body></body></html>"
        out = site_fonts.add_font_faces(html)
        self.assertIn(
            "<style>@font-face{font-family:'Noto Serif';"
            "src:url(fonts/NotoSerif-Regular.ttf) format('truetype');"
            "font-style:normal;font-weight:400;font-display:swap}</style></head>",
            out,
        )

    def test_committed_licence_texts_match_the_registry(self):
        texts = site_fonts.load_licenses()
        self.assertEqual(set(texts), {f["license_url"] for f in fonts.load()["faces"]})
        for body in texts.values():
            self.assertIn("SIL OPEN FONT LICENSE Version 1.1", body)


if __name__ == "__main__":
    unittest.main()
