"""Reads a stack of thcrap patches as thcrap reads it for one game.

A patch is a directory with a patch.js; its dependencies come before it.
Every file is known by a key: its name in lowercase, without the game's
build after the name's first part ("stringlocs.v1.02h.js" is the build
copy of "stringlocs.js"). Within a patch the build copy wins over the
plain one; across patches the last patch wins, and JSON files merge.
"""

import dataclasses
import logging
import pathlib
from typing import Any

import json5

log = logging.getLogger(__name__)

type Json = Any


@dataclasses.dataclass
class PatchFile:
    plain: pathlib.Path | None = None
    build: pathlib.Path | None = None

    def paths(self) -> list[pathlib.Path]:
        """Returns the plain copy and the build copy, in that order."""
        return [p for p in (self.plain, self.build) if p is not None]

    def winner(self) -> pathlib.Path:
        """Returns the copy that the game takes: the build one first."""
        found = self.build or self.plain
        assert found is not None
        return found


@dataclasses.dataclass
class Patch:
    id: str
    dir: pathlib.Path
    patch_js: dict[str, Json]
    root: dict[str, PatchFile]
    game: dict[str, PatchFile]


def key_of_name(name: str, build: str) -> tuple[str, bool]:
    """Returns the key of a file name and whether it named the build."""
    key = name.lower()
    dot = key.find(".")
    if dot >= 0 and build:
        rest = key[dot + 1 :]
        if rest.startswith(build) and rest[len(build) : len(build) + 1] in ("", "."):
            return key[:dot] + rest[len(build) :], True
    return key, False


def index_dir(directory: pathlib.Path, build: str, recursive: bool) -> dict[str, PatchFile]:
    """Returns the files of directory by key, below it when recursive."""
    files: dict[str, PatchFile] = {}
    if not directory.is_dir():
        return files

    def walk(at: pathlib.Path, prefix: str) -> None:
        for entry in sorted(at.iterdir()):
            if entry.is_dir():
                if recursive:
                    walk(entry, f"{prefix}{entry.name}/".lower())
                continue
            name_key, is_build = key_of_name(entry.name, build)
            file = files.setdefault(prefix + name_key, PatchFile())
            if is_build:
                file.build = entry
            else:
                file.plain = entry

    walk(directory, "")
    return files


def read_json(path: pathlib.Path) -> Json:
    """Returns the JSON5 value of path, or None with a warning."""
    try:
        return json5.loads(path.read_text(encoding="utf-8-sig"))
    except (ValueError, UnicodeDecodeError) as error:
        log.warning("%s: %s", path, error)
        return None


def merge(target: dict[str, Json], source: dict[str, Json]) -> None:
    """Merges source into target as thcrap does: objects merge member by
    member, any other value replaces the one before."""
    for key, value in source.items():
        old = target.get(key)
        if isinstance(old, dict) and isinstance(value, dict):
            merge(old, value)
        else:
            target[key] = value


def merge_files(tree: Json, paths: list[pathlib.Path]) -> Json:
    """Returns tree with the JSON of each path merged over it in order."""
    for path in paths:
        value = read_json(path)
        if value is None:
            continue
        if not isinstance(tree, dict) or not isinstance(value, dict):
            tree = value
        else:
            merge(tree, value)
    return tree


class PatchStack:
    """The patches that a top patch pulls in, in the order they apply."""

    def __init__(self, repos: pathlib.Path, top: str, game: str, build: str, recursive: bool) -> None:
        self.game = game
        self.patches: list[Patch] = []
        self._add(repos, top, game, build, recursive, set())

    def _add(self, repos: pathlib.Path, ref: str, game: str, build: str, recursive: bool, seen: set[str]) -> None:
        directory = repos / ref
        patch_js = read_json(directory / "patch.js")
        if not isinstance(patch_js, dict):
            raise FileNotFoundError(f"{directory}: no patch.js")
        repo = ref.split("/")[0]
        if ref in seen:
            return
        seen.add(ref)
        for dependency in patch_js.get("dependencies", []):
            dependency_ref = dependency if "/" in dependency else f"{repo}/{dependency}"
            self._add(repos, dependency_ref, game, build, recursive, seen)
        self.patches.append(
            Patch(
                id=ref,
                dir=directory,
                patch_js=patch_js,
                root=index_dir(directory, build, recursive=False),
                game=index_dir(directory / game, build, recursive),
            )
        )

    def has(self, ref: str) -> bool:
        return any(patch.id == ref for patch in self.patches)

    def load_json(self, name: str, root: bool) -> Json:
        """Returns the JSON file name of every patch, merged in order."""
        tree: Json = None
        for patch in self.patches:
            file = (patch.root if root else patch.game).get(name.lower())
            if file is not None:
                tree = merge_files(tree, file.paths())
        return tree

    def load_settings(self) -> Json:
        """Returns global.js with <game>.js merged over it."""
        common = self.load_json("global.js", root=True)
        own = self.load_json(f"{self.game}.js", root=True)
        if not isinstance(common, dict):
            return own if own is not None else common
        if isinstance(own, dict):
            merge(common, own)
        return common

    def game_files(self) -> dict[str, list[pathlib.Path]]:
        """Returns every game file by key: the copy each patch has, in the
        order the patches apply, the last the one the game takes."""
        files: dict[str, list[pathlib.Path]] = {}
        for patch in self.patches:
            for key, file in patch.game.items():
                files.setdefault(key, []).append(file.winner())
        return files

    def fonts(self) -> dict[str, pathlib.Path]:
        """Returns the font files that the patches' patch.js "fonts" name,
        by file name, the last patch's of a name."""
        fonts: dict[str, pathlib.Path] = {}
        for patch in self.patches:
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
