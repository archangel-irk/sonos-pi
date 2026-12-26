"""A clock of four nixie tubes on a polished table, HH:MM.

A nixie tube holds ten wires, bent into the digits 0 to 9, one behind the other. The one with current
on it glows, and lights up what is around it: the glass, the brass foot, the table.

The trick is that light adds up: a photo with four lamps on is the sum of four photos with one lamp
each. So the file of a look holds one photo of the room where nothing glows, and for every tube ten
photos of only the light of a digit. A frame adds up the room and the four digits of now. While a digit
changes, there is a little less of the old photo and a little more of the new one, and everything the
tube shines on changes with it. Only at the end a curve like that of photographic film turns light into
colours: what is far too bright goes from orange to yellow.

A picture that stands still needs no work. Most of the time only the two dots are calculated again.
"""
import math
import pathlib
import time

import numpy
from PIL import Image

from savers.options import One
from savers.pixels import SIZE, pack

# A file is a sheet of photos, made by make_nixie.py: a row for each tube, in it the digits 0 to 9. In
# the fifth row are the room and the light of the two dots, each as wide as two digits.
CLEAR = pathlib.Path(__file__).with_name("nixie_clear.webp")
MESH = pathlib.Path(__file__).with_name("nixie_mesh.webp")
TOP = 22                # the photos begin in this row of the panel, above it all is black
HEIGHT = SIZE - TOP
WIDTH = 120             # the photo of a digit is a strip of the panel, so many pixels wide
LEFT = 0, 28, 92, 120   # and it begins in this column, for each tube
BRIGHTEST = 4           # the light that is 255 in a file
STEPS = 8192            # in the photos here light is counted in steps, so many are the light 1

FADE = 0.6              # seconds until a new digit is there
ROLL = 2.4              # the same if it comes through all digits
# A lamp with half of its power has 0.5 ** 1.5 of its red light, but only 0.5 ** 3.5 of its blue: when
# it goes out it turns red, as all that glows.
COOLING = numpy.array((1.5, 2.5, 3.5), numpy.float32)[:, None, None]

DOTS = numpy.s_[..., 66:158, 104:136]  # the part of a photo around the two dots
BREATH = 4              # seconds in which the dots become darker and brighter again
DIMMEST = 0.4           # their power when they are darkest, 1 is all


class Nixie:
    TITLE = "Nixie clock"
    OPTIONS = (
        One("look", "Look", {"dark": "Dark", "clear": "Clear glass", "mesh": "Behind a mesh"}),
        One("change", "New digit", {"soft": "Soft", "roll": "Through all digits"}),
    )
    FPS = 30

    def __init__(self, look="dark", change="soft", now=time.localtime):
        """now: returns the time to show, a test can put its own here."""
        self._now, self._rolls = now, change == "roll"
        self._digits = self._before = self._read_clock()
        self._changed_at = 0
        self._room, self._dots, self._tubes = _read(MESH if look == "mesh" else CLEAR)
        self._film, self._contrast, self._dither = _film(), _contrast(look != "clear"), _dither()
        self._glowing = None  # what is in the picture
        self._picture = numpy.zeros((SIZE, SIZE), numpy.uint16)

    def frame(self, seconds):
        digits = self._read_clock()
        if digits != self._digits:
            self._before, self._digits, self._changed_at = self._digits, digits, seconds
        glowing = [self._glow(*change, seconds - self._changed_at) for change in zip(self._before, self._digits)]
        if glowing != self._glowing:
            self._glowing = glowing
            self._light = self._room.copy()
            for left, photos, (old, new, share) in zip(LEFT, self._tubes, glowing):
                light = photos[new]
                if share < 1:
                    light = photos[old] * (1 - share) ** COOLING + photos[new] * share ** COOLING
                self._light[..., left:left + WIDTH] += light.astype(numpy.uint16)
            self._develop(self._light, ...)
        breath = 0.5 + 0.5 * math.cos(2 * math.pi * seconds / BREATH)
        self._develop(self._light[DOTS] + (self._dots * breath).astype(numpy.uint16), DOTS)
        return self._picture

    def _read_clock(self):
        return [int(sign) for sign in time.strftime("%H%M", self._now())]

    def _glow(self, before, digit, seconds):
        """What glows in a tube so long after a change: the old digit, the new one, and how far it is on
        the way from one to the other, 0 to 1."""
        done = seconds / (ROLL if self._rolls else FADE)
        if before == digit or done >= 1:
            return digit, digit, 1
        way = [before, digit]
        if self._rolls:  # it counts down, so from 4 to 5 all are seen: 4, 3, 2, 1, 0, 9, 8, 7, 6, 5
            way = [(before - step) % 10 for step in range((before - digit) % 10 + 1)]
        place = done * done * (3 - 2 * done) * (len(way) - 1)  # like a train: it starts and stops softly
        step = min(int(place), len(way) - 2)  # just before the end place can be rounded up to the end
        return way[step], way[step + 1], place - step

    def _develop(self, light, place):
        """Turn light into colours and put them in this place of the picture."""
        seen = self._film.take(light)
        seen = seen * self._contrast.take(seen.max(axis=0)) + self._dither[place]
        self._picture[TOP:][place] = pack(seen.transpose(1, 2, 0))


def _read(file):
    """Return the room with the dots at their dimmest, what the dots add at their brightest, and for each
    tube its ten digits. A photo is an array of light: (red, green, blue) by row by column."""
    with Image.open(file) as image:
        sheet = numpy.asarray(image).reshape(5, HEIGHT, 10, WIDTH, 3).transpose(0, 2, 4, 1, 3)
    # A file holds square roots of light. So 256 numbers are enough: most of them are left for the
    # dark, where the eye sees small differences.
    light = ((numpy.arange(256) / 255) ** 2 * BRIGHTEST * STEPS).astype(numpy.uint16)
    *tubes, last = [[light.take(photo) for photo in row] for row in sheet]
    room, dots = numpy.concatenate(last[:2], axis=-1), numpy.concatenate(last[2:4], axis=-1)
    dimmest = (dots * DIMMEST ** COOLING).astype(numpy.uint16)
    return room + dimmest, (dots - dimmest)[DOTS], tubes


def _film():
    """A table: how bright each step of light is on the panel. BRIGHTEST becomes 248, the brightest red
    of the panel. 2.2 is the curve that a screen expects."""
    seen = 1 - numpy.exp(-numpy.arange(2 ** 16) / STEPS)
    return (248 * (seen / seen[BRIGHTEST * STEPS]).clip(0, 1) ** (1 / 2.2)).astype(numpy.uint8)


def _contrast(dark):
    """A table: what to multiply a colour with, by its brightest part. dark: dim colours become black."""
    level = numpy.arange(256) / 255
    factor = ((level - 0.07) / 0.93).clip(0) ** 1.35 / level.clip(0.001) if dark else numpy.ones(256)
    return factor.astype(numpy.float32)


def _dither():
    """The panel has only 32 reds, 8 apart, so soft light would show steps. This makes each of four
    neighbours round at a different place: seen from a little distance the steps are gone."""
    square = numpy.tile(numpy.array([[0, 2], [3, 1]], numpy.float32), (HEIGHT // 2, SIZE // 2))
    return numpy.stack([2 * square, square, 2 * square])
