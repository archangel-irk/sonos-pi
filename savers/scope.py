"""The screen of an analogue oscilloscope: Lissajous figures and waves on a glowing glass.

A real tube has no pixels and no frames. A beam of electrons runs along the curve, the phosphor on
the glass lights up where the beam hits it, and goes on glowing for a moment. The saver does the
same. The array `phosphor` holds how brightly each pixel glows. For every frame all of it fades a
little, then the beam runs along the curve once and lights up its path again.

Nobody draws the veil behind a moving curve, or the ghost of the scene before: they are what is left
of earlier frames in `phosphor`.
"""
import math

import numpy
from PIL import Image, ImageFilter

from savers.options import Color, Many, One, Range
from savers.pixels import SIZE, palette

SCENE = 9.0        # seconds until the next curve
AFTERGLOW = 0.25   # seconds in which the phosphor loses about two thirds of its light
DARK = 0.5         # the least light, too little to see. Not 0: calculating with extremely tiny numbers is slow

# Curves are calculated in divisions, the squares of the grid, as on a real scope. (0, 0) is the centre.
DIVISION = 30      # pixels, so 8 divisions fill the screen
CENTRE = 120       # the pixel in the middle
RIM = 123 / DIVISION  # from the centre: the beam ends 3 pixels behind the edge of the round glass
FIGURE = 2.65      # from the centre to the sides of a figure. With more the circle would cut its corners

BEAM_LIGHT = 175   # in the middle of the beam. More makes it thicker and keeps it white for longer
BEAM_RADIUS = 3    # pixels from the middle of the beam to where its light ends
MARGIN = 3 + BEAM_RADIUS  # pixels around the picture, room for a beam that is just leaving the glass
HALO = [int(0.3 * light) for light in range(256)]  # how much of the light the glass scatters around the beam

# Colours by number: around GLASS it is the screen without a beam, above that the light of the beam.
GLASS = 80
GRID = 24          # how much darker the lines of the grid are, on a dark glass how much brighter
RIM_SHADE = 28     # how much darker the glass is at the rim
TINTS = {          # the glass in the middle, and in its darkest corner
    "cyan": ((20, 160, 200), (0, 40, 84)), "green": ((36, 176, 84), (0, 46, 26)),
    "amber": ((222, 136, 20), (74, 26, 0)), "red": ((212, 56, 44), (66, 0, 14)),
    "violet": ((132, 92, 222), (30, 10, 84)), "white": ((150, 160, 170), (34, 38, 46)),
}

# The way of the beam in 400 points: once around for closed figures, once across for waves.
AROUND = numpy.linspace(0, 2 * math.pi, 400, dtype=numpy.float32)
ACROSS = numpy.linspace(-RIM, RIM, 400, dtype=numpy.float32)

# A wave is a sum of sines. For each of them: how many times faster than the first, and how strong.
SQUARE = [(n, 1 / n) for n in range(1, 17, 2)]
SAWTOOTH = [(n, 0.8 / n) for n in range(1, 9)]
TRIANGLE = [(n, (-1) ** (n // 2) / n ** 2) for n in range(1, 17, 2)]


# The curves. Each returns x and y of all points, in divisions, and gets
#   time   seconds, for what moves all the time
#   share  how much of the scene is over, 0 to 1, for what grows and shrinks again
def lissajous(time, share, across, down):
    """One sine moves the beam across, another one up and down. Shifting the first turns the figure."""
    shift = _angle(1.3 * time / down)  # figures with many loops look busy, they turn more slowly
    return FIGURE * numpy.sin(across * AROUND + shift), FIGURE * numpy.sin(down * AROUND)


def flower(time, share, petals):
    """A small circle rides on a large one and draws petals, which grow and shrink again."""
    small = math.sin(math.pi * share)
    angle = (petals - 1) * AROUND - _angle(1.6 * time)
    # The minus: it rolls against the direction of the large one, so the petals point outwards.
    return (1.9 * numpy.cos(AROUND) + small * numpy.cos(angle),
            1.9 * numpy.sin(AROUND) - small * numpy.sin(angle))


def beat(time, share):
    """Two sines of nearly the same speed: they add up in one place and cancel each other in another."""
    return ACROSS, 1.2 * (numpy.sin(8.0 * ACROSS + _angle(time)) + numpy.sin(6.8 * ACROSS - _angle(0.6 * time)))


def wave(time, share, sines, drift):
    """Begin with one sine, add the others one by one, take them away again.

    drift: how many waves pass by in a second. Below 0 they go to the right.
    """
    angle = 2 * math.pi * ACROSS / 3.8 + _angle(2 * math.pi * drift * time)  # a wave is 3.8 divisions long
    complete = math.sin(math.pi * share) ** 4  # 0 at both ends of the scene, 1 in the middle
    count = 1 + (len(sines) - 1) * complete
    height = 0
    for number, (faster, strength) in enumerate(sines):
        present = min(max(count - number, 0), 1)  # the newest sine is only partly there
        height = height + present * strength * numpy.sin(faster * angle)
    return ACROSS, 2.2 * height


def _angle(radians):
    """The same angle within one turn. After a day the number would be too large to be exact."""
    return radians % (2 * math.pi)


# One after the other: its name in the options, the curve, and what it wants to know besides the time.
SCENES = [
    ("lissajous", lissajous, 2, 3), ("square", wave, SQUARE, 0.4), ("lissajous", lissajous, 1, 2),
    ("beat", beat), ("lissajous", lissajous, 3, 4), ("sawtooth", wave, SAWTOOTH, -0.3),
    ("flower", flower, 6), ("triangle", wave, TRIANGLE, 0.35), ("lissajous", lissajous, 5, 4),
]
WAVES = {"lissajous": "Lissajous", "square": "Square", "sawtooth": "Sawtooth", "triangle": "Triangle",
         "beat": "Beat", "flower": "Flower"}


class Scope:
    TITLE = "Oscilloscope"
    OPTIONS = (
        Color("color", "Color", {name: (name.capitalize(), "#%02x%02x%02x" % glass)
                                 for name, (glass, corner) in TINTS.items()}),
        One("glass", "Glass", {"bright": "Bright", "dark": "Dark"}),
        Many("waves", "Waves", WAVES),
        Range("speed", "Speed"),
    )
    FPS = 30

    def __init__(self, color="cyan", glass="bright", waves=tuple(WAVES), speed=100):
        self.colours = (_on_bright_glass if glass == "bright" else _on_dark_glass)(*TINTS[color])
        self.glass = _glass(GRID if glass == "dark" else -GRID)
        self.scenes = [scene for name, *scene in SCENES if name in waves]
        self.speed = speed / 100
        self.phosphor = numpy.full((SIZE, SIZE), DARK, numpy.float32)
        self.drawn_at = 0.0

    def frame(self, seconds):
        self.phosphor *= math.exp(-(seconds - self.drawn_at) / AFTERGLOW)
        self.drawn_at = seconds
        time = seconds * self.speed
        curve, *settings = self.scenes[int(time // SCENE) % len(self.scenes)]
        x, y = _evenly(*curve(time, time % SCENE / SCENE, *settings))
        numpy.maximum(self.phosphor, _beam(x, y), out=self.phosphor)
        light = self.phosphor.astype(numpy.uint8)
        # Together they can be more than 255. "clip" takes the last colour then: brighter than white is white.
        return self.colours.take(self.glass + light + _halo(light), mode="clip")


def _on_bright_glass(glass, corner):
    """The whole glass shines in its colour, the beam is white."""
    between = [(one + other) / 2 for one, other in zip(glass, corner)]
    return palette((0, corner), (45, between), (GLASS, glass), (110, _pale(glass, .18)),
                   (170, _pale(glass, .55)), (225, _pale(glass, .92)), (250, (255, 255, 255)))


def _on_dark_glass(glass, corner):
    """Only the beam shines in the colour, and the grid a little."""
    return palette((0, (0, 0, 0)), (GLASS, [part / 8 for part in glass]), (GLASS + GRID, [part / 3.5 for part in glass]),
                   (170, _pale(glass, .15)), (225, _pale(glass, .7)), (250, _pale(glass, .95)))


def _pale(colour, share):
    """Mix it with white. share: 0 is the colour, 1 is white."""
    return [part + share * (255 - part) for part in colour]


def _evenly(x, y):
    """The same curve with its points at equal distances. Where they crowd together it would be brighter.

    One beam radius apart, the light of neighbouring spots adds up to nearly the same everywhere.
    """
    steps = numpy.hypot(numpy.diff(x), numpy.diff(y)) * DIVISION
    length = numpy.concatenate(([0], numpy.cumsum(steps)))
    wanted = numpy.linspace(0, length[-1], int(length[-1] / BEAM_RADIUS), endpoint=False)
    return numpy.interp(wanted, length, x), numpy.interp(wanted, length, y)


def _beam(x, y):
    """The light of one run along the curve: a small round spot at every point, all added up."""
    wide = SIZE + 2 * MARGIN
    seen = numpy.hypot(x, y) < RIM
    columns, across = _bells(MARGIN + CENTRE + x[seen] * DIVISION)
    rows, down = _bells(MARGIN + CENTRE - y[seen] * DIVISION)
    # For every point a small square of pixels: their places in the picture, and how much light each gets.
    places = rows[:, :, None] * wide + columns[:, None, :]
    light = BEAM_LIGHT * down[:, :, None] * across[:, None, :]
    screen = numpy.full(wide * wide, DARK, numpy.float32)
    # Not `screen[places] += light`: where spots overlap, that would count only one of them.
    numpy.add.at(screen, places.ravel(), light.ravel())
    return numpy.minimum(screen, 255).reshape(wide, wide)[MARGIN:-MARGIN, MARGIN:-MARGIN]


def _bells(centres):
    """The pixels around each centre, and how much light they get: 1 at the centre, 0 at the radius."""
    pixels = centres.astype(int)[:, None] + numpy.arange(1 - BEAM_RADIUS, 1 + BEAM_RADIUS)
    distance = (pixels - centres[:, None]).astype(numpy.float32)
    return pixels, 0.5 + 0.5 * numpy.cos(distance * (math.pi / BEAM_RADIUS))


def _halo(light):
    """The soft glow around the light. It has no details, so a quarter of the size is enough."""
    small = Image.fromarray(light).reduce(4)
    blurred = small.filter(ImageFilter.BoxBlur(1)).filter(ImageFilter.BoxBlur(1))
    return numpy.asarray(blurred.point(HALO).resize((SIZE, SIZE), Image.BILINEAR))


def _glass(grid):
    """The screen without a beam: a little uneven, darker towards the rim, with the grid on it.

    grid: how much brighter its lines are than the glass, below 0 they are darker.
    """
    random = numpy.random.default_rng(8)
    # A few random numbers, enlarged until they flow into each other, look like clouds.
    clouds = Image.fromarray(random.normal(0, 3, (14, 14)).astype(numpy.float32))
    offset = numpy.arange(SIZE) - (SIZE - 1) / 2
    radius = numpy.hypot(offset[:, None], offset) / (SIZE / 2)
    glass = GLASS + numpy.asarray(clouds.resize((SIZE, SIZE), Image.BICUBIC)) - RIM_SHADE * radius ** 3
    # The panel has few shades. A little noise hides the steps between them.
    glass += random.uniform(-2.5, 2.5, (SIZE, SIZE))
    glass[_grid()] += grid
    return numpy.maximum(glass, 0).astype(numpy.uint16)


def _grid():
    """True where the lines are: the divisions, and on the two lines in the middle five ticks for each."""
    lines = numpy.arange(SIZE) % DIVISION == 0
    lines[0] = False  # so close to the rim it would look like a dent in the round glass
    ticks = numpy.arange(SIZE) % (DIVISION // 5) == 0
    grid = lines[:, None] | lines
    grid[CENTRE - 3:CENTRE + 4, ticks] = True
    grid[ticks, CENTRE - 3:CENTRE + 4] = True
    return grid
