"""Writes the edits that turn an original ANM file into a patch's copy, as
the anm/<name>.toml of the opentouhou format, with the pictures it names."""

import logging
import math
import struct
import zlib

from import_thpatch import anm

log = logging.getLogger("import_thpatch")

# Words up to this size are written as integers, larger ones as floats when
# they are one.
INT_LIMIT = 1_000_000
COUNTS = (0, 1)  # the header words of an entry's sprite and script counts
WIDTH, HEIGHT = 3, 4  # the header words of an entry's size
# The header words that may differ without an edit: the offsets of the
# name, the image and the next entry.
MOVED = (7, 9, 12, 14)
BGRA8, R5G6B5, A4R4G4B4 = 1, 3, 5


def format_float(value: float) -> str:
    """Returns the shortest TOML float that is value as a 32-bit float."""
    for digits in range(1, 10):
        text = f"{value:.{digits}g}"
        if struct.unpack("<f", struct.pack("<f", float(text)))[0] == value:
            break
    return repr(float(text)).replace("e+", "e")


def format_number(value: float) -> str:
    """Returns value, an integer when it is one."""
    if value.is_integer() and abs(value) <= INT_LIMIT:
        return str(int(value))
    return format_float(value)


def format_word(word: int) -> str:
    """Returns the 32-bit word word, signed, as an integer when it is a
    small one or no float, else as the float it holds."""
    if abs(word) <= INT_LIMIT:
        return str(word)
    (value,) = struct.unpack("<f", struct.pack("<i", word))
    return format_float(value) if math.isfinite(value) else str(word)


def delete_op(version: int) -> int:
    """Returns the opcode that hides the sprite and ends the script in the
    ANM version: 0 in version 0, 1 after it."""
    return 0 if version == 0 else 1


def instruction(instr: anm.Instr, original: anm.Instr | None) -> str:
    """Returns the TOML value that turns original into instr: the fields
    that differ, its arguments alone when only they do. An added
    instruction gives its op and the fields that are not 0."""
    args = "[" + ", ".join(format_word(word) for word in instr.arg_words()) + "]"
    if original is None:
        original = anm.Instr(time=0, opcode=-1, mask=0, args=b"")
    elif (instr.time, instr.opcode, instr.mask) == (original.time, original.opcode, original.mask):
        return args
    fields = [f"time = {instr.time}"] if instr.time != original.time else []
    if instr.opcode != original.opcode:
        fields.append(f"op = {instr.opcode}")
    if instr.mask != original.mask:
        fields.append(f"mask = {instr.mask}")
    if instr.args != original.args:
        fields.append(f"args = {args}")
    return "{" + ", ".join(fields) + "}"


def png(width: int, height: int, rgba: bytes) -> bytes:
    """Returns the PNG file of width x height RGBA pixels."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    stride = width * 4
    rows = b"".join(b"\0" + rgba[y * stride : (y + 1) * stride] for y in range(height))
    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b"")


def picture(image: bytes) -> bytes | None:
    """Returns the THTX block image as a PNG file, or None for a format
    that the port does not paint."""
    fmt, width, height = struct.unpack_from("<3H", image, 6)
    pixels = image[16:]
    rgba = bytearray()
    if fmt == BGRA8:
        for i in range(0, width * height * 4, 4):
            b, g, r, a = pixels[i : i + 4]
            rgba += bytes((r, g, b, a))
    elif fmt in (R5G6B5, A4R4G4B4):
        for (value,) in struct.iter_unpack("<H", pixels[: width * height * 2]):
            if fmt == R5G6B5:
                r, g, b = value >> 11, value >> 5 & 63, value & 31
                rgba += bytes((r << 3 | r >> 2, g << 2 | g >> 4, b << 3 | b >> 2, 255))
            else:
                rgba += bytes(((value >> 8 & 15) * 17, (value >> 4 & 15) * 17, (value & 15) * 17, (value >> 12) * 17))
    else:
        return None
    return png(width, height, bytes(rgba))


def edits(name: str, original: bytes, patched: bytes) -> tuple[str, dict[str, bytes]]:
    """Returns the text of anm/<name>.toml that turns the ANM file original
    into patched, "" when they match, and the pictures it names, by path in
    the game's folder. What the format cannot say is logged and left out."""
    old, new = anm.read(original), anm.read(patched)
    if len(old) != len(new):
        log.warning("%s.anm: %d entries instead of %d; only the first are edited", name, len(new), len(old))
    sprites: list[str] = []
    scripts: list[str] = []
    images: list[str] = []
    pictures: dict[str, bytes] = {}
    sprite_base = script_base = 0
    for index, (before, after) in enumerate(zip(old, new)):
        if len(after.sprites) > len(before.sprites) or len(after.scripts) > len(before.scripts):
            log.warning("%s.anm: entry %d has more sprites or scripts; extra ones left out", name, index)
        if after.name.rstrip("\r") != before.name.rstrip("\r"):
            log.warning("%s.anm: entry %d names another image; left out", name, index)
        for field, (a, b) in enumerate(zip(before.fields, after.fields)):
            if a != b and field not in (*COUNTS, *MOVED, WIDTH, HEIGHT, 13):
                log.warning("%s.anm: entry %d changes header word %d; left out", name, index, field)
        for i, (a, b) in enumerate(zip(before.sprites, after.sprites)):
            if a[1:] != b[1:]:
                sprites.append(f"{sprite_base + i} = [{', '.join(format_number(v) for v in b[1:])}]")
        for i, ((_, a), (_, b)) in enumerate(zip(before.scripts, after.scripts)):
            if a != b and any(len(x.args) % 4 for x in b):
                log.warning("%s.anm: script %d has arguments not in words; left out", name, script_base + i)
                continue
            for j in range(max(len(a), len(b))):
                key = f'"{script_base + i}.{j}"'
                if j >= len(b):
                    scripts.append(f"{key} = false")
                elif j >= len(a) or a[j] != b[j]:
                    scripts.append(f"{key} = {instruction(b[j], a[j] if j < len(a) else None)}")
        # A script the copy lacks draws nothing in the game: it ends at once.
        for i in range(len(after.scripts), len(before.scripts)):
            scripts.append(f'"{script_base + i}.0" = {{op = {delete_op(before.version)}, args = []}}')
        fields = []
        for field, word in (("width", WIDTH), ("height", HEIGHT)):
            if before.fields[word] != after.fields[word]:
                fields.append(f"{field} = {after.fields[word]}")
        if after.image and after.image != before.image:
            painted = picture(after.image) if before.image else None
            if painted is None:
                log.warning("%s.anm: entry %d has an image that cannot be painted; left out", name, index)
            else:
                path = f"anm/{name}-{index}.png"
                pictures[path] = painted
                fields.append(f'path = "{path}"')
        if fields:
            images.append(f"{index} = {{{', '.join(fields)}}}")
        sprite_base += len(before.sprites)
        script_base += len(before.scripts)
    tables = [
        (title, lines) for title, lines in (("sprites", sprites), ("scripts", scripts), ("images", images)) if lines
    ]
    text = "\n".join(f"[{title}]\n" + "".join(line + "\n" for line in lines) for title, lines in tables)
    return text, pictures
