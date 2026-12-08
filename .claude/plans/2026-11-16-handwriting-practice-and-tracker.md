# Plan: handwriting practice sheets and practice tracker

Status: slice 1 (sheets) shipped in PR 2; slice 2 (log CLI: `log add`, `log summary` with streaks) shipped in the follow-up PR. Project scope: handwriting and learning new
scripts only. Not Chaucer (`4444J99/chaucer`), not vers.forms.

## Evidence (owner's own words, ChatGPT conversations in the knowledge library)

- "Classical Music for Iliad" (chatgpt-6a394740): "i would like to accompany my
  reading w education, learning new scripts/language by handwriting & translating".
  The assistant's reply the owner built on set the shape: *script first, grammar
  second, translation third*; "the key is not fluency, the key is physical contact
  with the text"; a daily minimum of **10 minutes handwriting 3-5 lines**, and a
  per-day ledger.
- "Daily Improvement Routine" (chatgpt-6a4c46f7): owner wants "learning new scripts
  and characters" daily, with morning/evening check-in so "we can start tracking
  statistics and data"; the suggested metric for scripts is *minutes or characters
  practiced*.

## Which scripts (the owner's order)

1 Greek, 2 Latin, 3 Italian (Latin script, so only diacritics/hand style),
4 Hebrew, 5 Arabic, 6 Old English (insular letters), 7 Devanagari, 8 Hanzi,
9 Kana, 10 Persian. Slices 1-2 ship **Greek** and **Hebrew** (alphabet data in
`src/hand_script/data/`); the format is data-driven so each further script is a
data file, not code.

## Which practice materials

Printable, self-contained HTML (print to A4/Letter; no network, no fonts to
install beyond system fonts). Per script:
1. **Letter sheet**: one row per letter, ghost (light) models then blank guided
   cells, with name, transliteration, sound. Baseline/x-height/ascender guides.
2. **Line-copy sheet**: guided ruled lines with a model line to copy by hand
   (3-5 lines a day, per the owner's daily minimum).
Texts for line copying are public-domain opening lines in the original script
(Greek: Iliad 1.1 opening, Hebrew: Genesis 1:1), matching the owner's reading list.

## How progress is tracked

Append-only JSONL log at `data/practice-log.jsonl` (git-tracked, local only, no
app stores). One entry per sitting: date, script, minutes, characters/lines,
focus letters, note. `hand-script log add|summary` (streaks are part of the summary). Summary reports minutes,
characters, sitting days, current/longest streak, and per-script totals. Mirrors
the owner's "minutes or characters practiced" metric and the 10-minute daily minimum.

## Slices

1. Plan + data-driven sheet generator + Greek and Hebrew letter/copy sheets — shipped PR 2.
2. Practice log CLI with summaries and streaks — shipped in the follow-up PR.
3. Arabic, Devanagari, Hiragana sheets (data files only) — shipped PR 4.
4. Latin data file (26 bicameral letters, Aeneid 1.1 and Gallic War 1.1 copy lines) + printable Latin/Italian-hand sheet + tests — shipped PR 11.
5. Old English insular letters (25 letters incl. æ ð þ ƿ and insular ᵹ; Beowulf 1, Caedmon's Hymn, Lord's Prayer copy lines) + printable sheets (generated, git-ignored: `hand-script sheets old-english`) + tests — shipped PR 12.
6. Persian (32 letters: Arabic base plus پ چ ژ گ and Persian ک ی; Shahnameh, Masnavi, Hafez copy lines) + printable sheets (`hand-script sheets persian`) + tests — shipped PR 14.
7. Cyrillic (33 Russian letters + Church Slavonic supplement ѣ і ѳ ѵ ѡ ѯ ѱ ѕ ꙋ ѧ; John 1:1 Synodal and Slavonic, Matthew 6:9, Onegin 1.1), katakana (46 + archaic ヰ ヱ; full Iroha), the 214 Kangxi radicals (number, Unicode meaning, stroke count, 14 side-forms; Qianziwen, Analects 1.1, Daodejing 1), and fuller founding passages for Arabic (al-Fatiha 1-7), Devanagari (Rigveda 1.1.1 complete, Bhagavad Gita 1.1) and Hiragana (the whole Iroha). Every new copy line has a word-for-word gloss (`words`) and a cited edition (`edition`). The weekly packet now has a daily translate line and a closing answer-key page for every script. Printable sheets for every alphabet file are committed under `sheets/` again (owner's ask in issue 15, superseding the git-ignore of PR 13) and a test keeps them identical to the generator — issue 15.
8. Hangul (24 basic jamo; tense consonants and compound vowels; ten example syllable blocks checked against the Unicode composition formula; block-building rules; the Hunminjeongeum preface from the 1459 eonhae with arae-a, plus a modern-Korean rendering, Yale transliteration), Georgian Mkhedruli (33 letters + 5 obsolete; Rustaveli stanza 1, 1712 edition), Armenian (38 bicameral letters + ու, և; Proverbs 1:2 and Genesis 1:1, Zohrab 1805), Ge'ez (26 consonants x 7 vowel orders + 8 Amharic rows; Genesis 1:1, John 1:1) and the first 100 Hanzi by frequency (Jun Da 2004; Unihan 15.1 readings, stroke counts and radicals linked to the Kangxi radicals data; stroke-order descriptions whose parts sum to the stroke count; Analects 1.1 and 2.17, Daodejing 1). Letter sheets can now carry several supplement tables and a notes block; the atlas gained a practice-sheets table. All five join the sheets, weekly packet and daily rotation automatically — issue 20.
9. Bengali, Tamil, Thai, Tibetan and the Cherokee syllabary (issue #28): full letter inventories with names and sounds; forms tables with cited editions (Bengali vowel signs, conjuncts and reph/phalā; Tamil vowel signs, the fused u/ū forms on all 18 consonants and pulli; Thai vowels, tone marks by consonant class and other signs; Tibetan vowel signs, superscribed and subscribed stacks, tsheg and shad); public-domain copy lines with transliteration and word glosses (Gitanjali 1 and Amar Shonar Bangla; Tirukkuṟaḷ 1 and 391; the Ramkhamhaeng inscription; the refuge verse and the Heart Sutra title; the Cherokee Phoenix masthead and Matthew 6:9); four new catalog entries, study resources, look-alike coverage for all 153 script pairs, and a `brahmic-branch` sequencing track so check-interference flags Devanagari + Bengali.

10. Ancient and historical scripts (issue #27): Phoenician (22 letters, each with its descent into Greek, Latin, Hebrew, Syriac and Arabic; Ahiram sarcophagus, KAI 1), Elder Futhark (24 runes in three ættir; Gallehus horn, Tune stone), Ogham (20 letters in four aicmí + forfeda; Eglwys Cymmyn and Castell Dwyran bilingual stones), Coptic (30 Sahidic letters + Bohairic ϧ; John 1:1, Horner) and Syriac Estrangela (22 letters; Genesis 1:1, John 1:1, Matthew 6:9, Peshitta). Every letter records its Unicode name. The printable family tree of the alphabet (`phoenician-family-tree.html`) is generated from the descent data. The five join the script catalog, study resources and look-alike registry (all 253 script pairs reviewed), and the sheets, weekly packet and daily rotation automatically.
11. Latin hands (issue #29): `hands.json` with italic (chancery cursive), uncial, Carolingian minuscule, English secretary hand and modern cursive. Each has its pen angle, proportions and slant, and the ductus of every letter. `hand-script hands` and `hand-script hand-sheet` print the ruled exemplar sheets with guide lines, a nib ladder, slant and pen-angle guides, and a cited copy passage.

12. Word-for-word glosses and cited editions for every copy line (issue #59): Greek, Hebrew, Latin, Old English and Persian, the last scripts that had none, now carry `edition` and `words` like the rest; `docs/COVERAGE.md` records all 28 alphabet files as having a cited founding passage and a gloss.
13. Stroke-order diagrams, one cited standard per script where one exists: Greek, Latin, Cyrillic and Old English (issue #91), Hebrew, Arabic, Persian and Syriac (issue #92), the Hanzi (issue #94) and the 245 Kangxi entries (issue #112), Armenian, Georgian and Ethiopic (issue #109), Thai and Tibetan (issue #110), Elder Futhark, Ogham and Coptic (issue #111), Italian (issue #114). The remaining non-stroke gaps (Old English joining, Masnavi edition, Tifinagh case and numerals) closed in issue #96.
14. Source audits for the scripts with no cited stroke order: Phoenician (issue #111), Cherokee (issue #113) and Tifinagh (issue #236, test in #241) are recorded in `docs/COVERAGE.md` "Left open, and why", and a test requires every incomplete script to be named there.
15. Study resources (`hand-script resources`): one digital exemplar and one paper source for each of the 23 writing systems, now with each script's local printable sheets and `resources --check` (issue #238, PR #243).

## What is still open

- Stroke diagrams for Phoenician, Cherokee and Tifinagh: none can be drawn until a single cited stroke order is found (`docs/COVERAGE.md`, "Left open, and why"). Every other script is `complete` there.
- Learner progress tooling beyond the log summary (issue #226: log streak and a printable progress card).
- Owner steps before launch (`docs/LAUNCH.md`, README "The owner's steps"): the licence, a dated `CHANGELOG.md` section, tagging `v0.1.0`, publishing, and enabling GitHub Pages.

`tests/test_plan.py` checks that this file does not say a script lacks a feature that `hand_script.coverage` reports as complete.

Out of scope for now: translation workflow, audio, OCR/feedback on scans.
