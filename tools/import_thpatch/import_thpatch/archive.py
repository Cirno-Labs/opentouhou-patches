"""Reads files out of the archives of th06-th10, read-only, as the port's
src/stg/archive does: PBG3 (th06), PBG4 (th07), PBGZ (th08, th09) and
THA1 (th10)."""

import dataclasses
import pathlib
import struct


@dataclasses.dataclass(frozen=True)
class Key:
    key: int
    step: int
    block: int
    limit: int


PBGZ_HEADER = Key(0x1B, 0x37, 12, 1024)
PBGZ_TABLE = Key(0x3E, 0x9B, 128, 1024)
PBGZ_FILE_KEYS = {
    "th08": {
        "M": Key(0x1B, 0x37, 64, 10240),
        "T": Key(0x51, 0xE9, 64, 12288),
        "A": Key(0xC1, 0x51, 5120, 8192),
        "J": Key(0x03, 0x19, 5120, 30720),
        "E": Key(0xAB, 0xCD, 512, 4096),
        "W": Key(0x12, 0x34, 1024, 10240),
        "-": Key(0x35, 0x97, 128, 10240),
        "*": Key(0x99, 0x37, 1024, 4096),
    },
    "th09": {
        "M": Key(0x1B, 0x37, 64, 10240),
        "T": Key(0x51, 0xE9, 64, 12288),
        "A": Key(0xC1, 0x51, 1024, 1024),
        "J": Key(0x03, 0x19, 1024, 1024),
        "E": Key(0xAB, 0xCD, 512, 4096),
        "W": Key(0x12, 0x34, 1024, 1024),
        "-": Key(0x35, 0x97, 128, 10240),
        "*": Key(0x99, 0x37, 1024, 4096),
    },
}
THA1_HEADER = Key(0x1B, 0x37, 16, 16)
THA1_TABLE = Key(0x3E, 0x9B, 128, 1 << 31)
THA1_FILE_KEYS = (
    Key(0x1B, 0x37, 0x40, 0x2800),
    Key(0x51, 0xE9, 0x40, 0x3000),
    Key(0xC1, 0x51, 0x80, 0x3200),
    Key(0x03, 0x19, 0x400, 0x7800),
    Key(0xAB, 0xCD, 0x200, 0x2800),
    Key(0x12, 0x34, 0x80, 0x3200),
    Key(0x35, 0x97, 0x80, 0x2800),
    Key(0x99, 0x37, 0x400, 0x2000),
)

# The archives of each game, in the order the game reads them.
ARCHIVES = {
    "th06": ("紅魔郷CM.DAT", "紅魔郷ED.DAT", "紅魔郷IN.DAT", "紅魔郷MD.DAT", "紅魔郷ST.DAT", "紅魔郷TL.DAT"),
    "th07": ("th07.dat",),
    "th08": ("th08.dat",),
    "th09": ("th09.dat",),
    "th10": ("th10.dat",),
}


def decrypt(data: bytes, key: Key) -> bytes:
    """Undoes the block shuffle and xor of the games' archives."""
    out = bytearray(data)
    size = len(data)
    rest = size % key.block
    tail = rest if rest < key.block // 4 else 0
    tail += size & 1
    left = size - tail
    value = key.key
    limit = key.limit
    block = key.block
    pos = 0
    while left > 0 and limit > 0:
        block = min(block, left)
        cipher = 0
        for start in (block - 1, block - 2):
            for plain in range(start, -1, -2):
                out[pos + plain] = data[pos + cipher] ^ value
                cipher += 1
                value = (value + key.step) & 0xFF
        pos += block
        left -= block
        limit -= block
    return bytes(out)


class BitReader:
    def __init__(self, data: bytes, offset: int = 0) -> None:
        self.data = data
        self.offset = offset
        self.byte = 0
        self.left = 0

    def bits(self, count: int) -> int:
        value = 0
        for _ in range(count):
            if self.left == 0:
                self.byte = self.data[self.offset] if self.offset < len(self.data) else 0
                self.offset += 1
                self.left = 8
            self.left -= 1
            value = value << 1 | self.byte >> self.left & 1
        return value


def unpack(data: bytes, size: int) -> bytes:
    """Undoes the games' LZSS."""
    reader = BitReader(data)
    out = bytearray()
    window = bytearray(0x2000)
    at = 1
    while len(out) < size:
        if reader.bits(1):
            byte = reader.bits(8)
            out.append(byte)
            window[at] = byte
            at = (at + 1) & 0x1FFF
            continue
        offset = reader.bits(13)
        if offset == 0:
            break
        for i in range(reader.bits(4) + 3):
            byte = window[(offset + i) & 0x1FFF]
            out.append(byte)
            window[at] = byte
            at = (at + 1) & 0x1FFF
    return bytes(out[:size])


def pbg3(data: bytes) -> dict[str, bytes]:
    reader = BitReader(data, 4)

    def varint() -> int:
        return reader.bits((reader.bits(2) + 1) * 8)

    count = varint()
    table = varint()
    reader = BitReader(data, table)
    entries = []
    for _ in range(count):
        varint()
        varint()
        varint()
        offset = varint()
        size = varint()
        name = bytearray()
        while byte := reader.bits(8):
            name.append(byte)
        entries.append((name.decode("cp932"), offset, size))
    files = {}
    for i, (name, offset, size) in enumerate(entries):
        end = entries[i + 1][1] if i + 1 < len(entries) else table
        files[name] = unpack(data[offset:end], size)
    return files


def pbg4_entries(table: bytes, count: int, end: int) -> list[tuple[str, int, int, int]]:
    entries = []
    at = 0
    for _ in range(count):
        stop = table.index(b"\0", at)
        name = table[at:stop].decode("cp932")
        offset, size = struct.unpack_from("<2I", table, stop + 1)
        at = stop + 13
        entries.append((name, offset, size))
    return [
        (name, offset, entries[i + 1][1] if i + 1 < len(entries) else end, size)
        for i, (name, offset, size) in enumerate(entries)
    ]


def pbg4(data: bytes) -> dict[str, bytes]:
    count, table, table_size = struct.unpack_from("<3I", data, 4)
    entries = pbg4_entries(unpack(data[table:], table_size), count, table)
    return {name: unpack(data[offset:end], size) for name, offset, end, size in entries}


def pbgz(data: bytes, keys: dict[str, Key]) -> dict[str, bytes]:
    count, table, table_size = struct.unpack("<3I", decrypt(data[4:16], PBGZ_HEADER))
    count -= 123456
    table -= 345678
    table_size -= 567891
    entries = pbg4_entries(unpack(decrypt(data[table:], PBGZ_TABLE), table_size), count, table)
    files = {}
    for name, offset, end, size in entries:
        file = unpack(data[offset:end], size)
        key = keys.get(chr(file[3])) if file[:3] == b"edz" and len(file) > 4 else None
        if key is not None:
            file = decrypt(file[4:], key) + bytes(4)
        files[name] = file
    return files


def tha1(data: bytes) -> dict[str, bytes]:
    _, table_size, packed_size, count = struct.unpack("<4I", decrypt(data[:16], THA1_HEADER))
    table_size -= 123456789
    packed_size -= 987654321
    count -= 135792468
    table_offset = len(data) - packed_size
    table = unpack(decrypt(data[table_offset:], THA1_TABLE), table_size)
    entries = []
    at = 0
    for _ in range(count):
        stop = table.index(b"\0", at)
        name = table[at:stop].decode("cp932")
        at += (stop - at + 4) // 4 * 4
        offset, size, _ = struct.unpack_from("<3I", table, at)
        at += 12
        entries.append((name, offset, size, sum(name.encode("cp932")) % 8))
    files = {}
    for i, (name, offset, size, key) in enumerate(entries):
        end = entries[i + 1][1] if i + 1 < len(entries) else table_offset
        stored = decrypt(data[offset:end], THA1_FILE_KEYS[key])
        files[name] = stored if end - offset == size else unpack(stored, size)
    return files


def read_files(game: str, data_dir: pathlib.Path) -> dict[str, bytes]:
    """Returns every file in the archives of game under data_dir, by its
    name in lower case; a later archive's file wins."""
    files: dict[str, bytes] = {}
    for name in ARCHIVES[game]:
        data = (data_dir / name).read_bytes()
        if game == "th06":
            found = pbg3(data)
        elif game == "th07":
            found = pbg4(data)
        elif game in PBGZ_FILE_KEYS:
            found = pbgz(data, PBGZ_FILE_KEYS[game])
        else:
            found = tha1(data)
        files.update({key.lower(): value for key, value in found.items()})
    return files
