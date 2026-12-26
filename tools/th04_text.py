"""Lists th04's translatable text by translation key, and checks a translation.

    th04_text.py dump GAME_DIR OUT_DIR
        Writes one file per data file to OUT_DIR, each line "KEY<tab>text",
        keyed the way the port's translator keys it
        (src/th04/assets/translator/apply.h). OUT_DIR holds the game's own
        text: keep it out of git.
    th04_text.py check PACK GAME_DIR STRINGS_H
        PACK is the game's folder of the language pack, such as
        lang_en/th04.
        Reports sections and keys the port lacks, missing keys, strings
        whose printf conversions differ from the defaults in STRINGS_H, and
        dialogue rows wider than a box or boxes with too many rows, a ~
        (the font draws an overline), and a % or a character other than
        ASCII and \uff5e outside [strings].

Nothing here holds game text; it is all read from the user's files.
"""

import pathlib
import re
import sys

import pc98_legacy

OPENING = "幻想郷ed.dat"
GAME = "東方幻想.郷"
CHARACTERS = 2
SHOTS = 2
MUSIC_TRACKS = 22
MUSIC_LINES = 20
MUSIC_LINE_SIZE = 40
# The bytes of a music room line the original keeps: comments start at
# x 320, so 40 half-width columns reach the right edge.
MUSIC_LINE_WIDTH = 38
# The columns of a dialogue row: a box clears 30 half-width columns, from
# the text's left edge to the portrait on its side, and the original's
# rows fill them. Wider rows run into the HUD and stay there. A box
# holds 3 rows.
DIALOGUE_LINE_WIDTH = 30
DIALOGUE_BOX_ROWS = 3
# The columns of an ending row: the text runs from x 80 in 16-pixel
# cells and wraps when the next cell would start at x 560, so a row of
# 30 cells wraps onto the next row and pushes the rest down. 29 cells
# of two columns stay on their own row.
ENDING_LINE_WIDTH = 58
# The verdict's skill line runs into the diagonal art on its right:
# these strings get no more columns than the original's.
VERDICT_ART_STRINGS = ("VERDICT_POINT", "VERDICT_UNKNOWN_SCORE", "VERDICT_UNKNOWN_SKILL")
VERDICT_ENTRIES = 26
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


def dialogue_opcode(cursor: Cursor) -> tuple[str, str]:
    """Reads one dialogue command after the backslash (loaders/dialogue.c).

    Returns its kind ("line", "stop", "gaiji", "other") and a marker."""
    op = chr(cursor.take()).lower()
    sub = chr(cursor.peek())
    if op == "n":
        return "line", ""
    if op in "$#":
        return "stop", ""
    if op in "fw" and sub in "io":
        cursor.take()
        return "other", f"{{{op}{sub}{cursor.number()}}}"
    if op == "g":
        if sub == "a":
            cursor.take()
            return "gaiji", f"{{ga{cursor.number()}}}"
        return "other", f"{{shake{cursor.number()}}}"
    if op in "tke=":
        return "other", f"{{{op}{cursor.number()}}}"
    if op == "b":
        marker = cursor.number()
        for _ in range(2):
            if chr(cursor.peek()) == ",":
                cursor.take()
                marker += "," + cursor.number()
        return "other", f"{{b{marker}}}"
    if op == "m":
        if sub == ",":
            cursor.take()
            return "other", f"{{music {cursor.name()}}}"
        if sub in "$*":
            cursor.take()
        return "other", f"{{m{sub}}}"
    if op == "l" and sub == ",":
        cursor.take()
        return "other", f"{{load {cursor.name()}}}"
    return "other", f"{{{op}}}"


def dump_dialogue(data: bytes) -> list[tuple[str, str]]:
    """Keys a dialogue script "<box>.<line>" (translator/dialogue.c)."""
    cursor = Cursor(data.decode("cp932").encode("cp932"))
    units: list[tuple[str, str]] = []
    box, line, in_box, open_span = -1, 0, False, False
    pending = ""
    while cursor.more():
        value = cursor.take()
        if is_separator(value):
            continue
        if value == 0x5C:
            kind, marker = dialogue_opcode(cursor)
            if kind == "stop":
                in_box = False
            if kind in ("line", "stop"):
                if open_span:
                    open_span = False
                if kind == "line":
                    line += 1
                continue
            if kind == "gaiji":
                if not open_span:
                    open_span = True
                    units.append((f"{box}.{line}", pending))
                    pending = ""
                units[-1] = (units[-1][0], units[-1][1] + marker)
                continue
            if open_span:
                units[-1] = (units[-1][0], units[-1][1] + marker)
            else:
                pending += marker
            continue
        if in_box:
            text = bytes([value, cursor.take()]).decode("cp932", "replace")
            if not open_span:
                open_span = True
                units.append((f"{box}.{line}", pending))
                pending = ""
            units[-1] = (units[-1][0], units[-1][1] + text)
        elif value in (0x30, 0x31):
            box += 1
            line = 0
            in_box = True
            pending = f"[side {value - 0x30}] "
    return units


def dump_cutscene(data: bytes) -> list[tuple[str, str]]:
    """Keys an ending by span number (translator/cutscene.c)."""
    cursor = Cursor(data.decode("cp932").encode("cp932"))
    units: list[tuple[str, str]] = []
    open_span = False
    while cursor.more():
        value = cursor.take()
        if is_separator(value):
            continue
        if value != 0x5C:
            text = bytes([value, cursor.take()]).decode("cp932", "replace")
            if not open_span:
                open_span = True
                units.append((str(len(units)), ""))
            units[-1] = (units[-1][0], units[-1][1] + text)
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
        if op == "g" and sub == "a":
            cursor.take()
            marker = "ga" + cursor.number()
            if not open_span:
                open_span = True
                units.append((str(len(units)), ""))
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
                marker = "==" + cursor.number()
                if chr(cursor.peek()) == ",":
                    cursor.take()
                    marker += "," + cursor.number()
            else:
                marker = "=" + cursor.number()
        elif op in "cbvwtgke":
            marker = op + cursor.number()
        if open_span:
            units[-1] = (units[-1][0], units[-1][1] + "{" + marker + "}")
    return units


def dump_music(data: bytes) -> list[tuple[str, str]]:
    units = []
    for track in range(MUSIC_TRACKS):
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


def dialogue_paths() -> list[str]:
    paths = []
    for character in range(CHARACTERS):
        paths += [f"main/_DM{character}{stage}.TXT" for stage in range(7)]
        paths.append(f"main/_DM{character}4B.TXT")
    return paths


def ending_paths() -> list[str]:
    return [
        f"op/_ED{c}{s}{e}.TXT"
        for c in range(CHARACTERS) for s in range(SHOTS) for e in range(2)
    ]


def all_units(game: pathlib.Path) -> dict[str, list[tuple[str, str]]]:
    archives = {
        "op": read_archive(game / OPENING),
        "main": read_archive(game / GAME),
    }

    def file(path: str) -> bytes:
        prefix, name = path.split("/")
        return archives[prefix][name.lower()]

    units = {}
    for path in dialogue_paths():
        units[path] = dump_dialogue(file(path))
    for path in ending_paths():
        units[path] = dump_cutscene(file(path))
    units["op/_music.txt"] = dump_music(file("op/_music.txt"))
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


def check(translation: pathlib.Path, game: pathlib.Path, header: pathlib.Path) -> int:
    units = all_units(game)
    keys = {path.lower(): {key for key, _ in found} for path, found in units.items()}
    for track in range(MUSIC_TRACKS):
        keys["op/_music.txt"] |= {f"{track}.{line}" for line in range(MUSIC_LINES)}
    strings = read_strings(header)
    problems = 0
    seen_strings: set[str] = set()
    used: dict[str, set[str]] = {}
    section = None
    rows: dict[tuple[str, str], tuple[str, str]] = {}
    row_key = None
    for where, raw in pc98_legacy.lines(translation, keys):
        line = re.sub(r"(^|[ \t])#.*", "", raw).rstrip()
        if not line.strip():
            continue
        if line.startswith("["):
            section = line.strip("[]").replace("\\", "/").lower()
            row_key = None
            continue
        if "~" in line:
            print(f"{where}: ~ draws as an overline: write \uff5e")
            problems += 1
        if section != "strings" and "%" in line:
            print(f"{where}: % outside [strings]")
            problems += 1
        if section != "strings" and not line.replace("\uff5e", "").isascii():
            print(f"{where}: not printable ASCII")
            problems += 1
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
            elif key in VERDICT_ART_STRINGS:
                width = max(row_widths(text.strip()))
                default = len(strings[key].encode("cp932"))
                if width > default:
                    print(f"{where}: {key} is {width} columns, over the art at {default}")
                    problems += 1
            seen_strings.add(key)
            continue
        words = line.split()
        if words[0] == "image":
            if len(words) not in (2, 4) or not (translation / words[1]).is_file():
                print(f"{where}: no picture {words[1:2]}")
                problems += 1
            continue
        if section not in keys:
            print(f"{where}: [{section}] takes only images")
            problems += 1
            continue
        if section in keys and words[0] in ("line", "delete", "before", "after"):
            if len(words) < 2 or words[1] not in keys[section]:
                print(f"{where}: [{section}] has no key {words[1:2]}")
                problems += 1
            used.setdefault(section, set()).add(words[1])
            if section.startswith(("main/_dm", "op/_ed")) and words[0] != "delete" and len(words) > 1:
                row_key = (section, words[1])
                where_row, row = rows.get(row_key, (where, ""))
                if words[0] == "line" and len(words) > 2:
                    row += line.split(None, 2)[2]
                rows[row_key] = (where_row, row)
            if section == "op/_music.txt" and words[0] != "delete":
                text = line.split(None, 2)[2] if len(words) > 2 else ""
                width = len(text.replace("\\s", " ").encode("cp932", "replace"))
                if width > MUSIC_LINE_WIDTH:
                    print(f"{where}: music line {words[1]} is {width} bytes, over {MUSIC_LINE_WIDTH}")
                    problems += 1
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
