# opentouhou-patches

Our own translations for the opentouhou ports, one folder per language:
`lang_en/` holds the English text and pictures of th01-th05, each game
under `lang_en/<game>/`, in the port's patch format (docs/TRANSLATIONS.md
in the port). `detext/` is a patch that lang_en needs: pictures with
their Japanese painted out, which a translation letters over.

`gugs/` is the default SoundFont of the ports' MIDI music, which
`othpatch gugs` installs: GeneralUser GS 2.0.3 by S. Christian Collins,
under the licence in gugs/LICENSE.txt, taken unchanged from
https://github.com/mrbumpy409/GeneralUser-GS. The file is in th01/ once;
the other games' folders link to it.

The text and pictures here are our own or come from the fan translations
that lang_en/credits.txt names. A picture keeps the original art only
under its lettering, as TRANSLATING.md describes.

## Serving

opentouhou-patches-server builds what https://patches.opentouhou.org/
serves. Each language becomes one patch: thpatch's patches of the
language folded together, with our `lang_<code>/` laid over them file
by file. A push to main rebuilds the server's `newest/` copy.

## Tools

`tools/thNN_text.py` and `tools/thNN_images.py` dump and check a PC-98
game's text and pictures for translating (TRANSLATING.md).
`tools/pc98_boxes.py` checks that the text fits its boxes; CI runs it.
