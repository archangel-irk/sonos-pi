"""Bring the pictures of the two kinds of nixie tubes into the files for nixie.py, once.

    python3 -m savers.make_nixie /root/sonosc-lamps

That folder is not in this repository. Two long scripts have calculated the pictures in it, ray by
ray: tubes of clear glass (a) and tubes with a mesh in front of the digits (b). Here they only get the
same size and the same units, and the window that b mirrors in its glass becomes a part of the picture.
"""
import pathlib
import sys

import numpy
from PIL import Image

from savers.nixie import BRIGHTEST, CLEAR, LEFT, MESH, TOP, WIDTH
from savers.pixels import SIZE

# The window behind you: how much light comes from there, by the direction in degrees. It has two
# panes, and on the right a wall sends a little back.
WINDOW = ((-138, 0), (-130, 1), (-118, 1), (-111, .08), (-107, .08), (-100, 1), (-89, 1), (-81, 0),
          (100, 0), (118, .12), (126, .12), (142, 0))
WINDOW_COLOUR = .30, .37, .47


def clear_glass(folder):
    """Return the room, the dots, and for each tube a list of its digits. Here the light of the digits is
    one number for each pixel, and the tint tells its colour."""
    room, tint = _read(folder / "nixie_room.png") ** 4, _read(folder / "nixie_tint.png") ** 4
    sheet = 100 * _read(folder / "nixie_light.png") ** 4

    def photo(row, column, left):
        tile = sheet[row * 212:(row + 1) * 212, column * 120:(column + 1) * 120]
        return _on_the_panel(tile[:, :, None] * tint[28:, left:left + 120], 28, left)

    return room, photo(4, 0, 60), [[photo(tube, digit, left) for digit in range(10)]
                                   for tube, left in enumerate((0, 28, 92, 120))]


def behind_a_mesh(folder):
    """The same for the other tubes."""
    sheet, room, dots = (4 * _read(folder / name) ** 2
                         for name in ("nixie_digits.webp", "nixie_dark.png", "nixie_dots.png"))
    strength, direction, _ = _read(folder / "nixie_mirror.png").transpose(2, 0, 1)
    window = strength * numpy.interp(direction * 360 - 180, *zip(*WINDOW))
    return room + window[:, :, None] * WINDOW_COLOUR, dots, [
        [_on_the_panel(sheet[tube * 240:(tube + 1) * 240, digit * 112:(digit + 1) * 112], 0, left)
         for digit in range(10)] for tube, left in enumerate((0, 28, 99, 128))]


def _read(path):
    with Image.open(path) as image:
        return numpy.asarray(image) / 255


def _on_the_panel(tile, top, left):
    whole = numpy.zeros((SIZE, SIZE, 3))
    whole[top:top + tile.shape[0], left:left + tile.shape[1]] = tile
    return whole


def save(file, room, dots, tubes):
    rows = [numpy.hstack([photo[:, left:left + WIDTH] for photo in digits]) for left, digits in zip(LEFT, tubes)]
    rows.append(numpy.hstack([room, dots, numpy.zeros((SIZE, 10 * WIDTH - 2 * SIZE, 3))]))
    roots = numpy.sqrt(numpy.vstack([row[TOP:] for row in rows]) / BRIGHTEST).clip(0, 1)
    Image.fromarray(numpy.round(255 * roots).astype(numpy.uint8)).save(file, lossless=True, quality=100, method=6)


if __name__ == "__main__":
    kept = pathlib.Path(sys.argv[1])
    save(CLEAR, *clear_glass(kept / "a"))
    save(MESH, *behind_a_mesh(kept / "b"))
