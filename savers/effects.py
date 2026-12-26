"""The effects of the visualiser. Each draws the sound in its own way, and knows how the drawing moves on.

    KEEP                    how much light is left from one picture to the next
    MOVES                   functions that return a movement, see warp.py. They take turns
    points(time, heard)     what is new in this picture: x, y and how bright, see Canvas.draw()

time is in seconds, and runs faster or slower with the speed that was chosen. heard is a Heard of ear.py.
"""
import math

import numpy

from savers.warp import ANGLE, RADIUS, X, Y, around

TURN = 2 * math.pi


def _ring(wave, points):
    """The wave bent to a ring: the angle and the wave at each point. The end goes over into the start."""
    wave = numpy.interp(numpy.linspace(0, 0.7 * len(wave), points), numpy.arange(len(wave)), wave)
    last = points // 6
    share = numpy.linspace(0, 1, last)
    wave[-last:] = wave[-last:] * (1 - share) + wave[0] * share
    return numpy.linspace(0, TURN, points), wave


class Tunnel:
    """A ring of sound flies towards the viewer."""
    KEEP = 0.975
    MOVES = (lambda: around(0.955 - 0.02 * numpy.cos(3 * ANGLE), 0.015),
             lambda: around(0.96, 0.05 * (1 - RADIUS)),
             lambda: around(0.965 + 0.02 * numpy.sin(5 * ANGLE + 6 * RADIUS), -0.02))

    def points(self, time, heard):
        angle, wave = _ring(heard.wave, 900)
        radius = 0.2 + 0.1 * heard.beat + 0.28 * wave
        return radius * numpy.cos(angle + time), radius * numpy.sin(angle + time), 255


class Whirl:
    """The sound runs along the edge and is drawn into the middle, like water into a drain."""
    KEEP = 0.992
    MOVES = (lambda: around(1.03, 0.07 * (1.2 - RADIUS)),
             lambda: around(1.025, -0.05),
             lambda: around(1.035 + 0.015 * numpy.cos(4 * ANGLE), 0.04))

    def points(self, time, heard):
        angle, wave = _ring(heard.wave, 1500)
        radius = 0.84 + 0.25 * wave - 0.06 * heard.beat
        return radius * numpy.cos(angle), radius * numpy.sin(angle), 235


class Kaleidoscope:
    """A short string of sound wanders about, and twelve mirrors show it."""
    KEEP = 0.94
    MOVES = (lambda: around(0.955, 0.012),
             lambda: around(0.96 + 0.02 * numpy.cos(6 * ANGLE), 0),
             lambda: around(0.955, 0.03 * numpy.sin(8 * RADIUS)))
    SECTORS = numpy.arange(6)[:, None] * TURN / 6

    def points(self, time, heard):
        along = numpy.linspace(-0.38, 0.38, 260)
        aside = 0.6 * numpy.convolve(heard.wave, numpy.ones(25) / 25, "same")[200:460]
        cos, sin = math.cos(1.1 * time), math.sin(1.1 * time)
        x = 0.42 * math.cos(0.7 * time) + along * cos - aside * sin
        y = 0.3 * math.sin(0.9 * time) + along * sin + aside * cos
        radius, angle = numpy.hypot(x, y), numpy.arctan2(y, x)
        angles = numpy.concatenate((self.SECTORS + angle, self.SECTORS - angle))
        return radius * numpy.cos(angles), radius * numpy.sin(angles), 200 + 55 * heard.beat


class Smoke:
    """The sound is a string that rocks slowly, and its light drifts away like smoke."""
    KEEP = 0.984
    MOVES = (lambda: _drift(0, 1, 0), lambda: _drift(2, 4, 0.012), lambda: _drift(4, 0, -0.012))

    def points(self, time, heard):
        along = numpy.linspace(-1, 1, 900)
        wave = numpy.interp(numpy.linspace(60, 960, 900), numpy.arange(len(heard.wave)), heard.wave)
        x, y = 0.95 * along, 0.55 * wave * (1 - along ** 4)  # it is tied to the edge at both ends
        lean = 0.5 * math.sin(0.35 * time)
        return x * math.cos(lean) - y * math.sin(lean), x * math.sin(lean) + y * math.cos(lean), 255


def _drift(here, there, up):
    """Two winds that blow to and fro, everywhere in another direction."""
    return (0.992 * X + 0.016 * numpy.sin(5 * Y + here) + 0.008 * numpy.sin(9 * X + there),
            0.992 * Y + 0.016 * numpy.sin(5 * X + there) + 0.008 * numpy.cos(8 * Y + here) + up)


class Sparks:
    """Every beat throws a handful of sparks."""
    KEEP = 0.955
    MOVES = (lambda: around(0.985, 0.012), lambda: around(0.985, -0.02 * (1 - RADIUS)))
    HANDFUL, HANDFULS = 70, 6
    CLOSE = numpy.arange(4) / 60  # seconds. A spark is drawn four times: no holes in its trail at any speed
    PATIENCE = 1.3         # seconds without a beat until sparks fly nevertheless
    AIR = 0.45             # the air slows a spark down: so much of its speed is lost in a second
    WEIGHT = 0.3           # radii a second, each second: how fast it falls

    def __init__(self):
        self._chance = numpy.random.default_rng()
        self._thrown = []  # handfuls: when, from where, and the speed of every spark across and down

    def points(self, time, heard):
        if heard.is_new_beat or not self._thrown or time - self._thrown[-1][0] > self.PATIENCE:
            self._throw(time)
        angle, wave = _ring(heard.wave, 500)
        radius = 0.1 + 0.12 * heard.beat + 0.15 * wave
        x, y, bright = [radius * numpy.cos(angle)], [radius * numpy.sin(angle)], [numpy.full(500, 180)]
        for thrown_at, (from_x, from_y), (across, down) in self._thrown:
            for age in time - thrown_at + self.CLOSE:
                way = (1 - math.exp(-self.AIR * age)) / self.AIR
                x.append(from_x + across * way)
                y.append(from_y + down * way + self.WEIGHT * age ** 2)
                bright.append(numpy.full(self.HANDFUL, 150 + 250 * math.exp(-0.75 * age)))
        return numpy.concatenate(x), numpy.concatenate(y), numpy.concatenate(bright)

    def _throw(self, time):
        angle = self._chance.uniform(0, TURN, self.HANDFUL)
        speed = self._chance.uniform(0.25, 1.5, self.HANDFUL)
        start = self._chance.uniform(-0.25, 0.25, 2)
        self._thrown = self._thrown[1 - self.HANDFULS:]
        self._thrown.append((time, start, (speed * numpy.cos(angle), speed * numpy.sin(angle))))
