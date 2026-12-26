import io
import struct

import numpy as np
from PIL import Image

from import_thpatch.anm_edit import A4R4G4B4, BGRA8, R5G6B5
from import_thpatch.picture_trim import Below, blend, decode, lay, pieces, quantize, th06_load, to_format, to_rgba, trim

HEADER_SIZE = 64


def build(
    sprites: list[tuple[float, float, float, float]],
    name: str,
    image: bytes = b"",
    version: int = 2,
    name2: str = "",
    fmt: int = 0,
) -> bytes:
    """Returns an ANM file of one entry with sprites, no scripts, the image
    name (and name2 in version 0) and the THTX block image."""
    sprite_at = HEADER_SIZE + 4 * len(sprites)
    name_at = sprite_at + 20 * len(sprites)
    names = name.encode() + b"\0"
    name2_at = name_at + len(names) if name2 else 0
    names += name2.encode() + b"\0" if name2 else b""
    names += bytes(-len(names) % 4)
    image_at = name_at + len(names) if image else 0
    header = [len(sprites), 0, 0, 2, 1, fmt, 0, name_at, 0, name2_at, version, 0, image_at, int(bool(image)), 0, 0]
    table = b"".join(struct.pack("<I", sprite_at + 20 * i) for i in range(len(sprites)))
    rects = b"".join(struct.pack("<I4f", i, *rect) for i, rect in enumerate(sprites))
    return struct.pack("<16I", *header) + table + rects + names + image


def thtx(fmt: int, pixels: list[int], width: int, height: int) -> bytes:
    kind = "<I" if fmt == BGRA8 else "<H"
    data = b"".join(struct.pack(kind, p) for p in pixels)
    return b"THTX" + struct.pack("<4HI", 0, fmt, width, height, len(data)) + data


def encode(rgba: np.ndarray) -> bytes:
    out = io.BytesIO()
    Image.fromarray(rgba, "RGBA").save(out, "PNG")
    return out.getvalue()


def test_a_broken_ancillary_chunk_is_skipped() -> None:
    rgba = np.arange(2 * 3 * 4, dtype=np.uint8).reshape(2, 3, 4)
    data = encode(rgba)
    broken = struct.pack(">I", 3) + b"iCCP" + b"abc" + b"\0\0\0\0"
    data = data[:33] + broken + data[33:]  # after the signature and IHDR
    assert (decode(data) == rgba).all()
    assert (decode(data + b"\xff" * 9) == rgba).all()  # bytes past IEND


def test_formats_widen_to_bytes_that_convert_back() -> None:
    pixels = np.arange(0, 65536, 97, dtype=np.uint32).reshape(1, -1)
    for fmt in (R5G6B5, A4R4G4B4):
        assert (to_format(to_rgba(pixels, fmt), fmt) == pixels).all()
    wide = np.array([[0x80FF2001, 0x00000000]], dtype=np.uint32)
    assert (to_format(to_rgba(wide, BGRA8), BGRA8) == wide).all()


def test_a_sprite_over_opaque_pixels_is_blended() -> None:
    below = np.array([[0xF000]], dtype=np.uint32)
    above = np.array([[0x8F00]], dtype=np.uint32)
    assert blend(below, above, 4)[0, 0] == 0xF700
    image = np.full((1, 4), 0xF000, dtype=np.uint32)
    image[0, 2:] = 0x0000
    picture = np.zeros((1, 4, 4), dtype=np.uint8)
    picture[0, :, 0] = 255
    picture[0, :, 3] = 0x88
    picture[0, 1, 3] = 0
    lay(image, A4R4G4B4, picture, [(0, 0, 2, 1), (2, 0, 2, 1)])
    assert image.tolist() == [[0xF700, 0xF000, 0x8F00, 0x8F00]]


def test_a_clear_sprite_keeps_its_pixels() -> None:
    image = np.full((1, 4), 0x1234, dtype=np.uint32)
    picture = np.zeros((1, 4, 4), dtype=np.uint8)
    picture[0, 2:] = 255
    lay(image, A4R4G4B4, picture, [(0, 0, 2, 1), (2, 0, 2, 1)])
    assert image.tolist() == [[0x1234, 0x1234, 0xFFFF, 0xFFFF]]


def test_changes_that_touch_make_one_piece() -> None:
    before = np.zeros((32, 32), dtype=np.uint32)
    after = before.copy()
    after[1, 1] = after[9, 9] = 1
    after[30, 20:23] = 1
    assert pieces(before, after) == [(1, 1, 9, 9), (20, 30, 3, 1)]


def test_quantize_rounds_and_widens() -> None:
    rgba = np.array([[[8, 9, 255, 7]]], dtype=np.uint8)
    assert quantize(rgba, A4R4G4B4).tolist() == [[[0, 17, 255, 0]]]
    assert quantize(rgba, 3)[0, 0, 3] == 255


def test_th07_pieces_hold_what_changes() -> None:
    pixels = [0xF000] * 16
    original = build([(0, 0, 2, 2), (2, 0, 2, 2)], "data/a.png", thtx(A4R4G4B4, pixels, 4, 4))
    picture = np.zeros((4, 4, 4), dtype=np.uint8)
    picture[0, 3] = (255, 255, 255, 255)
    files = {"data/a.anm": original}
    result, up = trim(True, files, Below(), {"a.png": encode(picture)}, {}, "low")
    assert result.trimmed == {"a.png"}
    assert result.tables == {"a": '[pieces]\n0 = [{path = "anm/low/a-0.0.png", x = 3, y = 0}]\n'}
    piece = np.array(Image.open(io.BytesIO(result.files["anm/low/a-0.0.png"])))
    # Blended as the port does: 15 * 15 >> 4 is 14.
    assert piece.tolist() == [[[238, 238, 238, 255]]]
    # An upper patch moves the sprites off the picture's pixel.
    moved = build([(0, 0, 2, 2), (0, 2, 2, 2)], "data/a.png")
    upper, _ = trim(True, files, up, {}, {"a.anm": moved}, "high")
    assert upper.tables == {"a": '[pieces]\n0 = [{path = "anm/high/a-0.0.png", x = 3, y = 0}]\n'}
    piece = np.array(Image.open(io.BytesIO(upper.files["anm/high/a-0.0.png"])))
    assert piece.tolist() == [[[0, 0, 0, 255]]]


def test_stacked_patches_keep_their_pieces_apart() -> None:
    # Two patches that change the same sprite: the port finds a piece in the
    # highest patch with its path, so the lower one's must not share it.
    original = build([(0, 0, 2, 2), (2, 0, 2, 2)], "data/a.png", thtx(A4R4G4B4, [0] * 16, 4, 4))
    files = {"data/a.anm": original}
    low = np.zeros((4, 4, 4), dtype=np.uint8)
    low[0, 0] = (255, 0, 0, 255)
    high = np.zeros((4, 4, 4), dtype=np.uint8)
    high[0, 3] = (0, 0, 255, 255)
    lower, up = trim(True, files, Below(), {"a.png": encode(low)}, {}, "latin")
    upper, _ = trim(True, files, up, {"a.png": encode(high)}, {}, "en")
    assert set(lower.files) == {"anm/latin/a-0.0.png"}
    assert set(upper.files) == {"anm/en/a-0.0.png"}


def test_a_picture_the_game_also_loads_stays_whole() -> None:
    original = build([(0, 0, 1, 1), (1, 0, 1, 1)], "data/a.png", thtx(BGRA8, [0, 0], 2, 1))
    files = {"data/a.anm": original, "data/a.png": b""}
    picture = np.full((1, 2, 4), 255, dtype=np.uint8)
    result, up = trim(True, files, Below(), {"data/a.png": encode(picture)}, {}, "low")
    assert result.trimmed == set() and result.tables == {}
    assert up.kept == {"data/a.png"}


def test_an_unreadable_picture_stays_whole() -> None:
    original = build([(0, 0, 1, 1)], "data/a.png", thtx(BGRA8, [0], 1, 1))
    result, up = trim(True, {"data/a.anm": original}, Below(), {"data/a.png": b"\0"}, {}, "low")
    assert result.trimmed == set() and result.tables == {}
    assert up.kept == {"data/a.png"}


def test_th06_pieces_stand_for_the_file() -> None:
    color = np.zeros((2, 2, 4), dtype=np.uint8)
    color[..., 3] = 255
    alpha = np.zeros((2, 2, 4), dtype=np.uint8)
    alpha[..., 2] = 200
    original = build([(0, 0, 2, 2)], "data/a.png", version=0, name2="data/a_a.png", fmt=5)
    files = {"a.anm": original, "a.png": encode(color), "a_a.png": encode(alpha)}
    picture = np.zeros((2, 2, 4), dtype=np.uint8)
    picture[..., 3] = 204
    picture[1, 1] = (255, 0, 0, 204)
    result, _ = trim(False, files, Below(), {"data/a.png": encode(picture)}, {}, "low")
    assert result.trimmed == {"data/a.png"}
    assert result.tables == {"a": '[pieces]\n0 = [{path = "anm/low/a-0.0.png", x = 1, y = 1}]\n'}
    assert th06_load(picture, alpha, 0, 5)[0, 0].tolist() == [0, 0, 0, 204]


def test_an_opaque_th06_picture_over_an_alpha_file_stays_whole() -> None:
    color = np.zeros((2, 2, 4), dtype=np.uint8)
    color[..., 3] = 255
    alpha = np.zeros((2, 2, 4), dtype=np.uint8)
    alpha[..., 2] = 200
    original = build([(0, 0, 2, 2)], "data/a.png", version=0, name2="data/a_a.png", fmt=5)
    files = {"a.anm": original, "a.png": encode(color), "a_a.png": encode(alpha)}
    picture = color.copy()
    picture[1, 1] = (255, 0, 0, 255)
    result, up = trim(False, files, Below(), {"data/a.png": encode(picture)}, {}, "low")
    assert result.trimmed == set()
    assert up.kept == {"data/a.png"}
