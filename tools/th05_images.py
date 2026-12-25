"""Draws the picture patches of en_th05: fills, starfields and English text.
Every pixel here is drawn by this script; nothing comes from the game.
On a PI picture a transparent pixel keeps the original's; on a CDG
sprite it clears the pixel.
"""
import pathlib
import random
import sys

from PIL import Image, ImageDraw, ImageFont

OUT = pathlib.Path(__file__).resolve().parent.parent / "en_th05/th05/images"
FONTS = pathlib.Path("/usr/share/fonts")
SERIF = FONTS / "liberation/LiberationSerif-Regular.ttf"
SERIF_BOLD = FONTS / "liberation/LiberationSerif-Bold.ttf"
SERIF_BOLD_ITALIC = FONTS / "liberation/LiberationSerif-BoldItalic.ttf"
SANS_BOLD = FONTS / "TTF/DejaVuSans-Bold.ttf"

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
    """The 東方怪綺談 logo of the title and music room: Touhou Kaikidan."""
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


PICTURES = {
    "OP1": op1,
    "MS": ms,
}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name in sys.argv[1:] or PICTURES:
        PICTURES[name]().save(OUT / f"{name}.png")
        print(name)


if __name__ == "__main__":
    main()
