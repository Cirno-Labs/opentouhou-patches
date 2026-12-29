"""Lists th03's translatable text by translation key, and checks a translation.

    th03_text.py dump GAME_DIR OUT_DIR
        Writes one file per data file to OUT_DIR, each line "KEY<tab>text",
        keyed the way the port's translator keys it
        (src/th03/assets/translator/apply.h). OUT_DIR holds the game's own
        text: keep it out of git.
    th03_text.py indent TRANSLATION
        Lays out the script lines in place: pads "Name:" to 8 columns,
        starts a line written "line KEY > text" under the last speaker's
        text, and breaks rows before column 60, under the text too.
    th03_text.py check PACK GAME_DIR STRINGS_H
        PACK is the game's folder of the language pack, such as
        lang_en/th03.
        Reports sections and keys the port lacks, missing keys, strings
        whose printf conversions differ from the defaults in STRINGS_H, and
        script rows that reach the right edge, counting the text of the
        block a line edit carries as part of its span.

Nothing here holds game text; it is all read from the user's files.
"""

import pathlib
import re
import sys

import pc98_legacy

ARCHIVES = ("夢時空1.dat", "夢時空2.dat")
CHARACTERS = 9
MUSIC_TRACKS = 19
MUSIC_LINES = 20
MUSIC_LINE_SIZE = 42
MUSIC_LINE_LENGTH = 40
WINNER_MESSAGES = 11
WINNER_LINES = 3
WINNER_LINE_SIZE = 60


def read_archive(path: pathlib.Path) -> dict[str, bytes]:
    """Reads a rolling-key PF archive (src/pc98/zun/pf.c) into name -> bytes."""
    data = path.read_bytes()
    size = int.from_bytes(data[0:2], "little")
    count = int.from_bytes(data[4:6], "little")
    key = int.from_bytes(data[6:8], "little")
    directory = bytearray(data[16 : 16 + size])
    for i in range(size):
        directory[i] ^= key
        key = (key - directory[i]) & 0xFF
    files: dict[str, bytes] = {}
    for i in range(count):
        record = directory[i * 32 : (i + 1) * 32]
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

    def peek(self) -> str:
        return chr(self.data[self.at]) if self.more() else "\0"

    def take(self) -> int:
        value = self.data[self.at]
        self.at += 1
        return value

    def skip(self) -> str:
        return chr(self.take())

    def number(self) -> str:
        digits = ""
        while len(digits) < 3 and self.peek().isdigit():
            digits += self.skip()
        return digits

    def second(self) -> str:
        if self.peek() != ",":
            return ""
        self.skip()
        return "," + self.number()

    def name(self) -> str:
        out = bytearray()
        while self.more() and len(out) < 12:
            value = self.take()
            if is_separator(value):
                break
            out.append(value)
        return out.decode("cp932", "replace")


def command(cursor: Cursor) -> tuple[str, str]:
    """Reads one command after the backslash (loaders/cutscene.c).

    Returns its kind ("end", "break", "gaiji", "other") and a marker."""
    op = cursor.skip().lower()
    sub = cursor.peek().lower()
    if op == "$":
        return "end", ""
    if op == "n" or op == "@":
        return "break", ""
    if op == "s":
        if sub == "-":
            cursor.skip()
        else:
            cursor.number()
        return "break", ""
    if op == "g" and sub == "a":
        cursor.skip()
        return "gaiji", f"{{ga{cursor.number()}}}"
    if op == "w" and sub in "io":
        cursor.skip()
        return "other", f"{{w{sub}{cursor.number()}}}"
    if op == "w":
        marker = "w"
        if sub == "m":
            marker += cursor.skip()
            sub = cursor.peek()
        if sub == "k":
            marker += cursor.skip()
        marker += cursor.number()
        if marker.startswith("wm"):
            marker += cursor.second()
        return "other", "{" + marker + "}"
    if op == "v" and sub == "p":
        cursor.skip()
        return "other", f"{{vp{cursor.number()}}}"
    if op == "f" or op == "p" or op == "m":
        kind = cursor.skip()
        if kind == ",":
            return "other", f"{{{op}, {cursor.name()}}}"
        return "other", f"{{{op}{kind}{cursor.number() if op == 'f' else ''}}}"
    if op == "=":
        marker = "="
        if sub == "=":
            marker += cursor.skip()
        marker += cursor.number()
        if marker.startswith("=="):
            marker += cursor.second()
        return "other", "{" + marker + "}"
    return "other", f"{{{op}{cursor.number()}}}"


def dump_script(data: bytes) -> list[tuple[str, str]]:
    """Keys a dialogue or ending script by span number (translator/cutscene.c)."""
    cursor = Cursor(data)
    units: list[tuple[str, str]] = []
    open_span = False
    while cursor.more():
        value = cursor.take()
        if is_separator(value):
            continue
        if value == 0x5C:
            kind, marker = command(cursor)
            if kind == "end":
                break
            if kind == "break":
                open_span = False
                continue
            if kind == "gaiji" and not open_span:
                open_span = True
                units.append((str(len(units)), ""))
            if open_span:
                units[-1] = (units[-1][0], units[-1][1] + marker)
            continue
        text = bytes([value, cursor.take()]).decode("cp932", "replace")
        if not open_span:
            open_span = True
            units.append((str(len(units)), ""))
        units[-1] = (units[-1][0], units[-1][1] + text)
    return units


def dump_entries(
    data: bytes, count: int, lines: int, size: int, length: int
) -> list[tuple[str, str]]:
    units = []
    for entry in range(count):
        for line in range(lines):
            at = (entry * lines + line) * size
            raw = data[at : at + length].split(b"\0")[0].rstrip(b"\r\n")
            if raw:
                units.append((f"{entry}.{line}", raw.decode("cp932", "replace")))
    return units


def script_paths() -> list[str]:
    paths = []
    for character in range(CHARACTERS):
        paths += [f"@{character:02}DM{part}.TXT" for part in range(2)]
        paths.append(f"@{character:02}ED.TXT")
    return paths + ["@99ED.TXT"]


def winner_paths() -> list[str]:
    return [f"@{character:02}TX.TXT" for character in range(CHARACTERS)]


def all_units(game: pathlib.Path) -> dict[str, list[tuple[str, str]]]:
    files: dict[str, bytes] = {}
    for archive in ARCHIVES:
        found = next(p for p in game.iterdir() if p.name.lower() == archive)
        for name, data in read_archive(found).items():
            files.setdefault(name, data)
    units: dict[str, list[tuple[str, str]]] = {}
    for path in script_paths():
        units[path] = dump_script(files[path.lower()])
    music = files["music.txt"]
    shape = (MUSIC_TRACKS, MUSIC_LINES, MUSIC_LINE_SIZE, MUSIC_LINE_LENGTH)
    units["MUSIC.TXT"] = dump_entries(music, *shape)
    for path in winner_paths():
        shape = (WINNER_MESSAGES, WINNER_LINES, WINNER_LINE_SIZE, WINNER_LINE_SIZE)
        units[path] = dump_entries(files[path.lower()], *shape)
    return units


def read_strings(header: pathlib.Path) -> dict[str, str]:
    source = header.read_text(encoding="utf-8").replace("\\\n", "\n")
    pattern = r'STRING\(\s*([A-Z0-9_]+)\s*,((?:\s*"(?:[^"\\]|\\.)*")+)\s*\)'
    return {
        match.group(1): "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', match.group(2)))
        for match in re.finditer(pattern, source)
    }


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


def all_keys(units: dict[str, list[tuple[str, str]]]) -> dict[str, set[str]]:
    """Gives every key the translator takes, by lowercase section name."""
    keys = {path.lower(): {key for key, _ in found} for path, found in units.items()}
    for track in range(MUSIC_TRACKS):
        keys["music.txt"] |= {f"{track}.{line}" for line in range(MUSIC_LINES)}
    for path in winner_paths():
        for message in range(WINNER_MESSAGES):
            lines = range(WINNER_LINES)
            keys[path.lower()] |= {f"{message}.{line}" for line in lines}
    return keys


def check(translation: pathlib.Path, game: pathlib.Path, header: pathlib.Path) -> int:
    units = all_units(game)
    keys = all_keys(units)
    strings = read_strings(header)
    problems = 0
    seen_strings: set[str] = set()
    used: dict[str, set[str]] = {}
    section = None
    # A line edit's text, with the text of the block after it when that
    # goes into the same box: where, room, text.
    pending: tuple[str, int, str] | None = None
    for where, raw in pc98_legacy.lines(translation, keys):
        line = re.sub(r"(^|[ \t])#.*", "", raw).rstrip()
        if not line.strip():
            continue
        if pending and line[0] not in " \t":
            problems += check_rows(*pending)
            pending = None
        if line.startswith("["):
            section = line.strip("[]").replace("\\", "/").lower()
            continue
        if "~" in line:
            print(f"{where}: ~ draws as an overline: write \uff5e")
            problems += 1
        if section != "strings" and "%" in line:
            print(f"{where}: % outside [strings]")
            problems += 1
        if not line.replace("\uff5e", "").isascii():
            print(f"{where}: not printable ASCII")
            problems += 1
        if line[0] in " \t":
            block_text = line.split(None, 1) + [""]
            if pending and block_text[0] == "box":
                problems += check_rows(*pending)
                pending = (pending[0], pending[1], "")
            elif pending and block_text[0] == "text":
                block_text = block_text[1].replace("\\s", " ")
                if SCRIPT_SECTION.fullmatch(f"[{section}]"):
                    pending = (pending[0], pending[1], pending[2] + block_text)
                else:
                    problems += check_rows(where, pending[1], block_text)
            continue
        if line.split()[0] in ("game", "language"):
            continue
        words = line.split()
        if section == "strings":
            key, _, value = line.partition("=")
            key = key.strip()
            if key not in strings:
                print(f"{where}: unknown string {key}")
                problems += 1
            elif key in seen_strings:
                print(f"{where}: string {key} given twice")
                problems += 1
            elif not same_conversions(value, strings[key]):
                print(f"{where}: {key} changes its conversions")
                problems += 1
            seen_strings.add(key)
        elif words[0] == "image":
            picture = translation / words[1]
            if not picture.is_file():
                print(f"{where}: no picture {words[1]}")
                problems += 1
        elif section not in keys:
            print(f"{where}: unknown section [{section}] for {words[0]}")
            problems += 1
        elif words[0] in ("line", "delete", "before", "after"):
            if len(words) < 2 or words[1] not in keys[section]:
                print(f"{where}: [{section}] has no key {words[1:2]}")
                problems += 1
            used.setdefault(section, set()).add(words[1])
            room = row_room(section) if words[0] == "line" else None
            if room:
                pending = (where, room, (line.split(None, 2) + [""])[2].replace("\\s", " "))
        else:
            print(f"{where}: not an edit: {words[0]}")
            problems += 1
    if pending:
        problems += check_rows(*pending)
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


SCRIPT_SECTION = re.compile(r"\[@\d\d(dm\d|ed)\.txt\]", re.IGNORECASE)
SPEAKER = re.compile(r"([A-Za-z?][A-Za-z?.' ]*:) +(.*)")
LABEL_WIDTH = 8
# The pen moves to the next row by itself when a row reaches column 60
# (x 560), and the line break after it then leaves a row empty, as in
# the original: rows stop one column short.
ROW_WIDTH = 59


def columns(text: str) -> int:
    """The half-width columns that text takes; a wave dash takes two."""
    return len(text.encode("cp932", "replace"))


def check_rows(where: str, room: int, text: str) -> int:
    """Reports the rows of text, split at \\n, that take more than room."""
    problems = 0
    for row in text.split("\\n"):
        width = columns(row)
        if width > room:
            print(f"{where}: row is {width} columns, over {room}")
            problems += 1
    return problems


def row_room(section: str) -> int | None:
    """The columns a row of a section's lines may take, if it is limited."""
    if SCRIPT_SECTION.fullmatch(f"[{section}]"):
        return ROW_WIDTH
    if section == "music.txt":
        return MUSIC_LINE_LENGTH
    if section.upper() in winner_paths():
        return WINNER_LINE_SIZE - 2
    return None


def wrap(words: str, first: int, width: int) -> str:
    """Breaks words into rows of ROW_WIDTH, each after the first indented."""
    rows = [""]
    for word in words.split(" "):
        room = ROW_WIDTH - (first if len(rows) == 1 else width)
        if rows[-1] and columns(rows[-1] + " " + word) > room:
            rows.append("")
        rows[-1] += (" " if rows[-1] else "") + word
    return ("\\n" + "\\s" * width).join(rows)


def indent(translation: pathlib.Path) -> int:
    """Lays out the script lines: labels to LABEL_WIDTH, rows to ROW_WIDTH.
    A line with a block after it is left as written."""
    out = []
    width = 0
    script = False
    lines = translation.read_text(encoding="utf-8").splitlines()
    for number, raw in enumerate(lines):
        if raw.startswith("["):
            script = bool(SCRIPT_SECTION.fullmatch(raw.strip()))
        match = re.match(r"line (\S+)\s+(.*)", raw)
        block = number + 1 < len(lines) and lines[number + 1][:1] in (" ", "\t")
        if script and match and not block and not match.group(2).startswith("\\s"):
            key, text = match.groups()
            speaker = SPEAKER.fullmatch(text)
            if text.startswith("> "):
                text = "\\s" * width + wrap(text[2:], width, width)
            elif speaker:
                label = speaker.group(1).ljust(LABEL_WIDTH - 1) + " "
                width = len(label)
                if "\\n" not in text:
                    text = label + wrap(speaker.group(2), width, width)
            else:
                width = 0
                if "\\n" not in text:
                    text = wrap(text, 0, 0)
            raw = f"line {key}  {text}"
        out.append(raw + "\n")
    translation.write_text("".join(out), encoding="utf-8")
    return 0


def main() -> int:
    if len(sys.argv) == 4 and sys.argv[1] == "dump":
        out = pathlib.Path(sys.argv[3])
        out.mkdir(parents=True, exist_ok=True)
        for path, found in all_units(pathlib.Path(sys.argv[2])).items():
            lines = [f"{key}\t{text}\n" for key, text in found]
            (out / path).write_text("".join(lines), encoding="utf-8")
            print(f"{path}: {len(found)} units")
        return 0
    if len(sys.argv) == 3 and sys.argv[1] == "indent":
        return indent(pathlib.Path(sys.argv[2]))
    if len(sys.argv) == 5 and sys.argv[1] == "check":
        paths = [pathlib.Path(arg) for arg in sys.argv[2:]]
        return check(*paths)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
