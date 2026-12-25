import json
import pathlib

from import_thpatch.__main__ import main
from import_thpatch.convert import dialogue_section, ending_section, music_section
from import_thpatch.games import GAMES
from import_thpatch.stack import PatchStack, key_of_name, merge
from import_thpatch.text import escape, plain_text


def write(path: pathlib.Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value if isinstance(value, str) else json.dumps(value), encoding="utf-8")


def make_repos(root: pathlib.Path) -> pathlib.Path:
    write(root / "nmlgc/base_tsa/patch.js", {"id": "base_tsa"})
    write(root / "nmlgc/base_tsa/global.js", {"tlnotes": {"reference_resolution": [1280, 960], "valign": "bottom"}})
    write(root / "nmlgc/base_tsa/th07/stringlocs.v1.00b.js", {"Rx98518": "song"})
    write(root / "nmlgc/base_tsa/th07/data/ascii/ascii.png", "low")
    write(root / "nmlgc/script_latin/patch.js", {"dependencies": ["base_tsa"], "fonts": {"Cirno.ttf": True}})
    write(root / "nmlgc/script_latin/Cirno.ttf", "font")
    write(root / "nmlgc/script_latin/global.js", {"font": "Touhou Biolinum"})
    write(root / "thpatch/lang_en/patch.js", {"dependencies": ["nmlgc/base_tsa", "nmlgc/script_latin"]})
    write(root / "thpatch/lang_en/stringdefs.js", "// comment\n{song: 'BGM: <r$x$y>%s\u0014note', 'Music Room Numbered Title': 'No.%d %s',}")
    write(root / "thpatch/lang_en/themes.js", {"th07_01": "Theme One"})
    write(root / "thpatch/lang_en/th07/musiccmt.js", {"1": ["@", "Line"]})
    write(root / "thpatch/lang_en/th07/spells.js", {"0": "Sign A", "x": "skipped"})
    write(root / "thpatch/lang_en/th07/msg1.dat.jdiff", {"0": {"10_0": ["Hi", None, " there"], "12_h1_0": ["Name"]}})
    write(root / "thpatch/lang_en/th07/end00.end.jdiff", {"3": {"lines": []}})
    write(root / "thpatch/lang_en/th07/data/ascii/ascii.png", "high")
    write(root / "thpatch/lang_en/th07/data/st01.anm", "not an interface ANM")
    return root


def test_key_of_name_drops_the_build() -> None:
    assert key_of_name("StringLocs.v1.02h.js", "v1.02h") == ("stringlocs.js", True)
    assert key_of_name("th06.v1.02hx.js", "v1.02h") == ("th06.v1.02hx.js", False)


def test_merge_joins_objects_and_replaces_the_rest() -> None:
    tree = {"a": {"x": 1}, "b": [1, 2]}
    merge(tree, {"a": {"y": 2}, "b": [3]})
    assert tree == {"a": {"x": 1, "y": 2}, "b": [3]}


def test_plain_text_drops_markup_and_notes() -> None:
    assert plain_text("a<ruby$base$top>b<s$x$y>c\u0014note") == "abasebc"
    assert plain_text("<open") == "<open"


def test_escape_keeps_edges() -> None:
    assert escape("  a#b\\\n ") == "\\s\\sa\\#b\\\\\\n\\s"


def test_dialogue_flattens_boxes() -> None:
    edits = dialogue_section({"0": {"10_0": ["Hi", None, "x", None], "12_h1_1": {"lines": ["N", "M"]}, "07_0": ["no"]}})
    assert edits == ["line 0.10.0.0 Hi", "delete 0.10.0.1", "line 0.10.0.2 x", "name 0.12.1.0 N", "name 0.12.1.1 M"]
    assert dialogue_section({"1": {"5_0": []}}) == ["delete 1.5.0.0"]


def test_ending_clears_an_empty_block() -> None:
    assert ending_section({"3": {"lines": []}, "4": {"lines": ["", "@"]}}) == ["delete 3.0", "line 4.0", "line 4.1 @"]


def test_import_writes_the_patch(tmp_path: pathlib.Path) -> None:
    repos = make_repos(tmp_path / "repos")
    main([str(repos), str(tmp_path / "out"), "--source", "abc1234", "--game", "th07"])
    out = tmp_path / "out/en"
    text = (out / "th07/translation.txt").read_text()
    assert "STAGE_CLEAR_TITLE = BGM: x%s" in text
    assert "[spells]\n0 = Sign A\n" in text
    assert "1.title = Theme One\n1.2 = No.1 Theme One\n1.3 = Line\n1.4 =\n" in text
    assert "reference_width = 1280\nreference_height = 960\nvalign = bottom" in text
    assert "[layout]\nfont = Touhou Biolinum" in text
    assert "latin" not in text
    assert "[data/msg1.dat]\nline 0.10.0.0 Hi\ndelete 0.10.0.1\nline 0.10.0.2 \\sthere\nname 0.12.0.0 Name" in text
    assert "[data/end00.end]\ndelete 3.0" in text
    assert (out / "th07/data/ascii/ascii.png").read_text() == "high"
    assert not (out / "th07/data/st01.anm").exists()
    assert not (out / "fonts").exists()
    manifest = (out / "patch.ini").read_text()
    assert "version = thpatch-abc1234\nlanguage = en\nneeds = latin\ngames = th07\n" in manifest
    assert "credits = credits.txt" in manifest
    assert "thpatch/lang_en" in (out / "credits.txt").read_text()


def test_import_puts_nmlgc_files_in_latin(tmp_path: pathlib.Path) -> None:
    repos = make_repos(tmp_path / "repos")
    main([str(repos), str(tmp_path / "out"), "--source", "abc1234", "--game", "th07"])
    out = tmp_path / "out/latin"
    assert (out / "th07/translation.txt").read_text().endswith("[layout]\nlatin = yes\n")
    assert (out / "th07/data/ascii/ascii.png").read_text() == "low"
    assert (out / "fonts/cirno.ttf").read_text() == "font"
    manifest = (out / "patch.ini").read_text()
    assert "needs" not in manifest
    assert "language" not in manifest
    assert "games = th07\nfonts = fonts/cirno.ttf\ncredits = credits.txt\n" in manifest


def test_music_rows_start_below_base_tsa(tmp_path: pathlib.Path) -> None:
    repos = make_repos(tmp_path / "repos")
    stack = PatchStack(repos, "thpatch/lang_en", "th07", "v1.00b", True)
    rows = music_section(GAMES["th07"], stack)
    assert "1.1 = No.1 Theme One" not in rows
    assert rows[1:4] == ["1.title = Theme One", "1.2 = No.1 Theme One", "1.3 = Line"]
