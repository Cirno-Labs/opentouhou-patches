"""Copies thpatch's own patches out of a mirror, for the patch store.

    export-thcrap REPOS OUT [--lang CODE ...]

For each language, thpatch/lang_<code> and every patch that it depends
on, found as PatchStack finds them, go to OUT/thcrap.<repo>.<patch>/ as
the mirror holds them: patch.js, files.js and the files at thcrap's own
paths. Each gets a patch.ini that says "listed = no", so that publish
stores it while patches.ini never names it and othpatch never offers
it. The original games load them under thcrap, for a lockstep with the
port that loads the imported patches.
"""

import argparse
import pathlib
import shutil
import sys

from import_thpatch.games import GAMES
from import_thpatch.stack import read_json, resolve

LANGUAGE_REPO = "thpatch/"
STORE_PREFIX = "thcrap."


def store_id(ref: str) -> str:
    """Returns the store id of the patch <repo>/<patch>."""
    return STORE_PREFIX + ref.replace("/", ".", 1)


def stack(repos: pathlib.Path, top: str) -> list[str]:
    """Returns top, <repo>/<patch>, and every patch it depends on, each
    after its dependencies."""
    order: list[str] = []

    def add(ref: str) -> None:
        if ref in order:
            return
        patch_js = read_json(repos / ref / "patch.js")
        if not isinstance(patch_js, dict):
            raise FileNotFoundError(f"{repos / ref}: no patch.js")
        repo = ref.split("/")[0]
        for dependency in patch_js.get("dependencies", []):
            add(resolve(repos, repo, dependency))
        if ref not in order:
            order.append(ref)

    add(top)
    return order


def export(repos: pathlib.Path, out: pathlib.Path, langs: list[str]) -> list[str]:
    """Writes the patches of the stacks of langs into out; returns their
    store ids."""
    refs = dict.fromkeys(ref for code in langs for ref in stack(repos, f"{LANGUAGE_REPO}lang_{code}"))
    for ref in refs:
        if (repos / ref / "patch.ini").exists():
            raise FileExistsError(f"{repos / ref} holds a patch.ini of its own")
        if (out / store_id(ref)).exists():
            raise FileExistsError(f"{out / store_id(ref)} is there already")
    names = []
    for ref in refs:
        name = store_id(ref)
        target = out / name
        shutil.copytree(repos / ref, target)
        ini = target / "patch.ini"
        ini.write_text(f"title = {ref} (thpatch, for thcrap)\ngames = {' '.join(sorted(GAMES))}\nlisted = no\n")
        names.append(name)
    return names


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("repos", type=pathlib.Path, help="a thpatch mirror, as fetch-thpatch keeps it")
    parser.add_argument("out", type=pathlib.Path)
    parser.add_argument("--lang", action="append", help="a thpatch language code; en by default")
    args = parser.parse_args(argv)
    try:
        names = export(args.repos, args.out, args.lang or ["en"])
    except (OSError, ValueError) as exc:
        sys.exit(f"export-thcrap: {exc}")
    print("\n".join(names))


if __name__ == "__main__":
    main()
