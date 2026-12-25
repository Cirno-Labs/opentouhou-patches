# opentouhou-en

English translations for the opentouhou ports of th01-th05, as one
language pack for the shared patches folder: `lang_en/patch.js`, with
each game's files under `lang_en/<game>/`, laid out like thpatch's
language packs.

The text and pictures here are our own: no picture holds pixels taken
from an original game.

Every push to main is served at https://patches.opentouhou.org/, a
patch repository othpatch can fetch: `tools/build_repo.py` writes
`repo.js` and each patch's `files.js` (its files' CRC-32s), and the
Deploy workflow sends the result to the server.

## th06-th10 from thpatch

`tools/import_thpatch` turns thpatch's `lang_en` patch stack (a mirror
of its repositories, `thpatch/` and `nmlgc/`) into an opentouhou patch
`en` for th06-th10: a `translation.txt` per game, the pictures and fonts
of the stack, and a `credits.txt` per game. It never imports executable
patches. Run it with uv:

    cd tools/import_thpatch
    uv run import-thpatch MIRROR OUT --source COMMIT
    uv run pytest

The output holds pictures edited from the original games, so it is not
kept in this repository.
