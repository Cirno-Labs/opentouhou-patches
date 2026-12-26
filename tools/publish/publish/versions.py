"""Numbers the versions of each game of a patch.

versions.txt of a patch is append-only: a header comment, then one line
per version, "<game> <n> <date> <game hash> <files.txt hash> +<added>
~<changed> -<removed> <source>". n counts from 1 per game, and a game
gets a version only when its game hash changes.
"""

import dataclasses
import hashlib

from publish.files import File, Patch, PatchError, files_txt, game_hash, game_manifest, is_safe_name

HEADER = "# game n date game-sha256 files.txt-sha256 +added ~changed -removed source\n"


@dataclasses.dataclass(frozen=True)
class Version:
    """One line of versions.txt."""

    game: str
    n: int
    date: str
    game_hash: str
    files_hash: str
    added: int
    changed: int
    removed: int
    source: str

    def line(self) -> str:
        return (
            f"{self.game} {self.n} {self.date} {self.game_hash} {self.files_hash}"
            f" +{self.added} ~{self.changed} -{self.removed} {self.source}"
        )


@dataclasses.dataclass(frozen=True)
class Plan:
    """What a publish changes in one patch: its new versions, and its
    latest files as they become."""

    patch: Patch
    files_txt: bytes
    versions_txt: bytes
    new: list[Version]
    old_n: dict[str, int]


def parse_versions(text: str) -> list[Version]:
    versions = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line or line.startswith("#"):
            continue
        fields = line.split(" ")
        if len(fields) != 9 or not fields[1].isdigit():
            raise PatchError(f"versions.txt line {number} is not valid: {line!r}")
        game, n, date, game_sha, files_sha, added, changed, removed, source = fields
        counts = (added[1:], changed[1:], removed[1:])
        versions.append(Version(game, int(n), date, game_sha, files_sha, *map(int, counts), source))
    return versions


def changes(old: list[File], new: list[File]) -> tuple[int, int, int]:
    """Counts the files added, changed and removed from old to new."""
    before = {file.path: file for file in old}
    after = {file.path: file for file in new}
    added = sum(path not in before for path in after)
    removed = sum(path not in after for path in before)
    changed = sum(path in before and before[path] != file for path, file in after.items())
    return added, changed, removed


def plan_patch(patch: Patch, old_versions: str, old_files: list[File], date: str, source: str) -> Plan:
    """Decides the new versions of patch against its versions.txt and
    files.txt on the server. Each game whose game hash differs from that
    of its last version gets the next number; its counts compare its
    manifest with the one in the server's files.txt."""
    if not is_safe_name(source) or " " in source:
        raise PatchError(f"{source!r} is not a valid source")
    listing = files_txt(patch.files)
    files_hash = hashlib.sha256(listing).hexdigest()
    last: dict[str, Version] = {}
    for version in parse_versions(old_versions):
        last[version.game] = version
    old_games = sorted(last)
    new = []
    for game in patch.games:
        manifest = game_manifest(patch.files, game, patch.games)
        digest = game_hash(manifest)
        previous = last.get(game)
        if previous is not None and previous.game_hash == digest:
            continue
        old_manifest = game_manifest(old_files, game, old_games + patch.games)
        n = previous.n + 1 if previous else 1
        new.append(Version(game, n, date, digest, files_hash, *changes(old_manifest, manifest), source))
    text = old_versions or HEADER
    text += "".join(version.line() + "\n" for version in new)
    old_n = {game: version.n for game, version in last.items()}
    return Plan(patch, listing, text.encode("utf-8"), new, old_n)
