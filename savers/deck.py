"""The wave of a DJ's deck: the music runs past, and one sees the beat before one hears where it is.

Three filters take the sound apart into bass, middle and treble, each has its own colour. The newest sound
is at the needle. With every picture all that was drawn moves on by a few columns, and the needle draws as
many new ones. So a column is calculated once, and then only carried along.
"""
import numpy

from savers import sound
from savers.options import Color, One
from savers.pixels import SIZE, pack

NEEDLE = 196         # the column of the needle, unless the music runs both ways
NEEDLE_COLOUR = 255, 40, 30
NEW = 800            # samples that are new in a picture: a thirtieth of a second
AFTER = 100          # samples at the end of a piece that are not used: a filter makes mistakes at the edges
HIGHEST = 92         # pixels from the middle line to the tip of the loudest wave
CALM = 6, 3.5, 1.5   # pixels: in a silence soft waves of bass, middle and treble run along

BORDERS = 180, 2200  # Hz, between bass and middle, and between middle and treble
LIFT = 1.3, 0.95, 0.55  # so that in most music all three are seen: the bass is behind, the treble in front
SPEEDS = {"slow": 2, "normal": 3, "fast": 5}  # columns in a picture

COLOURS = {  # of bass, middle and treble
    "classic": ((0, 70, 255), (255, 140, 0), (255, 255, 255)),
    "neon": ((255, 0, 110), (0, 200, 255), (230, 255, 255)),
    "fire": ((190, 10, 0), (255, 120, 0), (255, 240, 170)),
    "green": ((0, 90, 40), (30, 210, 60), (220, 255, 190)),
}


class Deck:
    TITLE = "DJ deck"
    OPTIONS = (
        Color("color", "Color", {"classic": ("Blue and orange", "#0046ff"), "neon": ("Neon", "#ff006e"),
                                 "fire": ("Fire", "#ff7800"), "green": ("Green", "#1ed23c")}),
        One("line", "Wave", {"across": "Across", "upright": "Upright"}),
        One("way", "Music runs", {"on": "Forward", "back": "Back", "apart": "Both ways"}),
        One("speed", "Speed", {"slow": "Slow", "normal": "Normal", "fast": "Fast"}, "normal"),
    )
    FPS = 30

    def __init__(self, color="classic", line="across", way="on", speed="normal"):
        self._colours = numpy.array(COLOURS[color], numpy.float32)
        self._step = SPEEDS[speed]
        self._is_upright, self._is_back, self._is_apart = line == "upright", way == "back", way == "apart"
        self._gain = sound.Gain()
        self._length = SIZE // 2 if self._is_apart else NEEDLE
        self._heights = numpy.zeros((3, SIZE), numpy.float32)  # of all columns, the newest is the last one
        self._run = self._columns(self._heights[:, -self._length:])  # the same as a picture
        self._fade = numpy.linspace(0.35, 1, self._length, dtype=numpy.float32)[:, None] ** 0.8

    @staticmethod
    def wants_sound(options):
        return True

    def go_on_from(self, before):
        self._gain, self._heights = before._gain, before._heights
        self._run = self._columns(self._heights[:, -self._length:])

    def frame(self, seconds):
        samples = sound.latest()
        heights = self._calm(seconds)
        if samples is not None:
            heights = numpy.maximum(heights, HIGHEST * self._loudness(samples))
        for all_columns, new in (self._heights, heights), (self._run, self._columns(heights)):
            all_columns[:, :-self._step] = all_columns[:, self._step:]
            all_columns[:, -self._step:] = new
        run = self._run * self._fade
        half = numpy.zeros((SIZE // 2, SIZE, 3), numpy.float32)
        half[:, :self._length] = run
        if self._is_apart:
            half[:, SIZE // 2:] = run[:, ::-1]
        else:
            half[:, NEEDLE:NEEDLE + 2] = NEEDLE_COLOUR
        return self._turned(pack(numpy.concatenate((half[::-1], half))))

    def _turned(self, picture):
        """The wave is always drawn from the right to the left. Across it runs so, upright it falls."""
        if self._is_upright != self._is_back:
            picture = picture[:, ::-1]
        return numpy.ascontiguousarray(picture.T if self._is_upright else picture)

    def _calm(self, seconds):
        moments = seconds + numpy.arange(self._step) / self._step / self.FPS
        return numpy.stack([height * (1.4 + numpy.sin(4 * moments - number)) for number, height in enumerate(CALM)])

    def _loudness(self, samples):
        """Of bass, middle and treble in each of the new columns, from 0 to 1."""
        tones = numpy.fft.fft(self._gain.even(samples)) * FILTERS
        loudness = numpy.abs(numpy.fft.ifft(tones))  # the outline of the wave, without its swinging
        columns = numpy.array_split(loudness[:, -AFTER - NEW:-AFTER], self._step, axis=1)
        return numpy.stack([column.max(axis=1) for column in columns], axis=1).clip(0, 1)

    def _columns(self, heights):
        """The upper half of some columns, from the middle line upwards."""
        up = numpy.arange(SIZE // 2)[:, None]
        columns = numpy.zeros((SIZE // 2, heights.shape[1], 3), numpy.float32)
        for height, colour in zip(heights, self._colours):  # what is in front covers what is behind
            is_there = (height - up).clip(0, 1)[:, :, None]
            columns += (colour - columns) * is_there
        return columns


def _filters():
    tones = numpy.fft.fftfreq(sound.SAMPLES, 1 / sound.RATE)
    low, high = (1 / (1 + (tones / border) ** 4) for border in BORDERS)
    twice = 2 * (tones > 0)  # a wave without its negative half has the outline as its length
    return numpy.stack((low, high - low, 1 - high)) * numpy.array(LIFT)[:, None] * twice


FILTERS = _filters()
