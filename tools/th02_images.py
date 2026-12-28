"""Draws th02's picture patches in lang_en: plain fills and English text.

Every pixel here is drawn by this script; nothing comes from the game.
tools/pc98_images.py lays the pieces drawn here out as one image per
picture. The port maps every opaque pixel to the nearest color of the
picture's palette. On a PI picture a transparent pixel keeps the
original's; on a BFT font or gaiji sheet it clears it.

    tools/th02_images.py [PICTURE...]

writes lang_en/th02/images/PICTURE.png for the named pictures, such as
op2.pi, or for all.
"""

import math
import pathlib
import random
from collections.abc import Callable

from PIL import Image, ImageDraw, ImageFont

import pc98_images

FOLDER = pathlib.Path(__file__).resolve().parent.parent / "lang_en/th02"
FONTS = pathlib.Path("/usr/share/fonts")
SERIF_BOLD = FONTS / "liberation/LiberationSerif-Bold.ttf"
SERIF_BOLD_ITALIC = FONTS / "liberation/LiberationSerif-BoldItalic.ttf"
SANS_BOLD = FONTS / "liberation/LiberationSans-Bold.ttf"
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


def stipple(image: Image.Image, box: tuple[int, int, int, int], color: RGB, density: float, seed: str) -> None:
    pick = random.Random(seed)
    for y in range(box[1], box[3]):
        for x in range(box[0], box[2]):
            if pick.random() < density:
                image.putpixel((x, y), color + (255,))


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


# The title, OP2.PI: the logo sits on a dark plaque of our own, over the
# top of the starry circle behind Reimu.
LOGO_BOX = (100, 30, 540, 124)
LOGO_FACE = (SERIF_BOLD, 46)


def logo_plaque(image: Image.Image, box: tuple[int, int, int, int]) -> None:
    pen = pen_of(image)
    pen.rounded_rectangle((box[0], box[1], box[2] - 1, box[3] - 1), 12, fill=BLACK + (255,), outline=PURPLE + (255,), width=2)


def logo_mask(size: tuple[int, int], center: tuple[int, int], scale: float) -> Image.Image:
    face = font(LOGO_FACE[0], round(LOGO_FACE[1] * scale))
    return text_mask(size, center, TITLE, face, "mm")


@picture("OP2")
def title_screen() -> Image.Image:
    image = blank(640, 400)
    logo_plaque(image, LOGO_BOX)
    center = ((LOGO_BOX[0] + LOGO_BOX[2]) // 2, (LOGO_BOX[1] + LOGO_BOX[3]) // 2)
    mask = logo_mask(image.size, center, 1.0)
    paint(image, outline(mask, 1), BLACK, (3, 3))
    paint(image, mask, BROWN, (3, 3))
    paint(image, outline(mask, 1), BLACK)
    paint(image, mask, YELLOW)
    return image


# The title's flash, OPA.PI to OPC.PI, 640x171 strips over the top of the
# title: a large ghost of the logo shrinks onto its final place.
FLASH = {"OPA": ((12, 10, 628, 168), 1.5), "OPB": ((44, 8, 596, 142), 1.3), "OPC": ((72, 22, 572, 128), 1.12)}


def flash(box: tuple[int, int, int, int], scale: float) -> Image.Image:
    image = blank(640, 171)
    logo_plaque(image, box)
    center = (320, 77)
    ghost = logo_mask(image.size, center, scale)
    dotted = Image.new("1", image.size, 0)
    for y in range(image.height):
        for x in range(y % 2, image.width, 2):
            dotted.putpixel((x, y), 1)
    if scale < 1.2:
        paint(image, ghost, YELLOW)
    paint(image, Image.composite(ghost, Image.new("1", image.size, 0), dotted), YELLOW)
    final = logo_mask(image.size, center, 1.0)
    edge = outline(final, 1)
    edge.paste(0, (0, 0), final)
    paint(image, edge, WHITE)
    return image


for _name, (_box, _scale) in FLASH.items():
    PICTURES[_name] = lambda box=_box, scale=_scale: flash(box, scale)


# The high score header, OP_H.BFT: two 64x32 sprites side by side, in the
# colors of OP_H.RGB: green with a black edge on purple.
@picture("OP_H")
def score_header() -> Image.Image:
    image = blank(128, 32)
    pen = pen_of(image)
    pen.rectangle((0, 0, 127, 31), fill=(102, 34, 119, 255))
    face = font(SERIF_BOLD, 15)
    mask = text_mask(image.size, (64, 16), "Touhou\nFuumaroku", face, "mm")
    paint(image, outline(mask, 1), BLACK)
    paint(image, mask, (34, 153, 34))
    shade = Image.new("1", image.size, 0)
    shade.paste(mask.crop((0, 17, 128, 32)), (0, 17))
    paint(image, shade, (17, 102, 17))
    return image


# The eye catch, EYE.PI (256x80): only the Japanese logo above ZUN's own
# English subtitle is redrawn, in its mauve with a grey shadow.
@picture("EYE")
def eye_catch() -> Image.Image:
    image = blank(256, 50)
    pen = pen_of(image)
    pen.rectangle((0, 0, 255, 49), fill=BLACK + (255,))
    face = font(SERIF_BOLD_ITALIC, 30)
    mask = text_mask(image.size, (128, 27), TITLE, face, "mm")
    paint(image, mask, (64, 64, 64), (2, 2))
    paint(image, mask, (176, 80, 176))
    return image


# The staff roll's title, ENDFT.BFT: frames of five 16x32 sprites. Frames
# 0 and 1 (a line, a wave) and 11 (ZUN) carry no Japanese; frames 2 to 10,
# sprites 10 to 54, scribble into the title and settle.
TITLE_FRAMES = range(2, 11)


def staff_title(frame: int) -> Image.Image:
    image = blank(80, 32)
    face = font(SERIF_BOLD, 13)
    mask = text_mask(image.size, (40, 16), "Touhou\nFuumaroku", face, "mm")
    pick = random.Random(f"endft{frame}")
    pen = pen_of(image)
    if frame <= 5:
        # Scrawls that tidy up frame by frame.
        strokes = {2: 14, 3: 9, 4: 5, 5: 2}[frame]
        for _ in range(strokes):
            points = [(pick.randrange(80), pick.randrange(6, 26)) for _ in range(3)]
            pen.line(points, fill=WHITE + (255,))
        copies = {2: 0, 3: 3, 4: 2, 5: 1}[frame]
        for _ in range(copies):
            paint(image, mask, WHITE, (pick.randrange(-3, 4), pick.randrange(-2, 3)))
    if frame >= 3:
        paint(image, mask, WHITE)
    if frame == 7:
        for _ in range(3):
            y = pick.randrange(4, 28)
            strip = image.crop((0, y, 80, y + 2))
            image.paste(CLEAR, (0, y, 80, y + 2))
            image.paste(strip, (pick.choice((-2, 2)), y))
    if frame == 8:
        for angle in range(0, 360, 12):
            x = 40 + round(16 * math.cos(math.radians(angle)))
            y = 18 + round(12 * math.sin(math.radians(angle)))
            pen.point((x, y), fill=WHITE + (255,))
    if frame == 9:
        for _ in range(7):
            pen.point((pick.randrange(80), pick.randrange(32)), fill=WHITE + (255,))
    return image


@picture("ENDFT")
def staff_titles() -> Image.Image:
    image = blank(len(TITLE_FRAMES) * 80, 32)
    for index, frame in enumerate(TITLE_FRAMES):
        image.alpha_composite(staff_title(frame), (index * 80, 0))
    return image


# The defense bomb's kuji, BOMB1.BFT: each of the nine syllables twice,
# white then red, on 24x24 sprites.
KUJI = ["RIN", "PYO", "TOH", "SHA", "KAI", "JIN", "RE\nTSU", "ZAI", "ZEN"]


@picture("BOMB1")
def kuji() -> Image.Image:
    image = blank(len(KUJI) * 48, 24)
    for index, syllable in enumerate(KUJI):
        face = font(SANS_BOLD, 9 if "\n" in syllable else 10)
        for copy, color in enumerate((WHITE, RED)):
            left = index * 48 + copy * 24
            mask = text_mask(image.size, (left + 12, 12), syllable, face, "mm")
            paint(image, mask, color)
    return image


# The HUD gaiji, MIKOFT.BFT, glyph N at x = N*16: the labels the HUD shows
# (power, lives, bombs, the high score's prefix) and unused copies of them.
# Each is its own patch, since a gaiji sheet clears under a whole PNG.
GAIJI_LABELS = {"POWER": ("Power", 2), "PLAYER": ("Player", 2), "BOMB": ("Bomb", 2), "HI": ("Hi", 1)}


def gaiji_label(text: str, cells: int) -> Image.Image:
    image = blank(cells * 16, 16)
    size = 14
    face = font(HAND_BOLD, size)
    while pen_of(image).textlength(text, font=face) > cells * 16 and size > 8:
        size -= 1
        face = font(HAND_BOLD, size)
    paint(image, text_mask(image.size, (cells * 8, 9), text, face, "mm"), WHITE)
    return image


for _key, (_text, _cells) in GAIJI_LABELS.items():
    PICTURES[f"GAIJI_{_key}"] = lambda text=_text, cells=_cells: gaiji_label(text, cells)


# The ending panels, ED02.PI to ED05.PI: each patch covers one caption on
# a fill of our own in the panel's colors.
def caption(size: tuple[int, int], fill: RGB, text: str, face: ImageFont.FreeTypeFont, ink: RGB) -> Image.Image:
    image = blank(*size)
    pen_of(image).rectangle((0, 0, size[0] - 1, size[1] - 1), fill=fill + (255,))
    paint(image, text_mask(size, (size[0] // 2, size[1] // 2), text, face, "mm"), ink)
    return image


@picture("ED02")
def ending_this() -> Image.Image:
    return caption((24, 15), LAVENDER, "This", font(SANS_BOLD, 9), BLACK)


@picture("ED03")
def ending_empty() -> Image.Image:
    """The pink scrawl on the wooden post: the wall, post and purple
    curtain behind it are redrawn as flat shapes."""
    image = blank(200, 62)  # at 118, 202
    pen = pen_of(image)
    pen.rectangle((0, 0, 199, 61), fill=(160, 0, 0, 255))
    stipple(image, (0, 0, 200, 62), BLACK, 0.06, "ed03")
    pen.rectangle((27, 0, 43, 61), fill=BLACK + (255,))
    pen.polygon([(44, 0), (89, 0), (137, 61), (44, 61)], fill=(112, 16, 112, 255))
    pen.polygon([(89, 0), (112, 0), (149, 61), (137, 61)], fill=BLACK + (255,))
    face = font(HAND_BOLD, 20)
    mask = text_mask(image.size, (100, 31), "Nobody's\nhome~!", face, "mm")
    paint(image, mask, (240, 80, 240))
    return image


@picture("ED03_2")
def ending_boo() -> Image.Image:
    """The spooky sound in the red panel, with its ghost redrawn."""
    image = blank(120, 104)  # at 324, 200
    pen = pen_of(image)
    pen.rectangle((0, 0, 119, 103), fill=(240, 48, 48, 255))
    stipple(image, (0, 0, 120, 104), (160, 0, 0), 0.3, "ed03b")
    face = font(SANS_BOLD, 44)
    for letter, at in (("B", (6, 2)), ("O", (70, 12)), ("O", (72, 56))):
        mask = text_mask(image.size, at, letter, face)
        paint(image, mask, BLACK)
        stipple_mask = Image.new("1", image.size, 0)
        dots = random.Random(letter + str(at))
        for y in range(image.height):
            for x in range(image.width):
                if mask.getpixel((x, y)) and dots.random() < 0.15:
                    stipple_mask.putpixel((x, y), 1)
        paint(image, stipple_mask, (160, 0, 0))
    pen.ellipse((32, 40, 66, 76), fill=WHITE + (255,))
    pen.polygon([(32, 58), (66, 58), (60, 104), (26, 104)], fill=WHITE + (255,))
    pen.ellipse((40, 52, 45, 58), fill=(240, 48, 48, 255))
    pen.ellipse((51, 52, 56, 58), fill=(240, 48, 48, 255))
    pen.ellipse((46, 64, 50, 72), fill=(160, 0, 0, 255))
    return image


@picture("ED04")
def ending_swish() -> Image.Image:
    """The swoosh as Genjii takes off, over sky, cloud and the rod."""
    image = blank(164, 98)  # at 78, 222
    pen = pen_of(image)
    pen.rectangle((0, 0, 163, 97), fill=LAVENDER + (255,))
    pen.ellipse((-40, 40, 90, 110), fill=WHITE + (255,))
    pen.ellipse((60, 70, 150, 120), fill=WHITE + (255,))
    layer = blank(164, 98)
    mask = text_mask(layer.size, (82, 46), "Swish!", font(SANS_BOLD, 40), "mm")
    paint(layer, mask, (48, 80, 64))
    image.alpha_composite(layer.rotate(12, Image.Resampling.NEAREST))
    pen.line([(117, 97), (164, 66)], fill=BLACK + (255,), width=4)
    return image


@picture("ED04_2")
def ending_sneak() -> Image.Image:
    return caption((36, 17), LAVENDER, "sneak", font(SANS_BOLD, 9), BLACK)


# ED05's top right panel: a sleepy yawn rising over an ordered dither of
# lavender on peach, which gets denser down the panel.
YAWN_AT = (320, 24)


@picture("ED05")
def ending_yawn() -> Image.Image:
    image = blank(66, 38)
    levels = lambda y: 3 if y < 40 else 4 if y < 52 else 5
    dither(image, YAWN_AT, ((240, 208, 176), LAVENDER), levels, (3, 2))
    # Keep clear of Reimu's hair in the bottom right corner.
    image.paste(CLEAR, (56, 20, 66, 38))
    layer = blank(66, 38)
    paint(layer, text_mask(layer.size, (30, 19), "Yawn~", font(HAND_BOLD, 13), "mm"), BLACK)
    image.alpha_composite(layer.rotate(14, Image.Resampling.NEAREST))
    # The snow sparkle the patch cuts at its bottom edge, redrawn.
    pen = pen_of(image)
    pen.ellipse((30, 33, 40, 43), fill=(208, 224, 240, 255))
    pen.ellipse((32, 35, 38, 41), fill=WHITE + (255,))
    return image


# ED05's bottom left panel: the caption pointing at the cat, over green
# and pale blue dither.
THIS_AT = (70, 313)


@picture("ED05_2")
def ending_this_cat() -> Image.Image:
    image = blank(26, 14)
    dither(image, THIS_AT, ((0, 240, 32), (208, 224, 240)), lambda y: 7 if y < 315 else 6, (1, 2))
    paint(image, text_mask(image.size, (13, 7), "This", font(SANS_BOLD, 9), "mm"), BLACK)
    return image


# ED08's sketch: the name written beside Reimu, in the sketch's purple over
# paper with a sprinkle of pale dots.
SKETCH_PURPLE = (112, 16, 112)


@picture("ED08")
def ending_sketch_name() -> Image.Image:
    image = blank(80, 78)
    image.paste(WHITE + (255,), (0, 0, 80, 78))
    stipple(image, (0, 0, 80, 78), (224, 208, 224), 0.09, "ed08")
    layer = blank(80, 78)
    paint(layer, text_mask(layer.size, (40, 39), "Reimu", font(HAND_BOLD, 22), "mm"), SKETCH_PURPLE)
    image.alpha_composite(layer.rotate(28, Image.Resampling.NEAREST))
    return image


# The pictures that get an image, by their path in the game's data, with
# the pieces drawn here that go on each.
FILES = {
    "op2.pi": pc98_images.DataFile(640, 400, False, [("OP2", 0, 0)]),
    "opa.pi": pc98_images.DataFile(640, 171, False, [("OPA", 0, 0)]),
    "opb.pi": pc98_images.DataFile(640, 171, False, [("OPB", 0, 0)]),
    "opc.pi": pc98_images.DataFile(640, 171, False, [("OPC", 0, 0)]),
    "op_h.bft": pc98_images.DataFile(128, 32, True, [("OP_H", 0, 0)]),
    "eye.pi": pc98_images.DataFile(256, 80, False, [("EYE", 0, 0)]),
    "endft.bft": pc98_images.DataFile(960, 32, True, [("ENDFT", 160, 0)]),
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
    "ed02.pi": pc98_images.DataFile(640, 400, False, [("ED02", 524, 88)]),
    "ed03.pi": pc98_images.DataFile(640, 400, False, [
        ("ED03", 118, 202),
        ("ED03_2", 324, 200),
    ]),
    "ed04.pi": pc98_images.DataFile(640, 400, False, [
        ("ED04", 78, 222),
        ("ED04_2", 532, 104),
    ]),
    "ed05.pi": pc98_images.DataFile(640, 400, False, [
        ("ED05", 320, 24),
        ("ED05_2", 70, 313),
    ]),
    "ed08.pi": pc98_images.DataFile(640, 400, False, [("ED08", 12, 16)]),
}


def main() -> None:
    pc98_images.main(FOLDER, FILES, lambda: {name: draw() for name, draw in PICTURES.items()})


if __name__ == "__main__":
    main()
