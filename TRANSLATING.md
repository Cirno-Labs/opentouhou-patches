# Translating a PC-98 game

How en_th04 was made, as the recipe for the other PC-98 games. The
format of translation.txt is in the port's docs/TRANSLATIONS.md; the keys
each data file takes are in src/thNN/assets/translator/.

## Never commit the original

The game's files are the user's. Read them, never write them, and keep
everything taken from them (Japanese lines, dumps, pictures) out of git:
extract into a scratch directory outside the repository. Only our own
English text and tools that hold no game text get committed.

## Steps

1. Dump the text by key. `tools/th04_text.py dump GAME_DIR OUT_DIR`
   writes one file per data file, `KEY<tab>text`, keyed the way the
   port's translator keys it. Copy it for the next game and change the
   archive and file lists; the keying is per game.
2. Take the [strings] defaults from src/thNN/strings.h.
3. Translate everything: [strings], dialogue, endings, music room
   comments, verdict lines. Write English in small source files of your
   own (one line per key) and generate the sections from them, so
   indentation, `\s` and `gaiji` blocks come out the same everywhere.
4. Read the whole translation through once more for names, terms, voice
   and typos.
5. Check it mechanically: `tools/th04_text.py check TRANSLATION GAME_DIR
   STRINGS_H` reports unknown sections and keys, missing or doubled
   strings, changed printf conversions and units left in Japanese.
6. Commit in small steps: the reader, then one commit per kind of text.

## Layout

- [strings]: pad each line with `\s` to the default's width (a
  full-width character counts as two) and keep its alignment (left,
  right or centered), so menus and tables stay in their columns. A
  printf conversion stays exactly as in the default.
- Dialogue: `Name: text`; a continuation line is indented by as many
  spaces as `Name: ` is long. Speakers the player does not know yet are
  `??`.
- Endings: speaker lines `Marisa: ` and `Reimu:  ` (padded to 8),
  narration and continuation lines indented 8 spaces. Separators are 45
  hyphens. Fixed lines: `GOOD END n`, `BAD END n`, `Congratulations!!`,
  `Aim for a no-continue clear on Normal or higher!`.
- Music room: `No.n <Title>`, a blank line, then the comment, wrapped
  under 38 characters; th04 shows at most 20 lines a track.
- Printable ASCII only: no curly quotes, dashes or accents. A star or
  other mark the font lacks becomes `*`.

## Gaiji

th04's gaiji (op/gameft.bft) that matter in text: 3 eighth note, 4 sweat
drops, 5 anger vein, 6 heart, 7 `!`, 8 `?`, 9 swoosh, 10 `!!`, 11 `?!`,
12 `...`, 18 double note, 19 outline blob. Write 7, 8, 10, 11 and 12 as
ASCII; keep the pictures as `gaiji N` in an `after` block, where the
original has them.

## Style

- In the spirit of thpatch: lively English that sounds like the
  characters, not a gloss. Reimu is blunt and mercenary, Marisa cocky
  and playful, Yuuka teasing, the bosses each their own.
- Western name order with thpatch's romanizations: Reimu Hakurei,
  Marisa Kirisame, Yuuka Kazami, Mima, Elly, Kurumi, Orange, Gengetsu,
  Mugetsu.
- Drop honorifics unless they carry meaning.
- Songs and stages keep the titles thpatch uses; ZUN's own English
  subtitles stay as he wrote them (Selene's light, Perdition crisis).
- Puns and jokes are rewritten so they land in English; ZUN's
  emoticons ((^^;) and stage directions in parentheses stay.
- One term for one thing across the game: evil spirits (akuryou),
  youkai, shrine maiden, magician.
