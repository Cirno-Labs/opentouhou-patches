"""Draws th04's picture patches in lang_en: plain fills and English text.

Every pixel here is drawn by this script; nothing comes from the game.
tools/pc98_images.py lays the pieces drawn here out as one image per
picture. The port maps every opaque pixel to the nearest color of the
picture's palette. On a PI picture or a CDG file without alpha, a
transparent pixel keeps the original's; on a CDG file with alpha or a
BFT font, it clears it.

    tools/th04_images.py [PICTURE...]

writes lang_en/th04/images/PICTURE.png for the named pictures, such as
op/OP1.PI, or for all.
"""

import dataclasses
import functools
import pathlib
import random
import subprocess
import sys
from collections.abc import Callable

from PIL import Image, ImageDraw, ImageFont

import pc98_images

FOLDER = pathlib.Path(__file__).resolve().parent.parent / "lang_en/th04"
FONTS = pathlib.Path("/usr/share/fonts")
SERIF_ITALIC = FONTS / "liberation/LiberationSerif-Italic.ttf"
SERIF_BOLD_ITALIC = FONTS / "liberation/LiberationSerif-BoldItalic.ttf"
SERIF_BOLD = FONTS / "liberation/LiberationSerif-Bold.ttf"
SANS_BOLD = FONTS / "liberation/LiberationSans-Bold.ttf"
SYMBOLS = FONTS / "TTF/DejaVuSans-Bold.ttf"

RGB = tuple[int, int, int]
CLEAR = (0, 0, 0, 0)

TITLE = "Touhou Gensoukyou"


def font_file(family: str, style: str) -> pathlib.Path:
    """Finds a font through fontconfig, which must not fall back."""
    found = subprocess.run(
        ["fc-match", "-f", "%{family}\n%{file}", f"{family}:style={style}"],
        capture_output=True,
        check=True,
        text=True,
    ).stdout.split("\n")
    if family not in found[0].split(","):
        sys.exit(f"font {family} {style} not installed")
    return pathlib.Path(found[1])


def font(path: pathlib.Path, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), size)


class Canvas:
    """An RGBA picture that starts transparent."""

    def __init__(self, width: int, height: int) -> None:
        self.image = Image.new("RGBA", (width, height), CLEAR)
        self.pen = ImageDraw.Draw(self.image)

    def fill(self, box: tuple[int, int, int, int], color: RGB) -> None:
        """Fills box, given as left, top, right and bottom, ends excluded."""
        left, top, right, bottom = box
        self.pen.rectangle((left, top, right - 1, bottom - 1), fill=color + (255,))

    def polygon(self, points: list[tuple[int, int]], color: RGB) -> None:
        self.pen.polygon(points, fill=color + (255,))

    def line(self, points: list[tuple[int, int]], color: RGB, width: int = 1) -> None:
        self.pen.line(points, fill=color + (255,), width=width)

    def noise(
        self,
        area: list[tuple[int, int]],
        colors: list[RGB],
        weights: Callable[[int], list[float]],
        seed: int,
    ) -> None:
        """Fills the polygon area with colors picked at random, weighted by row."""
        mask = Image.new("1", self.image.size, 0)
        ImageDraw.Draw(mask).polygon(area, fill=1)
        pick = random.Random(seed)
        left, top, right, bottom = mask.getbbox() or (0, 0, 0, 0)
        for y in range(top, bottom):
            row = weights(y)
            for x in range(left, right):
                if mask.getpixel((x, y)):
                    color = pick.choices(colors, row)[0]
                    self.image.putpixel((x, y), color + (255,))

    def rotated(
        self,
        center: tuple[int, int],
        layer: Image.Image,
        angle: float,
    ) -> None:
        """Pastes layer turned by angle degrees counterclockwise at center."""
        turned = layer.rotate(angle, Image.Resampling.NEAREST, expand=True)
        at = (center[0] - turned.width // 2, center[1] - turned.height // 2)
        self.image.alpha_composite(turned, at)

    def text(
        self,
        at: tuple[int, int],
        text: str,
        face: ImageFont.FreeTypeFont,
        color: RGB,
        smooth: bool = False,
        anchor: str = "la",
        spacing: int = 2,
        stroke: int = 0,
    ) -> None:
        """Writes text at at; smooth text keeps its antialiased edges."""
        self.pen.fontmode = "L" if smooth else "1"
        fill = color + (255,)
        self.pen.multiline_text(
            at,
            text,
            font=face,
            fill=fill,
            anchor=anchor,
            spacing=spacing,
            stroke_width=stroke,
            stroke_fill=fill,
        )

    def gradient_text(
        self,
        at: tuple[int, int],
        text: str,
        face: ImageFont.FreeTypeFont,
        bands: list[RGB],
        anchor: str = "la",
    ) -> None:
        """Writes text whose color steps through bands from top to bottom."""
        mask = Image.new("1", self.image.size, 0)
        pen = ImageDraw.Draw(mask)
        pen.fontmode = "1"
        pen.text(at, text, font=face, fill=1, anchor=anchor)
        box = mask.getbbox()
        if box is None:
            return
        top, bottom = box[1], box[3]
        for index, color in enumerate(bands):
            start = top + (bottom - top) * index // len(bands)
            end = top + (bottom - top) * (index + 1) // len(bands)
            band = Image.new("1", self.image.size, 0)
            band.paste(mask.crop((0, start, mask.width, end)), (0, start))
            self.image.paste(color + (255,), (0, 0), band)


PICTURES: dict[str, Callable[[], Canvas]] = {}


def picture(name: str) -> Callable[[Callable[[], Canvas]], Callable[[], Canvas]]:
    def register(draw: Callable[[], Canvas]) -> Callable[[], Canvas]:
        PICTURES[name] = draw
        return draw

    return register


# The title screen, op/OP1.PI, and the frames of its logo sliding in from
# the right, op/OP0B.PI to op/OP5B.PI. ZUN's logo keeps its English
# subtitle; only the Japanese title above it is redrawn.
TITLE_PINK = (240, 224, 224)
TITLE_RED = (240, 64, 64)
TITLE_ROSE = (240, 192, 208)
TITLE_FACE = (SERIF_BOLD_ITALIC, 46)
TITLE_AT = (28, 43)  # on OP1.PI, whose logo strip starts at row 38
TITLE_SLIDES = {"OP0B": 0, "OP1B": 0, "OP2B": 71, "OP3B": 184, "OP4B": 301, "OP5B": 422}


@picture("OP1")
def title_screen() -> Canvas:
    canvas = Canvas(640, 400)
    canvas.fill((26, 34, 428, 109), TITLE_PINK)
    canvas.text(TITLE_AT, TITLE, font(*TITLE_FACE), (0, 0, 0), smooth=True)
    return canvas


def title_slide(offset: int, trail: bool) -> Canvas:
    canvas = Canvas(640, 108)
    canvas.fill((0, 0, 640, 73), TITLE_PINK)
    face = font(*TITLE_FACE)
    x, y = TITLE_AT[0] + offset, TITLE_AT[1] - 38
    if trail:
        canvas.text((x + 56, y), TITLE, face, TITLE_ROSE)
        canvas.text((x + 28, y), TITLE, face, TITLE_RED)
    canvas.text((x, y), TITLE, face, (0, 0, 0))
    return canvas


for _name, _offset in TITLE_SLIDES.items():
    PICTURES[_name] = functools.partial(title_slide, _offset, _name != "OP0B")


# The music room, op/MS.PI: the title sits on a plain band of our own.
@picture("MS")
def music_room() -> Canvas:
    canvas = Canvas(640, 400)
    canvas.fill((314, 279, 600, 330), (176, 160, 112))
    canvas.fill((315, 280, 599, 329), (32, 16, 16))
    face = font(SERIF_BOLD_ITALIC, 30)
    canvas.text((459, 307), TITLE, face, (112, 96, 80), anchor="mm")
    canvas.text((457, 305), TITLE, face, (240, 208, 160), anchor="mm")
    return canvas


# The gaiji of GAMEFT.BFT, 16 by 16 each. The port pastes a picture into
# the font as a strip of glyphs, one bit each: opaque sets a pixel and
# transparent clears it. Each label fills two cells, or one for the HUD
# marks; a label too wide for its cells is squeezed.
GAIJI_BOMB = 0xDA  # 霊撃 霊夢 霊力: Reimu's Bomb, Player and Power labels
GAIJI_MARKS = 0xE6  # 点 夢 弾: the point, dream and graze marks
GAIJI_PAUSE = 0xF0  # 中断 再開 終了: the pause menu


def gaiji_label(
    text: str, cells: int, path: pathlib.Path, size: int, baseline: int
) -> Image.Image:
    """Draws text centered in cells glyphs, as a white-on-clear mask."""
    face = font(path, size)
    left, _, right, _ = face.getbbox(text, anchor="ls")
    big = Image.new("L", (int(right - left) + 2, 16), 0)
    ImageDraw.Draw(big).text(
        (1 - left, baseline), text, font=face, fill=255, anchor="ls"
    )
    width = cells * 16 - 1
    if big.width > width:
        big = big.resize((width, 16), Image.Resampling.LANCZOS)
    mask = big.point(lambda value: 255 if value >= 112 else 0)
    label = Image.new("RGBA", (cells * 16, 16), CLEAR)
    label.paste((255, 255, 255, 255), ((cells * 16 - mask.width) // 2, 0), mask)
    return label


def gaiji_strip(
    labels: list[tuple[str, int]], path: pathlib.Path, size: int, baseline: int = 12
) -> Canvas:
    canvas = Canvas(sum(cells for _, cells in labels) * 16, 16)
    x = 0
    for text, cells in labels:
        canvas.image.paste(gaiji_label(text, cells, path, size, baseline), (x, 0))
        x += cells * 16
    return canvas


@picture("GAMEFT_reimu")
def gaiji_reimu() -> Canvas:
    labels = [("Bomb", 2), ("Player", 2), ("Power", 2)]
    return gaiji_strip(labels, SERIF_BOLD_ITALIC, 14)


@picture("GAMEFT_marks")
def gaiji_marks() -> Canvas:
    return gaiji_strip([("Pt", 1), ("Dr", 1), ("Gr", 1)], SERIF_BOLD_ITALIC, 13)


@picture("GAMEFT_pause")
def gaiji_pause() -> Canvas:
    return gaiji_strip([("Pause", 2), ("Resume", 2), ("Quit", 2)], SANS_BOLD, 12, 13)


# The stage title cards, main/EYE0.CDG to main/EYE4.CDG, drawn with the
# colors of main/EYE.RGB. A band where the Japanese title was gets a
# black fill with the card's triangle drawn on again, then the title.
EYE_BAND = (48, 46, 334, 100)
EYE_TRIANGLE = [(83, 17), (310, 62), (222, 145)]
BLUE = (0, 0, 221)
PURPLE = (136, 0, 136)
EYE_COLORS = {  # the triangle and the title's shadow
    "EYE0": ((34, 170, 34), BLUE),
    "EYE1": ((153, 153, 255), PURPLE),
    "EYE2": ((221, 102, 221), BLUE),
    "EYE3": ((255, 68, 68), PURPLE),
    "EYE4": ((255, 68, 68), BLUE),
}


def eye_card(triangle: RGB, shadow: RGB) -> Canvas:
    canvas = Canvas(384, 176)
    canvas.fill(EYE_BAND, (0, 0, 0))
    canvas.polygon(EYE_TRIANGLE, triangle)
    band = canvas.image.crop(EYE_BAND)
    canvas.image.paste(CLEAR, (0, 0, 384, 176))
    canvas.image.paste(band, EYE_BAND[:2])
    face = font(SERIF_BOLD_ITALIC, 30)
    canvas.text((192, 74), TITLE, face, shadow, anchor="mm")
    canvas.text((186, 70), TITLE, face, (255, 238, 238), anchor="mm")
    return canvas


for _name, _colors in EYE_COLORS.items():
    PICTURES[_name] = functools.partial(eye_card, *_colors)


# The staff roll: op/SFF*.CDG, each with a shadow op/SFF*B.CDG that the
# dissolve draws one bit plane at a time. SFF1 to SFF3 use the palette of
# op/SFF1.PI and the rest that of op/SFF2.PI. Both repeat one white in
# several entries, so the shadow can only pick entries with three planes;
# it mixes those four, so each plane still shows most of the text.
@dataclasses.dataclass(frozen=True)
class StaffPalette:
    outline: RGB
    light: RGB
    shade: RGB
    planes: tuple[RGB, RGB, RGB, RGB]  # entries 7, 11, 13 and 14


WHITE = (240, 240, 240)
STAFF_FIRST = StaffPalette(
    (0, 0, 176),
    (240, 208, 192),
    (208, 192, 160),
    ((240, 64, 64), (176, 160, 96), (208, 192, 160), (240, 208, 192)),
)
STAFF_SECOND = StaffPalette(
    (160, 0, 0),
    (208, 208, 224),
    (176, 176, 208),
    ((240, 64, 64), (144, 144, 192), (176, 176, 208), (208, 208, 224)),
)


@dataclasses.dataclass(frozen=True)
class StaffLine:
    at: tuple[int, int]  # the left end of the baseline
    text: str
    face: pathlib.Path
    size: int


@dataclasses.dataclass(frozen=True)
class StaffName:
    size: tuple[int, int]
    shadow_height: int
    shadow_opaque: bool  # a shadow without alpha, cleared with black
    palette: StaffPalette
    lines: tuple[StaffLine, ...]


STAFF = {
    "SFF1": StaffName(
        (256, 72),
        71,
        True,
        STAFF_FIRST,
        (
            StaffLine((6, 40), TITLE, SERIF_BOLD_ITALIC, 28),
            StaffLine((70, 64), "~Lotus Land Story", SERIF_BOLD_ITALIC, 22),
        ),
    ),
    "SFF3": StaffName(
        (320, 37),
        36,
        False,
        STAFF_FIRST,
        (StaffLine((4, 28), "ZUN (Junya Ota)", SERIF_BOLD, 32),),
    ),
    "SFF5": StaffName(
        (512, 32),
        32,
        False,
        STAFF_SECOND,
        (StaffLine((4, 25), "Tokyo Denki Univ. Amusement Makers", SERIF_BOLD, 26),),
    ),
    "SFF6": StaffName(
        (448, 32),
        32,
        False,
        STAFF_SECOND,
        (StaffLine((4, 25), "P.M.D by M.Kajihara(KAJA)", SERIF_BOLD_ITALIC, 26),),
    ),
    "SFF9": StaffName(
        (128, 32),
        32,
        True,
        STAFF_SECOND,
        (StaffLine((12, 26), "Kaoru", SERIF_BOLD_ITALIC, 28),),
    ),
}


def staff_mask(name: StaffName, height: int, outline: bool) -> Image.Image:
    """Returns the text of name as a one bit mask, outline included."""
    mask = Image.new("1", (name.size[0], height), 0)
    pen = ImageDraw.Draw(mask)
    pen.fontmode = "1"
    reach = (-1, 0, 1) if outline else (0,)
    for line in name.lines:
        face = font(line.face, line.size)
        for dx in reach:
            for dy in reach:
                at = (line.at[0] + dx, line.at[1] + dy)
                pen.text(at, line.text, font=face, fill=1, anchor="ls")
    return mask


def staff_name(name: StaffName) -> Canvas:
    canvas = Canvas(*name.size)
    canvas.image.paste(
        name.palette.outline + (255,), (0, 0), staff_mask(name, name.size[1], True)
    )
    for line in name.lines:
        bands = [WHITE, WHITE, name.palette.light, name.palette.shade]
        canvas.gradient_text(
            line.at, line.text, font(line.face, line.size), bands, anchor="ls"
        )
    return canvas


def staff_shadow(name: StaffName) -> Canvas:
    canvas = Canvas(name.size[0], name.shadow_height)
    if name.shadow_opaque:
        canvas.fill((0, 0, *canvas.image.size), (0, 0, 0))
    mask = staff_mask(name, name.shadow_height, True)
    for y in range(mask.height):
        for x in range(mask.width):
            if mask.getpixel((x, y)):
                color = name.palette.planes[(x & 1) + (y & 1) * 2]
                canvas.image.putpixel((x, y), color + (255,))
    return canvas


for _name, _staff in STAFF.items():
    PICTURES[_name] = functools.partial(staff_name, _staff)
    PICTURES[_name + "B"] = functools.partial(staff_shadow, _staff)


# The ending pictures, op/ED*.PI: the Japanese written on them gets a
# fill like the paper or sky around it, then handwritten English.
GREEN = (96, 224, 96)
DARK_GREEN = (0, 160, 0)
LAVENDER = (192, 192, 240)
CREAM = (240, 224, 192)
PALE = (240, 240, 240)
PINK = (240, 192, 208)
LEMON = (240, 240, 80)
RED = (240, 64, 64)
DARK_RED = (160, 0, 0)
VIOLET = (144, 0, 144)
MAUVE = (208, 96, 208)
BLACK = (0, 0, 0)


def hand(size: int) -> ImageFont.FreeTypeFont:
    return font(font_file("Caveat", "Bold"), size)


def arrow(canvas: Canvas, tail: tuple[int, int], head: tuple[int, int]) -> None:
    """Draws a hand-drawn arrow, its barbs a quarter of its length."""
    dx, dy = head[0] - tail[0], head[1] - tail[1]
    left = (head[0] - (dx - dy) // 3, head[1] - (dy + dx) // 3)
    right = (head[0] - (dx + dy) // 3, head[1] - (dy - dx) // 3)
    canvas.line([tail, head], BLACK)
    canvas.line([left, head, right], BLACK)


def box(left: int, top: int, right: int, bottom: int) -> list[tuple[int, int]]:
    return [(left, top), (right - 1, top), (right - 1, bottom - 1), (left, bottom - 1)]


def steady(*weights: float) -> Callable[[int], list[float]]:
    """Weighs the colors of a noise fill alike on every row."""
    return lambda _: list(weights)


def logo(background: RGB) -> Canvas:
    """The game's title at the bottom right of op/ED01.PI and op/ED13.PI."""
    canvas = Canvas(640, 400)
    canvas.fill((434, 337, 622, 376), background)
    face = font(SERIF_BOLD_ITALIC, 20)
    canvas.text((527, 359), TITLE, face, (16, 16, 208), anchor="mm")
    canvas.text((525, 357), TITLE, face, LAVENDER, anchor="mm")
    return canvas


@picture("ED01")
def ending_logo_green() -> Canvas:
    return logo(DARK_GREEN)


@picture("ED13")
def ending_logo_night() -> Canvas:
    return logo(BLACK)


@picture("ED03")
def ending_wrecked_shrine() -> Canvas:
    canvas = Canvas(640, 400)
    canvas.fill((138, 44, 238, 90), GREEN)
    canvas.line([(208, 44), (209, 50), (211, 56), (212, 59)], BLACK)  # the smoke
    canvas.line([(218, 44), (221, 48), (224, 54), (224, 58)], BLACK)
    canvas.text((142, 44), "The wrecked\nshrine...", hand(17), BLACK, spacing=0)
    canvas.fill((120, 204, 178, 234), LAVENDER)
    canvas.text((124, 204), "Grooo", hand(22), BLACK)
    canvas.fill((240, 258, 320, 298), LAVENDER)
    canvas.text((244, 258), "where the\nshrine was", hand(16), BLACK, spacing=0)
    return canvas


SIGN_CENTER = (180, 333)
SIGN_ANGLE = 12.5
SIGN_SIZE = (156, 70)
SIGN_SHADOW = [(527, 270), (543, 300), (558, 304), (480, 392), (640, 392), (640, 270)]


def sign_layer() -> Image.Image:
    """The card on Reimu's door, upright, before it is turned."""
    layer = Canvas(*SIGN_SIZE)
    layer.fill((0, 0, *SIGN_SIZE), PINK)
    layer.text((8, 4), "Reimu Hakurei's room", hand(20), BLACK)
    layer.text((8, 26), "Currently:", hand(17), BLACK)
    layer.text((40, 42), "sleeping", hand(22), BLACK)
    layer.text((118, 50), "\u2665", font(SYMBOLS, 15), RED)
    return layer.image


@picture("ED08")
def ending_door_sign() -> Canvas:
    canvas = Canvas(640, 400)
    canvas.fill((2, 208, 96, 250), DARK_RED)
    canvas.text(
        (4, 207), "Is this really\ninside the shrine?", hand(16), BLACK, spacing=0
    )
    layer = sign_layer()
    canvas.rotated(SIGN_CENTER, layer, SIGN_ANGLE)
    shadow = Canvas(640, 400)
    shadow.rotated((SIGN_CENTER[0] + 320, SIGN_CENTER[1]), layer, SIGN_ANGLE)
    shade = Image.new("1", (640, 400), 0)
    ImageDraw.Draw(shade).polygon(SIGN_SHADOW, fill=1)
    shaded = {PINK + (255,): MAUVE + (255,), RED + (255,): DARK_RED + (255,)}
    for y in range(400):
        for x in range(320, 640):
            color = shadow.image.getpixel((x, y))
            if shade.getpixel((x, y)) and color in shaded:
                shadow.image.putpixel((x, y), shaded[color])
    canvas.image.alpha_composite(shadow.image)
    return canvas


def night(y: int) -> list[float]:
    """The black dots of op/ED10.PI's sky, thinning out downwards."""
    dark = max(0.0, min(0.35, (392 - y) / 220))
    return [1 - dark, dark]


@picture("ED10")
def ending_scream() -> Canvas:
    canvas = Canvas(640, 400)
    area = [(497, 304), (634, 304), (634, 396), (490, 396), (490, 322), (497, 314)]
    canvas.noise(area, [VIOLET, BLACK], night, 10)
    layer = Canvas(150, 64)
    layer.text((4, 0), "Kyaa~!", hand(44), LEMON, stroke=1)
    canvas.rotated((562, 350), layer.image, -22)
    return canvas


@picture("ED12")
def ending_laugh() -> Canvas:
    canvas = Canvas(640, 400)
    canvas.noise(box(394, 226, 472, 250), [CREAM, PALE], steady(1, 1), 12)
    canvas.text((398, 224), "Ahaha", hand(20), BLACK)
    canvas.text((448, 230), "\u266a", font(SYMBOLS, 13), BLACK)
    return canvas


@picture("ED14")
def ending_last_boss() -> Canvas:
    canvas = Canvas(640, 400)
    paper = [CREAM, PALE, PINK]
    canvas.noise(box(526, 316, 628, 341), paper, steady(5, 4, 1), 14)
    canvas.line([(524, 320), (551, 343)], PINK)
    canvas.line([(566, 321), (582, 318), (600, 312)], PINK)
    arrow(canvas, (544, 327), (530, 327))
    canvas.text((548, 316), "last boss", hand(17), BLACK)
    canvas.text((610, 322), "\u266a", font(SYMBOLS, 12), BLACK)
    return canvas


@picture("ED15")
def ending_best_clothes() -> Canvas:
    canvas = Canvas(640, 400)
    paper = [PALE, CREAM, PINK]
    canvas.noise(box(218, 36, 306, 78), paper, steady(5, 4, 1), 15)
    arrow(canvas, (232, 58), (222, 68))
    canvas.text((234, 36), "her Sunday\n  best", hand(17), BLACK, spacing=0)
    canvas.noise(box(544, 42, 610, 68), [PALE, LEMON], steady(3, 1), 16)
    arrow(canvas, (562, 54), (548, 54))
    canvas.text((566, 42), "Same", hand(18), BLACK)
    return canvas


# The pictures that get an image, by their path in the game's data, with
# the pieces drawn here that go on each.
FILES = {
    "op/OP1.PI": pc98_images.DataFile(640, 400, False, [("OP1", 0, 0)]),
    "op/OP0B.PI": pc98_images.DataFile(640, 108, False, [("OP0B", 0, 0)]),
    "op/OP1B.PI": pc98_images.DataFile(640, 108, False, [("OP1B", 0, 0)]),
    "op/OP2B.PI": pc98_images.DataFile(640, 108, False, [("OP2B", 0, 0)]),
    "op/OP3B.PI": pc98_images.DataFile(640, 108, False, [("OP3B", 0, 0)]),
    "op/OP4B.PI": pc98_images.DataFile(640, 108, False, [("OP4B", 0, 0)]),
    "op/OP5B.PI": pc98_images.DataFile(640, 108, False, [("OP5B", 0, 0)]),
    "op/MS.PI": pc98_images.DataFile(640, 400, False, [("MS", 0, 0)]),
    "main/EYE0.CDG": pc98_images.DataFile(384, 176, False, [("EYE0", 0, 0)]),
    "main/EYE1.CDG": pc98_images.DataFile(384, 176, False, [("EYE1", 0, 0)]),
    "main/EYE2.CDG": pc98_images.DataFile(384, 176, False, [("EYE2", 0, 0)]),
    "main/EYE3.CDG": pc98_images.DataFile(384, 176, False, [("EYE3", 0, 0)]),
    "main/EYE4.CDG": pc98_images.DataFile(384, 176, False, [("EYE4", 0, 0)]),
    "main/GAMEFT.BFT": pc98_images.DataFile(4096, 16, True, [
        ("GAMEFT_reimu", 3488, 0),
        ("GAMEFT_marks", 3680, 0),
        ("GAMEFT_pause", 3840, 0),
    ]),
    "op/GAMEFT.BFT": pc98_images.DataFile(4096, 16, True, [
        ("GAMEFT_reimu", 3488, 0),
        ("GAMEFT_marks", 3680, 0),
    ]),
    "op/SFF1.CDG": pc98_images.DataFile(256, 72, True, [("SFF1", 0, 0)]),
    "op/SFF1B.CDG": pc98_images.DataFile(256, 71, False, [("SFF1B", 0, 0)]),
    "op/SFF3.CDG": pc98_images.DataFile(320, 37, True, [("SFF3", 0, 0)]),
    "op/SFF3B.CDG": pc98_images.DataFile(320, 36, True, [("SFF3B", 0, 0)]),
    "op/SFF5.CDG": pc98_images.DataFile(512, 32, True, [("SFF5", 0, 0)]),
    "op/SFF5B.CDG": pc98_images.DataFile(512, 32, True, [("SFF5B", 0, 0)]),
    "op/SFF6.CDG": pc98_images.DataFile(448, 32, True, [("SFF6", 0, 0)]),
    "op/SFF6B.CDG": pc98_images.DataFile(448, 32, True, [("SFF6B", 0, 0)]),
    "op/SFF9.CDG": pc98_images.DataFile(128, 32, True, [("SFF9", 0, 0)]),
    "op/SFF9B.CDG": pc98_images.DataFile(128, 32, False, [("SFF9B", 0, 0)]),
    "op/ED01.PI": pc98_images.DataFile(640, 400, False, [("ED01", 0, 0)]),
    "op/ED03.PI": pc98_images.DataFile(640, 400, False, [("ED03", 0, 0)]),
    "op/ED08.PI": pc98_images.DataFile(640, 400, False, [("ED08", 0, 0)]),
    "op/ED10.PI": pc98_images.DataFile(640, 400, False, [("ED10", 0, 0)]),
    "op/ED12.PI": pc98_images.DataFile(640, 400, False, [("ED12", 0, 0)]),
    "op/ED13.PI": pc98_images.DataFile(640, 400, False, [("ED13", 0, 0)]),
    "op/ED14.PI": pc98_images.DataFile(640, 400, False, [("ED14", 0, 0)]),
    "op/ED15.PI": pc98_images.DataFile(640, 400, False, [("ED15", 0, 0)]),
}


def main() -> None:
    pc98_images.main(FOLDER, FILES, lambda: {name: draw().image for name, draw in PICTURES.items()})


if __name__ == "__main__":
    main()
