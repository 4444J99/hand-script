"""Rebuild the fonts the sheets ship with (`src/hand_script/data/fonts/`).

Maintainer tool, not part of the package: it needs `fontTools`
(`pip install fonttools`), which the package itself never imports.

    python tools/build_fonts.py                 # download, verify, subset, write
    python tools/build_fonts.py --cache DIR     # keep the downloads in DIR
    python tools/build_fonts.py --accept-new-sources   # upstream changed: take it

Every font is a Noto face under the SIL Open Font License 1.1. Each upstream file
is checked against the SHA-256 recorded in `fonts.json`, so a rebuild from the same
sources writes the same bytes. The script faces are shipped whole. The three CJK
faces are subset (a Modified Version under OFL 1.1 section 3; Noto CJK declares no
Reserved Font Name) to: every CJK character in the data files and on the pages the
commands make, plus the whole Kangxi radical, CJK radical supplement, CJK symbol
and punctuation, kana, half/full-width and Hangul jamo blocks. When a new kanji,
hanzi or Hangul syllable reaches a sheet, the glyph check fails and names this tool;
run it to add the character to the subsets.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
import time
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hand_script import fonts, site  # noqa: E402

NOTO = "https://raw.githubusercontent.com/notofonts/notofonts.github.io/main/fonts"
CJK = "https://raw.githubusercontent.com/notofonts/noto-cjk/main/Serif/SubsetOTF"

# (CSS family, shipped file, upstream URL, licence file, scripts it is the face for)
SOURCES: tuple[tuple[str, str, str, str, tuple[str, ...]], ...] = (
    (
        "Noto Serif",
        "NotoSerif-Regular.ttf",
        f"{NOTO}/NotoSerif/hinted/ttf/NotoSerif-Regular.ttf",
        "OFL.txt",
        ("latin", "greek", "cyrillic"),
    ),
    (
        "Noto Naskh Arabic",
        "NotoNaskhArabic-Regular.ttf",
        f"{NOTO}/NotoNaskhArabic/hinted/ttf/NotoNaskhArabic-Regular.ttf",
        "OFL.txt",
        ("arabic",),
    ),
    (
        "Noto Serif Hebrew",
        "NotoSerifHebrew-Regular.ttf",
        f"{NOTO}/NotoSerifHebrew/hinted/ttf/NotoSerifHebrew-Regular.ttf",
        "OFL.txt",
        ("hebrew",),
    ),
    (
        "Noto Sans Syriac",
        "NotoSansSyriac-Regular.ttf",
        f"{NOTO}/NotoSansSyriac/hinted/ttf/NotoSansSyriac-Regular.ttf",
        "OFL.txt",
        ("syriac",),
    ),
    (
        "Noto Serif Devanagari",
        "NotoSerifDevanagari-Regular.ttf",
        f"{NOTO}/NotoSerifDevanagari/hinted/ttf/NotoSerifDevanagari-Regular.ttf",
        "OFL.txt",
        ("devanagari",),
    ),
    (
        "Noto Serif Bengali",
        "NotoSerifBengali-Regular.ttf",
        f"{NOTO}/NotoSerifBengali/hinted/ttf/NotoSerifBengali-Regular.ttf",
        "OFL.txt",
        ("bengali",),
    ),
    (
        "Noto Serif Tamil",
        "NotoSerifTamil-Regular.ttf",
        f"{NOTO}/NotoSerifTamil/hinted/ttf/NotoSerifTamil-Regular.ttf",
        "OFL.txt",
        ("tamil",),
    ),
    (
        "Noto Serif Thai",
        "NotoSerifThai-Regular.ttf",
        f"{NOTO}/NotoSerifThai/hinted/ttf/NotoSerifThai-Regular.ttf",
        "OFL.txt",
        ("thai",),
    ),
    (
        "Noto Serif Tibetan",
        "NotoSerifTibetan-Regular.ttf",
        f"{NOTO}/NotoSerifTibetan/hinted/ttf/NotoSerifTibetan-Regular.ttf",
        "OFL.txt",
        ("tibetan",),
    ),
    (
        "Noto Serif Ethiopic",
        "NotoSerifEthiopic-Regular.ttf",
        f"{NOTO}/NotoSerifEthiopic/hinted/ttf/NotoSerifEthiopic-Regular.ttf",
        "OFL.txt",
        ("ethiopic",),
    ),
    (
        "Noto Serif Georgian",
        "NotoSerifGeorgian-Regular.ttf",
        f"{NOTO}/NotoSerifGeorgian/hinted/ttf/NotoSerifGeorgian-Regular.ttf",
        "OFL.txt",
        ("georgian",),
    ),
    (
        "Noto Serif Armenian",
        "NotoSerifArmenian-Regular.ttf",
        f"{NOTO}/NotoSerifArmenian/hinted/ttf/NotoSerifArmenian-Regular.ttf",
        "OFL.txt",
        ("armenian",),
    ),
    (
        "Noto Sans Cherokee",
        "NotoSansCherokee-Regular.ttf",
        f"{NOTO}/NotoSansCherokee/hinted/ttf/NotoSansCherokee-Regular.ttf",
        "OFL.txt",
        ("cherokee",),
    ),
    (
        "Noto Sans Phoenician",
        "NotoSansPhoenician-Regular.ttf",
        f"{NOTO}/NotoSansPhoenician/hinted/ttf/NotoSansPhoenician-Regular.ttf",
        "OFL.txt",
        ("phoenician",),
    ),
    (
        "Noto Sans Runic",
        "NotoSansRunic-Regular.ttf",
        f"{NOTO}/NotoSansRunic/hinted/ttf/NotoSansRunic-Regular.ttf",
        "OFL.txt",
        ("runic",),
    ),
    (
        "Noto Sans Ogham",
        "NotoSansOgham-Regular.ttf",
        f"{NOTO}/NotoSansOgham/hinted/ttf/NotoSansOgham-Regular.ttf",
        "OFL.txt",
        ("ogham",),
    ),
    (
        "Noto Sans Coptic",
        "NotoSansCoptic-Regular.ttf",
        f"{NOTO}/NotoSansCoptic/hinted/ttf/NotoSansCoptic-Regular.ttf",
        "OFL.txt",
        ("coptic",),
    ),
    (
        "Noto Sans Tifinagh",
        "NotoSansTifinagh-Regular.ttf",
        f"{NOTO}/NotoSansTifinagh/hinted/ttf/NotoSansTifinagh-Regular.ttf",
        "OFL.txt",
        ("tifinagh",),
    ),
    (
        "Noto Serif CJK JP",
        "NotoSerifCJKjp-Subset.otf",
        f"{CJK}/JP/NotoSerifJP-Regular.otf",
        "OFL-CJK.txt",
        ("han", "kana"),
    ),
    (
        "Noto Serif CJK SC",
        "NotoSerifCJKsc-Subset.otf",
        f"{CJK}/SC/NotoSerifSC-Regular.otf",
        "OFL-CJK.txt",
        ("han",),
    ),
    (
        "Noto Serif CJK KR",
        "NotoSerifCJKkr-Subset.otf",
        f"{CJK}/KR/NotoSerifKR-Regular.otf",
        "OFL-CJK.txt",
        ("hangul", "han"),
    ),
    (
        "Noto Sans Math",
        "NotoSansMath-Regular.ttf",
        f"{NOTO}/NotoSansMath/hinted/ttf/NotoSansMath-Regular.ttf",
        "OFL.txt",
        ("symbols",),
    ),
    (
        "Noto Sans Symbols 2",
        "NotoSansSymbols2-Regular.ttf",
        f"{NOTO}/NotoSansSymbols2/hinted/ttf/NotoSansSymbols2-Regular.ttf",
        "OFL.txt",
        ("symbols",),
    ),
)
LICENCES = {
    "OFL.txt": f"{NOTO}/LICENSE",
    "OFL-CJK.txt": "https://raw.githubusercontent.com/notofonts/noto-cjk/main/Serif/LICENSE",
}
# Whole blocks kept in every CJK subset (first, last code point).
CJK_BLOCKS = (
    (0x1100, 0x11FF),  # Hangul Jamo
    (0x2E80, 0x2EFF),  # CJK Radicals Supplement
    (0x2F00, 0x2FDF),  # Kangxi Radicals
    (0x3000, 0x303F),  # CJK Symbols and Punctuation
    (0x3040, 0x309F),  # Hiragana
    (0x30A0, 0x30FF),  # Katakana
    (0x3130, 0x318F),  # Hangul Compatibility Jamo
    (0xFF00, 0xFFEF),  # Halfwidth and Fullwidth Forms
    (0x2010, 0x2027),  # dashes, quotation marks and ellipsis set in CJK text
)
HANGUL = ((0x1100, 0x11FF), (0x3130, 0x318F), (0xA960, 0xA97F), (0xAC00, 0xD7FF))
PAGES_DATE = date(2026, 12, 1)


def is_cjk(cp: int) -> bool:
    return (
        0x1100 <= cp <= 0x11FF
        or 0x2E80 <= cp <= 0x9FFF
        or 0xAC00 <= cp <= 0xD7AF
        or 0xF900 <= cp <= 0xFAFF
        or 0xFE30 <= cp <= 0xFE4F
        or 0xFF00 <= cp <= 0xFFEF
        or cp >= 0x20000
    )


def _strings(value: object):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from _strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v)


def cjk_repertoire() -> list[int]:
    """Every code point the CJK subsets keep, sorted."""
    cps = {cp for lo, hi in CJK_BLOCKS for cp in range(lo, hi + 1)}
    data = ROOT / "src" / "hand_script" / "data"
    for path in sorted(data.glob("*.json")):
        for s in _strings(json.loads(path.read_text(encoding="utf-8"))):
            cps |= {ord(c) for c in s if is_cjk(ord(c))}
    for page in site.pages(PAGES_DATE):
        cps |= {ord(c) for c in page.html if is_cjk(ord(c))}
    return sorted(cps)


def fetch(url: str, cache: Path) -> bytes:
    path = cache / hashlib.sha256(url.encode()).hexdigest()[:16]
    for attempt in range(5):
        if path.exists():
            break
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                path.write_bytes(r.read())
        except OSError:  # rate limits and dropped connections: back off and retry
            if attempt == 4:
                raise
            time.sleep(10 * 2**attempt)
    return path.read_bytes()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cache", type=Path, help="directory for the upstream downloads")
    ap.add_argument(
        "--accept-new-sources",
        action="store_true",
        help="record upstream files whose SHA-256 differs from fonts.json",
    )
    args = ap.parse_args(argv)

    from fontTools import subset
    from fontTools.ttLib import TTFont

    cache = args.cache or Path(tempfile.mkdtemp(prefix="hand-script-fonts-"))
    cache.mkdir(parents=True, exist_ok=True)
    out = fonts.FONT_DIR
    out.mkdir(parents=True, exist_ok=True)
    old = {}
    if fonts.MANIFEST.exists():
        old = {f["family"]: f for f in json.loads(fonts.MANIFEST.read_text())["fonts"]}

    for name, url in LICENCES.items():
        (out / name).write_bytes(fetch(url, cache))

    repertoire = cjk_repertoire()
    entries = []
    for family, filename, url, licence_file, serves in SOURCES:
        raw = fetch(url, cache)
        source_sha = hashlib.sha256(raw).hexdigest()
        recorded = old.get(family, {}).get("source_sha256")
        if recorded and recorded != source_sha and not args.accept_new_sources:
            print(
                f"{family}: upstream changed ({recorded} -> {source_sha}); "
                "rerun with --accept-new-sources to take it",
                file=sys.stderr,
            )
            return 1
        src = cache / f"src-{filename}"
        src.write_bytes(raw)
        target = out / filename
        subset_note = None
        if filename.endswith("-Subset.otf"):
            opts = subset.Options()
            opts.layout_features = ["*"]
            opts.name_IDs = ["*"]
            opts.name_languages = ["*"]
            opts.hinting = False
            opts.notdef_outline = True
            font = subset.load_font(str(src), opts)
            sub = subset.Subsetter(opts)
            keep = repertoire
            if "kr" not in filename:  # Hangul only in the Korean face: it draws Hangul
                keep = [cp for cp in repertoire if not any(lo <= cp <= hi for lo, hi in HANGUL)]
            sub.populate(unicodes=keep)
            sub.subset(font)
            subset.save_font(font, str(target), opts)
            subset_note = (
                "CJK characters in the data files and on the generated pages, plus the "
                "whole Kangxi radical, CJK radical supplement, CJK symbol and punctuation, "
                "kana, half/full-width and Hangul jamo blocks and the quotation marks, "
                "dashes and ellipsis"
                + ("" if "kr" in filename else "; no Hangul (the Korean face draws it)")
            )
        else:
            target.write_bytes(raw)
        font = TTFont(str(target))
        names = font["name"]
        version = (names.getDebugName(5) or "").split(";")[0].strip()
        entries.append(
            {
                "family": family,
                "file": filename,
                "serves": list(serves),
                "version": version,
                "copyright": names.getDebugName(0),
                "licence": "OFL-1.1",
                "licence_file": licence_file,
                "source": url,
                "source_sha256": source_sha,
                "subset": subset_note,
                "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                "codepoints": len(
                    [cp for cp, g in font.getBestCmap().items() if g and g != ".notdef"]
                ),
                "local": [names.getDebugName(4), names.getDebugName(6)],
            }
        )
        print(f"{filename}: {target.stat().st_size} bytes")
    manifest = {
        "schema": "hand-script.fonts/1",
        "note": (
            "Fonts shipped with the sheets. Rebuild with tools/build_fonts.py; "
            "every licence is the SIL Open Font License 1.1 in the named licence file."
        ),
        "fonts": entries,
    }
    fonts.MANIFEST.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
