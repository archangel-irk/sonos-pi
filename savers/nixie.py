"""A clock of four nixie tubes: glowing wire digits behind glass, HH:MM.

A nixie tube holds ten wires, bent into the digits 0 to 9, one behind the other. The one with
current on it glows. Nothing is drawn while the clock runs, all the pictures are ready before:

* the glass: the tubes and the wires that are off. It is cold and never changes.
* the light: for each digit how strongly every pixel of a tube glows, 0 to 255, together with the
  reflection in the table below. A frame copies the right digit into each tube, now a little brighter,
  now a little darker: that is the flicker.

At the end one table turns the two numbers of a pixel, its glass and its light, into a colour.
"""
import math
import time

import numpy
from PIL import Image, ImageDraw, ImageFilter

from savers.pixels import SIZE, pack

# Times are in seconds.
WARM_UP = 0.8                        # after the start, until the light is at its full strength
ROLL_SECONDS = (1.5, 1.9, 2.3, 2.7)  # on a new minute, one tube after the other comes to rest
AFTERGLOW = (0, 0.04, 0.08)          # a tube shows the mean of now and of these seconds ago
FLICKER = 0.05                       # how far the brightness goes down, 0.05 is five percent
FLICKER_WAVES = (9.1, 16.3, 29.7)    # how fast: three waves that are never in step look random

# Sizes are in pixels. Each tube stands in a room of its own: a strip of the panel, ROOM wide. Down to
# the TABLE is the tube, below is its reflection.
TABLE = 181
ROOM = 50
ROOMS_LEFT = (13, 63, 127, 177)
DOTS_ROOM, DOTS_LEFT = 20, 110  # the strip between the two pairs
WIRE = 4                        # how thick a lit wire is
SMOOTH = 4                      # drawn this many times larger, then shrunk: that softens the edges

# A wire is bent around pegs: (x, y) is a sharp corner, (x, y, r) a round one that begins r before the
# peg. The pegs of the digits, 0 to 9, stand on a grid of 10 by 22 steps.
DIGITS_AT, STEP = (10.7, 87), (2.85, 3.3)
DIGITS = (
    [[(5, 0), (10, 0, 5), (10, 22, 5), (0, 22, 5), (0, 0, 5), (5, 0)]],
    [[(2, 4), (5.5, 0), (5.5, 22)]],
    [[(0, 5), (0, 0, 5), (10, 0, 5), (10, 9, 4), (0, 18, 3), (0, 22), (10, 22)]],
    [[(0, 5), (0, 0, 5), (10, 0, 5), (10, 10, 5), (4, 10)],
     [(5, 10), (10.5, 10, 5), (10.5, 22, 5), (0, 22, 5), (0, 17)]],
    [[(8, 22), (8, 0), (0, 17), (10.5, 17)]],
    [[(10, 0), (0, 0), (0, 11), (1, 8.5, 1.5), (10.5, 8.5, 5), (10.5, 22, 5), (0, 22, 5), (0, 17)]],
    [[(10, 5), (10, 0, 5), (0, 0, 5), (0, 22, 5), (10, 22, 5), (10, 9, 5), (0, 9, 5), (0, 14)]],
    [[(0, 0), (10, 0), (3.5, 22)]],
    [[(5, 0), (9.7, 0, 4.7), (9.7, 10, 4.7), (.3, 10, 4.7), (.3, 0, 4.7), (5, 0)],
     [(5, 10), (10.3, 10, 5), (10.3, 22, 5), (-.3, 22, 5), (-.3, 10, 5), (5, 10)]],
    [[(0, 17), (0, 22, 5), (10, 22, 5), (10, 0, 5), (0, 0, 5), (0, 13, 5), (10, 13, 5), (10, 8)]],
)
UNLIT = (45, 30, 18, 22, 40, 14, 26, 20, 50, 34)  # brightness of 0 to 9 when off: less for those behind
DOTS = [[(10, 104)], [(10, 142)]]                 # a wire of one point is a dot

# The glass is drawn in the same way. A line of one pixel looks sharp only in the middle of a pixel,
# hence the halves.
FOOT = 174.5
OUTLINE = [(24.5, FOOT), (3.5, FOOT, 3), (3.5, 47.5, 21), (45.5, 47.5, 21), (45.5, FOOT, 3), (24.5, FOOT)]
GLASS = (  # brightness, thickness, wires
    (75, 1, [OUTLINE]),
    (90, 1, [[(21.5, 47), (21.5, 43.5, 3), (27.5, 43.5, 3), (27.5, 47)]]),     # the tip where it was sealed
    (190, 1.6, [[(8, 63), (10, 55, 6), (18, 52)]]),                            # a window is reflected
    (170, 1, [[(6.5, 85), (6.5, 150)]]),
    (45, 2, [[(12, 77), (37, 77)], [(12, 167), (37, 167)]]),                   # the discs that hold the wires
    (70, 1, [[(x + .5, FOOT), (x + .5, FOOT + 6)] for x in range(9, 42, 5)]),  # the pins
)

GLASS_COLOUR = (170, 225, 205)
# The colour for a light of 0 to 255, it flows from stop to stop.
GLOW = ((0, (0, 0, 0)), (30, (40, 5, 0)), (90, (150, 36, 0)), (150, (245, 100, 8)),
        (205, (255, 175, 45)), (255, (255, 232, 140)))


class Nixie:
    TITLE = "Nixie clock"
    OPTIONS = ()
    FPS = 30

    def __init__(self, now=time.localtime):
        """now: returns the time to show, a test can put its own here."""
        self.now = now
        self.shown = self.before = (0, 0, 0, 0)
        self.rolling_since = 0
        self.digits = [_tube_light(_digit_wires(digit)) for digit in DIGITS]
        self.dots = _with_reflection(_light(DOTS, 6, DOTS_ROOM))
        self.light = numpy.zeros((SIZE, SIZE), numpy.uint8)
        self.glass = _glass()
        self.colours = _colours()

    def frame(self, seconds):
        self._read_clock(seconds)
        power = min(seconds / WARM_UP, 1)
        for tube, left in enumerate(ROOMS_LEFT):
            light = sum(self.digits[self._digit(tube, seconds - ago)] for ago in AFTERGLOW)
            brightness = power * _flicker(tube, seconds) / len(AFTERGLOW)
            self.light[:, left:left + ROOM] = light * brightness
        breath = 0.65 - 0.35 * math.cos(2 * math.pi * (seconds % 1))
        self.light[:, DOTS_LEFT:DOTS_LEFT + DOTS_ROOM] = self.dots * (power * breath)
        return self.colours.take(self.glass + self.light)

    def _read_clock(self, seconds):
        now = self.now()
        digits = (*divmod(now.tm_hour, 10), *divmod(now.tm_min, 10))
        if digits != self.shown:
            self.before, self.shown, self.rolling_since = self.shown, digits, seconds

    def _digit(self, tube, seconds):
        """The digit that is lit. On a new minute a tube runs through all ten, slower and slower.

        Real clocks do that too: a wire that is never lit gets dirty, and one day it stays dark.
        """
        done = min(max((seconds - self.rolling_since) / ROLL_SECONDS[tube], 0), 1)
        slowing_down = 1 - (1 - done) ** 2  # also from 0 to 1, but fast first
        steps = 10 + (self.shown[tube] - self.before[tube]) % 10
        return (self.before[tube] + int(steps * slowing_down)) % 10


def _flicker(tube, seconds):
    """The brightness of a tube, from 1 - FLICKER to 1. The tubes are 10 seconds apart in the waves."""
    waves = [math.sin(speed * (seconds + 10 * tube)) for speed in FLICKER_WAVES]
    return 1 - FLICKER * (1 + sum(waves) / len(waves)) / 2


def _tube_light(wires):
    """The light of a tube that shows this digit. The gas is behind the glass, so all the light is too."""
    digit = _light(wires, WIRE, ROOM)
    haze = 0.6 * _blur(_draw(wires, WIRE, ROOM), 13)
    above_foot = FOOT - 0.5 - numpy.arange(TABLE)[:, None]
    red_foot = 110 * numpy.exp(-above_foot / 4.5)  # every 4.5 pixels higher about a third is left
    inside = _draw([_bend(OUTLINE)], 1, ROOM, filled=True) / 255
    return _with_reflection((digit + haze + red_foot) * inside)


def _light(wires, thickness, width):
    """A hot core, the wire around it and the gas that glows close to the wire."""
    core, wire = _draw(wires, thickness / 2, width), _draw(wires, thickness, width)
    return 0.35 * core + 0.45 * wire + 0.45 * _blur(wire, 2.5) + 0.5 * _blur(wire, 4)


def _with_reflection(light):
    """Add the table: polished, but no mirror. What stands on it is seen upside down, blurred and fading."""
    light = light.clip(0, 255)
    rows = SIZE - TABLE
    fading = numpy.linspace(0.4, 0, rows)[:, None]
    reflection = _blur(numpy.flipud(light)[:rows], 2) * fading
    return numpy.concatenate((light, reflection)).astype(numpy.float32)


def _glass():
    """The part of the picture that never changes, as numbers of rows in the table of colours: 5 bits for
    the glass, 2 for the dither, and 8 bits that are still empty: each frame puts its light there."""
    pieces = [bright / 255 * _draw(map(_bend, wires), thickness, ROOM) for bright, thickness, wires in GLASS]
    pieces += [bright / 255 * _draw(_digit_wires(digit), 2, ROOM) for bright, digit in zip(UNLIT, DIGITS)]
    tube = numpy.max(pieces, axis=0)
    glass = numpy.zeros((SIZE, SIZE), numpy.uint16)
    for left in ROOMS_LEFT:
        glass[:TABLE, left:left + ROOM] = tube
    dither = numpy.tile(numpy.array([[0, 2], [3, 1]], numpy.uint16), (SIZE // 2, SIZE // 2))
    return (glass >> 3) << 10 | dither << 8


def _colours():
    """The table: a colour for each glass (32), dither (4) and light (256)."""
    places, stops = zip(*GLOW)
    warm = numpy.stack([numpy.interp(range(256), places, channel) for channel in zip(*stops)], axis=-1)
    cold = numpy.arange(32)[:, None] / 31 * GLASS_COLOUR
    # The panel has only 32 reds, 8 apart, so the haze would show rings. The dither makes each of four
    # neighbours round at a different place: seen from a little distance the rings are gone.
    dither = numpy.arange(4)[:, None] / 4 * (8, 4, 8)
    return pack((cold[:, None, None] + dither[:, None] + warm).clip(0, 255)).ravel()


def _digit_wires(digit):
    return [_bend(pegs) * STEP + DIGITS_AT for pegs in digit]


def _bend(pegs):
    """The points of a wire that runs around these pegs."""
    points = []
    for number, (x, y, *radius) in enumerate(pegs):
        peg = numpy.array((x, y))
        if not radius:
            points.append(peg)
            continue
        start, end = (_towards(peg, pegs[number + side], radius[0]) for side in (-1, 1))
        # A Bezier curve: it leaves the start, is pulled to the peg and arrives at the end. How strongly
        # each of the three pulls changes along the way. The 1.41 makes a right angle a quarter of a circle.
        t = numpy.linspace(0, 1, 12)[:, None]
        a, b, c = (1 - t) ** 2, 1.41 * t * (1 - t), t ** 2
        points.extend((a * start + b * peg + c * end) / (a + b + c))
    return numpy.array(points)


def _towards(peg, other, distance):
    """The point that is so far from this peg, on the straight way to the other one."""
    way = numpy.array(other[:2]) - peg
    return peg + way * distance / numpy.hypot(*way)


def _draw(wires, thickness, width, filled=False):
    """A picture of a room with these wires in it, 0 to 255. filled: also the area they enclose."""
    image = Image.new("L", (width * SMOOTH, TABLE * SMOOTH))
    canvas = ImageDraw.Draw(image)
    radius = thickness * SMOOTH / 2
    for wire in wires:
        points = [(x * SMOOTH, y * SMOOTH) for x, y in wire]
        if filled:
            canvas.polygon(points, fill=255)
        canvas.line(points, fill=255, width=round(2 * radius), joint="curve")
        for x, y in points[0], points[-1]:  # round ends
            canvas.ellipse((x - radius, y - radius, x + radius, y + radius), fill=255)
    return numpy.asarray(image.resize((width, TABLE), Image.BOX), numpy.float32)


def _blur(picture, radius):
    image = Image.fromarray(picture.astype(numpy.uint8))
    return numpy.asarray(image.filter(ImageFilter.GaussianBlur(radius)), numpy.float32)
