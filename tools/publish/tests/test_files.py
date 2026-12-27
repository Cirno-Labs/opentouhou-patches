import hashlib
import pathlib

import pytest

from publish.files import (
    File,
    PatchError,
    files_txt,
    game_hash,
    game_manifest,
    index_ini,
    is_safe_path,
    parse_files_txt,
    read_patch,
    read_patches,
)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def make_patch(folder: pathlib.Path, files: dict[str, bytes], ini: str = "title = T\ngames = th06 th07\n") -> None:
    folder.mkdir(parents=True)
    (folder / "patch.ini").write_text(ini)
    for path, data in files.items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_bytes(data)


def test_files_txt_lists_every_file_in_byte_order(tmp_path: pathlib.Path) -> None:
    make_patch(tmp_path / "en", {"th06/b.txt": b"b", "th06/B.txt": b"BB", "credits.txt": b"c", "files.txt": b"old"})
    patch = read_patch(tmp_path / "en")
    assert files_txt(patch.files).decode() == (
        f"{sha(b'c')} 1 credits.txt\n{sha(b'BB')} 2 th06/B.txt\n{sha(b'b')} 1 th06/b.txt\n"
    )


def test_files_txt_reads_back(tmp_path: pathlib.Path) -> None:
    make_patch(tmp_path / "en", {"th06/a b.txt": b"x"})
    patch = read_patch(tmp_path / "en")
    assert parse_files_txt(files_txt(patch.files).decode()) == patch.files


def test_game_manifest_holds_the_game_and_shared_files() -> None:
    files = [File(sha(p.encode()), 1, p) for p in ("credits.txt", "fonts/a.ttf", "th06/x", "th07/y", "th99/z")]
    manifest = game_manifest(files, "th06", ["th06", "th07"])
    assert [file.path for file in manifest] == ["credits.txt", "fonts/a.ttf", "th06/x", "th99/z"]
    expected = sha("".join(file.line() + "\n" for file in manifest).encode())
    assert game_hash(manifest) == expected


def test_game_hash_ignores_other_games() -> None:
    shared = File(sha(b"c"), 1, "credits.txt")
    six = File(sha(b"6"), 1, "th06/x")
    games = ["th06", "th07"]
    before = game_hash(game_manifest([shared, six, File(sha(b"7"), 1, "th07/y")], "th06", games))
    after = game_hash(game_manifest([shared, six, File(sha(b"8"), 1, "th07/y")], "th06", games))
    assert before == after


def test_index_lists_title_language_and_games(tmp_path: pathlib.Path) -> None:
    make_patch(tmp_path / "src/latin", {}, "title = Latin\ngames = th06\n")
    make_patch(tmp_path / "src/de", {}, "title = Deutsch\nlanguage = de\ngames = th07\n")
    index = index_ini("", read_patches(tmp_path / "src"), []).decode()
    assert index == "[de]\ntitle = Deutsch\nlanguage = de\ngames = th07\n\n[latin]\ntitle = Latin\ngames = th06\n"


def test_index_keeps_the_other_patches(tmp_path: pathlib.Path) -> None:
    make_patch(tmp_path / "src/de", {}, "title = Deutsch\ngames = th07\n")
    old = "[zz]\ntitle = Z\ngames = th06\n\n[de]\ntitle = Old\n\n[aa]\ntitle = A\nlanguage = aa\n"
    index = index_ini(old, read_patches(tmp_path / "src"), ["zz"]).decode()
    assert index == "[aa]\ntitle = A\nlanguage = aa\n\n[de]\ntitle = Deutsch\ngames = th07\n"


def test_index_leaves_out_an_unlisted_patch(tmp_path: pathlib.Path) -> None:
    make_patch(tmp_path / "src/thcrap.thpatch.lang_en", {}, "title = lang_en\ngames = th06\nlisted = no\n")
    old = "[thcrap.thpatch.lang_en]\ntitle = Old\n\n[aa]\ntitle = A\n"
    index = index_ini(old, read_patches(tmp_path / "src"), []).decode()
    assert index == "[aa]\ntitle = A\n"


def test_listed_must_be_yes_or_no(tmp_path: pathlib.Path) -> None:
    make_patch(tmp_path / "src/en", {}, "title = English\ngames = th06\nlisted = false\n")
    with pytest.raises(PatchError, match="listed = 'false'"):
        read_patches(tmp_path / "src")


@pytest.mark.parametrize(
    "path", ["", "a//b", "./a", "a/..", "a:b", "a\\b", "a*", "a?", 'a"', "a<", "a>", "a|", "a\x01", "a\n"]
)
def test_unsafe_paths_are_refused(path: str) -> None:
    assert not is_safe_path(path)


def test_safe_paths_pass() -> None:
    assert is_safe_path("th06/data/a b.png")


def test_an_unsafe_file_name_fails(tmp_path: pathlib.Path) -> None:
    make_patch(tmp_path / "en", {"th06/a:b.txt": b"x"})
    with pytest.raises(PatchError, match="not a valid path"):
        read_patch(tmp_path / "en")


def test_an_unsafe_patch_name_fails(tmp_path: pathlib.Path) -> None:
    make_patch(tmp_path / "a|b", {})
    with pytest.raises(PatchError, match="not a valid patch name"):
        read_patch(tmp_path / "a|b")


def test_a_patch_needs_games(tmp_path: pathlib.Path) -> None:
    make_patch(tmp_path / "en", {}, "title = T\n")
    with pytest.raises(PatchError, match="no games"):
        read_patch(tmp_path / "en")


def test_a_bad_files_txt_line_fails() -> None:
    with pytest.raises(PatchError, match="line 1"):
        parse_files_txt(f"{sha(b'x')} 1 ../x\n")
