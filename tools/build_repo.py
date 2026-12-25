#!/usr/bin/env python3
"""Builds the served repository: repo.js, and files.js for each patch.

A patch is a folder holding patch.js. Its files.js maps every other file
under the folder, by its path in the folder, to its CRC-32, which is
what othpatch's updater compares with its own copy.
"""

import argparse
import json
import shutil
import zlib
from pathlib import Path

SERVER = "https://patches.opentouhou.org/"
GENERATED = ("files.js",)


def crc32(path: Path) -> int:
    crc = 0
    with path.open("rb") as file:
        while chunk := file.read(1 << 16):
            crc = zlib.crc32(chunk, crc)
    return crc


def patch_files(patch: Path) -> dict[str, int]:
    files = {}
    for path in sorted(patch.rglob("*")):
        if not path.is_file():
            continue
        name = path.relative_to(patch).as_posix()
        if name == "patch.js" or name in GENERATED:
            continue
        files[name] = crc32(path)
    return files


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=4, ensure_ascii=False) + "\n")


def build(source: Path, output: Path, server: str) -> None:
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)
    repo = json.loads((source / "repo.js").read_text())
    repo["servers"] = [server]
    patches = {}
    for patch_js in sorted(source.glob("*/patch.js")):
        patch = patch_js.parent
        meta = json.loads(patch_js.read_text())
        patches[meta["id"]] = meta["title"]
        shutil.copytree(patch, output / patch.name)
        write_json(output / patch.name / "files.js", patch_files(patch))
    repo["patches"] = patches
    write_json(output / "repo.js", repo)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="the patches checkout")
    parser.add_argument("output", type=Path, help="the folder to serve")
    parser.add_argument("--server", default=SERVER)
    args = parser.parse_args()
    build(args.source, args.output, args.server)


if __name__ == "__main__":
    main()
