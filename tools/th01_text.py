"""Lists th01's translatable text by translation key, and checks a translation.

    th01_text.py dump HEADER OUT_DIR
        writes OUT_DIR/strings.txt: every key of the port's
        src/th01/strings.h with its default, one "KEY<TAB>TEXT" a line
    th01_text.py check TRANSLATION GAME_DIR HEADER
        Reports missing, unknown and repeated keys, strings that change
        their conversions or outgrow their place on screen, text that is
        not printable ASCII, a ~ (the font draws an overline), and image
        edits on pictures the port does not patch, malformed ones, missing
        or oversized PNGs.

th01 keeps all its text in the executable, so the port's strings.h is the
only text source; the pictures are the GRP files of the game directory.
"""

import pathlib
import re
import sys

from PIL import Image

SCREEN = (640, 400)

# The pictures th01's translator patches (Translator_Apply in the port's
# src/th01/assets/translator/apply.h); ST?.GRP stands for the stage
# backgrounds.
PICTURES = re.compile(r"(reiiden[23]|op_win|game_o|ed[1-5][a-e]|endb_[ab]|endm_a|st\d+)\.grp")

# Places wider or narrower than the default's own width, in half-width
# columns: the ending's captions are centred on the screen, its result
# lines start at x 296, the heading of the player title at 264 and the
# title itself at 488. Music room titles start at x 228, a point item's
# value has room for five digits, and the route select doubles its lines
# from x 32, 64 and 256.
CENTRED = re.compile(r"ENDING_(BAD|GOOD)_(CAPTION|NAME_\w+)|ENDING_BOSS_\w+")
PLACES = [
    (CENTRED, 80),
    (re.compile(r"MUSIC_ROOM_TRACK_\d+"), 23),
    (re.compile(r"ITEM_POINT"), 5),
    (re.compile(r"ROUTE_SELECT_(MAKAI|JIGOKU)"), 24),
    (re.compile(r"ROUTE_SELECT_CLEAR"), 36),
    (re.compile(r"ROUTE_SELECT_\w+"), 38),
    (re.compile(r"ENDING_RESULT_\w+|ENDING_THANKS"), 43),
    (re.compile(r"ENDING_PLAYER_TITLE_HEADING"), 28),
    (re.compile(r"ENDING_PLAYER_TITLE_\d_\d"), 19),
]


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


def columns(text: str) -> int:
    """Half-width columns on screen, a conversion counted at its field width."""
    count = 0
    for part in re.split(r"(%[-+ #0]*\d*(?:\.\d+)?[hlLzjt]*[a-zA-Z%])", text):
        if part.startswith("%"):
            count += int(re.search(r"\d+", part).group()) if re.search(r"\d+", part) else 6
        else:
            count += sum(1 if ord(c) < 0x80 or 0xFF61 <= ord(c) <= 0xFF9F else 2 for c in part)
    return count


def place(key: str, default: str) -> int:
    for pattern, width in PLACES:
        if pattern.fullmatch(key):
            return width
    return columns(default)


def check_image(where: str, section: str, words: list[str], base: pathlib.Path, game: pathlib.Path) -> int:
    if not PICTURES.fullmatch(section) or len(words) not in (2, 4):
        print(f"{where}: malformed image edit, or [{section}] takes no images")
        return 1
    if not any(path.name.lower() == section for path in game.iterdir()):
        print(f"{where}: no picture {section} in the game")
        return 1
    path = base / words[1]
    if not path.is_file():
        print(f"{where}: no picture {words[1]}")
        return 1
    x, y = (int(words[2]), int(words[3])) if len(words) == 4 else (0, 0)
    with Image.open(path) as image:
        if x + image.width > SCREEN[0] or y + image.height > SCREEN[1]:
            print(f"{where}: {words[1]} runs off the picture")
            return 1
    return 0


def check(translation: pathlib.Path, game: pathlib.Path, header: pathlib.Path) -> int:
    strings = read_strings(header)
    problems = 0
    seen: set[str] = set()
    section = None
    for number, raw in enumerate(translation.read_text(encoding="utf-8").splitlines(), 1):
        line = re.sub(r"(^|[ \t])#.*", "", raw).rstrip()
        if not line.strip():
            continue
        where = f"{translation.name}:{number}"
        if line.startswith("["):
            section = line.strip("[]").replace("\\", "/").lower()
            continue
        if line.split()[0] in ("game", "language"):
            continue
        if not line.isascii():
            print(f"{where}: not printable ASCII")
            problems += 1
        if "~" in line:
            print(f"{where}: ~ draws as an overline")
            problems += 1
        if section != "strings":
            words = line.split()
            if words[0] == "image":
                problems += check_image(where, section or "", words, translation.parent, game)
            else:
                print(f"{where}: [{section}] takes only image edits")
                problems += 1
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = unescape(value.strip())
        if key not in strings:
            print(f"{where}: unknown string {key}")
            problems += 1
            continue
        if key in seen:
            print(f"{where}: string {key} given twice")
            problems += 1
        seen.add(key)
        if not same_conversions(value, strings[key]):
            print(f"{where}: {key} changes its conversions")
            problems += 1
        # The route select copies strlen / 3 * 16 pixels of each line, as
        # if every character were a three-byte full-width one: half-width
        # text needs trailing spaces to show whole.
        if key.startswith("ROUTE_SELECT_") and len(value.encode()) // 3 * 16 < columns(value.rstrip()) * 8:
            print(f"{where}: {key} needs trailing spaces to show whole")
            problems += 1
        width = place(key, strings[key])
        if columns(value) > width:
            print(f"{where}: {key} is {columns(value)} columns, past {width}")
            problems += 1
    for key in strings:
        if key not in seen:
            print(f"missing string {key}")
            problems += 1
    print(f"{problems} problems")
    return 1 if problems else 0


def main() -> int:
    if len(sys.argv) == 4 and sys.argv[1] == "dump":
        out = pathlib.Path(sys.argv[3])
        out.mkdir(parents=True, exist_ok=True)
        strings = read_strings(pathlib.Path(sys.argv[2]))
        lines = [f"{key}\t{value}\n" for key, value in strings.items()]
        (out / "strings.txt").write_text("".join(lines), encoding="utf-8")
        print(f"strings.txt: {len(strings)} keys")
        return 0
    if len(sys.argv) == 5 and sys.argv[1] == "check":
        paths = [pathlib.Path(arg) for arg in sys.argv[2:]]
        return check(*paths)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
