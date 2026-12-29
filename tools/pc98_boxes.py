"""Checks that the PC-98 translations fit their text boxes.

    pc98_boxes.py [LANG_DIR ...]
        Lays out every translated line of th02-th05's dialogue, endings,
        cutscenes and music room as the port draws it, and reports each
        line that leaves its box. Without arguments it checks every
        lang_* folder of this repository. Exits with 1 when it finds one.

Widths count half-width columns: an ASCII glyph takes one and a
full-width glyph (a wave dash, a gaiji, a character outside CP932) two.
Dialogue and music room rows have a fixed width. Cutscene and ending text
wraps as the port wraps it (src/pc98/zun/glyphs.h): words of half-width
glyphs wrap whole, full-width glyphs one at a time. The check lays out
each span from the top of its box, so a span that shares a box with the
spans before it can still overflow; only the game data says which do.
"""

import pathlib
import sys
import tomllib

ROOT = pathlib.Path(__file__).resolve().parent.parent

# A cutscene box, in pixels: the text starts at x 80, a wrapped row at
# x 144 under the speaker's name, and the pen moves to the next row when
# a glyph reaches x 560. The box holds 4 rows of 16 pixels; text past
# them waits for a key and clears the box.
CUTSCENE_LEFT = 80
CUTSCENE_NAME_LEFT = 144
CUTSCENE_RIGHT = 560
CUTSCENE_ROWS = 4
COLUMN = 8

# Each game's fixed boxes: (columns of a row, rows of a box). A dialogue
# key is "<box>.<row>"; a music room comment row is "rows.<row>".
DIALOGUE = {"th02": (36, 2), "th04": (30, 3), "th05": (30, 3)}
ENDING_ROW = {"th02": 44}
MUSIC = {"th02": (40, 20), "th03": (40, 20), "th04": (38, 20), "th05": (38, 10)}
# th05's title row may take one column more than the original's title,
# and at least 36; without the game data the check allows the row's 38.
MUSIC_TITLE = {"th02": 40, "th03": 40, "th04": 38, "th05": 38}
# th02's music room lists its tracks from x 16 and starts the comments at
# x 312: a track name of more than 36 columns runs into them.
TRACK_NAME = ("th02", "music", "room_track_", 36)
# th03's winner messages: rows of 58 columns, 3 to a message.
WINNER = (58, 3)


def glyph_columns(char: str) -> int:
    """The columns of one character's glyph; one CP932 has no cell for
    draws as a full-width blank."""
    try:
        return len(char.encode("cp932"))
    except UnicodeEncodeError:
        return 2


def pieces(value: str | list) -> list[tuple[str, int]]:
    """Splits a line's value into glyphs and line breaks: (character,
    columns), with a column count of 0 for a line break. A box command
    ends the box as "\\f", also with 0 columns. Other commands than
    gaiji draw nothing."""
    out: list[tuple[str, int]] = []
    for item in value if isinstance(value, list) else [value]:
        if isinstance(item, str):
            out += [(c, 0 if c == "\n" else glyph_columns(c)) for c in item]
        elif "gaiji" in item:
            out.append(("\0", 2))
        elif item.get("box"):
            out.append(("\f", 0))
        elif "text" in item:
            out += pieces(item["text"])
    return out


def is_word_part(char: str, columns: int) -> bool:
    return columns == 1 and not char.isspace()


def cutscene_rows(value: str | list) -> int:
    """The rows of a cutscene box that the line's glyphs reach, laid out
    from the top of the box; a box command starts the next box."""
    glyphs = pieces(value)
    x = CUTSCENE_LEFT
    row = 0
    reached = 0
    for i, (char, columns) in enumerate(glyphs):
        if columns == 0:
            x = CUTSCENE_LEFT
            row = 0 if char == "\f" else row + 1
            continue
        reached = max(reached, row + 1)
        x += columns * COLUMN
        word = 0
        for next_char, next_columns in glyphs[i + 1 :]:
            if not is_word_part(next_char, next_columns):
                break
            word += COLUMN
        wrap = (
            not is_word_part(char, columns)
            and x < CUTSCENE_RIGHT < x + word
            and word <= CUTSCENE_RIGHT - CUTSCENE_NAME_LEFT
        )
        if x >= CUTSCENE_RIGHT or wrap:
            x = CUTSCENE_NAME_LEFT
            row += 1
    return reached


def row_width(value: str | list) -> int:
    """The columns of the widest row of a line, split at line breaks."""
    widest = 0
    width = 0
    for _, columns in pieces(value):
        width = 0 if columns == 0 else width + columns
        widest = max(widest, width)
    return widest


def check_row(where: str, value: str | list, room: int) -> int:
    width = row_width(value)
    if width <= room:
        return 0
    print(f"{where}: row is {width} columns, over {room}")
    return 1


def check_index(where: str, index: str, rows: int) -> int:
    if index.isdigit() and int(index) < rows:
        return 0
    print(f"{where}: row {index} is past the box's {rows} rows")
    return 1


def check_cutscene(where: str, value: str | list) -> int:
    rows = cutscene_rows(value)
    if rows <= CUTSCENE_ROWS:
        return 0
    print(f"{where}: takes {rows} rows, over the box's {CUTSCENE_ROWS}")
    return 1


def check_lines(game: str, kind: str, name: str, where: str, lines: dict) -> int:
    problems = 0
    for key, value in lines.items():
        if value is False:
            continue
        at = f"{where}: {key}"
        if kind == "msg" and game in DIALOGUE:
            columns, rows = DIALOGUE[game]
            problems += check_row(at, value, columns)
            problems += check_index(at, key.rpartition(".")[2], rows)
        elif kind in ("msg", "end") and game in ENDING_ROW:
            problems += check_row(at, value, ENDING_ROW[game])
        elif kind in ("msg", "end"):
            problems += check_cutscene(at, value)
        elif game == "th03" and name.upper().endswith("TX"):
            problems += check_row(at, value, WINNER[0])
            problems += check_index(at, key.rpartition(".")[2], WINNER[1])
    return problems


def check_music(game: str, where: str, tracks: dict) -> int:
    columns, rows = MUSIC[game]
    problems = 0
    for track, entries in tracks.items():
        title = entries.get("title")
        if isinstance(title, (str, list)):
            problems += check_row(f"{where}: {track}.title", title, MUSIC_TITLE[game])
        for index, value in entries.get("rows", {}).items():
            if value is False:
                continue
            at = f"{where}: {track}.rows.{index}"
            problems += check_row(at, value, columns)
            problems += check_index(at, index, rows)
    return problems


def check_file(path: pathlib.Path, game: str) -> int:
    kind = path.parent.name
    where = str(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path)
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    if kind == "text" and "music" in path.stem.lower():
        return check_music(game, where, data)
    return check_lines(game, kind, path.stem, where, data.get("lines", {}))


def check_track_names(language: pathlib.Path) -> int:
    game, section, prefix, columns = TRACK_NAME
    path = language / game / "strings.toml"
    if not path.exists():
        return 0
    strings = tomllib.loads(path.read_text(encoding="utf-8")).get(section, {})
    where = str(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path)
    problems = 0
    for key, value in strings.items():
        if key.startswith(prefix) and isinstance(value, str):
            problems += check_row(f"{where}: {key}", value.strip(), columns)
    return problems


def check_language(language: pathlib.Path) -> int:
    problems = check_track_names(language)
    for game in ("th02", "th03", "th04", "th05"):
        for kind in ("msg", "end", "text"):
            for path in sorted((language / game / kind).glob("*.toml")):
                problems += check_file(path, game)
    return problems


def main() -> int:
    if any(arg.startswith("-") for arg in sys.argv[1:]):
        print(__doc__)
        return 2
    languages = [pathlib.Path(arg) for arg in sys.argv[1:]]
    if not languages:
        languages = sorted(ROOT.glob("lang_*"))
    problems = sum(check_language(language) for language in languages)
    if problems:
        print(f"{problems} lines leave their boxes")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
