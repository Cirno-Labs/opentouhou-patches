"""Draws the picture patches of en_th01: plain fills and English text.

Every pixel here is drawn by this script; nothing comes from the game.
A transparent pixel keeps the original's.
"""

import pathlib
import sys

from PIL import Image, ImageDraw, ImageFont

FONT = "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf"
OUT = pathlib.Path(__file__).resolve().parent.parent / "en_th01/th01/images"

BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
RED = (255, 0, 0)
YELLOW = (255, 255, 0)
LAVENDER = (204, 204, 255)
ORANGE = (255, 153, 17)
GREEN = (136, 255, 136)
CREAM = (255, 255, 221)
PENCIL = (136, 136, 136)
MOSS = (119, 187, 119)

# Each sheet is four 320 by 200 frames: (0, 0), (320, 0), (0, 200), (320, 200).
EARTH = [("fill", (0, 0, 140, 34), BLACK), ("text", (6, 10), "Earth go boom~", 12, YELLOW)]
COSMOS = [("fill", (0, 0, 118, 30), BLACK), ("text", (6, 10), "Cosmic truth~", 12, YELLOW)]
# Sound effects keep ZUN's lettering and get a small gloss beside it.
THOOM = [("fill", (2, 2, 80, 22), CREAM), ("text", (4, 4), "THOOOM", 14, BLACK)]
TINY = [("fill", (260, 100, 318, 129), GREEN), ("text", (262, 102), "Tiny,\nreally", 10, BLACK)]

SHEETS: dict[str, list[tuple[tuple[int, int], list[tuple]]]] = {
    "ED2A": [
        ((0, 200), [("text", (8, 168), "KRASH!", 18, RED)]),
        ((320, 200), [
            ("fill", (16, 6, 102, 66), BLACK),
            ("fill", (100, 6, 136, 78), BLACK),
            ("fill", (34, 62, 68, 86), BLACK),
            ("fill", (190, 0, 320, 74), BLACK),
            ("fill", (290, 74, 320, 104), BLACK),
            ("fill", (92, 62, 102, 74), BLACK),
            ("fill", (104, 74, 140, 80), BLACK),
            ("fill", (276, 74, 292, 92), BLACK),
            ("text", (22, 12), "No", 40, RED),
            ("text", (204, 12), "way!", 40, RED),
        ]),
    ],
    "ED3B": [
        ((0, 0), [
            ("fill", (172, 123, 240, 149), MOSS),
            ("text", (176, 128), "thud...", 10, BLACK),
        ]),
        ((320, 0), [
            ("fill", (56, 84, 122, 110), LAVENDER),
            ("fill", (80, 106, 102, 119), LAVENDER),
            ("text", (52, 84), "after smashing\nall sorts", 9, BLACK),
            ("fill", (172, 52, 248, 76), LAVENDER),
            ("text", (174, 60), "looks fun", 11, BLACK),
        ]),
        ((320, 200), [
            ("fill", (36, 26, 308, 72), ORANGE),
            ("fill", (282, 70, 310, 88), ORANGE),
            ("text", (44, 32), "What's with that~!", 22, BLACK),
        ]),
    ],
    "ED4A": [
        ((320, 200), [
            ("fill", (32, 0, 138, 68), BLACK),
            ("fill", (138, 0, 225, 46), BLACK),
            ("fill", (205, 44, 228, 62), BLACK),
            ("fill", (225, 0, 320, 76), BLACK),
            ("fill", (250, 76, 320, 150), BLACK),
            ("text", (40, 16), "I said", 28, RED),
            ("text", (148, 12), "no way!!", 28, RED),
        ]),
    ],
    "ED5A": [((320, 0), TINY), ((0, 200), TINY)],
    "ED5C": [
        ((0, 0), COSMOS),
        ((320, 0), EARTH),
        ((0, 200), EARTH + [
            ("fill", (236, 84, 320, 136), WHITE),
            ("text", (238, 86), "...Who said\nI'd grant\nyour wish!!", 10, BLACK),
        ]),
    ],
    "ENDB_A": [
        ((0, 0), THOOM),
        ((320, 0), [("fill", (240, 2, 298, 18), CREAM), ("text", (242, 3), "bzzzt..", 11, PENCIL)]),
        ((320, 200), [("fill", (2, 4, 72, 20), CREAM), ("text", (4, 6), "Rin! Pyō!", 10, PENCIL)]),
    ],
    "ENDB_B": [
        ((0, 0), THOOM),
        ((320, 0), [
            ("fill", (156, 26, 320, 130), CREAM),
            ("text", (158, 30), "As if the likes\nof you could\nunderstand a\nghost's freedom!", 12, PENCIL),
            ("fill", (128, 178, 172, 195), CREAM),
            ("text", (132, 180), "So...", 11, PENCIL),
        ]),
        ((0, 200), [
            ("fill", (150, 106, 247, 122), CREAM),
            ("fill", (150, 122, 236, 152), CREAM),
            ("text", (152, 108), "You're\ntoo close", 12, PENCIL),
        ]),
    ],
}


def draw(name: str) -> Image.Image:
    image = Image.new("RGBA", (640, 400), (0, 0, 0, 0))
    pen = ImageDraw.Draw(image)
    pen.fontmode = "1"
    for (left, top), ops in SHEETS[name]:
        for op in ops:
            if op[0] == "fill":
                x0, y0, x1, y1 = op[1]
                pen.rectangle((left + x0, top + y0, left + x1 - 1, top + y1 - 1), fill=op[2] + (255,))
            else:
                _, (x, y), text, size, color = op
                font = ImageFont.truetype(FONT, size)
                pen.multiline_text((left + x, top + y), text, font=font, fill=color + (255,), spacing=1)
    return image


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name in sys.argv[1:] or SHEETS:
        draw(name).save(OUT / f"{name}.png")
        print(name)


if __name__ == "__main__":
    main()
