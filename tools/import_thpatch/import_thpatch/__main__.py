"""Imports thpatch's lang_en into an opentouhou patch for th06-th10.

    import-thpatch REPOS OUT --source COMMIT [--game thNN ...]

REPOS is a thpatch mirror: a directory of patch repositories (thpatch/,
nmlgc/). OUT receives the patch "en": patch.ini, fonts/, and per game
thNN/translation.txt, thNN/credits.txt and the game files of the stack,
pictures included. Executable patches (binhacks) are never imported.
"""

import argparse
import logging
import pathlib
import shutil

from import_thpatch.convert import translation
from import_thpatch.games import GAMES, Game
from import_thpatch.stack import PatchStack

log = logging.getLogger("import_thpatch")

TOP = "thpatch/lang_en"

CREDITS = """\
English text and pictures for {game}, imported from thpatch's lang_en
patch stack ({patches}) at {source}.

The translations are by the contributors of the Touhou Patch Center
(https://www.thpatch.net/) and, for the parts taken from it, the Touhou
Wiki (https://en.touhouwiki.net/), licensed under CC BY-SA 4.0:
https://creativecommons.org/licenses/by-sa/4.0/
"""


def copy_game_files(game: Game, stack: PatchStack, out: pathlib.Path) -> None:
    """Copies the files that the game takes from the stack: every file but
    thcrap's own (.js, .jdiff) and the ANM files that patches may not
    replace, the last patch's copy of each."""
    for key, copies in sorted(stack.game_files().items()):
        if key.endswith((".js", ".jdiff")):
            continue
        if key.endswith(".anm") and not game.is_interface_anm(key):
            continue
        if game.embeds_images and len(copies) > 1:
            log.warning("%s: %s is laid from %d patches; only the last is kept", game.id, key, len(copies))
        target = out / key
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(copies[-1], target)


def import_game(repos: pathlib.Path, game: Game, out: pathlib.Path, source: str) -> PatchStack:
    stack = PatchStack(repos, TOP, game.id, game.build, game.recursive)
    game_out = out / game.id
    game_out.mkdir(parents=True, exist_ok=True)
    copy_game_files(game, stack, game_out)
    (game_out / "translation.txt").write_text(translation(game, stack, source), encoding="utf-8")
    patches = ", ".join(patch.id for patch in stack.patches)
    (game_out / "credits.txt").write_text(CREDITS.format(game=game.id, patches=patches, source=source))
    return stack


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("repos", type=pathlib.Path)
    parser.add_argument("out", type=pathlib.Path)
    parser.add_argument("--source", required=True, help="the thpatch commit the mirror holds")
    parser.add_argument("--game", action="append", choices=sorted(GAMES))
    args = parser.parse_args(argv)
    logging.basicConfig(format="%(levelname)s: %(message)s", level=logging.INFO)

    out: pathlib.Path = args.out / "en"
    fonts: dict[str, pathlib.Path] = {}
    for id in args.game or sorted(GAMES):
        stack = import_game(args.repos, GAMES[id], out, args.source)
        fonts.update(stack.fonts())
    for name, path in sorted(fonts.items()):
        (out / "fonts").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, out / "fonts" / name)
    (out / "patch.ini").write_text(
        f"[patch]\nid = en\ntitle = English (thpatch)\nversion = thpatch-{args.source}\n"
    )
    log.info("wrote %s", out)


if __name__ == "__main__":
    main()
