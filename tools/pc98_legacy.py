"""Reads a game's TOML translation folder back as the lines of the old
translation.txt, for the thNN_text.py checks.

    lines(folder, sections) -> [(where, line), ...]

Each text file of msg/, end/ and text/ becomes the section of the data
file whose base name it has, out of sections (the data files that the
check knows); a file that matches none keeps its own path as the section
name, which the check reports as unknown. images.toml gives one section
per data file, strings.toml the [strings] section. where names the TOML
file and the key that a line came from.
"""

import pathlib
import tomllib
from typing import Iterable

FOLDERS = ("msg", "end", "text")
BLOCK_COMMANDS = ("box", "color", "gaiji", "delay", "key")


def escape(text: str) -> str:
    """Writes text in the old escapes: a space at either end of the text
    or of a row as \\s, so that nothing trims it."""
    out = []
    for i, c in enumerate(text):
        if c == "\\":
            out.append("\\\\")
        elif c == "\n":
            out.append("\\n")
        elif c == "\t":
            out.append("\\t")
        elif c == "\r":
            out.append("\\r")
        elif c == "#":
            out.append("\\#")
        elif c == " " and (
            i == 0
            or i == len(text) - 1
            or text[i - 1] == "\n"
            or text[i + 1] == "\n"
            or out[-1] == "\\s"
            or text[i:].strip(" ") == ""
        ):
            out.append("\\s")
        else:
            out.append(c)
    return "".join(out)


def block_lines(items: list) -> list[str]:
    """The indented rows of a line's block."""
    rows = []
    for item in items:
        if isinstance(item, str):
            rows.append(f"  text {escape(item)}")
            continue
        for name, argument in item.items():
            if name == "text":
                rows.append(f"  text {escape(argument)}")
            elif argument is True:
                rows.append(f"  {name}")
            else:
                rows.append(f"  {name} {argument}")
    return rows


def edit_lines(kind: str, key: str, value: object) -> list[str]:
    """The old statement of one TOML line edit."""
    if value is False:
        return [f"delete {key}"]
    items = value if isinstance(value, list) else [value]
    if kind == "line" and items and isinstance(items[0], str):
        return [f"line {key} {escape(items[0])}", *block_lines(items[1:])]
    return [f"{kind} {key}", *block_lines(items)]


def text_lines(name: str, data: dict) -> list[tuple[str, str]]:
    """The statements of one text file, each with the key it came from."""
    out = []
    if all(track.isdigit() for track in data):
        # A music room file: a table per track, its title and rows.
        for track, rows in data.items():
            row_values = [("0", rows["title"])] if "title" in rows else []
            row_values += list(rows.get("rows", {}).items())
            for row, value in row_values:
                key = f"{track}.{row}"
                out += [(key, line) for line in edit_lines("line", key, value)]
        return out
    for table, kind in (("lines", "line"), ("before", "before"), ("after", "after")):
        for key, value in data.get(table, {}).items():
            out += [(key, line) for line in edit_lines(kind, key, value)]
    return out


def flatten(prefix: str, table: dict) -> list[tuple[str, str]]:
    """The keys of strings.toml with their family tables folded back in."""
    out = []
    for key, value in table.items():
        full = f"{prefix}_{key}" if prefix else key
        if isinstance(value, dict):
            out += flatten(full, value)
        else:
            out.append((full, value))
    return out


def lines(folder: pathlib.Path, sections: Iterable[str]) -> list[tuple[str, str]]:
    by_stem = {pathlib.PurePosixPath(path).stem.lower(): path for path in sections}
    out: list[tuple[str, str]] = []
    strings = folder / "strings.toml"
    if strings.is_file():
        data = tomllib.loads(strings.read_text(encoding="utf-8"))
        out.append(("strings.toml", "[strings]"))
        # The header names strings in capitals; the games ignore case.
        for key, text in flatten("", data):
            out.append((f"strings.toml {key}", f"{key.upper()} = {escape(text)}"))
    images = folder / "images.toml"
    if images.is_file():
        data = tomllib.loads(images.read_text(encoding="utf-8"))
        for name, entries in data.items():
            out.append(("images.toml", f"[{name}]"))
            for entry in entries:
                where = ""
                if "x" in entry or "y" in entry:
                    where = f" {entry.get('x', 0)} {entry.get('y', 0)}"
                out.append((f"images.toml {name}", f"image {entry['path']}{where}"))
    for sub in FOLDERS:
        for path in sorted((folder / sub).glob("*.toml")):
            rel = path.relative_to(folder).as_posix()
            section = by_stem.get(path.stem.lower(), rel)
            out.append((rel, f"[{section}]"))
            data = tomllib.loads(path.read_text(encoding="utf-8"))
            out += [(f"{rel} {key}", line) for key, line in text_lines(rel, data)]
    return out
