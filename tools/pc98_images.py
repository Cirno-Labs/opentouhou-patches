"""Lays the drawn pieces of a PC-98 game's pictures out as the images that
the port reads, for the thNN_images.py scripts.

The port takes images/PATH.png as the image of the data file at PATH. It
covers the whole file at the file's own size; a sheet of sprites, a BFT
font or the gaiji lies left to right, one glyph or sprite after another.
A pixel under half alpha keeps the original's. Opaque #FF00FF clears the
pixel of a file that has transparency, and every other opaque pixel takes
the nearest color of the file's palette.

    main(folder, files, pieces)

writes folder/images/PATH.png for each data file named on the command
line, or for all of files.
"""

import dataclasses
import pathlib
import sys
from collections.abc import Callable

from PIL import Image

CLEAR = (0, 0, 0, 0)
MAGENTA = (255, 0, 255, 255)


@dataclasses.dataclass(frozen=True)
class DataFile:
    """A picture of the game, its size and where the pieces go on it."""

    width: int
    height: int
    # True for a BFT font, the gaiji, and a CDG sheet with an alpha plane:
    # a clear pixel of a piece clears the file's there. On a PI picture or
    # a CDG sheet without one, a clear pixel keeps the original's.
    transparent: bool
    # The pieces by name, each at its x and y; a later piece covers an
    # earlier one.
    pieces: list[tuple[str, int, int]]


def compose(file: DataFile, pieces: dict[str, Image.Image]) -> Image.Image:
    """Lays file's pieces on a clear image of the file's size."""
    out = Image.new("RGBA", (file.width, file.height), CLEAR)
    for name, x, y in file.pieces:
        piece = pieces[name].convert("RGBA")
        # Opaque pixels are pasted as they are. A clear one becomes magenta
        # where the file has transparency, and leaves the image alone
        # elsewhere.
        opaque = piece.getchannel("A").point(lambda alpha: 255 if alpha >= 128 else 0)
        if file.transparent:
            out.paste(MAGENTA, (x, y, x + piece.width, y + piece.height))
        out.paste(piece, (x, y), opaque)
    return out


def main(
    folder: pathlib.Path,
    files: dict[str, DataFile],
    pieces: Callable[[], dict[str, Image.Image]],
) -> None:
    paths = sys.argv[1:] or list(files)
    drawn = pieces()
    for path in paths:
        out = folder / "images" / f"{path}.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        compose(files[path], drawn).save(out, optimize=True)
        print(out.relative_to(folder))
