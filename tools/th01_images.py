"""Draws the picture patches of en_th01: our own backgrounds and English.

Every pixel here is drawn by this script; nothing comes from the game.
The port pastes each PNG at the position its `image` edit names and maps
every opaque pixel to the nearest color of the picture's palette; a
transparent pixel keeps the original's. An ending sheet holds four
320x200 frames, at (0, 0), (320, 0), (0, 200) and (320, 200).

    tools/th01_images.py [NAME...]

writes en_th01/th01/images/NAME.png for the named patches, or for all.
"""

import pathlib
import random
import sys
from collections.abc import Callable

from PIL import Image, ImageDraw, ImageFont

OUT = pathlib.Path(__file__).resolve().parent.parent / "en_th01/th01/images"
FONTS = pathlib.Path("/usr/share/fonts")
SERIF = FONTS / "liberation/LiberationSerif-Regular.ttf"
HAND = FONTS / "TTF/Comic.TTF"
HAND_BOLD = FONTS / "TTF/Comicbd.TTF"

RGB = tuple[int, int, int]
Point = tuple[float, float]
CLEAR = (0, 0, 0, 0)

TITLE = "Touhou Reiiden"

BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
RED = (238, 34, 17)
DARK_RED = (119, 0, 0)


def font(path: pathlib.Path, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), size)


def blank(width: int, height: int, fill: RGB | None = None) -> Image.Image:
    return Image.new("RGBA", (width, height), CLEAR if fill is None else fill + (255,))


def pen_of(image: Image.Image) -> ImageDraw.ImageDraw:
    pen = ImageDraw.Draw(image)
    pen.fontmode = "1"
    return pen


def text_mask(
    size: tuple[int, int],
    at: tuple[int, int],
    text: str,
    face: ImageFont.FreeTypeFont,
    anchor: str = "la",
    spacing: int = 1,
) -> Image.Image:
    mask = Image.new("1", size, 0)
    pen = ImageDraw.Draw(mask)
    pen.fontmode = "1"
    pen.multiline_text(at, text, font=face, fill=1, anchor=anchor, align="center", spacing=spacing)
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


def rotated(mask: Image.Image, degrees: float) -> Image.Image:
    return mask.rotate(degrees, Image.Resampling.NEAREST)


def spline(points: list[Point], steps: int = 12) -> list[Point]:
    """A Catmull-Rom curve through points."""
    ends = [points[0]] + points + [points[-1]]
    curve: list[Point] = []
    for i in range(1, len(ends) - 2):
        p0, p1, p2, p3 = ends[i - 1], ends[i], ends[i + 1], ends[i + 2]
        for s in range(steps):
            t = s / steps
            at = []
            for k in (0, 1):
                a = 2 * p1[k]
                b = (p2[k] - p0[k]) * t
                c = (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t * t
                d = (3 * p1[k] - p0[k] - 3 * p2[k] + p3[k]) * t * t * t
                at.append(0.5 * (a + b + c + d))
            curve.append((at[0], at[1]))
    curve.append(points[-1])
    return curve


# A patch: the picture it goes on, where, and how it is drawn.
Draw = Callable[[], Image.Image]
PATCHES: dict[str, tuple[str, int, int, Draw]] = {}


def patch(name: str, picture: str, x: int, y: int) -> Callable[[Draw], Draw]:
    def register(draw: Draw) -> Draw:
        PATCHES[name] = (picture, x, y, draw)
        return draw
    return register


# The title, REIIDEN2.GRP and REIIDEN3.GRP: the white Mincho logo over
# black, crossed by the red swirl. The patch redraws the swirl's strands
# inside its box, measured along the original's path, then the title in a
# thin serif over them, as the logo sits over the swirl.
LOGO_AT = (112, 94)
LOGO_SIZE = (408, 78)
SWIRL_STRANDS = [
    [(211, 174), (205, 158), (208, 142), (216, 123), (228, 107), (243, 94), (256, 86)],
    [(212, 140), (240, 141), (272, 137), (306, 131), (330, 123), (348, 118), (366, 117),
     (384, 118), (402, 122), (414, 128), (424, 142), (428, 174)],
]


def logo() -> Image.Image:
    image = blank(*LOGO_SIZE, BLACK)
    pen = pen_of(image)
    for strand in SWIRL_STRANDS:
        curve = [(x - LOGO_AT[0], y - LOGO_AT[1]) for x, y in spline(strand)]
        pen.line(curve, fill=DARK_RED + (255,), width=4)
        pen.line(curve, fill=RED + (255,), width=2)
    mask = text_mask(LOGO_SIZE, (LOGO_SIZE[0] // 2, 42), TITLE, font(SERIF, 58), "mm")
    paint(image, mask, WHITE)
    return image


patch("REIIDEN2", "REIIDEN2.GRP", *LOGO_AT)(logo)
patch("REIIDEN3", "REIIDEN3.GRP", *LOGO_AT)(logo)


# The endings. Each ED or END sheet holds four 320x200 frames; a frame's
# Japanese is a sound effect or a line of dialogue lettered by hand into
# the art. The patches cover it with our own background and letter the
# English in the same colour and weight.
FRAME = [(0, 0), (320, 0), (0, 200), (320, 200)]

# ED2A
SPRAY = (255, 51, 34)
PURE_RED = (255, 0, 0)
BLUE = (0, 0, 255)


def sparkle(image: Image.Image, at: tuple[int, int], color: RGB) -> None:
    """A four-pointed star, three pixels each way."""
    x, y = at
    pen = pen_of(image)
    pen.line([(x - 3, y), (x + 3, y)], fill=color + (255,))
    pen.line([(x, y - 3), (x, y + 3)], fill=color + (255,))
    pen.rectangle([x - 1, y - 1, x + 1, y + 1], fill=color + (255,))


def sprayed(image: Image.Image, mask: Image.Image, color: RGB, seed: str) -> None:
    """Letters airbrushed in dots: a dense core and a sparse halo."""
    halo = outline(mask, 3)
    pick = random.Random(seed)
    for y in range(image.height):
        for x in range(image.width):
            if mask.getpixel((x, y)):
                chance = 0.8
            elif halo.getpixel((x, y)):
                chance = 0.18
            else:
                continue
            if pick.random() < chance:
                image.putpixel((x, y), color + (255,))


@patch("ED2A_BOOM", "ED2A.GRP", 20, 200)
def ed2a_boom() -> Image.Image:
    """Frame 3: the crash, sprayed in red over space above the planet."""
    image = blank(202, 82, BLACK)
    pen = pen_of(image)
    # The probe's antennas, which the box covers.
    pen.line([(105, 60), (125, 88)], fill=WHITE + (255,))
    pen.line([(114, 56), (127, 83)], fill=WHITE + (255,))
    mask = text_mask(image.size, (100, 40), "BOOM!", font(HAND_BOLD, 58), "mm")
    mask = rotated(mask, 8)
    # The streak of the impact, which runs on down into the clouds.
    ImageDraw.Draw(mask).line([(178, 30), (192, 60), (198, 82)], fill=1, width=5)
    sprayed(image, mask, SPRAY, "ED2A_BOOM")
    return image


@patch("ED2A_BOOM_2", "ED2A.GRP", 55, 282)
def ed2a_boom_2() -> Image.Image:
    """Frame 3: the foot of the first sprayed stroke, over space."""
    return blank(35, 40, BLACK)


@patch("ED2A_KIDDING", "ED2A.GRP", 320, 200)
def ed2a_kidding() -> Image.Image:
    """Frame 4: Reimu's line, in fat red letters above her bow."""
    image = blank(320, 42, BLACK)
    mask = text_mask(image.size, (160, 19), "Just kidding!", font(HAND_BOLD, 36), "mm")
    paint(image, mask, PURE_RED)
    return image


@patch("ED2A_KIDDING_2", "ED2A.GRP", 320, 242)
def ed2a_kidding_2() -> Image.Image:
    """Frame 4: space left of the bow's tip."""
    return blank(130, 14, BLACK)


@patch("ED2A_KIDDING_3", "ED2A.GRP", 320, 256)
def ed2a_kidding_3() -> Image.Image:
    """Frame 4: space left of the bow, with its twinkle."""
    image = blank(122, 34, BLACK)
    sparkle(image, (77, 4), WHITE)
    return image


@patch("ED2A_KIDDING_4", "ED2A.GRP", 526, 242)
def ed2a_kidding_4() -> Image.Image:
    """Frame 4: space right of the bow."""
    return blank(114, 25, BLACK)


@patch("ED2A_KIDDING_5", "ED2A.GRP", 578, 262)
def ed2a_kidding_5() -> Image.Image:
    """Frame 4: space thickening into the cloud edge."""
    image = blank(34, 30, BLACK)
    pick = random.Random("ED2A_KIDDING_5")
    for y in range(image.height):
        density = 0.03 if y < 14 else 0.05 + 0.35 * (y - 14) / 16
        for x in range(image.width):
            if pick.random() < density:
                image.putpixel((x, y), WHITE + (255,))
    return image


# ED3B
ORANGE = (255, 153, 17)
LAVENDER = (204, 204, 255)

# The order in which ZUN's ordered dithers light the pixels of a 4x4
# cell, counted from the sheet's origin: level n lights the first n.
DITHER_ORDER = [(3, 0), (1, 2), (3, 2), (1, 0), (2, 1), (0, 3), (2, 3), (0, 1)]


def dithered(
    at: tuple[int, int],
    size: tuple[int, int],
    level: Callable[[int, int], int],
    ground: RGB,
    dots: RGB,
) -> Image.Image:
    """A box at sheet position at, dotted at level(x, y) of each 4x4 cell."""
    image = blank(*size, ground)
    for y in range(size[1]):
        for x in range(size[0]):
            sx, sy = at[0] + x, at[1] + y
            cell = level(sx - sx % 4 + 2, sy - sy % 4 + 2)
            if (sx % 4, sy % 4) in DITHER_ORDER[:cell]:
                image.putpixel((x, y), dots + (255,))
    return image


def note(image: Image.Image, at: tuple[int, int], height: int, color: RGB, width: int = 2) -> None:
    """An eighth note whose head's left edge sits at at, head at the bottom."""
    pen = pen_of(image)
    x, y = at
    pen.ellipse([x, y - 6, x + 8, y], fill=color + (255,))
    pen.line([(x + 7, y - 3), (x + 7, y - height)], fill=color + (255,), width=width)
    pen.line([(x + 7, y - height), (x + 13, y - height + 8)], fill=color + (255,), width=width)


def ed3b_sky(x: int, y: int) -> int:
    """Frame 4's backdrop: dots that thicken downwards along slanted
    lines, crossed by a bare stripe running down to the right."""
    x, y = x - 320, y - 200
    bounds = [(26.5, -0.024), (50.0, -0.052), (75.0, -0.074), (102.0, -0.096), (107.5, -0.05)]
    level = sum(y >= a + b * x for a, b in bounds)
    across = abs((x - 46) * 0.530 - (y - 28) * 0.848)
    return min(level, int(max(0.0, across - 1)))


GRASS = (119, 187, 119)
STRAW = (221, 221, 170)


def plaid(size: tuple[int, int], ground: RGB, threads: RGB, seed: str) -> Image.Image:
    """A woven check: threads of random width cross both ways, and a
    pixel shows the light thread where exactly one of them passes."""
    pick = random.Random(seed)

    def bands(length: int) -> list[bool]:
        out: list[bool] = []
        while len(out) < length:
            out += [pick.random() < 0.2] * pick.choice((1, 1, 1, 2, 3, 5))
        return out[:length]

    rows, columns = bands(size[1]), bands(size[0])
    image = blank(*size, ground)
    for y in range(size[1]):
        for x in range(size[0]):
            if rows[y] != columns[x]:
                image.putpixel((x, y), threads + (255,))
    return image


@patch("ED3B_THUD", "ED3B.GRP", 170, 125)
def ed3b_thud() -> Image.Image:
    """Frame 1: the stomp, a small scrawl beside the foot."""
    image = plaid((58, 22), GRASS, STRAW, "ED3B_THUD")
    mask = text_mask(image.size, (29, 11), "THUD~", font(HAND_BOLD, 15), "mm")
    paint(image, mask, BLACK)
    return image


@patch("ED3B_SMASHING", "ED3B.GRP", 376, 84)
def ed3b_smashing() -> Image.Image:
    """Frame 2: the note on the wreck, in the sky between two hills; the
    lavender stops a pixel short of each hill's outline."""
    image = blank(76, 40)
    sky = [
        (0, 0), (75, 0), (75, 22), (67, 22), (62, 25), (56, 28), (50, 32), (44, 36),
        (39, 39), (34, 39), (29, 39), (20, 33), (13, 30), (0, 26),
    ]
    pen_of(image).polygon(sky, fill=LAVENDER + (255,))
    mask = text_mask(image.size, (36, 2), "after smashing\nup the place", font(HAND, 10), "ma", 0)
    paint(image, mask, BLACK)
    return image


@patch("ED3B_FUN", "ED3B.GRP", 498, 50)
def ed3b_fun() -> Image.Image:
    """Frame 2: the note on the stick figure, in the open sky."""
    image = blank(70, 28, LAVENDER)
    mask = text_mask(image.size, (36, 14), "looks fun", font(HAND, 15), "mm")
    paint(image, mask, BLACK)
    return image


@patch("ED3B_WHAT", "ED3B.GRP", 356, 224)
def ed3b_what() -> Image.Image:
    """Frame 4: Reimu's outburst, scrawled in thin black pen."""
    image = dithered((356, 224), (272, 44), ed3b_sky, ORANGE, WHITE)
    mask = text_mask(image.size, (120, 22), "What's all this~", font(HAND, 34), "mm")
    paint(image, mask, BLACK)
    note(image, (250, 40), 26, BLACK)
    return image


@patch("ED3B_WHAT_2", "ED3B.GRP", 604, 268)
def ed3b_what_2() -> Image.Image:
    """Frame 4: the backdrop under the note's tail."""
    return dithered((604, 268), (20, 20), ed3b_sky, ORANGE, WHITE)


# ED4A
def starry(size: tuple[int, int], seed: str) -> Image.Image:
    """Black space with a scatter of one-pixel stars, now and then a red
    or blue one, and here and there a four-pointed twinkle."""
    image = blank(*size, BLACK)
    pick = random.Random(seed)
    for _ in range(size[0] * size[1] // 3000 + 1):
        x, y = pick.randrange(3, size[0] - 3), pick.randrange(3, size[1] - 3)
        color = pick.choice((WHITE, WHITE, WHITE, WHITE, RED, BLUE))
        if pick.random() < 0.25:
            sparkle(image, (x, y), color)
        else:
            image.putpixel((x, y), color + (255,))
    return image


@patch("ED4A_KIDDING", "ED4A.GRP", 336, 200)
def ed4a_kidding() -> Image.Image:
    """Frame 4: Reimu insists, in fat red letters above her bow."""
    image = starry((304, 44), "ED4A_KIDDING")
    mask = text_mask(image.size, (152, 21), "I said I'm kidding~!", font(HAND_BOLD, 30), "mm")
    paint(image, mask, PURE_RED)
    return image


@patch("ED4A_KIDDING_2", "ED4A.GRP", 336, 244)
def ed4a_kidding_2() -> Image.Image:
    """Frame 4: space left of the bow."""
    return starry((110, 22), "ED4A_KIDDING_2")


@patch("ED4A_KIDDING_3", "ED4A.GRP", 480, 244)
def ed4a_kidding_3() -> Image.Image:
    """Frame 4: space over the bow's right half."""
    return starry((48, 10), "ED4A_KIDDING_3")


@patch("ED4A_KIDDING_4", "ED4A.GRP", 528, 244)
def ed4a_kidding_4() -> Image.Image:
    """Frame 4: space right of the bow."""
    return starry((112, 32), "ED4A_KIDDING_4")


@patch("ED4A_KIDDING_5", "ED4A.GRP", 596, 276)
def ed4a_kidding_5() -> Image.Image:
    """Frame 4: space right of Reimu's hair."""
    return starry((44, 68), "ED4A_KIDDING_5")


# ED5A: frames 2 and 3 are the same picture; the note sits at the same
# place in each.
MINT = (136, 255, 136)


def ed5a_wall(x: int, y: int) -> int:
    """The backdrop by Reimu's hand, in frame coordinates: a bare stripe
    running down to the left, dots thinning towards it from the left and
    a thicker field to its right that fades again at the frame's edge."""
    centre = 334 - y / 2
    if x < centre:
        gap = centre - x
        return 0 if gap < 3 else 1 if gap < 11 else 2 if gap < 21 else 3
    gap = x - centre
    if gap < 7:
        return 0
    if gap < 11:
        return 3
    if y >= 128 and x >= 316:
        return 1
    if y >= 128 and x >= 312:
        return 4
    return 4 if y < 108 else 5 if y < 120 else 6 if y < 128 else 5


def ed5a_note(frame: int) -> Image.Image:
    fx, fy = FRAME[frame]
    image = dithered((fx + 264, fy + 100), (56, 36), lambda x, y: ed5a_wall(x - fx, y - fy), MINT, WHITE)
    mask = text_mask(image.size, (29, 1), "it's tiny,\nreally", font(HAND, 12), "ma", -2)
    paint(image, mask, BLACK)
    pen = pen_of(image)
    pen.line([(33, 25), (33, 34)], fill=BLACK + (255,))
    pen.line([(30, 31), (33, 34), (36, 31)], fill=BLACK + (255,))
    return image


patch("ED5A_TINY", "ED5A.GRP", 320 + 264, 0 + 100)(lambda: ed5a_note(1))
patch("ED5A_TINY_2", "ED5A.GRP", 0 + 264, 200 + 100)(lambda: ed5a_note(2))


# ED5C
YELLOW = (255, 238, 0)
PERIWINKLE = (136, 136, 255)
ORCHID = (187, 85, 187)
PLUM = (153, 34, 153)
CREAM = (221, 221, 170)

# The orb of frame 1, ring by ring from its centre: outer radius and the
# two colours checkered across the ring.
ORB_CENTRE = (51, 35)
ORB_RINGS = [
    (3.6, WHITE, WHITE),
    (5.5, WHITE, CREAM),
    (7.5, CREAM, LAVENDER),
    (9.5, LAVENDER, PERIWINKLE),
    (19.5, PERIWINKLE, PERIWINKLE),
    (22.5, ORCHID, ORCHID),
    (25.5, ORCHID, PLUM),
    (27.5, PLUM, BLACK),
]


def orb(image: Image.Image, at: tuple[int, int]) -> None:
    """Draws the part of frame 1's orb that falls in an image at at."""
    for y in range(image.height):
        for x in range(image.width):
            sx, sy = at[0] + x, at[1] + y
            r = ((sx - ORB_CENTRE[0]) ** 2 + (sy - ORB_CENTRE[1]) ** 2) ** 0.5
            for outer, even, odd in ORB_RINGS:
                if r < outer:
                    image.putpixel((x, y), (even if (sx + sy) % 2 == 0 else odd) + (255,))
                    break


@patch("ED5C_TRUTH", "ED5C.GRP", 6, 0)
def ed5c_truth() -> Image.Image:
    """Frame 1: the vision's caption, in thin white over the orb's top."""
    image = blank(114, 26, BLACK)
    orb(image, (6, 0))
    mask = text_mask(image.size, (57, 1), "The Cosmic Truth", font(HAND, 13), "ma")
    paint(image, mask, WHITE)
    return image


# Where the white checker of the bubble's rim starts, rows 14 to 20 of
# frames 2 and 3, beside the caption's tilde.
ED5C_RIM = [123, 124, 123, 124, 125, 124, 125]


def ed5c_doomed(part: int) -> Image.Image:
    """Frames 2 and 3: the vision's caption, in thin yellow above the
    cracked planet, then strips of space beside the planet's top and
    against the bubble's rim."""
    if part == 0:
        image = blank(114, 16, BLACK)
        mask = text_mask(image.size, (57, -3), "Earth is doomed~", font(HAND, 13), "ma")
        paint(image, mask, YELLOW)
        return image
    if part == 4:
        image = blank(8, len(ED5C_RIM))
        for y, start in enumerate(ED5C_RIM):
            pen_of(image).line([(0, y), (start - 119, y)], fill=BLACK + (255,))
        return image
    return blank(*[(24, 8), (44, 5), (26, 1)][part - 1], BLACK)


ED5C_DOOMED_PARTS = [(6, 0), (6, 16), (76, 16), (30, 16), (118, 14)]
for frame, suffix in ((1, ""), (2, "_2")):
    fx, fy = FRAME[frame]
    for part, (x, y) in enumerate(ED5C_DOOMED_PARTS):
        name = f"ED5C_DOOMED{suffix}" + ("" if part == 0 else f"_{chr(ord('A') + part)}")
        patch(name, "ED5C.GRP", fx + x, fy + y)(lambda p=part: ed5c_doomed(p))


@patch("ED5C_WISHES", "ED5C.GRP", 228, 284)
def ed5c_wishes() -> Image.Image:
    """Frame 3: the fairy's retort, black pen on the white glow beside
    her; the white stops a pixel short of Reimu's hair."""
    image = blank(92, 46)
    glow = [
        (28, 1), (23, 4), (19, 6), (15, 8), (13, 10), (11, 12), (9, 14), (7, 16), (6, 18),
        (5, 20), (4, 22), (3, 24), (1, 26), (2, 28), (4, 30), (8, 32), (9, 34), (11, 36),
        (13, 38), (16, 40), (19, 42), (22, 44), (22, 45), (91, 45), (91, 1),
    ]
    pen_of(image).polygon(glow, fill=WHITE + (255,))
    face = font(HAND, 11)
    for text, x, y in (("...who said", 24, 2), ("I'd grant any", 10, 15), ("wishes!!", 18, 29)):
        paint(image, text_mask(image.size, (x, y), text, face, "la"), BLACK)
    return image


def main() -> None:
    names = sys.argv[1:] or list(PATCHES)
    OUT.mkdir(parents=True, exist_ok=True)
    for name in names:
        picture, x, y, draw = PATCHES[name]
        image = draw()
        image.save(OUT / f"{name}.png")
        print(f"[{picture}] image images/{name}.png {x} {y}  {image.size}")


if __name__ == "__main__":
    main()
