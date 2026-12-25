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
