"""Lists th05's translatable text by translation key, and checks a translation.

    th05_text.py dump GAME_DIR OUT_DIR
        Writes one file per data file to OUT_DIR, each line "KEY<tab>text",
        keyed the way the port's translator keys it
        (src/th05/assets/translator/apply.h). OUT_DIR holds the game's own
        text: keep it out of git.
    th05_text.py check PACK GAME_DIR STRINGS_H
        PACK is the game's folder of the language pack, such as
        lang_en/th05.
        Reports sections and keys the port lacks, missing keys, strings
        whose printf conversions differ from the defaults in STRINGS_H,
        dialogue rows wider than a box or boxes with too many rows, and
        menu, music room and verdict text that reaches further than the
        original's.

Nothing here holds game text; it is all read from the user's files.
"""

import pathlib
import re
import sys

import pc98_legacy

OPENING = "怪綺談1.DAT"
GAME = "怪綺談2.DAT"
MUSIC = "MUSIC.DAT"
CHARACTERS = 4
ENDINGS = 3
MUSIC_TRACKS = (14, 18, 24, 28, 23)
MUSIC_LINES = 10
MUSIC_LINE_SIZE = 40
# The columns of a dialogue row: a box clears 30 half-width columns, from
# the text's left edge to the portrait on its side, and the original's
# rows fill them. Wider rows run into the HUD and stay there. A box
# holds 3 rows.
DIALOGUE_LINE_WIDTH = 30
DIALOGUE_BOX_ROWS = 3
# The titles a stage shows as it starts, from its STD: 0 the stage's,
# centered on column 28 of the 48-column playfield (columns 4-51), and
# 1 and 2 its song's and its boss song's, which end at column 50 behind
# a note gaiji and a space that start 3 columns before them.
STAGES = 7
STAGE_TITLES = 3
STAGE_TITLE_WIDTHS = {"0": 48, "1": 44, "2": 44}
# The columns of an ending row: the text runs from x 80 in 16-pixel
# cells and wraps when the next cell would start at x 560, so a row of
# 30 cells wraps onto the next row and pushes the rest down. 29 cells
# of two columns stay on their own row.
ENDING_LINE_WIDTH = 58
# The menu's help line is right-aligned at x 624: a full-width glyph leaves
# its cell's right edge blank, a half-width one inks it, so ours end in a
# blank column.
RIGHT_ALIGNED_STRINGS = "MAIN_MENU_HELP_"
# The music room's game title sits between arrows drawn on the picture:
# ours keep inside the columns the original's text takes. A track name
# keeps inside the selection box, as wide as the original's row.
SPAN_STRINGS = "MUSIC_ROOM_GAME_"
BOXED_STRINGS = "MUSIC_ROOM_TRACK_"
# A music room comment starts at x 320; the original's rows take at most
# 38 columns. A title row takes no more than the original's, or 36.
MUSIC_LINE_WIDTH = 38
MUSIC_TITLE_WIDTH = 36
# The verdict's units sit at x 608 in the game-over layout, 4 columns
# before the right edge, and the warning in its last row: these strings
# get no more columns than the original's.
VERDICT_ART_STRINGS = (
    "VERDICT_TIMES", "VERDICT_POINT", "VERDICT_PERCENT", "VERDICT_DOT",
    "VERDICT_UNKNOWN_SCORE", "VERDICT_UNKNOWN_SKILL",
)
VERDICT_ENTRIES = 35
VERDICT_SIZE = 30


def read_archive(path: pathlib.Path) -> dict[str, bytes]:
    """Reads a rolling-key PF archive (src/pc98/zun/pf.c) into name -> bytes."""
    data = path.read_bytes()
    size = int.from_bytes(data[0:2], "little")
    count = int.from_bytes(data[4:6], "little")
    key = int.from_bytes(data[6:8], "little")
    directory = bytearray(data[16:16 + size])
    for i in range(size):
        directory[i] ^= key
        key = (key - directory[i]) & 0xFF
    files = {}
    for i in range(count):
        record = directory[i * 32:(i + 1) * 32]
        compressed = int.from_bytes(record[0:2], "little") == 0x9595
        entry_key = record[2]
        name = record[3:16].split(b"\0")[0].decode("cp932").lower()
        packed = int.from_bytes(record[16:18], "little")
        decoded = int.from_bytes(record[18:20], "little")
        offset = int.from_bytes(record[20:24], "little")
        out = bytearray()
        previous = -1
        at = offset
        while at < offset + packed:
            value = data[at] ^ entry_key
            at += 1
            out.append(value)
            if compressed and value == previous and at < offset + packed:
                out.extend([value] * (data[at] ^ entry_key))
                at += 1
            previous = value
        files.setdefault(name, bytes(out[:decoded]))
    return files


def is_separator(value: int) -> bool:
    return value <= 32 or value == 127


class Cursor:
    def __init__(self, data: bytes) -> None:
        self.data = data
        self.at = 0

    def more(self) -> bool:
        return self.at < len(self.data)

    def peek(self) -> int:
        return self.data[self.at] if self.more() else 0

    def take(self) -> int:
        value = self.data[self.at]
        self.at += 1
        return value

    def number(self) -> str:
        digits = ""
        while len(digits) < 3 and 48 <= self.peek() <= 57:
            digits += chr(self.take())
        return digits

    def name(self) -> str:
        out = bytearray()
        while self.more():
            value = self.take()
            if is_separator(value):
                break
            out.append(value)
        return out.decode("cp932", "replace")


def dump_dialogue(data: bytes, character: int) -> list[tuple[str, str]]:
    """Keys one character's TX2 script "<character>.<box>.<line>"
    (loaders/scripts.c, translator/dialogue.c)."""
    first = int.from_bytes(data[character * 2:character * 2 + 2], "little")
    end = int.from_bytes(data[character * 2 + 2:character * 2 + 4], "little")
    units: list[tuple[str, str]] = []
    box, line, in_box, open_span = -1, 0, False, False
    pending = ""
    at = first
    while at < end:
        c = data[at]
        at += 1
        kind, marker = "skip", ""
        if c == 0xFF:
            kind = "key" if in_box else "stop"
            in_box = False
        elif c in (0, 1):
            marker = f"{{side{c}}}"
        elif c in (2, 9, 10, 12):
            value = data[at]
            at += 1
            names = {2: "face", 9: "wo", 10: "wi", 12: "ga"}
            kind = "gaiji" if c == 12 else "other"
            marker = f"{{{names[c]}{value}}}"
        elif c in (3, 5):
            name_end = data.index(0, at)
            marker = f"{{{'load' if c == 3 else 'music'} {data[at:name_end].decode()}}}"
            at = name_end + 1
        elif c == 4:
            marker = "{clear}"
        elif c == 6:
            marker = f"{{sprite{data[at + 4]}}}"
            at += 5
        elif c == 0x0B:
            kind = "line"
        elif c == 0x0D:
            kind = "skip" if in_box else "box"
            in_box = True
        elif c == 0x0E:
            kind = "wipe"
        elif in_box:
            kind = "text"
            marker = data[at - 1:at + 1].decode("cp932", "replace")
            at += 1
        if open_span and kind in ("line", "box", "wipe", "key", "stop"):
            open_span = False
            line += 1
        if kind == "box":
            box += 1
            line = 0
            continue
        if kind in ("text", "gaiji"):
            if not open_span:
                open_span = True
                units.append((f"{character}.{box}.{line}", pending))
                pending = ""
            units[-1] = (units[-1][0], units[-1][1] + marker)
        elif open_span:
            units[-1] = (units[-1][0], units[-1][1] + marker)
        else:
            pending += marker
    return units


INLINE_GAIJI = {"t": 9, "h": 6, "?": 8}


def dump_cutscene(data: bytes) -> list[tuple[str, str]]:
    """Keys an ending by span number (loaders/cutscene.c, translator/cutscene.c)."""
    cursor = Cursor(data)
    units: list[tuple[str, str]] = []
    open_span = False

    def glyph(text: str) -> None:
        nonlocal open_span
        if not open_span:
            open_span = True
            units.append((str(len(units)), ""))
        units[-1] = (units[-1][0], units[-1][1] + text)

    while cursor.more():
        value = cursor.take()
        if is_separator(value):
            continue
        if value == 0x40:
            sub = chr(cursor.peek()).lower()
            if sub in INLINE_GAIJI:
                cursor.take()
                number = str(INLINE_GAIJI[sub])
            elif sub == "!":
                cursor.take()
                number = "7"
                if chr(cursor.peek()) in "!?":
                    number = "10" if chr(cursor.take()) == "!" else "11"
            else:
                number = cursor.number() or "3"
            glyph("{ga" + number + "}")
            continue
        if value != 0x5C:
            glyph(bytes([value, cursor.take()]).decode("cp932", "replace"))
            continue
        op = chr(cursor.take()).lower()
        sub = chr(cursor.peek()).lower()
        if op == "$":
            break
        if op in "ns":
            if sub == "-":
                cursor.take()
            else:
                cursor.number()
            open_span = False
            continue
        marker = op
        if op == "c" and sub == "=":
            cursor.take()
            code = bytes([cursor.take(), cursor.take()]).decode("cp932", "replace")
            cursor.take()
            marker = "c=" + code + cursor.number()
        elif op in "vwf" and sub in "piomk":
            cursor.take()
            if op == "w" and sub == "m" and chr(cursor.peek()) == "k":
                cursor.take()
            marker = op + sub + cursor.number()
            if chr(cursor.peek()) == ",":
                cursor.take()
                marker += "," + cursor.number()
        elif op in "pm" and sub in "=@-p,$*":
            cursor.take()
            marker = op + sub + (cursor.name() if sub == "," else "")
        elif op == "=":
            if sub == "=":
                cursor.take()
            marker = "=" + cursor.number()
            if chr(cursor.peek()) == ",":
                cursor.take()
                marker += "," + cursor.number()
        elif op in "cbvwtgke":
            marker = op + cursor.number()
        if open_span:
            units[-1] = (units[-1][0], units[-1][1] + "{" + marker + "}")
    return units


def dump_music(data: bytes, tracks: int) -> list[tuple[str, str]]:
    units = []
    for track in range(tracks):
        for line in range(MUSIC_LINES):
            at = (track * MUSIC_LINES + line) * MUSIC_LINE_SIZE
            raw = data[at:at + 38].split(b"\0")[0]
            if raw and not (line != 0 and raw[:1] == b";"):
                units.append((f"{track}.{line}", raw.decode("cp932", "replace")))
    return units


def dump_verdict(data: bytes) -> list[tuple[str, str]]:
    units = []
    for i in range(VERDICT_ENTRIES):
        raw = data[i * VERDICT_SIZE:i * VERDICT_SIZE + 28].split(b"\0")[0]
        units.append((str(i), raw.decode("cp932", "replace")))
    return units


def dump_stage_titles(data: bytes) -> list[tuple[str, str]]:
    """The stage title, stage song and boss song after an STD's size word."""
    units = []
    at = 2
    for i in range(STAGE_TITLES):
        end = data.index(0, at)
        units.append((str(i), data[at:end].decode("cp932", "replace")))
        at = end + 1
    return units


def stage_paths() -> list[str]:
    return [f"main/ST0{stage}.STD" for stage in range(STAGES)]


def dialogue_paths() -> list[str]:
    return [f"main/_DM0{stage}.TX2" for stage in (0, 1, 2, 3, 4, 5, 6, 8, 9)]


def ending_paths() -> list[str]:
    return [
        f"op/_ED{e}{c}.TXT" for e in range(ENDINGS) for c in range(CHARACTERS)
    ]


def music_paths() -> list[str]:
    return [f"music/_music{game}.txt" for game in range(len(MUSIC_TRACKS))]


def all_units(game: pathlib.Path) -> dict[str, list[tuple[str, str]]]:
    archives = {
        "op": read_archive(game / OPENING),
        "main": read_archive(game / GAME),
        "music": read_archive(game / MUSIC),
    }

    def file(path: str) -> bytes:
        prefix, name = path.split("/")
        return archives[prefix][name.lower()]

    units = {}
    for path in dialogue_paths():
        data = file(path)
        units[path] = [
            unit for c in range(CHARACTERS) for unit in dump_dialogue(data, c)
        ]
    for path in ending_paths():
        units[path] = dump_cutscene(file(path))
    for path, tracks in zip(music_paths(), MUSIC_TRACKS):
        units[path] = dump_music(file(path), tracks)
    for path in stage_paths():
        units[path] = dump_stage_titles(file(path))
    units["op/_UDE.TXT"] = dump_verdict(file("op/_UDE.TXT"))
    return units


def read_strings(header: pathlib.Path) -> dict[str, str]:
    source = header.read_text(encoding="utf-8").replace("\\\n", "\n")
    pattern = r'STRING\(\s*([A-Z0-9_]+)\s*,((?:\s*"(?:[^"\\]|\\.)*")+)\s*\)'
    return {
        match.group(1): "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', match.group(2)))
        for match in re.finditer(pattern, source)
    }


def row_widths(text: str) -> list[int]:
    """The columns of each row of a text written in escapes."""
    escapes = {"s": " ", "t": " ", "n": "\n", "#": "#", "\\": "\\"}
    plain = re.sub(r"\\(.)", lambda m: escapes.get(m.group(1), ""), text)
    return [len(row.encode("cp932", "replace")) for row in plain.split("\n")]


def span(text: str) -> tuple[int, int]:
    """The first and last inked column of a one-row text, from 0."""
    plain = text.replace("\\s", " ")
    left = len(plain) - len(plain.lstrip(" 　"))
    left = len(plain[:left].encode("cp932", "replace"))
    return left, len(plain.rstrip(" 　").encode("cp932", "replace")) - 1


def string_problems(key: str, text: str, default: str) -> list[str]:
    """Where a [strings] row reaches further than the original's."""
    found = []
    if key.startswith(RIGHT_ALIGNED_STRINGS) and not text.endswith("\\s"):
        found.append(f"{key} is right-aligned: end it with \\s")
    if key.startswith(RIGHT_ALIGNED_STRINGS):
        width, limit = max(row_widths(text)), max(row_widths(default))
        if width > limit:
            found.append(f"{key} is {width} columns, over the original's {limit}")
    if key.startswith(SPAN_STRINGS):
        ours, theirs = span(text), span(default)
        if ours[0] < theirs[0] or ours[1] > theirs[1]:
            found.append(f"{key} inks columns {ours[0]}-{ours[1]}, outside the original's {theirs[0]}-{theirs[1]}")
    if key.startswith(BOXED_STRINGS):
        last, box = span(text)[1], max(row_widths(default))
        if last >= box:
            found.append(f"{key} inks column {last}, past the {box}-column box")
        if re.match(r"No\.\d+(?![\d ])", text):
            found.append(f"{key} runs its number into the title: put a space after No.N")
    if key in VERDICT_ART_STRINGS:
        width = max(row_widths(text))
        limit = max(row_widths(default))
        if width > limit:
            found.append(f"{key} is {width} columns, over the original's {limit}")
    return found


CONVERSION = re.compile(
    r"%(?:%|[-+ #0']*(\*|\d*)(?:\.(\*|\d*))?([hlLqjzt]*)([diouxXeEfFgGaAcspn]))"
)


def conversions(text: str) -> list[tuple[int, str, str]] | None:
    """The printf conversions of text, or None for a malformed one
    (Str_TakesSameArguments in src/core/base/string.c)."""
    found = []
    at = text.find("%")
    while at >= 0:
        match = CONVERSION.match(text, at)
        if match is None:
            return None
        if match.group(4):
            stars = (match.group(1) == "*") + (match.group(2) == "*")
            found.append((stars, match.group(3), match.group(4)))
        at = text.find("%", match.end())
    return found


def same_conversions(text: str, default: str) -> bool:
    """Whether the port takes text in place of default: a malformed
    conversion in either passes only as the default itself."""
    ours, theirs = conversions(text), conversions(default)
    if ours is None or theirs is None:
        return text == default
    return ours == theirs


# The pictures with Japanese lettering that `image` edits redraw. The
# all-cast roll never shows EXED02, so an edit of it would be dead.
PICTURES = {
    "op/op1.pi", "op/ms.pi", "op/cong1.pi", "op/hi01.pi", "main/eye.cdg",
    "zun.com",
    *(f"op/sl{n:02}.cdg" for n in range(5)),
    *(f"op/stf{n:02}.cdg" for n in (0, 4, 7, 8)),
    *(f"op/{kind}{n:02}.pi" for kind in ("ed", "exed") for n in range(1, 17)),
    *(f"op/edbk{n}.pi" for n in range(3)),
} - {"op/exed02.pi"}


def check(translation: pathlib.Path, game: pathlib.Path, header: pathlib.Path) -> int:
    units = all_units(game)
    keys = {path.lower(): {key for key, _ in found} for path, found in units.items()}
    section_paths = {path.lower(): path for path in units}
    for path, tracks in zip(music_paths(), MUSIC_TRACKS):
        keys[path] |= {
            f"{track}.{line}" for track in range(tracks) for line in range(MUSIC_LINES)
        }
    strings = read_strings(header)
    problems = 0
    seen_strings: set[str] = set()
    used: dict[str, set[str]] = {}
    section = None
    rows: dict[tuple[str, str], tuple[str, str]] = {}
    row_key = None
    music_rows: dict[tuple[str, int, int], tuple[str, str]] = {}
    for where, raw in pc98_legacy.lines(translation, keys):
        line = re.sub(r"(^|[ \t])#.*", "", raw).rstrip()
        if not line.strip():
            continue
        if line.startswith("["):
            section = line.strip("[]").replace("\\", "/").lower()
            if section != "strings" and section not in keys and section not in PICTURES:
                print(f"{where}: unknown section [{section}]")
                problems += 1
            row_key = None
            continue
        if line[0] in " \t":
            if row_key is not None:
                command, _, text = line.strip().partition(" ")
                where_row, row = rows[row_key]
                if command == "gaiji":
                    row += "  "  # a gaiji takes two columns
                elif command == "text":
                    row += text.strip()
                rows[row_key] = (where_row, row)
            continue
        row_key = None
        if line.split()[0] in ("game", "language"):
            continue
        if section == "strings":
            key, _, text = line.partition("=")
            key = key.strip()
            if key not in strings:
                print(f"{where}: unknown string {key}")
                problems += 1
            elif key in seen_strings:
                print(f"{where}: string {key} given twice")
                problems += 1
            elif not same_conversions(text.strip(), strings[key]):
                print(f"{where}: {key} changes its conversions")
                problems += 1
            else:
                for problem in string_problems(key, text.strip(), strings[key]):
                    print(f"{where}: {problem}")
                    problems += 1
            seen_strings.add(key)
            continue
        words = line.split()
        if section in PICTURES:
            if words[0] != "image" or len(words) not in (2, 4):
                print(f"{where}: not an image edit: {line.strip()}")
                problems += 1
            elif not (translation / words[1]).is_file():
                print(f"{where}: no image {words[1]}")
                problems += 1
            continue
        if section in keys and words[0] in ("line", "delete", "before", "after"):
            if len(words) < 2 or words[1] not in keys[section]:
                print(f"{where}: [{section}] has no key {words[1:2]}")
                problems += 1
            used.setdefault(section, set()).add(words[1])
            if section.startswith("main/st0") and words[0] == "line" and len(words) > 2:
                width = max(row_widths(line.split(None, 2)[2]))
                limit = STAGE_TITLE_WIDTHS.get(words[1], width)
                if width > limit:
                    print(f"{where}: stage title {words[1]} is {width} columns, over {limit}")
                    problems += 1
            if section.startswith("music/") and words[0] == "line" and len(words) > 2:
                width = span(line.split(None, 2)[2])[1] + 1
                limit = MUSIC_LINE_WIDTH
                if words[1].endswith(".0"):
                    original = dict(units[section_paths[section]]).get(words[1], "")
                    limit = max(span(original)[1] + 1, MUSIC_TITLE_WIDTH)
                if width > limit:
                    print(f"{where}: music row {words[1]} is {width} columns, over {limit}")
                    problems += 1
                track, _, row = words[1].partition(".")
                music_rows[(section, int(track), int(row))] = (where, line.split(None, 2)[2])
            if section.startswith(("main/_dm", "op/_ed")) and words[0] != "delete" and len(words) > 1:
                row_key = (section, words[1])
                where_row, row = rows.get(row_key, (where, ""))
                if words[0] == "line" and len(words) > 2:
                    row += line.split(None, 2)[2]
                rows[row_key] = (where_row, row)
        elif section in keys:
            print(f"{where}: not an edit: {words[0]}")
            problems += 1
    for (section, key), (where, row) in rows.items():
        width = max(row_widths(row))
        if section.startswith("op/_ed"):
            if width > ENDING_LINE_WIDTH:
                print(f"{where}: ending line {key} is {width} columns, over {ENDING_LINE_WIDTH}")
                problems += 1
        elif width > DIALOGUE_LINE_WIDTH:
            print(f"{where}: dialogue row {key} is {width} columns, over {DIALOGUE_LINE_WIDTH}")
            problems += 1
    for (section, track, row), (where, text) in music_rows.items():
        below = music_rows.get((section, track, row + 1))
        if row == 0 or below is None:
            continue
        word = below[1].replace("\\s", " ").split()[:1]
        if word and word[0][0].islower() and span(f"{text} {word[0]}")[1] < MUSIC_LINE_WIDTH:
            print(f"{where}: music row {track}.{row} breaks early: \"{word[0]}\" fits on it")
            problems += 1
    boxes: dict[tuple[str, str], list[tuple[int, int, str]]] = {}
    for (section, key), (where, row) in rows.items():
        if section.startswith("op/_ed"):
            continue
        box, _, number = key.rpartition(".")
        breaks = len(row_widths(row)) - 1
        boxes.setdefault((section, box), []).append((int(number), breaks, where))
    for (_, box), box_rows in boxes.items():
        pushed = 0
        for number, breaks, where in sorted(box_rows):
            last = number + pushed + breaks
            if last >= DIALOGUE_BOX_ROWS:
                print(f"{where}: dialogue box {box} takes {last + 1} rows, over {DIALOGUE_BOX_ROWS}")
                problems += 1
            pushed += breaks
    for key in strings:
        if key not in seen_strings:
            print(f"missing string {key}")
            problems += 1
    for path, found in units.items():
        missing = [key for key, _ in found if key not in used.get(path.lower(), set())]
        if missing:
            print(f"[{path}] leaves {len(missing)} units: {' '.join(missing[:8])}")
            problems += 1
    print(f"{problems} problems")
    return 1 if problems else 0


def main() -> int:
    if len(sys.argv) == 4 and sys.argv[1] == "dump":
        out = pathlib.Path(sys.argv[3])
        out.mkdir(parents=True, exist_ok=True)
        for path, found in all_units(pathlib.Path(sys.argv[2])).items():
            name = path.replace("/", "_")
            lines = [f"{key}\t{text}\n" for key, text in found]
            (out / name).write_text("".join(lines), encoding="utf-8")
            print(f"{path}: {len(found)} units")
        return 0
    if len(sys.argv) == 5 and sys.argv[1] == "check":
        paths = [pathlib.Path(arg) for arg in sys.argv[2:]]
        return check(*paths)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
