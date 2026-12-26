"""The spectrum analyser of an old amplifier: how loud the music is, from its deepest to its highest tones.

A Fourier transform takes the newest piece of sound apart into tones, and each bar shows the tones
between two frequencies. A bar jumps up at once and sinks slowly, a mark stays at its peak for longer.

The bars are made of segments, small lamps that can only be brighter or darker. Which pixel belongs to
which segment never changes, so it is worked out once, in _place(). For a frame it is enough to
calculate a colour for every segment and to look up all pixels in that table.
"""
import math

import numpy

from savers import sound
from savers.options import Color, One
from savers.pixels import SIZE, pack

BARS = 20
LOWEST, HIGHEST = 40, 10000  # Hz. From bar to bar the same interval, for the ear equal steps
RANGE = 30                   # decibels from the bottom of a bar to its top
TREBLE = 0.3                 # high tones are weaker in all music. This lifts them, 0 shows them as they are

SINK = 0.04                  # how far a bar sinks from one picture to the next, 1 is its whole length
PULL = 0.0012                # the mark falls like a stone: with every picture faster by so much

RADIUS = 118                 # pixels, a little less than the glass
WIDE, HIGH = 11, 7           # pixels from one segment to the next
GAP = 2                      # of them the dark line between two segments
GROUND = 44                  # pixels from the middle of the screen down to the line where the bars stand
INNER = 40                   # the radius of the empty middle of the circle
STEPS = (RADIUS + GROUND) // HIGH  # segments in the longest bar
SHADES = 16                  # of a colour: for the reflection, and for pixels at the edge of a segment

# The colours from the bottom of a bar to its top: (where, colour).
COLOURS = {
    # The lamps of old amplifiers: green, yellow and red without anything between.
    "classic": ((0, (0, 130, 40)), (.55, (70, 240, 40)), (.6, (255, 205, 0)), (.78, (255, 170, 0)),
                (.83, (255, 40, 20)), (1, (255, 20, 20))),
    # The glass displays that came after them, their red marks the danger, too.
    "cyan": ((0, (0, 110, 120)), (.78, (110, 255, 225)), (.83, (255, 90, 40)), (1, (255, 60, 30))),
    "blue": ((0, (0, 50, 230)), (.6, (0, 170, 255)), (1, (225, 250, 255))),
    "amber": ((0, (200, 60, 0)), (.6, (255, 150, 0)), (1, (255, 235, 150))),
    "sunset": ((0, (90, 20, 220)), (.5, (240, 30, 150)), (1, (255, 190, 60))),
}
# This one goes from the first bar to the last, each has one colour.
RAINBOW = ((0, (255, 30, 40)), (.17, (255, 150, 0)), (.34, (200, 230, 0)), (.5, (0, 220, 80)),
           (.67, (0, 190, 240)), (.84, (60, 80, 255)), (1, (200, 50, 255)))


class Spectrum:
    TITLE = "Spectrum"
    OPTIONS = (
        Color("color", "Color", {"classic": ("Classic", "#30d028"), "cyan": ("Cyan", "#50e0d0"),
                                 "blue": ("Blue", "#0090ff"), "amber": ("Amber", "#ff9600"),
                                 "sunset": ("Sunset", "#f02896"), "rainbow": ("Rainbow", "#c8e600")}),
        One("shape", "Shape", {"bars": "Bars", "circle": "Circle"}),
    )
    FPS = 30

    def __init__(self, color="classic", shape="bars"):
        self.place, self.lengths = (_bars if shape == "bars" else _circle)()
        self.colours = _colours(color, self.lengths)
        self.gain = sound.Gain()
        self.height = numpy.zeros(BARS)  # of every bar, 1: up to its top
        self.mark = numpy.zeros(BARS)
        self.fall = numpy.zeros(BARS)    # how fast the mark falls

    @staticmethod
    def wants_sound(options):
        return True

    def frame(self, seconds):
        samples = sound.latest()
        now = 0 if samples is None else _heights(self.gain.even(_strengths(samples)))
        self.height = numpy.maximum(now, self.height - SINK).clip(0, 1)
        self.fall = numpy.where(self.height >= self.mark, 0, self.fall + PULL)
        self.mark = numpy.maximum(self.height, self.mark - self.fall)
        colours = self.colours * self._light(seconds)[:, :, None]
        shades = numpy.linspace(0, 1, SHADES + 1)[:, None]
        return pack(colours[:, :, None] * shades).ravel().take(self.place)

    def _light(self, seconds):
        """How brightly every segment shines, from 0 to 1: a row for each bar."""
        step = numpy.arange(STEPS)
        light = _filled(self.height * self.lengths, step)
        mark = (self.mark * self.lengths).astype(int)
        light[(step == mark[:, None]) & (step > 0)] = 1
        # The lowest segments never go out. In a silence soft waves run along them.
        waves = 2 + numpy.sin(numpy.arange(BARS) / 3 - seconds % (2 * math.pi))
        return numpy.maximum(light, 0.6 * _filled(waves, step))


def _filled(heights, step):
    """The light in bars of these heights. A segment that is reached only half shines half."""
    return (heights[:, None] - step).clip(0, 1)


def _strengths(samples):
    """How strong the tones of each bar are in this piece of sound."""
    return numpy.sqrt(WEIGHTS @ numpy.abs(numpy.fft.rfft(samples * WINDOW)) ** 2)


def _heights(strengths):
    """The ear hears in steps of decibels, ten times stronger is not ten times louder."""
    return 1 + 20 * numpy.log10(strengths + 1e-6) / RANGE


def _weights():
    """How much every tone of the transform counts for every bar."""
    tones = numpy.fft.rfftfreq(sound.SAMPLES, 1 / sound.RATE)  # one every 23 Hz
    borders = numpy.geomspace(LOWEST, HIGHEST, BARS + 1)
    middles = numpy.sqrt(borders[:-1] * borders[1:])
    # The deepest bars are narrower than those 23 Hz. Each takes a mixture of the two tones beside it,
    # so that no two bars are the same.
    reach = numpy.maximum(numpy.diff(borders) / 2, tones[1])
    weights = (1 - numpy.abs(tones - middles[:, None]) / reach[:, None]).clip(0)
    return weights * (middles[:, None] / 1000) ** (2 * TREBLE)


# A piece is cut out of the music anywhere. Without fading it in and out, the hard edges would be heard
# by the transform as a crack, and a crack has all tones. The factor: a tone as loud as 1 becomes 1.
WINDOW = numpy.hanning(sound.SAMPLES) * 4 / sound.SAMPLES
WEIGHTS = _weights()


def _colours(name, lengths):
    """(red, green, blue) of every segment when it is lit: bars by STEPS by 3."""
    if name == "rainbow":
        stops, where = RAINBOW, numpy.repeat(numpy.linspace(0, 1, BARS)[:, None], STEPS, axis=1)
    else:
        stops, where = COLOURS[name], (numpy.arange(STEPS) + 0.5) / lengths[:, None]
    places = [place for place, colour in stops]
    return numpy.stack([numpy.interp(where, places, [colour[i] for place, colour in stops]) for i in range(3)], axis=-1)


# The two shapes. Each returns _place() and the length of every bar in segments.
def _bars():
    """Bars that stand on a line, and their reflection below it. They reach up to the round edge."""
    offset = numpy.arange(SIZE) - (SIZE - 1) / 2
    x, up = numpy.meshgrid(offset, GROUND - offset)
    edges = (numpy.abs(numpy.arange(BARS) + 0.5 - BARS / 2) + 0.5) * WIDE  # of every bar, the outer one
    lengths = (numpy.sqrt(RADIUS ** 2 - edges ** 2) + GROUND) // HIGH
    step = numpy.abs(up) / HIGH
    light = numpy.where(up > 0, 1, 0.4 - 0.05 * numpy.floor(step)).clip(0)
    return _place(x / WIDE + BARS / 2, WIDE, step, lengths, light), lengths


def _circle():
    """Bars that point outwards. On both sides the deepest tone is at the bottom, the highest at the top."""
    offset = numpy.arange(SIZE) - (SIZE - 1) / 2
    x, y = numpy.meshgrid(numpy.abs(offset), offset)
    radius = numpy.hypot(x, y)
    lengths = numpy.full(BARS, (RADIUS - INNER) // HIGH)
    bar = numpy.arctan2(x, y) / math.pi * BARS
    return _place(bar, radius * math.pi / BARS, (radius - INNER) / HIGH, lengths, light=1), lengths


def _place(bar, wide, step, lengths, light):
    """For every pixel its place in the table of colours: bars by STEPS by shades.

    bar, step   where the pixel is, 3.5 is the middle of the fourth
    wide        pixels from one bar to the next
    light       how much of the light of its segment is seen there, from 0 to 1
    """
    number = numpy.floor(bar).astype(int).clip(0, BARS - 1)
    # Pixels from here to the nearest edge of the segment, below 0: in the gap.
    sideways, upwards = 0.5 - numpy.abs(bar - number - 0.5), 0.5 - numpy.abs(step % 1 - 0.5)
    inside = numpy.minimum(sideways * wide, upwards * HIGH) - GAP / 2
    is_there = (step >= 0) & (step < lengths[number])
    shade = numpy.where(is_there, (inside + 0.5).clip(0, 1) * light * SHADES, 0).astype(int)
    return (number * STEPS + step.clip(0, STEPS - 1).astype(int)) * (SHADES + 1) + shade
