"""Lists th02's translatable text by translation key, and checks a translation.

    th02_text.py dump GAME_DIR OUT_DIR
        Writes one file per data file to OUT_DIR, each line "KEY<tab>text",
        keyed the way the port's translator keys it
        (src/th02/assets/translator/apply.h). OUT_DIR holds the game's own
        text: keep it out of git.
    th02_text.py check PACK GAME_DIR STRINGS_H
        PACK is the game's folder of the language pack, such as
        lang_en/th02.
        Reports sections and keys the port lacks, missing keys, strings
        whose printf conversions differ from the defaults in STRINGS_H,
        dialogue lines past a box's width, a ~ (the font draws an
        overline), a % outside [strings], and malformed image edits. It
        also reports kana, kanji outside the credits' names, and any
        character Shift-JIS lacks.

Nothing here holds game text; it is all read from the user's files.
"""

import pathlib
import re
import sys

import pc98_legacy

ARCHIVE = "東方封魔.録"
KEY = 0x12
STAGES = 6
BOX_LINES = 2
BOX_LINE_BYTES = 36
BOX_SIZE = 80
ENDING_RECORD = 46
ENDING_LINE_BYTES = 44
VERDICT_ENTRIES = 12
MUSIC_TRACKS = 15
MUSIC_LINES = 20
MUSIC_RECORD = 42
MUSIC_LINE_BYTES = 40
# The music room lists its tracks from x 16 and starts the comments at
# x 312: 36 half-width columns leave one blank column between them.
MUSIC_TRACK_BYTES = 36
PICTURES = (".pi", ".bft", ".cdg", ".bmp")


# Lines whose bytes 8 to 11 the game overwrites with full-width digits (the
# continue count in Marisa's stage 3 talk): they keep two U+3000 there.
DIGIT_SLOTS = {("stage3.txt", "42.0")}

# Kana and kanji, left untranslated; the middle dot is punctuation.
JAPANESE = re.compile(r"[\u3041-\u30fa\u30fc-\u30ff\u4e00-\u9fff]")


def digit_slot_kept(line: str) -> bool:
    """Whether a DIGIT_SLOTS line keeps the two U+3000 the digits replace."""
    value = unescape(line.split(" ", 2)[2])
    try:
        return value.encode("cp932")[8:12] == "\u3000\u3000".encode("cp932")
    except UnicodeEncodeError:
        return False


def foreign(line: str, names: bool) -> bool:
    """Whether line holds untranslated Japanese or a character the font lacks."""
    try:
        line.encode("cp932")
    except UnicodeEncodeError:
        return True
    return not names and JAPANESE.search(line) is not None


def read_archive(path: pathlib.Path) -> dict[str, bytes]:
    """Reads a fixed-table PF archive (src/pc98/zun/pf.c) into name -> bytes."""
    data = path.read_bytes()
    files = {}
    at = 0
    while int.from_bytes(data[at:at + 2], "little") != 0:
        record = data[at:at + 32]
        at += 32
        compressed = int.from_bytes(record[0:2], "little") == 0x9595
        name = bytes(~b & 0xFF for b in record[3:16].split(b"\0")[0])
        packed = int.from_bytes(record[16:20], "little")
        decoded = int.from_bytes(record[20:24], "little")
        offset = int.from_bytes(record[24:28], "little")
        out = bytearray()
        previous = -1
        source = offset
        while len(out) < decoded and source < offset + packed:
            value = data[source] ^ KEY
            source += 1
            out.append(value)
            if compressed and value == previous and source < offset + packed:
                out.extend([value] * (data[source] ^ KEY))
                source += 1
            previous = value
        files.setdefault(name.decode("cp932").lower(), bytes(out[:decoded]))
    return files


def text(raw: bytes) -> str:
    return raw.split(b"\0")[0].decode("cp932", "replace").rstrip(" 　")


def dump_dialogue(data: bytes) -> list[tuple[str, str]]:
    """Keys a stage's boxes "<box>.<line>" (translator/dialogue.c)."""
    units = []
    for box in range(len(data) // BOX_SIZE):
        for line in range(BOX_LINES):
            at = box * BOX_SIZE + line * (BOX_LINE_BYTES + 4)
            found = text(data[at:at + BOX_LINE_BYTES])
            if found:
                units.append((f"{box}.{line}", found))
    return units


def dump_entries(data: bytes, count: int) -> list[tuple[str, str]]:
    """Keys an ending file by entry (translator/lists.c)."""
    units = []
    for entry in range(count):
        at = entry * ENDING_RECORD
        found = text(data[at:at + ENDING_LINE_BYTES])
        if found:
            units.append((str(entry), found))
    return units


def dump_music(data: bytes) -> list[tuple[str, str]]:
    units = []
    for track in range(MUSIC_TRACKS):
        for line in range(MUSIC_LINES):
            at = (track * MUSIC_LINES + line) * MUSIC_RECORD
            found = text(data[at:at + MUSIC_LINE_BYTES])
            if found:
                units.append((f"{track}.{line}", found))
    return units


def all_units(game: pathlib.Path) -> dict[str, list[tuple[str, str]]]:
    files = read_archive(game / ARCHIVE)
    units = {}
    for stage in range(STAGES):
        units[f"stage{stage}.txt"] = dump_dialogue(files[f"stage{stage}.txt"])
    for name in ("end1.txt", "end2.txt"):
        data = files[name]
        units[name] = dump_entries(data, len(data) // ENDING_RECORD)
    units["end3.txt"] = dump_entries(files["end3.txt"], VERDICT_ENTRIES)
    units["music.txt"] = dump_music(files["music.txt"])
    return units


def all_keys(game: pathlib.Path) -> dict[str, set[str]]:
    """Every key the port takes, blank units included."""
    files = read_archive(game / ARCHIVE)
    keys = {}
    for stage in range(STAGES):
        boxes = len(files[f"stage{stage}.txt"]) // BOX_SIZE
        keys[f"stage{stage}.txt"] = {
            f"{box}.{line}" for box in range(boxes) for line in range(BOX_LINES)
        }
    for name in ("end1.txt", "end2.txt"):
        keys[name] = {str(i) for i in range(len(files[name]) // ENDING_RECORD)}
    keys["end3.txt"] = {str(i) for i in range(VERDICT_ENTRIES)}
    keys["music.txt"] = {
        f"{track}.{line}" for track in range(MUSIC_TRACKS) for line in range(MUSIC_LINES)
    }
    return keys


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


def unescape(value: str) -> str:
    return re.sub(r"\\(.)", lambda m: {"s": " ", "t": "\t", "n": "\n"}.get(m.group(1), m.group(1)), value)


def width(section: str) -> int:
    if section.startswith("stage"):
        return BOX_LINE_BYTES
    if section == "music.txt":
        return MUSIC_LINE_BYTES
    return ENDING_LINE_BYTES


def check(translation: pathlib.Path, game: pathlib.Path, header: pathlib.Path) -> int:
    units = all_units(game)
    keys = all_keys(game)
    strings = read_strings(header)
    problems = 0
    seen_strings: set[str] = set()
    used: dict[str, set[str]] = {}
    section = None
    for where, raw in pc98_legacy.lines(translation, keys):
        line = re.sub(r"(^|[ \t])#.*", "", raw).rstrip()
        if not line.strip():
            continue
        if line.startswith("["):
            section = line.strip("[]").replace("\\", "/").lower()
            continue
        if line[0] in " \t" or line.split()[0] in ("game", "language"):
            continue
        words = line.split()
        slot = (section, words[1] if len(words) > 1 else "") in DIGIT_SLOTS
        names = section == "strings" and "credits_" in words[0].lower()
        if slot and not digit_slot_kept(line):
            print(f"{where}: bytes 8 to 11 must stay two U+3000 for the digits")
            problems += 1
        if foreign(line, names):
            print(f"{where}: untranslated Japanese or a character Shift-JIS lacks")
            problems += 1
        if "~" in line:
            print(f"{where}: ~ draws as an overline: write \uff5e")
            problems += 1
        if section != "strings" and "%" in line:
            print(f"{where}: % outside [strings]")
            problems += 1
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
            elif key.startswith("MUSIC_ROOM_TRACK_"):
                size = len(unescape(value.strip()).encode("cp932"))
                if size > MUSIC_TRACK_BYTES:
                    print(f"{where}: {key} is {size} bytes, past {MUSIC_TRACK_BYTES}: it runs into the comments")
                    problems += 1
            seen_strings.add(key)
            continue
        words = line.split()
        if words[0] == "image":
            picture = section is not None and section.endswith(PICTURES)
            if not picture or len(words) not in (2, 4):
                print(f"{where}: malformed image edit")
                problems += 1
            elif not (translation / words[1]).is_file():
                print(f"{where}: no picture {words[1]}")
                problems += 1
            continue
        if section not in keys:
            print(f"{where}: [{section}] takes only images")
            problems += 1
            continue
        if words[0] not in ("line", "delete", "before", "after"):
            print(f"{where}: not an edit: {words[0]}")
            problems += 1
            continue
        if len(words) < 2 or words[1] not in keys[section]:
            print(f"{where}: [{section}] has no key {words[1:2]}")
            problems += 1
            continue
        if words[1] in used.get(section, set()) and words[0] in ("line", "delete"):
            print(f"{where}: [{section}] {words[1]} edited twice")
            problems += 1
        used.setdefault(section, set()).add(words[1])
        if words[0] == "line":
            value = unescape(line.split(None, 2)[2] if len(words) > 2 else "")
            encoded = value.encode("cp932")
            if len(encoded) > width(section):
                print(f"{where}: {len(encoded)} bytes, past {width(section)}")
                problems += 1
            offset = 0
            for char in value:
                size = len(char.encode("cp932"))
                if size == 2 and offset % 2:
                    print(f"{where}: {char} at odd byte {offset}; the text runs in 2-byte steps")
                    problems += 1
                offset += size
    for key in strings:
        if key not in seen_strings:
            print(f"missing string {key}")
            problems += 1
    for path, found in units.items():
        missing = [key for key, _ in found if key not in used.get(path, set())]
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
            lines = [f"{key}\t{value}\n" for key, value in found]
            (out / path).write_text("".join(lines), encoding="utf-8")
            print(f"{path}: {len(found)} units")
        return 0
    if len(sys.argv) == 5 and sys.argv[1] == "check":
        paths = [pathlib.Path(arg) for arg in sys.argv[2:]]
        return check(*paths)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
