"""The falling green glyphs of the film "The Matrix".

The trick: nothing falls. Every glyph stays in its cell, only the light moves. A cell lives through
a story: a white flash, bright green, a slow fade, darkness, and then the next flash. All cells of
a column live through the same story, each a moment after the cell above it, and the eye sees a
drop that runs down. So the light of a cell is one lookup: the place in the story is the distance
its column has run, minus the row of the cell.

Every glyph is prepared in every brightness at the start; a frame is a mosaic of these tiles. Two
such rains, large glyphs in front of small dim ones, give the depth.

matrix_glyphs.png holds the glyphs in one row, 32 x 32 pixels each, and may be made longer: katakana
mirrored as in the film, digits, signs. They are drawn with the font M PLUS 1 ExtraBold, under the
SIL Open Font License 1.1, which leaves what is made with the font free.
"""
import pathlib

import numpy
from PIL import Image, ImageFilter

from savers.options import Color, One, Range
from savers.pixels import SIZE, palette

GLYPHS = pathlib.Path(__file__).with_name("matrix_glyphs.png")

# The two rains.
#   cell         width and height in pixels, all four must divide 240
#   glyph        width and height in its cell: the columns need gaps, or they read as lines of text
#   brightest    the number of the colour of a flash, see _colours()
#   speed        cells a second, on average: of the slowest column and of the fastest
#   drop, pause  cells: the shortest and the longest
NEAR = dict(brightest=190, speed=(7, 9.5), drop=(8, 19), pause=(4, 16))
FAR = dict(brightest=100, speed=(5, 7.5), drop=(8, 24), pause=(2, 9))
SIZES = {
    "normal": (dict(cell=(20, 16), glyph=(16, 16)), dict(cell=(10, 12), glyph=(10, 12))),
    "large": (dict(cell=(30, 24), glyph=(24, 24)), dict(cell=(15, 15), glyph=(13, 15))),
    "small": (dict(cell=(15, 12), glyph=(12, 12)), dict(cell=(8, 8), glyph=(8, 8))),
}

SWING = 3              # cells a second: each column speeds up and slows down by this much; more
                       # than the slowest speed would make the rain run up
SWING_TIME = (20, 50)  # seconds, for once faster and slower: the shortest and the longest
CHANGES = 0.25         # how often a cell changes its glyph, times a second, on average

STORY = 300  # cells: the length of the story of a column, about 13 drops
STEPS = 16   # moments of the story for each cell: more make the fading smoother

HALO = 0.35         # how bright the soft edge around a glyph is, 0 to 1
HALO_RADIUS = 1.6   # pixels
GLOW = 65           # the number of the colour a flash throws on the cells around it
COVERS = 70         # a near glyph this bright (0 to 255) hides the far ones behind it
RIM = (95, 120)     # pixels from the centre: from here to here the rain sinks into the dark
RIM_LIGHT = 0.15    # what is left of the light at the very edge, 0 to 1

TINTS = {"green": (5, 240, 65), "amber": (255, 160, 0), "red": (255, 30, 25), "violet": (165, 70, 255),
         "blue": (0, 130, 255), "white": (200, 215, 220)}


class Matrix:
    TITLE = "Matrix"
    OPTIONS = (
        Color("color", "Color", {name: (name.capitalize(), "#%02x%02x%02x" % tint) for name, tint in TINTS.items()}),
        One("size", "Symbols", {"small": "Small", "normal": "Normal", "large": "Large"}, "normal"),
        Range("speed", "Speed"),
    )
    FPS = 30

    def __init__(self, color="green", size="normal", speed=100):
        chance = numpy.random.default_rng()
        near, far = SIZES[size]
        self._near = _Rain(chance, **near, **NEAR)
        self._far = _Rain(chance, **far, **FAR)
        self._colours = _colours(TINTS[color])
        self._speed = speed / 100
        # For each far cell the near cell that is in front of it.
        self._in_front = self._near.cell_at(self._far.x, self._far.y)

    def frame(self, seconds):
        seconds *= self._speed
        near = self._near.light(seconds)
        # A far glyph behind a bright near one would only make both hard to read.
        gap = numpy.interp(near[self._in_front], (0, COVERS), (1, 0))
        far = self._far.light(seconds) * gap
        picture = numpy.maximum(self._near.draw(near, seconds), self._far.draw(far, seconds))
        return self._colours.take(picture + _glow(near))


class _Rain:
    """A grid of cells of one size. `light` tells how bright each cell is, `draw` paints them."""

    def __init__(self, chance, cell, glyph, brightest, speed, drop, pause):
        self.width, self.height = cell
        self.row = numpy.arange(SIZE // self.height)[:, None]  # upright: with `column` it makes a grid
        self.column = numpy.arange(SIZE // self.width)
        self.x, self.y = (self.column + .5) * self.width, (self.row + .5) * self.height  # the centres
        self.rim = _dim_at_the_rim(self.x, self.y)

        self.stories = numpy.stack([_story(chance, drop, pause) for _ in self.column])
        self.speed = chance.uniform(*speed, len(self.column))
        self.rhythm = 2 * numpy.pi / chance.uniform(*SWING_TIME, len(self.column))  # radians a second
        self.phase = chance.uniform(0, 2 * numpy.pi, len(self.column))

        self.tiles = _tiles(cell, glyph, brightest)
        self.glyphs = chance.integers(self.tiles.shape[1], size=1000)
        self.first = chance.uniform(0, len(self.glyphs), self.rim.shape)
        self.changes = chance.exponential(CHANGES, self.rim.shape)

    def cell_at(self, x, y):
        return (y // self.height).astype(int), (x // self.width).astype(int)

    def light(self, seconds):
        """The brightness of every cell, 0 to 255."""
        # At the start the rain has not reached the lower rows: they wait at the dark first moment.
        since_reached = numpy.maximum(self._run(seconds) - self.row, 0)
        moment = (since_reached * STEPS).astype(numpy.int64) % (STORY * STEPS)
        return self.stories[self.column, moment] * self.rim

    def _run(self, seconds):
        """How many cells each column has run. Its speed swings, or the same column would be the
        fastest all day."""
        # At any moment the speed is speed + SWING * cos(rhythm * seconds + phase). Added up since 0:
        swung = numpy.sin(self.rhythm * seconds + self.phase) - numpy.sin(self.phase)
        return self.speed * seconds + SWING / self.rhythm * swung

    def draw(self, light, seconds):
        """Every cell walks through the same long list of glyphs, from its own place, at its own pace."""
        place = (self.first + self.changes * seconds).astype(numpy.int64) % len(self.glyphs)
        mosaic = self.tiles[light.astype(numpy.uint8), self.glyphs[place]]
        # From (row, column, y, x) to (row, y, column, x): that is the order of pixels in a picture.
        return mosaic.swapaxes(1, 2).reshape(SIZE, SIZE)


def _colours(tint):
    """The number of a colour is an amount of light, so light can be added: a flash and its glow make
    190 + 65 = 255. More would not fit into 8 bits. The more light, the closer to white."""
    def dark(share):
        return [share * part for part in tint]

    def pale(share):
        return [part + share * (255 - part) for part in tint]

    return palette((0, (0, 0, 0)), (50, dark(.25)), (90, dark(.6)), (135, tint),
                   (165, pale(.38)), (200, pale(.78)), (255, pale(.96)))


def _story(chance, drop, pause):
    """The brightness of a cell from moment to moment: darkness, a drop, darkness, a drop..."""
    story = numpy.zeros(STORY * STEPS, numpy.float32)
    now = int(chance.uniform(0, pause[1]) * STEPS)  # the first columns start at once
    while now < len(story) - drop[1] * STEPS:
        light = _drop(chance.uniform(*drop)) * chance.uniform(.7, 1)  # some drops are weaker
        story[now:now + len(light)] = light
        now += len(light) + int(chance.uniform(*pause) * STEPS)
    return story


def _drop(length):
    """One drop as a cell sees it pass: the flash lasts one cell, the rest is the tail."""
    #        dark, flash, still, bright green, the end of the bright part, dark
    passed = 0, .3, 1, 1.5, length * .55, length
    light = 0, 255, 255, 190, 150, 0
    return numpy.interp(numpy.arange(int(length * STEPS)) / STEPS, passed, light)


def _tiles(cell, glyph, brightest):
    """All glyphs in all brightnesses: an array of (brightness, glyph, y, x)."""
    with Image.open(GLYPHS) as strip:
        side = strip.height  # the glyphs in the file are square
        glyphs = [_tile(strip.crop((left, 0, left + side, side)), cell, glyph)
                  for left in range(0, strip.width, side)]
    light = numpy.linspace(0, brightest / 255, 256, dtype=numpy.float32)
    return (light[:, None, None, None] * numpy.stack(glyphs)).astype(numpy.uint8)


def _tile(drawing, cell, glyph):
    """One glyph in the middle of its cell, with the soft edge of something that shines."""
    tile = Image.new("L", cell)
    tile.paste(drawing.resize(glyph, Image.LANCZOS), ((cell[0] - glyph[0]) // 2, (cell[1] - glyph[1]) // 2))
    halo = numpy.asarray(tile.filter(ImageFilter.GaussianBlur(HALO_RADIUS))) * HALO
    return numpy.maximum(tile, halo)


def _glow(light):
    """The flashes light up their surroundings: one pixel for each cell, enlarged, is already soft."""
    strength = GLOW * (light / 255) ** 2.5  # the power leaves little for anything but a flash
    small = Image.fromarray(strength.astype(numpy.uint8))
    return numpy.asarray(small.resize((SIZE, SIZE), Image.BILINEAR))


def _dim_at_the_rim(x, y):
    """The panel is round. Glyphs cut by its edge would look like a mistake, so they sink into the dark."""
    from_centre = numpy.hypot(x - SIZE / 2, y - SIZE / 2)
    return numpy.interp(from_centre, RIM, (1, RIM_LIGHT))
