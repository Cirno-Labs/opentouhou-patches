"""Converts a PC-98 translation.txt to the TOML files that replace it.

    pc98_toml.py GAME_DIR
        Reads GAME_DIR/translation.txt and writes GAME_DIR/strings.toml,
        GAME_DIR/images.toml and one GAME_DIR/<msg|end|text>/<name>.toml
        per data file whose text it edits, then removes translation.txt.

A one-off: the old format has no other copies to convert. Dialogue goes
to msg/, endings to end/, every other text to text/; the port matches a
text file to its data file by base name, so the folder only sorts them.
"""

import pathlib
import re
import sys

ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "s": " ", "#": "#", "\\": "\\"}
COMMANDS = ("text", "box", "color", "gaiji", "delay", "key")
DIALOGUE = re.compile(r"^(stage\d|@\d\dDM\d|_DM\d\dB?)$", re.IGNORECASE)
ENDING = re.compile(r"^(end\d|@\d\dED|ED|_ED\d+)$", re.IGNORECASE)
MUSIC = re.compile(r"^_?music\d?$", re.IGNORECASE)
BARE_KEY = re.compile(r"^[A-Za-z0-9_-]+$")


def strip_comment(line: str) -> str:
    """Drops a # comment: at the start or after a space or tab, unescaped."""
    for i, c in enumerate(line):
        if c == "#" and (i == 0 or line[i - 1] in " \t"):
            if i > 0 and line[i - 1] == "\\":
                continue
            return line[:i]
    return line


def unescape(text: str) -> str:
    out = []
    i = 0
    while i < len(text):
        c = text[i]
        if c == "\\" and i + 1 < len(text) and text[i + 1] in ESCAPES:
            out.append(ESCAPES[text[i + 1]])
            i += 2
            continue
        out.append(c)
        i += 1
    return "".join(out)


def parse(text: str) -> list[tuple[str, list]]:
    """Returns the sections in order: (name, edits), each edit a list
    [kind, key, value, block] with block a list of (command, argument)."""
    sections: list[tuple[str, list]] = []
    edits: list | None = None
    block: list | None = None
    for raw in text.lstrip("﻿").splitlines():
        line = strip_comment(raw)
        if not line.strip():
            continue
        indented = line[0] in " \t"
        words = line.split(None, 1)
        word = words[0]
        rest = words[1].strip() if len(words) > 1 else ""
        if indented and block is not None:
            block.append((word, unescape(rest) if word == "text" else rest))
            continue
        block = None
        if word in ("game", "language"):
            continue
        if word == "include":
            raise SystemExit(f"include is not converted: {raw}")
        if line.startswith("["):
            name = line.strip()[1:-1].replace("\\", "/")
            edits = []
            sections.append((name, edits))
            continue
        if edits is None:
            raise SystemExit(f"statement outside a section: {raw}")
        if word == "image":
            parts = rest.split()
            x, y = (int(parts[1]), int(parts[2])) if len(parts) == 3 else (0, 0)
            edits.append(["image", parts[0], (x, y), None])
        elif word == "delete":
            edits.append(["delete", rest, None, None])
        elif word in ("line", "before", "after"):
            key, value = (re.split(r"\s+", rest, maxsplit=1) + [""])[:2]
            block = []
            edits.append([word, key, unescape(value.strip()), block])
        elif "=" in line:
            key, _, value = line.partition("=")
            edits.append(["string", key.strip(), unescape(value.strip()), None])
        else:
            raise SystemExit(f"unknown statement: {raw}")
    return sections


def quote(text: str) -> str:
    out = ['"']
    for c in text:
        if c == '"':
            out.append('\\"')
        elif c == "\\":
            out.append("\\\\")
        elif c == "\n":
            out.append("\\n")
        elif c == "\t":
            out.append("\\t")
        elif c == "\r":
            out.append("\\r")
        elif ord(c) < 0x20 or ord(c) == 0x7F:
            out.append(f"\\u{ord(c):04X}")
        else:
            out.append(c)
    out.append('"')
    return "".join(out)


def toml_key(key: str) -> str:
    return key if BARE_KEY.match(key) else quote(key)


def command(name: str, argument: str) -> str:
    if name == "text":
        return quote(argument)
    if name == "box":
        return "{box = true}"
    if name == "key" and not argument:
        return "{key = true}"
    if name not in COMMANDS:
        return f"{{{name} = {quote(argument)}}}"
    return f"{{{name} = {int(argument)}}}"


def value(text: str | None, block: list) -> str:
    """A line's value: a string alone, or a list of its text and block."""
    items = [quote(text)] if text is not None else []
    items += [command(name, argument) for name, argument in block]
    if len(items) == 1 and (text is not None or block[0][0] == "text"):
        return items[0]
    return "[" + ", ".join(items) + "]"


def folder(name: str) -> str:
    base = pathlib.PurePosixPath(name).stem
    if DIALOGUE.match(base):
        return "msg"
    if ENDING.match(base):
        return "end"
    return "text"


def aligned(pairs: list[tuple[str, str]]) -> list[str]:
    """Returns key = value lines with every = in one column."""
    width = max(len(key) for key, _ in pairs)
    return [f"{key.ljust(width)} = {line}" for key, line in pairs]


def table_lines(name: str, lines: dict[str, str]) -> list[str]:
    """Returns a table's header, its aligned lines and a blank line."""
    return [f"[{name}]", *aligned([(toml_key(key), line) for key, line in lines.items()]), ""]


def strings_file(strings: list[tuple[str, str]]) -> str:
    """Returns strings.toml: each family of keys, by their first word, in a
    table of its own, after the keys that have no family."""
    alone: dict[str, str] = {}
    families: dict[str, dict[str, str]] = {}
    for key, text in strings:
        family, _, rest = key.partition("_")
        if rest:
            families.setdefault(family, {})[rest] = text
        else:
            alone[key] = text
    for family in families:
        if family in alone:
            raise SystemExit(f"string {family} is also the name of a family")
    out = [*aligned([(toml_key(key), text) for key, text in alone.items()]), ""] if alone else []
    for family, lines in families.items():
        out += table_lines(toml_key(family), lines)
    return "\n".join(out[:-1]) + "\n"


def music_file(lines: dict[str, str]) -> str:
    """Returns a music room file: a table per track, its title and rows."""
    tracks: dict[str, dict[str, str]] = {}
    for key, line in lines.items():
        track, _, row = key.partition(".")
        if not track.isdigit() or not row.isdigit():
            raise SystemExit(f"music line {key} names no track and row")
        tracks.setdefault(track, {})["title" if row == "0" else f"rows.{row}"] = line
    out = []
    for track, rows in tracks.items():
        out += [f"[{track}]", *aligned(list(rows.items())), ""]
    return "\n".join(out)


def text_file(name: str, edits: list) -> str:
    tables: dict[str, dict[str, str]] = {"lines": {}, "before": {}, "after": {}}
    blocks: dict[tuple[str, str], list] = {}
    for kind, key, text, block in edits:
        if kind == "delete":
            tables["lines"][key] = "false"
        elif kind == "line":
            tables["lines"][key] = value(text, block)
        else:
            # Blocks of one key add up, as the old sections did.
            whole = blocks.setdefault((kind, key), [])
            if text:
                whole.append(("text", text))
            whole += block
            tables[kind][key] = value(None, whole)
    if MUSIC.match(pathlib.PurePosixPath(name).stem):
        if tables["before"] or tables["after"]:
            raise SystemExit(f"{name} inserts lines")
        return music_file(tables["lines"])
    out = []
    for table, lines in tables.items():
        if lines:
            out += table_lines(table, lines)
    return "\n".join(out)


def convert(text: str) -> dict[str, str]:
    """Returns the TOML files of a translation.txt, by path."""
    strings: list[tuple[str, str]] = []
    images: dict[str, list[str]] = {}
    texts: dict[str, list] = {}
    names: dict[str, str] = {}
    for name, edits in parse(text):
        for edit in edits:
            kind, key, argument, _ = edit
            if name == "strings":
                if kind != "string":
                    raise SystemExit(f"[strings] holds {kind}")
                # The games match string keys ignoring case.
                strings.append((toml_key(key.lower()), quote(argument)))
            elif kind == "image":
                x, y = argument
                entry = f"{{path = {quote(key)}" + (f", x = {x}, y = {y}" if (x, y) != (0, 0) else "") + "}"
                images.setdefault(name, []).append(entry)
            else:
                stem = pathlib.PurePosixPath(name).stem.lower()
                if names.setdefault(stem, name).lower() != name.lower():
                    raise SystemExit(f"{name} and {names[stem]} share a name")
                texts.setdefault(name, []).append(edit)
    files = {}
    if strings:
        files["strings.toml"] = strings_file(strings)
    if images:
        pairs = [(quote(name), f"[{', '.join(entries)}]") for name, entries in images.items()]
        lines = aligned(pairs)
        files["images.toml"] = "\n".join(lines) + "\n"
    for name, edits in texts.items():
        stem = pathlib.PurePosixPath(name).stem
        files[f"{folder(name)}/{stem}.toml"] = text_file(name, edits)
    return files


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    game = pathlib.Path(sys.argv[1])
    source = game / "translation.txt"
    for path, text in convert(source.read_text(encoding="utf-8")).items():
        out = game / path
        out.parent.mkdir(exist_ok=True)
        out.write_text(text, encoding="utf-8")
    source.unlink()


if __name__ == "__main__":
    main()
