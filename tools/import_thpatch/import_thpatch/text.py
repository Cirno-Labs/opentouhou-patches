"""Turns thcrap's text into the text of the TOML files of a translation."""

import re

NOTE_MARK = "\x14"  # starts a translator note, which runs to the end


def _match_markup(text: str, out: list[str]) -> int:
    """Returns the size of the markup "<cmd$text$...>" at text, which
    starts with '<', and appends its plain text to out: the second
    parameter, or nothing when the first holds an 's'. Returns 0 when text
    starts no markup with two parameters and a closing '>'."""
    depth = 0
    params = 0
    start = 1
    second = ""
    skip = False
    for i in range(1, len(text)):
        c = text[i]
        depth += c == "<"
        depth -= c == ">"
        if (depth == 0 and c == "$") or depth == -1:
            if params == 0:
                skip = "s" in text[start:i]
            elif params == 1:
                second = text[start:i]
            params += 1
            start = i + 1
            if depth == -1:
                if params < 2:
                    return 0
                if not skip:
                    _append_plain(second, out)
                return i + 1
    return 0


def _append_plain(text: str, out: list[str]) -> None:
    i = 0
    while i < len(text) and text[i] != NOTE_MARK:
        if text[i] == "<":
            matched = _match_markup(text[i:], out)
            if matched > 0:
                i += matched
                continue
        out.append(text[i])
        i += 1


def plain_text(text: str) -> str:
    """Returns text without thcrap's layout markup and translator note, as
    the engine's strings take it."""
    out: list[str] = []
    _append_plain(text, out)
    return "".join(out)


_ESCAPES = {"\b": "\\b", "\t": "\\t", "\n": "\\n", "\f": "\\f", "\r": "\\r", '"': '\\"', "\\": "\\\\"}
_BARE = re.compile(r"[A-Za-z0-9_-]+")


def toml_string(text: str) -> str:
    """Returns text as a TOML basic string, with the other control
    characters, such as the translator note mark, as \\uXXXX."""
    out = ['"']
    for c in text:
        if c in _ESCAPES:
            out.append(_ESCAPES[c])
        elif c < " " or c == "\x7f":
            out.append(f"\\u{ord(c):04X}")
        else:
            out.append(c)
    out.append('"')
    return "".join(out)


def toml_key(key: str) -> str:
    """Returns key as one part of a TOML key: bare when TOML allows it, else
    a basic string."""
    return key if _BARE.fullmatch(key) else toml_string(key)


def toml_file(header: str, tables: dict[str, dict[str, str | int | bool]]) -> str:
    """Returns a TOML file: a comment of header, the keys of table "" at the
    top, then each other table under its [header]. Keys are written as
    they are, so a dotted key such as "rows.2" stays dotted and a key of
    one part with dots must come from toml_key. The = of a table's keys
    line up. Values are strings, integers or booleans."""
    blocks = [f"# {header}"]
    for name, table in tables.items():
        lines = [f"[{toml_key(name)}]"] if name else []
        width = max((len(key) for key in table), default=0)
        for key, value in table.items():
            if isinstance(value, bool):
                written = "true" if value else "false"
            elif isinstance(value, int):
                written = str(value)
            else:
                written = toml_string(value)
            lines.append(f"{key.ljust(width)} = {written}")
        if lines:
            blocks.append("\n".join(lines))
    return "\n\n".join(blocks) + "\n"
