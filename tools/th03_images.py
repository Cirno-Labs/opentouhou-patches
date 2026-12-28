"""Draws th03's picture patches in lang_en: fills, dither and English text.

Every pixel here is drawn by this script; nothing comes from the game.
tools/pc98_images.py lays the pieces drawn here out as one image per
picture. On a PI picture a transparent pixel keeps the original's; on a
CDG or CD2 sheet or a BFT font it clears the pixel, so the sheet patches
are opaque boxes.

    tools/th03_images.py [PICTURE...]

writes lang_en/th03/images/PICTURE.png for the named pictures, such as
LOGO.CD2, or for all.
"""

import itertools
import math
import pathlib
import random

from PIL import Image, ImageDraw, ImageFilter, ImageFont

import pc98_images

FOLDER = pathlib.Path(__file__).resolve().parent.parent / "lang_en/th03"
FONTS = pathlib.Path("/usr/share/fonts")
SERIF_ITALIC = FONTS / "liberation/LiberationSerif-Italic.ttf"
SERIF_BOLD_ITALIC = FONTS / "liberation/LiberationSerif-BoldItalic.ttf"
LABEL = FONTS / "liberation/LiberationSans-Bold.ttf"

Color = tuple[int, int, int]
CLEAR = (0, 0, 0, 0)

# The title pictures' palette (TL01.PI and TL02.PI differ only slightly;
# the port maps each opaque pixel to the nearest color anyway).
TL_DARK = (96, 0, 96)
TL_PURPLE = (144, 0, 144)
TL_ORCHID = (208, 0, 208)
TL_LILAC = (240, 160, 240)
TL_MAROON = (128, 0, 0)
TL_RED = (192, 0, 0)
TL_ROSE = (240, 64, 64)
TL_GOLD = (240, 192, 32)
TL_GREY = (128, 128, 128)
TL_BLUSH = (240, 224, 224)

# LOGO0.RGB, the palette of the winner screens' logo: a grey ramp, two
# blues and white. Index n is grey n * 17 for n up to 12.
LOGO0 = [(n * 17, n * 17, n * 17) for n in range(13)] + [(0, 0, 119), (0, 0, 221), (255, 255, 255)]
# LOGO1.RGB, the palette of the final logo.
LOGO1_PURPLE = (153, 0, 153)
LOGO1_GREEN = (0, 102, 0)

# EDBK1.RGB, the staff roll's palette.
STAFF_LIGHT = (221, 221, 255)
STAFF_BLUE = (119, 119, 221)
STAFF_NAVY = (68, 68, 119)

BLACK = (0, 0, 0)
WHITE = (255, 255, 255)

TITLE = "Touhou Yumejikuu"
SUBTITLE = "The Phantasmagoria of Dim. Dream"


def font(path: pathlib.Path, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), size)


def text_mask(size: tuple[int, int], runs: list[tuple[str, ImageFont.FreeTypeFont, int, int]]) -> Image.Image:
    """A 1-bit mask of text runs, each (text, face, x, baseline)."""
    mask = Image.new("L", size)
    ink = ImageDraw.Draw(mask)
    ink.fontmode = "1"
    for text, face, x, baseline in runs:
        ink.text((x, baseline), text, font=face, fill=255, anchor="ls")
    return mask


def shifted(mask: Image.Image, dx: int, dy: int) -> Image.Image:
    out = Image.new("L", mask.size)
    out.paste(mask, (dx, dy))
    return out


def paint(image: Image.Image, mask: Image.Image, color: Color) -> None:
    image.paste(color + (255,), (0, 0), mask)


def banded(image: Image.Image, mask: Image.Image, colors: list[Color], top: int, bottom: int) -> None:
    """Paints the mask in horizontal bands, top to bottom, one per color."""
    step = (bottom - top) / len(colors)
    for i, color in enumerate(colors):
        band = Image.new("L", mask.size)
        y0 = 0 if i == 0 else round(top + i * step)
        y1 = mask.size[1] if i == len(colors) - 1 else round(top + (i + 1) * step)
        band.paste(255, (0, y0, mask.size[0], y1))
        paint(image, Image.composite(mask, Image.new("L", mask.size), band), color)


def ring(mask: Image.Image, width: int = 3) -> Image.Image:
    """The pixels around the mask, width // 2 deep."""
    grown = mask.filter(ImageFilter.MaxFilter(width))
    return Image.composite(Image.new("L", mask.size), grown, mask)


# The title: 東方夢時空 in a staircase of brush kanji, purple with 夢 in
# red, each word with a grey shadow down and to the right.
def title_words(image: Image.Image, touhou: tuple[int, int], yume: tuple[int, int], jikuu: tuple[int, int]) -> None:
    size = image.size
    big = font(SERIF_BOLD_ITALIC, 76)
    words = [
        ("Touhou", font(SERIF_BOLD_ITALIC, 64), touhou, [TL_ORCHID, TL_PURPLE]),
        ("Yume", big, yume, [TL_ROSE, TL_RED]),
        ("jikuu", big, jikuu, [TL_ORCHID, TL_PURPLE]),
    ]
    for text, face, (x, baseline), colors in words:
        mask = text_mask(size, [(text, face, x, baseline)])
        paint(image, shifted(mask, 6, 6), TL_GREY)
        edge = TL_MAROON if colors[0] == TL_ROSE else TL_DARK
        paint(image, ring(mask), edge)
        top, bottom = baseline - face.size * 2 // 3, baseline
        banded(image, mask, colors, top, bottom)


def tl01() -> Image.Image:
    """The title's first picture: the logo alone on blush pink."""
    image = Image.new("RGBA", (640, 400), TL_BLUSH + (255,))
    title_words(image, (300, 120), (150, 230), (190, 330))
    return image


def gold_dither(image: Image.Image, shape: list[tuple[int, int]], seed: int) -> None:
    """Fills the polygon with lilac dithered into gold further down, and
    sprinkles purple four-point stars over it."""
    region = Image.new("L", image.size)
    ImageDraw.Draw(region).polygon(shape, fill=255)
    rng = random.Random(seed)
    pixels = image.load()
    inside = region.load()
    for y in range(image.size[1]):
        gold = min(1.0, (y + 5) / 300)
        for x in range(image.size[0]):
            if inside[x, y]:
                pixels[x, y] = (TL_GOLD if rng.random() < gold else TL_LILAC) + (255,)
    pen = ImageDraw.Draw(image)
    for _ in range(14):
        x, y = rng.randrange(20, 300), rng.randrange(10, 390)
        if not inside[x, y]:
            continue
        r = rng.choice((2, 2, 3, 5))
        pen.line((x - r, y, x + r, y), fill=TL_PURPLE + (255,))
        pen.line((x, y - r, x, y + r), fill=TL_PURPLE + (255,))
        pen.point((x, y), fill=TL_DARK + (255,))


def tl02() -> Image.Image:
    """The title screen: the logo over the gold sky left of Reimu, with the
    English subtitle above it."""
    image = Image.new("RGBA", (640, 400), CLEAR)
    gold_dither(image, [(0, 0), (350, 0), (350, 80), (305, 220), (235, 232), (225, 400), (0, 400)], 3)
    face = font(SERIF_BOLD_ITALIC, 14)
    mask = text_mask(image.size, [("© " + SUBTITLE + "...", face, 18, 44)])
    paint(image, ring(mask), TL_MAROON)
    paint(image, mask, TL_ROSE)
    title_words(image, (110, 100), (24, 175), (40, 248))
    return image


# The winner screens' logo, five frames that the game fades through, and
# the final logo. Each frame names the palette indices of its layers.
LOGO_FRAMES = [
    {"front": [11], "shadow": 13},
    {"front": [7], "shadow": 11, "edge": [2, 6, 10, 14], "glint": 15},
    {"front": [15], "shadow": 7, "edge": [4, 12], "glint": 14},
    {"front": [14], "shadow": 15, "edge": [8, 9], "glint": 13},
    {"front": [12, 14, 15], "shadow": 13, "edge": [1, 2, 3], "glint": 8},
]


def logo_masks() -> tuple[Image.Image, Image.Image]:
    """The title's mask and the subtitle's, kept apart so that the
    subtitle stays clear of the title's speckled edge. The title is one
    row in the lower half, where the original's kanji sit: the winner's
    third line of text runs across the top of the box."""
    size = (256, 72)
    title = text_mask(size, [(TITLE, font(SERIF_BOLD_ITALIC, 30), 4, 52)])
    subtitle = text_mask(size, [(SUBTITLE, font(SERIF_ITALIC, 11), 84, 68)])
    return title, subtitle


def logo_frame(front: list[Color], shadow: Color, edge: list[Color], glint: Color | None, seed: int) -> Image.Image:
    title, subtitle = logo_masks()
    image = Image.new("RGBA", title.size, BLACK + (255,))
    paint(image, shifted(title, 2, 2), shadow)
    paint(image, shifted(subtitle, 1, 1), shadow)
    rng = random.Random(seed)
    if edge:
        outline = ring(title)
        pixels, inside = image.load(), outline.load()
        for y in range(title.size[1]):
            for x in range(title.size[0]):
                if inside[x, y] and rng.random() < 0.5:
                    pixels[x, y] = rng.choice(edge) + (255,)
    banded(image, title, front, 30, 54)
    paint(image, subtitle, front[-1])
    if glint:
        pixels, inside = image.load(), title.load()
        for y in range(title.size[1]):
            for x in range(title.size[0]):
                if inside[x, y] and rng.random() < 0.08:
                    pixels[x, y] = glint + (255,)
    return image


def logo() -> Image.Image:
    """LOGO.CD2: the five frames side by side."""
    sheet = Image.new("RGBA", (256 * len(LOGO_FRAMES), 72), BLACK + (255,))
    for i, frame in enumerate(LOGO_FRAMES):
        image = logo_frame(
            [LOGO0[n] for n in frame["front"]],
            LOGO0[frame["shadow"]],
            [LOGO0[n] for n in frame.get("edge", [])],
            LOGO0[frame["glint"]] if "glint" in frame else None,
            i,
        )
        sheet.paste(image, (256 * i, 0))
    return sheet


def logo5() -> Image.Image:
    return logo_frame([LOGO1_PURPLE], LOGO1_GREEN, [], None, 5)


# The select screen's names, one per pair of 64x16 cells, in white.
NAMES = [
    "Reimu Hakurei", "Mima", "Marisa Kirisame", "Ellen", "Kotohime",
    "Kana Anaberal", "Rikako Asakura", "Chiyuri Kitashirakawa", "Yumemi Okazaki",
]


def chname() -> Image.Image:
    sheet = Image.new("RGBA", (128 * len(NAMES), 16), CLEAR)
    pen = ImageDraw.Draw(sheet)
    pen.fontmode = "1"
    for i, name in enumerate(NAMES):
        points = 12
        while font(LABEL, points).getlength(name) > 124:
            points -= 1
        face = font(LABEL, points)
        x = 128 * i + (128 - round(face.getlength(name))) // 2
        pen.text((x, 13), name, font=face, fill=WHITE + (255,), anchor="ls")
    return sheet


# The staff roll's cards: light italic serif edged in blue, on black.
def staff_card(size: tuple[int, int], text: str, points: int, baseline: int) -> Image.Image:
    face = font(SERIF_BOLD_ITALIC, points)
    x = (size[0] - round(face.getlength(text))) // 2
    mask = text_mask(size, [(text, face, x, baseline)])
    image = Image.new("RGBA", size, BLACK + (255,))
    paint(image, shifted(mask, 1, 1), STAFF_NAVY)
    paint(image, ring(mask), STAFF_BLUE)
    paint(image, mask, STAFF_LIGHT)
    return image


def staff_cards() -> dict[str, Image.Image]:
    return {
        "STF1": staff_card((256, 48), TITLE, 30, 36),
        "STF4": staff_card((320, 40), "ZUN (Jun'ya Ota)", 30, 31),
        "STF6": staff_card((512, 32), "Tokyo Denki University Amusement Makers", 26, 25),
        "STF7": staff_card((448, 32), "P.M.D provided by M.Kajihara (KAJA)", 26, 25),
        "STF9": staff_card((192, 36), "This Game's Record", 21, 26),
        "STF10": staff_card((128, 22), "Your Skill", 20, 17),
    }


# A thin pixel font for the gaiji: capitals and ascenders 10 rows tall,
# lowercase 7, descenders 2 more, all standing on the same baseline.
LETTERS = {
    "B": ["####.", "#...#", "#...#", "#...#", "####.", "#...#", "#...#", "#...#", "#...#", "####."],
    "P": ["####.", "#...#", "#...#", "#...#", "####.", "#....", "#....", "#....", "#....", "#...."],
    "a": [".##.", "...#", ".###", "#..#", "#..#", "#..#", ".###"],
    "b": ["#..."] * 3 + ["###."] + ["#..#"] * 5 + ["###."],
    "e": [".##.", "#..#", "#..#", "####", "#...", "#...", ".###"],
    "l": ["#."] * 9 + [".#"],
    "m": ["##.#.", "#.#.#", "#.#.#", "#.#.#", "#.#.#", "#.#.#", "#.#.#"],
    "o": [".##.", "#..#", "#..#", "#..#", "#..#", "#..#", ".##."],
    "r": ["#.##", "##..", "#...", "#...", "#...", "#...", "#..."],
    "w": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "#.#.#", ".#.#."],
    "y": ["#..#"] * 6 + [".###", "...#", ".##."],
}
DESCENDERS = {"y": 2}


def pixel_word(text: str, width: int) -> Image.Image:
    """A word centered on gaiji cells: white where set, clear elsewhere."""
    image = Image.new("RGBA", (width, 16), CLEAR)
    advance = sum(len(LETTERS[c][0]) for c in text) + len(text) - 1
    x = (width - advance) // 2
    baseline = 12
    for c in text:
        rows = LETTERS[c]
        top = baseline + 1 + DESCENDERS.get(c, 0) - len(rows)
        for dy, row in enumerate(rows):
            for dx, bit in enumerate(row):
                if bit == "#":
                    image.putpixel((x + dx, top + dy), WHITE + (255,))
        x += len(rows[0]) + 1
    return image


# MIKOFT.BFT's kanji, left over from th02's HUD: first cell, English.
# Each label takes two cells.
GAIJI = {199: "Power", 201: "Player", 204: "Bomb"}


def gaiji() -> dict[str, Image.Image]:
    return {f"MIKOFT_{cell}": pixel_word(text, 32) for cell, text in GAIJI.items()}


# The ending pictures. Each is a 640x400 PI of four 320x200 panels.
DM_YELLOW = (240, 240, 0)
DM_RED = (240, 96, 96)
DM_SALMON = (240, 112, 112)
DM_INK = (64, 64, 128)
IMPACT = FONTS / "TTF/Impact.TTF"
SANS = FONTS / "TTF/DejaVuSans.ttf"


def starburst(
    image: Image.Image, panel: tuple[int, int, int, int], center: tuple[int, int],
    radii: tuple[int, int], spikes: int, seed: int,
) -> None:
    """A yellow burst of spikes around an ellipse, clipped to its panel."""
    rng = random.Random(seed)
    points = []
    for i in range(spikes * 2):
        angle = math.pi * i / spikes
        scale = rng.uniform(1.25, 1.5) if i % 2 else 1.0
        points.append((
            center[0] + radii[0] * scale * math.cos(angle),
            center[1] + radii[1] * scale * math.sin(angle),
        ))
    layer = Image.new("RGBA", image.size, CLEAR)
    ImageDraw.Draw(layer).polygon(points, fill=DM_YELLOW + (255,))
    clip = Image.new("L", image.size)
    clip.paste(255, panel)
    image.paste(layer, (0, 0), Image.composite(layer.getchannel("A"), clip.point(lambda v: 0), clip))


def bonk(image: Image.Image, center: tuple[int, int], color: Color) -> None:
    """BONK! in fat red capitals, tilted up a little."""
    face = font(IMPACT, 84)
    mask = Image.new("L", (300, 140))
    ink = ImageDraw.Draw(mask)
    ink.fontmode = "1"
    ink.text((150, 70), "BONK!", font=face, fill=255, anchor="mm")
    mask = mask.rotate(8, resample=Image.NEAREST)
    image.paste(color + (255,), (center[0] - 150, center[1] - 70), mask)


def dm_bonk(panel: tuple[int, int, int, int], center: tuple[int, int], color: Color, seed: int) -> Image.Image:
    """A panel's ボカッ: our own burst over the old one, BONK! on it."""
    image = Image.new("RGBA", (640, 400), CLEAR)
    starburst(image, panel, center, (160, 86), 9, seed)
    bonk(image, center, color)
    return image


def caption(
    image: Image.Image, box: tuple[int, int, int, int], edge: tuple[tuple[int, int], tuple[int, int]],
    yellow_above: bool, text: str, baseline: int,
) -> None:
    """A handwritten note on a panel split diagonally into red and yellow:
    the box is redrawn red with yellow on one side of the edge, then the
    note."""
    pen = ImageDraw.Draw(image)
    pen.rectangle((box[0], box[1], box[2] - 1, box[3] - 1), fill=DM_SALMON + (255,))
    (x0, y0), (x1, y1) = edge
    slope = (y1 - y0) / (x1 - x0)
    def at(x: int) -> float:
        return y0 + slope * (x - x0)
    far = box[1] - 400 if yellow_above else box[3] + 400
    yellow = [(box[0], far), (box[2], far), (box[2], at(box[2])), (box[0], at(box[0]))]
    clip = Image.new("L", image.size)
    ImageDraw.Draw(clip).polygon(yellow, fill=255)
    rect = Image.new("L", image.size)
    rect.paste(255, box)
    image.paste(DM_YELLOW + (255,), (0, 0), Image.composite(clip, rect.point(lambda v: 0), rect))
    pen.fontmode = "1"
    pen.text((box[0] + 2, baseline), text, font=font(SANS, 10), fill=DM_INK + (255,), anchor="ls")


def dm3d() -> Image.Image:
    """Chiyuri's (ここね～" caption, in both frames."""
    image = Image.new("RGBA", (640, 400), CLEAR)
    caption(image, (226, 140, 316, 172), ((215, 128), (318, 171)), True, "(Right here~)", 162)
    caption(image, (546, 140, 634, 172), ((527, 124), (640, 170)), False, "(Right here~)", 164)
    return image


# Pen lettering in black, its edge speckled blue, pink and olive the way
# the pictures' own pen lines are.
PEN_SPECKLE = [(112, 128, 240), (240, 112, 112), (176, 176, 0)]


def pen_paint(image: Image.Image, mask: Image.Image, seed: int, ink: Color = BLACK, speckle: list[Color] = PEN_SPECKLE) -> None:
    rng = random.Random(seed)
    edge = ring(mask)
    pixels, inside = image.load(), edge.load()
    box = edge.getbbox()
    if box:
        for y in range(box[1], box[3]):
            for x in range(box[0], box[2]):
                if inside[x, y] and rng.random() < 0.4:
                    pixels[x, y] = rng.choice(speckle) + (255,)
    paint(image, mask, ink)


def pen_text(image: Image.Image, runs: list[tuple[str, ImageFont.FreeTypeFont, int, int]], seed: int) -> None:
    pen_paint(image, text_mask(image.size, runs), seed)


def tilted_mask(
    size: tuple[int, int], runs: list[tuple[str, ImageFont.FreeTypeFont, int, int]],
    angle: float, center: tuple[int, int],
) -> Image.Image:
    """Text runs set on a 420x300 sheet, turned by angle degrees
    anticlockwise and centred on center. The sheet is set four times as
    large and turned smoothly, so that small letters keep their shape."""
    k = 4
    big = Image.new("L", (420 * k, 300 * k))
    ink = ImageDraw.Draw(big)
    for text, face, x, baseline in runs:
        ink.text((x * k, baseline * k), text, font=face.font_variant(size=face.size * k), fill=255, anchor="ls")
    big = big.rotate(angle, resample=Image.BICUBIC, expand=True)
    sheet = big.resize((big.width // k, big.height // k), Image.BOX).point(lambda v: 255 if v >= 100 else 0)
    mask = Image.new("L", size)
    mask.paste(sheet, (center[0] - sheet.width // 2, center[1] - sheet.height // 2))
    return mask


def fill_polygon(image: Image.Image, shape: list[tuple[float, float]], color: Color) -> None:
    ImageDraw.Draw(image).polygon(shape, fill=color + (255,))


# DM1D and DM3C end on the logo, in the palette's lavender: on DM1D
# over black and the right one of two ornamental pillars, which are
# redrawn whole so that they stay alike; on DM3C over a starry sky.
DM_SHADE = (48, 48, 80)
DM_DUSK = (64, 64, 112)
DM_LAVENDER = (80, 80, 144)
SKY_BLUE = (64, 64, 128)
SKY_SHADOW = (48, 32, 64)


def end_logo(image: Image.Image, origin: tuple[int, int], fill: Color, edge: Color, shadow: Color) -> None:
    """Touhou Yumejikuu on one thin row over its subtitle, in a 248x76
    box at origin, kept low and dim like the original's single row of
    kanji: story text runs across it."""
    x, y = origin
    title = text_mask(image.size, [(TITLE, font(SERIF_ITALIC, 32), x + 4, y + 52)])
    subtitle = text_mask(image.size, [("~ " + SUBTITLE, font(SERIF_ITALIC, 12), x + 44, y + 70)])
    paint(image, shifted(title, -2, 2), shadow)
    paint(image, ring(title), edge)
    paint(image, title, fill)
    paint(image, subtitle, fill)


def pillar(image: Image.Image, left: int, top: int, bottom: int, color: Color) -> None:
    """A 58 pixel wide pillar: framing lines either side and two vines
    winding round each other down the middle, a ring in every loop."""
    pen = ImageDraw.Draw(image)
    ink = color + (255,)
    right = left + 57
    for dx in (0, 2, 6):
        pen.line((left + dx, top, left + dx, bottom), fill=ink)
        pen.line((right - dx, top, right - dx, bottom), fill=ink)
    for y in range(top, bottom + 1, 2):
        pen.point((left + 4, y), fill=ink)
        pen.point((right - 4, y), fill=ink)
    pen.line((left, top, right, top), fill=ink)
    middle = left + 28.5
    period = 40
    for phase in (0, math.pi):
        points = [
            (middle + 15 * math.sin(2 * math.pi * (y - top) / period + phase), y)
            for y in range(top + 2, bottom + 1)
        ]
        pen.line(points, fill=ink)
    for y in range(top + 2 + period // 4, bottom - 4, period // 2):
        pen.ellipse((middle - 4, y - 4, middle + 4, y + 4), outline=ink)
    for y in range(top + 2, bottom - 2, period // 2):
        side = 1 if (y - top - 2) // (period // 2) % 2 else -1
        pen.point((middle + side * 17, y + period // 4), fill=ink)
        pen.point((middle - side * 9, y), fill=ink)


def dm1d() -> Image.Image:
    image = Image.new("RGBA", (640, 400), CLEAR)
    pen = ImageDraw.Draw(image)
    pen.rectangle((376, 298, 627, 377), fill=BLACK + (255,))
    for left in (66, 516):
        pen.rectangle((left - 2, 5, left + 59, 399), fill=BLACK + (255,))
        pillar(image, left, 7, 399, DM_LAVENDER)
    end_logo(image, (378, 300), DM_LAVENDER, DM_DUSK, DM_SHADE)
    return image


def dm3c() -> Image.Image:
    """The logo over the sky, which thins out to the lower right."""
    image = Image.new("RGBA", (640, 400), CLEAR)
    box = (386, 310, 640, 394)
    rng = random.Random(4)
    pixels = image.load()
    for y in range(box[1], box[3]):
        for x in range(box[0], box[2]):
            stars = 2.026 - 0.00159 * x - 0.00254 * y
            pixels[x, y] = (SKY_BLUE if rng.random() < stars else BLACK) + (255,)
    end_logo(image, (390, 314), SKY_BLUE, SKY_SHADOW, SKY_SHADOW)
    return image


# DM1E: the flyer that brought everyone to the ruins, handwritten in red
# on cream paper dotted with peach, over lilac. The panel is redrawn
# whole: paper, the wavy red border along its edges and the writing.
FLYER_LILAC = (208, 208, 240)
FLYER_CREAM = (240, 240, 224)
FLYER_PEACH = (240, 224, 192)
FLYER_RED = (240, 0, 0)
HAND = pathlib.Path.home() / ".local/share/fonts/caveat-regular.ttf"
HAND_BOLD = pathlib.Path.home() / ".local/share/fonts/caveat-bold.ttf"
FLYER_EDGE = [(1, 280), (11, 284), (33, 302), (50, 320), (64, 338), (78, 356), (91, 374), (110, 399)]


def wavy(pen: ImageDraw.ImageDraw, edge: list[tuple[int, int]], inset: float, waves: float, color: Color) -> None:
    """A wavy line along a polyline, inset to its left-hand side."""
    points = []
    for (x0, y0), (x1, y1) in itertools.pairwise(edge):
        length = math.hypot(x1 - x0, y1 - y0)
        nx, ny = -(y1 - y0) / length, (x1 - x0) / length
        for i in range(int(length)):
            t = i / length
            along = len(points)
            wobble = inset + 4 * math.sin(along * 2 * math.pi / waves)
            points.append((x0 + (x1 - x0) * t + nx * wobble, y0 + (y1 - y0) * t + ny * wobble))
    pen.line(points, fill=color + (255,), width=1)


def dm1e() -> Image.Image:
    image = Image.new("RGBA", (640, 400), CLEAR)
    pen = ImageDraw.Draw(image)
    pen.rectangle((0, 200, 318, 399), fill=FLYER_LILAC + (255,))
    paper = [(79, 200), (272, 200), (318, 256), (318, 399)] + FLYER_EDGE[::-1] + [(1, 242)]
    region = Image.new("L", image.size)
    ImageDraw.Draw(region).polygon(paper, fill=255)
    pixels, inside = image.load(), region.load()
    for y in range(200, 400):
        for x in range(319):
            if inside[x, y]:
                peach = x % 2 == 0 and y % 2 == 0
                pixels[x, y] = (FLYER_PEACH if peach else FLYER_CREAM) + (255,)
    wavy(pen, FLYER_EDGE[::-1], 10, 22, DM_SALMON)
    wavy(pen, [(318, 282), (300, 258), (272, 224), (256, 203)], 0, 22, DM_SALMON)
    rng = random.Random(5)
    for (x0, y0), (x1, y1) in itertools.pairwise(FLYER_EDGE):
        t = rng.uniform(0.2, 0.8)
        x, y = x0 + (x1 - x0) * t + 24, y0 + (y1 - y0) * t - 6
        pen.ellipse((x - 2, y - 2, x + 2, y + 2), outline=FLYER_LILAC + (255,))
    for x, y in ((290, 222), (276, 214), (306, 248)):
        pen.ellipse((x - 2, y - 2, x + 2, y + 2), outline=FLYER_LILAC + (255,))
    small, big = font(HAND, 22), font(HAND, 36)
    layer = tilted_mask(image.size, [
        ("Ancient...", small, 62, 44),
        ("The Ruins", big, 60, 80),
        ("of Dreams", big, 100, 116),
        ("Open today", big, 80, 172),
        ("at 10:00!", big, 140, 208),
        ("We'll make", small, 186, 238),
        ("you happy!", small, 200, 258),
    ], 24, (200, 296))
    clip = Image.new("L", image.size)
    clip.paste(255, (0, 200, 319, 400))
    layer = Image.composite(layer, clip.point(lambda v: 0), Image.composite(region, clip.point(lambda v: 0), clip))
    paint(image, ring(layer), DM_SALMON)
    paint(image, layer, FLYER_RED)
    return image


# DM3B: a children's science book. Its cover gets our own white cloud
# and title, and the kid's notes are rewritten on the tan beside her.
BOOK_TAN = (240, 224, 192)
BOOK_CREAM = (240, 240, 224)
BOOK_WHITE = (240, 240, 240)


def dm3b() -> Image.Image:
    image = Image.new("RGBA", (640, 400), CLEAR)
    face = [(86, 259), (219, 217), (244, 262), (256, 300), (258, 318), (148, 318), (141, 322), (136, 336), (86, 336)]
    fill_polygon(image, face, BOOK_TAN)
    cloud = Image.new("L", image.size)
    blot = ImageDraw.Draw(cloud)
    for box in ((92, 262, 172, 322), (130, 248, 210, 300), (180, 240, 236, 292), (150, 270, 240, 312)):
        blot.ellipse(box, fill=255)
    clip = Image.new("L", image.size)
    ImageDraw.Draw(clip).polygon(face, fill=255)
    cloud = Image.composite(cloud, clip.point(lambda v: 0), clip.filter(ImageFilter.MinFilter(7)))
    paint(image, cloud.filter(ImageFilter.MaxFilter(3)), BOOK_CREAM)
    paint(image, cloud, BOOK_WHITE)
    pen_text(image, [
        ("Gakken", font(HAND, 18), 160, 243),
        ("5th Grade", font(HAND, 30), 104, 282),
        ("Science", font(HAND, 38), 120, 312),
    ], 6)
    fill_polygon(image, [(194, 321), (266, 321), (274, 356), (214, 356), (214, 345), (194, 345)], BOOK_TAN)
    fill_polygon(image, [(207, 358), (274, 358), (265, 378), (265, 395), (212, 395), (212, 378), (207, 378)], BOOK_TAN)
    pen_text(image, [
        ("Yay!", font(HAND, 17), 198, 336),
        ("Science!", font(HAND, 17), 220, 352),
        ("Why is this", font(HAND, 14), 214, 371),
        ("the cover...", font(HAND, 14), 214, 388),
    ], 7)
    return image


# DM3K: the sign of Ellen's shop, close up and then behind Reimu, whose
# hair the small one's tan stops short of.
def dm3k() -> Image.Image:
    image = Image.new("RGBA", (640, 400), CLEAR)
    fill_polygon(image, [
        (46, 94), (60, 82), (80, 78), (100, 70), (120, 68), (140, 72), (160, 62), (200, 58), (230, 52),
        (319, 52), (319, 191), (296, 193), (288, 199), (58, 199), (58, 190), (51, 150), (46, 100),
    ], BOOK_TAN)
    pen_text(image, [
        ("Fluffy Ellen's", font(HAND, 52), 72, 128),
        ("Magic Shop", font(HAND, 52), 100, 182),
    ], 8)
    fill_polygon(image, [
        (111, 262), (206, 262), (206, 287), (216, 289), (216, 305), (209, 311), (118, 311), (111, 305),
    ], BOOK_TAN)
    pen_text(image, [
        ("Fluffy Ellen's", font(HAND, 20), 116, 279),
        ("Magic Shop", font(HAND, 20), 124, 302),
    ], 9)
    return image


# DM3N: the sign on Rikako's lab door, and the smoke when it goes off.
DOOR_LILAC = (208, 208, 240)
SMOKE = [(240, 224, 192), (240, 224, 192), (240, 224, 192), (208, 208, 240), (208, 208, 240), (208, 192, 192)]


def dm3n() -> Image.Image:
    image = Image.new("RGBA", (640, 400), CLEAR)
    fill_polygon(image, [(91, 191), (219, 136), (221, 136), (255, 190), (260, 199), (91, 199)], DOOR_LILAC)
    card = Image.new("L", image.size)
    ImageDraw.Draw(card).polygon([(93, 193), (219, 139), (253, 191), (258, 199), (93, 199)], fill=255)
    # Set level with the card's top edge, whose right end is (310, 100)
    # on the sheet and lands on the card's corner.
    sign = tilted_mask(image.size, [
        ("Experimenting", font(HAND_BOLD, 20), 207, 118),
        ("keep out!", font(HAND, 15), 259, 137),
    ], 23, (147, 224))
    heart = Image.new("L", image.size)
    pen = ImageDraw.Draw(heart)
    pen.polygon([(176, 184), (179, 182), (182, 184), (182, 188), (178, 193), (175, 194), (173, 189), (173, 186)], outline=255)
    sign = Image.composite(sign, card.point(lambda v: 0), card)
    pen_paint(image, sign, 10)
    paint(image, Image.composite(heart, card.point(lambda v: 0), card), BLACK)
    rng = random.Random(11)
    pixels = image.load()
    blot = [(148, 330), (214, 330), (214, 342), (238, 342), (238, 386), (148, 386)]
    region = Image.new("L", image.size)
    ImageDraw.Draw(region).polygon(blot, fill=255)
    inside = region.load()
    for y in range(330, 387):
        tint = min(0.6, max(0.0, (y - 374) / 20))
        for x in range(148, 239):
            if inside[x, y]:
                pixels[x, y] = (rng.choice(SMOKE) if rng.random() < tint else BOOK_WHITE) + (255,)
    poof = text_mask(image.size, [("Poof", font(HAND_BOLD, 40), 156, 372)])
    pen_paint(image, poof, 12, FLYER_RED, [DM_SALMON])
    return image


# DM3P: a spit, over the sky that greens towards the ground, and the
# academy's sign, its letters stacked down the strip.
SKY_WHITE = (240, 240, 240)
SKY_CREAM = (240, 240, 224)
SKY_GREEN = (0, 240, 0)
SKY_OLIVE = (112, 160, 0)
SIGN_MAUVE = (208, 192, 192)


def dm3p() -> Image.Image:
    image = Image.new("RGBA", (640, 400), CLEAR)
    region = Image.new("L", image.size)
    ImageDraw.Draw(region).polygon([(108, 8), (182, 8), (182, 47), (124, 47), (116, 42), (108, 38)], fill=255)
    rng = random.Random(13)
    pixels, inside = image.load(), region.load()
    for y in range(8, 48):
        green, cream = 0.0028 * y, min(0.45, 0.04 + 0.012 * y)
        olive = 0.01 if y > 10 else 0.0
        for x in range(108, 183):
            if inside[x, y]:
                r = rng.random()
                color = SKY_GREEN if r < green else SKY_OLIVE if r < green + olive else SKY_CREAM if r < green + olive + cream else SKY_WHITE
                pixels[x, y] = color + (255,)
    pen_text(image, [("Pthooey!", font(HAND_BOLD, 22), 112, 34)], 14)
    ImageDraw.Draw(image).rectangle((248, 34, 318, 161), fill=SIGN_MAUVE + (255,))
    face = font(HAND_BOLD, 22)
    runs = [(c, face, 283 - round(face.getlength(c)) // 2, 56 + 17 * i) for i, c in enumerate("ACADEMY")]
    pen_text(image, runs, 15)
    return image


# DM2A and DM1F: a fizzle between two wisps of smoke, over a sky that
# steps from white through cream and mauve to pink in a four-level
# ordered dither, each level 12.5 rows deep. DM1F has the same panel
# 200 rows further down, below its BONK!.
DUSK_RAMP = [(240, 240, 240), (240, 224, 192), (208, 192, 192), (240, 96, 96)]


def dusk(x: int, y: int) -> Color:
    level = math.floor((y - 37.5) / 12.5)
    base, step = DUSK_RAMP[1 + level // 4], level % 4
    after = DUSK_RAMP[2 + level // 4]
    if step == 1:
        return after if y % 2 == 0 and x % 2 == 0 else base
    if step == 2:
        return after if (x + y) % 2 == 0 else base
    if step == 3:
        return base if y % 2 == 0 and x % 2 == 1 else after
    return base


def fizzle(image: Image.Image, top: int) -> None:
    """The fizzle on the panel whose top row is top."""
    region = Image.new("L", image.size)
    shape = [(386, 40), (402, 40), (402, 87), (390, 87), (390, 70), (386, 64)]
    ImageDraw.Draw(region).polygon([(x, top + y) for x, y in shape], fill=255)
    pixels, inside = image.load(), region.load()
    for y in range(top + 40, top + 88):
        for x in range(386, 403):
            if inside[x, y]:
                pixels[x, y] = dusk(x, y - top) + (255,)
    face = font(HAND_BOLD, 16)
    pen_text(image, [("fzz", face, 388, top + 54), ("fzz", face, 391, top + 80)], 16)


def dm2a() -> Image.Image:
    image = Image.new("RGBA", (640, 400), CLEAR)
    fizzle(image, 0)
    return image


def dm1f() -> Image.Image:
    image = dm_bonk((0, 200, 320, 400), (166, 297), DM_RED, 1)
    fizzle(image, 200)
    return image


# DM3F: a note on the maid, over the cream that thins out to
# white towards the right.
def dm3f() -> Image.Image:
    image = Image.new("RGBA", (640, 400), CLEAR)
    rng = random.Random(17)
    pixels = image.load()
    for y in range(4, 31):
        for x in range(514, 581):
            cream = 0.66 - 0.0083 * (x - 490)
            pixels[x, y] = (BOOK_TAN if rng.random() < cream else BOOK_WHITE) + (255,)
    pen_text(image, [("Looks happy", font(HAND, 17), 516, 22)], 18)
    return image


def endings() -> dict[str, Image.Image]:
    return {
        "DM1F": dm1f(),
        "DM3A": dm_bonk((320, 0, 640, 200), (481, 98), DM_SALMON, 2),
        "DM3D": dm3d(),
        "DM1D": dm1d(),
        "DM3C": dm3c(),
        "DM1E": dm1e(),
        "DM3B": dm3b(),
        "DM3K": dm3k(),
        "DM3N": dm3n(),
        "DM3P": dm3p(),
        "DM2A": dm2a(),
        "DM3F": dm3f(),
    }


# The pieces, in the groups that are drawn together.
PICTURES = {
    "TL": lambda: {"TL01": tl01(), "TL02": tl02()},
    "LOGO": lambda: {"LOGO": logo(), "LOGO5": logo5()},
    "CHNAME": lambda: {"CHNAME": chname()},
    "STF": staff_cards,
    "MIKOFT": gaiji,
    "DM": endings,
}


# The pictures that get an image, by their path in the game's data, with
# the pieces drawn here that go on each.
FILES = {
    "TL01.PI": pc98_images.DataFile(640, 400, False, [("TL01", 0, 0)]),
    "TL02.PI": pc98_images.DataFile(640, 400, False, [("TL02", 0, 0)]),
    "LOGO.CD2": pc98_images.DataFile(1280, 72, True, [("LOGO", 0, 0)]),
    "LOGO5.CDG": pc98_images.DataFile(256, 72, True, [("LOGO5", 0, 0)]),
    "CHNAME.BFT": pc98_images.DataFile(1152, 16, True, [("CHNAME", 0, 0)]),
    "STF1.CDG": pc98_images.DataFile(256, 48, True, [("STF1", 0, 0)]),
    "STF4.CDG": pc98_images.DataFile(320, 40, True, [("STF4", 0, 0)]),
    "STF6.CDG": pc98_images.DataFile(512, 32, True, [("STF6", 0, 0)]),
    "STF7.CDG": pc98_images.DataFile(448, 32, True, [("STF7", 0, 0)]),
    "STF9.CDG": pc98_images.DataFile(192, 36, True, [("STF9", 0, 0)]),
    "STF10.CDG": pc98_images.DataFile(128, 138, True, [("STF10", 0, 116)]),
    "MIKOFT.BFT": pc98_images.DataFile(4096, 16, True, [
        ("MIKOFT_199", 3184, 0),
        ("MIKOFT_201", 3216, 0),
        ("MIKOFT_204", 3264, 0),
    ]),
    "DM1F.PI": pc98_images.DataFile(640, 400, False, [("DM1F", 0, 0)]),
    "DM3A.PI": pc98_images.DataFile(640, 400, False, [("DM3A", 0, 0)]),
    "DM3D.PI": pc98_images.DataFile(640, 400, False, [("DM3D", 0, 0)]),
    "DM1D.PI": pc98_images.DataFile(640, 400, False, [("DM1D", 0, 0)]),
    "DM1E.PI": pc98_images.DataFile(640, 400, False, [("DM1E", 0, 0)]),
    "DM3B.PI": pc98_images.DataFile(640, 400, False, [("DM3B", 0, 0)]),
    "DM3C.PI": pc98_images.DataFile(640, 400, False, [("DM3C", 0, 0)]),
    "DM2A.PI": pc98_images.DataFile(640, 400, False, [("DM2A", 0, 0)]),
    "DM3F.PI": pc98_images.DataFile(640, 400, False, [("DM3F", 0, 0)]),
    "DM3K.PI": pc98_images.DataFile(640, 400, False, [("DM3K", 0, 0)]),
    "DM3N.PI": pc98_images.DataFile(640, 400, False, [("DM3N", 0, 0)]),
    "DM3P.PI": pc98_images.DataFile(640, 400, False, [("DM3P", 0, 0)]),
}


def pieces() -> dict[str, Image.Image]:
    return {name: image for group in PICTURES.values() for name, image in group().items()}


def main() -> None:
    pc98_images.main(FOLDER, FILES, pieces)


if __name__ == "__main__":
    main()
