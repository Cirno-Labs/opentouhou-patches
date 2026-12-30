"""Draws th02's picture patches in lang_en: plain fills and English text.

The title's pictures start from a plate, detext/th02/images/PATH.png:
the pixels where the picture, with its Japanese painted out, differs
from the original. The port lays lang_en over detext, which it needs,
so images/PATH.png holds only the English. Every other pixel is drawn by this script.
tools/pc98_images.py lays the pieces drawn here out as one image per
picture. The port maps every opaque pixel to the nearest color of the
picture's palette. On a PI picture a transparent pixel keeps the
original's; on a BFT font or gaiji sheet it clears it.

    tools/th02_images.py [PICTURE...]

writes lang_en/th02/images/PICTURE.png for the named pictures, such as
op2.pi, or for all.
"""

import itertools
import math
import pathlib
import random
from collections.abc import Callable

import pc98_images
from PIL import Image, ImageDraw, ImageFont

FOLDER = pathlib.Path(__file__).resolve().parent.parent / "lang_en/th02"
DETEXT = pathlib.Path(__file__).resolve().parent.parent / "detext/th02"
FONTS = pathlib.Path("/usr/share/fonts")
SERIF_BOLD = FONTS / "liberation/LiberationSerif-Bold.ttf"
SERIF_BOLD_ITALIC = FONTS / "liberation/LiberationSerif-BoldItalic.ttf"
SANS_BOLD = FONTS / "liberation/LiberationSans-Bold.ttf"
SERIF = FONTS / "liberation/LiberationSerif-Regular.ttf"
SANS_BOLD_ITALIC = FONTS / "liberation/LiberationSans-BoldItalic.ttf"
HAND = FONTS / "TTF/Comic.TTF"
HAND_BOLD = FONTS / "TTF/Comicbd.TTF"

RGB = tuple[int, int, int]
CLEAR = (0, 0, 0, 0)

TITLE = "Touhou Fuumaroku"

BLACK = (0, 0, 0)
WHITE = (240, 240, 240)
YELLOW = (240, 240, 0)
BROWN = (128, 32, 0)
PURPLE = (160, 32, 160)
LAVENDER = (176, 176, 240)
RED = (240, 0, 0)


def font(path: pathlib.Path, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), size)


def blank(width: int, height: int) -> Image.Image:
    return Image.new("RGBA", (width, height), CLEAR)


def pen_of(image: Image.Image) -> ImageDraw.ImageDraw:
    pen = ImageDraw.Draw(image)
    pen.fontmode = "1"
    return pen


def text_mask(size: tuple[int, int], at: tuple[int, int], text: str, face: ImageFont.FreeTypeFont, anchor: str = "la") -> Image.Image:
    mask = Image.new("1", size, 0)
    pen = ImageDraw.Draw(mask)
    pen.fontmode = "1"
    pen.multiline_text(at, text, font=face, fill=1, anchor=anchor, align="center", spacing=1)
    return mask


def paint(image: Image.Image, mask: Image.Image, color: RGB, offset: tuple[int, int] = (0, 0)) -> None:
    image.paste(color + (255,), offset, mask)


def outline(mask: Image.Image, width: int) -> Image.Image:
    """The mask grown by width pixels in every direction."""
    grown = Image.new("1", mask.size, 0)
    for dx in range(-width, width + 1):
        for dy in range(-width, width + 1):
            grown.paste(1, (dx, dy), mask)
    return grown


BAYER = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]


def dither(
    image: Image.Image,
    origin: tuple[int, int],
    colors: tuple[RGB, RGB],
    level: Callable[[int], int],
    phase: tuple[int, int],
) -> None:
    """Fills the image with an ordered dither of colors[1] over colors[0],
    level(y) sixteenths dense; origin and phase place it on the picture."""
    for y in range(image.height):
        py = origin[1] + y
        for x in range(image.width):
            px = origin[0] + x
            dot = BAYER[(py + phase[1]) % 4][(px + phase[0]) % 4] < level(py)
            image.putpixel((x, y), colors[dot] + (255,))


PICTURES: dict[str, Callable[[], Image.Image]] = {}


def picture(name: str) -> Callable[[Callable[[], Image.Image]], Callable[[], Image.Image]]:
    def register(draw: Callable[[], Image.Image]) -> Callable[[], Image.Image]:
        PICTURES[name] = draw
        return draw

    return register


# The title's flash, OPA.PI to OPC.PI: 640x171 strips, each the plate with
# two copies of the logo on it. The logo at its final size takes the odd
# pixels of a checkerboard, and a copy stretched over the strip takes the
# even ones; each casts a black shadow on its own pixels. The strips
# shrink the stretched copy onto the final one.
TITLE_FACE = FONTS / "adobe-source-han-serif/SourceHanSerif-SemiBold.ttc"
# The original logo's box, (left, top, width, height), and the logo's
# width here.
LOGO_BOX = (114, 40, 400, 74)
LOGO_WIDTH = 424
# Per strip, the box the original stretches its logo's box to, and the
# offset of each copy's shadow.
FLASH = {
    "OPA": (20, 18, 595, 145),
    "OPB": (52, 15, 535, 122),
    "OPC": (78, 29, 489, 93),
}
FLASH_SHADOW = (8, 12)
LOGO_SHADOW = (4, 6)


def plate(path: str) -> Image.Image:
    """The picture's plate in detext: the pixels where it differs from the
    original, with the Japanese painted out."""
    return Image.open(DETEXT / "images" / f"{path}.png").convert("RGBA")


def logo_mask() -> tuple[Image.Image, tuple[int, int]]:
    """The logo's fill at its final size, and where its top left goes."""
    face = font(TITLE_FACE, 400)
    left, top, right, bottom = face.getbbox(TITLE)
    big = Image.new("L", (right - left, bottom - top), 0)
    ImageDraw.Draw(big).text((-left, -top), TITLE, font=face, fill=255)
    height = round(big.height * LOGO_WIDTH / big.width)
    small = big.resize((LOGO_WIDTH, height), Image.Resampling.LANCZOS)
    mask = small.point(lambda value: 255 if value >= 128 else 0).convert("1")
    x = LOGO_BOX[0] + (LOGO_BOX[2] - LOGO_WIDTH) // 2
    y = LOGO_BOX[1] + (LOGO_BOX[3] - height) // 2
    return mask, (x, y)


def stretched(mask: Image.Image, at: tuple[int, int], box: tuple[int, int, int, int]) -> tuple[Image.Image, tuple[int, int]]:
    """The logo stretched the way the original stretches its own logo's
    box onto box, by repeating pixels."""
    scale_x = box[2] / LOGO_BOX[2]
    scale_y = box[3] / LOGO_BOX[3]
    x = box[0] + round((at[0] - LOGO_BOX[0]) * scale_x)
    y = box[1] + round((at[1] - LOGO_BOX[1]) * scale_y)
    size = (round(mask.width * scale_x), round(mask.height * scale_y))
    return mask.resize(size, Image.Resampling.NEAREST), (x, y)


def checkered(size: tuple[int, int], parity: int) -> Image.Image:
    """The pixels of size whose x + y is even (parity 0) or odd."""
    board = Image.new("1", size, 0)
    for y in range(size[1]):
        for x in range((y + parity) % 2, size[0], 2):
            board.putpixel((x, y), 1)
    return board


def placed(mask: Image.Image, at: tuple[int, int], size: tuple[int, int], parity: int) -> Image.Image:
    """mask laid on a clear image of size at at, on one parity only."""
    full = Image.new("1", size, 0)
    full.paste(mask, at)
    return Image.composite(full, Image.new("1", size, 0), checkered(size, parity))


def flash(path: str, box: tuple[int, int, int, int]) -> Image.Image:
    image = plate(path)
    logo, at = logo_mask()
    big, big_at = stretched(logo, at, box)
    layers = [(big, big_at, FLASH_SHADOW, 0), (logo, at, LOGO_SHADOW, 1)]
    for mask, (x, y), (dx, dy), parity in layers:
        paint(image, placed(mask, (x + dx, y + dy), image.size, parity), BLACK)
    for mask, spot, _, parity in layers:
        paint(image, placed(mask, spot, image.size, parity), YELLOW)
    return image


for _name, _box in FLASH.items():
    PICTURES[_name] = lambda name=_name, box=_box: flash(f"{name.lower()}.pi", box)


# The title, OP2.PI: the logo the flash settles on, in gold as ZUN drew
# it. The yellow fill has a border of dark brown and a solid black
# shadow, and white glints over about a seventh of it.
LOGO_BORDER = (128, 32, 0)
LOGO_GLINT = (240, 240, 240)
TITLE_SHADOW = (5, 5)
# The glints gather in patches: a quarter of the fill, where a coarse
# noise is highest, of which about half is white.
GLINT_PATCHES = 0.25
GLINT_DENSITY = 0.55
GLINT_GRAIN = 6


def glints(fill: Image.Image) -> Image.Image:
    pick = random.Random("op2 glints")
    coarse = Image.new("L", (fill.width // GLINT_GRAIN + 2, fill.height // GLINT_GRAIN + 2))
    coarse.putdata([pick.randrange(256) for _ in range(coarse.width * coarse.height)])
    fine_size = (coarse.width * GLINT_GRAIN, coarse.height * GLINT_GRAIN)
    noise = coarse.resize(fine_size, Image.Resampling.BILINEAR).crop((0, 0, *fill.size))
    inside = [(x, y) for y in range(fill.height) for x in range(fill.width) if fill.getpixel((x, y))]
    levels = sorted(noise.getpixel(spot) for spot in inside)
    floor = levels[int(len(levels) * (1 - GLINT_PATCHES))]
    white = Image.new("1", fill.size, 0)
    for spot in inside:
        if noise.getpixel(spot) >= floor and pick.random() < GLINT_DENSITY:
            white.putpixel(spot, 1)
    return white


@picture("OP2")
def title() -> Image.Image:
    image = plate("op2.pi")
    logo, at = logo_mask()
    fill = Image.new("1", image.size, 0)
    fill.paste(logo, at)
    body = outline(fill, 1)
    paint(image, shifted(body, TITLE_SHADOW), BLACK)
    paint(image, body, LOGO_BORDER)
    paint(image, fill, YELLOW)
    paint(image, glints(fill), LOGO_GLINT)
    return image


# The eye catch, EYE.PI (256x80): the logo is the title in romaji, drawn
# with the slanted one-pixel pen of ZUN's kanji, and its subtitle below is
# xJeePx's English set in a pixel font like ZUN's: strokes one pixel wide
# in red, with a two-step glow of darker reds around them.
EYE_LOGO = "Touhou Fuumaroku"
EYE_LOGO_BOX = (0, 0, 256, 47)
EYE_LOGO_TOP = 9
EYE_LOGO_PURPLE = (176, 80, 176)
EYE_LOGO_DARK = (128, 0, 128)
EYE_LOGO_GRAY = (64, 64, 64)
EYE_LOGO_CAP = 34
EYE_LOGO_X_HEIGHT = 14
EYE_LOGO_SLANT = 0.32
EYE_LOGO_GAP = 2
# Each letter's width and strokes, as polylines on a box EYE_LOGO_CAP high
# before the slant, y from the cap line down.
EYE_LOGO_LETTERS: dict[str, tuple[float, list[list[tuple[float, float]]]]] = {
    "T": (15, [[(-4, 3), (22, 0)], [(9, 1.5), (8, 34), (5, 31)]]),
    "F": (14, [[(-2, 2.5), (20, 0)], [(5, 1.5), (4, 34), (1, 31)], [(1, 17), (14, 15.5)]]),
    "o": (11, [[(6, 14), (1, 19), (1, 31), (4, 34), (8, 32), (10, 27), (10, 18), (8, 14.5), (6, 14)]]),
    "u": (12, [[(1, 14), (1, 30), (4, 34), (10, 28)], [(10, 14), (10, 34), (13, 32)]]),
    "h": (12, [[(2, 0), (1, 34)], [(1.5, 20), (6, 14), (10, 16), (10, 34), (13, 32)]]),
    "m": (17, [[(1, 14), (1, 34)], [(1, 19), (5, 14), (8, 16), (8, 34)], [(8, 19), (12, 14), (15, 16), (15, 34), (18, 32)]]),
    "a": (12, [[(2, 17), (6, 14), (10, 16), (10, 34), (13, 32)], [(10, 23), (3, 24), (1, 31), (4, 34), (10, 29)]]),
    "r": (10, [[(1, 14), (1, 34)], [(1, 20), (5, 14), (10, 15)]]),
    "k": (12, [[(2, 0), (1, 34)], [(11, 14), (1.5, 25)], [(4, 22), (11, 34), (13, 33)]]),
    " ": (8, []),
}
SUBTITLE = [("The Story of the Demon Sealing", (32, 52)), ("in Eastern Wonderland", (77, 65))]
SUBTITLE_BOX = (0, 47, 256, 80)
GLOW = [(48, 0, 0), (80, 0, 0)]
SUBTITLE_RED = (160, 0, 0)
# Each glyph's rows, from the cap line down; # is ink. Lowercase starts
# at the x-height, two rows down, and a descender runs two rows past the
# baseline.
PIXEL_FONT = {
    "D": ["####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "W": ["#.....#", "#.....#", "#..#..#", "#..#..#", "#..#..#", "#.#.#.#", ".#...#."],
    "a": ["", "", ".###.", "....#", ".####", "#...#", ".####"],
    "d": ["....#", "....#", ".####", "#...#", "#...#", "#...#", ".####"],
    "e": ["", "", ".###.", "#...#", "#####", "#....", ".####"],
    "f": ["..##.", ".#..#", ".#...", "####.", ".#...", ".#...", ".#..."],
    "g": ["", "", ".####", "#...#", "#...#", ".####", "....#", "#...#", ".###."],
    "h": ["#....", "#....", "#.##.", "##..#", "#...#", "#...#", "#...#"],
    "i": [".#.", "...", "##.", ".#.", ".#.", ".#.", "###"],
    "l": ["##.", ".#.", ".#.", ".#.", ".#.", ".#.", "###"],
    "m": ["", "", "###.##.", "#..#..#", "#..#..#", "#..#..#", "#..#..#"],
    "n": ["", "", "#.##.", "##..#", "#...#", "#...#", "#...#"],
    "o": ["", "", ".###.", "#...#", "#...#", "#...#", ".###."],
    "r": ["", "", "#.##.", "##..#", "#....", "#....", "#...."],
    "s": ["", "", ".####", "#....", ".###.", "....#", "####."],
    "t": ["", ".#...", "####.", ".#...", ".#...", ".#..#", "..##."],
    "y": ["", "", "#...#", "#...#", "#...#", ".####", "....#", "#...#", ".###."],
}
PIXEL_SPACE = 4


def pixel_text(size: tuple[int, int], text: str, at: tuple[int, int]) -> Image.Image:
    """text in PIXEL_FONT, its cap line's left end at at, two pixels
    between glyphs."""
    mask = Image.new("1", size, 0)
    x = at[0]
    for char in text:
        if char == " ":
            x += PIXEL_SPACE
            continue
        rows = PIXEL_FONT[char]
        for dy, row in enumerate(rows):
            for dx, ink in enumerate(row):
                if ink == "#":
                    mask.putpixel((x + dx, at[1] + dy), 1)
        x += max(len(row) for row in rows) + 2
    return mask


def glow(mask: Image.Image) -> tuple[Image.Image, Image.Image]:
    """The two steps of glow around mask's ink: the inner one where two
    sides touch ink, or one side and not exactly one corner; the outer one
    elsewhere next to ink."""
    inner = Image.new("1", mask.size, 0)
    outer = Image.new("1", mask.size, 0)
    ink = lambda x, y: 0 <= x < mask.width and 0 <= y < mask.height and mask.getpixel((x, y))
    for y in range(mask.height):
        for x in range(mask.width):
            if ink(x, y):
                continue
            sides = sum(ink(x + dx, y + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            corners = sum(ink(x + dx, y + dy) for dx, dy in ((1, 1), (-1, 1), (1, -1), (-1, -1)))
            if sides >= 2 or (sides == 1 and corners != 1):
                inner.putpixel((x, y), 1)
            elif sides or corners:
                outer.putpixel((x, y), 1)
    return outer, inner


def romaji_logo(size: tuple[int, int]) -> tuple[Image.Image, Image.Image, Image.Image]:
    """EYE_LOGO centred on the eye catch: its strokes, the dark purple beside
    their steep steps, and the gray after their flat runs."""
    width = sum(EYE_LOGO_LETTERS[char][0] + EYE_LOGO_GAP for char in EYE_LOGO) - EYE_LOGO_GAP + EYE_LOGO_CAP * EYE_LOGO_SLANT
    left = round((size[0] - width) / 2)
    strokes = Image.new("1", size, 0)
    pen = ImageDraw.Draw(strokes)
    x = 0.0
    for char in EYE_LOGO:
        letter_width, lines = EYE_LOGO_LETTERS[char]
        for line in lines:
            points = [(round(left + x + px + (EYE_LOGO_CAP - py) * EYE_LOGO_SLANT), round(EYE_LOGO_TOP + py)) for px, py in line]
            pen.line(points, fill=1, width=1)
        x += letter_width + EYE_LOGO_GAP
    dark = Image.new("1", size, 0)
    gray = Image.new("1", size, 0)
    ink = lambda x, y: 0 <= x < size[0] and strokes.getpixel((x, y))
    # A lone pixel on a row, where a stroke climbs steeply, gets dark purple
    # on both sides; a longer run gets gray after its right end.
    for y in range(size[1]):
        x = 0
        while x < size[0]:
            if not ink(x, y):
                x += 1
                continue
            end = x
            while ink(end + 1, y):
                end += 1
            if end == x:
                for side in (x - 1, x + 1):
                    if 0 <= side < size[0]:
                        dark.putpixel((side, y), 1)
            elif end + 1 < size[0]:
                gray.putpixel((end + 1, y), 1)
            x = end + 1
    dark.paste(0, (0, 0), strokes)
    gray.paste(0, (0, 0), strokes)
    gray.paste(0, (0, 0), dark)
    return strokes, dark, gray


@picture("EYE")
def eye_catch() -> Image.Image:
    image = blank(256, 80)
    for box in (EYE_LOGO_BOX, SUBTITLE_BOX):
        pen_of(image).rectangle((box[0], box[1], box[2] - 1, box[3] - 1), fill=BLACK + (255,))
    for layer, color in zip(romaji_logo(image.size), (EYE_LOGO_PURPLE, EYE_LOGO_DARK, EYE_LOGO_GRAY)):
        paint(image, layer, color)
    mask = Image.new("1", image.size, 0)
    for text, at in SUBTITLE:
        mask.paste(1, (0, 0), pixel_text(image.size, text, at))
    for layer, color in zip(glow(mask), GLOW):
        paint(image, layer, color)
    paint(image, mask, SUBTITLE_RED)
    return image


# The defense bomb's kuji, BOMB1.BFT: each of the nine syllables twice on
# 24x24 sprites, like the original's brushed kanji: white with strokes of
# one to two pixels, then a thinner red copy at three quarters the size.
KUJI = ["RIN", "PYO", "TOH", "SHA", "KAI", "JIN", "RE\nTSU", "ZAI", "ZEN"]
# Each capital's strokes as polylines on a 7x18 box; a stroke starts
# thick and thins out, as a brush does.
BRUSH_LETTERS: dict[str, list[list[tuple[float, float]]]] = {
    "A": [[(0, 17), (3.2, 0), (6.5, 17)], [(1.4, 11), (5.2, 11)]],
    "F": [[(0.7, 0), (0.7, 17)], [(0.7, 0.6), (6.3, 0.6)], [(0.7, 8.4), (5.2, 8.4)]],
    "E": [[(0.7, 0.6), (0.7, 16.6)], [(0.7, 0.6), (6.3, 0.6)], [(0.7, 8.4), (5.2, 8.4)], [(0.7, 16.6), (6.6, 16.6)]],
    "H": [[(0.7, 0), (0.7, 17)], [(6, 0), (6, 17)], [(0.7, 8.4), (6, 8.4)]],
    "I": [[(3.2, 0), (3.2, 17)]],
    "J": [[(5.5, 0), (5.5, 13), (4.6, 16.4), (2.2, 16.8), (0.4, 14)]],
    "K": [[(0.7, 0), (0.7, 17)], [(6.4, 0), (0.8, 10.5)], [(3, 7.8), (6.6, 17)]],
    "M": [[(0.4, 17), (0.7, 0), (3.3, 11), (5.9, 0), (6.2, 17)]],
    "N": [[(0.7, 17), (0.7, 0), (6, 17), (6, 0)]],
    "O": [[(3.3, 0.3), (5.6, 1.8), (6.5, 6), (6.5, 11), (5.6, 15.4), (3.3, 16.8), (1, 15.4), (0.2, 11), (0.2, 6), (1, 1.8), (3.3, 0.3)]],
    "P": [[(0.7, 0), (0.7, 17)], [(0.7, 0.6), (4.8, 0.6), (6.2, 2.6), (6.2, 6.2), (4.8, 8.6), (0.7, 8.6)]],
    "R": [[(0.7, 0), (0.7, 17)], [(0.7, 0.6), (4.8, 0.6), (6.2, 2.6), (6.2, 6.2), (4.8, 8.6), (0.7, 8.6)], [(3, 8.6), (6.6, 17)]],
    "S": [[(6.2, 2.2), (4.6, 0.4), (2, 0.4), (0.5, 2.6), (1, 6.6), (5.6, 10), (6.4, 14), (4.6, 16.6), (2, 16.6), (0.2, 14.4)]],
    "T": [[(0, 0.6), (6.6, 0.6)], [(3.3, 0.6), (3.3, 17)]],
    "U": [[(0.6, 0), (0.6, 12.6), (2, 16.6), (4.6, 16.6), (6, 12.6), (6, 0)]],
    "Y": [[(0, 0), (3.3, 8.4)], [(6.6, 0), (3.3, 8.4), (3.3, 17)]],
    "Z": [[(0.3, 0.6), (6.3, 0.6), (0.3, 16.6), (6.6, 16.6)]],
}
BRUSH_BOX = (7, 18)
# How much finer than a pixel the strokes are laid out, before they are
# thresholded down.
BRUSH_FINE = 4


def brushed(size: tuple[int, int], strokes: list[list[tuple[float, float]]], widths: tuple[float, float]) -> Image.Image:
    """A mask of size with strokes, polylines in pixels, drawn by a brush
    that thins from widths[0] to widths[1] along each stroke."""
    fine = Image.new("L", (size[0] * BRUSH_FINE, size[1] * BRUSH_FINE), 0)
    pen = ImageDraw.Draw(fine)
    for points in strokes:
        pairs = list(itertools.pairwise(points))
        lengths = [math.dist(a, b) for a, b in pairs]
        total, done = sum(lengths) or 1.0, 0.0
        for (a, b), length in zip(pairs, lengths, strict=True):
            steps = max(1, round(length * BRUSH_FINE * 2))
            for step in range(steps + 1):
                along = (done + length * step / steps) / total
                radius = (widths[0] + (widths[1] - widths[0]) * along) * BRUSH_FINE / 2
                x = (a[0] + (b[0] - a[0]) * step / steps) * BRUSH_FINE
                y = (a[1] + (b[1] - a[1]) * step / steps) * BRUSH_FINE
                pen.ellipse((x - radius, y - radius, x + radius, y + radius), fill=255)
            done += length
    small = fine.resize(size, Image.Resampling.BOX)
    return small.point(lambda value: 255 if value >= 112 else 0).convert("1")


def brush_line(text: str, center: tuple[float, float], height: float, widths: tuple[float, float]) -> Image.Image:
    """text in BRUSH_LETTERS, centered on center in a 24x24 sprite, the
    letters height pixels tall."""
    scale = height / BRUSH_BOX[1]
    advance = (BRUSH_BOX[0] + 1) * scale
    left = center[0] - (len(text) * advance - scale) / 2
    top = center[1] - height / 2
    strokes = [
        [(left + index * advance + x * scale, top + y * scale) for x, y in stroke]
        for index, char in enumerate(text)
        for stroke in BRUSH_LETTERS[char]
    ]
    return brushed((24, 24), strokes, widths)


def kuji_mask(syllable: str, size: float, widths: tuple[float, float]) -> Image.Image:
    """syllable's brushed letters, size pixels tall; a syllable of two
    lines takes the sprite's whole height, in one-pixel strokes."""
    lines = syllable.split("\n")
    height = size
    if len(lines) > 1:
        height = (size + 6) / 2 - 1
        widths = (1.0, 1.0)
    mask = Image.new("1", (24, 24), 0)
    for row, line in enumerate(lines):
        y = 12 + (row - (len(lines) - 1) / 2) * (height + 2)
        mask.paste(1, (0, 0), brush_line(line, (12, y), height, widths))
    return mask


@picture("BOMB1")
def kuji() -> Image.Image:
    image = blank(len(KUJI) * 48, 24)
    for index, syllable in enumerate(KUJI):
        paint(image, kuji_mask(syllable, 16, (1.6, 1.0)), WHITE, (index * 48, 0))
        paint(image, kuji_mask(syllable, 12, (1.0, 0.9)), RED, (index * 48 + 24, 0))
    return image


# The high score header, OP_H.BFT: two 64x32 sprites side by side. The
# title is drawn like the original's kanji: in strokes two pixels wide,
# dark green with light green on their right, over a black shadow, on
# purple. The game shows the sheet in OP_H.RGB, but the port maps a
# pixel to the nearest colour of the BFT's own gray palette, so each
# colour here is the gray of the index OP_H.RGB shows as that colour.
HEADER_TITLE = "TOUHOU FUUMAROKU"
# Index 10, purple in OP_H.RGB.
HEADER_PURPLE = (170, 170, 170)
# Index 5, light green.
HEADER_GREEN = (85, 85, 85)
# Index 6, dark green.
HEADER_DARK_GREEN = (102, 102, 102)
# Index 11, black.
HEADER_BLACK = (187, 187, 187)
HEADER_SHADOW = (3, 2)


def shifted(mask: Image.Image, by: tuple[int, int]) -> Image.Image:
    moved = Image.new("1", mask.size, 0)
    moved.paste(mask, by)
    return moved


@picture("OP_H")
def score_header() -> Image.Image:
    image = blank(128, 32)
    pen_of(image).rectangle((0, 0, 127, 31), fill=(*HEADER_PURPLE, 255))
    # Letters 5 by 14 pixels, two pixels apart, in one-pixel strokes.
    width, top, height = 5, 9, 14
    space = 4
    total = sum(space if char == " " else width + 2 for char in HEADER_TITLE) - 2
    left = (128 - HEADER_SHADOW[0] - total) // 2
    strokes = []
    for char in HEADER_TITLE:
        if char == " ":
            left += space
            continue
        for stroke in BRUSH_LETTERS[char]:
            strokes.append([(left + x * width / BRUSH_BOX[0], top + y * height / BRUSH_BOX[1]) for x, y in stroke])
        left += width + 2
    core = brushed(image.size, strokes, (0.6, 0.6))
    light = shifted(core, (1, 0))
    paint(image, shifted(light, HEADER_SHADOW), HEADER_BLACK)
    paint(image, shifted(core, HEADER_SHADOW), HEADER_BLACK)
    paint(image, light, HEADER_GREEN)
    paint(image, core, HEADER_DARK_GREEN)
    return image


# The HUD gaiji, MIKOFT.BFT, glyph N at x = N*16: the labels the HUD shows
# (power, lives, bombs, the high score's prefix) and unused copies of them.
# Each is its own patch, since a gaiji sheet clears under a whole PNG.
GAIJI_LABELS = {"POWER": ("Power", 2), "PLAYER": ("Player", 2), "BOMB": ("Bomb", 2), "HI": ("Hi", 1)}
# The labels' letters, in the thin running hand of the sheet's own
# "Score": each letter's advance, then its strokes as polylines in
# pixels, on a baseline at y = 13.
SCRIPT_LETTERS: dict[str, tuple[float, list[list[tuple[float, float]]]]] = {
    "B": (8.0, [
        [(1.8, 13), (2.2, 1.5)],
        [(0, 3), (2.5, 1.2), (5.2, 1.4), (5.8, 3.4), (4, 6.2), (2, 6.6)],
        [(3, 6.6), (5.8, 8), (6.2, 10.8), (4.6, 13), (0.8, 12.6)],
    ]),
    "H": (9.5, [[(1.5, 13), (2.5, 1)], [(7.5, 1), (6.8, 13)], [(0.3, 7.2), (8.5, 6.8)]]),
    "P": (7.2, [[(1.5, 13), (2.2, 1.5)], [(0, 3), (2.5, 1.2), (5.2, 1.4), (6.2, 3.6), (5, 6), (2, 6.8)]]),
    "a": (5.6, [[(4, 8.3), (2.3, 7.5), (0.5, 9), (0.5, 12), (1.8, 13), (4, 11.6)], [(4, 7.5), (4.2, 13)]]),
    "b": (5.4, [[(1, 13), (1.4, 0.8)], [(1, 9.5), (2.8, 7.6), (4.2, 8.8), (4.2, 11.6), (2.8, 13), (1, 12.6)]]),
    "e": (5.2, [[(0.5, 10.5), (4.2, 10), (3.8, 8), (2.3, 7.5), (0.5, 9), (0.5, 12), (2, 13), (4.3, 12.4)]]),
    "i": (2.6, [[(1, 13), (1, 7.6)], [(1.2, 5.2), (1.3, 5.4)]]),
    "l": (3.0, [[(1, 13), (1.6, 0.8)]]),
    "m": (7.4, [
        [(0.8, 13), (0.8, 7.6)],
        [(0.8, 9.2), (2.2, 7.6), (3.4, 8.6), (3.4, 13)],
        [(3.4, 9.2), (4.8, 7.6), (6, 8.6), (6, 13)],
    ]),
    "o": (5.2, [[(2.5, 7.5), (4, 8.3), (4.4, 10.8), (3.4, 13), (1.4, 13), (0.4, 10.8), (0.9, 8.4), (2.5, 7.5)]]),
    "r": (4.4, [[(0.8, 13), (0.8, 7.6)], [(0.8, 9.8), (2.2, 7.8), (3.8, 7.6)]]),
    "w": (6.8, [[(0, 7.5), (1, 13), (2.8, 9), (4.6, 13), (6, 7.5)]]),
    "y": (5.4, [[(0.4, 7.5), (2.3, 12)], [(4.4, 7.5), (2.4, 13.5), (1, 15.5)]]),
}
# How far right the hand leans, in pixels per pixel of height.
SCRIPT_SLANT = 0.2


def gaiji_label(text: str, cells: int) -> Image.Image:
    """text in SCRIPT_LETTERS, centred on cells gaiji."""
    image = blank(cells * 16, 16)
    left = (cells * 16 - sum(SCRIPT_LETTERS[char][0] for char in text)) / 2
    strokes = []
    for char in text:
        advance, letter = SCRIPT_LETTERS[char]
        strokes += [[(left + x + (13 - y) * SCRIPT_SLANT, y) for x, y in stroke] for stroke in letter]
        left += advance
    paint(image, brushed(image.size, strokes, (1.1, 0.8)), WHITE)
    return image


for _key, (_text, _cells) in GAIJI_LABELS.items():
    PICTURES[f"GAIJI_{_key}"] = lambda text=_text, cells=_cells: gaiji_label(text, cells)


# ED08's sketch: the name written beside Reimu in the sketch's purple, over
# the plate that clears the kanji.
SKETCH_PURPLE = (112, 16, 112)


@picture("ED08")
def ending_sketch_name() -> Image.Image:
    layer = blank(80, 78)
    paint(layer, text_mask(layer.size, (40, 39), "Reimu", font(HAND_BOLD, 22), "mm"), SKETCH_PURPLE)
    return layer.rotate(28, Image.Resampling.NEAREST)


# The pictures that get an image, by their path in the game's data, with
# the pieces drawn here that go on each.
FILES = {
    "op2.pi": pc98_images.DataFile(640, 400, False, [("OP2", 0, 0)]),
    "opa.pi": pc98_images.DataFile(640, 171, False, [("OPA", 0, 0)]),
    "opb.pi": pc98_images.DataFile(640, 171, False, [("OPB", 0, 0)]),
    "opc.pi": pc98_images.DataFile(640, 171, False, [("OPC", 0, 0)]),
    "op_h.bft": pc98_images.DataFile(128, 32, True, [("OP_H", 0, 0)]),
    "eye.pi": pc98_images.DataFile(256, 80, False, [("EYE", 0, 0)]),
    "bomb1.bft": pc98_images.DataFile(432, 24, True, [("BOMB1", 0, 0)]),
    "mikoft.bft": pc98_images.DataFile(4096, 16, True, [
        ("GAIJI_POWER", 3184, 0),
        ("GAIJI_PLAYER", 3216, 0),
        ("GAIJI_BOMB", 3264, 0),
        ("GAIJI_HI", 3296, 0),
        ("GAIJI_POWER", 1568, 0),
        ("GAIJI_BOMB", 1824, 0),
        ("GAIJI_PLAYER", 1856, 0),
    ]),
    "ed08.pi": pc98_images.DataFile(640, 400, False, [("ED08", 12, 16)]),
}


def main() -> None:
    pc98_images.main(FOLDER, FILES, lambda: {name: draw() for name, draw in PICTURES.items()})


if __name__ == "__main__":
    main()
