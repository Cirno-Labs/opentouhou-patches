import json
import pathlib
import tomllib

from import_thpatch.__main__ import main
from import_thpatch.convert import (
    dialogue_section,
    ending_section,
    music_section,
    spells_section,
    strings_section,
)
from import_thpatch.games import GAMES
from import_thpatch.stack import PatchStack, key_of_name, merge
from import_thpatch.text import plain_text, toml_file, toml_string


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
    write(
        root / "thpatch/lang_en/stringdefs.js",
        "// comment\n{song: 'BGM: <r$x$y>%s\u0014note', 'Music Room Numbered Title': 'No.%d %s',}",
    )
    write(root / "thpatch/lang_en/themes.js", {"th07_01": "Theme One"})
    write(root / "thpatch/lang_en/th07/musiccmt.js", {"1": ["@", "Line"]})
    write(root / "thpatch/lang_en/th07/spells.js", {"0": "Sign A", "x": "skipped"})
    write(root / "thpatch/lang_en/th07/msg1.dat.jdiff", {"0": {"10_0": ["Hi", None, " there"], "12_h1_0": ["Name"]}})
    write(root / "thpatch/lang_en/th07/end00.end.jdiff", {"3": {"lines": []}})
    write(root / "thpatch/lang_en/th07/data/ascii/ascii.png", "high")
    write(root / "thpatch/lang_en/th07/data/st01.anm", "not an interface ANM")
    write(root / "thpatch/lang_en/th07/data/title/title01.anm", "an interface ANM")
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


def read_toml(path: pathlib.Path) -> dict[str, object]:
    return tomllib.loads(path.read_text(encoding="utf-8"))


def test_toml_string_reads_back() -> None:
    text = '  a#b\\"\n\t\x14note\x7f\u3042 '
    assert tomllib.loads(f"k = {toml_string(text)}") == {"k": text}


def test_toml_file_writes_tables_and_dotted_keys() -> None:
    text = toml_file("head", {"": {"A": "x"}, "1": {"title": "t", "rows.2": "r", "n": 3, "b": True}})
    assert text.startswith("# head\n\nA = ")
    assert tomllib.loads(text) == {"A": "x", "1": {"title": "t", "rows": {"2": "r"}, "n": 3, "b": True}}


def test_dialogue_flattens_boxes() -> None:
    tables = dialogue_section(
        {"0": {"10_0": ["Hi", None, "x", None], "12_h1_1": {"lines": ["N", "M"]}, "07_0": ["no"]}}
    )
    assert tables == {
        "lines": {'"0.10.0.0"': "Hi", '"0.10.0.1"': "", '"0.10.0.2"': "x"},
        "names": {'"0.12.1.0"': "N", '"0.12.1.1"': "M"},
    }
    assert dialogue_section({"1": {"5_0": []}}) == {"lines": {'"1.5.0.0"': ""}}


def test_ending_clears_an_empty_block() -> None:
    tables = ending_section({"3": {"lines": []}, "4": {"lines": ["", "@"]}})
    assert tables == {"lines": {'"3.0"': "", '"4.0"': "", '"4.1"': "@"}}


def test_import_writes_the_patch(tmp_path: pathlib.Path) -> None:
    repos = make_repos(tmp_path / "repos")
    main([str(repos), str(tmp_path / "out"), "--source", "abc1234", "--game", "th07"])
    out = tmp_path / "out/en"
    game = out / "th07"
    for path in game.rglob("*.toml"):
        assert path.read_text().startswith("# Imported from thpatch's lang_en; do not edit.")
        read_toml(path)
    assert not (game / "translation.txt").exists()
    assert not (game / "stages.toml").exists()
    strings = (game / "strings.toml").read_text()
    assert "[stage]\nclear_title = \"BGM: x%s\"" in strings
    assert read_toml(game / "strings.toml")["stage"]["clear_title"] == "BGM: x%s"
    assert read_toml(game / "spells.toml") == {"0": "Sign A"}
    music = read_toml(game / "music.toml")
    assert music["1"] == {
        "title": "Theme One",
        "rows": {"2": "No.1 Theme One", "3": "Line", **{str(n): "" for n in range(4, 9)}},
    }
    assert read_toml(game / "layout.toml") == {"font": "Touhou Biolinum"}
    notes = (game / "notes.toml").read_text()
    assert "reference_width  = 1280\n" in notes
    assert read_toml(game / "notes.toml") == {"reference_width": 1280, "reference_height": 960, "valign": "bottom"}
    assert read_toml(game / "msg/msg1.toml") == {
        "lines": {"0.10.0.0": "Hi", "0.10.0.1": "", "0.10.0.2": " there"},
        "names": {"0.12.0.0": "Name"},
    }
    assert read_toml(game / "end/end00.toml") == {"lines": {"3.0": ""}}
    assert (game / "data/ascii/ascii.png").read_text() == "high"
    assert not (game / "data/st01.anm").exists()
    assert not (game / "data/title/title01.anm").exists()
    assert not (game / "anm").exists()
    assert not (out / "fonts").exists()
    manifest = (out / "patch.ini").read_text()
    assert "version = thpatch-abc1234\nlanguage = en\nneeds = latin\ngames = th07\n" in manifest
    assert "credits = credits.txt" in manifest
    assert "thpatch/lang_en" in (out / "credits.txt").read_text()
    assert "abc1234" not in (out / "credits.txt").read_text()


def test_import_puts_nmlgc_files_in_latin(tmp_path: pathlib.Path) -> None:
    repos = make_repos(tmp_path / "repos")
    main([str(repos), str(tmp_path / "out"), "--source", "abc1234", "--game", "th07"])
    out = tmp_path / "out/latin"
    assert read_toml(out / "th07/layout.toml") == {"latin": True}
    assert sorted(p.name for p in (out / "th07").glob("*.toml")) == ["layout.toml"]
    assert (out / "th07/data/ascii/ascii.png").read_text() == "low"
    assert (out / "fonts/cirno.ttf").read_text() == "font"
    manifest = (out / "patch.ini").read_text()
    assert "needs" not in manifest
    assert "language" not in manifest
    assert "games = th07\nfonts = fonts/cirno.ttf\ncredits = credits.txt\n" in manifest


def test_music_rows_start_below_base_tsa(tmp_path: pathlib.Path) -> None:
    repos = make_repos(tmp_path / "repos")
    stack = PatchStack(repos, "thpatch/lang_en", "th07", "v1.00b", True)
    tables = music_section(GAMES["th07"], stack)
    assert "rows.1" not in tables["1"]
    assert list(tables["1"].items())[:3] == [("title", "Theme One"), ("rows.2", "No.1 Theme One"), ("rows.3", "Line")]


def test_spell_comments_make_a_table_per_card(tmp_path: pathlib.Path) -> None:
    repos = make_repos(tmp_path / "repos")
    write(
        repos / "thpatch/lang_en/th07/spellcomments.js",
        {"0": {"owner": "Cirno", "comment_1": ["One"]}, "2": {"owner": "X"}},
    )
    stack = PatchStack(repos, "thpatch/lang_en", "th07", "v1.00b", True)
    text = toml_file("h", spells_section(stack))
    assert tomllib.loads(text) == {
        "0": {"name": "Sign A", "owner": "Cirno", "rows": {"1": "One", "2": ""}},
        "2": {"owner": "X"},
    }


def make_th10_repos(root: pathlib.Path) -> pathlib.Path:
    write(root / "thpatch/lang_en/patch.js", {})
    write(
        root / "thpatch/lang_en/stringdefs.js",
        {
            "locked": "<r$x$y> locked",
            "Music Room Numbered Title": "No.%d %s",
            "Music Room Note Title": "%d. %s",
        },
    )
    write(root / "thpatch/lang_en/th10/stringlocs.v1.00a.js", {"Rx6ecf4": "locked"})
    write(root / "thpatch/lang_en/themes.js", {"th10_01": "Theme One"})
    write(root / "thpatch/lang_en/th10/musiccmt.js", {"1": ["@", "Line"]})
    return root


def test_th10_strings_keep_markup(tmp_path: pathlib.Path) -> None:
    stack = PatchStack(make_th10_repos(tmp_path), "thpatch/lang_en", "th10", "v1.00a", True)
    assert strings_section(GAMES["th10"], stack)["music"]["room_locked"] == "<r$x$y> locked"


def test_th10_music_titles_are_numbered(tmp_path: pathlib.Path) -> None:
    stack = PatchStack(make_th10_repos(tmp_path), "thpatch/lang_en", "th10", "v1.00a", True)
    tables = music_section(GAMES["th10"], stack)
    assert list(tables["1"].items())[:3] == [("title", "No.1 Theme One"), ("rows.1", "1. Theme One"), ("rows.2", "Line")]


def test_import_writes_each_language(tmp_path: pathlib.Path) -> None:
    repos = make_repos(tmp_path / "repos")
    write(repos / "thpatch/lang_de/patch.js", {"title": "German language pack", "dependencies": ["lang_en"]})
    write(repos / "thpatch/lang_de/th07/spells.js", {"0": "Zeichen A"})
    write(repos / "thpatch/lang_bn/patch.js", {"title": "Bengali language pack", "dependencies": ["base_tsa"]})
    write(repos / "thpatch/lang_bn/th07/spells.js", {"0": "Card"})
    write(repos / "thpatch/lang_xx/patch.js", {"dependencies": ["lang_en"]})
    write(repos / "thpatch/lang_xx/th11/spells.js", {"0": "Other game"})
    write(repos / "thpatch/lang_sr/patch.js", {"dependencies": ["nmglc/twenty_four_hour_clock"]})
    langs = ["--lang", "en", "--lang", "de", "--lang", "bn", "--lang", "xx", "--lang", "sr"]
    main([str(repos), str(tmp_path / "out"), "--source", "abc1234", "--game", "th07", *langs])
    out = tmp_path / "out"
    assert sorted(p.name for p in out.iterdir()) == ["bn", "de", "en", "latin"]
    de = (out / "de/patch.ini").read_text()
    assert de.startswith("title = German (thpatch)\nversion = thpatch-abc1234\nlanguage = de\nneeds = latin\n")
    assert read_toml(out / "de/th07/spells.toml") == {"0": "Zeichen A"}
    assert (out / "de/th07/data/ascii/ascii.png").read_text() == "high"
    assert "thpatch's lang_de patch stack" in (out / "de/credits.txt").read_text()
    assert "needs" not in (out / "bn/patch.ini").read_text()
    assert read_toml(out / "bn/th07/layout.toml") == {"latin": True}
    assert (out / "bn/th07/data/ascii/ascii.png").read_text() == "low"
