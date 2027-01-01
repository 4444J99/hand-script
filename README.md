# hand-script

**Scope.** The owner's handwriting practice and learning of new writing systems and scripts:
practice material, stroke and letterform notes, and etymology of the scripts being learned.
It is not Chaucer or Middle English scansion (that is `4444J99/chaucer`, which was this
repository's name until 2026-11-15) and not vers.forms, the owner's poetry studio
(`4444J99/journal-handwritten-web`, `4444J99/versforms`). Public since 2026-11-18.

Origin: the Perplexity Space `053d129c-8941-4aa7-8dde-61aede81813d` began as a
handwriting-practice and linguistics curriculum (writing systems, etymological roots, 18
languages in nine families). Its Middle English turn of 2026-11-10 moved to `chaucer`.

Plan: `.claude/plans/2026-11-16-handwriting-practice-and-tracker.md`.

**Contributing.** [CONTRIBUTING.md](CONTRIBUTING.md) has the set-up, the gate and the
citation rule for data; report a vulnerability as [SECURITY.md](SECURITY.md) describes.

**New here?** [Getting started](docs/GETTING-STARTED.md) walks a new learner from install
to the first written lines and the daily and weekly loop, in under 200 lines; every
command in it is run by `tests/test_getting_started.py`.

## Overview

`hand-script` is a pure-stdlib Python (`>=3.11`) workbench that turns the surviving
Perplexity Space and imported ChatGPT archive into inspectable JSON registries, validators,
and deterministic printable HTML handwriting sheets for A4 or US Letter.

### Repository Layout

- `CHANGELOG.md` — What each version contains, by feature area, each item with its pull request (Keep a Changelog form); see [Releasing](#releasing).
- `docs/perplexity/` — Verbatim preserved Space artifacts (`HS-M001-project-manifest.md`, `HS-M001-inventory.json`, `HS-F001-F002-preservation-report.md`) and `PROVENANCE.md` with verified SHA-256 digests.
- `src/hand_script/data/` — Eighteen structured JSON registries, plus twenty-eight alphabet
  data files (`arabic.json`, `armenian.json`, `bengali.json`, `cherokee.json`,
  `coptic.json`, `cyrillic.json`, `devanagari.json`, `elder-futhark.json`,
  `ethiopic.json`, `georgian.json`, `greek.json`, `hangul.json`, `hanzi.json`,
  `hebrew.json`, `hiragana.json`, `italian.json`, `kangxi-radicals.json`,
  `katakana.json`, `latin.json`, `ogham.json`, `old-english.json`, `persian.json`, `phoenician.json`,
  `syriac.json`, `tamil.json`, `thai.json`, `tibetan.json`, `tifinagh.json`) with letter inventories for the
  printable sheets, log, and weekly packet below. Cyrillic carries the 33 Russian
  letters plus a Church Slavonic supplement (ѣ і ѳ ѵ ...); `kangxi-radicals.json`
  has all 214 radicals with number, meaning, and stroke count, plus the reduced
  side-forms (氵 扌 忄 ...). Seven files also carry a `forms` table, the forms a learner
  meets on the page beyond the bare letters, each with its cited edition: Devanagari vowel
  signs (mātrā) on क and 33 common conjuncts (क्ष ज्ञ त्र श्र ...); Arabic isolated,
  initial, medial and final forms of all 28 letters (the tatweel ـ marks the joining side;
  ا د ذ ر ز و join on the right only) with tāʾ marbūṭa, alif maqṣūra and the لا / الله
  ligatures; Hebrew niqqud on ב, dagesh in ב כ פ, the shin/sin dot, and the five final
  forms; Bengali vowel signs (kar) on ক, 20 conjuncts and the reph / phalā forms; Tamil
  vowel signs on க, the u- and ū-signs fused with each of the 18 consonants, and the
  pulli; Thai vowels around ก, tone marks by consonant class, and the other signs;
  Tibetan vowel signs, the superscribed ra / la / sa and subscribed ya / ra / la / wa
  stacks, tsheg and shad. `hangul.json` has the 24 basic jamo, the tense consonants and compound
  vowels, example syllable blocks (each checked against the Unicode composition
  formula) and the block-building rules; `georgian.json` the 33 Mkhedruli letters
  plus five obsolete ones; `armenian.json` the 38 bicameral letters plus ու and և;
  `ethiopic.json` the 26 Ge'ez consonants, each in all seven vowel orders, plus eight
  Amharic additions; `hanzi.json` the 100 most frequent characters (Jun Da, 2004)
  with Unihan 15.1 reading, stroke count and radical (linked to
  `kangxi-radicals.json`), a stroke-order description and numbered stroke paths; `bengali.json` the 11 vowels and 32 consonants
  plus the nukta letters, khanda ta and vowel modifiers; `tamil.json` the 12 uyir and
  18 mey letters plus āytam and Grantha; `thai.json` the 44 consonants with their
  acrophonic names and mid / high / low class; `tibetan.json` the 30 U-chen letters
  in Wylie; `cherokee.json` Sequoyah's 85 signs in Unicode order plus the obsolete
  mv. The ancient and historical scripts record each letter's Unicode character name
  (`unicode`): `phoenician.json` has the 22 letters, each with its descent (`descent`)
  into Greek, Latin, Hebrew, Syriac and Arabic, plus the family tree those lines form
  (printed as `phoenician-family-tree.html`); `elder-futhark.json` the 24 runes in
  three ættir; `ogham.json` the 20 letters in four aicmí (with stroke counts) plus the
  forfeda; `coptic.json` the 30 Sahidic letters (24 Greek, 6 from Demotic) plus
  Bohairic ϧ; `syriac.json` the 22 Estrangela letters with their joining behaviour.
  `tifinagh.json` has the 33 letters of the IRCAM Neo-Tifinagh alphabet (2003) in the
  Unicode order, ⴳⵯ and ⴽⵯ written with the labialization mark, with their IRCAM names and
  Latin transcription, and copies Article 1 of the Universal Declaration of Human Rights in
  Standard Moroccan Tamazight (the OHCHR translation by Azetta Amazigh).
  Every letter records its transliteration (`translit`, under the standard the file
  names in `translit_system`) and a formation note (`formation`: its strokes, the parts it
  is built from, or the letter it was formed from). All 28 files follow one schema,
  documented in `docs/alphabet-data-schema.md` with the data-quality checks and the
  corrections they led to.
  A file may carry a list of
  `supplement` tables and a `notes` block, both printed on the letter sheet. Copy
  lines are founding-text passages with a translation,
  a word-for-word gloss (`words`), and the cited edition (`edition`):
  - `project_manifest.json` (`hand-script.manifest/1`): 12 native Perplexity threads, 3 imported ChatGPT exports, 3 SHA-256-verified repo documents, 3 audited unrecovered claims, and component status parity.
  - `scripts.json` (`hand-script.scripts/1`): 23 writing systems typed under Daniels & Bright (1996) (`alphabet`, `abjad`, `abugida`, `syllabary`, `morphographic`, `featural`), 4 ruling geometries (`four-line`, `abjad-rtl`, `head-line`, `square-grid`), ductus notes, exemplar glyphs, how each writes its vowels (`vowels`), how its letters join where `joining.json` does not cover it (`joining`), its descent where the Phoenician family tree does not (`descent`: route, note, cited source), and 6 coexisting sequencing tracks (`kanji-first-stack`, `greek-first-protocol`, `typological-distance`, `brahmic-branch` — which takes Tamil, Tibetan, Thai and then Bengali one at a time after Devanagari — plus supplemental tracks `additional-scripts-a` and `additional-scripts-b` covering all remaining complete scripts in active weeks).
  - `languages.json` (`hand-script.languages/1`): Comparative language and founding-text pathways across 9+ language families, separating Homeric vs Koine/Septuagint Greek and Classical Augustan vs Vulgate Latin, with an explicit boundary pointer to `4444J99/chaucer` for Middle English scansion.
  - `lexical_network.json` (`hand-script.lexical-network/1`): 25 concept clusters (the 5 archive clusters plus 20 cross-script concepts such as *mother*, *name*, *water*, *king*, *seven*), 339 nodes, 313 relationship-labeled edges (`cognate`, `word_formation`, `borrowing`, `translation`, `interpretation`, `comparison`), and 8 canonical opening passages for handwriting copying.
  - `founding_texts.json` (`hand-script.founding-texts/1`): one founding text for each of the 21 language pathways in `languages.json`, with a cited edition, public-domain status, and an opening (or representative) passage with transliteration, translation, and word-by-word gloss. Entries are `certain` or `needs-verification`, and every unverified entry says what to check.
  - `reading_passages.json` (`hand-script.reading-passages/1`): two or three short public-domain reading passages for each of the 28 alphabet data files (65 in all), each continuing or sitting beside the file's founding texts (Genesis 1:3 after Genesis 1:1, Odyssey 1.2, the rest of Analects 1.1, the Hōjōki in katakana ...). Each records its source, cited edition, public-domain status and note, the passage, a transliteration in the style of the file's copy lines, a word-for-word gloss and a plain translation; a word not in the script's word list carries `"new": true`.
  - `study_resources.json` (`hand-script.study-resources/1`): one established digital exemplar (Unicode code chart or KanjiVG) and one fully cited paper source for each of the 23 writing systems, plus aliases for alphabet files (`persian` → `arabic`, `hiragana` → `kana`, `elder-futhark` → `runic`, ...).
  - `hands.json` (`hand-script.hands/1`): five hands for the Latin alphabet: italic
    (chancery cursive), uncial, Carolingian minuscule, English secretary hand and modern
    cursive. Each gives the pen angle, the x-height, ascender and descender (in nib widths,
    or in x-heights for monoline cursive), and the slant. Each value is a nominal figure
    plus the range the cited manuals allow. Every letter has a form description and its
    ductus: numbered strokes, each with its start and direction. Every hand has a cited
    copy passage: Virgil, Ecl. 10.69; John 1:1 and Genesis 1:1 in the Vulgate (Weber);
    Chaucer, General Prologue 1-2 (Riverside); and the Gettysburg Address.
    A hand may list the alphabet data files written in it (`scripts`): the italic hand
    writes `latin` and `italian`, and their workbooks print its ductus.
  - `lookalikes.json` (`hand-script.lookalikes/1`): 192 cross-script look-alike letter pairs rated `high` / `medium` / `low`. Each of the 253 script pairs either lists its look-alikes or is marked clear.
  - `confusables.json` (`hand-script.confusables/1`): letters of one script that a learner mixes up, for every alphabet data file. Each set gives its letters, what tells them apart and the cited teaching work whose letter table teaches them (22 works); where a data file's formation note records the distinguishing feature, the set's note agrees with it. Georgian has no taught set (none verified) and gets three computed shape pairs; Cherokee has no set and says why.
  - `writing_conventions.json` (`hand-script.conventions/1`): numerals, punctuation and dates for every alphabet data file. It has 26 entries covering all 28 files: Japanese covers hiragana and katakana, and Chinese covers the Hanzi and the Kangxi radicals. Each entry gives:
    - the native numeral system or systems, with every sign and its value, how numbers are composed, and worked examples;
    - the punctuation marks, each with its Unicode character name, and the spacing conventions, with examples;
    - how a date is written, with examples;
    - the grammars, standards and editions it rests on.

    The numeral systems are Roman (Latin, Italian, Old English), alphabetic (Greek, Church Slavonic, Hebrew, Syriac, Coptic, Georgian, Armenian, Arabic abjad), positional digits (Western digits for Italian, Arabic-Indic, Persian, Devanagari, Bengali, Tamil, Thai, Tibetan) and multiplicative (Chinese, Japanese, Sino-Korean, Ge'ez, traditional Tamil). The others are Phoenician number signs, the runic golden numbers, and Cherokee number words; Ogham has no numerals.
  - `inventory_standards.json` (`hand-script.inventory-standards/1`): the cited standard inventory of every alphabet data file (its letter count, and its count with the supplements where the standard counts them) and of every numeral system in `writing_conventions.json` (the values its signs cover). `tests/test_data_quality.py` checks the data against it.
  - `joining.json` (`hand-script.joining/1`): how letters join in the seven scripts written
    joined. Arabic, Persian and Syriac give every letter's joining class (both sides, the
    letter before only, or neither), from which its isolated, initial, medial and final
    forms are drawn. Devanagari gives how each consonant joins the next under the headline:
    half form, shortened curl (क फ), stacked (ङ छ ट ठ ड ढ द ह) or reph and rakar (र), and
    the letters with a broken headline (ध, भ). The Latin modern cursive, the Italian school
    cursive (*corsivo*: Villa's high and low joins, Venturelli's letter families, the
    accents of à è é ì ò ù written after the word) and Russian cursive give each lowercase
    letter's entry, exit, pen lifts and cursive shape where the cited manual records one. Each script also lists its common ligatures (lām-alif, الله; क्ष ज्ञ
    त्र श्र; æ œ &; ꙋ ѿ) and 10-20 word-length drills, every word taken from the file's own
    copy lines. Only what the cited sources establish is recorded: Syriac lists no ligature,
    Cyrillic records no exit heights. Old English has an eighth entry, of its own model
    (`separate`): the insular minuscule is written letter by letter, and each letter lists
    the ligatures it enters, the only joins the cited palaeography (W. Keller,
    *Angelsächsische Palaeographie*, 1906, pp. 29 and 49) records: æ and ę for a + e; i drawn
    in one stroke with t, c, h, l, n or g; the rare or; and long s in st, sw, sp and sc.
  - `marks.json` (`hand-script.marks/1`): the combining marks of the 16 alphabet files whose
    script writes them (123 marks, 2,809 combinations): Hebrew niqqud, dagesh and the
    shin/sin dots; Arabic and Persian harakat, shadda, tanwin, hamza and madda; Syriac
    vowels, seyame, qushshaya and rukkakha; the Devanagari, Bengali and Tamil vowel signs,
    nasal signs, virama and nukta; Thai vowels above and below, tone marks and other signs;
    Tibetan vowel signs and subjoined letters; Greek breathings, accents, iota subscript and
    diaeresis; the Cyrillic breve, diaeresis and stress mark; the Coptic superlinear stroke;
    the Latin and Old English macron and the Old English dot on ċ ġ; and the kana dakuten
    and handakuten. Each mark has its name, kind, place, the sound it gives (a template over
    the letter's transliteration, with per-letter exceptions and Thai tones by consonant
    class), its stroke order, and every base it can take, including stacks (Greek ἀ + acute,
    Thai กิ + tone mark). Each script names a cited grammar, the face its combinations are
    printed in and checked against, and the print size; Hebrew, Arabic, Persian, Latin and
    Old English add vocalised copy passages, each checked to be a copy line of the file with
    its marks written in.
  - `fonts.json` (`hand-script.fonts/1`): the 24 open-licence faces the sheets' font stacks
    rely on: a Noto face for every script (Noto Serif JP, SC and KR for the kana, Hanzi and
    Hangul), Noto Serif, Noto Sans and Noto Sans Mono for the text around them, and Noto Sans
    Symbols 2. Each has its download pinned to a commit of the Noto repositories, its
    SHA-256, version, licence (all SIL Open Font License 1.1, with the licence file's pinned
    URL) and the code points its `cmap` maps, so the glyph check needs no font files.
  - `font_licenses.json` (`hand-script.font-licenses/1`) and `licenses/`: the two licence
    texts the faces are under, each the LICENSE file at a `license_url` of `fonts.json`, byte
    for byte, with that URL and its SHA-256; `site --fonts` copies them into `OFL.txt`.
  - `marks_rendering.json` (`hand-script.marks-rendering/1`): the font check of every
    combination in `marks.json` (see *Marks above and below*), with each face's version and
    SHA-256 and a digest of each script's combinations.
  - `linguistics_canon.json` (`hand-script.linguistics-canon/1`): 28 recurring foundational works staged across `undergraduate`, `graduate`, and `doctoral` study and 11 subfields, each with its cited edition (`edition`: publisher and place, or journal, and the English translation for Saussure, Trubetzkoy and Benveniste). The 2021 writing-systems article is Sproat & Gutkin's in *Computational Linguistics* 47(3); the archive (HS-T006) had attributed it to Pimentel et al.
  - `script_families.json` (`hand-script.script-families/1`): ten script families. Each has its origin, notes on the direction of writing and a family tree whose nodes give a name, date, note and source. Every claim names a source by id from the file's `sources` table. The Phoenician family takes its tree from `phoenician.json`.
- `src/hand_script/` — Core library and `hand-script` CLI:
  - `manifest.py`: Schema, UUID, and SHA-256 provenance verifier.
  - `scripts.py`: Writing-system catalog and `check_interference` analyzer (flags concurrent lookalike bicameral scripts, concurrent initial RTL abjads, and concurrency-cap overruns while marking numerical thresholds heuristic); also the alphabet-data loader (`available()` / `load()`) for the sheets, log, and packet commands.
  - `log.py`: Append-only JSONL practice log (`make_entry` / `append` / `read` / `summarize`), streaks, and daily-minimum tracking. An entry may carry self-assessment `scores` (criterion: 0-3), validated on write and on read.
  - `assess.py`: Self-assessment (`hand-script rubric`): the printable rubric of each alphabet data file (`<id>-rubric.html`), one row per criterion (proportion, slant, spacing, stroke order, and joins where `joining.json` covers the script) with what to look for in that script, the four levels of the 0-3 scale, a drawn good and poor example and a score box, then a tally of scored sittings. It also parses `--score` and reads the latest scores per script back from the log for `report` and `next`.
  - `packet.py`: Weekly practice packet builder (progress summary from the log plus 7 days of drills graded by minutes logged).
  - `report.py`: Read-only progress report from the practice log. It covers streaks, minutes and estimated pages per script, scripts not practised in the last 14 days, the latest self-assessment scores per script with their change, and a suggested next week built from the least-practised scripts (naming any criterion scored 1 or below to work on). It reads the log through `log.read` only and refuses to write its page over the log.
  - `conventions.py`: Loads and validates `writing_conventions.json`. `number_value` recomputes every worked numeral example from its signs: positional, additive (with the Greek and Cyrillic thousands signs), Roman subtractive, and multiplicative (十, 百, 千, 万; ፻, ፼; ௰, ௱, ௲). `audit` checks coverage of every data file, every example's value, the Unicode numeric value of every sign, and the Unicode name of every punctuation mark. It also renders the `<id>-conventions.html` sheet and supplies the packet's recall prompts.
  - `plan.py`: Dated 12-week study plan (`hand-script plan`). It is deterministic from the start date. It schedules a sequencing track's scripts by week under the interference rules, sets what to copy each day, pairs the stage's canon readings with weeks, and sets a checkpoint every seventh day. It renders a one-page wall chart and one detail page per week.
  - `review.py`: Mixed-script review pages (`hand-script review --days N`): per day, look-alike pairs weighted by risk, joined forms, ligatures and joining drill words from `joining.json`, and letters from every alphabet data file in turn. Each page is deterministic from the seed and the date, and the answer key follows on its own pages.
  - `sequencing.py`: What to learn next, read-only over the practice log and the sequencing tracks: the next script (or letter group) to start under the same interference test as `plan.py`, the scripts due for spaced review (a script whose latest self-assessment has a criterion at 1 or below is due at once), and the look-alike pairs among the scripts in play.
  - `today.py`: Today's page (`hand-script today`): the plan's lessons in order (each copy day and checkpoint), one done per practice day logged since the plan start, so a missed day rolls forward and a long gap puts review first; the scripts due by spaced review, each with letters to write from memory; one copy-and-translate line; and the answer key on a second page. It reads only log entries dated before the day, so the page is the same however often it is run that day.
  - `translate.py`: Gloss-it-yourself translation sheets, three A4 pages per glossed copy line: the passage word by word over blank gloss lines; the same with a first-letter hint per gloss word, an alphabetical vocabulary box and the transliteration; and the full interlinear gloss with translation, source, cited edition and the file's transliteration standard as the answer key.
  - `transliterate.py`: Transliteration both ways (`hand-script transliterate`): one cited romanisation standard per script, four engines (letter table with each standard's context rules, abugida, Hangul RR transliteration, and reading-plus-meaning for pinyin, RTGS and Wylie), graded drills from the founding-text word lists by the plan's letter groups, whole-passage drills that round-trip, and an answer key on its own pages.
  - `blank_paper.py`: Blank ruled guide paper (`hand-script paper`): one page of empty lines in the script's ruling geometry, drawn by `practice.render_ruling_svg`, with the lines per page worked out from the paper size.
  - `cheatsheet.py`: One-page cheat sheet per script (`hand-script cheatsheet`, and `<id>-cheatsheet.html` on the site): the letter grid with names, transliteration and stroke counts, the joining summary, numeral signs and confusable sets, all from existing data, with its sources.
  - `cards.py`: Printable letter flashcards (`hand-script cards`): front the letter, back its name, transliteration, sound and formation note from the alphabet data file; 8 cards a page, fronts and backs alternating, back columns mirrored for a duplex print.
  - `vocabulary.py`: Per-script vocabulary from the founding-text passages (`hand-script vocab`): every distinct glossed word of the file's `copy_lines` (forms compared after Unicode NFC and full case folding), its gloss(es), its root where `lexical_network.json` links the same form to a `root` node by a `cognate` edge (or to a base by `word_formation`), and each passage line it occurs in. It renders a printable word list and a fold-over self-test, and supplies the packet's word-recall drill.
  - `reading.py`: Reading passages (`hand-script reading`): loads and checks `reading_passages.json` (every word in the word list or flagged new, and the flags exact; the words spelling the passage; characters beyond the file's inventory only inside new words; no passage repeating a copy line), grades each script's passages by the study plan's stages, and renders the reading sheet (`<id>-reading.html`).
  - `daily.py`: Daily copy-and-translate page, deterministic from the date: one founding-text passage in one script (rotating through every alphabet data file), ruled copy lines, three recall prompts from 1, 3 and 7 days earlier, and a fold-under answer side with the transliteration, gloss and recall answers.
  - `site.py`: Static offline site (`hand-script site`): every generated sheet,
    workbook, daily page and reference chart in one folder, with an index by script and
    by kind of sheet, a script-name search box, and a print button on each page.
  - `site_verify.py`: `hand-script verify-site DIR [--json]` (or `--url BASE` for the published site, read-only): checks a site folder offline
    against the `site-manifest.json` that `site` writes (missing, changed and unlisted
    files; relative links that leave the folder or miss; any `http(s)://` reference in an `href`,
    `src` or CSS `url()`/`@import`).
  - `site_fonts.py`: The registered faces bundled with the site (`site --fonts`): the
    families each page's CSS names, their SHA-256 check, `@font-face` rules and `OFL.txt`.
  - `workbook.py`: Print-ready workbook, one bound document per script and paper size
    (A4, US Letter): cover with contents, letter chart, stroke order, practice pages,
    founding texts with the gloss facing the copy page, recall test, answer key, page numbers.
  - `alphabet_schema.py`: The alphabet data schema (`validate`) and the data-quality
    checks: Unicode code points assigned and inside the script's blocks, no duplicate
    letters (NFC, vowel orders included), copy lines written only with the file's
    inventory and listed punctuation, one glossed word per word of each line, letter
    counts against the cited standard of `inventory_standards.json`, stroke data for
    every letter, real names and sounds, every punctuation mark described in the
    conventions, and every numeral system's signs covering its standard's values.
  - `strokes.py`: Numbered stroke-order diagrams drawn as inline SVG from a letter's
    `stroke_paths` (start dot, number, arrowhead for every stroke), and the
    *not yet drawn* marks for the rest.
  - `sheets.py`: Printable HTML practice sheets — letter sheets and line-copy sheets per alphabet file, a forms sheet (`<id>-forms.html`) for each file with a `forms` table, and the family-tree sheet (`<id>-family-tree.html`) generated from a `descent` table.
  - `unicode_inspect.py`: Pure-stdlib `unicodedata` grapheme cluster and combining-mark inspector (Greek polytonic diacritics, Hebrew niqqud, Arabic harakat, Devanagari matras/virama).
  - `curriculum.py`: Comparative language map and staged linguistics meta-canon queries.
  - `etymology.py`: Typed lexical network validator that rejects cross-family `cognate` edges and cross-language `word_formation` edges.
  - `notebook.py`: Deterministic 6-step Notebook Practice Protocol planner (`warm_up`, `copying`, `memory_rewrite`, `observation`, `composition`, `reflection`), 6 observable milestones, and JSONL session-log validator.
  - `renderings.py`: Version-bound orthogonal script rendering validator (`hand-script.rendering/1`) enforcing `source_sha256` staleness detection, `reserve` pool export blocks, native-reader review requirements, and separated author/collaborator/public permission gates.
  - `practice.py`: Deterministic A4 HTML exemplar glyph sheets and multi-script passage practice sheets with inline SVG rulings (`four-line`, right-aligned `abjad-rtl`, Shirorekha `head-line`, and Tianzige `square-grid`).
  - `atlas.py`: Self-contained HTML comparative script, root, and canon atlas, with a table of every alphabet data file (inventory, founding texts, links to its sheets).
  - `family_history.py`: Where each script came from (`hand-script family-history FAMILY|all`). Ten script families, from `script_families.json`: the Phoenician alphabets, the Brahmic scripts, Chinese and the kana, South Arabian (Ethiopic), Libyco-Berber (Tifinagh), and the devised Hangul, Armenian, Georgian, Cherokee and Ogham. Each family gets one printable page (`sheets/family-<id>.html`) with its origin, dated stages, parent and daughter scripts, direction of writing and its family tree drawn as SVG. Every claim carries a numbered citation: Naveh (1982), Daniels & Bright (1996), Salomon (1998), McManus (1991), the Hunminjeongeum Haerye. Each script's direction is checked against Unicode's Bidi_Class of its letters. The Phoenician tree is the one in `phoenician.json`, and every page of the typology atlas links to its family's page.
  - `typology_atlas.py`: Printable typology atlas (`hand-script typology-atlas`). For every writing system in `scripts.json` it gives type, direction, vowels, case, joining, numerals and descent, each with a one-line worked example from the data. The first page is a one-page matrix of all 23 systems, followed by one page per system with its sources cited.
  - `founding.py`: Founding-text registry validator. It checks that every pathway is covered, that each glossed surface form occurs in its passage, and that every passage character belongs to the declared Unicode script.
  - `concepts.py`: One concept across every script. `concept_view` groups a cluster's forms by script and keeps the relation that ties each form to its root. `render_concept_sheet` prints the concept with each script's own ruling.
  - `hands.py`: Loads and validates `hands.json`. Renders the ruled exemplar sheet for a hand, with guide lines, slant guides, pen-angle marks and a nib-width ladder drawn to the hand's proportions.
  - `study_resources.py`: Digital-exemplar and paper-source registry with citation formatting and coverage check.
  - `joining.py`: Loads, validates and audits `joining.json`, and renders the joining sheet
    (`<id>-joining.html`). `pieces` splits an Arabic, Persian or Syriac word into its joined
    pieces and gives each letter's positional form (a zero width non-joiner breaks the join);
    `conjuncts` names each Devanagari conjunct (half form, ligature, reph, rakar, stacked);
    `cursive_notes` gives a Latin, Italian or Cyrillic word's waistline joins, hook starts and pen
    lifts. `audit` checks every joining class against the Unicode Arabic presentation forms
    and Syriac's `joins_left`, the Latin entries against the modern cursive hand in
    `hands.json`, every ligature's Unicode name, and that every drill word is in its passage.
  - `marks.py`: Loads and validates `marks.json`; `combinations` lists every mark on every
    base with its name and sound; `marks_sheet` renders `<id>-marks.html`; `key_rows` feeds
    the answer key; `fetch_fonts` and `check_fonts` fetch the pinned Noto faces and write the
    font check record.
  - `fonts.py`: Loads and validates `fonts.json`; `covers` answers whether a face has a
    glyph for a code point; `fetch` downloads the faces (SHA-256 verified) into `fonts/`;
    `coverage_record` rebuilds the recorded coverage from the files.
  - `glyphs.py`: The glyph check: every page the commands make, read through its CSS (the
    browser's own defaults for `code` and form controls included), split into character
    clusters, each matched to the first registered face of its font stack that draws it
    whole; `render_markdown` writes `docs/GLYPHS.md`.
  - `fontcheck.py`: A stdlib OpenType reader that says how a face draws a letter and its
    marks (precomposed glyph, ligature, mark anchor or spacing sign) or why it cannot
    (missing glyph, mark with no anchor), and whether the ink fits the writing cell at the
    sheet's print size.
  - `paper.py`: Paper sizes for the sheets (A4, 210 x 297 mm with 12 mm margins; US Letter,
    215.9 x 279.4 mm with 12.7 mm margins), `apply` to set a rendered page's `@page` rule
    for either, and `audit`, a static print check of a page against a paper. The audit
    needs no browser: from the page's CSS and HTML it checks the `@page` size and margins
    (at least 10 mm), that no element, SVG or non-wrapping flex row is wider than the
    printable width or taller than the printable height, that every fixed-height block
    is kept whole at a page break, that every `font-family` ends in a generic family, and
    that text in each script outside Latin, Greek and Cyrillic is set in a stack naming a
    font that covers it. Every page body falls back through one Noto face per script.
  - `coverage.py`: Per-script coverage. For every alphabet data file (and each writing system with no file) it lists what is still missing of the seven things every script should have: formation notes, founding passages with a cited edition, a word-for-word gloss, joining data, numerals, a full weekly-packet entry and stroke diagrams. It generates the list in `docs/COVERAGE.md`, which also says which gaps were filled and from what standards, and why the rest stay open.
  - `confusables.py`: Confusable letters within one script (`hand-script confusables`): the cited sets from `confusables.json`, plus sets computed from the stroke paths, from Unicode decomposition and from Ogham's stroke counts; the tell-apart sheet, the minimal-pairs sheet and the review pack weighted by the practice log's `confused` entries.
  - `answer_keys.py`: The answer key to every exercise the generators make, one
    `<id>-key.html` per script, written by `sheets` beside the exercises and on the same
    paper. It walks the same data in the same order as each exercise: the letter sheet
    (each form with its sound and transliteration), the forms sheet, line copying (each
    passage with transliteration and translation), the family tree, the joining sheet
    (connected forms, non-joining letters, ligatures, word drills), the numerals,
    punctuation and dates sheet (every sign, mark and worked example with its value) and
    the translation practice of `translate` (the meaning of every word and the
    translation of every passage). Rows are numbered in each sheet's order.
  - `lookalikes.py`: Look-alike registry validator. It checks the Unicode character name of every glyph against its script, so a Latin `H` labelled Greek eta is rejected, and it checks that every script pair is covered. It also renders the "do not confuse" sheet. `check_interference` attaches these pairs to its report as `lookalikes`. It adds no warnings for them.
- `sheets/` — Committed byte-deterministic HTML deliverables (`greek_alphabet.glyph.html`, `kanji_radicals.glyph.html`, `arabic_abjad.glyph.html`, `devanagari_abugida.glyph.html`, `opening_passages.practice.html`, `hand_script_atlas.html`, `typology-atlas.html`), plus the letter and line-copy sheet for every alphabet data file (`<id>-letters.html`, `<id>-copy.html`) the forms sheet for each file with a `forms` table (`<id>-forms.html`), the numerals, punctuation and dates sheet for every file (`<id>-conventions.html`), the joining sheet of each script written joined (`<id>-joining.html`), the marks drill of each script that writes combining marks (`<id>-marks.html`), the answer key to every exercise of each file (`<id>-key.html`), the self-assessment rubric of each file (`<id>-rubric.html`, kept identical to `hand-script rubric all --out sheets`), and the family tree of the alphabet (`phoenician-family-tree.html`), which a test keeps identical to `hand-script sheets all --out sheets`. One ruled exemplar sheet per Latin hand (`hand-<id>.html`) comes from `hand-script hand-sheet all --out sheets`.
- `tests/` — `pytest` suites covering schema validation, SHA-256 provenance, cross-family cognate rejection, rendering gates, SVG geometry, sheet determinism, CLI subcommands, the log / packet / sheet / daily / report layers, the forms tables (`test_forms.py`) (the report tests use the fixture log `tests/fixtures/practice-log.jsonl`, never the real one), the cross-script layer (`test_cross_script.py`), the ancient scripts and the family tree (`test_ancient_scripts.py`), the 12-week plan (`test_plan.py`), numerals, punctuation and dates (`test_conventions.py`), the workbook's page structure for every script on both papers (`test_workbook.py`), the static site's index completeness, links and determinism, its find list (every page exactly once, with tags matching the data) and the contents page of every script (`test_site.py`), the getting-started guide: every command in it run in order in a temporary folder, nothing written outside it, and every README anchor it links to present (`test_getting_started.py`), the bundled fonts of `site --fonts`: every `@font-face` source present, a rule for every registered family a page names, the licence file, byte-identical builds and the missing-face and wrong-hash failures, on stand-in faces and a fixture registry (`test_site_fonts.py`), the data quality of every alphabet file, against the cited standard inventories and numeral values (`test_data_quality.py`), the stroke-order diagrams and their data (`test_strokes.py`), the joining data, word analysis and joining sheets (`test_joining.py`), the per-script vocabulary, its roots, sheets and packet drill (`test_vocabulary.py`), the reading passages: every word in its word list or flagged, the words spelling each passage, characters beyond the inventory only in new words, grading, the sheet at A4 and US Letter, the command and the site (`test_reading.py`), transliteration both ways: round trips of every drilled word and passage, standard values, grading, layout and print audit (`test_transliterate.py`), the per-script coverage list kept identical to `docs/COVERAGE.md` (`test_coverage.py`), today's page: an empty log, a missed day, a long gap, a script finished before the plan and a finished plan, same-day determinism, the key on the second page and the print audit (`test_today.py`), the review pages: their mix, determinism, answers, key placement and print audit (`test_review.py`), the typology atlas: every registry script, its seven properties and worked examples (`test_typology_atlas.py`), the script-family histories: one family per writing system, every claim cited, trees agreeing with the descent routes, Unicode directions, the SVG trees, the one-page budget and the atlas links (`test_family_history.py`), the confusable letters: registry, computed sets, minimal pairs, the log-weighted review pack, sheets and CLI (`test_confusables.py`, with the fixture log `tests/fixtures/confused-log.jsonl`), and print quality: every generated page audited at A4 and US Letter, the audit's own fault cases, and `--paper` on every sheet command (`test_print_quality.py`), and the answer keys: every exercise type of every script has one, matching its sheet item for item, at both paper sizes (`test_answer_keys.py`), and self-assessment: the rubric of every script (its rows, drawn examples, determinism and print audit), scores in the log, and their use by `report` and `next` (`test_assess.py`), and the marks drills: the data, every combination and its sound, the sheet and its key, the committed font check record, and the OpenType reader on a font built in the test (`test_marks.py`), and the glyph check: the font registry and its licences, every page at A4 and US Letter drawn by registered faces, every script's letters covered by its own stack, `docs/GLYPHS.md` kept identical to the generator, and the check's fault cases (`test_glyphs.py`), and the launch guide: every command in `docs/LAUNCH.md` checked, its site figures compared with the generated site, and the Pages workflow's triggers, permissions and pinned actions (`test_launch.py`), and the site in a real browser: search, the four filters, a hash deep link, a contents link, print media and no network request, with a deliberately broken search script that must fail (`test_site_browser.py`), and packaging: the wheel built with hatchling carries every data file and licence, declares the console script and the package's one version, builds byte-identically, and runs from a fresh virtual environment outside the repository (`test_packaging.py`).

## Archive Audits & Design Guardrails

1. **Count audit (`HS-T005` Turn 6):** Turn 6 headlines "18 Languages across 9 Major Families", while its itemized breakdown names 16 languages (`6 + 2 + 2 + 1 + 1 + 1 + 1 + 1 + 1`). `languages.json` marks those 16 entries `turn6-core` and records `korean` and `geez` (from `HS-T005` Turns 4–5 and `HS-F013`) as `archive-expansion` so both totals (`16` and `18`) are exact and auditable.
2. **Etymology correction (`*ped-` vs `нога`):** `HS-T005` Turn 3 erroneously derived Russian `нога` ("foot/leg") from PIE `*ped-`. `lexical_network.json` records `пеший` ("on foot") as the inherited Slavic `*ped-` cognate and links `нога` (from Proto-Slavic `*noga`, "claw/hoof") via `comparison`.
3. **Cognate vs translation discipline:** Cross-family links cannot be labeled `cognate`. Semitic `שָׁלוֹם` and `سَلَام` share root `*š-l-m` (`cognate`), whereas Septuagint `εἰρήνη` / `σωτηρία` and Vulgate `pāx` are modeled as passage-anchored `translation` edges.
4. **Coexisting sequencing tracks:** Neither the owner's 4-layer `kanji-first-stack` (`HS-T009` Turns 5–6) nor the `greek-first-protocol` (`HS-F001`) is erased; both are first-class tracks in `scripts.json`.
5. **Unexported upstream claims:** The claimed 4,000-reference attachment in `HS-T002` and the eight starter Markdown files claimed in `HS-T005` were never exported into the Perplexity Space and are documented under `unrecovered_claims` in `project_manifest.json`.

## Practice sheets, log & weekly packet

```bash
# Printable HTML sheets (letter sheet + line-copy sheet per script)
.venv/bin/hand-script sheets all --out sheets
.venv/bin/hand-script sheets greek --out sheets

# Practice log (append-only `data/practice-log.jsonl`, or `--file` / `$HAND_SCRIPT_LOG`)
.venv/bin/hand-script log --file data/practice-log.jsonl add greek --minutes 10 --lines 3 --characters 45 --focus "α β γ"
.venv/bin/hand-script log --file data/practice-log.jsonl summary

# Weekly packet: progress summary from the log + 7 days of drills graded by
# minutes logged (under 60 min trace, under 180 copy, then recall; day 7 reviews),
# a copy line and a translate line each day, and a final answer key page (the
# week's letters by name, each copy line's translation and word-for-word gloss).
# Every script also gets a numbers, punctuation and dates drill each day: two
# prompts (write 2026 in Ge'ez numerals, write the date 1 December 2026, write
# the Armenian question mark ...), answered on the key page; day 7 reviews them.
# Scripts with a `forms` table (arabic, devanagari, hebrew) also get a forms
# recall drill each day: 3 entries by name and sound, blank cells, day 7 reviews
# all 18, with the answers on the key page; the table advances week by week.
# From day 2 on, every script also gets a words-already-met drill: 3 words from
# the passage lines the packet has shown on earlier days (every line it uses,
# after the first week), each written from its meaning, answered on the key page.
.venv/bin/hand-script packet greek --out packets
.venv/bin/hand-script packet all --date 2026-11-18
```

Letter sheets show a numbered stroke-order diagram above each letter's practice rows:
the strokes in writing order, a dot and number where each starts and an arrow the way it
runs. They are drawn from `stroke_paths` in the data file (one path per stroke on a
100 x 100 grid; see `docs/alphabet-data-schema.md`), only where the standard order is
well established: so far the katakana and hiragana (Japanese school order), the Hangul
jamo, double consonants, compound vowels, final clusters and syllable blocks (Korean
school order: top to bottom, left to right), all 107 Hanzi (the PRC standard order of
GB 13000.1 字符集汉字笔顺规范 and 现代汉语通用字笔顺规范, 1997; each character has its
Unihan stroke count of paths, in the order its `stroke_order` note gives) and all 245
Kangxi entries, the 214 radicals with their side forms and the copy-line characters (the
same standard; each radical has its Kangxi Dictionary count of paths). A number is
placed behind its stroke's start, or beside it when an earlier number already takes that
spot, so no two numbers overlap. Every letter of Devanagari (R. Snell, *Beginner's Hindi
Script*: body, then vertical, then the headstroke last), Bengali (*Adarsha Lipi*, in the
same order, the matra full, half or absent as each letter's formation note says) and Tamil
(the first-standard Tamil reader: one continuous stroke, lifting the pen only for a
separate part) is drawn too, as are the 26 Latin letters (the italic ductus of
`hands.json`), the 32 Italian letters, loan letters and accented vowels included (the
school cursive of Venturelli's model, each letter one stroke from entry to exit, an
accented vowel its base letter then the accent), the 25 Old English letters (Johnston's broad-pen ductus applied to the
insular forms), the 24 Greek letters (Greek school handwriting) and the 43 Cyrillic
letters, Church Slavonic included (the printed forms, by the rules of Russian school
letter writing), the 40 Armenian letters with ու and և (the first-grade *Aybbenaran*), the
38 Mkhedruli letters with the five obsolete ones (Gogebashvili's primer *Deda Ena*) and the
34 Ethiopic first-order forms with the Amharic additions (the Ethiopian Ministry of
Education's Amharic first-grade textbook). The 44 Thai consonants (the Ministry of Education round-head model:
each begun at its head loop, ก and ธ having none) and the 30 Tibetan U-chen letters (the
Tibetan Language Institute chart: the head line first, each later stroke growing out of
one already drawn) are drawn too, as are the 24 Elder Futhark runes (staves first, then
the twigs, after Meijer's mainstaffs-first order), the 26 Ogham letters, forfeda included
(the stemline, then the scores in reading order, after McManus, *A Guide to Ogam*) and
the 31 Coptic letters (Johnston's broad-pen uncial ductus applied to the Coptic
uncials). Phoenician has no cited stroke order and is not drawn. Each file names its
source in `stroke_source`, printed on the sheet.
Letters of those files without a recorded order are marked *not yet drawn*, and the
sheets of every other script say that their diagrams are not yet drawn.

## Printable workbook

```bash
# One print-ready HTML book per script, for A4 and US Letter (default: both), in workbooks/
.venv/bin/hand-script workbook greek
.venv/bin/hand-script workbook arabic --paper letter --out workbooks
.venv/bin/hand-script workbook --all
```

Open the file in a browser and use *Print > Save as PDF* (or print directly): choose the
paper size the file was made for, margins *Default*, scale 100%, headers and footers off.
Every `<section class="page">` is sized to the printable area, so each becomes exactly one
PDF page. Print double-sided, flipping on the long edge, and the book is ready to bind.

The page geometry follows ISO 216 for A4 (210 x 297 mm) and ANSI/ASME Y14.1 for US Letter
(8.5 x 11 in). Margins are mirrored for binding. A4 uses 12 mm top, bottom and outer and a
20 mm inner (gutter) margin. US Letter uses 0.5 in top, bottom and outer and a 0.75 in
gutter. Layout is computed in millimetres in Python, not left to the browser, so output
is byte-deterministic (`workbooks/` is git-ignored). Sections, in order:

- **Cover** (page 1). It shows the title, the first letters in the script's font and the
  script's description. A contents table gives the first page of each section. Below it
  are the printing settings and the sources: the Unicode code chart and paper source from
  `study_resources.json`, the `scripts.json` entry for ruling and ductus, the `forms`
  edition, the hand's manual for Latin, and both paper-size standards.
- **Letter chart.** Every letter and supplement letter as a tile in a grid: its forms
  large, then its name and sound. Seven tiles to a row, read right to left for RTL scripts.
- **Stroke order.** First the ductus note from `scripts.json` and the script's numbered
  writing notes. Then, letter by letter, what the data records: the stroke order of each
  of the 100 Hanzi, the stroke count of each Kangxi radical, and the strokes of each Ogham
  letter against the stem line. Latin and Italian get the numbered ductus of every letter of
  the italic hand from `hands.json`, the hand linked to them there (Arrighi, *La Operina*, 1522). Each letter has a model, a
  trace and two blank cells. A script with no per-letter stroke data says so and points to
  its cited paper manual. No stroke order is invented.
- **Practice.** One drill row per letter form: the name and sound, a dark model, two light
  copies, then blank cells to the edge of the page (10 cells a row on A4, 11 on Letter). The `forms`
  table follows with its edition, then two free pages in the script's ruling: four-line,
  `abjad-rtl` (right-aligned), Devanagari, Bengali and Tibetan `head-line`, or the Tianzige `square-grid`.
- **Founding texts.** Two pages for each copy line, facing. The left (even) page has the
  passage, transliteration, translation, word-for-word gloss and the cited edition. Where
  the data file records no edition, the page says so. The right (odd) page has the passage
  as dark model lines, then light trace lines, then blank rules to the foot of the page. A
  ruled *Notes* page is inserted where needed to keep each gloss on a left-hand page.
- **Recall test.** Every letter as a numbered tile with its name and sound and a box to
  write it in. Then each copy line's translation, with ruled lines to write it from memory.
- **Answer key** (last). The same numbering, giving each letter's forms, then each line's
  text and transliteration.

Each page carries its number and section name at the outer foot.

## Paper sizes: A4 and US Letter

Every command that writes a sheet takes `--paper a4` (the default) or `--paper letter`:
`sheets`, `hand-sheet`, `glyph-sheet`, `practice-sheet`, `render-atlas`, `daily`,
`translate`, `vocab`, `reading`, `confusables`, `typology-atlas`, `plan`, `concept-sheet`, `do-not-confuse`, `packet`, `report`, `next`, `today` and
`site`. The workbook already comes in both sizes (`workbook --paper a4|letter|both`).

```bash
.venv/bin/hand-script sheets greek --out sheets-letter --paper letter
.venv/bin/hand-script site --out site --paper letter   # every sheet on Letter; both workbooks
.venv/bin/hand-script report --paper letter            # page estimates for Letter
```

On A4 the printable area is 186 x 273 mm; on Letter it is 190.5 x 254 mm. A ruled copy
sheet holds 17 lines of 16 mm on A4 and 15 on Letter; a letter sheet holds 190 written
cells on A4 and 180 on Letter, and the progress report estimates pages on the chosen
paper. `tests/test_print_quality.py` renders every page the commands make (all the
sheets, rubrics, workbooks, daily pages, plan, packets, report, next page and today's page) and runs
`paper.audit` on each at both sizes.

## Answer keys

```bash
.venv/bin/hand-script sheets greek --out sheets                 # greek-key.html among the rest
.venv/bin/hand-script sheets all --out sheets-letter --paper letter
```

`sheets` writes one answer key per script, `<id>-key.html`, from the same data and on the
same paper as the exercises, so the two never disagree. It has one numbered table per
exercise type, its rows in the order of the sheet's rows: what the row asks for, the
answer, and what to check it against.

| Exercise | Answer | Check |
| --- | --- | --- |
| Letter sheet (`<id>-letters.html`) | each practice form, supplements included | sound, transliteration (Hanzi: pinyin) |
| Forms sheet (`<id>-forms.html`) | each form | its sound |
| Line copying (`<id>-copy.html`) | each passage | transliteration and translation |
| Family tree (`<id>-family-tree.html`) | the letter written from memory | what it became in each script |
| Joining (`<id>-joining.html`) | connected forms, non-joining letters, broken headlines, ligatures, drill words | joining class, parts, notes |
| Marks above and below (`<id>-marks.html`) | each letter with each mark, then each mark's copy line | the sound it gives; the line's source |
| Numerals, punctuation and dates (`<id>-conventions.html`) | every sign, mark and worked example | value, use, reading |
| Translation practice (`translate`) | the meaning of every word, then each passage's translation | |

The spaced review pack (`hand-script review`), the weekly packet, the workbook, the daily
page, the vocabulary self-test and the translation sheet (stage 3) carry their own answer
pages, made by the same command on the same paper. `tests/test_answer_keys.py`
reads the rows back out of every exercise sheet and checks the key against them, item for
item, for every script; checks the review pack's key against its days the same way; and
audits every key at A4 and US Letter.

## Joining sheets

```bash
.venv/bin/hand-script joining              # every joined script, as text
.venv/bin/hand-script joining persian      # one script: non-joiners, ligatures, word drills
.venv/bin/hand-script joining --audit      # check the data against Unicode and the copy lines
.venv/bin/hand-script sheets persian --out sheets   # writes persian-joining.html among the rest
```

`sheets` writes `<id>-joining.html` for Arabic, Persian, Syriac, Devanagari, Latin,
Italian, Cyrillic and Old English, and the committed copies in `sheets/` are kept identical to it by the tests. Each
sheet has the rules for how the script joins, with its sources; one row per letter with
its connected forms (each model beside a blank cell to write it in); the letters that do
not join the next letter, the consonants with no half form or the pen lifts; the ligatures;
and word drills. Each drill word comes from one of the file's copy lines with its gloss and
what to notice: its joined pieces and the form of every letter (الرحمن: ا · لر · حمن), its
conjuncts (धर्मक्षेत्रे: र्म reph, क्ष and त्र ligatures), or its waistline joins and pen lifts
(oris: or; dot of i), or for Old English the ligatures the word gives occasion for
(Hƿæt: æ; sculon: ſc). The word is printed as a dark model and a light copy, then two blank
boxes to write it joined (in Old English, letter by letter).

## Marks above and below

```bash
.venv/bin/hand-script marks thai                 # every combination of one script, as text
.venv/bin/hand-script marks --json               # all of them, with names and sounds
.venv/bin/hand-script sheets thai --out sheets   # writes thai-marks.html among the rest
.venv/bin/hand-script marks --fetch-fonts        # the checked Noto faces, into fonts/
.venv/bin/hand-script marks --check-fonts        # check every combination; --write to record
```

`sheets` writes `<id>-marks.html` for the 16 scripts that write combining marks (Hebrew,
Arabic, Persian, Syriac, Devanagari, Bengali, Tamil, Thai, Tibetan, Greek, Cyrillic, Coptic,
Latin, Old English, hiragana and katakana), and the committed copies in `sheets/` are kept
identical to it by the tests. For each mark the sheet gives the mark on a dotted circle, its
Unicode name, the sound it gives and its strokes in order; then one tile per letter it can
take: the combination as a dark model, a light one to trace and a blank cell, with the
letter's name and the sound under it (נָ nun · nā; ข่ kho khai (egg) · kh-, low tone; ἅ alpha +
rough breathing (dasia) · ha (high pitch)). Each mark ends with a copy line: up to four words from the
file's founding texts that carry it (for Tibetan, syllables), or a line of the drill when no
founding-text word does (Syriac, Coptic and the kana copy lines are written without marks).
Hebrew, Arabic, Persian, Latin and Old English draw on vocalised copies of their passages
(Genesis 1:1 pointed, the basmala with its harakat, canō Trōiae ...).

The font check is a guarantee about the pinned font files, not about whichever locally
installed fallback a browser happens to choose for a standalone sheet. To print the marks
in the checked faces, first fetch them and build with `site --fonts`: that command verifies
their SHA-256 digests, copies them beside the pages and adds each page's `@font-face` rules.
The plain `sheets` output deliberately does not claim that an unbundled browser used the
checked file.

**Font check.** Every combination is printed in a named Noto face (first in the sheet's font
stack) and checked in that face at the sheet's print size: Noto Serif Hebrew, Noto Naskh
Arabic, Noto Sans Syriac, Noto Serif Devanagari, Bengali, Tamil, Thai and Tibetan, Noto Serif
(Greek, Cyrillic, Latin, Old English), Noto Sans Coptic and Noto Serif JP, fetched from pinned
commits of the Noto repositories and verified by SHA-256. `fontcheck` shapes each combination
with the face's own tables (its GSUB default features, then GPOS mark attachment) and lists
any it cannot draw: a missing glyph, or a mark with no anchor or ligature for that letter,
which would print in the wrong place. It then measures the ink from the glyph outlines and
places it in the 14 mm writing cell as a browser does, and lists any combination whose ink
runs out of the cell. Each sheet is set at the largest size at which every combination stays
at least 0.3 mm inside the cell: 30 pt (Hebrew, Greek, Coptic, Latin, Old English, kana), 28
(Tamil, Cyrillic), 26 (Persian, Bengali), 24 (Devanagari, Thai), 22 (Arabic, Syriac) and 16
(Tibetan, whose stacks are tall). At those sizes the faces draw all 2,809 combinations; the
result is in `src/hand_script/data/marks_rendering.json` and at the foot of each sheet, which
lists by name and marks in red any combination a face cannot draw. On a sample of combinations
in ten of the eleven faces, its ink measurements agree with Chromium's to within 0.015 em.
`tests/test_marks.py` fails when the data changes without a new check (`--check-fonts
--write`), reruns the check when the faces are present (`$HAND_SCRIPT_FONTS` or `fonts/`,
git-ignored), and tests the reader on a font built in the test: precomposed, ligature,
contextual anchor, missing glyph, unanchored mark and overflow.

## Glyph check: every glyph on every sheet draws

```bash
.venv/bin/hand-script glyphs                 # every page at A4 and US Letter; exit 1 if a glyph is undrawable
.venv/bin/hand-script glyphs --write         # and write docs/GLYPHS.md
.venv/bin/hand-script fonts                  # the registered faces, their versions and licences
.venv/bin/hand-script fonts --fetch          # download them into fonts/ (pinned, SHA-256 verified)
.venv/bin/hand-script fonts --coverage       # check the recorded coverage against the files
```

A browser draws each character cluster (a letter and its marks) in the first family of its
font stack that has it, and otherwise falls back to some system face or a missing-glyph box.
`glyphs` reads every page the way a browser does: all the pages of `hand-script site` (each
workbook at its own paper), the index, and the pages made from the practice log, at A4 and at
US Letter. The CSS cascade includes the browser's own `monospace` for `code`. Each
cluster must be drawn whole by a face of the font registry (`fonts.json`) named in its stack.
Those are all Noto faces under the SIL Open Font License 1.1, which lets the repository bundle
and redistribute them with the sheets. The check reads the registry's recorded coverage, so it
needs no font files; `fonts --coverage` checks that record against the files.

The first run found some 2,000 character-and-stack pairs that fell through to system fonts:

- the Greek, Cyrillic, Latin and Old English stacks named only Palatino and Times;
- the Latin hand stacks named fonts few systems have;
- the Japanese, Chinese and Korean stacks named only the full CJK families, not the subset
  faces;
- Latin digits and punctuation on the numerals and joining sheets fell through in the
  Arabic, Persian, Syriac, Armenian, Georgian, Ethiopic, Cherokee, Coptic, Hebrew, Thai,
  runic and Ogham stacks;
- Tifinagh had no face at all;
- `code`, the stroke numbers, the family trees' labels and the site index used bare system
  stacks;
- Chinese financial numerals (贰 陆) were missing from the Japanese face.

Each stack now ends in a registered face: Noto Serif after every script stack, Noto Serif
JP / SC / KR beside the CJK names, Noto Sans Mono for `code` (`paper.MONO_RULE` on every
page), Noto Sans for the SVG labels and the index, and Noto Sans Tifinagh, Symbols 2 and
Glagolitic (for the Glagolitic letters the Cyrillic formation notes name) in the fallback
list. Nothing is left undrawable: `docs/GLYPHS.md` lists the faces with their
licences, and per script the pages, the distinct clusters and the faces that draw them.
Rendering the committed sheets in Chromium with the registry faces installed confirms it: the
only other fonts it used were the system faces that the stacks themselves name (Liberation for
Arial, Times and Liberation Mono; DejaVu where the Armenian and Georgian stacks name it).
`tests/test_glyphs.py` runs the check on every page, so a new script or sheet cannot ship
with a glyph no registered face draws.

## Static site of every sheet

```bash
# Every sheet in one folder with a searchable index (default folder: site/, git-ignored)
.venv/bin/hand-script site --out site
.venv/bin/hand-script site --out site --date 2026-12-01
.venv/bin/hand-script site --out site --zip hand-script-site.zip
# Existing archives are preserved unless --overwrite is explicitly supplied.
# `site` also writes site-manifest.json (SHA-256 of every other file); check a folder built into
# an empty OUT (a later build leaves earlier dated pages behind, which are reported as unlisted),
# such as an unzipped copy on a USB stick, with no network. Exit status 1 on any problem; --json for data.
rm -rf site && .venv/bin/hand-script site --out site --date 2026-12-01
.venv/bin/hand-script verify-site site
.venv/bin/hand-script verify-site site --json
# One 1080 x 1350 PNG practice-sheet still per complete script, plus stills-manifest.json
# (script, source, sha256); needs playwright, Chromium (HAND_SCRIPT_CHROMIUM) and the faces
# from `hand-script fonts --fetch`
.venv/bin/hand-script stills --out stills
# Read-only check of the PUBLISHED site (GET requests only, sequential, bounded): fetches
# site-manifest.json and every listed file, compares them with that manifest and with a fresh
# local build for the same date, and reports anything missing, changed or behind main. It never
# publishes or dispatches anything.
.venv/bin/hand-script verify-site --url https://OWNER.github.io/hand-script/
# The same, with the registered faces bundled so every page draws alike on any machine
.venv/bin/hand-script fonts --fetch                    # once: the faces into fonts/
.venv/bin/hand-script site --out site --fonts          # or --font-dir DIR, or $HAND_SCRIPT_FONTS
```

`site` writes, flat into one folder, every page the other commands make from the data:
the letter, line-copy, forms, family-tree, joining, marks and numerals/punctuation/dates sheets, answer key and self-assessment rubric of every alphabet data file, its vocabulary list and self-test, its reading passages, its confusable-letter tell-apart, minimal-pairs and (unweighted) review sheets, both
workbooks (A4 and US Letter) of every file, one daily copy-and-translate page per file
(the daily pages for the days from `--date` through one full rotation of the scripts),
the exemplar glyph sheet of every writing system in `scripts.json`, the Latin hand
sheets, one concept sheet per concept group, the "do not confuse" sheet, the atlas, the
opening-passages sheet and the 12-week plan starting at `--date`, and one printable
contents page per script (`contents-<id>.html`). `index.html` opens with a *Find a
sheet* list that names every page exactly once, each tagged with its scripts, the letters
it covers, its exercise type and its stage in the 12-week plan, and filtered by four
controls: script, letter (typed as the letter, its name or its transliteration, e.g. *ж*,
*alef*, *ka*), exercise type (copy letters, letter forms, copy lines, joined writing, marks above and below,
numerals and punctuation, copy and translate, vocabulary, recall test, reading, look-alikes,
answer key, self-assessment, workbook, reference, plan, contents) and plan stage (weeks
1-3 letter groups, week 4 passages, the day-7 checkpoint, spaced review after week 4,
or any time). The filters also read the address, so `index.html#script=greek&stage=review`
opens filtered. Below it the pages are listed by script and by kind of sheet, and a box
filters everything by script name or title (e.g. *runes*, *Bangla*, *kana*). The tags
come from the same data as the sheets: a letter, answer-key, workbook or family-tree sheet
covers its script's whole inventory; any other sheet covers the inventory letters that
occur in the script text it is built from (passages, forms, joins, mark bases, numerals and marks,
confusable sets, exemplar glyphs, hand letters); a reference page covers none. Each
script's contents page lists every page filed under it once, with its exercise, stage
and letters, set for the chosen paper. Each page carries an *Index* link and a *Print*
button in its top-right corner; both are hidden in print, so the printout is that of
the command that makes the page. The packet and the progress report are left out,
because they are built from the practice log, which `site` never reads.

The site needs no server and no network: the pages and the index carry their CSS and
the search script inline, and every link is to a file in the same folder. To use it,
open `site/index.html` in a browser (double-click it, or `open site/index.html` on macOS,
`xdg-open site/index.html` on Linux). The output depends only on the data and `--date`
(default today), so two builds with the same date are byte-identical. To put it on the
web, and to attach the release candidate to a release, see [docs/LAUNCH.md](docs/LAUNCH.md):
a manual-only Pages workflow (`.github/workflows/pages.yml`) is included, and the owner
turns it on.

### Bundled fonts (`--fonts`)

The pages name the Noto faces of the font registry (see *Glyph check*), but a machine
without them draws the text in whatever it has, and most machines have no Tibetan,
Ethiopic, Ogham, Runic, Coptic or Tifinagh face. With `--fonts`, `site` makes the folder
carry its faces:

- it reads the families each page's CSS names (style blocks, `style` attributes, SVG
  `font-family` attributes and the `font` shorthand) and keeps those in `fonts.json`;
- it checks each of those faces in the font folder (`--font-dir DIR`, else
  `$HAND_SCRIPT_FONTS`, else `fonts/`, where `hand-script fonts --fetch` puts them)
  against the SHA-256 that `fonts.json` pins; if one is missing or differs it writes
  nothing, names the files and `hand-script fonts --fetch`, and exits 1;
- it copies the faces into `<out>/fonts/` with `fonts/OFL.txt`: for each licence, the
  faces under it and the licence text, the LICENSE file at the face's pinned
  `license_url` (committed in `src/hand_script/data/licenses/`, listed with its source
  and SHA-256 in `font_licenses.json`);
- every page, the index included, gets one `@font-face` rule per registered family its
  CSS names, with a relative source (`url(fonts/NotoSerifTibetan-Regular.ttf)`), so the
  site still needs no server and no network, and can be copied or zipped as one folder.

All the faces are under the SIL Open Font License 1.1, which allows bundling them with
the sheets (not selling them alone); `OFL.txt` travels with them as the licence requires.
The faces add some 30 MB (most of it the three CJK faces). Two builds with the same
`--date` and the same faces are byte-identical, and without `--fonts` the output is
exactly what it was before the option existed. `tests/test_site_fonts.py` checks this
with small stand-in files and a fixture registry, so it needs no network.
## Numerals, punctuation and dates

```bash
.venv/bin/hand-script conventions hebrew          # signs, composition, worked examples, marks, dates
.venv/bin/hand-script conventions --json          # the whole registry
.venv/bin/hand-script sheets hebrew --out sheets  # includes sheets/hebrew-conventions.html
```

The `<id>-conventions.html` sheet prints each numeral system's signs, with their values and a
cell to copy each one, then the rule for composing numbers and the worked examples
(ט״ו = 9 + 6 = 15, ፳፻፳፮ = 20 × 100 + 26 = 2026), each on a ruled line. After that come
the punctuation marks with their Unicode names and uses, the spacing conventions, and the
date conventions with examples (1 декабря 2026 г.; 令和8年12月1日; ๑ ธันวาคม ๒๕๖๙). The
sources close the sheet. Only forms the cited grammars and standards confirm are listed.
Where a manuscript convention varies, the sheet says so rather than guess: for example,
where the Church Slavonic titlo sits, or Coptic 900.

## Progress report

```bash
# Print the report and write reports/practice-report-YYYY-MM-DD.html (git-ignored)
.venv/bin/hand-script report
.venv/bin/hand-script report --file data/practice-log.jsonl --date 2026-11-30 -o report.html
.venv/bin/hand-script report --focus 3 --json
```

`--json` prints one UTF-8 JSON document with sorted keys and a `schema` integer (1); `log summary`, `next`, `today`, `plan`, `doctor`, `check-log` and `review` follow the same shape.

`report` only reads the log (`--file`, then `$HAND_SCRIPT_LOG`, then
`data/practice-log.jsonl`). It never appends to the log, never creates it, and refuses an
output path that is the log itself. It works on an empty or missing log. Entries dated
after `--date` are ignored, so a past date shows the log as it stood then. The page shows:

- current and longest streak, today's minutes against the 10-minute daily minimum;
- per script: sittings, minutes, estimated pages, days, and when it was last practised.
  The scripts listed are every alphabet data file plus anything in the log;
- the scripts not practised in the last 14 days (never-practised scripts included);
- the latest self-assessment of each scored script: its date, each criterion's score,
  the mean and its change against the scored sitting before, and the criteria at 1 or
  below (see *Self-assessment rubrics*);
- a suggested next week (Monday to Sunday). It alternates the `--focus` least-practised
  scripts (default 2, the conservative concurrency cap): fewest minutes first, then the
  longest gap. Each day is set at the larger of the daily minimum and the recent daily
  average, rounded up to 5 minutes. Sunday reviews them all. A day's activity names the
  criteria its script last scored 1 or below on ("work on slant").

Pages are estimates from what the log records, at the capacity of the printed sheets: 17
ruled lines per A4 copy page (273 mm ÷ 16 mm lines) plus 190 letter cells per A4 letter
page (19 rows of 10 written cells).

## What to learn next

```bash
.venv/bin/hand-script next                       # today, from data/practice-log.jsonl
.venv/bin/hand-script next --date 2026-12-01 --track typological-distance -o next.html
```

Read-only over the log (`--file`, then `$HAND_SCRIPT_LOG`, then
`data/practice-log.jsonl`; a missing log is an empty one) and the sequencing
tracks in `scripts.json`. It prints one page with three things:

- **Start.** The first script on the track not yet in the log, with its first
  letter group, if `check-interference` passes for it together with the scripts
  in progress (no shared look-alike group, no two RTL abjads, at most `--cap`).
  Otherwise the warnings are printed and the next letter group of the
  least-practised script in progress is named. Letter groups follow `plan`: the
  letters in thirds, six practice days each, then six days of passages; after 24
  distinct practice days a script is stabilized and only reviewed. A script not
  written for 14 days is paused and does not count against the cap.
- **Review today.** A script is due again 1, 3, 7, 14, 30 and then every 60 days
  after its 1st, 2nd, 3rd ... distinct practice day. Expanding intervals are the
  principle of graduated-interval recall (P. Pimsleur, "A Memory Schedule", *The
  Modern Language Journal* 51(2), 1967, 73-75); the day values are this project's
  heuristic, starting from the daily page's 1-3-7 recall. Most overdue first,
  with the letter groups met so far to write from memory. A script whose latest
  self-assessment scores any criterion 1 or below is due today whatever its
  interval, with those criteria to rework, until a better score is logged; the
  same criteria are named beside its next letter group.
- **Look-alikes.** The high- and medium-risk pairs from `lookalikes.json` among
  Latin, the script to start, the scripts in progress and those due, high risk
  first, at most 12 (the rest are on `do-not-confuse`).

Log entries may name a data file (`hiragana`) or a typology id (`kana`); Latin
and Old English are the baseline and never scheduled; unknown names are listed
and ignored. `-o` writes the page as HTML and refuses the log's own path.

## Today's page

```bash
# Today's practice and its answer key, from the plan, the review queue and the log
.venv/bin/hand-script today                                   # writes reports/today-DATE.html
.venv/bin/hand-script today --start 2026-12-07 --date 2026-12-10 --paper letter -o today.html
```

One command reads the three things the other commands make and prints one page, with the
answer key on a second page (A4, or US Letter with `--paper letter`):

- **New letters**, from the 12-week plan (`plan`, built from `--start`, `--track`,
  `--stage` and `--cap`; `--start` defaults to the first logged day). The plan's days in
  order are the lessons: each copy day with its letters or passage, and each day-7
  checkpoint. One lesson is done per practice day, a date from the start up to yesterday
  with any sitting logged, so a missed day rolls forward: its lesson waits for the next
  day you practise, and the page says how many days the work is behind the plan's
  calendar. After 14 days or more without practice the page says so and asks for the
  review first; nothing is skipped. A plan script the log shows stabilized before the
  plan began (24 practice days) is finished: its lessons are left out and it comes back
  only in review. When every lesson is done, the plan is finished and the page is review
  and a copy line only.
- **Review due**, from the spaced-review schedule of `next`: the scripts due, most
  overdue first (at most 4 on the page; the rest are counted), each with 4 letters from
  the letter groups it has met, to write from name and sound, and any rubric criteria to
  rework.
- **Copy and translate**: a founding-text line of the lesson's script (on a checkpoint,
  the week's first script), to copy, trace, write and translate.

The key gives the lesson's letter names, the forms of every review letter, and the
line's transliteration, translation, word-for-word gloss and edition. Only log entries
dated before the day are read, so logging today's sitting does not change today's page:
running it twice on the same day gives the same bytes. Like `report` and `next`, it never
writes the log and refuses an output path that is the log.

## Translation practice sheets

```bash
# Every glossed passage of a script, or one passage, three pages each
.venv/bin/hand-script translate greek -o greek-translate.html
.venv/bin/hand-script translate arabic --passage 1 -o fatiha-1.html
```

Each `copy_lines` entry with a word-for-word gloss (`words`) becomes three pages.
Stage 1 shows the passage and each word over a blank gloss line, then ruled lines
for a free translation. Stage 2 replaces each blank with a first-letter hint
(`wrath (accusative)` → `w____ (a_________)`) and adds a vocabulary box of the
word meanings in alphabetical order, plus the transliteration. Stage 3 is the
answer key: the interlinear gloss, transliteration, translation, source, the
cited edition (or a note that the file records none) and the file's
transliteration standard (`translit_system`). Right-to-left scripts run their
interlinear right to left. Nothing is added to the data: every form and reading
comes from the alphabet data file. `--passage` counts the glossed lines from 1.

## Transliteration both ways

```bash
.venv/bin/hand-script transliterate devanagari -o devanagari-translit.html
.venv/bin/hand-script transliterate hangul --grade 2 --paper letter -o hangul-g2.html
.venv/bin/hand-script transliterate all --out transliteration   # one sheet per script
```

Graded drills from each script's founding-text word lists, in both directions. They use
one cited romanisation standard per script: the file's own (`translit_system`). Where the
file's letter table describes a value rather than giving one, a single value is fixed and
cited:

- Arabic: DIN 31635, letter by letter on the unvowelled text.
- Hebrew: SBL academic style, with ש as *š* and the final forms.
- Korean: the Revised Romanization's letter-by-letter transliteration (art. 8).

Each sheet has three parts, each starting on a new page:

- **A.** Script to Latin letters.
- **B.** Latin letters back to the script, each with its meaning.
- **C.** The whole passages, both ways.

Every prompt has a ruled answer line, and the answer key follows on pages of its own.
Grades follow the study plan (`plan.py`): grades 1-3 are its three letter groups in
data-file order, and grade 4 adds the supplement letters and the passages. A word sits at
the grade of the latest letter in it, and a vowel sign counts as its vowel letter.
`--grade N` prints only what the letters introduced so far can write.

The engine depends on the script:

- **Letter tables, with each standard's context rules:**
  - ALA-LC Greek: *n* for γ before velars, *u* in diphthongs, initial *rh*, final ς.
  - Hebrew final letters.
  - The Persian *mī-* hyphen.
  - The Hepburn apostrophe after *n*.
- **Abugidas** (IAST and ISO 15919): the inherent *a*, vowel signs, virama, and the
  ISO 15919 colon where letters would otherwise merge (*ka:i* against *kai*).
- **Hangul:** the RR transliteration, with a hyphen for a silent ㅇ.
- **Hanzi, Kangxi radicals, Thai and Tibetan:** pinyin, RTGS and Wylie, taken unit by
  unit from each copy line's own transliteration. The way back is keyed by reading and
  meaning, since pinyin alone does not decide 知 against 之.

The round trip is tested: every word drilled back and every whole passage returns
exactly from its Latin letters. What a standard writes alike is drilled one way only,
and the sheet names it. Examples are Arabic hamza seats (all *ʾ*), を against お (both
*o*), and Armenian և against եւ.

Seven files' passages come out identical to the transliteration their editors gave:
Devanagari, Tamil, Georgian, Coptic, the runes, Phoenician and Cherokee.

## Vocabulary from the founding texts

```bash
# Word list, fold-over self-test, or the vocabulary as JSON
.venv/bin/hand-script vocab greek -o greek-vocabulary.html
.venv/bin/hand-script vocab hebrew --test -o hebrew-vocab-test.html
.venv/bin/hand-script vocab cyrillic --json
```

The words are the word-for-word glosses (`words`) of the file's `copy_lines`; nothing
is added. Two forms are one word when they are equal after Unicode Normalization Form
C (UAX #15) and full case folding (Unicode Standard §3.13), so `Μῆνιν` and `μῆνιν`
are one word and the unaccented `μηνιν` is another. The word list gives each word in
order of first use with every gloss it carries, its root and the passage lines it
occurs in (`(x2)` when it occurs twice in a line), then the lines themselves with
transliteration, translation and cited edition, the file's transliteration standard
and the normalization used. A root is printed only where `lexical_network.json` has
the same form, in the script and language the file is mapped to
(`vocabulary.LEXICAL_SOURCES`), linked to a `root` node by a `cognate` edge (or to a
base by a `word_formation` edge): Russian `имя` → `*h₁nómn̥`, Old English `Fæder` →
`*ph₂tḗr`. A `comparison` edge is not a root (`知` is compared with `*ǵneh₃-`, not
derived from it), and a word with no such link shows a dash. The self-test has two
parts, word to meaning and meaning to word, with the answers in a right-hand column
to fold under along the dashed line. Both sheets are in the static site
(`<id>-vocabulary.html`, `<id>-vocab-test.html`).

## Reading passages

```bash
.venv/bin/hand-script reading hebrew -o hebrew-reading.html      # one script's reading sheet
.venv/bin/hand-script reading all --out reading --paper letter   # every script, US Letter
.venv/bin/hand-script reading coptic --json                      # the passages, graded, as JSON
.venv/bin/hand-script reading --check                            # every word listed or flagged
```

Every alphabet data file with a founding-text word list has two or three short passages to
read in `reading_passages.json`, 60 in all. They continue or sit beside the file's own copy
lines: Genesis 1:3 in Hebrew, Syriac, Armenian and Ge'ez; the Lord's Prayer in Ge'ez, Russian, Syriac, Cherokee and Old English; John 1:2-3 in Sahidic Coptic and John 1:2
in the Peshitta; Odyssey 1.2 and Iliad 1.7; the rest of Analects 1.1 and Daodejing 1; Rigveda 1.1.2;
Kuṟaḷ 2 and 392; more of the Ramkhamhaeng inscription, the Hunminjeongeum preface, Rustaveli's
first stanza, the Ahiram sarcophagus and Beowulf; and texts new to the
file where its own are used up: Quran 112, the Lindholm and Kjølevik runes, the St Dogmaels and
Rathcroghan oghams, the Kokinshū kana preface and the opening of the Hōjōki. Each records its
source, the edition it follows and why it is in the public domain.

The reading sheet (`<id>-reading.html`, in the static site) prints each passage with:

- the passage in the script;
- a transliteration line, in the style of the file's copy lines;
- the word-by-word gloss, each word over its meaning, read right to left for Arabic, Hebrew,
  Persian, Syriac and Phoenician;
- a plain translation;
- the source, edition and public-domain note.

A word is in the script's word list (`hand-script vocab`, the words of its copy lines,
compared after NFC and full case folding) or it is flagged `new` in the data and printed
with a dashed underline and *new word* under its gloss. `reading --check` and
`tests/test_reading.py` hold the flags exact: no listed word is flagged and no unlisted word
goes unflagged. The passage must be spelled by its words, one per word where the script
divides words, and every character must be on the letter sheet or listed punctuation, except
inside a new word: a kanji past the hundred on the Hanzi sheet, a kana with a voicing mark,
the Devanagari candrabindu. The sheet lists those characters under the passage.

Passages are graded by the study plan's stages. Ordered by the share of their words that are
new (then by length), the first is read in week 4, the passages week, beside the word list;
the others are read in spaced review after it. Each passage is headed with its stage and how
many of its words are in the word list.

## Confusable letters

```bash
.venv/bin/hand-script confusables katakana                      # the sets, as text
.venv/bin/hand-script confusables katakana --json
.venv/bin/hand-script confusables arabic --sheet tell-apart -o arabic-confusables.html
.venv/bin/hand-script confusables arabic --sheet minimal-pairs -o arabic-minimal-pairs.html
# Log a mix-up as you practise, then print a review pack weighted by the log
.venv/bin/hand-script log add katakana --minutes 10 --confused シ/ツ --confused ソ/ン
.venv/bin/hand-script confusables katakana --sheet review --date 2026-12-01 --sets 6 -o review.html
```

A confusable set is two or more letters of one data file that a learner mixes up. The
sets come from four places, and every sheet says which:

- **Taught as look-alikes** (`confusables.json`): what tells the letters apart and the
  cited work whose letter table teaches them (Pratico & Van Pelt for Hebrew, *Alif Baa*
  for Arabic, Haas for Thai, Heisig for the kana ...). Where the data file's formation
  note records the feature (the gap in ה, the notch in ต, the pointed bowl of ƿ, the dot
  of ܕ / ܪ), the set's note agrees with it.
- **Computed from the stroke paths** (kana, Hangul, Hebrew, Arabic, Persian, Syriac): every letter is resampled to 32
  points spaced evenly along its strokes on the 100 x 100 grid, and two letters are a
  pair when the symmetric chamfer distance between the point sets is at most 4 grid
  units, or at most 1 after one is mirrored (ㅏ / ㅓ, ㅗ / ㅜ). Without being told, it
  finds る / ろ, ぬ / め, は / ほ, ソ / ン and ク / タ, and adds pairs no book lists here (フ / ワ,
  ㅐ / ㅒ).
- **Computed from Unicode decomposition**: one letter is the other plus combining marks
  (е / ё, и / й, ড / ড়, ا / أ).
- **Computed from stroke counts**: Ogham letters of one aicme whose counts differ by one.

A computed pair that a cited set already holds is not repeated; the set lists it as
evidence. Georgian has no checked teaching table, so its sets (დ / ღ, მ / ძ, თ / ო) are
computed from its stroke paths at a limit of 2, calibrated for letters on writing lines. Cherokee has no set: no
stroke data, no sign differing by a mark, and no checked teaching table; its sheets say so.

Three sheets per script, all in the static site:

- **Tell apart** (`<id>-confusables.html`): each set with its letters large, name and
  sound, what tells them apart and the source, then a practice row per letter.
- **Minimal pairs** (`<id>-minimal-pairs.html`): A, every pair of letters in a set, to
  circle the one named; B, words from the founding-text passages beside the same word
  with one confusable letter swapped (Hangul letters are swapped inside the syllable
  block), to pick the real word and copy it. Answers and sources on the last page.
- **Review pack** (`<id>-confusables-review.html`): for each chosen set, a reading drill
  (letters to name) and a writing drill (names to write), answers on the last page. Log
  entries may carry `confused`, pairs such as `"シ/ツ"` from `log add --confused`; each
  logged confusion up to `--date` adds to the weight of the set holding both letters
  (twice if it is under 30 days old), the heaviest `--sets` sets (default 8) come first
  with the longest drills, and a logged pair in no set becomes a set of its own. A log
  entry counts when it names the file, or its alias when the alias has no file of its
  own (`kana` for hiragana and katakana). The command only reads the log and refuses an
  output path that is the log. The site's copy reads no log, so it is unweighted.

The drill order comes from SHA-256 of the script, the date and the set, so the same log
and date give the same pack.

## Daily copy-and-translate page

```bash
# Today's page (stdout), a given day, or a week of pages in one printable file
.venv/bin/hand-script daily -o daily.html
.venv/bin/hand-script daily --date 2026-12-01 -o daily.html
.venv/bin/hand-script daily --date 2026-12-01 --days 7 -o week.html
```

Each day is one A4 page. Day `n` counts days since 2026-01-01; the script is
`n mod S` through the alphabet data files that have `copy_lines` (in id order),
and each time the rotation returns to a script it moves to the next passage in
that script's pool: its `copy_lines`, then the matching `passages` from
`lexical_network.json` (case-insensitive duplicates skipped). The page shows the
passage dark, then as a light trace line, then four blank ruled lines. Three
recall prompts come from the passages of 1, 3 and 7 days earlier; the prompt
kind rotates (write the line from its English gloss, translate the line, or
write it from its transliteration). Below a fold line, the answer side gives
today's transliteration and gloss and the three recall answers. Every
`copy_lines` entry carries a `translit` field for this; a new data file without
one still renders, with a note in place of the transliteration.

New script = new JSON file in `src/hand_script/data/` following
`docs/alphabet-data-schema.md` (a `letters` table whose letters each carry a
`translit` and a `formation` note, a `direction` of `ltr` / `rtl`, a
`translit_system`, a `word_division`, `copy_lines` with word-for-word `words`, and
optionally a `supplement` table printed under its own heading); it is picked up by `sheets all` / `packet all`
automatically. An optional `forms` table (`{"title", "edition", "sections":
[{"title", "items": [{"form", "name", "sound"}]}]}`) adds a forms sheet and the
packet's forms recall drill. Note the two log tools differ by design: `log add` / `log summary`
is the append-only sitting log above, while `check-log` validates a JSONL log in
the Notebook Practice Protocol format (`notebook.py`). `log streak` reports the
rhythm of the log: the current and longest run of consecutive practice days, the
days practised in the last 7 and 28, and the gap since the last entry.

## 12-week study plan

```bash
# Wall chart + 12 weekly pages (13 A4 pages), and a one-line-per-week summary
.venv/bin/hand-script plan --start 2027-01-04 -o plan.html
.venv/bin/hand-script plan --start 2027-01-04 --track kanji-first-stack --stage graduate -o plan.html
.venv/bin/hand-script plan --start 2027-01-04 --stage all --json
```

Everything follows from the start date, the track (`--track`, default
`greek-first-protocol`), the reading stage (`--stage`, default `undergraduate`, or
`all`) and the concurrency cap (`--cap`, default 2):

- **Scripts.** The track's scripts are taken in order. Latin is the baseline the
  learner already writes. A track script with no alphabet data file would be
  listed but not scheduled; since issue #96 every track script has one. Kana uses `hiragana.json`, kanji uses
  `kangxi-radicals.json` and runic uses `elder-futhark.json`. A script is active for 4
  weeks: weeks 1-3 copy its letters a third at a time, and week 4 copies its
  passages and recalls the whole inventory. After that it moves to review. A script
  starts at the head of a week only when `check-interference` passes for it with the
  scripts still active: no shared look-alike group, no two RTL abjads, and no more
  than the cap. Otherwise it waits, and the scripts behind it wait too, so the track
  order is kept. The page prints the warning that held it back. `brahmic-branch` runs
  one script at a time, as its track description says. Scripts not reached by
  week 12 are listed as next.
- **Days.** Days 1-6 are copy days. The active scripts take turns, 15 minutes
  each, and once a script is in review it gets a 5-minute copy line. Day 7 is the
  checkpoint: write the week's letters from memory, or in a script's last active
  week its whole inventory. The checkpoint also runs `check-interference` before the
  next script starts, asks for a paragraph on each reading as it finishes, and
  runs `hand-script report` in weeks 4, 8 and 12.
- **Readings.** The stage's canon works, writing-systems works first (then
  foundations, historical, typology, phonology, morphology, syntax, semantics,
  pragmatics, sociolinguistics, cognitive), are spread evenly over the 12 weeks.
  Each is cited with its edition. Each week page also cites the passage editions
  and, for each script, the Unicode code chart and paper exemplar from
  `study_resources.json`.

The plan never reads or writes the practice log.

## Cross-script layer: founding texts, roots, resources, look-alikes

This layer serves the owner's aim of learning the scripts *simultaneously, to stack them*.
Each language is tied to a founding text. Roots and stems are taught together, one concept
at a time across every script. Look-alike letters are drilled where scripts meet.

```bash
# Founding text per language pathway: edition, public-domain status, glossed opening
.venv/bin/hand-script founding-texts --language ancient-greek
.venv/bin/hand-script founding-texts --unverified      # what still needs checking
.venv/bin/hand-script founding --audit                 # exit 1 on a pathway with no founding text; status of every pathway: edition, verification, passage
.venv/bin/hand-script founding --audit --json --strict # machine-readable; exit 1 on a gap, and under --strict while any entry needs verification
.venv/bin/hand-script founding --language latin        # one language, as founding-texts

# One concept across all scripts (25 concept groups)
.venv/bin/hand-script concept                          # list the groups
.venv/bin/hand-script concept water                    # forms grouped by script, with relation to the root
.venv/bin/hand-script concept-sheet water -o sheets/water.concept.html
.venv/bin/hand-script concept-sheet --script greek -o greek-roots.html  # one script: passage, roots, words

# One digital exemplar and one paper source per script
.venv/bin/hand-script resources                        # all 23 scripts
.venv/bin/hand-script resources persian                # alphabet-file aliases resolve
.venv/bin/hand-script resources --check                # every script paired, every sheet present

# Look-alike letters across script pairs, and the printable "do not confuse" sheet
.venv/bin/hand-script lookalikes greek cyrillic --risk high
.venv/bin/hand-script check-interference latin kana kanji   # now lists look-alikes to drill
.venv/bin/hand-script do-not-confuse latin greek cyrillic -o sheets/do-not-confuse.html
.venv/bin/hand-script compare greek cyrillic              # typology, interference, look-alikes, shared concepts
.venv/bin/hand-script compare greek cyrillic --out compare.html --paper letter
.venv/bin/hand-script compare greek cyrillic --json
```

Relation discipline carries through: in a concept view, `cognate` means inherited from the
root, `borrowing` means taken from another language (Finnish *kuningas* ← Germanic,
Swahili *saba* ← Arabic), and `comparison` means the same meaning with no shared origin
(*\*septḿ̥* vs. Semitic *\*šabʕ-*). Founding-text passages are marked `certain` only when
the text, transliteration, and word gloss are well established. The rest are flagged
`needs-verification` and say what to check: Classical Malay, Swahili, and Nahuatl
carry no passage until one can be confirmed from a facsimile.

### Blank ruled paper

`hand-script paper SCRIPT [--lines N] [--paper a4|letter] [-o FILE]` writes one printable
page of empty ruled lines in the ruling geometry `scripts.json` records for the script
(`four-line`, `abjad-rtl`, `head-line`, `square-grid`): the same guide lines the practice
sheets draw, with nothing to trace. Use it for free writing, such as a diary line or a
word from the log. The default is a full page (14 lines at A4 and 12 at US Letter; 12 and 11
for `square-grid`); `--lines N` asks for fewer, and more than fit exits 2. A
right-to-left script gets a right-to-left page (`<html dir="rtl">`). The page is
byte-deterministic and passes `paper.audit` at both papers.

```bash
.venv/bin/hand-script paper hebrew -o paper-hebrew.html
.venv/bin/hand-script paper devanagari --lines 8 --paper letter
```

### One-page cheat sheet

`hand-script cheatsheet SCRIPT [--paper a4|letter] [-o FILE]` writes one page to keep
beside the paper, for any of the 28 alphabet data files, from data the repository already
holds: the letters (name, transliteration under the standard the file names, and a stroke
count where the file has stroke data or a `strokes` value), the joining summary of
`joining.json`, the numeral signs of `writing_conventions.json` and the confusable sets of
`confusables.json`, with the sources the data files cite. A script with more than 60
letters (Cherokee, Hanzi, the Kangxi radicals) prints the first 60 and says how many it
omits and that `hand-script cards SCRIPT` prints every letter. A section with no data says
so. `site` writes the page as `ID-cheatsheet.html` for every script, so it is in the index,
the contents pages and the site manifest (`verify-site`). The pages are byte-deterministic
and pass `paper.audit` at both papers.

```bash
.venv/bin/hand-script cheatsheet greek -o cheatsheet-greek.html
.venv/bin/hand-script cheatsheet arabic --paper letter
```

### Letter flashcards

`hand-script cards SCRIPT [--paper a4|letter] [-o FILE]` writes cut-out flashcards from an
alphabet data file's letter table (all 28 files): the front is the letter (capital and
small form where the script has both), the back its name, transliteration, sound and
formation note as the file records them, so nothing new needs citing. A page holds 8
cards (2 columns, 4 rows); fronts and backs alternate page by page. Print duplex, flipping
on the long edge: the back columns are mirrored so each back sits behind its front. A
right-to-left script (Arabic, Hebrew, Persian, Phoenician, Syriac) fills each front row
from the right. The pages are byte-deterministic and pass `paper.audit` at both papers.

```bash
.venv/bin/hand-script cards hebrew -o cards-hebrew.html
.venv/bin/hand-script cards greek --paper letter
```

## Quickstart

Handed a wheel instead of a checkout? Follow
[Installing a release](docs/INSTALLING-A-RELEASE.md): offline, no package index.

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e ".[dev]"

# Entry points: installed console script, or the equivalent module form
.venv/bin/hand-script --help
.venv/bin/hand-script --version
.venv/bin/hand-script doctor       # preflight registries, output, and optional fonts
.venv/bin/python -m hand_script --version

# Verify manifest and SHA-256 digests of preserved Space files
.venv/bin/hand-script manifest --repo-root .

# List writing systems or inspect a sequencing track
.venv/bin/hand-script scripts
.venv/bin/hand-script scripts --track kanji-first-stack

# Check concurrent script selections for interference
.venv/bin/hand-script check-interference greek cyrillic
.venv/bin/hand-script check-interference hebrew arabic

# Inspect Unicode codepoints and combining marks
.venv/bin/hand-script inspect-text "Μῆνιν שָׁלוֹם पद्" --skip-whitespace

# Query comparative languages, lexical clusters, and linguistics canon
.venv/bin/hand-script languages --status turn6-core
.venv/bin/hand-script network --cluster peace-wholeness
.venv/bin/hand-script canon --subfield writing_systems

# Plan a 20-minute 6-step notebook practice session
.venv/bin/hand-script plan-session arabic --minutes 20 --passage FATIHA.1.1

# Regenerate printable HTML sheets (A4 by default; add --paper letter) and comparative atlas
.venv/bin/hand-script glyph-sheet greek -o sheets/greek_alphabet.glyph.html
.venv/bin/hand-script glyph-sheet kanji -o sheets/kanji_radicals.glyph.html
.venv/bin/hand-script glyph-sheet arabic -o sheets/arabic_abjad.glyph.html
.venv/bin/hand-script glyph-sheet devanagari -o sheets/devanagari_abugida.glyph.html
.venv/bin/hand-script practice-sheet -o sheets/opening_passages.practice.html
.venv/bin/hand-script render-atlas -o sheets/hand_script_atlas.html
.venv/bin/hand-script typology-atlas -o sheets/typology-atlas.html
```

## Self-assessment rubrics

```bash
# One rubric per alphabet data file, committed in sheets/ (<id>-rubric.html)
.venv/bin/hand-script rubric all --out sheets
.venv/bin/hand-script rubric arabic --out sheets --paper letter

# Score a written page against it, 0-3 per criterion, in the practice log
.venv/bin/hand-script log add greek --minutes 15 --score proportion=2 --score slant=1 \
    --score spacing=2 --score stroke-order=3
```

Each rubric is one printable page. A row per criterion says what to look for in that
script, gives the four levels of the scale (0 not yet, 1 emerging, 2 secure, 3
consistent), shows a drawn good and poor example, and has a box for the score:

- **Proportion.** The script's frame: a square cell (Han characters, the Kangxi
  radicals, kana, Hangul), a headline (Devanagari, Bengali, Tibetan), or one body
  height on the baseline (every other script).
- **Slant.** One axis through the page.
- **Spacing.** Even gaps between letters, and between words where the script divides
  them (the scripts written without spaces are scored on even cells only).
- **Stroke order.** The recorded order and direction.
- **Joins.** Only for the scripts `joining.json` covers (Arabic, Persian, Syriac,
  Devanagari, Latin, Italian and Cyrillic cursive, and the Old English insular hand, written apart
  with its ligatures), worded for the joining model.

The examples are generated, not photographed. Where the data file has stroke data
(katakana, hiragana, Hangul, Hebrew, Arabic, Persian, Syriac, Latin, Italian, Old English, Greek, Cyrillic, Armenian, Georgian, Ethiopic, Elder Futhark, Ogham, Coptic, the Hanzi and Kangxi radicals) they are drawn from `stroke_paths`: four letters placed
evenly on guide lines, then the same four scaled out of proportion, sheared to
different slants, or crowded and spread; for stroke order, a letter's numbered
diagram beside the same strokes in reverse order, each run backwards. The other files
have no stroke data, so their letters are drawn from the exemplar glyphs in the sheet's
font with the same distortions, and stroke order shows the letter's recorded formation
and is marked *not yet drawn*. The joins example sets a drill word from `joining.json`
whole beside the same word cut into separate letters (aksharas in Devanagari), so the
joins and the headline break; for Old English, the word evenly spaced letter by letter
beside the same letters crowded together. A tally of six scored sittings closes the page.

`log add --score CRITERION=N` (repeatable) stores the scores in the entry as
`"scores": {"proportion": 2, ...}`; a scored entry needs no minutes. A joins score is
refused for a data file not written joined, and `log.read` rejects an unknown criterion
or a score outside 0-3. `report` shows each script's latest scores and `next` brings a
script with a criterion at 1 or below back for review (see above).

## Mixed-script review pages

```bash
.venv/bin/hand-script review                     # 7 days from today, to stdout
.venv/bin/hand-script review --days 14 --date 2026-12-01 --seed 3 --paper letter -o review.html
.venv/bin/hand-script review --days 3 --date 2026-12-01 --json   # the prompts and answers, no page
```

One page per day of recall prompts. The prompts are drawn from every script that has an
alphabet data file, and the answer key is printed apart, from a new page at the back. Each
day has 15 prompts, weighted toward the two things that go wrong most when scripts are
learned side by side:

- **6 look-alike pairs** from `lookalikes.json`, both scripts with data. They are drawn
  weighted by risk (high 3, medium 2, low 1), with no pair twice in a day. The prompt
  gives each letter's script, case and value. The key gives the two glyphs and the
  registry's note on how to tell them apart.
- **5 joining prompts**, each from a different script of `joining.json`. A prompt is one
  of these:
  - a letter's joined form: the initial, medial or final form of an Arabic, Persian or
    Syriac letter, from its joining class, or the form a Devanagari consonant takes
    before another;
  - a listed ligature, from its parts (lām-alif, क्ष, æ ...);
  - a drill word to copy joined. Its key gives the joins to check, as on the joining
    sheet.
- **4 letters** to write from their name and sound. The 28 data files take turns in a
  seeded order that advances with the calendar, so every script comes up in any seven
  days running.

The page for a date depends only on `--seed` and that date. It is the same in any pack
that contains it, so a pack can be printed again or extended without changing pages
already done. `--days` runs from 1 to 31.

## Typology atlas

```bash
.venv/bin/hand-script typology-atlas -o typology-atlas.html
.venv/bin/hand-script typology-atlas --paper letter -o typology-atlas-letter.html
```

The first page is a matrix of every writing system in the registry (`scripts.json`, 23
systems), one row each and one column per property. Each system then gets its own page
giving every property in full, a worked example of it, and the sources:

| Property | From | Worked example |
| --- | --- | --- |
| Type | `typology`, `encoded_unit` (Daniels & Bright 1996) | the first registry exemplar |
| Direction | `direction` | the first word of the first copy line |
| Vowels | `vowels` | the first `forms` item of a *Vowel…* section; otherwise a vowel letter, a syllable sign, the seven orders, or a copy-line word against its transliteration |
| Case | computed: any letter with an `upper` form; for a one-case table, the file's note on capitals is quoted | the first capital and small pair, or the one form drilled |
| Joining | `joining.json` where it covers the script, else `joining` | the first joining drill and its analysis; else a syllable block or copy-line word |
| Numerals | `writing_conventions.json` | the first numeral example, its value recomputed from the signs |
| Descent | the family tree in `phoenician.json` (after Naveh), else `descent` with its source | the Phoenician letter's descendant; a letter whose formation names its source; a note or copy line naming a script the descent note names (Cherokee's Latin look-alikes, Ogham's bilingual stones); or the k letter of every script from the same ancestor |

Where the data holds no example, the cell says so instead of showing a made-up form: today only the descent of Kanji, Ethiopic, Tifinagh and the runes. The data has no letter-level evidence for these. `typology_atlas.validate` checks that every system has a
`vowels` kind, and that `joining` and `descent` appear in `scripts.json` exactly where the
other data files leave them out. Right-to-left words quoted inside an English line are
isolated with `<bdi>` so the line keeps its order.

## Command reference

`hand-script` is the installed console script; `python -m hand_script` is the
same entry point. Every command accepts `-h` / `--help`. The query and validator
commands also accept `--json`; the render commands write to stdout when
`-o` / `--output` is omitted.

| Command | Purpose | Arguments and options |
| --- | --- | --- |
| `doctor` | Read-only installation preflight: Python/package versions, every shipped registry, temporary output, and optional downloaded fonts | `--output-dir PATH`, `--font-dir PATH`, `--json`; required failures exit 1; missing fonts warn with `hand-script fonts --fetch` |
| `manifest` | Inspect the manifest; with `--repo-root`, verify preserved SHA-256 digests | `--repo-root PATH`, `--json` |
| `scripts` | List writing systems or a sequencing track | `--track ID`, `--json` |
| `check-interference ID...` | Flag lookalike groups and concurrency-cap overruns; list look-alike letters to drill | `--cap N` (default 2), `--json` |
| `inspect-text TEXT` | Show codepoints, categories, and combining marks | `--skip-whitespace`, `--json` |
| `languages` | Query the comparative language map | `--family`, `--tier`, `--script`, `--status`, `--json` |
| `canon` | Query the staged linguistics meta-canon | `--stage`, `--subfield`, `--json` |
| `network` | Query typed lexical and translation edges | `--cluster`, `--relation`, `--json` |
| `plan-session ID` | Build a six-step notebook practice plan | `--minutes N` (6–120, default 20), `--passage REF`, `--json` |
| `check-log FILE` | Validate and summarize a Notebook Protocol JSONL log | `--json`; one `hand-script.practice-session/1` object per line |
| `check-renderings FILE` | Audit rendering records for staleness and export gates | `--sources-json FILE` (`{source_id: sha256}`), `--json`; file is an array of `hand-script.rendering/1` records |
| `glyph-sheet ID` | Render an exemplar glyph sheet | `--boxes N` (default 10), `-o/--output FILE` |
| `practice-sheet` | Render the canonical opening-passage sheet | `--ref REF` (repeatable), `--rows N` (1–5, default 2), `-o/--output FILE` |
| `render-atlas` | Render the standalone comparative atlas | `-o/--output FILE` |
| `confusables ID` | Letters of one script a learner mixes up: list them, or write the tell-apart, minimal-pairs or log-weighted review sheet | `--sheet tell-apart\|minimal-pairs\|review`, `--file LOG`, `--date YYYY-MM-DD`, `--sets N` (default 8), `--json`, `-o/--output FILE` |
| `typology-atlas` | Typology atlas: one-page matrix of every registry writing system, then a page per system with worked examples; with `-o`, the family history pages it links to are written beside it | `-o/--output FILE` |
| `founding-texts` | Founding text, edition, public-domain status, and glossed passage per pathway | `--language ID`, `--unverified`, `--json` |
| `concept [ID]` | List concept groups, or show one concept grouped by script | `--json` |
| `concept-sheet [ID]` | Render one concept across every script with each script's ruling, or with `--script` one script's opening passages and every concept word under its root | `--script ID`, `-o/--output FILE` |
| `conventions [ID]` | Numerals, punctuation and dates for an alphabet data file (all if omitted) | `--json` |
| `resources [ID]` | Digital exemplar, paper source and local printable sheets per script (aliases accepted); `--check` verifies every pairing and sheet | `--json`, `--check`, `--sheets-dir` |
| `lookalikes [ID...]` | Cross-script look-alike letters among the scripts (all if none) | `--risk high\|medium\|low`, `--json` |
| `do-not-confuse [ID...]` | Render the printable look-alike sheet (all scripts if none) | `-o/--output FILE` |
| `compare ID ID...` | Compare two or more scripts side by side (catalog or alphabet-file IDs): typology, ruling, interference warnings, every look-alike pair and the concept clusters that link them; terminal output includes digital and print study sources for each script in selection order, or the printable sheet with ruled trace cells for each look-alike | `--out/-o FILE`, `--paper a4\|letter`, `--json` |
| `paper ID` | Write one page of blank ruled paper in the script's ruling geometry (`four-line`, `abjad-rtl`, `head-line` or `square-grid`, from `scripts.json`), no model text; a right-to-left script gets a right-to-left page; exit 2 on an unknown script or a line count that does not fit one page | `--lines N` (default: a full page), `-o/--output FILE` (default `paper-ID-PAPER.html`), `--paper a4\|letter` |
| `cheatsheet ID` | Write a one-page cheat sheet for an alphabet data file: letter grid (name, transliteration, stroke count), joining summary, numeral signs and confusable sets from existing data, with sources; letters beyond 60 are omitted with the count and the `cards` command named; exit 2 on an unknown script | `-o/--output FILE` (default `cheatsheet-ID-PAPER.html`), `--paper a4\|letter` |
| `cards ID` | Write printable letter flashcards for an alphabet data file: front the letter, back its name, transliteration, sound and formation; 8 per page, fronts and backs alternating with mirrored back columns for a duplex print; exit 2 on an unknown script | `-o/--output FILE` (default `cards-ID-PAPER.html`), `--paper a4\|letter` |
| `hands [ID]` | List the Latin hands, or show one with pen angle, proportions and the ductus of every letter | `--json` |
| `hand-sheet ID\|all` | Write the ruled exemplar sheet(s) for a Latin hand, drawn to its proportions | `--out DIR` (default `sheets`), `--rows N` (default 6; paginated as needed) |
| `rubric ID\|all` | Write the self-assessment rubric(s): criteria, levels, drawn good and poor examples, score boxes and a tally | `--out DIR` (default `sheets`), `--paper a4\|letter` |
| `workbook [ID]` | Write the print-ready workbook (one HTML book per script and paper size) | `--all`, `--paper a4\|letter\|both` (default both), `--out DIR` (default `workbooks`) |
| `site` | Write every sheet, workbook, daily page and reference chart into one folder with a searchable `index.html` | `--out DIR` (default `site`), `--date YYYY-MM-DD` (default today: first daily page and plan start), `--fonts` (bundle the registered faces into `OUT/fonts/` with `OFL.txt` and give every page `@font-face` rules; exit 1 naming `fonts --fetch` if a face is missing or differs), `--font-dir DIR` (default `$HAND_SCRIPT_FONTS` or `fonts/`) |
| `sheets ID\|all` | Write letter, line-copy, numerals/punctuation/dates and (where a `forms` table exists) forms HTML sheets, the family-tree sheet for a file with a `descent` table, the joining sheet where `joining.json` covers the script, the marks drill where `marks.json` does, and the answer key to all of them and to `translate` (`<id>-key.html`) | `--out DIR` (default `sheets`), `--paper a4\|letter` |
| `glyphs` | Check every glyph on every page, at A4 and US Letter, against the registered faces of its font stack | `--json`, `--write [PATH]` (default `docs/GLYPHS.md`); exit 1 if any is undrawable |
| `fonts` | List the registered faces with version and licence; fetch them; check their recorded coverage | `--json`, `--fetch`, `--coverage` (exit 1 if it differs), `--write`, `--font-dir DIR` |
| `marks [ID\|all]` | Every combining mark on every base it can take, with its sound; or fetch the checked faces and run the font check | `--json`, `--fetch-fonts`, `--check-fonts` (exit 1 if the committed record differs), `--write`, `--font-dir DIR` |
| `report` | Read-only progress report: prints it and writes a printable page; the page includes the practice card (streak, days practised in the last 7 and 28, gap since the last entry, and today's next review items) | `--file LOG`, `--date YYYY-MM-DD`, `-o/--output FILE` (default `reports/practice-report-DATE.html`), `--focus N` (default 2), `--json` |
| `next` | Read-only: the next script or letter group to start, what is due for review today, and the look-alike pairs to drill, on one page | `--file LOG`, `--date YYYY-MM-DD`, `--track ID` (default `greek-first-protocol`), `--cap N` (default 2), `-o/--output FILE`, `--json` |
| `today` | Today's page from the plan, the review queue and the log, with the answer key on a second page | `--file LOG`, `--date YYYY-MM-DD`, `--start YYYY-MM-DD` (default the first logged day), `--track ID`, `--stage`, `--cap N`, `-o/--output FILE` (default `reports/today-DATE.html`), `--paper a4\|letter`, `--json` |
| `plan` | Dated 12-week study plan: one-page wall chart plus one page per week, or 84 all-day iCalendar events | `--start YYYY-MM-DD` (default today), `--track ID`, `--stage undergraduate\|graduate\|doctoral\|all`, `--cap N` (default 2), `--format auto\|html\|ical`, `--calendar-name NAME`, `-o/--output FILE` (`.ics` selects iCalendar), `--json` |
| `daily` | Daily copy-and-translate page(s), one A4 page per day | `--date YYYY-MM-DD` (default today), `--days N` (1–366, default 1), `-o/--output FILE` |
| `translate ID` | Three-stage translation sheet per glossed passage: blank gloss, first-letter hints with a vocabulary box, interlinear answer key | `--passage N` (1-based; default all), `-o/--output FILE` |
| `vocab ID` | Vocabulary of the file's founding-text passages: word list with glosses, roots and lines, or the fold-over self-test | `--test`, `--json`, `-o/--output FILE` |
| `reading ID\|all` | Reading passages: founding-text excerpts with transliteration, word-by-word gloss (new words marked) and translation, graded by plan stage; or check them against the word lists | `--json`, `--check` (exit 1 on a problem), `-o/--output FILE`, `--out DIR` (default `reading`, for `all`), `--paper a4\|letter` |
| `packet ID\|all` | Write weekly packet HTML | `--out DIR` (default `packets`), `--file LOG`, `--date YYYY-MM-DD` |
| `log add ID` | Append one sitting to the practice log, optionally scored on the script's rubric | `--minutes`, `--characters`, `--lines`, `--focus`, `--note`, `--confused A/B` (repeatable), `--date`, `--score CRITERION=N` (0-3, repeatable) |
| `log summary` | Show totals, per-script totals, and streaks | Use `log --file PATH` before `add` or `summary`; `--date YYYY-MM-DD` (streaks as of that day, default today), `--json` (the same totals plus `as_of`) |
| `log streak` | Show the current and longest run of consecutive practice days, days practised in the last 7 and 28, and the gap since the last entry | Use `log --file PATH` before `streak`, or `log streak --log PATH`; `--date YYYY-MM-DD` (default today), `--json` |
| `log export` | Export the selected append-only JSONL log as deterministic CSV | Use `log --file PATH` before `export`; `-o/--output FILE` (default stdout) |
| `log import CSV` | Validate and atomically import a CSV backup into a new JSONL log | `-o/--output FILE` (required), `--overwrite` to replace an existing destination |
| `log merge A B` | Join two JSONL logs (for example from two machines) into a new one, ordered by date, identical records dropped | `-o/--output FILE` (required), `--overwrite` to replace an existing destination |
| `log undo` | Remove the last sitting after printing it, first writing the old file byte for byte to `<log>.<UTC timestamp>.bak` beside it; refuses a damaged log (see `log check`), exit 1 on an empty or missing log | `--file PATH`, `--dry-run`, `--json` |
| `log check` | Read-only check of a log: malformed lines, unknown script IDs, impossible and out-of-order dates; exit 1 if any | `--file PATH` (before or after `check`), `--json` |
| `completion bash\|zsh\|fish` | Print a tab-completion script for the shell to stdout (installs nothing; see "Shell completion" below) | none |

`sheets` and `packet` take alphabet-data IDs (the JSON files with a `letters`
table: `arabic`, `armenian`, `bengali`, `cherokee`, `cyrillic`, `devanagari`,
`ethiopic`, `georgian`, `greek`, `hangul`, `hanzi`, `hebrew`, `hiragana`,
`italian`, `kangxi-radicals`, `katakana`, `latin`, `old-english`, `persian`, `tamil`, `thai`,
`tibetan`, `phoenician`, `elder-futhark`, `ogham`, `coptic`, `syriac`, `tifinagh`). `glyph-sheet`,
`plan-session`, and the validator commands take the typology IDs printed by
`scripts`. `check-log` reads the Notebook Protocol format from `notebook.py`,
not the append-only format written by `log add`. The log path for `log` and
`packet` comes from `--file`, then `$HAND_SCRIPT_LOG`, then
`data/practice-log.jsonl`.

### Practice-log CSV backups

`hand-script log --file LOG export -o BACKUP.csv` writes these columns, in this fixed
order: `date`, `script`, `minutes`, `characters`, `lines`, `focus`, `note`, `confused`,
`scores`, and `omitted`. Scalar fields are ordinary CSV cells. The nested `confused` list and
`scores` object use compact JSON in their cells (for example `["シ/ツ"]` and
`{"spacing":2}`); an empty nested cell means that optional field was absent. An empty
`focus` or `note` cell is the empty string; `omitted` names, space-separated, the ones the
entry did not have at all (`focus`, `note` or `focus note`; empty for entries written by
`log add`), and their cells must then be empty. CSV quoting preserves commas, line breaks,
and Unicode in notes and focus text, and there is no length limit on a cell. The export
file is written byte for byte, with no newline translation.

Import writes each entry's keys in the order `log add` uses, so exporting a log written by
`log add` and importing the CSV gives back the same bytes.

Import always requires a destination, so it never falls back to the learner's default
log: `hand-script log import BACKUP.csv -o RESTORED.jsonl`. Every row is checked by the
same validator used to read the canonical log. The complete CSV is validated before a
temporary JSONL file is written and atomically moved into place. An existing destination
is refused unless `--overwrite` is given.

### Joining logs from two machines, and checking a log

A learner who practises on a laptop and a tablet has two logs. `hand-script log merge
laptop.jsonl tablet.jsonl -o joined.jsonl` reads both with the validator every log command
uses, so a malformed line on either side refuses the merge and names the file and line.
A record of the second log that is identical in every field to a record of the first is a
duplicate and is dropped, once per copy (two identical sittings inside one file are two
sittings and both stay). The result is ordered by date; sittings of one date keep the order
of first appearance, the first log before the second. The output goes through the same
no-clobber publish as `log import`: an existing `-o` file is refused unless `--overwrite`
is given. It prints how many records came from each side and how many duplicates it
dropped. The log format is unchanged.

`hand-script log check` (`--file PATH`, or `$HAND_SCRIPT_LOG`, or the default path) never
writes. It lists every problem with its line number and reason, not only the first: a line
that is not JSON or fails entry validation (an impossible date such as `2026-02-30`
included), a script ID that is not one of the alphabet or typology IDs, and a date earlier
than a date already seen above it. It exits 1 if it found any, 0 if none, 2 if the file
cannot be read; `--json` prints `{file, ok, problems: [{line, reason}], schema}`.

`hand-script log undo` removes the most recent sitting (the last non-blank line) when a
typo in `log add` has spoiled the totals. It runs the `log check` rules first and refuses a
damaged log without touching it. Otherwise it prints the sitting it removes, writes the
old file byte for byte to `<log>.<YYYYMMDDTHHMMSSZ>.bak` beside the log (a second backup in
the same second gets `-2`; an existing backup is never replaced), then replaces the log
atomically with its earlier lines, unchanged. `--dry-run` prints the sitting and the
backup name and writes nothing; `--json` prints `{file, removed, backup, dry_run,
remaining}`. An empty or missing log exits 1. A symlinked log is followed (the link stays, its
target changes). `log add` and `log undo` share an advisory lock file `<log>.lock` where the
platform has `fcntl`, and undo re-reads the log just before replacing it and changes nothing
if it moved.

### Shell completion

`hand-script completion bash|zsh|fish` prints a completion script to stdout and
does nothing else: it writes no file and never edits a shell's configuration. The
script is generated from the installed CLI's own parser and packaged registries, so
it completes every public subcommand and option, every fixed choice (paper sizes,
`plan --format`, `confusables --sheet`, `lookalikes --risk`, the shells), and the IDs
the commands accept: the typology IDs of `scripts` for `glyph-sheet`,
`check-interference`, `lookalikes` and the like, alphabet-data IDs (with `all` where
the command takes it) for `sheets`, `workbook`, `reading` and the like, sequencing
tracks for `--track`, canon stages for `--stage`, hands, script families and concept
IDs. Paths, dates and numbers are left to the shell's own file completion.
Regenerate the script after upgrading `hand-script`, since its lists are a snapshot.

Try it for one session (nothing is saved; no root needed):

```bash
source <(hand-script completion bash)                # bash
source <(hand-script completion zsh)                 # zsh, after compinit has run
hand-script completion fish | source                 # fish
```

Install it for your user only, if you want it in every new shell:

```bash
# bash (needs the bash-completion package, which reads this folder on demand)
mkdir -p ~/.local/share/bash-completion/completions
hand-script completion bash > ~/.local/share/bash-completion/completions/hand-script

# zsh: a folder on $fpath, then a new shell. Add `fpath=(~/.zfunc $fpath)` before
# `compinit` in ~/.zshrc yourself if ~/.zfunc is not on $fpath already.
mkdir -p ~/.zfunc
hand-script completion zsh > ~/.zfunc/_hand-script

# fish (read automatically from this folder)
mkdir -p ~/.config/fish/completions
hand-script completion fish > ~/.config/fish/completions/hand-script.fish
```

To remove it, delete the file you wrote.

Given a protocol log and a renderings array in those formats, the two validator
commands are:

```bash
.venv/bin/hand-script check-log sessions.jsonl
.venv/bin/hand-script check-renderings renderings.json --sources-json sources.json
```

## Releasing

The version has one source, `__version__` in `src/hand_script/__init__.py`;
`pyproject.toml` reads it through hatch's dynamic version. What each version
contains is in [`CHANGELOG.md`](CHANGELOG.md), item by item with its pull request.

1. **The gate.** `.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/mypy src/hand_script tools && .venv/bin/pytest`
   passes, and `.venv/bin/hand-script glyphs` exits 0.
2. **The packaging tests** (`tests/test_packaging.py`, part of `pytest`, offline):
   the wheel and source distribution are built from the working tree with hatchling
   (in the `dev` extra);
   every file under `src/hand_script/data/`, licences included, is in it; the
   `hand-script` console script is declared; the wheel's version equals
   `hand_script.__version__` and `hand-script --version`; two builds of each artifact
   are byte-identical; the sdist is checked against an explicit allowlist which excludes
   generated sheets, caches, logs, and fonts; and each artifact is installed into a fresh
   virtual environment without an index and runs the console script against packaged data
   from a folder outside the repository.
3. **Inspect both artifacts.** Build them into an empty directory, then list the wheel's
   ZIP members and the source distribution's tar members before publishing:

   ```bash
   rm -rf dist && mkdir dist
   .venv/bin/python -c 'import hatchling.build; hatchling.build.build_wheel("dist"); hatchling.build.build_sdist("dist")'
   .venv/bin/python -m zipfile --list dist/*.whl
   tar -tzf dist/*.tar.gz
   ```

   The wheel contains `hand_script/`, its `.dist-info/`, all packaged JSON and data
   licences, and no generated output. The sdist contains `.gitignore`, `README.md`,
   `CHANGELOG.md`, `pyproject.toml`, `PKG-INFO`, and `src/hand_script/` only.
4. **The candidate from `main`.** Every push to `main` (and a manual run from the
   Actions tab) runs `.github/workflows/release-candidate.yml`, which builds the release
   candidate from a clean checkout of that commit with `tools/release_candidate.py`: the
   wheel and source distribution (hatchling), deterministic `hand-script-site.zip` with
   the checked open-licence faces and `fonts/OFL.txt`, the
   expanded offline site (`hand-script site --out site --date <date>`, dated from the
   commit's committer date, never the wall clock, so a rerun writes the same files), and
   `SHA256SUMS` over all three archives and every expanded site file. The job fails if the wheel's version is not
   `hand_script.__version__` or if `tools/checksums.py verify` disagrees with the list. To
   download it: open the repository's **Actions** tab, choose the `release-candidate` run
   for the commit, and take the artifact `hand-script-<version>-<commit sha>` from its
   **Artifacts** list (or `gh run download <run id>`); unzip it and run
   `.venv/bin/python tools/checksums.py verify candidate` on that folder (the stdlib tool, same on every platform). The workflow publishes, tags and releases
   nothing. The same build runs locally from a clean checkout:
   `.venv/bin/hand-script fonts --fetch`, then
   `.venv/bin/python tools/release_candidate.py --out candidate`. Two builds for the same
   commit date produce byte-identical archives and manifests; no release asset needs a
   separate build. Before attaching anything, check the folder itself, read-only:
   `.venv/bin/python tools/release_check.py --candidate candidate --date "$(git log -1 --format=%cs)"`
   exits 0 only when the filenames and versions, archive readability, `SHA256SUMS`
   (complete and correct), wheel and sdist metadata, the site's `index.html` and
   `fonts/OFL.txt`, and the generated dates all agree, and it names the exact member,
   checksum or version that does not. It rejects path traversal, duplicate members,
   symlinks and any unexpected top-level file, and never extracts or changes anything.
5. **The release check.** `.venv/bin/python tools/release_check.py` (stdlib only, offline,
   writes nothing into the checkout) exits 0 only when everything an agent can do is done:
   `hand_script.__version__` equals the version the wheel builds; `CHANGELOG.md` has an
   `[Unreleased]` section whose items each cite a pull request as `(#N)`, none is empty, and
   whose sections run Added, Changed, Fixed, Removed; this section lists the owner's steps
   below; the wheel and source distribution pass the allowlist of
   `tests/test_packaging.py`; and the block of `docs/COVERAGE.md` is current. It always
   ends by printing the owner's steps still open, which is the page to read before
   releasing.
   The release text is built from the changelog, not typed by hand:

   ```bash
   .venv/bin/python tools/release_notes.py 0.1.0 > release-notes.md
   ```

   It prints a fixed header (the version and the wheel, sdist, `hand-script-site.zip` and
   `SHA256SUMS` it attaches) and the body of `## [0.1.0]` in `CHANGELOG.md` (the
   `[Unreleased]` section while the version is not dated), is byte-deterministic, and
   exits nonzero when that section is missing or empty; `docs/LAUNCH.md` passes the file to
   `gh release create --notes-file`.
6. **The owner's steps**, which no agent takes: choose a licence (and set the
   `license` field and a `LICENSE` file to match), date the version's section in
   `CHANGELOG.md`, tag the release commit (`v0.1.0`), and publish both artifacts.

## Verification

Run the same checks locally before changing code:

```bash
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/mypy src/hand_script tools
.venv/bin/pytest
```

`mypy` is configured in `[tool.mypy]` in `pyproject.toml` (Python 3.11, `strict`, with the two
relaxations that file explains: bare `dict` / `list` for the JSON-shaped data, and returns of
values read from it). A `# type: ignore` needs an error code and a reason.

CI runs those checks in the existing Python 3.11, 3.12 and 3.13 test matrix. The supported
versions live in one checked policy, `.github/python-support.json`; the workflow matrix reads
it, and `tests/test_python_support.py` fails if `requires-python`, the Ruff and Mypy targets,
this section or the workflow drift from it (changing the range needs an explicit repository
record). A `compat` job builds the wheel and sdist once, then installs each on every supported
interpreter with no index and runs `tools/python_support.py smoke` from outside the checkout
(`--version`, `doctor --json`, registry validation, a deterministic `sheets greek`); a failure
is labelled `INCOMPATIBLE-BUILD`, `-INSTALL`, `-METADATA` or `-RUNTIME`. A separate
`glyphs` job caches the open-licence faces under a key derived from the font registries,
fetches them from their registered pinned URLs on a cache miss, runs `hand-script glyphs`,
and reruns `tests/test_glyphs.py`, `tests/test_marks.py` and
`tests/test_getting_started.py`; that job fails if any test is skipped. The ordinary test
matrix remains independent of the downloaded faces and needs no additional network access.
A `portable` job runs the offline-capable subset (`tools/python_support.py smoke` on a
freshly built wheel, then `tests/test_checksums.py`, `tests/test_log.py`,
`tests/test_log_csv.py`, `tests/test_log_merge.py` and `tests/test_site_zip.py`) on
`macos-latest` and `windows-latest` with the newest Python in the policy file, because the
learner prints on whatever machine they own.

Before a local release, the full release gate still needs a local run. Fetch the faces once
and keep `HAND_SCRIPT_FONTS` set for both the glyph command and the face-dependent tests:

```bash
export HAND_SCRIPT_FONTS="$PWD/.cache/hand-script/fonts"
.venv/bin/hand-script fonts --fetch
.venv/bin/hand-script glyphs
.venv/bin/pytest -n 0 tests/test_glyphs.py tests/test_marks.py tests/test_getting_started.py
```

The offline site's inline search and filters are also run in a real browser
(`tests/test_site_browser.py`, Playwright, a development-only tool in the `dev` extra; no
runtime dependency). Install the browser once with `.venv/bin/playwright install chromium`
and run `.venv/bin/pytest -n 0 tests/test_site_browser.py`; without a browser it skips (see
`docs/LAUNCH.md`, "Browser smoke check").

The same file prints a fixed sample to PDF with Chromium at A4 and US Letter (a contents
page, and for Arabic, Devanagari and Tibetan a letter sheet, a copy-lines sheet and the
workbook) and checks that the page count is the one the generator declares (the workbook's)
or the one committed in `tests/fixtures/print-page-counts.json` (the loose sheets), that no
page is blank and that no box clips its text. If a count changes on purpose, regenerate the
fixture with `PRINT_COUNTS_WRITE=1 .venv/bin/pytest -n 0 tests/test_site_browser.py -k
printed_pages` and review the diff.

`pytest` runs in parallel, one worker per core: `pyproject.toml` passes
`-n auto --dist loadscope` to pytest-xdist (in the `dev` extra). `loadscope` keeps a
module's test functions, and a class's methods, on one worker, so what they share is
made once. `tests/conftest.py` keeps `site.pages(start)` (every page of the site, the
costliest generation) once per test process; the two build-twice tests (`test_site.py`,
`test_site_fonts.py`) still make their second build afresh. Run `.venv/bin/pytest -n 0`
for one process (for `--pdb` or a single test); add `--durations=40` to see the slowest.

Last verified 2026-12-03 on a 4-core machine, one interpreter (Python 3.11): the whole gate
took 199 s of wall time, `pytest` 1324 passed, 3 skipped, 15830 subtests passed in 198 s
(it was 1008 s before the cache and the workers), without the Noto faces of
`hand-script fonts --fetch`: the two checks against the font files are skipped then, as
is the triage suite. `.github/workflows/ci.yml` mirrors that matrix and also runs the
face-backed glyph job described above, but GitHub Actions
runners currently cannot start under the account's billing settings, so a
pending or skipped Actions run is not verification. (History: the PR #1 CI runs
of 2026-11-16 died at provisioning with `runner_id 0`; the repo went public
2026-11-18.)
