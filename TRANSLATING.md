# Translating a PC-98 game

How th04 in lang_en was made, as the recipe for the other PC-98 games. The
TOML files of a translation are described in the port's
docs/TRANSLATIONS.md; the keys each data file takes are in
src/thNN/assets/translator/.

## Never commit the original

The game's files are the user's. Read them, never write them, and keep
everything taken from them (Japanese lines, dumps, pictures) out of git:
extract into a scratch directory outside the repository. Only our own
English text and tools that hold no game text get committed.

Patches from thpatch are never committed either: the patches server
folds them in when it builds (README.md, Serving).

## Steps

1. Dump the text by key. `tools/th04_text.py dump GAME_DIR OUT_DIR`
   writes one file per data file, `KEY<tab>text`, keyed the way the
   port's translator keys it. Copy it for the next game and change the
   archive and file lists; the keying is per game.
2. Take the strings.toml defaults from src/thNN/strings.h.
3. Translate everything: strings, dialogue, endings, music room
   comments, verdict lines. Write English in small source files of your
   own (one line per key) and generate the TOML files from them, so
   indentation and `gaiji` blocks come out the same everywhere.
4. Read the whole translation through once more for names, terms, voice
   and typos.
5. Check it mechanically: `tools/th04_text.py check PACK GAME_DIR
   STRINGS_H`, with PACK the game's folder such as lang_en/th04,
   reports unknown sections and keys, missing or doubled strings,
   changed printf conversions and units left in Japanese.
   `tools/pc98_boxes.py` lays out the dialogue, endings, cutscenes and
   music room of th02-th05 as the port draws them, and reports each
   line that leaves its box.
6. Commit in small steps: the reader, then one commit per kind of text.

## Layout

- strings.toml: keys in lowercase, in a table per family, the first
  word of the id. Pad each text with spaces to the default's width (a
  full-width character counts as two) and keep its alignment (left,
  right or centered), so menus and tables stay in their columns. A
  printf conversion stays exactly as in the default.

  ```toml
  [main]
  menu_help_start = "Start the game"
  menu_help_quit  = "Return to DOS"
  ```
- Dialogue: `Name: text`; a continuation line is indented by as many
  spaces as `Name: ` is long. Speakers the player does not know yet are
  `??`.
- Endings: speaker lines `Marisa: ` and `Reimu:  ` (padded to 8),
  narration and continuation lines indented 8 spaces. Separators are 45
  hyphens. Fixed lines: `GOOD END n`, `BAD END n`, `Congratulations!!`,
  `Aim for a no-continue clear on Normal or higher!`.
- Music room: `No.n <Title>`, a blank line, then the comment, wrapped
  under 38 characters; th04 shows at most 20 lines a track. The file
  holds a table per track, numbered from 0:

  ```toml
  [0]
  title  = "No.1 <Gensokyo ～ Lotus Land Story>"
  rows.2 = "   The title theme."
  ```
- Printable ASCII only: no curly quotes, dashes or accents. A star or
  other mark the font lacks becomes `*`.

## Gaiji

th04's gaiji (op/gameft.bft) that matter in text: 3 eighth note, 4 sweat
drops, 5 anger vein, 6 heart, 7 `!`, 8 `?`, 9 swoosh, 10 `!!`, 11 `?!`,
12 `...`, 18 double note, 19 outline blob. Write 7, 8, 10, 11 and 12 as
ASCII; keep the pictures as `gaiji N` in an `after` block, where the
original has them.

## Images

Pictures with Japanese drawn into them (logos, select portraits, staff
cards, HUD gaiji, handwriting in endings) get English patches, one PNG
per data file. tools/th02_images.py to tools/th05_images.py draw them;
th01's are drawn by hand. A patch may keep the original art in two ways
only: a plate, which paints the lettering out and changes no pixel
farther than 2 pixels from it, and pixels taken from a fan translation
named in lang_en/credits.txt. Everything else is drawn by us.

1. Find the pictures. The port's IMAGE_FILES.md lists every file with
   baked-in text. Decode each into the scratch directory and look at
   it; a PI often holds several frames, and only some carry text.
2. Measure. From the decoded picture read, by palette index: the
   bounding box of the Japanese, the colours of its fill and outline,
   its stroke width and height, and how the background around it is
   made (a flat colour, an ordered dither, noise of some density, a
   shape such as a torii leg or the moon's rim to redraw as geometry).
   Write down numbers, never pixels.
3. Draw. A patch is a box covering all of the Japanese: our own
   background, then our own English over it, in the palette's colours
   (opaque pixels map to the nearest palette colour). Names and titles
   come from the translation's text files, so they match the text. Match the
   lettering's size, colour and outline; shorten the English before
   shrinking it into unreadability. Draw by palette index when the same
   frame comes in two palettes (th05's ExED pictures are sepia copies of
   the ED ones) and colour each copy with its own palette.
4. Lay the patches out. The image of the data file at PATH is
   images/PATH.png, such as images/op/slb1.pi.png, at the file's whole
   size. A multi-image file (CDG, BFT) is one sheet with its images
   side by side; a gaiji sheet is one row of 16x16 glyphs, glyph N at
   x = N*16. A pixel under half alpha keeps the original's. Opaque
   #FF00FF clears the pixel on a sheet with transparency (a BFT font,
   the gaiji, a CDG with an alpha plane) and keeps it elsewhere; every
   other opaque pixel takes the nearest palette colour. The script
   draws each patch as a piece and tools/pc98_images.py lays the pieces
   of a file out at their x and y in its FILES table: a clear pixel of
   a piece becomes #FF00FF where the file has transparency, so a CDG
   patch is an opaque box and a gaiji label clears the rest of its
   glyphs. An image of another size than the file is skipped.

   A picture can also take a plate in the detext patch,
   detext/GAME/images/PATH.png: the Japanese painted out, with the
   background redrawn where it stood. lang_en needs detext, so the
   port pastes the plate first and lang_en's image over it, both by the
   rules above: a clear pixel of the overlay shows the plate and a
   clear pixel of the plate shows the original. A plate paints only
   where the Japanese was, and its overlay holds only the English.
   Ports up to th01-th04 1.3.1 and th05 1.2.1 lay only the highest
   patch's image.
5. Composite-check. Paste every patch over the decoded original in the
   scratch directory, as the game would (nearest palette colour, alpha
   rules above), scale it up and look at it: no Japanese left showing,
   nothing clipped, no seam between the box and the picture, English
   readable at 1x. Fix and redraw until it is. The composites stay in
   scratch.
6. Run the check (`tools/thNN_text.py check`): it reports images of
   a file it does not know. It does not look at the pixels; step 5
   does.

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
- Write a wave dash as the full-width ～, never ~: the PC-98
  half-width font draws 0x7E as an overline. th01's menus take ASCII
  only. th02 types its dialogue, endings and music comments two bytes
  at a time, so a ～ there must start at an even byte; the check says
  where it doesn't.
