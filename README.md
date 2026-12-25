# opentouhou-en

English translations for the opentouhou ports, as patches for the
shared patches folder. Each patch is `<id>/patch.js` with the game's
files under `<id>/<game>/`.

The text and pictures here are our own: no picture holds pixels taken
from an original game.

Every push to main is served at https://patches.opentouhou.org/, a
patch repository othpatch can fetch: `tools/build_repo.py` writes
`repo.js` and each patch's `files.js` (its files' CRC-32s), and the
Deploy workflow sends the result to the server.
