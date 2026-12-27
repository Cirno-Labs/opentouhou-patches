# opentouhou-patches

Our own translations for the opentouhou ports, one folder per language:
`lang_en/` holds the English text and pictures of th01-th05, each game
under `lang_en/<game>/`, in the port's patch format (docs/TRANSLATIONS.md
in the port).

The text and pictures here are our own: no picture holds pixels taken
from an original game.

## Serving

opentouhou-patches-server builds what https://patches.opentouhou.org/
serves. Each language becomes one patch: thpatch's patches of the
language folded together, with our `lang_<code>/` laid over them file
by file. A push to main rebuilds the server's `newest/` copy.

## Tools

`tools/thNN_text.py` and `tools/thNN_images.py` dump and check a PC-98
game's text and pictures for translating (TRANSLATING.md).
`tools/pc98_boxes.py` checks that the text fits its boxes; CI runs it.
