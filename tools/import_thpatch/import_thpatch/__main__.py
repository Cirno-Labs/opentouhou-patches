"""Imports thpatch's language packs into opentouhou patches for th06-th10.

    import-thpatch REPOS OUT --source COMMIT [--lang CODE ...] [--game thNN ...]
                   [--data DIR]

REPOS is a thpatch mirror: a directory of patch repositories (thpatch/,
nmlgc/). OUT receives the patch "latin" and one patch per language, named
by its code: lang_de becomes "de". "latin" holds what the nmlgc patches
of lang_en's stack give: their game files and fonts, and a layout.toml
that lays the text out for Latin letters. A language whose stack holds
all of them needs latin and holds the game files and fonts of its other
patches; any other language holds those of its whole stack. Each holds
the translation of its whole stack. Each patch has patch.ini,
credits.txt, fonts/ and per game, in thNN/, the TOML files of its
translation and the game files, pictures included. An ANM file is
never copied: the import compares it with the game's own, which it reads
from the archives of DIR, and writes the difference as anm/<name>.toml.
A picture that lies over the image of an ANM entry is cut down to the
pieces that change the image as the port loads it, in [pieces] of the
same file. Without DIR, ANM files are left out and pictures copied
whole, so the nightly import, which needs the games' data, runs on the
desktop. Executable patches (binhacks) are never imported. A language
with no files of its own for th06-th10 is skipped.
COMMIT goes only into the version of patch.ini, never into a file of the
patch, so a new import changes only the files whose content changes.
"""

import argparse
import dataclasses
import logging
import pathlib
import shutil

from import_thpatch import archive
from import_thpatch.anm_edit import edits
from import_thpatch.convert import BASE_TSA, latin_translation, translation
from import_thpatch.games import GAMES, Game
from import_thpatch.picture_trim import Below, normalize, trim
from import_thpatch.stack import Patch, PatchStack

log = logging.getLogger("import_thpatch")

LANGUAGE_REPO = "thpatch/"
LATIN_REPO = "nmlgc/"
PACK_SUFFIX = " language pack"

CREDITS = """\
{what} for {games}, imported from thpatch's {pack} patch stack
({patches}).

The translations are by the contributors of the Touhou Patch Center
(https://www.thpatch.net/) and, for the parts taken from it, the Touhou
Wiki (https://en.touhouwiki.net/), licensed under CC BY-SA 4.0:
https://creativecommons.org/licenses/by-sa/4.0/
"""


# The game's own files by lower-case path, or None without the game's data.
type Originals = dict[str, bytes] | None


def originals_of(game: Game, data: pathlib.Path | None) -> Originals:
    """Returns the files of game from its archives in the folder of data
    whose name starts with the game's id, such as th06_102h."""
    if data is None:
        return None
    dirs = sorted(data.glob(f"{game.id}*"))
    if not dirs:
        log.warning("%s: %s has no folder of the game; its ANM files are left out", game.id, data)
        return None
    return archive.read_files(game.id, dirs[0])


def is_latin(patch: Patch) -> bool:
    """Returns whether patch goes to the patch latin."""
    return patch.id.startswith(LATIN_REPO)


def anm_edits(game: Game, key: str, patched: pathlib.Path, originals: Originals) -> tuple[str, dict[str, bytes]]:
    """Returns the edits that turn the game's ANM file key into the copy
    patched, as the text of anm/<name>.toml, and the pictures they name."""
    name = key.rsplit("/", 1)[-1]
    found = [data for path, data in (originals or {}).items() if path.rsplit("/", 1)[-1] == name]
    if not found:
        log.warning("%s: %s is left out: no original to compare it with", game.id, key)
        return "", {}
    return edits(name.removesuffix(".anm"), found[0], patched.read_bytes())


def copy_game_files(
    game: Game,
    patches: list[Patch],
    out: pathlib.Path,
    originals: Originals,
    header: str,
    below: Below,
    folder: str,
) -> Below:
    """Copies the files that the game takes from patches: every file but
    thcrap's own (.js, .jdiff) and the ANM files, the last patch's copy of
    each. The ANM files that patches may change become edits of the
    game's own, which originals holds, and the pictures that lie over
    their images become pieces over what the patches below lay, in
    anm/folder. Returns what the patches up to these lay."""
    files: dict[str, list[pathlib.Path]] = {}
    for patch in patches:
        for key, file in patch.game.items():
            files.setdefault(key, []).append(file.winner())
    texts: dict[str, str] = {}
    written: dict[str, bytes] = {}
    anms: dict[str, bytes] = {}
    for key, copies in files.items():
        if key.endswith(".anm") and game.is_interface_anm(key):
            name = key.rsplit("/", 1)[-1]
            anms[name] = copies[-1].read_bytes()
            texts[name.removesuffix(".anm")], pictures = anm_edits(game, key, copies[-1], originals)
            written.update(pictures)
    trimmed: set[str] = set()
    if originals is not None:
        pictures = {normalize(k): c[-1].read_bytes() for k, c in files.items() if k.lower().endswith(".png")}
        pieces, below = trim(game.embeds_images, originals, below, pictures, anms, folder)
        for name, table in pieces.tables.items():
            texts[name] = "\n".join(text for text in (texts.get(name, ""), table) if text)
        written.update(pieces.files)
        trimmed = pieces.trimmed
    for name, text in texts.items():
        if text:
            written[f"anm/{name}.toml"] = f"# {header}\n\n{text}".encode()
    for path, data in written.items():
        if data:
            (out / path).parent.mkdir(parents=True, exist_ok=True)
            (out / path).write_bytes(data)
    for key, copies in sorted(files.items()):
        if key.endswith((".js", ".jdiff", ".anm")) or normalize(key) in trimmed:
            continue
        if game.embeds_images and len(copies) > 1:
            log.warning("%s: %s is laid from %d patches; only the last is kept", game.id, key, len(copies))
        target = out / key
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(copies[-1], target)
    return below


def fonts_of(patches: list[Patch]) -> dict[str, pathlib.Path]:
    """Returns the font files that the patch.js "fonts" of patches name, by
    file name, the last patch's of a name."""
    fonts: dict[str, pathlib.Path] = {}
    for patch in patches:
        listed = patch.patch_js.get("fonts")
        if not isinstance(listed, dict):
            continue
        for name in listed:
            file = patch.root.get(name.lower())
            if file is None:
                log.warning("The patch %s has no font file %s", patch.id, name)
                continue
            fonts[name.lower().rsplit("/", 1)[-1]] = file.winner()
    return fonts


@dataclasses.dataclass
class Output:
    """One patch that the import writes."""

    dir: pathlib.Path
    title: str
    language: str
    needs: str
    what: str
    pack: str
    games: list[str] = dataclasses.field(default_factory=list)
    patches: list[str] = dataclasses.field(default_factory=list)
    fonts: dict[str, pathlib.Path] = dataclasses.field(default_factory=dict)

    def add(
        self,
        game: Game,
        patches: list[Patch],
        translation: dict[str, str] | None,
        originals: Originals,
        below: Below,
    ) -> Below:
        """Adds the files of game that patches give, over what the patches
        below lay, and the TOML files of translation, by their path in the
        game's folder. Returns what the patches up to these lay."""
        if not patches and translation is None:
            return below
        game_out = self.dir / game.id
        game_out.mkdir(parents=True, exist_ok=True)
        header = f"Imported from thpatch's {self.pack}; do not edit."
        below = copy_game_files(game, patches, game_out, originals, header, below, self.dir.name)
        for path, text in (translation or {}).items():
            (game_out / path).parent.mkdir(parents=True, exist_ok=True)
            (game_out / path).write_text(text, encoding="utf-8")
        self.games.append(game.id)
        self.patches.extend(p.id for p in patches if p.id not in self.patches)
        self.fonts.update(fonts_of(patches))
        return below

    def finish(self, source: str) -> None:
        """Writes the fonts, credits.txt and patch.ini."""
        self.dir.mkdir(parents=True, exist_ok=True)
        for name, path in sorted(self.fonts.items()):
            (self.dir / "fonts").mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, self.dir / "fonts" / name)
        credits = CREDITS.format(
            what=self.what,
            games=", ".join(self.games),
            pack=self.pack,
            patches=", ".join(self.patches),
        )
        (self.dir / "credits.txt").write_text(credits, encoding="utf-8")
        lines = [f"title = {self.title}", f"version = thpatch-{source}"]
        if self.language:
            lines.append(f"language = {self.language}")
        if self.needs:
            lines.append(f"needs = {self.needs}")
        lines.append(f"games = {' '.join(self.games)}")
        if self.fonts:
            lines.append("fonts = " + " ".join(f"fonts/{name}" for name in sorted(self.fonts)))
        lines.append("credits = credits.txt")
        (self.dir / "patch.ini").write_text("\n".join(lines) + "\n", encoding="utf-8")
        log.info("wrote %s", self.dir)


def language_name(top: Patch, code: str) -> str:
    """Returns the name of the language of the pack top: its title without
    " language pack", or code when it has no title."""
    title = top.patch_js.get("title")
    return title.replace(PACK_SUFFIX, "") if isinstance(title, str) and title else code


def import_language(
    repos: pathlib.Path,
    out: pathlib.Path,
    code: str,
    games: list[Game],
    latin: dict[str, set[str]],
    source: str,
    originals: dict[str, Originals],
    latin_laid: dict[str, Below],
) -> bool:
    """Writes the patch of the language code to out/code. Returns False
    when the pack has no files of its own for games, or needs a patch that
    the mirror lacks. latin_laid holds what latin lays, by game."""
    pack = f"lang_{code}"
    try:
        stacks = {
            game.id: PatchStack(repos, LANGUAGE_REPO + pack, game.id, game.build, game.recursive) for game in games
        }
    except FileNotFoundError as error:
        log.warning("%s needs a patch that the mirror lacks (%s); skipped", pack, error.filename)
        return False
    if not any(stack.patches[-1].game for stack in stacks.values()):
        log.warning("%s has no files for %s; skipped", pack, ", ".join(stacks))
        return False
    needs_latin = all(latin[id] <= {p.id for p in stack.patches} for id, stack in stacks.items())
    name = language_name(stacks[games[0].id].patches[-1], code)
    output = Output(
        out / code, f"{name} (thpatch)", code, "latin" if needs_latin else "", f"{name} text and pictures", pack
    )
    for game in games:
        stack = stacks[game.id]
        own = [p for p in stack.patches if not (needs_latin and p.id in latin[game.id])]
        lays_latin = not needs_latin and stack.has(BASE_TSA)
        text = translation(game, stack, pack, lays_latin)
        below = latin_laid[game.id] if needs_latin else Below()
        output.add(game, own, text, originals[game.id], below)
    output.finish(source)
    return True


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("repos", type=pathlib.Path)
    parser.add_argument("out", type=pathlib.Path)
    parser.add_argument("--source", required=True, help="the thpatch commit the mirror holds")
    parser.add_argument("--lang", action="append", help="a thpatch language code, such as de; en by default")
    parser.add_argument("--game", action="append", choices=sorted(GAMES))
    parser.add_argument(
        "--data", type=pathlib.Path, help="a folder of the games' own files, one folder per game, such as th06_102h"
    )
    args = parser.parse_args(argv)
    logging.basicConfig(format="%(levelname)s: %(message)s", level=logging.INFO)

    games = [GAMES[id] for id in args.game or sorted(GAMES)]
    originals = {game.id: originals_of(game, args.data) for game in games}
    latin = Output(
        args.out / "latin", "Latin script (thpatch)", "", "", "The layout and pictures for Latin letters", "lang_en"
    )
    latin_ids: dict[str, set[str]] = {}
    latin_laid: dict[str, Below] = {}
    for game in games:
        stack = PatchStack(args.repos, LANGUAGE_REPO + "lang_en", game.id, game.build, game.recursive)
        patches = [p for p in stack.patches if is_latin(p)]
        latin_ids[game.id] = {p.id for p in patches}
        text = latin_translation(game, stack)
        latin_laid[game.id] = latin.add(game, patches, text, originals[game.id], Below())
    latin.finish(args.source)
    for code in args.lang or ["en"]:
        import_language(args.repos, args.out, code, games, latin_ids, args.source, originals, latin_laid)


if __name__ == "__main__":
    main()
