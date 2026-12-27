# opentouhou-en

English translations for the opentouhou ports of th01-th05, as one
language pack for the shared patches folder: `lang_en/patch.js`, with
each game's files under `lang_en/<game>/`, laid out like thpatch's
language packs.

The text and pictures here are our own: no picture holds pixels taken
from an original game.

## Serving

https://patches.opentouhou.org/ serves two trees.

- The thcrap tree that othpatch 1.0 reads: every push to main builds it
  with `tools/build_repo.py` (`repo.js` and each patch's `files.js`, its
  files' CRC-32s), and the Deploy workflow sends it to the server.
- The store that later othpatch reads: `patches.ini`, and per patch its
  `patch.ini` and `files.txt` (each file's sha256, size and path).
  othpatch fetches each file by its hash, and every file body ever
  published stays on the server. Nothing in the store comes from git:
  `tools/publish` sends a folder of patches straight to the server,
  and a publish sends only the bodies the server lacks.

Each game of a patch has numbered versions: a game gets the next number
when its files (those under `<game>/` and those under no game folder)
change, and the patch's `versions.txt` lists them. A publish changes
only the patches it is given; `--remove NAME` takes a patch out of
`patches.ini` and keeps its history.

    cd tools/publish
    uv run publish OUT --source thpatch-COMMIT --to USER@HOST [--dry-run]
    uv run pytest

The tests run the server's receiver, which `PATCHES_RECEIVE` names, and
are skipped without it.

## th06-th10 from thpatch

`tools/import_thpatch` turns thpatch's language patches into opentouhou
patches for th06-th10, one per language (`en`, `de`, ...): the text of
each game as TOML files, the pictures, ANM files and fonts of the patch
stack, whole, and a `credits.txt` per game. It never imports executable
patches. Run it with uv:

    cd tools/import_thpatch
    uv run fetch-thpatch MIRROR
    uv run import-thpatch MIRROR OUT --source DATE --lang en
    uv run pytest

`fetch-thpatch` keeps MIRROR a copy of every `lang_*` patch and its
dependencies, only the folders of the games that the importer knows, and
downloads only what changed upstream. A game the importer learns is
fetched on the next run.

The output holds pictures edited from the original games, so it is
never committed: `tools/publish` sends it to the store. On the server,
a timer runs `tools/thpatch_nightly MIRROR DATA` every night: it fetches,
imports every language and publishes what changed.
