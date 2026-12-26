"""Writes the TOML files of one game's translation from a thcrap patch
stack.

docs/TRANSLATIONS.md in the port describes the files. Their contents
are those that the port's thcrap loader (src/thcrap/mods.c) built from
the same patches: the same strings, as plain text unless the game keeps markup, and the other text with
its markup and translator notes.
"""

import logging
import re

from import_thpatch.games import Game
from import_thpatch.stack import Json, PatchStack
from import_thpatch.text import plain_text, toml_file, toml_key

log = logging.getLogger(__name__)

BASE_TSA = "nmlgc/base_tsa"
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


Table = dict[str, str | int | bool]


def _number(value: float) -> int | None:
    """Returns value as an integer, or None when it has a fraction, which the
    port's TOML reader does not take."""
    return int(value) if float(value).is_integer() else None


def strings_section(game: Game, stack: PatchStack) -> dict[str, Table]:
    """Returns strings.toml: each family of keys, by their first word, in a
    table of its own, after the keys that have no family. Keys are in
    lowercase."""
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
    alone: Table = {}
    families: dict[str, Table] = {}
    for string in game.strings:
        id = string.key if string.key is not None else locations.get(string.address)
        text = definitions.get(id) if id is not None else None
        if not isinstance(text, str):
            continue
        if not game.strings_keep_markup:
            text = plain_text(text)
        key = string.name.lower()
        family, _, rest = key.partition("_")
        if rest:
            families.setdefault(family, {})[toml_key(rest)] = text
        else:
            alone[toml_key(key)] = text
    for family in families:
        if toml_key(family) in alone:
            raise ValueError(f"string {family} is also the name of a family")
    return {"": alone, **families}


def spells_section(stack: PatchStack) -> dict[str, Table]:
    """Returns spells.toml: N = name, or with spell comments (th08) a table
    [N] with name, owner, rows.1 and rows.2."""
    names: dict[int, str] = {}
    spells = stack.load_json("spells.js", root=False)
    for key, value in spells.items() if isinstance(spells, dict) else []:
        number = _whole(key)
        text = _text_of(value)
        if number is not None and text is not None:
            names[number] = text
    cards: dict[int, Table] = {}
    comments = stack.load_json("spellcomments.js", root=False)
    for card, value in comments.items() if isinstance(comments, dict) else []:
        number = _whole(card)
        if number is None or not isinstance(value, dict):
            continue
        table = cards.setdefault(number, {})
        owner = value.get("owner")
        if isinstance(owner, str):
            table["owner"] = owner
        rows = value.get("comment_1")
        if isinstance(rows, list):
            for row in range(SPELL_COMMENT_LINES):
                text = rows[row] if row < len(rows) and isinstance(rows[row], str) else ""
                table[f"rows.{row + 1}"] = text
    if not cards:
        return {"": {str(number): text for number, text in names.items()}}
    tables: dict[str, Table] = {}
    for number in sorted(names.keys() | cards.keys()):
        table: Table = {"name": names[number]} if number in names else {}
        table.update(cards.get(number, {}))
        tables[str(number)] = table
    return tables


def stages_section(stack: PatchStack) -> dict[str, Table]:
    """Returns stages.toml: N = name, N from 1."""
    table: Table = {}
    stages = stack.load_json("stages.js", root=False)
    for key, value in stages.items() if isinstance(stages, dict) else []:
        number = _whole(key)
        text = _text_of(value)
        if number is not None and number >= 1 and text is not None:
            table[str(number)] = text
    return {"": table}


def _format_title(definitions: Json, format_id: str | None, track: int, title: str) -> str:
    """Returns title in the stringdefs.js format format_id, given the
    track's number, or the bare title when the patches lack the format."""
    format = definitions.get(format_id) if format_id is not None else None
    return format % (track, title) if isinstance(format, str) else title


def music_section(game: Game, stack: PatchStack) -> dict[str, Table]:
    """Returns music.toml: [T] with title and rows.N, T from 1."""
    themes = stack.load_json("themes.js", root=True) or {}
    comments = stack.load_json("musiccmt.js", root=False) or {}
    definitions = stack.load_json("stringdefs.js", root=True) or {}
    first_row = game.base_tsa_comment_row if stack.has(BASE_TSA) else 0
    tables: dict[str, Table] = {}
    for track in range(1, TUNE_COUNT + 1):
        table: Table = {}
        theme = themes.get(f"{game.id}_{track:02d}")
        theme = theme if isinstance(theme, str) else None
        if theme is not None:
            table["title"] = _format_title(definitions, game.music_title_format, track, theme)
        rows = comments.get(str(track))
        rows = rows if isinstance(rows, list) else []
        for row in range(first_row, COMMENT_ROWS if rows else 0):
            index = row - first_row
            text = rows[index] if index < len(rows) and isinstance(rows[index], str) else ""
            if text == "@":
                text = _format_title(definitions, game.music_note_format, track, theme or "")
            table[f"rows.{row + 1}"] = text
        if table:
            tables[str(track)] = table
    return tables


def _notes_table(settings: Json) -> Table | None:
    notes = settings.get("tlnotes") if isinstance(settings, dict) else None
    if notes is None:
        return None
    table: Table = {}
    for setting, first, second in NOTE_PAIRS:
        pair = notes.get(setting)
        if pair is None:
            continue
        valid = (
            isinstance(pair, list)
            and len(pair) == 2
            and all(isinstance(n, (int, float)) and not isinstance(n, bool) for n in pair)
            and all(_number(n) is not None for n in pair)
        )
        if not valid:
            log.warning("tlnotes: %s must be two whole numbers", setting)
            continue
        table[first] = int(pair[0])
        table[second] = int(pair[1])
    for setting in NOTE_NUMBERS:
        value = notes.get(setting)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            number = _number(value)
            if number is None:
                log.warning("tlnotes: %s must be a whole number", setting)
                continue
            table[setting] = number
    for setting in NOTE_TEXTS:
        value = notes.get(setting)
        if isinstance(value, str):
            table[setting] = value
    return table


def notes_section(settings: Json) -> dict[str, Table]:
    """Returns notes.toml: where and how translator notes show."""
    notes = _notes_table(settings)
    return {"": notes} if notes is not None else {}


def layout_section(settings: Json) -> dict[str, Table]:
    """Returns layout.toml: the font."""
    font = settings.get("font") if isinstance(settings, dict) else None
    return {"": {"font": font}} if isinstance(font, str) else {}


def _lines_of(value: Json) -> list[Json] | None:
    """Returns the lines of a box or block: an array, or the "lines" of an
    object."""
    if isinstance(value, dict):
        value = value.get("lines")
    return value if isinstance(value, list) else None


def _line_edits(key: str, rows: list[Json], table: Table) -> None:
    """Puts the lines of one box or block in table, keyed "<key>.<line>": a
    line per string, and an empty one, which deletes it, per other value
    before the last string. A box or block without strings takes an empty
    line 0, which clears it. A missing line and a line that is no string act
    alike past the last string."""
    last = max((i for i, row in enumerate(rows) if isinstance(row, str)), default=-1)
    if last < 0:
        table[toml_key(f"{key}.0")] = ""
        return
    for i, row in enumerate(rows[: last + 1]):
        table[toml_key(f"{key}.{i}")] = row if isinstance(row, str) else ""


def dialogue_section(diff: Json) -> dict[str, Table]:
    """Returns the file of a dialogue jdiff: script S takes "<S>", whose
    box B of time T takes "<T>_<B>", or "<T>_h1_<B>" for a nameplate, in
    [lines] or [names] as "S.T.B.L"."""
    lines: Table = {}
    names: Table = {}
    for script, entry in diff.items() if isinstance(diff, dict) else []:
        if not _canonical(script) or not isinstance(entry, dict):
            continue
        for box_key, value in entry.items():
            match = _BOX.fullmatch(box_key)
            rows = _lines_of(value)
            if match is None or rows is None or not _canonical(match[1]) or not _canonical(match[3]):
                continue
            key = f"{script}.{match[1]}.{match[3]}"
            if match[2] and (not rows or not all(isinstance(row, str) for row in rows)):
                # A nameplate line cannot be deleted; thpatch deletes none.
                raise ValueError(f"{box_key} of script {script}: a nameplate line that is no text")
            _line_edits(key, rows, names if match[2] else lines)
    return {name: table for name, table in (("lines", lines), ("names", names)) if table}


def ending_section(diff: Json) -> dict[str, Table]:
    """Returns the file of an ending jdiff: block N, the number of the line
    that starts it, takes the "lines" of "<N>", in [lines] as "N.I"."""
    lines: Table = {}
    for block, value in diff.items() if isinstance(diff, dict) else []:
        rows = value.get("lines") if isinstance(value, dict) else None
        if _canonical(block) and isinstance(rows, list):
            _line_edits(block, rows, lines)
    return {"lines": lines} if lines else {}


def script_files(game: Game, stack: PatchStack) -> dict[str, dict[str, Table]]:
    """Returns a file per dialogue or ending file that a jdiff patches:
    msg/<name>.toml or end/<name>.toml, named after the game's file without
    its folder and extension."""
    files: dict[str, dict[str, Table]] = {}
    for key in sorted(stack.game_files()):
        if not key.endswith(".jdiff"):
            continue
        path = key.removesuffix(".jdiff")
        kind = game.script_kind(path)
        if kind is None:
            continue
        diff = stack.load_json(key, root=False)
        tables = ending_section(diff) if kind == "ending" else dialogue_section(diff)
        name = path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
        folder = "msg" if kind == "dialogue" else "end"
        if tables:
            files[f"{folder}/{name}.toml"] = tables
    return files


def translation(game: Game, stack: PatchStack, pack: str, source: str, latin: bool) -> dict[str, str]:
    """Returns the TOML files of game's translation from the stack of
    thpatch's pack, by their path in the game's folder. latin lays the text out
    for Latin letters too, for a translation that does not need the patch
    latin."""
    settings = stack.load_settings()
    layout = layout_section(settings)
    if latin:
        layout = {"": {"latin": True, **layout.get("", {})}}
    files = {
        "strings.toml": strings_section(game, stack),
        "spells.toml": spells_section(stack),
        "stages.toml": stages_section(stack),
        "music.toml": music_section(game, stack),
        "layout.toml": layout,
        "notes.toml": notes_section(settings),
        **script_files(game, stack),
    }
    header = f"Imported from thpatch's {pack} at {source}; do not edit."
    return {path: toml_file(header, tables) for path, tables in files.items() if any(tables.values())}


def latin_translation(game: Game, stack: PatchStack, source: str) -> dict[str, str] | None:
    """Returns the translation of game in the patch latin, which lays the
    text out for Latin letters as nmlgc/base_tsa's binhacks do, or None when
    the stack has no base_tsa."""
    if not stack.has(BASE_TSA):
        return None
    header = f"Imported from thpatch's {BASE_TSA} at {source}; do not edit."
    return {"layout.toml": toml_file(header, {"": {"latin": True}})}
