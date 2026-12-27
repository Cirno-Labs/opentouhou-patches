"""Reads patch folders and writes the files of the patch format.

A patch is a folder holding patch.ini and its files. files.txt lists the
files, one line "<sha256> <size> <path>" each, in byte order of the
paths; patch.ini and files.txt themselves are not listed. A game's
manifest is the lines under its folder <game>/ and the lines under no
game folder, and its game hash is the sha256 of those lines, each ended
by "\\n".
"""

import dataclasses
import hashlib
import pathlib
import re

UNSAFE = re.compile(r'[\x00-\x1f/\\:*?"<>|]')
HASH = re.compile(r"[0-9a-f]{64}")
OWN_FILES = ("patch.ini", "files.txt")


class PatchError(Exception):
    """A patch that cannot be published, with the reason."""


@dataclasses.dataclass(frozen=True)
class File:
    """One line of files.txt."""

    sha256: str
    size: int
    path: str

    def line(self) -> str:
        return f"{self.sha256} {self.size} {self.path}"


@dataclasses.dataclass(frozen=True)
class Patch:
    """A patch folder: its patch.ini, read and as bytes, and its files."""

    name: str
    folder: pathlib.Path
    ini: dict[str, str]
    ini_bytes: bytes
    files: list[File]

    @property
    def games(self) -> list[str]:
        return self.ini["games"].split()

    @property
    def listed(self) -> bool:
        """Whether patches.ini names the patch: always, unless its
        patch.ini says "listed = no"."""
        return self.ini.get("listed", "yes") == "yes"


def is_safe_name(name: str) -> bool:
    """Returns whether name may be a patch name or a part of a path, as
    othpatch accepts it: not empty, "." or "..", and without control
    bytes or any of / \\ : * ? " < > |."""
    return name not in ("", ".", "..") and not UNSAFE.search(name)


def is_safe_path(path: str) -> bool:
    """Returns whether path is parts separated by "/", each a safe name."""
    return all(is_safe_name(part) for part in path.split("/"))


def sha256_of(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while chunk := file.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def parse_ini(text: str) -> dict[str, str]:
    """Parses patch.ini: "key = value" lines; blank lines and lines that
    start with '#' or ';' are left out."""
    values = {}
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line[0] in "#;":
            continue
        key, equals, value = line.partition("=")
        if not equals:
            raise PatchError(f"patch.ini line {number} has no '='")
        values[key.strip()] = value.strip()
    return values


def index_sections(text: str) -> dict[str, str]:
    """Splits patches.ini into the text of each section, by name, from its
    "[name]" line to the next section, without blank lines at the end."""
    sections: dict[str, list[str]] = {}
    lines: list[str] | None = None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            lines = sections.setdefault(stripped[1:-1], [])
        if lines is not None:
            lines.append(line)
    return {name: "\n".join(lines).rstrip("\n") + "\n" for name, lines in sections.items()}


def scan(folder: pathlib.Path) -> list[File]:
    """Hashes every file under folder but its own patch.ini and files.txt.
    A path that is not valid UTF-8 or not a safe path, and anything that
    is neither a folder nor a regular file, fail."""
    files = []
    for path in folder.rglob("*"):
        relative = path.relative_to(folder).as_posix()
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise PatchError(f"{relative} in {folder} is not a regular file")
        if not is_safe_path(relative):
            raise PatchError(f"{relative!r} in {folder} is not a valid path")
        try:
            relative.encode("utf-8")
        except UnicodeEncodeError:
            raise PatchError(f"{relative!r} in {folder} is not UTF-8") from None
        if path.is_dir() or relative in OWN_FILES:
            continue
        files.append(File(sha256_of(path), path.stat().st_size, relative))
    return sorted(files, key=lambda file: file.path.encode("utf-8"))


def read_patch(folder: pathlib.Path) -> Patch:
    """Reads the patch in folder. Its name must be safe, and its patch.ini
    must give a title and its games, and listed, if given, as yes or no."""
    if not is_safe_name(folder.name):
        raise PatchError(f"{folder.name!r} is not a valid patch name")
    ini_bytes = (folder / "patch.ini").read_bytes()
    ini = parse_ini(ini_bytes.decode("utf-8"))
    for key in ("title", "games"):
        if not ini.get(key):
            raise PatchError(f"patch.ini of {folder.name} gives no {key}")
    for game in ini["games"].split():
        if not is_safe_name(game):
            raise PatchError(f"patch.ini of {folder.name} names the game {game!r}")
    if ini.get("listed", "yes") not in ("yes", "no"):
        raise PatchError(f"patch.ini of {folder.name} says listed = {ini['listed']!r}, not yes or no")
    return Patch(folder.name, folder, ini, ini_bytes, scan(folder))


def read_patches(source: pathlib.Path) -> list[Patch]:
    """Reads every folder of source that holds patch.ini, in byte order of
    the names."""
    if not source.is_dir():
        raise PatchError(f"{source} is not a folder")
    folders = sorted((ini.parent for ini in source.glob("*/patch.ini")), key=lambda f: f.name.encode())
    return [read_patch(folder) for folder in folders]


def files_txt(files: list[File]) -> bytes:
    return "".join(file.line() + "\n" for file in files).encode("utf-8")


def parse_files_txt(text: str) -> list[File]:
    """Parses files.txt; blank lines and lines starting with '#' are left
    out."""
    files = []
    for number, line in enumerate(text.split("\n"), 1):
        if not line or line.startswith("#"):
            continue
        sha256, _, rest = line.partition(" ")
        size, _, path = rest.partition(" ")
        if not HASH.fullmatch(sha256) or not size.isdigit() or not is_safe_path(path):
            raise PatchError(f"files.txt line {number} is not valid: {line!r}")
        files.append(File(sha256, int(size), path))
    return files


def index_ini(old: str, patches: list[Patch], remove: list[str]) -> bytes:
    """Writes patches.ini: the sections of old, without those of remove
    and of the unlisted patches, and one section per listed patch of
    patches with its title, language and games, all in byte order of the
    names."""
    sections = index_sections(old)
    for name in remove:
        sections.pop(name, None)
    for patch in patches:
        if not patch.listed:
            sections.pop(patch.name, None)
            continue
        lines = [f"[{patch.name}]", f"title = {patch.ini['title']}"]
        if patch.ini.get("language"):
            lines.append(f"language = {patch.ini['language']}")
        lines.append(f"games = {' '.join(patch.games)}")
        sections[patch.name] = "\n".join(lines) + "\n"
    names = sorted(sections, key=lambda name: name.encode("utf-8"))
    return "\n".join(sections[name] for name in names).encode("utf-8")


def game_manifest(files: list[File], game: str, games: list[str]) -> list[File]:
    """Returns the files of game: those under <game>/ and those under no
    folder of games."""
    folders = set(games)
    return [
        file
        for file in files
        if file.path.startswith(game + "/") or "/" not in file.path or file.path.split("/")[0] not in folders
    ]


def game_hash(manifest: list[File]) -> str:
    return hashlib.sha256(files_txt(manifest)).hexdigest()
