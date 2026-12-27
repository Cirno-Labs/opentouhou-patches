import json
import pathlib

import pytest

from import_thpatch.games import GAMES
from import_thpatch.thcrap import export, stack


def write_patch(repos: pathlib.Path, ref: str, dependencies: list[str], files: dict[str, str]) -> None:
    folder = repos / ref
    folder.mkdir(parents=True)
    (folder / "patch.js").write_text(json.dumps({"id": ref.split("/")[1], "dependencies": dependencies}))
    (folder / "files.js").write_text("{}")
    for path, text in files.items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text(text)


def mirror(tmp_path: pathlib.Path) -> pathlib.Path:
    repos = tmp_path / "mirror"
    write_patch(repos, "thpatch/lang_en", ["nmlgc/base_tsa", "script_latin"], {"th06/msg1.dat.jdiff": "{}"})
    write_patch(repos, "thpatch/lang_de", ["lang_en"], {})
    write_patch(repos, "nmlgc/base_tsa", [], {"th06.js": "{}"})
    write_patch(repos, "nmlgc/script_latin", ["base_tsa"], {"fonts/a.ttf": "font"})
    return repos


def test_a_stack_puts_each_patch_after_its_dependencies(tmp_path: pathlib.Path) -> None:
    repos = mirror(tmp_path)
    assert stack(repos, "thpatch/lang_de") == [
        "nmlgc/base_tsa",
        "nmlgc/script_latin",
        "thpatch/lang_en",
        "thpatch/lang_de",
    ]


def test_export_copies_each_patch_whole_and_unlisted(tmp_path: pathlib.Path) -> None:
    out = tmp_path / "out"
    names = export(mirror(tmp_path), out, ["en"])
    assert names == ["thcrap.nmlgc.base_tsa", "thcrap.nmlgc.script_latin", "thcrap.thpatch.lang_en"]
    lang_en = out / "thcrap.thpatch.lang_en"
    assert sorted(p.relative_to(lang_en).as_posix() for p in lang_en.rglob("*") if p.is_file()) == [
        "files.js",
        "patch.ini",
        "patch.js",
        "th06/msg1.dat.jdiff",
    ]
    ini = (lang_en / "patch.ini").read_text().splitlines()
    assert ini == ["title = thpatch/lang_en (thpatch, for thcrap)", f"games = {' '.join(sorted(GAMES))}", "listed = no"]


def test_export_refuses_before_it_copies(tmp_path: pathlib.Path) -> None:
    repos = mirror(tmp_path)
    out = tmp_path / "out"
    (out / "thcrap.thpatch.lang_en").mkdir(parents=True)
    with pytest.raises(FileExistsError, match="is there already"):
        export(repos, out, ["en"])
    assert sorted(p.name for p in out.iterdir()) == ["thcrap.thpatch.lang_en"]
    (out / "thcrap.thpatch.lang_en").rmdir()
    (repos / "thpatch/lang_en/patch.ini").write_text("title = x\n")
    with pytest.raises(FileExistsError, match="patch.ini of its own"):
        export(repos, out, ["en"])
    assert list(out.iterdir()) == []
