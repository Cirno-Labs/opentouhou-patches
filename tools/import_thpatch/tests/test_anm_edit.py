import struct
import tomllib
import zlib

from import_thpatch.anm_edit import edits, format_float, format_word

HEADER_SIZE = 64


def instr(op: int, *args: int, time: int = 0) -> bytes:
    return struct.pack("<HHhH", op, 8 + 4 * len(args), time, 0) + struct.pack(f"<{len(args)}i", *args)


def build(
    rect: tuple[float, ...] = (1, 2, 3, 4),
    script: tuple[bytes, ...] = (instr(5, 7), instr(0xFFFF)),
    width: int = 2,
    image: bytes = bytes(8),
    more: tuple[tuple[bytes, ...], ...] = (),
) -> bytes:
    """Returns a version 2 ANM file of one entry: one sprite, the script
    and the more after it, and a 2 x 1 BGRA8 image."""
    scripts = (script, *more)
    sprite_at = HEADER_SIZE + 4 + 8 * len(scripts)
    script_at = sprite_at + 20
    codes = [b"".join(code) for code in scripts]
    table = b""
    for number, code in enumerate(codes):
        table += struct.pack("<iI", number, script_at + sum(map(len, codes[:number])))
    name_at = script_at + sum(map(len, codes))
    image_at = name_at + 4
    header = [1, len(scripts), 0, width, 1, 1, 0, name_at, 0, 0, 2, 0, image_at, 1, 0, 0]
    thtx = b"THTX" + struct.pack("<4HI", 0, 1, 2, 1, len(image)) + image
    return (
        struct.pack("<16I", *header)
        + struct.pack("<I", sprite_at)
        + table
        + struct.pack("<I4f", 0, *rect)
        + b"".join(codes)
        + b"a\0\0\0"
        + thtx
    )


def test_a_file_that_matches_gives_no_edits() -> None:
    assert edits("x", build(), build()) == ("", {})


def test_sprites_and_arguments_are_written() -> None:
    text, pictures = edits("x", build(), build(rect=(1, 2.5, 3, 4), script=(instr(5, -1082130432), instr(0xFFFF))))
    assert tomllib.loads(text) == {"sprites": {"0": [1, 2.5, 3, 4]}, "scripts": {"0.0": [-1.0]}}
    assert pictures == {}


def test_other_instructions_are_written_whole() -> None:
    patched = build(script=(instr(9, 1, 2, time=3), instr(0xFFFF)))
    text, _ = edits("x", build(), patched)
    assert tomllib.loads(text) == {"scripts": {"0.0": {"time": 3, "op": 9, "args": [1, 2]}}}


def test_an_instruction_names_only_the_fields_that_differ() -> None:
    text, _ = edits("x", build(), build(script=(instr(5, 7, time=3), instr(0xFFFF))))
    assert tomllib.loads(text) == {"scripts": {"0.0": {"time": 3}}}


def test_a_longer_script_adds_instructions() -> None:
    text, _ = edits("x", build(), build(script=(instr(5, 7), instr(6, 1), instr(0xFFFF))))
    assert tomllib.loads(text) == {"scripts": {"0.1": {"op": 6, "args": [1]}, "0.2": {"op": 65535}}}


def test_a_shorter_script_deletes_its_last_instructions() -> None:
    text, _ = edits("x", build(), build(script=(instr(0xFFFF),)))
    assert tomllib.loads(text) == {"scripts": {"0.0": {"op": 65535, "args": []}, "0.1": False}}


def test_a_missing_script_is_deleted() -> None:
    text, _ = edits("x", build(more=((instr(5, 8), instr(0xFFFF)),)), build())
    assert tomllib.loads(text) == {"scripts": {"1.0": {"op": 1, "args": []}}}


def test_a_new_image_becomes_a_picture() -> None:
    text, pictures = edits("x", build(), build(width=3, image=bytes([1, 2, 3, 4, 5, 6, 7, 8])))
    assert tomllib.loads(text) == {"images": {"0": {"width": 3, "path": "anm/x-0.png"}}}
    png = pictures["anm/x-0.png"]
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    assert struct.unpack_from(">II", png, 16) == (2, 1)
    (size,) = struct.unpack_from(">I", png, 33)
    assert zlib.decompress(png[41 : 41 + size]) == bytes([0, 3, 2, 1, 4, 7, 6, 5, 8])


def test_words_are_integers_unless_they_are_floats() -> None:
    assert format_word(12) == "12"
    assert format_word(-1) == "-1"
    assert format_word(struct.unpack("<i", struct.pack("<f", 0.1))[0]) == "0.1"
    assert format_word(struct.unpack("<i", struct.pack("<f", 256.0))[0]) == "256.0"
    assert format_word(-1 << 31) == "-0.0"
    assert format_word(0x7FC00000) == str(0x7FC00000)
    assert format_float(1e20) == "1e20"
    assert format_float(390.0) == "390.0"
    assert format_float(1.5e-5) == "1.5e-05"
