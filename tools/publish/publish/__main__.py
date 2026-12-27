"""Publishes a folder of patches to the patch server's store.

    publish SRC --source TEXT --to TARGET [--remove NAME ...] [--dry-run]
            [--date YYYY-MM-DD]

SRC holds one folder per patch, each with its patch.ini (the output of
import-thpatch, say). TARGET is "user@host", whose ssh key runs the
server's receiver, or a local data dir, given as a path with a "/".
Every game whose files changed gets its next version, printed one per
line; only the bodies the server lacks are sent. Only the patches in SRC
change, and --remove takes a patch out of patches.ini while its files
and history stay. A patch whose patch.ini says "listed = no" is stored
but never named in patches.ini, so othpatch never offers it. With
--dry-run it prints the plan and sends nothing.
"""

import argparse
import datetime
import io
import pathlib
import sys
import tarfile
from typing import BinaryIO

from publish.files import Patch, PatchError, index_ini, index_sections, parse_files_txt, read_patches
from publish.target import ReceiverError, Target
from publish.versions import Plan, plan_patch


def add_bytes(tar: tarfile.TarFile, name: str, data: bytes) -> None:
    info = tarfile.TarInfo(name)
    info.size = len(data)
    info.mode = 0o644
    tar.addfile(info, io.BytesIO(data))


def write_bundle(out: BinaryIO, objects: dict[str, pathlib.Path], plans: list[Plan], index: bytes) -> None:
    """Writes the tar that the receiver's publish reads."""
    with tarfile.open(fileobj=out, mode="w|", format=tarfile.PAX_FORMAT) as tar:
        for sha256, path in objects.items():
            info = tarfile.TarInfo(f"objects/{sha256}")
            info.size = path.stat().st_size
            info.mode = 0o644
            with path.open("rb") as file:
                tar.addfile(info, file)
        for plan in plans:
            folder = f"patches/{plan.patch.name}"
            add_bytes(tar, f"{folder}/patch.ini", plan.patch.ini_bytes)
            add_bytes(tar, f"{folder}/files.txt", plan.files_txt)
            add_bytes(tar, f"{folder}/versions.txt", plan.versions_txt)
        add_bytes(tar, "patches.ini", index)


def plan_lines(plans: list[Plan], removed: list[str]) -> list[str]:
    lines = []
    for plan in plans:
        for version in plan.new:
            old = plan.old_n.get(version.game, 0)
            counts = f"+{version.added} ~{version.changed} -{version.removed}"
            lines.append(f"{plan.patch.name} {version.game} {old} -> {version.n} {counts}")
    lines += [f"{name} leaves patches.ini" for name in removed]
    return lines


def unchanged(plans: list[Plan], index: bytes, server: dict[str, bytes]) -> bool:
    """Returns whether the server already holds every latest file."""
    if server.get("patches.ini") != index:
        return False
    for plan in plans:
        name = plan.patch.name
        ours = (plan.patch.ini_bytes, plan.files_txt, plan.versions_txt)
        theirs = tuple(server.get(f"{name}/{file}") for file in ("patch.ini", "files.txt", "versions.txt"))
        if ours != theirs:
            return False
    return True


def publish(source: pathlib.Path, label: str, target: Target, date: str, remove: list[str], dry_run: bool) -> list[str]:
    """Publishes the patches in source to target and takes those of remove
    out of patches.ini; returns what it prints."""
    patches = read_patches(source)
    names = {patch.name for patch in patches}
    if not patches and not remove:
        raise PatchError(f"{source} holds no patch folder, and nothing is removed")
    if both := names.intersection(remove):
        raise PatchError(f"{', '.join(sorted(both))} is both published and removed")
    server = target.get(sorted(names))
    old_index = server.get("patches.ini", b"").decode("utf-8")
    if missing := [name for name in remove if name not in index_sections(old_index)]:
        raise PatchError(f"{', '.join(missing)} is not in the server's patches.ini")
    index = index_ini(old_index, patches, remove)
    plans = []
    for patch in patches:
        old_files = parse_files_txt(server.get(f"{patch.name}/files.txt", b"").decode("utf-8"))
        old_versions = server.get(f"{patch.name}/versions.txt", b"").decode("utf-8")
        plans.append(plan_patch(patch, old_versions, old_files, date, label))
    lines = plan_lines(plans, remove)
    if unchanged(plans, index, server):
        return ["nothing changed"]
    if not lines:
        lines = ["no new versions; the latest files change"]
    if dry_run:
        return lines
    objects = bodies(patches)
    missing = target.has(objects)
    send = {sha256: path for sha256, path in objects.items() if sha256 in missing}
    report = target.publish(label, lambda out: write_bundle(out, send, plans, index))
    return lines + [report.rstrip("\n")]


def bodies(patches: list[Patch]) -> dict[str, pathlib.Path]:
    """Returns a file holding each body of the patches, by its sha256."""
    objects: dict[str, pathlib.Path] = {}
    for patch in patches:
        for file in patch.files:
            objects.setdefault(file.sha256, patch.folder / file.path)
    return objects


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("src", type=pathlib.Path, help="a folder of patch folders")
    parser.add_argument("--source", required=True, help="what the patches were made from, such as thpatch-<commit>")
    parser.add_argument("--to", required=True, help="user@host, or a local data dir as a path with a /")
    parser.add_argument("--remove", action="append", default=[], metavar="NAME", help="take a patch out of patches.ini")
    parser.add_argument("--dry-run", action="store_true", help="print the plan, send nothing")
    parser.add_argument(
        "--date",
        type=datetime.date.fromisoformat,
        default=datetime.datetime.now(datetime.UTC).date(),
        help="the date of the new versions (default: today, UTC)",
    )
    args = parser.parse_args(argv)
    try:
        lines = publish(args.src, args.source, Target(args.to), args.date.isoformat(), args.remove, args.dry_run)
    except (PatchError, ReceiverError) as error:
        sys.exit(f"publish: {error}")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
