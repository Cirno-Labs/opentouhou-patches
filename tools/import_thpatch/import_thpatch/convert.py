"""Writes one game's translation.txt from a thcrap patch stack.

docs/TRANSLATIONS.md in the port describes the sections. Their contents
are those that the port's thcrap loader (src/thcrap/mods.c) built from
the same patches: the same strings, as plain text, and the other text with
its markup and translator notes.
"""

import logging
import re
from collections.abc import Iterator

from import_thpatch.games import Game
from import_thpatch.stack import Json, PatchStack
from import_thpatch.text import escape, plain_text

log = logging.getLogger(__name__)

BASE_TSA = "nmlgc/base_tsa"
NUMBERED_TITLE = "Music Room Numbered Title"
TUNE_COUNT = 32
COMMENT_ROWS = 8
SPELL_COMMENT_LINES = 2
NOTE_PAIRS = (
    ("reference_resolution", "reference_width", "reference_height"),
    ("region_topleft", "region_left", "region_top"),
    ("region_size", "region_width", "region_height"),
)
NOTE_NUMBERS = ("outline_radius", "fade_ms", "read_speed")
NOTE_TEXTS = ("font", "valign")
_BOX = re.compile(r"(-?\d+)_(h1_)?(\d+)")


def _canonical(key: str) -> bool:
    """Tells whether key is a number as "%d" prints it."""
    return re.fullmatch(r"-?(0|[1-9]\d*)", key) is not None


def _whole(key: str) -> int | None:
    """Returns key as a whole number the way the engine parses one: digits
    only, leading zeros allowed."""
    return int(key) if re.fullmatch(r"\d+", key) else None


def _text_of(value: Json) -> str | None:
    """Returns a string, or the first line of an array of strings."""
    if isinstance(value, list):
        value = value[0] if value else None
    return value if isinstance(value, str) else None


def _entry(key: str, text: str) -> str:
    return f"{key} = {escape(text)}".rstrip(" ")


def _number(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else repr(float(value))


def strings_section(game: Game, stack: PatchStack) -> list[str]:
    definitions = stack.load_json("stringdefs.js", root=True) or {}
    locations: dict[int, str] = {}
    for key, value in (stack.load_json("stringlocs.js", root=False) or {}).items():
        lowered = key.lower()
        if not isinstance(value, str):
            continue
        if lowered.startswith("rx"):
            locations[0x400000 + int(lowered[2:], 16)] = value
        elif lowered.startswith("0x"):
            locations[int(lowered, 16)] = value
    lines = ["[strings]"]
    for string in game.strings:
        id = string.key if string.key is not None else locations.get(string.address)
        text = definitions.get(id) if id is not None else None
        if isinstance(text, str):
            lines.append(_entry(string.name, plain_text(text)))
    return lines


def spells_section(stack: PatchStack) -> list[str]:
    lines = ["[spells]"]
    spells = stack.load_json("spells.js", root=False)
    for key, value in (spells.items() if isinstance(spells, dict) else []):
        number = _whole(key)
        text = _text_of(value)
        if number is not None and text is not None:
            lines.append(_entry(str(number), text))
    comments = stack.load_json("spellcomments.js", root=False)
    for card, value in (comments.items() if isinstance(comments, dict) else []):
        if not isinstance(value, dict):
            continue
        owner = value.get("owner")
        if isinstance(owner, str):
            lines.append(_entry(f"{card}.owner", owner))
        rows = value.get("comment_1")
        if isinstance(rows, list):
            for row in range(SPELL_COMMENT_LINES):
                text = rows[row] if row < len(rows) and isinstance(rows[row], str) else ""
                lines.append(_entry(f"{card}.{row + 1}", text))
    return lines


def stages_section(stack: PatchStack) -> list[str]:
    lines = ["[stages]"]
    stages = stack.load_json("stages.js", root=False)
    for key, value in (stages.items() if isinstance(stages, dict) else []):
        number = _whole(key)
        text = _text_of(value)
        if number is not None and number >= 1 and text is not None:
            lines.append(_entry(str(number), text))
    return lines


def music_section(game: Game, stack: PatchStack) -> list[str]:
    themes = stack.load_json("themes.js", root=True) or {}
    comments = stack.load_json("musiccmt.js", root=False) or {}
    definitions = stack.load_json("stringdefs.js", root=True) or {}
    numbered = definitions.get(NUMBERED_TITLE)
    first_row = game.base_tsa_comment_row if stack.has(BASE_TSA) else 0
    lines = ["[music]"]
    for track in range(1, TUNE_COUNT + 1):
        theme = themes.get(f"{game.id}_{track:02d}")
        theme = theme if isinstance(theme, str) else None
        if theme is not None:
            lines.append(_entry(f"{track}.title", theme))
        rows = comments.get(str(track))
        if not isinstance(rows, list):
            continue
        for row in range(first_row, COMMENT_ROWS):
            index = row - first_row
            text = rows[index] if index < len(rows) and isinstance(rows[index], str) else ""
            if text == "@":
                title = theme or ""
                text = numbered % (track, title) if isinstance(numbered, str) else title
            lines.append(_entry(f"{track}.{row + 1}", text))
    return lines


def notes_section(settings: Json) -> list[str]:
    notes = settings.get("tlnotes") if isinstance(settings, dict) else None
    if notes is None:
        return []
    lines = ["[notes]"]
    for setting, first, second in NOTE_PAIRS:
        pair = notes.get(setting)
        if pair is None:
            continue
        valid = (
            isinstance(pair, list)
            and len(pair) == 2
            and all(isinstance(n, (int, float)) and not isinstance(n, bool) for n in pair)
        )
        if not valid:
            log.warning("tlnotes: %s must be two numbers", setting)
            continue
        lines.append(f"{first} = {_number(pair[0])}")
        lines.append(f"{second} = {_number(pair[1])}")
    for setting in NOTE_NUMBERS:
        value = notes.get(setting)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            lines.append(f"{setting} = {_number(value)}")
    for setting in NOTE_TEXTS:
        value = notes.get(setting)
        if isinstance(value, str):
            lines.append(_entry(setting, value))
    return lines


def layout_section(settings: Json) -> list[str]:
    lines = ["[layout]"]
    font = settings.get("font") if isinstance(settings, dict) else None
    if isinstance(font, str):
        lines.append(_entry("font", font))
    return lines


def _lines_of(value: Json) -> list[Json] | None:
    """Returns the lines of a box or block: an array, or the "lines" of an
    object."""
    if isinstance(value, dict):
        value = value.get("lines")
    return value if isinstance(value, list) else None


def _line_edits(word: str, key: str, rows: list[Json]) -> Iterator[str]:
    """Yields the edits of one box or block: a line per string, a delete
    per other value before the last string, and a delete of line 0 for a
    box or block without strings, which clears it. A missing line and a
    line that is no string act alike past the last string."""
    last = max((i for i, row in enumerate(rows) if isinstance(row, str)), default=-1)
    if last < 0:
        yield f"delete {key}.0"
        return
    for i, row in enumerate(rows[: last + 1]):
        if isinstance(row, str):
            yield f"{word} {key}.{i} {escape(row)}".rstrip(" ")
        else:
            yield f"delete {key}.{i}"


def dialogue_section(diff: Json) -> list[str]:
    """Returns the edits of a dialogue jdiff: script S takes "<S>", whose
    box B of time T takes "<T>_<B>", or "<T>_h1_<B>" for a nameplate."""
    lines: list[str] = []
    for script, entry in (diff.items() if isinstance(diff, dict) else []):
        if not _canonical(script) or not isinstance(entry, dict):
            continue
        for box_key, value in entry.items():
            match = _BOX.fullmatch(box_key)
            rows = _lines_of(value)
            if match is None or rows is None or not _canonical(match[1]) or not _canonical(match[3]):
                continue
            key = f"{script}.{match[1]}.{match[3]}"
            if match[2] and (not rows or not all(isinstance(row, str) for row in rows)):
                # A delete cannot name a nameplate line; thpatch has none.
                raise ValueError(f"{box_key} of script {script}: a nameplate line that is no text")
            lines.extend(_line_edits("name" if match[2] else "line", key, rows))
    return lines


def ending_section(diff: Json) -> list[str]:
    """Returns the edits of an ending jdiff: block N, the number of the
    line that starts it, takes the "lines" of "<N>"."""
    lines: list[str] = []
    for block, value in (diff.items() if isinstance(diff, dict) else []):
        rows = value.get("lines") if isinstance(value, dict) else None
        if _canonical(block) and isinstance(rows, list):
            lines.extend(_line_edits("line", block, rows))
    return lines


def script_sections(game: Game, stack: PatchStack) -> list[str]:
    """Returns a section per dialogue or ending file that a jdiff patches,
    named as the port opens the file."""
    lines: list[str] = []
    for key in sorted(stack.game_files()):
        if not key.endswith(".jdiff"):
            continue
        path = key.removesuffix(".jdiff")
        kind = game.script_kind(path)
        if kind is None:
            continue
        if "/" not in path:
            path = game.script_dir + path
        diff = stack.load_json(key, root=False)
        edits = ending_section(diff) if kind == "ending" else dialogue_section(diff)
        if edits:
            lines.extend(["", f"[{path}]", *edits])
    return lines


def translation(game: Game, stack: PatchStack, source: str) -> str:
    """Returns the whole translation.txt of game."""
    settings = stack.load_settings()
    parts = [
        [f"# Imported from thpatch's lang_en at {source}; do not edit.", f"game {game.id}", "language en"],
        strings_section(game, stack),
        spells_section(stack),
        stages_section(stack),
        music_section(game, stack),
        notes_section(settings),
        layout_section(settings),
    ]
    blocks = ["\n".join(part) for part in parts if len(part) > 1]
    return "\n\n".join(blocks) + "\n" + "\n".join(script_sections(game, stack)) + "\n"


def latin_translation(game: Game, stack: PatchStack, source: str) -> str | None:
    """Returns the translation.txt of game in the patch latin, which lays
    the text out for Latin letters as nmlgc/base_tsa's binhacks do, or None
    when the stack has no base_tsa."""
    if not stack.has(BASE_TSA):
        return None
    return f"# Imported from thpatch's {BASE_TSA} at {source}; do not edit.\ngame {game.id}\n\n[layout]\nlatin = yes\n"
