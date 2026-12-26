"""Cuts the pictures that thpatch lays over the images of ANM files down to
the pieces that change them, as the port converts and lays them.

In th07-th10 a PNG named like an embedded image lies over it sprite by
sprite (stg/anm_image.c); in th06 it replaces the file the entry loads
(th06/anm/texture.c). Both are worked out here in the image's own
format, compared with the image below, and each changed area becomes a
piece: a PNG that the port writes over the image as it is.
"""

import dataclasses
import io
import logging
import struct
import zlib

import numpy as np
from PIL import Image

from import_thpatch import anm
from import_thpatch.anm_edit import A4R4G4B4, BGRA8, R5G6B5, png

log = logging.getLogger("import_thpatch")

# Changed pixels are gathered in blocks of this side; blocks that touch
# make one piece.
BLOCK = 8
MAX_SIDE = 65536.0  # past any side of an image

# th06's texture formats (ANM_TEXTURE_FORMAT) and the bits of their red,
# green, blue and alpha; None keeps a channel, 0 makes alpha opaque.
TH06_DEPTHS: dict[int, tuple[int | None, ...]] = {
    2: (5, 5, 5, 1),  # A1R5G5B5
    3: (5, 6, 5, 0),  # R5G6B5
    4: (None, None, None, 0),  # RGB8
    5: (4, 4, 4, 4),  # A4R4G4B4
}

type Pixels = np.ndarray  # height x width: format pixels, or x 4: RGBA bytes
type EntryKey = tuple[str, int]  # ANM file name and entry number


PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def without_broken_chunks(data: bytes) -> bytes:
    """Returns the PNG file data without its ancillary chunks whose CRC is
    wrong. The port decodes with FFmpeg, which checks no CRC; Pillow
    refuses such files (some thpatch pictures have a broken iCCP)."""
    kept = [PNG_MAGIC]
    at = len(PNG_MAGIC)
    while at + 12 <= len(data):
        (length,) = struct.unpack_from(">I", data, at)
        end = at + 12 + length
        if end > len(data):
            break
        kind, body = data[at + 4 : at + 8], data[at + 8 : end - 4]
        (crc,) = struct.unpack_from(">I", data, end - 4)
        if zlib.crc32(kind + body) == crc or not kind[0] & 0x20:
            kept.append(data[at:end])
        at = end
        if kind == b"IEND":
            break
    return b"".join(kept) + data[at:]


def decode(data: bytes) -> Pixels:
    """Returns the RGBA bytes of the picture file data."""
    if data.startswith(PNG_MAGIC):
        data = without_broken_chunks(data)
    with Image.open(io.BytesIO(data)) as image:
        return np.array(image.convert("RGBA"), dtype=np.uint8)


def channel_bits(fmt: int) -> int:
    """Returns the bits of each channel of fmt, alpha included, or 0 for a
    format without alpha."""
    return {BGRA8: 8, A4R4G4B4: 4}.get(fmt, 0)


def to_format(rgba: Pixels, fmt: int) -> Pixels:
    """Returns rgba as pixels of fmt, as the port converts a picture."""
    r, g, b, a = (rgba[..., i].astype(np.uint32) for i in range(4))
    if fmt == R5G6B5:
        return (r >> 3) << 11 | (g >> 2) << 5 | b >> 3
    bits = channel_bits(fmt)
    lost = 8 - bits
    return (a >> lost) << (bits * 3) | (r >> lost) << (bits * 2) | (g >> lost) << bits | b >> lost


def to_rgba(pixels: Pixels, fmt: int) -> Pixels:
    """Returns the pixels of fmt as RGBA bytes that convert back to them."""

    def widen(value: Pixels, bits: int) -> Pixels:
        return (value << (8 - bits) | value >> (2 * bits - 8)) if bits < 8 else value

    if fmt == R5G6B5:
        channels = [widen(pixels >> 11 & 31, 5), widen(pixels >> 5 & 63, 6), widen(pixels & 31, 5)]
        channels.append(np.full_like(pixels, 255))
    else:
        bits = channel_bits(fmt)
        mask = (1 << bits) - 1
        shifts = (bits * 2, bits, 0, bits * 3)
        channels = [(pixels >> shift & mask) * (255 // mask) for shift in shifts]
    return np.stack(channels, axis=-1).astype(np.uint8)


def image_pixels(image: bytes) -> tuple[int, Pixels] | None:
    """Returns the format and pixels of the THTX block image, or None for a
    format that the port does not lay pictures over."""
    fmt, width, height = (int.from_bytes(image[i : i + 2], "little") for i in (6, 8, 10))
    kind = {BGRA8: "<u4", R5G6B5: "<u2", A4R4G4B4: "<u2"}.get(fmt)
    if kind is None or not width or not height:
        return None
    count = width * height
    pixels = np.frombuffer(image, dtype=kind, count=count, offset=16)
    return fmt, pixels.astype(np.uint32).reshape(height, width)


def blend(below: Pixels, above: Pixels, bits: int) -> Pixels:
    """Returns above blended over below as the port does: the alphas add
    up, so that an opaque pixel stays opaque."""
    top = (1 << bits) - 1
    alpha = above >> (bits * 3) & top
    pixel = np.minimum((below >> (bits * 3) & top) + alpha, top) << (bits * 3)
    for shift in range(0, bits * 3, bits):
        low, high = below >> shift & top, above >> shift & top
        pixel |= ((low * (top - alpha) + high * alpha) >> bits) << shift
    return pixel


def lay_rect(image: Pixels, fmt: int, layer: Pixels, x: int, y: int, width: int, height: int) -> None:
    """Lays the format pixels layer over image in the rectangle, which is
    inside image: as they are, blended when every pixel below is opaque,
    and not at all when every pixel of the layer is clear."""
    right, bottom = min(x + width, layer.shape[1]), min(y + height, layer.shape[0])
    if right <= x or bottom <= y:
        return
    above = layer[y:bottom, x:right]
    bits = channel_bits(fmt)
    if bits:
        top = (1 << bits) - 1
        if not (above >> (bits * 3) & top).any():
            return
        below = image[y:bottom, x:right]
        if ((below >> (bits * 3) & top) == top).all():
            above = blend(below, above, bits)
    image[y:bottom, x:right] = above


def lay(image: Pixels, fmt: int, picture: Pixels, sprites: list[tuple[float, float, float, float]]) -> None:
    """Lays the RGBA picture over the format pixels image, sprite by sprite
    as AnmImage_Lay does; an entry of at most one sprite takes it whole."""
    height, width = image.shape
    layer = to_format(picture, fmt)
    if len(sprites) <= 1:
        lay_rect(image, fmt, layer, 0, 0, width, height)
        return
    for sx, sy, sw, sh in sprites:
        if not all(0.0 <= side < MAX_SIDE for side in (sx, sy, sw, sh)):
            continue
        x, y = int(sx) % width, int(sy) % height
        w, h = min(int(sw), width), min(int(sh), height)
        past_x, past_y = x + w - width, y + h - height
        if past_x > 0:
            w -= past_x
        if past_y > 0:
            h -= past_y
        if past_x > 0 and past_y > 0:
            lay_rect(image, fmt, layer, 0, 0, past_x, past_y)
        if past_x > 0:
            lay_rect(image, fmt, layer, 0, y, past_x, h)
        if past_y > 0:
            lay_rect(image, fmt, layer, x, 0, w, past_y)
        lay_rect(image, fmt, layer, x, y, w, h)


def quantize(rgba: Pixels, fmt: int) -> Pixels:
    """Returns rgba rounded to the bits of th06's texture format fmt, each
    channel widened back to 8 bits, as Image_Quantize does."""
    out = rgba.copy()
    for channel, bits in enumerate(TH06_DEPTHS.get(fmt, (None,) * 4)):
        if bits == 0:
            out[..., channel] = 255
        elif bits is not None:
            top = (1 << bits) - 1
            value = (out[..., channel].astype(np.uint32) * top + 127) // 255
            out[..., channel] = (value * 255 // top).astype(np.uint8)
    return out


def th06_files(color: Pixels, alpha: Pixels | None, key: int) -> Pixels:
    """Returns the image of an entry's files as the port composes it for
    pieces: clear where opaque colours match the colour key, and the alpha
    from the second file when the first has none."""
    out = color.copy()
    if (out[..., 3] == 255).all():
        if key:
            match = (out[..., :3] == [key >> 16 & 255, key >> 8 & 255, key & 255]).all(axis=-1)
            out[match, 3] = 0
        if alpha is not None and alpha.shape == out.shape:
            out[..., 3] = alpha[..., 2]
    return out


def th06_load(color: Pixels, alpha: Pixels | None, key: int, fmt: int) -> Pixels:
    """Returns the texture that th06 loads from its files, before any
    filtering: the colours quantized, and the alpha file's blue quantized
    and taken as alpha when the colours have no alpha."""
    if not (color[..., 3] == 255).all():
        return quantize(color, fmt)
    out = quantize(th06_files(color, None, key), fmt)
    if alpha is not None and alpha.shape == out.shape:
        out[..., 3] = quantize(alpha, fmt)[..., 2]
        out = quantize(out, fmt)
    return out


def pieces(before: Pixels, after: Pixels) -> list[tuple[int, int, int, int]]:
    """Returns the rectangles, x, y, width and height, that hold every pixel
    where after differs from before: one per group of touching blocks."""
    changed = before != after
    if changed.ndim == 3:
        changed = changed.any(axis=-1)
    height, width = changed.shape
    rows, cols = -(-height // BLOCK), -(-width // BLOCK)
    padded = np.zeros((rows * BLOCK, cols * BLOCK), dtype=bool)
    padded[:height, :width] = changed
    blocks = padded.reshape(rows, BLOCK, cols, BLOCK).any(axis=(1, 3))
    seen = np.zeros_like(blocks)
    rects = []
    for start in zip(*np.nonzero(blocks)):
        if seen[start]:
            continue
        seen[start] = True
        group, todo = [], [start]
        while todo:
            r, c = todo.pop()
            group.append((r, c))
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    n = (r + dr, c + dc)
                    if 0 <= n[0] < rows and 0 <= n[1] < cols and blocks[n] and not seen[n]:
                        seen[n] = True
                        todo.append(n)
        mask = np.zeros_like(blocks)
        mask[tuple(zip(*group))] = True
        cells = np.repeat(np.repeat(mask, BLOCK, axis=0), BLOCK, axis=1)[:height, :width] & changed
        ys, xs = np.nonzero(cells)
        rects.append((int(xs.min()), int(ys.min()), int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)))
    return merge(rects)


def merge(rects: list[tuple[int, int, int, int]]) -> list[tuple[int, int, int, int]]:
    """Returns rects with those that overlap joined into their bounds, so
    that no pixel lies in two pieces."""
    rects = list(rects)
    joined = True
    while joined:
        joined = False
        for i in range(len(rects)):
            for j in range(i + 1, len(rects)):
                ax, ay, aw, ah = rects[i]
                bx, by, bw, bh = rects[j]
                if ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah:
                    x, y = min(ax, bx), min(ay, by)
                    rects[i] = (x, y, max(ax + aw, bx + bw) - x, max(ay + ah, by + bh) - y)
                    del rects[j]
                    joined = True
                    break
            if joined:
                break
    return sorted(rects, key=lambda rect: (rect[1], rect[0]))


@dataclasses.dataclass
class Below:
    """What the patches below lay over a game's ANM images."""

    pictures: dict[str, list[bytes]] = dataclasses.field(default_factory=dict)  # by path, lowest first
    anms: dict[str, bytes] = dataclasses.field(default_factory=dict)  # their copies of ANM files, by name
    images: dict[EntryKey, Pixels] = dataclasses.field(default_factory=dict)  # after their pieces
    kept: set[str] = dataclasses.field(default_factory=set)  # pictures left whole


@dataclasses.dataclass
class Trim:
    """The pieces of one patch for one game."""

    tables: dict[str, str]  # the [pieces] table by ANM file name
    files: dict[str, bytes]  # the piece PNGs by path
    trimmed: set[str]  # the paths of the patch's pictures that pieces stand for


def normalize(path: str) -> str:
    return path.replace("\\", "/").lower().lstrip("/")


def find_picture(name: str, paths: set[str] | dict[str, object]) -> str | None:
    """Returns the path among paths that the port finds the entry image
    name under: the whole path, else its last component alone."""
    path = normalize(name)
    if path in paths:
        return path
    last = path.rsplit("/", 1)[-1]
    return last if last in paths else None


def sprites_of(original: anm.Entry, patched: anm.Entry | None) -> list[tuple[float, float, float, float]]:
    """Returns the sprites of original with the rectangles that patched
    gives them, as the port's edits set them."""
    rects = [sprite[1:] for sprite in original.sprites]
    for i, sprite in enumerate(patched.sprites[: len(rects)] if patched else []):
        rects[i] = sprite[1:]
    return rects


def work_out(
    embeds_images: bool,
    entry: anm.Entry,
    patched: anm.Entry | None,
    copies: list[bytes],
    files: dict[str, bytes],
) -> tuple[int, Pixels, Pixels] | None:
    """Returns the format of the image of entry (0 for RGBA bytes), the
    image as the port loads it without the patches and with copies laid
    over it, lowest first, or None when the port
    takes no pieces for it. files holds the game's files by path, the
    patches' own first."""
    if embeds_images:
        if not entry.image or (patched and patched.image and patched.image != entry.image):
            return None
        found = image_pixels(entry.image)
        if found is None:
            return None
        fmt, base = found
        after = base.copy()
        sprites = sprites_of(entry, patched)
        for copy in copies:
            lay(after, fmt, decode(copy), sprites)
        return fmt, base, after
    color_path = find_picture(entry.name, files)
    if color_path is None:
        return None
    alpha_path = find_picture(entry.name2, files) if entry.name2 else None
    color = decode(files[color_path])
    alpha = decode(files[alpha_path]) if alpha_path else None
    picture = decode(copies[-1])
    if picture.shape != color.shape:
        return None
    if alpha is not None and (picture[..., 3] == 255).all():
        # Pieces of an opaque picture over an alpha file come out a few
        # levels off the whole picture on screen.
        return None
    fmt, key = entry.fields[5], entry.fields[6]
    return 0, quantize(th06_files(color, alpha, key), fmt), th06_load(picture, alpha, key, fmt)


def trim(
    embeds_images: bool,
    originals: dict[str, bytes],
    below: Below,
    pictures: dict[str, bytes],
    anms: dict[str, bytes],
    folder: str,
) -> tuple[Trim, Below]:
    """Returns the pieces that stand for a patch's PNG files pictures, by
    path, over what the patches below lay, and what the patches up to this
    one lay. originals holds the game's own files by lower-case path, anms
    the patch's copies of ANM files by name. The pieces go in anm/folder:
    the port finds a piece in the highest patch that has its path, so each
    patch of a stack needs its own folder."""
    up = Below(
        {p: [*c] for p, c in below.pictures.items()}, {**below.anms, **anms}, dict(below.images), set(below.kept)
    )
    for path, data in pictures.items():
        up.pictures.setdefault(path, []).append(data)
    # The pictures that stay as they are hide the game's own files of their
    # name; the port's pieces go over those.
    files = {**originals, **{p: c[-1] for p, c in up.pictures.items() if p in up.kept}}
    loose = {path for path in originals if not path.endswith(".anm")}
    planned: dict[EntryKey, tuple[str, int, Pixels, Pixels]] = {}
    for anm_path, data in sorted(originals.items()):
        if not anm_path.endswith(".anm"):
            continue
        name = anm_path.rsplit("/", 1)[-1]
        patched = anm.read(up.anms[name]) if name in up.anms else []
        for index, entry in enumerate(anm.read(data)):
            path = find_picture(entry.name, up.pictures)
            if path is None or path in up.kept:
                continue
            if embeds_images and path in loose:
                up.kept.add(path)
                continue
            other = patched[index] if index < len(patched) else None
            try:
                images = work_out(embeds_images, entry, other, up.pictures[path], files)
            except OSError as error:  # Pillow cannot read a picture
                log.warning("%s entry %d: %s; %s stays whole", name, index, error, path)
                up.kept.add(path)
                continue
            if images is None:
                log.warning("%s entry %d takes no pieces; %s stays whole", name, index, path)
                up.kept.add(path)
                continue
            key = (name.removesuffix(".anm"), index)
            fmt, base, after = images
            planned[key] = (path, fmt, below.images.get(key, base), after)
    result = Trim({}, {}, set())
    lists: dict[str, list[str]] = {}
    for key, (path, fmt, before, after) in sorted(planned.items()):
        if path in up.kept:
            continue
        result.trimmed.add(path)
        up.images[key] = after
        items = []
        for k, (x, y, w, h) in enumerate(pieces(before, after)):
            part = after[y : y + h, x : x + w]
            rgba = part if fmt == 0 else to_rgba(part, fmt)
            file = f"anm/{folder}/{key[0]}-{key[1]}.{k}.png"
            result.files[file] = png(w, h, np.ascontiguousarray(rgba).tobytes())
            items.append(f'{{path = "{file}", x = {x}, y = {y}}}')
        if items:
            lists.setdefault(key[0], []).append(f"{key[1]} = [{', '.join(items)}]")
    result.tables = {name: "[pieces]\n" + "".join(line + "\n" for line in lines) for name, lines in lists.items()}
    result.trimmed &= set(pictures)
    return result, up
