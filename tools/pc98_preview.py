"""Renders every PC-98 picture of the games, for review in an image viewer.

Reads the user's PC-98 hard disk image (Anex86 .hdi) read only and finds the
game folders on it. Every picture of a game is written into OUT/<game>/,
at its own size, as KEY.1-original.png. A picture with a plate under
detext/<game>/images/ also gets KEY.2-detext.png, with the plate applied. One
with an overlay under lang_en/<game>/images/ also gets KEY.3-en.png, with the
overlay on top. Keys match the patch files case-insensitively; a "/" in a
key becomes "_". Pixels without color, such as a CDG pixel outside its alpha
mask, show as a grey checkerboard.

An overlay is applied as the port does it: every opaque pixel maps to the
nearest color of the picture's palette; on a PI/GRP a transparent pixel
keeps the original's, and a magenta one is ignored; on a BFT font or CDG
sheet magenta clears the pixel; on a gaiji sheet the color is copied.

    python3 tools/pc98_preview.py HDI OUT [GAME...] [--patches DIR]

GAME is th01 to th05 (default all). DIR is the patch tree holding detext/
and lang_en/ (default: the repo this script is in). Nothing from the game
is written anywhere but OUT.
"""

import argparse
import pathlib
import struct

from PIL import Image

RGB = tuple[int, int, int]
Pixel = RGB | None
GAMES = ["th01", "th02", "th03", "th04", "th05"]
DEFAULT: list[RGB] = [
    (0, 0, 0),
    (0, 0, 119),
    (119, 0, 0),
    (119, 0, 119),
    (0, 119, 0),
    (0, 119, 119),
    (119, 119, 0),
    (119, 119, 119),
    (0, 0, 0),
    (0, 0, 255),
    (255, 0, 0),
    (255, 0, 255),
    (0, 255, 0),
    (0, 255, 255),
    (255, 255, 0),
    (255, 255, 255),
]
# A plain 16-color ramp for sheets that carry no palette of their own.
GREY: list[RGB] = [(i * 17, i * 17, i * 17) for i in range(16)]
# A data file of each game, to find its folder on the image.
MARKERS = {
    "th01": "REIIDEN2.GRP",
    "th02": "東方封魔.録",
    "th03": "夢時空1.DAT",
    "th04": "東方幻想.郷",
    "th05": "怪綺談1.DAT",
}


class Picture:
    """A decoded picture: pixels (None where it has no color) and its palette."""

    def __init__(
        self,
        kind: str,
        width: int,
        height: int,
        pixels: list[Pixel],
        palette: list[RGB],
        transparent: bool = False,
    ) -> None:
        # kind is "pi", "bft", "cdg" or "sheet", as the port's translators.
        self.kind = kind
        self.width = width
        self.height = height
        self.pixels = pixels
        self.palette = palette
        self.transparent = transparent


# ---- the hard disk image ----


class Hdi:
    """The first FAT12/FAT16 partition of an Anex86 image, read only."""

    def __init__(self, path: pathlib.Path) -> None:
        self.data = path.read_bytes()
        d = self.data
        reserved, _, header, _size, sector, sectors, heads = struct.unpack_from(
            "<7I", d, 0
        )
        if reserved != 0 or sector not in (256, 512, 1024, 2048):
            raise ValueError("not an Anex86 image")
        start = self._partition(header, sector, sectors, heads)
        (ssize,) = struct.unpack_from("<H", d, start + 11)
        csectors = d[start + 13]
        (res,) = struct.unpack_from("<H", d, start + 14)
        fats = d[start + 16]
        (root_entries,) = struct.unpack_from("<H", d, start + 17)
        (small,) = struct.unpack_from("<H", d, start + 19)
        (fat_sectors,) = struct.unpack_from("<H", d, start + 22)
        (large,) = struct.unpack_from("<I", d, start + 32)
        total = small or large
        root_sectors = (root_entries * 32 + ssize - 1) // ssize
        data_sector = res + fats * fat_sectors + root_sectors
        clusters = (total - data_sector) // csectors
        self.fat16 = clusters >= 4085
        self.cluster = csectors * ssize
        self.root = start + (res + fats * fat_sectors) * ssize
        self.root_size = root_entries * 32
        self.data_at = start + data_sector * ssize
        fat_at = start + res * ssize
        self.next: list[int] = []
        for i in range(clusters + 2):
            if self.fat16:
                self.next.append(struct.unpack_from("<H", d, fat_at + 2 * i)[0])
            else:
                (pair,) = struct.unpack_from("<H", d, fat_at + i * 3 // 2)
                self.next.append(pair >> 4 if i & 1 else pair & 0xFFF)
        self.end = 0xFFF8 if self.fat16 else 0xFF8
        # Lowercase path -> (first cluster, size), for files only.
        self.files: dict[str, tuple[int, int]] = {}
        self._walk(self.root, self.root_size, "", 0)

    def _partition(self, header: int, sector: int, sectors: int, heads: int) -> int:
        for i in range(min(sector // 32, 16)):
            at = header + sector + i * 32
            system = self.data[at + 1]
            if system & 0x80 and system & 0x7F in (0x01, 0x11, 0x21):
                s, h, c = struct.unpack_from("<BBH", self.data, at + 8)
                return header + ((c * heads + h) * sectors + s) * sector
        raise ValueError("no active FAT partition")

    def _chain(self, first: int) -> list[int]:
        out: list[int] = []
        while 2 <= first < len(self.next) and first not in out:
            out.append(first)
            first = self.next[first]
            if first >= self.end:
                break
        return out

    def _read(self, first: int, size: int | None) -> bytes:
        parts = []
        for c in self._chain(first):
            at = self.data_at + (c - 2) * self.cluster
            parts.append(self.data[at : at + self.cluster])
        body = b"".join(parts)
        return body if size is None else body[:size]

    def _walk(self, at: int, size: int, prefix: str, depth: int) -> None:
        raw = self.data[at : at + size] if depth == 0 else self._read(at, None)
        for i in range(0, len(raw) - 31, 32):
            e = raw[i : i + 32]
            if e[0] == 0:
                break
            if e[0] == 0xE5 or e[11] == 0x0F or e[11] & 0x08:
                continue
            name = bytes([0xE5]) + e[1:8] if e[0] == 5 else e[:8]
            ext = e[8:11].rstrip(b" ")
            full = name.rstrip(b" ") + (b"." + ext if ext else b"")
            text = full.decode("cp932", "replace").lower()
            if text in (".", ".."):
                continue
            (cluster,) = struct.unpack_from("<H", e, 26)
            (length,) = struct.unpack_from("<I", e, 28)
            if e[11] & 0x10 and depth < 32:
                self._walk(cluster, 0, prefix + text + "/", depth + 1)
            else:
                self.files[prefix + text] = (cluster, length)

    def game_folder(self, marker: str) -> str:
        """The folder (with a trailing slash, or "") holding the marker file."""
        want = marker.lower()
        for path in self.files:
            if path == want or path.endswith("/" + want):
                return path[: len(path) - len(want)]
        raise FileNotFoundError(marker)

    def read(self, path: str) -> bytes:
        cluster, size = self.files[path.lower()]
        return self._read(cluster, size)


# ---- the archives ----


def pf_fixed(data: bytes, key: int) -> dict[str, bytes]:
    """th02's archive: a fixed key, entries of 32 bytes."""
    out = {}
    at = 0
    while struct.unpack_from("<H", data, at)[0] != 0:
        (kind,) = struct.unpack_from("<H", data, at)
        name = bytes((~b) & 0xFF for b in data[at + 3 : at + 16].split(b"\0")[0])
        packed, size, offset = struct.unpack_from("<III", data, at + 16)
        raw = data[offset : offset + packed]
        body = bytearray()
        if kind == 0xF388:
            body = bytearray(b ^ key for b in raw)
        else:
            previous = -1
            i = 0
            while len(body) < size:
                value = raw[i] ^ key
                i += 1
                body.append(value)
                if value == previous and i < len(raw):
                    body += bytes([previous]) * (raw[i] ^ key)
                    i += 1
                previous = value
            del body[size:]
        out[name.decode("cp932").lower()] = bytes(body)
        at += 32
    return out


def pf_rolling(data: bytes) -> dict[str, bytes]:
    """th03 to th05's archive: a rolling-key directory."""
    size, _, count, key = struct.unpack_from("<HHHH", data, 0)
    directory = bytearray(data[16 : 16 + size])
    for i in range(size):
        directory[i] ^= key
        key = (key - directory[i]) & 0xFF
    out = {}
    for n in range(count):
        at = n * 32
        kind, ekey = struct.unpack_from("<HB", directory, at)
        name = bytes(directory[at + 3 : at + 16]).split(b"\0")[0]
        packed, length, offset = struct.unpack_from("<HHI", directory, at + 16)
        raw = data[offset : offset + packed]
        body = bytearray()
        previous = -1
        i = 0
        while i < len(raw):
            value = raw[i] ^ ekey
            i += 1
            body.append(value)
            if kind == 0x9595 and value == previous:
                body += bytes([value]) * (raw[i] ^ ekey)
                i += 1
            previous = value
        out[name.decode("cp932").lower()] = bytes(body[:length])
    return out


def load_packs(hdi: Hdi, game: str, folder: str) -> dict[str, dict[str, bytes]]:
    """The game's archives by the key folder their pictures belong to."""

    def read(name: str) -> bytes:
        return hdi.read(folder + name)

    if game == "th02":
        return {"": pf_fixed(read("東方封魔.録"), 0x12)}
    if game == "th03":
        merged: dict[str, bytes] = {}
        for name in ("夢時空1.DAT", "夢時空2.DAT"):
            merged.update(pf_rolling(read(name)))
        return {"": merged}
    if game == "th04":
        return {
            "op": pf_rolling(read("幻想郷ED.DAT")),
            "main": pf_rolling(read("東方幻想.郷")),
        }
    if game == "th05":
        return {
            "op": pf_rolling(read("怪綺談1.DAT")),
            "main": pf_rolling(read("怪綺談2.DAT")),
        }
    return {}


# ---- the picture decoders ----


class Bits:
    def __init__(self, data: bytes, at: int) -> None:
        self.data, self.at, self.byte, self.left = data, at, 0, 0

    def read(self, count: int) -> int:
        value = 0
        for _ in range(count):
            if self.left == 0:
                self.byte = self.data[self.at] if self.at < len(self.data) else 0
                self.at += 1
                self.left = 8
            self.left -= 1
            value = (value << 1) | ((self.byte >> self.left) & 1)
        return value


def read_color(bits: Bits, colors: list[list[int]], context: int) -> int:
    base, count = 0, 1
    if bits.read(1) == 0:
        base = 2
        if bits.read(1):
            base, count = 4, 2
            if bits.read(1):
                base, count = 8, 3
    index = base + bits.read(count)
    row = colors[context]
    color = row.pop(index)
    row.insert(0, color)
    return color


def decode_pi(data: bytes) -> Picture:
    zn = data[:2] == b"ZN"
    at = 2
    while data[at] != 0:
        at += 1
    at += 1
    mode = data[at]
    at += 1 + 2 + 1 + 4
    (ext,) = struct.unpack_from(">H", data, at)
    at += 2 + ext
    width, height = struct.unpack_from(">HH", data, at)
    at += 4
    if mode & 0x80 == 0:
        palette: list[RGB] = []
        for _ in range(16):
            r, g, b = data[at : at + 3]
            at += 3
            palette.append((r * 17, g * 17, b * 17) if zn else (r, g, b))
    else:
        palette = DEFAULT
    bits = Bits(data, at)
    colors = [[(c - i) & 15 for i in range(16)] for c in range(16)]
    first = read_color(bits, colors, 0)
    second = read_color(bits, colors, first)
    seed = width * 2
    end = seed + width * height
    px = bytearray(end)
    px[0:seed:2] = bytes([first]) * width
    px[1:seed:2] = bytes([second]) * width
    cursor, previous = seed, 0
    while cursor < end:
        position = bits.read(2)
        if position == 3:
            position += bits.read(1)
        if position == 0:
            distance = 2 if px[cursor - 1] == px[cursor - 2] else 4
        else:
            distance = [0, width, width * 2, width - 1, width + 1][position]
        prediction = 4 if position == 0 else distance
        if prediction == previous:
            while True:
                for _ in range(2):
                    if cursor < end:
                        px[cursor] = read_color(bits, colors, px[cursor - 1])
                        cursor += 1
                if not (bits.read(1) and cursor < end):
                    break
            previous = 0
        else:
            exponent = 0
            while bits.read(1):
                exponent += 1
            pairs = (1 << exponent) | bits.read(exponent)
            for _ in range(min(pairs * 2, end - cursor)):
                px[cursor] = px[cursor - distance]
                cursor += 1
            previous = prediction
    return Picture("pi", width, height, [palette[p] for p in px[seed:]], palette)


def decode_bfnt(data: bytes) -> Picture:
    color = data[5]
    width, height, first, last = struct.unpack_from("<HHHH", data, 8)
    count = last - first + 1
    at = 32
    palette = GREY
    if color == 0x83:
        palette = []
        for _ in range(16):
            b, r, g = data[at : at + 3]
            at += 3
            palette.append((r, g, b))
    total = width * height * count
    if color == 0:
        raw = [(data[at + i // 8] >> (7 - i % 8)) & 1 for i in range(total)]
        palette = [(0, 0, 0), (255, 255, 255)] + GREY[2:]
    else:
        raw = []
        for byte in data[at : at + total // 2]:
            raw += [byte >> 4, byte & 15]
    # Glyphs follow one another; the sheet lays them left to right.
    sheet: list[Pixel] = [None] * total
    for glyph in range(count):
        for y in range(height):
            for x in range(width):
                p = raw[glyph * width * height + y * width + x]
                sheet[y * width * count + glyph * width + x] = (
                    None if p == 0 else palette[p]
                )
    return Picture("bft", width * count, height, sheet, palette, True)


def decode_cdg(data: bytes, game: str) -> Picture:
    plane_size, width, height = struct.unpack_from("<HHH", data, 0)
    count, layout = max(data[10], 1), data[11]
    if game == "th03":
        planes, alpha, row = 5, True, width // 8
    else:
        planes = {0: 4, 1: 5, 2: 1}[layout]
        alpha = layout != 0
        row = struct.unpack_from("<H", data, 8)[0] * 4
    first_color = 1 if alpha else 0
    sheet: list[Pixel] = [None] * (width * count * height)
    for image in range(count):
        base = 16 + image * planes * plane_size
        for y in range(height):
            for x in range(width):
                at = base + (height - 1 - y) * row + x // 8
                bit = 0x80 >> (x & 7)
                if alpha and not data[at] & bit:
                    continue
                c = 0
                rgb: RGB = (255, 255, 255)
                if planes > 1:
                    for plane in range(4):
                        if data[at + (first_color + plane) * plane_size] & bit:
                            c |= 1 << plane
                    rgb = DEFAULT[c]
                sheet[y * width * count + image * width + x] = rgb
    return Picture("cdg", width * count, height, sheet, DEFAULT, alpha)


def decode_gaiji(com: bytes) -> Picture:
    """th05's ZUN.COM holds 256 1-bit 16x16 glyphs in its "-G" member."""
    base = 0x2F
    (count,) = struct.unpack_from("<H", com, 0x1DF + base)
    names = [com[0x1E1 + base + i * 8 : 0x1E1 + base + i * 8 + 8] for i in range(count)]
    member = names.index(b"-G      ")
    (start,) = struct.unpack_from("<H", com, 0x2E1 + base + member * 2)
    start += base
    (pixels,) = struct.unpack_from("<H", com, start + 8)
    at = start + pixels - 0x100
    total = 256 * 16 * 16
    raw = [(com[at + i // 8] >> (7 - i % 8)) & 1 for i in range(total)]
    sheet: list[Pixel] = [None] * total
    for glyph in range(256):
        for y in range(16):
            for x in range(16):
                if raw[(glyph * 16 + y) * 16 + x]:
                    sheet[y * 16 * 256 + glyph * 16 + x] = (255, 255, 255)
    return Picture("sheet", 16 * 256, 16, sheet, GREY, True)


def decode_point_digits(exe: bytes) -> Picture:
    """MAIN.EXE's 12 point number glyphs, 8x8 each, side by side."""
    # Each glyph is 8 copies, shifted 0-7 pixels, of 8 rows of 16 pixels.
    # The unshifted row is the low byte of each word; the zero glyph finds them.
    rows = (0x00, 0x38, 0x44, 0x82, 0x82, 0x82, 0x44, 0x38)
    zero = bytes(b for row in rows for b in (row, 0))
    at = exe.find(zero)
    if at < 0:
        raise ValueError("no point digits in MAIN.EXE")
    sheet: list[Pixel] = [None] * (12 * 8 * 8)
    for glyph in range(12):
        for y in range(8):
            row = exe[at + glyph * 128 + y * 2]
            for x in range(8):
                if (row >> (7 - x)) & 1:
                    sheet[y * 96 + glyph * 8 + x] = (255, 255, 255)
    return Picture("sheet", 96, 8, sheet, GREY, True)


def original(
    hdi: Hdi, game: str, folder: str, packs: dict[str, dict[str, bytes]], key: str
) -> Picture:
    prefix, _, base = key.rpartition("/")
    low = key.lower()
    if low == "pointnum.bmp":
        return decode_point_digits(hdi.read(folder + "main.exe"))
    if low == "zun.com" or game == "th01":
        data = hdi.read(folder + low)
    else:
        data = packs[prefix][base.lower()]
    if low.endswith((".pi", ".grp")):
        return decode_pi(data)
    if low.endswith(".bft"):
        return decode_bfnt(data)
    if low.endswith((".cdg", ".cd2")):
        return decode_cdg(data, game)
    if low == "zun.com":
        return decode_gaiji(data)
    raise ValueError("unknown picture type")


# ---- overlays ----


def nearest(palette: list[RGB], first: int, rgb: RGB) -> RGB:
    return min(
        palette[first:],
        key=lambda c: (
            (c[0] - rgb[0]) ** 2 + (c[1] - rgb[1]) ** 2 + (c[2] - rgb[2]) ** 2
        ),
    )


def apply(picture: Picture, plate: Image.Image) -> Picture:
    """The picture with a PNG applied as the port's translator does."""
    out = list(picture.pixels)
    first = 1 if picture.kind == "bft" and len(picture.palette) == 16 else 0
    for i, (r, g, b, a) in enumerate(struct.iter_unpack("4B", plate.tobytes())):
        if a < 128:
            continue
        clear = (r, g, b) == (255, 0, 255)
        if picture.kind == "pi":
            if not clear:
                out[i] = nearest(picture.palette, 0, (r, g, b))
        elif clear:
            if picture.transparent:
                out[i] = None
        elif picture.kind == "sheet":
            out[i] = (r, g, b)
        else:
            out[i] = nearest(picture.palette, first, (r, g, b))
    return Picture(
        picture.kind,
        picture.width,
        picture.height,
        out,
        picture.palette,
        picture.transparent,
    )


def checker(x: int, y: int) -> RGB:
    return (96, 96, 96) if (x // 4 + y // 4) % 2 else (64, 64, 64)


def save(path: pathlib.Path, picture: Picture) -> None:
    w, h = picture.width, picture.height
    image = Image.new("RGB", (w, h))
    image.putdata(
        [
            p if p is not None else checker(i % w, i // w)
            for i, p in enumerate(picture.pixels)
        ]
    )
    image.save(path)


def layer(png: pathlib.Path, picture: Picture, problems: list[str]) -> Picture:
    """The picture with the plate or overlay png applied."""
    plate = Image.open(png).convert("RGBA")
    if plate.size != (picture.width, picture.height):
        problems.append(
            f"{png.name} is {plate.size[0]}x{plate.size[1]}, "
            f"the picture {picture.width}x{picture.height}"
        )
        return picture
    return apply(picture, plate)


PICTURES = (".pi", ".grp", ".bft", ".cdg", ".cd2")


def pictures_of(hdi: Hdi, folder: str, packs: dict[str, dict[str, bytes]]) -> list[str]:
    """The keys of every picture of the game, in lowercase."""
    if not packs:
        names = (path[len(folder) :] for path in hdi.files if path.startswith(folder))
        keys = {name for name in names if "/" not in name and name.endswith(PICTURES)}
    else:
        keys = {
            f"{prefix}/{name}" if prefix else name
            for prefix, pack in packs.items()
            for name in pack
            if name.endswith(PICTURES)
        }
    return sorted(keys)


def patches_of(root: pathlib.Path) -> dict[str, pathlib.Path]:
    """The PNGs under root by their key in lowercase."""
    if not root.is_dir():
        return {}
    return {
        png.relative_to(root).as_posix()[: -len(".png")].lower(): png
        for png in root.rglob("*.png")
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("hdi", type=pathlib.Path)
    parser.add_argument("out", type=pathlib.Path)
    parser.add_argument("games", nargs="*", choices=GAMES, metavar="GAME")
    parser.add_argument(
        "--patches",
        type=pathlib.Path,
        default=pathlib.Path(__file__).resolve().parent.parent,
    )
    args = parser.parse_args()
    games = args.games or GAMES
    hdi = Hdi(args.hdi)
    total = failed = 0
    for game in games:
        folder = hdi.game_folder(MARKERS[game])
        packs = load_packs(hdi, game, folder)
        trees = {
            label: patches_of(args.patches / tree / game / "images")
            for label, tree in (("detext", "detext"), ("en", "lang_en"))
        }
        keys = pictures_of(hdi, folder, packs)
        # The gaiji sheet decodes only in the games that patch it.
        if any("zun.com" in tree for tree in trees.values()):
            keys.append("zun.com")
        # So do the point digits, which live in MAIN.EXE.
        if any("pointnum.bmp" in tree for tree in trees.values()):
            keys.append("pointnum.bmp")
        for missing in sorted(set().union(*trees.values()) - set(keys)):
            print(f"{game} {missing}: FAILED, patched but not in the game data")
            failed += 1
        done = 0
        for key in keys:
            problems: list[str] = []
            try:
                base = original(hdi, game, folder, packs, key)
            except KeyError:
                print(f"{game} {key}: FAILED, not in the game data")
                failed += 1
                continue
            except (ValueError, IndexError, struct.error) as err:
                print(f"{game} {key}: FAILED to decode ({err!r})")
                failed += 1
                continue
            folder_out = args.out / game
            folder_out.mkdir(parents=True, exist_ok=True)
            name = key.replace("/", "_").upper()
            save(folder_out / f"{name}.1-original.png", base)
            stage = base
            for n, label in enumerate(("detext", "en"), 2):
                png = trees[label].get(key)
                if png is None:
                    continue
                stage = layer(png, stage, problems)
                save(folder_out / f"{name}.{n}-{label}.png", stage)
            note = "; ".join(problems)
            print(f"{game} {key}" + (f"  WARNING {note}" if note else ""))
            done += 1
        print(f"{game}: {done} rendered")
        total += done
    print(f"{total} rendered, {failed} failed")


if __name__ == "__main__":
    main()
