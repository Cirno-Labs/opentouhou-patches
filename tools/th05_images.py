"""Draws th05's picture patches in lang_en: fills, starfields and English text.

Every pixel here is drawn by this script; nothing comes from the game.
tools/pc98_images.py lays the pieces drawn here out as one image per
picture. On a PI picture or a CDG sprite without alpha a transparent
pixel keeps the original's; on a CDG sprite with alpha or the gaiji it
clears the pixel.

    tools/th05_images.py [PICTURE...]

writes lang_en/th05/images/PICTURE.png for the named pictures, such as
op/op1.pi, or for all.
"""
import dataclasses
import math
import pathlib
import random

from PIL import Image, ImageDraw, ImageFilter, ImageFont

import pc98_images

FOLDER = pathlib.Path(__file__).resolve().parent.parent / "lang_en/th05"
FONTS = pathlib.Path("/usr/share/fonts")
SERIF = FONTS / "liberation/LiberationSerif-Regular.ttf"
SERIF_BOLD = FONTS / "liberation/LiberationSerif-Bold.ttf"
SERIF_BOLD_ITALIC = FONTS / "liberation/LiberationSerif-BoldItalic.ttf"
SANS_BOLD = FONTS / "TTF/DejaVuSans-Bold.ttf"
LABEL = FONTS / "liberation/LiberationSans-Bold.ttf"

# Colors of the palettes the pictures are drawn with; the port maps each
# opaque pixel to the nearest color of the picture's palette anyway.
BLACK = (0, 0, 0)
DUSK = (64, 0, 112)
PURPLE = (112, 0, 112)
ORCHID = (192, 80, 192)
BLUE = (0, 0, 208)
LILAC = (144, 144, 240)
PEACH = (224, 176, 160)
CREAM = (240, 224, 192)
WHITE = (240, 240, 240)
# The music room's sepia palette.
UMBER = (48, 32, 32)
COCOA = (96, 80, 64)
KHAKI = (144, 128, 96)
SAND = (208, 192, 144)

Ops = list[tuple]


def font(path: pathlib.Path, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), size)


def nebula(pen: ImageDraw.ImageDraw, box: tuple[int, int, int, int], seed: int) -> None:
    """A diagonal band of purple dither, denser in its middle."""
    x0, y0, x1, y1 = box
    rng = random.Random(seed)
    for y in range(y0, y1):
        for x in range(x0, x1):
            distance = abs((y - y0) - 0.22 * (x1 - x)) / 40.0
            density = max(0.0, 0.55 - 0.18 * distance * distance)
            roll = rng.random()
            if roll < density * 0.35:
                pen.point((x, y), fill=PURPLE + (255,))
            elif roll < density:
                pen.point((x, y), fill=DUSK + (255,))


def star(pen: ImageDraw.ImageDraw, x: int, y: int, r: int) -> None:
    for radius, color in ((r, DUSK), (r * 3 // 4, PEACH), (r // 2, CREAM), (r // 4, WHITE)):
        pen.ellipse((x - radius, y - radius, x + radius, y + radius), fill=color + (255,))


def layered(
    pen: ImageDraw.ImageDraw, xy: tuple[int, int], text: str, face: ImageFont.FreeTypeFont,
    layers: list[tuple[int, int, tuple[int, int, int]]],
) -> None:
    """Draws text once per layer, each offset and colored; the last on top."""
    for dx, dy, color in layers:
        pen.text((xy[0] + dx, xy[1] + dy), text, font=face, fill=color + (255,))


def outlined(
    pen: ImageDraw.ImageDraw, xy: tuple[int, int], text: str, face: ImageFont.FreeTypeFont,
    color: tuple[int, int, int], outline: tuple[int, int, int], width: int = 1,
) -> None:
    x, y = xy
    for dx in range(-width, width + 1):
        for dy in range(-width, width + 1):
            if dx or dy:
                pen.text((x + dx, y + dy), text, font=face, fill=outline + (255,))
    pen.text(xy, text, font=face, fill=color + (255,))


def title_logo(image: Image.Image, top: int, seed: int) -> None:
    """The Touhou Kaikidan logo of the title and music room."""
    pen = ImageDraw.Draw(image)
    pen.fontmode = "1"
    box = (24, top, 616, top + 152)
    pen.rectangle((box[0], box[1], box[2] - 1, box[3] - 1), fill=BLACK + (255,))
    nebula(pen, box, seed)
    # The ordered purple dither that the picture fades into below the logo.
    for y in range(top + 120, box[3]):
        for x in range(box[0], box[2]):
            if (y % 4 == 0 and x % 4 == 0) or (y >= top + 142 and y % 4 == 2 and x % 4 == 2):
                pen.point((x, y), fill=DUSK + (255,))
    for x, y, r in ((205, 22, 12), (570, 22, 14), (360, 52, 10), (82, 132, 12)):
        star(pen, x, top + y, r)
    face = font(SERIF, 76)
    text = "Touhou Kaikidan"
    width = int(pen.textlength(text, font=face))
    x = (640 - width) // 2
    layered(pen, (x, top + 18), text, face, [
        (10, -16, BLUE), (-8, 22, PURPLE), (2, 2, PEACH), (1, 1, CREAM), (0, 0, WHITE),
    ])


def op1() -> Image.Image:
    image = Image.new("RGBA", (640, 400), (0, 0, 0, 0))
    title_logo(image, 20, 1)
    return image


def ms() -> Image.Image:
    """The music room's corner logo, over its sepia ordered dither."""
    image = Image.new("RGBA", (640, 400), (0, 0, 0, 0))
    pen = ImageDraw.Draw(image)
    pen.fontmode = "1"
    # Two boxes: the lower one stays clear of the star glow at the left.
    for x0, y0, x1, y1 in ((390, 314, 626, 346), (394, 346, 626, 362)):
        pen.rectangle((x0, y0, x1 - 1, y1 - 1), fill=COCOA + (255,))
        for y in range(y0, y1):
            for x in range(x0, x1):
                if (y % 4 == 0 and x % 4 == 0 and y < 352) or (y % 4 == 2 and x % 4 == 2 and y < 330):
                    pen.point((x, y), fill=UMBER + (255,))
    face = font(SERIF, 34)
    text = "Touhou Kaikidan"
    width = int(pen.textlength(text, font=face))
    layered(pen, (623 - width, 318), text, face, [(1, 1, KHAKI), (0, 0, SAND)])
    return image


# The select screen's palette (op/slb1.pi), by index.
SELECT = [
    (80, 32, 80), (0, 0, 0), (112, 0, 112), (192, 80, 192), (0, 96, 0), (32, 160, 32),
    (128, 0, 0), (240, 64, 64), (0, 0, 240), (160, 160, 240), (160, 160, 64), (240, 240, 80),
    (224, 176, 160), (240, 224, 192), (224, 160, 176), (240, 240, 240),
]


@dataclasses.dataclass
class Label:
    """English lines over boxes of the portrait's background dither; the
    first box is the PNG NAME, the others NAME_2, NAME_3..."""
    boxes: list[tuple[int, int, int, int]]
    lines: list[str]
    x: int
    align: str
    top: int
    size: int = 16
    bold: bool = False


@dataclasses.dataclass
class Portrait:
    """A select screen portrait: its two-color background dither, whose
    share of the second color is a + b*x + c*y, and its lettering."""
    colors: tuple[int, int]
    density: tuple[float, float, float]
    fill: dict[int, float]
    outline: int | None
    labels: dict[str, Label]


PORTRAITS = {
    "SL00": Portrait((5, 4), (-0.069, 0.00194, 0.00266), {15: 1.0}, None, {
        "NAME": Label([(5, 24, 124, 46)], ["Reimu Hakurei"], 9, "left", 29),
        "TITLE": Label([(5, 46, 124, 67)], ["Shrine Maiden"], 9, "left", 49),
        "SHOT": Label([(5, 90, 120, 112)], ["Homing type"], 9, "left", 95),
    }),
    "SL01": Portrait((9, 8), (0.430, -0.0025, 0.00341),
        {13: 0.6, 15: 0.3, 14: 0.05, 12: 0.05}, None, {
        "NAME": Label([(98, 18, 224, 40)], ["Marisa Kirisame"], 222, "right", 23, bold=True),
        "TITLE": Label([(118, 47, 224, 69)], ["Magician"], 222, "right", 52, bold=True),
        "SHOT": Label([(112, 94, 224, 131)], ["Forward-focus", "type"], 222, "right", 98, bold=True),
    }),
    "SL02": Portrait((11, 10), (0.948, -0.00243, -0.00327),
        {13: 0.55, 15: 0.3, 12: 0.15}, 8, {
        "NAME": Label([(136, 15, 220, 39)], ["Mima"], 177, "center", 20),
        "TITLE": Label([(136, 46, 220, 70)], ["Evil Spirit"], 177, "center", 51),
        "SHOT": Label([(108, 85, 224, 103), (110, 103, 224, 107)], ["Rapid-fire type"], 222, "right", 90),
    }),
    "SL03": Portrait((15, 14), (0.379, 0.00204, -0.00285),
        {13: 0.55, 15: 0.3, 12: 0.15}, 7, {
        "NAME": Label([(1, 27, 112, 50)], ["Yuuka Kazami"], 2, "left", 32),
        "TITLE": Label([(1, 53, 106, 76)], ["Youkai"], 49, "center", 58),
        "SHOT": Label([(1, 91, 106, 130)], ["Wide-range", "type"], 3, "left", 95),
    }),
}


def label(portrait: Portrait, name: str, spec: Label) -> dict[str, Image.Image]:
    x0 = min(box[0] for box in spec.boxes)
    y0 = min(box[1] for box in spec.boxes)
    x1 = max(box[2] for box in spec.boxes)
    y1 = max(box[3] for box in spec.boxes)
    rng = random.Random(name)
    image = Image.new("RGBA", (x1 - x0, y1 - y0))
    a, b, c = portrait.density
    for y in range(y0, y1):
        for x in range(x0, x1):
            color = portrait.colors[rng.random() < a + b * x + c * y]
            image.putpixel((x - x0, y - y0), SELECT[color] + (255,))
    face = font(LABEL, spec.size)
    mask = Image.new("1", image.size)
    pen = ImageDraw.Draw(mask)
    pen.fontmode = "1"
    for row, text in enumerate(spec.lines):
        width = pen.textlength(text, font=face)
        left = {"left": spec.x, "right": spec.x - width, "center": spec.x - width / 2}[spec.align]
        # The cap height starts 3 pixels below the pen at these sizes.
        top = spec.top + row * 17 - 3
        for dx in range(1 + spec.bold):
            pen.text((round(left) - x0 - dx, top - y0), text, font=face, fill=1)
    if portrait.outline is not None:
        ring = mask.filter(ImageFilter.MaxFilter(3))
        image.paste(SELECT[portrait.outline] + (255,), mask=ring)
    colors = list(portrait.fill)
    weights = list(portrait.fill.values())
    for y in range(image.height):
        for x in range(image.width):
            if mask.getpixel((x, y)):
                color = rng.choices(colors, weights)[0]
                image.putpixel((x, y), SELECT[color] + (255,))
    names = [name] + [f"{name}_{n}" for n in range(2, len(spec.boxes) + 1)]
    return {
        part: image.crop((bx0 - x0, by0 - y0, bx1 - x0, by1 - y0))
        for part, (bx0, by0, bx1, by1) in zip(names, spec.boxes)
    }


def portrait_labels() -> dict[str, Image.Image]:
    images = {}
    for stem, portrait in PORTRAITS.items():
        for name, spec in portrait.labels.items():
            images |= label(portrait, f"{stem}_{name}", spec)
    return images


# The palette of main/eye.rgb (the logo at game start), by index.
EYE = [
    (0, 0, 0), (0, 0, 0), (119, 0, 119), (204, 85, 204), (0, 102, 0), (34, 170, 34),
    (136, 0, 0), (255, 68, 68), (0, 0, 221), (153, 153, 255), (170, 170, 68), (255, 255, 85),
    (238, 187, 170), (255, 238, 204), (238, 170, 187), (255, 255, 255),
]


def scribbles(pen: ImageDraw.ImageDraw, size: tuple[int, int], count: int, seed: str) -> None:
    """Thin jagged strokes in blue, lilac and purple, like ink scratches."""
    rng = random.Random(seed)
    for _ in range(count):
        x, y = rng.uniform(0, size[0]), rng.uniform(0, size[1])
        color = EYE[rng.choices((8, 9, 2), (0.7, 0.2, 0.1))[0]]
        dx, dy = rng.choice(((1, 0), (1, 0), (0, 1), (1, 1), (1, -1)))
        for _ in range(rng.randint(4, 30)):
            x2 = x + dx * rng.uniform(1, 4) + rng.uniform(-1, 1)
            y2 = y + dy * rng.uniform(1, 4) + rng.uniform(-1, 1)
            pen.line((x, y, x2, y2), fill=color + (255,))
            x, y = x2, y2


def ringed(image: Image.Image, mask: Image.Image, rings: list[tuple[int, int, int]], fill: tuple[int, int, int], core: tuple[int, int, int] | None = None) -> None:
    """Paints text from its mask: outer rings first, then the fill, then a
    core one pixel inside the strokes."""
    for width, color in reversed(list(enumerate(rings, 1))):
        image.paste(color + (255,), mask=mask.filter(ImageFilter.MaxFilter(2 * width + 1)))
    image.paste(fill + (255,), mask=mask)
    if core is not None:
        image.paste(core + (255,), mask=mask.filter(ImageFilter.MinFilter(3)))


def eye() -> Image.Image:
    """The Touhou Kaikidan logo over the game's start: its kanji band, rows 36-87."""
    image = Image.new("RGBA", (288, 52), EYE[1] + (255,))
    pen = ImageDraw.Draw(image)
    scribbles(pen, image.size, 130, "EYE")
    mask = Image.new("L", image.size)
    ink = ImageDraw.Draw(mask)
    ink.fontmode = "1"
    # A small "Touhou" and a large "Kaikidan" on one baseline, as the
    # original sets its first two characters smaller than the rest.
    small, large = font(SERIF_BOLD, 25), font(SERIF_BOLD, 40)
    left = (image.width - ink.textlength("Touhou", font=small) - 5 - ink.textlength("Kaikidan", font=large)) / 2
    baseline = 41
    ink.text((left, baseline), "Touhou", font=small, fill=255, anchor="ls")
    left += ink.textlength("Touhou", font=small) + 5
    ink.text((left, baseline), "Kaikidan", font=large, fill=255, anchor="ls")
    ringed(image, mask, [EYE[9], EYE[8]], EYE[13], EYE[15])
    return image


# The staff roll's palette (op/edbk0.pi), by index; SELECT's but for color 0.
STAFF = [(96, 160, 96)] + SELECT[1:]


def staff_card(size: tuple[int, int], runs: list[tuple[str, int, int, int]], seed: str) -> Image.Image:
    """A staff roll card: black, its text white with a cream edge, a peach
    and yellow ring and an outer ring of red and blue dots. Each run is
    (text, font size, x, baseline); x -1 follows the previous run."""
    image = Image.new("RGBA", size, STAFF[1] + (255,))
    mask = Image.new("L", size)
    ink = ImageDraw.Draw(mask)
    ink.fontmode = "1"
    x = 0
    for text, points, left, baseline in runs:
        face = font(SERIF_BOLD, points)
        x = x if left < 0 else left
        ink.text((x, baseline), text, font=face, fill=255, anchor="ls")
        x += ink.textlength(text, font=face)
    near = mask.filter(ImageFilter.MaxFilter(3))
    far = mask.filter(ImageFilter.MaxFilter(5))
    core = mask.filter(ImageFilter.MinFilter(3))
    rng = random.Random(seed)
    for y in range(size[1]):
        for x in range(size[0]):
            if core.getpixel((x, y)):
                color = 15
            elif mask.getpixel((x, y)):
                color = 13
            elif near.getpixel((x, y)):
                color = 11 if rng.random() < 0.25 else 12
            elif far.getpixel((x, y)):
                color = 7 if (x + y) % 2 else 8
            else:
                continue
            image.putpixel((x, y), STAFF[color] + (255,))
    return image


def staff_cards() -> dict[str, Image.Image]:
    return {
        "STF00": staff_card((256, 48), [("Touhou", 28, 2, 38), (" Kaikidan", 38, -1, 38)], "STF00"),
        "STF04": staff_card((320, 48), [("ZUN", 44, 10, 37), (" (Junya Ota)", 32, -1, 37)], "STF04"),
        "STF07": staff_card((320, 64), [
            ("Tokyo Denki University", 28, 6, 28), ("Amusement Makers", 28, 76, 58),
        ], "STF07"),
        "STF08": staff_card((352, 80), [
            ("P.M.D provided by", 36, 6, 32), ("M.Kajihara (KAJA)", 35, 26, 70),
        ], "STF08"),
    }


# A thin pixel font for the gaiji: capitals and ascenders 10 rows tall,
# lowercase 7, descenders 2 more, all standing on the same baseline.
LETTERS = {
    "B": ["####.", "#...#", "#...#", "#...#", "####.", "#...#", "#...#", "#...#", "#...#", "####."],
    "D": ["####.", "#...#", "#...#", "#...#", "#...#", "#...#", "#...#", "#...#", "#...#", "####."],
    "G": [".###.", "#...#", "#....", "#....", "#....", "#.###", "#...#", "#...#", "#...#", ".###."],
    "P": ["####.", "#...#", "#...#", "#...#", "####.", "#....", "#....", "#....", "#....", "#...."],
    "Q": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"],
    "R": ["####.", "#...#", "#...#", "#...#", "####.", "#.#..", "#..#.", "#..#.", "#...#", "#...#"],
    "S": [".###.", "#...#", "#....", "#....", ".###.", "....#", "....#", "....#", "#...#", ".###."],
    "T": ["#####"] + ["..#.."] * 9,
    "a": [".##.", "...#", ".###", "#..#", "#..#", "#..#", ".###"],
    "b": ["#..."] * 3 + ["###."] + ["#..#"] * 5 + ["###."],
    "e": [".##.", "#..#", "#..#", "####", "#...", "#...", ".###"],
    "i": ["#", ".", ".", "#", "#", "#", "#", "#", "#", "#"],
    "l": ["#."] * 9 + [".#"],
    "m": ["##.#.", "#.#.#", "#.#.#", "#.#.#", "#.#.#", "#.#.#", "#.#.#"],
    "o": [".##.", "#..#", "#..#", "#..#", "#..#", "#..#", ".##."],
    "r": ["#.##", "##..", "#...", "#...", "#...", "#...", "#..."],
    "s": [".###", "#...", "#...", ".##.", "...#", "...#", "###."],
    "t": ["...", ".#.", ".#.", "###", ".#.", ".#.", ".#.", ".#.", ".#.", "..#"],
    "u": ["#..#"] * 6 + [".###"],
    "w": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "#.#.#", ".#.#."],
    "y": ["#..#"] * 6 + [".###", "...#", ".##."],
}
DESCENDERS = {"y": 2}


def pixel_word(text: str, width: int) -> Image.Image:
    """A word centered on gaiji cells: white where set, clear elsewhere."""
    image = Image.new("RGBA", (width, 16), (0, 0, 0, 0))
    advance = sum(len(LETTERS[c][0]) for c in text) + len(text) - 1
    x = (width - advance) // 2
    baseline = 12
    for c in text:
        rows = LETTERS[c]
        top = baseline + 1 + DESCENDERS.get(c, 0) - len(rows)
        for dy, row in enumerate(rows):
            for dx, bit in enumerate(row):
                if bit == "#":
                    image.putpixel((x + dx, top + dy), (255, 255, 255, 255))
        x += len(rows[0]) + 1
    return image


# The Japanese gaiji of ZUN.COM: first cell, English. The HUD shows
# Reimu's labels in kanji (for bomb, player and power); they become the others' labels.
GAIJI = {
    0x70: "Pt", 0x71: "Dr", 0x72: "Gr",
    0xDA: "Bomb", 0xDC: "Player", 0xDE: "Power",
    0xE6: "Pt", 0xE7: "Dr", 0xE8: "Gr",
    0xED: "Total",
    0xF0: "Pause", 0xF2: "Resume", 0xF4: "Quit",
    0xFB: "Total", 0xFD: "Sum",
}


def gaiji() -> dict[str, Image.Image]:
    return {
        f"GAIJI_{cell:02X}": pixel_word(text, 16 if len(text) <= 3 else 32)
        for cell, text in GAIJI.items()
    }


# The ending pictures hold four 320x200 frames each. Three frames carry
# handwritten lines; each patch is a box of our own background, drawn by
# palette index, with our own handwriting over it. The ExED pictures hold
# the same frames in sepia, where indices 14 and 15 read as 12 and 13.
ENDING = STAFF
EXENDING = [
    (128, 80, 16), (64, 16, 0), (112, 64, 0), (160, 112, 0),
    (96, 64, 0), (192, 128, 16), (96, 64, 0), (176, 96, 0),
    (96, 16, 0), (208, 128, 0), (144, 80, 0), (192, 144, 16),
    (192, 96, 48), (224, 176, 80), (0, 0, 0), (240, 240, 240),
]
SEPIA = {14: 12, 15: 13}
HAND = FONTS / "TTF/Comic.TTF"
NOTE = FONTS / "TTF/DejaVuSans.ttf"


def handwriting(pen: ImageDraw.ImageDraw, x: int, top: int, text: str, size: int, ink: int, thick: int) -> None:
    """Writes TEXT in thin unsmoothed strokes, ending in a hand-drawn note."""
    pen.fontmode = "1"
    hand = font(HAND, size)
    note = font(NOTE, size)
    width = int(pen.textlength(text, font=hand))
    for dx in range(thick):
        for dy in range(thick):
            pen.text((x + dx, top + dy), text, font=hand, fill=ink)
            pen.text((x + width + size // 3 + dx, top + dy), "\u266a", font=note, fill=ink)


def training_note(seed: str) -> Image.Image:
    """ED02's top right: a red line over a pale yellow dither, x 322-451, rows 21-47."""
    rng = random.Random(seed)
    box = Image.new("L", (130, 27), 15)
    pen = ImageDraw.Draw(box)
    for y in range(0, box.height, 2):
        top = 21 + y
        # Every fourth pixel, shifting by two each row; runs of every second
        # pixel grow common further down, as the yellow deepens.
        dense = 0.0 if top < 33 else 0.3 if top < 41 else 0.75
        x = 0
        while x < box.width:
            run = rng.randrange(4, 16)
            step = 2 if rng.random() < dense else 4
            for px in range(x, min(x + run, box.width)):
                if (px + 322 + (top // 2 % 2) * 2 + 1) % step == 0:
                    box.putpixel((px, y), 11)
            x += run
    handwriting(pen, 3, 3, "I hate training", 15, 7, 1)
    return box


def torii_ground(box: tuple[int, int, int, int], seed: str) -> Image.Image:
    """Dark grass with the torii's legs, in frame coordinates."""
    rng = random.Random(seed)
    x0, y0, x1, y1 = box
    image = Image.new("L", (x1 - x0, y1 - y0), 4)
    for y in range(y0, y1):
        # Light speckles thin out below the torii's crossbar.
        share = max(0.0, 0.14 - 0.007 * (y - 148))
        for x in range(x0, x1):
            if rng.random() < share:
                image.putpixel((x - x0, y - y0), 5)
        # The left leg leans left: a lit edge, red, a dark rim.
        left = round(126 - (y - 157) * 0.36)
        for i, index in enumerate([7, 6, 6, 6, 6, 1]):
            image.putpixel((left + i - x0, y - y0), index)
        # The right leg leans right; its shadow widens downwards.
        right = round(192 + (y - 154) * 0.27)
        reds = max(0, min(5, round(5 - (y - 154) / 7)))
        for i in range(6):
            image.putpixel((right + i - x0, y - y0), 6 if i < reds else 1)
    return image


def moon_sky(box: tuple[int, int, int, int], seed: str) -> Image.Image:
    """The lower rim of the crescent moon over purple noise, in frame coordinates."""
    rng = random.Random(seed)
    x0, y0, x1, y1 = box
    image = Image.new("L", (x1 - x0, y1 - y0), 1)
    for y in range(y0, y1):
        purple = min(0.9, 0.6 + 0.005 * (y - 112))
        for x in range(x0, x1):
            inside = (x - 95.5) ** 2 + (y - 57.6) ** 2
            if inside < 89.5 ** 2:
                index = 15
            elif inside < 90.6 ** 2:
                index = rng.choice([15, 12, 7, 2])
            else:
                index = 2 if rng.random() < purple else 1
            image.putpixel((x - x0, y - y0), index)
    return image


def ending_patches() -> dict[str, Image.Image]:
    """The handwritten lines of ED02-04, and of EXED03-04 in sepia."""
    patches = {}
    note = training_note("ED02")
    ground = torii_ground((40, 152, 300, 194), "ED02B")
    pen = ImageDraw.Draw(ground)
    handwriting(pen, 10, 8, "Waaah, I'll do my best~", 19, 15, 1)
    patches["ED02"] = note
    patches["ED02_2"] = ground
    ground = torii_ground((40, 146, 300, 184), "ED03")
    pen = ImageDraw.Draw(ground)
    handwriting(pen, 24, 5, "I said no already~", 24, 7, 1)
    patches["ED03"] = ground
    sky = moon_sky((96, 114, 314, 170), "ED04")
    pen = ImageDraw.Draw(sky)
    handwriting(pen, 4, 14, "What's with you~", 22, 9, 1)
    patches["ED04"] = sky
    images = {}
    for name, indices in patches.items():
        for prefix, palette, remap in [("", ENDING, {}), ("EX", EXENDING, SEPIA)]:
            if prefix and name.startswith("ED02"):
                continue  # the all-cast roll shows no EXED02
            image = indices.point(lambda i: remap.get(i, i)).convert("P")
            image.putpalette([c for rgb in palette for c in rgb])
            images[prefix + name] = image.convert("RGB")
    return images


# The ending backgrounds EDBK0-2 sign their bottom right corner with the
# kanji logo, x 365-614, rows 284-351. Each patch is a box of our own
# background there, drawn by palette index, with the English logo over it.
# EDBK0 is black with a blue ring passing down at x 583; EDBK1 and EDBK2
# are a dither of two colors above a dark text box (rows 314-385, x 24-615)
# that is hatched on every fourth diagonal.
BACKDROP = [
    (0, 0, 0), (0, 0, 0), (112, 0, 112), (192, 80, 192), (0, 96, 0), (32, 160, 32),
    (128, 0, 0), (240, 64, 64), (0, 0, 240), (160, 160, 240), (160, 160, 64),
    (240, 240, 80), (224, 176, 160), (240, 224, 192), (224, 160, 176), (240, 240, 240),
]
BACKDROP_BOX = (362, 280, 618, 352)
# Per picture: (key color 0, its share; ink, background) above the box,
# then the hatch's ink and how often it is set; None for EDBK0's ring.
BACKDROPS = {
    "EDBK0": (None, None),
    "EDBK1": ((5, 0, 0.71), (5, 0, 0.89)),
    "EDBK2": ((2, 1, 0.88), (2, 1, 0.52)),
}


def backdrop(name: str) -> Image.Image:
    """The English corner logo of one ending background."""
    rng = random.Random(name)
    x0, y0, x1, y1 = BACKDROP_BOX
    image = Image.new("L", (x1 - x0, y1 - y0), 1)
    dither, hatch = BACKDROPS[name]
    for y in range(y0, y1):
        for x in range(x0, x1):
            if dither is None:
                peak = 0.75 if y < 300 else 0.75 - 0.012 * (y - 300)
                share = peak * math.exp(-(((x - 583) / 14) ** 2))
                index = 8 if rng.random() < share else 1
            elif y >= 314 and x <= 615:
                ink, other, share = hatch
                index = 1 if (x + y) % 4 != 1 else ink if rng.random() < share else other
            else:
                ink, other, share = dither
                index = ink if rng.random() < share else other
            image.putpixel((x - x0, y - y0), index)
    pen = ImageDraw.Draw(image)
    pen.fontmode = "1"
    face = font(SERIF_BOLD, 31)
    text = "Touhou Kaikidan"
    width = int(pen.textlength(text, font=face))
    left = 614 - width - x0
    pen.text((left + 1, 301 - y0), text, font=face, fill=15)
    pen.text((left, 300 - y0), text, font=face, fill=8)
    palette = list(BACKDROP)
    palette[0] = (96, 160, 96) if name == "EDBK0" else (48, 160, 144)
    paletted = image.convert("P")
    paletted.putpalette([c for rgb in palette for c in rgb])
    return paletted.convert("RGB")


def backdrops() -> dict[str, Image.Image]:
    return {name: backdrop(name) for name in BACKDROPS}


# The pieces, in the groups that are drawn together.
PICTURES = {
    "OP1": lambda: {"OP1": op1()},
    "MS": lambda: {"MS": ms()},
    "SL": portrait_labels,
    "EYE": lambda: {"EYE": eye()},
    "STF": staff_cards,
    "GAIJI": gaiji,
    "ED": ending_patches,
    "EDBK": backdrops,
}


# The pictures that get an image, by their path in the game's data, with
# the pieces drawn here that go on each.
FILES = {
    "op/op1.pi": pc98_images.DataFile(640, 400, False, [("OP1", 0, 0)]),
    "op/ms.pi": pc98_images.DataFile(640, 400, False, [("MS", 0, 0)]),
    "main/eye.cdg": pc98_images.DataFile(288, 130, False, [("EYE", 0, 36)]),
    "op/sl00.cdg": pc98_images.DataFile(224, 160, False, [
        ("SL00_NAME", 5, 24),
        ("SL00_TITLE", 5, 46),
        ("SL00_SHOT", 5, 90),
    ]),
    "op/sl01.cdg": pc98_images.DataFile(224, 160, False, [
        ("SL01_NAME", 98, 18),
        ("SL01_TITLE", 118, 47),
        ("SL01_SHOT", 112, 94),
    ]),
    "op/sl02.cdg": pc98_images.DataFile(224, 160, False, [
        ("SL02_NAME", 136, 15),
        ("SL02_TITLE", 136, 46),
        ("SL02_SHOT", 108, 85),
        ("SL02_SHOT_2", 110, 103),
    ]),
    "op/sl03.cdg": pc98_images.DataFile(224, 160, False, [
        ("SL03_NAME", 1, 27),
        ("SL03_TITLE", 1, 53),
        ("SL03_SHOT", 1, 91),
    ]),
    "op/stf00.cdg": pc98_images.DataFile(256, 48, True, [("STF00", 0, 0)]),
    "op/stf04.cdg": pc98_images.DataFile(320, 48, True, [("STF04", 0, 0)]),
    "op/stf07.cdg": pc98_images.DataFile(320, 64, True, [("STF07", 0, 0)]),
    "op/stf08.cdg": pc98_images.DataFile(352, 80, True, [("STF08", 0, 0)]),
    "ZUN.COM": pc98_images.DataFile(4096, 16, True, [
        ("GAIJI_70", 1792, 0),
        ("GAIJI_71", 1808, 0),
        ("GAIJI_72", 1824, 0),
        ("GAIJI_DA", 3488, 0),
        ("GAIJI_DC", 3520, 0),
        ("GAIJI_DE", 3552, 0),
        ("GAIJI_E6", 3680, 0),
        ("GAIJI_E7", 3696, 0),
        ("GAIJI_E8", 3712, 0),
        ("GAIJI_ED", 3792, 0),
        ("GAIJI_F0", 3840, 0),
        ("GAIJI_F2", 3872, 0),
        ("GAIJI_F4", 3904, 0),
        ("GAIJI_FB", 4016, 0),
        ("GAIJI_FD", 4048, 0),
    ]),
    "op/ed02.pi": pc98_images.DataFile(640, 400, False, [
        ("ED02", 322, 21),
        ("ED02_2", 40, 352),
    ]),
    "op/ed03.pi": pc98_images.DataFile(640, 400, False, [("ED03", 40, 346)]),
    "op/ed04.pi": pc98_images.DataFile(640, 400, False, [("ED04", 416, 314)]),
    "op/edbk0.pi": pc98_images.DataFile(640, 400, False, [("EDBK0", 362, 280)]),
    "op/edbk1.pi": pc98_images.DataFile(640, 400, False, [("EDBK1", 362, 280)]),
    "op/edbk2.pi": pc98_images.DataFile(640, 400, False, [("EDBK2", 362, 280)]),
    "op/exed03.pi": pc98_images.DataFile(640, 400, False, [("EXED03", 40, 346)]),
    "op/exed04.pi": pc98_images.DataFile(640, 400, False, [("EXED04", 416, 314)]),
}


def pieces() -> dict[str, Image.Image]:
    return {name: image for group in PICTURES.values() for name, image in group().items()}


def main() -> None:
    pc98_images.main(FOLDER, FILES, pieces)


if __name__ == "__main__":
    main()
