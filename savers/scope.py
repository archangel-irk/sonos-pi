"""The screen of an analogue oscilloscope: the music, figures, a heartbeat and an atom on a glowing glass.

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

from savers import sound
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
ALL = numpy.ones(400, numpy.float32)  # the beam shines equally on all of its way

SWEEP = 3.0        # seconds for the beam to run once across the screen, as in a heart monitor
HEARTBEAT = 0.9    # seconds from one beat of the heart to the next
# The line of one beat on a cardiogram: (when, how high, how wide), from 0 to 1 of the beat.
HEART = ((.22, .16, .030), (.345, -.18, .010), (.375, 1.25, .013), (.405, -.36, .012), (.62, .30, .045))
ORBIT = 3.3        # half of the length of an electron's path

LOUDEST = 2.7      # divisions from the middle line to the top of the loudest music
PAUSE = 1.0        # seconds of silence until the other curves take over
SHORT_GLOW = 0.06  # seconds, the AFTERGLOW of music: it never repeats itself, old waves would cover the new one
MILLISECOND = sound.RATE // 1000  # samples
SILENT = numpy.zeros(sound.SAMPLES, numpy.float32)


# The curves. Each returns x and y of all points, in divisions, and how brightly the beam shines there.
#   time   seconds, for what moves all the time
def lissajous(time, across, down):
    """One sine moves the beam across, another one up and down. Shifting the first turns the figure."""
    shift = _angle(1.3 * time / down)  # figures with many loops look busy, they turn more slowly
    return FIGURE * numpy.sin(across * AROUND + shift), FIGURE * numpy.sin(down * AROUND), ALL


def beat(time):
    """Two sines of nearly the same speed: they add up in one place and cancel each other in another."""
    height = 1.2 * (numpy.sin(8.0 * ACROSS + _angle(time)) + numpy.sin(6.8 * ACROSS - _angle(0.6 * time)))
    return ACROSS, height, ALL


def pulse(time):
    """A heart monitor: the beam runs from left to right, and the line behind it fades."""
    age = _seconds_since_the_beam(time)
    moment = (time - age) / HEARTBEAT % 1
    height = sum(high * numpy.exp(-((moment - when) / wide) ** 2 / 2) for when, high, wide in HEART)
    return ACROSS, 2.1 * height - 0.5, _tail(age, SWEEP)


def silence(time):
    """No wave is chosen: the beam runs along an empty line."""
    age = _seconds_since_the_beam(time)
    return ACROSS, 0 * ACROSS, numpy.maximum(_tail(age, SWEEP), 0.3)


def atom(time):
    """Three electrons on their orbits, each with a glowing tail, around a breathing nucleus."""
    parts = [_ball(0, 0, 0.3 + 0.03 * math.sin(_angle(9 * time)))]
    for number in range(3):
        behind = AROUND[::3]  # the electron is at 0, its tail reaches once around
        angle = _angle((3.0 + 0.4 * number) * time) - behind
        # An orbit seen from the side is an ellipse. It tilts slowly, so the ellipse opens and closes.
        x, y = ORBIT * numpy.cos(angle), (1.05 + 0.35 * math.sin(0.7 * time + 2 * number)) * numpy.sin(angle)
        turn = _angle(0.12 * time) + number * math.pi / 3
        x, y = x * math.cos(turn) - y * math.sin(turn), x * math.sin(turn) + y * math.cos(turn)
        parts.append((x, y, 0.16 + _tail(behind, 2 * math.pi)))
        parts.append(_ball(x[0], y[0], 0.05))
    for x, y, light in parts:
        light[[0, -1]] = 0  # the beam is off while it jumps to the next part
    return tuple(numpy.concatenate(columns) for columns in zip(*parts))


def _ball(x, y, size):
    """A bright round spot: the beam fills it by going around eight times, further out each time."""
    way = numpy.linspace(-0.1, 1, 60).clip(0)  # it stays in the middle for a moment, or a hole is left there
    radius, angle = size * numpy.sqrt(way), 16 * math.pi * way
    return x + radius * numpy.cos(angle), y + radius * numpy.sin(angle), numpy.ones(way.size)


def _seconds_since_the_beam(time):
    """For every point across the screen: how long ago the beam was there."""
    head = time / SWEEP % 1
    return (head - numpy.linspace(0, 1, ACROSS.size)) % 1 * SWEEP


def _tail(age, longest):
    """The light behind a running beam: very bright at its head, dark where it comes next."""
    light = 1.1 * (1 - age / longest) ** 2.2 + 1.5 * numpy.exp(-age / longest * 60)
    light[(age < 0.004 * longest) | (age > 0.97 * longest)] = 0
    return light


def _angle(radians):
    """The same angle within one turn. After a day the number would be too large to be exact."""
    return radians % (2 * math.pi)


class Music:
    """The sound that comes from the PC, 17 milliseconds of it across the screen."""

    def __init__(self):
        self.gain = sound.Gain()
        self.heard_at = None

    def curve(self, seconds):
        """The same as the curves above, None: there is nothing to hear."""
        samples = sound.latest()
        if samples is None:
            samples = SILENT
        # The first sound takes a moment: at the start it is a pause, too, and the beam draws a flat line.
        if self.heard_at is None or numpy.abs(samples).max() > sound.QUIET:
            self.heard_at = seconds
        if seconds - self.heard_at > PAUSE:
            return None
        # Without the highest tones, they would only make the line thick.
        wave = _smooth(self.gain.even(samples), MILLISECOND // 4)
        middle = _trigger(wave)
        height = LOUDEST * wave[middle - ACROSS.size // 2:middle + ACROSS.size // 2]
        # The faster the beam moves, the less light it leaves behind.
        return ACROSS, height, 0.35 + 1 / (1 + 10 * numpy.abs(numpy.gradient(height)))


def _trigger(wave):
    """Return the sample that belongs into the middle of the screen, so that the wave seems to stand.

    Every piece of sound begins somewhere else in the wave: drawn as they come, the curve would jump
    about. So a scope waits until the wave rises through zero and always puts that moment in the same
    place. Music does it many times, we take the steepest rise.
    """
    smooth = _smooth(wave, MILLISECOND)  # the bass decides, not the hiss
    near = MILLISECOND // 2
    first, last = ACROSS.size // 2, wave.size - ACROSS.size // 2
    rises = (smooth[first:last] < 0) & (smooth[first + 1:last + 1] >= 0)
    steepness = smooth[first + near:last + near] - smooth[first - near:last - near]
    return first + numpy.argmax(rises * steepness)


def _smooth(samples, width):
    """Every sample becomes the average of its surroundings."""
    return numpy.convolve(samples, numpy.ones(width) / width, "same")


# One after the other: its name in the options, the curve, and what it wants to know besides the time.
# The music is not among them: it comes when there is some, and then it is alone.
SCENES = [
    ("lissajous", lissajous, 2, 3), ("pulse", pulse), ("lissajous", lissajous, 1, 2), ("beat", beat),
    ("lissajous", lissajous, 3, 4), ("atom", atom), ("lissajous", lissajous, 5, 4),
]
WAVES = {"lissajous": "Lissajous", "beat": "Beat", "pulse": "Pulse", "atom": "Atom", "music": "Music"}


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
        self.music = Music() if "music" in waves else None
        self.scenes = [scene for name, *scene in SCENES if name in waves] or [(silence,)]
        self.speed = speed / 100
        self.phosphor = numpy.full((SIZE, SIZE), DARK, numpy.float32)
        self.drawn_at = 0.0

    @staticmethod
    def wants_sound(options):
        return "music" in options["waves"]

    def frame(self, seconds):
        music = self.music and self.music.curve(seconds)
        self.phosphor *= math.exp(-(seconds - self.drawn_at) / (SHORT_GLOW if music else AFTERGLOW))
        self.drawn_at = seconds
        curve = music or self._scene(seconds * self.speed)
        numpy.maximum(self.phosphor, _beam(*_evenly(*curve)), out=self.phosphor)
        light = self.phosphor.astype(numpy.uint8)
        # Together they can be more than 255. "clip" takes the last colour then: brighter than white is white.
        return self.colours.take(self.glass + light + _halo(light), mode="clip")

    def _scene(self, time):
        curve, *settings = self.scenes[int(time // SCENE) % len(self.scenes)]
        return curve(time, *settings)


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


def _evenly(x, y, light):
    """The same curve with its points at equal distances. Where they crowd together it would be brighter.

    One beam radius apart, the light of neighbouring spots adds up to nearly the same everywhere.
    """
    steps = numpy.hypot(numpy.diff(x), numpy.diff(y)) * DIVISION
    length = numpy.concatenate(([0], numpy.cumsum(steps)))
    wanted = numpy.linspace(0, length[-1], int(length[-1] / BEAM_RADIUS), endpoint=False)
    return tuple(numpy.interp(wanted, length, values) for values in (x, y, light))


def _beam(x, y, light):
    """The light of one run along the curve: a small round spot at every point, all added up."""
    wide = SIZE + 2 * MARGIN
    light = light.astype(numpy.float32)  # the same type as `screen`: adding another one is 20 times slower
    seen = (numpy.hypot(x, y) < RIM) & (light > 0.01)
    columns, across = _bells(MARGIN + CENTRE + x[seen] * DIVISION)
    rows, down = _bells(MARGIN + CENTRE - y[seen] * DIVISION)
    # For every point a small square of pixels: their places in the picture, and how much light each gets.
    places = rows[:, :, None] * wide + columns[:, None, :]
    light = BEAM_LIGHT * light[seen, None, None] * down[:, :, None] * across[:, None, :]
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
