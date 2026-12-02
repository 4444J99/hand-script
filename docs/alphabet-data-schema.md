# Alphabet data schema

Every file in `src/hand_script/data/` that has a `letters` table is an *alphabet data
file*: one writing system's letters, copy lines and printing details. All 28 follow the
one schema below. `hand_script.alphabet_schema.validate` enforces it, and
`tests/test_data_quality.py` runs it and the data-quality checks over every file.

Keys not listed here are rejected, so a misspelt key fails the tests.

## File

| Key | Type | Required | Meaning |
| --- | --- | --- | --- |
| `id` | string | yes | The file name without `.json`. |
| `name` | string | yes | Display name of the script. |
| `direction` | `ltr` or `rtl` | yes | Writing direction. |
| `order` | integer | yes | Position in the default study order. |
| `font` | string | yes | CSS font stack for the script. |
| `reason` | string | yes | Why the script is studied (shown on the sheets). |
| `translit_system` | string | yes | The cited standard the letters' transliterations follow. |
| `word_division` | `space` or `none` | yes | `space` if the copy lines separate words with spaces; `none` for scripts written without word spaces (Chinese, Japanese, Thai, Tibetan), where spaces mark phrases. |
| `letters` | list of letters | yes | The main letter table. |
| `copy_lines` | list of copy lines | yes | Founding-text passages to copy. |
| `supplement` | table or list of tables | no | Further letters printed under their own headings. |
| `forms` | object | no | Forms beyond the bare letters: `title`, `edition`, and `sections` of `{title, items: [{form, name, sound}]}` (a section may add a `note`). |
| `notes` | object | no | `title` and a list of `items`, printed on the letter sheet. |
| `punctuation` | list of `{char, name}` | no | Characters the copy lines use that are not letters: punctuation, separators, format characters. |
| `marks` | list of `{char, name}` | no | Combining marks the copy lines use (Greek breathings and accents). They count as part of the inventory. |
| `descent` | object | no | The family-tree table of `phoenician.json`. |
| `blocks` | list | no | Hangul only: the example syllable blocks with their jamo and layout. |
| `frequency_source` | string | no | Hanzi only: the frequency list the 100 characters come from. |
| `unihan_version` | string | no | Hanzi only: the Unihan version of the readings. |
| `stroke_source` | string | with `stroke_paths` | The source of the standard stroke order the file's `stroke_paths` follow. Required as soon as any letter carries paths. |

A supplement table is `{title, letters}` with an optional `translit_system` when its
letters follow a different standard from the file's.

## Letter

| Key | Type | Required | Meaning |
| --- | --- | --- | --- |
| `upper` | string | yes | Capital form, or `""` for a unicameral script. |
| `lower` | string | yes | The letter (small form); never empty. |
| `name` | string | yes | The letter's name. |
| `sound` | string | yes | What the letter stands for, in plain words. |
| `translit` | string | yes* | Its transliteration under `translit_system`. |
| `formation` | string | yes* | How the letter is formed: its strokes, the parts it is built from, or the letter it was formed from. |
| `practice` | list of strings | yes | The forms drilled on the sheets. |

\* A Hanzi entry gives its transliteration as `reading` (pinyin) and its formation note
as `stroke_order`; the validator accepts either key of each pair.

Optional, by script: `reading`, `stroke_order`, `gloss`, `rank`, `radical` and `parts`
(Hanzi); `number`, `strokes`, `meaning` and `variants` (Kangxi radicals), plus `standard_strokes` when the modern PRC handwriting count differs from the historical Kangxi classification count; `unicode`, the
Unicode character name of `lower`, which the validator checks (ancient scripts and
Tifinagh; a letter of two characters, Tifinagh ⴳⵯ and ⴽⵯ, lists both names);
`from_demotic` (Coptic); `consonant`, `orders` and `labels` (Ethiopic vowel orders);
`aett` (runes); `aicme` and `strokes` (Ogham); `joins_left` (Syriac); `descent`
(Phoenician).

`stroke_paths` (any script whose standard stroke order is well established; so far
katakana, hiragana, the Hangul jamo and blocks, the Hanzi and the Kangxi radicals in the PRC standard order, Devanagari,
Bengali and Tamil, the Thai consonants begun at their head loop, the Tibetan U-chen
letters hung from their head line, the Hebrew, Arabic, Persian and Syriac letters in their
isolated form, the Ethiopic first-order forms, Latin, Old English, Greek, Cyrillic,
Armenian and Georgian on writing lines, and the Elder Futhark runes, the Ogham letters
with the forfeda and the Coptic letters) lists one path per stroke, in
writing order, on a 100 x 100 grid with y running down. A path is `M x y` (where the pen
goes down) followed by
straight `L x y` and curved `Q cx cy x y` segments in the direction the pen moves, so
the data records each stroke's order, start point and direction. `strokes.py` draws
them as the numbered diagrams on the letter sheets; a letter without paths in such a
file is marked *not yet drawn*, and a file without `stroke_source` says on its sheet
that its diagrams are not yet drawn.

## Copy line

| Key | Type | Required | Meaning |
| --- | --- | --- | --- |
| `source` | string | yes | Work and place, e.g. *Iliad 1.1*. |
| `text` | string | yes | The passage in the script. |
| `translit` | string | yes | Its transliteration. |
| `gloss` | string | yes | A translation. |
| `words` | list of `{w, g}` | yes | Word-for-word gloss: each word of `text` (`w`) with its meaning (`g`). |
| `edition` | string | no | The edition the text is taken from. |
| `translit_note` | string | no | The convention of `translit` when it is not the file's standard. |

## Checks beyond the shape

- **Letters.** Every letter, main table and supplements, has a name, a transliteration
  and a formation note.
- **No duplicate code points.** No `upper` or `lower` form belongs to two letters of a file.
- **Assigned, and in the script's blocks.** Every code point of a letter (`upper`,
  `lower`, Ethiopic `orders`) is assigned in Unicode and lies in one of the blocks
  `scripts.json` lists for the writing system (an alphabet file maps to its writing
  system through the aliases in `study_resources.json`: `persian` to `arabic`,
  `old-english` and `italian` to `latin`, ...).
- **Copy lines use only the inventory.** Every character of every copy line is a letter
  of the file (any form, practice item or `forms` entry), a listed mark or punctuation,
  whitespace, or decomposes (Unicode NFD) into such characters, so polytonic ἄ passes as
  α + psili + oxia. A Hangul syllable is decomposed into jamo, and a jamo matches its
  compatibility letter whatever its position (ᄀ, ᆨ and ㄱ are one letter).
- **One glossed word per word.** The `words` entries, joined, spell the line exactly
  (ignoring spaces and punctuation), and where `word_division` is `space` there is one
  entry per space-separated word, in order.
- **Letter counts against a cited standard.** `data/inventory_standards.json`
  (`hand-script.inventory-standards/1`) gives every file's standard inventory: `letters`,
  the count of the main table; `total`, the count of all tables where the standard
  counts the supplement letters too (Bengali 50, Cherokee 86, Coptic 31, Italian 32, the kana
  48, Ogham 26); `forms_of`, main-table letters the standard counts as a form of another
  (Old English ᵹ, a form of g); and the `standard` and its `source`. No file may lack one.
- **Duplicate code points, strictly.** A letter's forms include its Ethiopic `orders`,
  and forms are compared in Unicode NFC, so a precomposed letter and the same letter
  spelt with a combining mark are one form.
- **Stroke data for every letter.** Every letter has a formation note. A file that
  cites a stroke order (`stroke_source`) draws every letter, supplements included.
- **Names and sounds.** Every letter and `forms` item has a name and a sound, every
  mark and punctuation entry a name, none of them a placeholder (`?`, `-`, `TODO`,
  `unknown`, ...), and no table names two letters alike.
- **Punctuation complete.** Every character a file lists as `punctuation`, and every
  punctuation, separator or format character its copy lines use, is described in the
  file's entry of `writing_conventions.json`, so the conventions sheet teaches it.
- **Numerals complete.** The signs of every numeral system in `writing_conventions.json`
  cover exactly the values its standard in `inventory_standards.json` lists (`0-9`;
  `1-9, 10-90, 100-400`; ...: a range steps by the place value of its start), and each
  standard cites its source.

## Unicode blocks

Ranges from the Unicode Character Database, `Blocks.txt` (Unicode 14.0, the version of
Python 3.11's `unicodedata`; none of these ranges has changed since).

| Block | Range |
| --- | --- |
| Basic Latin | U+0000..U+007F |
| Latin-1 Supplement | U+0080..U+00FF |
| Latin Extended-A | U+0100..U+017F |
| Latin Extended-B | U+0180..U+024F |
| Latin Extended-D | U+A720..U+A7FF |
| Phonetic Extensions | U+1D00..U+1D7F |
| Greek and Coptic | U+0370..U+03FF |
| Greek Extended | U+1F00..U+1FFF |
| Cyrillic | U+0400..U+04FF |
| Cyrillic Extended-B | U+A640..U+A69F |
| Hebrew | U+0590..U+05FF |
| Arabic | U+0600..U+06FF |
| Arabic Supplement | U+0750..U+077F |
| Hangul Jamo | U+1100..U+11FF |
| Hangul Compatibility Jamo | U+3130..U+318F |
| Hangul Syllables | U+AC00..U+D7AF |
| Devanagari | U+0900..U+097F |
| Hiragana | U+3040..U+309F |
| Katakana | U+30A0..U+30FF |
| CJK Unified Ideographs | U+4E00..U+9FFF |
| Kangxi Radicals | U+2F00..U+2FDF |
| Georgian | U+10A0..U+10FF |
| Armenian | U+0530..U+058F |
| Ethiopic | U+1200..U+137F |
| Cherokee | U+13A0..U+13FF |
| Tifinagh | U+2D30..U+2D7F |
| Bengali | U+0980..U+09FF |
| Tamil | U+0B80..U+0BFF |
| Thai | U+0E00..U+0E7F |
| Tibetan | U+0F00..U+0FFF |
| Phoenician | U+10900..U+1091F |
| Runic | U+16A0..U+16FF |
| Ogham | U+1680..U+169F |
| Coptic | U+2C80..U+2CFF |
| Syriac | U+0700..U+074F |

## Transliteration standards

| File | Transliteration standard (`translit_system`) | `word_division` |
| --- | --- | --- |
| `arabic` | DIN 31635 (1982), Deutsches Institut für Normung: Umschrift des arabischen Alphabets | space |
| `armenian` | Hübschmann-Meillet-Benveniste transliteration, as in R. Schmitt, Grammatik des Klassisch-Armenischen (Innsbruck, 1981) | space |
| `bengali` | ISO 15919:2001, Transliteration of Devanagari and related Indic scripts into Latin characters | space |
| `cherokee` | Romanization of the Cherokee syllabary as in the Unicode character names (Unicode 14.0, Cherokee block) | space |
| `coptic` | Egyptological convention for Coptic: the Greek letters by their Greek values, the letters from Demotic as ϣ š, ϥ f, ϧ x, ϩ h, ϫ j, ϭ č, ϯ ti | space |
| `cyrillic` | ISO 9:1995, Transliteration of Cyrillic characters into Latin characters | space |
| `devanagari` | IAST (International Alphabet of Sanskrit Transliteration, Geneva 1894); ISO 15919:2001 differs only for ṛ (r̥) | space |
| `elder-futhark` | Standard runological transliteration, as in M. P. Barnes, Runes: A Handbook (Woodbridge, 2012) | space |
| `ethiopic` | Transliteration of the Encyclopaedia Aethiopica (S. Uhlig, ed., Wiesbaden, 2003-2014): first order ä, sixth order ə | space |
| `georgian` | National system for the romanization of Georgian (Georgia, 2002) | space |
| `greek` | ALA-LC Romanization Tables: Greek (ancient and medieval), Library of Congress | space |
| `hangul` | Revised Romanization of Korean (Ministry of Culture and Tourism, Republic of Korea, 2000) | space |
| `hanzi` | Hanyu Pinyin (ISO 7098:2015); readings from Unihan kMandarin | none |
| `hebrew` | SBL Handbook of Style, 2nd ed. (Atlanta: SBL Press, 2014): Hebrew, academic style | space |
| `hiragana` | Modified Hepburn romanization (Kenkyusha's New Japanese-English Dictionary, 3rd ed., 1954) | none |
| `italian` | Italian letters stand for themselves; the sound column gives standard Italian pronunciation in IPA after L. Canepari, Dizionario di pronuncia italiana (Bologna: Zanichelli, 1999), and the letter names follow L. Serianni, Grammatica italiana (Turin: UTET, 1988), chapter I | space |
| `kangxi-radicals` | Hanyu Pinyin (ISO 7098:2015); readings from Unihan kMandarin (Unicode 14.0) | none |
| `katakana` | Modified Hepburn romanization (Kenkyusha's New Japanese-English Dictionary, 3rd ed., 1954) | none |
| `latin` | Latin letters stand for themselves; the sound column gives the restored classical pronunciation | space |
| `ogham` | Letter values of the medieval Irish manuscript tradition (Auraicept na nÉces), as tabulated in D. McManus, A Guide to Ogam (Maynooth, 1991) | space |
| `old-english` | Editorial practice of modern editions (e.g. Mitchell and Robinson, A Guide to Old English, 8th ed., 2012): letters as written, with wynn printed w and insular g printed g | space |
| `persian` | ALA-LC Romanization Tables: Persian (Library of Congress, 2012) | space |
| `phoenician` | Standard Semitist transliteration of the 22 consonants, as in P. T. Daniels and W. Bright (eds.), The World's Writing Systems (Oxford, 1996) | space |
| `syriac` | SBL Handbook of Style, 2nd ed. (Atlanta: SBL Press, 2014): Syriac, academic style | space |
| `tamil` | ISO 15919:2001, Transliteration of Devanagari and related Indic scripts into Latin characters | space |
| `thai` | Royal Thai General System of Transcription (RTGS), Royal Institute of Thailand, 1999: value as an initial consonant | none |
| `tibetan` | Extended Wylie transliteration (Tibetan and Himalayan Library), after T. Wylie, Harvard Journal of Asiatic Studies 22 (1959) | none |

Two supplement tables name their own standard: the Church Slavonic letters of
`cyrillic.json` (ISO 9:1995 where it covers them, conventional Slavistic values for ѡ ѯ
ѱ ꙋ ѧ) and the obsolete letters of `georgian.json`. The Middle Korean letters of
`hangul.json` use the Yale romanization (S. E. Martin, *A Reference Grammar of Korean*,
1992).

## Corrections made when the checks were introduced

When the suite first ran (issue #40) it found the faults below. Each was fixed in the
data, from the source named.

| File | Fault | Fix | Source |
| --- | --- | --- | --- |
| `scripts.json` | Latin's blocks omitted Latin Extended-B, Latin Extended-D and Phonetic Extensions, where wynn (Ƿ ƿ, U+01F7 / U+01BF) and insular g (Ᵹ U+A77D, ᵹ U+1D79) of `old-english.json` are encoded. | Blocks added. | Unicode 14.0 `Blocks.txt` |
| `scripts.json` | Cyrillic's blocks omitted Cyrillic Extended-B, where uk (Ꙋ ꙋ, U+A64A / U+A64B) is encoded. | Block added. | Unicode 14.0 `Blocks.txt` |
| `scripts.json` | Hangul's blocks omitted Hangul Compatibility Jamo (U+3130..U+318F), where every letter of `hangul.json` is encoded. | Block added. | Unicode 14.0 `Blocks.txt` |
| `thai.json` | Both Ramkhamhaeng lines glossed each word once only, leaving out the repeats (กู ชื่อ twice; ใน มี). | Every word glossed in order. | The line text (Cœdès 1924 transcription) |
| `bengali.json` | Gitanjali 1 glossed করে দাও as one word: 8 entries for 9 words. | Split into করে (having done) and দাও (give). | The line text; Tagore, *Gitanjali* (1910) |
| `greek.json`, `hebrew.json`, `latin.json`, `old-english.json`, `persian.json` | Twelve copy lines had no word-for-word gloss. | Glosses added. | Liddell-Scott-Jones (Greek); Brown-Driver-Briggs (Hebrew); Lewis and Short (Latin); Bosworth-Toller (Old English); Steingass (Persian) |
| `greek.json` | Polytonic letters of the Homer lines (ἄ ῆ ὃ ...) had no breathings or accents in the inventory. | `marks` lists psili, dasia, oxia, varia, perispomeni, dialytika and ypogegrammeni. | Canonical decompositions, Unicode Greek Extended chart |
| `arabic.json`, `persian.json` | إ أ (Quran 1:5, 1:7; Hafez, ghazal 1) were not in the inventory. | Supplement of hamza and its seats (ء أ إ آ ؤ ئ). | Unicode Arabic chart; DIN 31635; ALA-LC Persian |
| `devanagari.json` | ळ (Rigveda 1.1.1, *agním īḷe*) was not in the inventory. | Supplement letter ḷa. | Rigveda 1.1.1; IAST |
| `hanzi.json` | 乎 习 亦 知 名 常 非 of the copy lines are outside the top 100. | Supplement with pinyin, gloss, radical and stroke count. | Unihan 14.0 (`kMandarin`, `kRSUnicode`, `kTotalStrokes`) |
| `kangxi-radicals.json` | 17 characters of the copy lines (天 地 宇 宙 ...) are not radicals. | Supplement with pinyin, gloss, radical and stroke count. | Unihan 14.0 |
| `hangul.json` | The Middle Korean letters ㆍ ㆎ ㆁ and the final clusters ㄼ ㅄ of the copy lines were not in the inventory. | Supplement of those letters. | Unicode Hangul Compatibility Jamo chart; Hunminjeongeum Haerye (1446) |
| `armenian.json`, `bengali.json`, `cyrillic.json`, `latin.json`, `ogham.json`, `persian.json` | Punctuation in the copy lines (comma, full stop, dari, Ogham feather marks, zero-width non-joiner) was not listed. | `punctuation` lists added. | The copy lines |
| all 26 files | No letter recorded a transliteration or a formation note. | `translit` and `formation` added to every letter, under the standards above. | The standards above; Hunminjeongeum Haerye (Hangul); man'yōgana tables (kana); Naveh, *Early History of the Alphabet* (1982) via `phoenician.json` (descents); `hands.json` (Latin ductus); Unicode character names (Georgian, Tibetan) |

## Corrections made in the second pass (issue #87)

The tightened checks found the faults below. Each was fixed from the source named.

| File | Fault | Fix | Source |
| --- | --- | --- | --- |
| `writing_conventions.json` | Coptic numerals stopped at 800: no sign for 900. | Sampi (ⳁ U+2CC1) for 900, with a worked example (ⳁⲓⲇ, 914). | Layton, *A Coptic Grammar* (2011); Unicode Coptic block (sampi, the numeral 900) |
| `writing_conventions.json` | The runic golden numbers listed only 17-19 (ᛮ ᛯ ᛰ), though the entry says 1-16 are the sixteen younger-futhark runes. | The sixteen runes, ᚠ to ᛦ in their long-branch forms, for 1-16. | Barnes, *Runes: A Handbook* (2012); Unicode Runic block |
| `writing_conventions.json` | The Sino-Korean numerals had no zero. | 영 (0). | 표준국어대사전, National Institute of Korean Language |
| `writing_conventions.json` | Punctuation of the copy lines not described: the Armenian comma (Proverbs 1:2), the Bengali comma (Amar Shonar Bangla), the Russian full stop and exclamation mark (John 1:1, Matthew 6:9). | Marks added to the three entries. | The copy lines; Thomson (1975); Правила русской орфографии и пунктуации (1956) |
| `hiragana.json`, `katakana.json` | ゐ ゑ ヰ ヱ had no stroke diagrams although the files cite a stroke order. | Drawn: ゐ and ゑ in one stroke, ヰ in four, ヱ in three. | Stroke counts and order of KanjiVG (U. Apel) |
| `hangul.json` | ㆁ and the ten syllable blocks had no stroke diagrams. | ㆁ drawn as ㅇ with its top stroke first (as ㅎ); each block drawn as its jamo in writing order, each in its slot (the double final ㄺ as ㄹ then ㄱ). | Hunminjeongeum Haerye (1446); the file's jamo stroke order |
