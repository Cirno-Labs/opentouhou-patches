"""Reads the ANM files of th06-th10 (versions 0 to 7), whose entries share
one header: the sprites and scripts of each entry, and its image."""

import dataclasses
import struct

HEADER_SIZE = 64
END_V0 = (0, 15)  # th06's ops that end a script: delete and keep
END = 0xFFFF


@dataclasses.dataclass
class Instr:
    time: int
    opcode: int
    mask: int  # 0 in version 0, which has no param mask
    args: bytes

    def arg_words(self) -> list[int]:
        return list(struct.unpack(f"<{len(self.args) // 4}i", self.args))


@dataclasses.dataclass
class Entry:
    version: int
    fields: tuple[int, ...]  # the 16 words of the header
    name: str
    name2: str  # version 0's second image name, else ""
    sprites: list[tuple[int, float, float, float, float]]
    scripts: list[tuple[int, list[Instr]]]
    image: bytes  # the THTX block, b"" without one


def c_string(data: bytes, at: int) -> str:
    if at == 0 or at >= len(data):
        return ""
    return data[at : data.index(b"\0", at)].decode("cp932")


def read_script(data: bytes, at: int, version: int) -> list[Instr]:
    instrs = []
    while at + 4 <= len(data):
        if version == 0:
            time, opcode, size = struct.unpack_from("<HBB", data, at)
            instrs.append(Instr(time, opcode, 0, data[at + 4 : at + 4 + size]))
            at += 4 + size
            if opcode in END_V0:
                break
        else:
            opcode, size, time, mask = struct.unpack_from("<HHhH", data, at)
            body = data[at + 8 : at + size] if opcode != END and size >= 8 else b""
            instrs.append(Instr(time, opcode, mask, body))
            if opcode == END:
                break
            at += max(size, 8)
    return instrs


def read(data: bytes) -> list[Entry]:
    entries = []
    base = 0
    while True:
        fields = struct.unpack_from("<16I", data, base)
        sprite_count, script_count = fields[0], fields[1]
        version, image_at, next_at = fields[10], fields[12], fields[14]
        entry = data[base:] if next_at == 0 else data[base : base + next_at]
        sprites = []
        for i in range(sprite_count):
            (at,) = struct.unpack_from("<I", entry, HEADER_SIZE + 4 * i)
            sprites.append(struct.unpack_from("<I4f", entry, at))
        scripts = []
        table = HEADER_SIZE + 4 * sprite_count
        for i in range(script_count):
            number, at = struct.unpack_from("<iI", entry, table + 8 * i)
            scripts.append((number, read_script(entry, at, version)))
        image = b""
        if image_at != 0:
            (size,) = struct.unpack_from("<I", entry, image_at + 12)
            image = entry[image_at : image_at + 16 + size]
        name2 = c_string(entry, fields[9]) if version == 0 else ""
        entries.append(Entry(version, fields, c_string(entry, fields[7]), name2, sprites, scripts, image))
        if next_at == 0:
            return entries
        base += next_at
