"""Turns thcrap's text into the text of a translation.txt line."""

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


_ESCAPES = {"#": "\\#", "\n": "\\n", "\t": "\\t", "\r": "\\r", "\\": "\\\\"}


def escape(text: str) -> str:
    """Returns text written in translation.txt's escapes, so that it reads
    back whole: the spaces at its ends as \\s, and '#', line breaks, tabs,
    carriage returns and backslashes escaped."""
    first = len(text) - len(text.lstrip(" "))
    last = len(text.rstrip(" "))
    out = []
    for i, c in enumerate(text):
        if c == " " and (i < first or i >= last):
            out.append("\\s")
        else:
            out.append(_ESCAPES.get(c, c))
    return "".join(out)
