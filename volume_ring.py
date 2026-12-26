"""The volume over the cover: a ring of ticks around the edge and the number in the middle, in the
colours of the knob. The window on the PC has the same ring.

It appears when the knob is turned and goes away when it rests, then the cover has the screen for
itself. It shows the volume as it is from the first frame on, and nothing in it moves by itself, or the
knob would feel out of control. A new volume has its number at once, and the hand gets there like the
hand of a gauge in a car: quickly, but without a jerk.

Time comes as an argument, so a test or a page in a browser needs no clock.

Nothing here knows about the hardware, so it can be looked at on any computer:

    python3 volume_ring.py cover.jpg 35 frame.png
"""
import functools
import math

import numpy
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import colors
import picture

STAYS_FOR = 2.0      # seconds after the last turn
COMES_IN = 0.25      # seconds from the bare cover to the ring
GOES_IN = 0.7        # seconds back to the bare cover
FOLLOWS_IN = 0.05    # seconds in which the hand makes two thirds of its way to a new volume
CONFIRMED_IN = 0.3   # seconds, after that the number is dim: the turn has not arrived at the player yet
EVERY = 1 / 30       # seconds between two frames while something moves

# Volumes lie on the ring like hours on a clock face. It is open at the bottom, where the icon is.
OPEN = 40            # degrees from the bottom to volume 0, and to volume 100 on the other side
DEGREES = (360 - 2 * OPEN) / 100   # for one step of the volume

ICON_AT = 203        # the height of its middle
UNLIT = 0.36         # how bright a tick is that the volume does not reach
NO_COVER = Image.new("RGB", (picture.SIZE, picture.SIZE))
FONT = ImageFont.load_default(size=92)


class VolumeRing:
    def __init__(self):
        self._until = -math.inf  # it stays until then
        self._strength = 0.0     # 0: only the cover, 1: all of the ring
        self._hand = None        # the volume the hand points at while it moves to the real one
        self._drawn_at = 0.0
        self._face = None
        self._drawn = None       # the ring in full strength, and what is on it
        self._shows = None

    def appear(self, now):
        self._until = now + STAYS_FOR

    def draw(self, cover, volume, muted, source, now, asked_at=0):
        """Return the picture, and in how many seconds the next one is due. asked_at: see playback.py."""
        cover = cover or NO_COVER
        passed, self._drawn_at = min(now - self._drawn_at, 0.05), now
        if now > self._until + GOES_IN:
            self._strength = 0  # a saver came before the ring had faded, and now the cover is back
        if now < self._until:
            self._strength = min(1, self._strength + passed / COMES_IN)
        else:
            self._strength = max(0, self._strength - passed / GOES_IN)
        if volume is None or self._strength == 0:
            self._strength, self._hand = 0, None  # next time the hand begins where the volume is
            return cover, math.inf

        if self._hand is None or abs(volume - self._hand) < 0.3:
            self._hand = volume
        self._hand += (volume - self._hand) * (1 - math.exp(-passed / FOLLOWS_IN))
        is_late = asked_at > 0 and now - asked_at > CONFIRMED_IN
        image = Image.blend(cover, self._full(cover, volume, muted, source, is_late), self._strength)
        is_still = self._hand == volume and self._strength == 1 and (is_late or not asked_at)
        return image, self._until - now if is_still else EVERY

    def _full(self, cover, volume, muted, source, is_late):
        """The ring in full strength. While it only fades, this is always the same picture."""
        if self._face is None or self._face.cover is not cover or self._face.muted != muted:
            self._face, self._shows = _Face(cover, muted), None
        shows = self._hand, volume, source, is_late
        if self._shows != shows:
            self._drawn, self._shows = self._face.draw(*shows), shows
        return self._drawn


class _Face:
    """The cover with its ticks, ready for any volume: the Pi has no time to begin anew for each."""

    def __init__(self, cover, muted):
        self.cover, self.muted = cover, muted
        self._pixels = numpy.asarray(Image.composite(NO_COVER, cover, SHADE))
        ring = self._pixels[ROWS, COLUMNS]
        tint = GREY if muted else TINTS[TICK]
        self._unlit = _mix(ring, UNLIT * tint, TICK_COVERS)
        self._lit = self._unlit if muted else _mix(ring, tint, TICK_COVERS)

    def draw(self, hand, volume, source, is_late):
        """hand: a volume, not always a whole one."""
        ring = numpy.where((TICK < hand)[:, None], self._lit, self._unlit)
        beside = (VOLUME - hand) * STEP
        near = numpy.flatnonzero(abs(beside) < 3)
        covers = _line(beside[near], RADIUS[near], 99, 116, 3.6)
        ring[near] = _mix(ring[near], _tint(volume, self.muted), covers)

        pixels = self._pixels.copy()
        pixels[ROWS, COLUMNS] = ring
        image = Image.fromarray(pixels)
        number, shadow = _number(volume)
        _paste(image, (0, 0, 0), shadow, picture.SIZE / 2)
        light = 90 if is_late else 180 if self.muted else 255
        _paste(image, (light, light, light), number, picture.SIZE / 2)
        if source is not None:
            _paste(image, picture.icon(source), picture.icon(source), ICON_AT)
        return image


def _mix(below, light, covers):
    """Lay light, of which 1 is the brightest, over pixels. covers: how much of each pixel it covers."""
    covers = covers[:, None]
    return (below * (1 - covers) + 255 * light * covers).astype(numpy.uint8)


def _line(beside, radius, inner, outer, thick):
    """How much of each pixel a line covers that points to the centre. beside: pixels from its middle."""
    beyond = numpy.maximum(abs(radius - (inner + outer) / 2) - (outer - inner) / 2, 0)
    return (thick / 2 + 0.5 - numpy.hypot(beside, beyond)).clip(0, 1)


def _tint(volume, muted=False):
    """The colour of the knob for a screen. Pure blue shines in the knob, but on a screen it is nearly
    black. So dark colours get some white."""
    color = numpy.array(colors.color_of(volume, muted), numpy.float32)
    light = color @ (0.21, 0.72, 0.07)
    white = max(0, (0.36 - light) / (1 - light))
    return (color * (1 - white) + white).astype(numpy.float32)


def _paste(image, what, mask, height):
    """In the middle from left to right, its own middle at this height."""
    image.paste(what, (round((picture.SIZE - mask.width) / 2), round(height - mask.height / 2)), mask)


@functools.cache
def _number(volume):
    """Where the number is, and where its shadow."""
    number = Image.new("L", (210, 120))
    ImageDraw.Draw(number).text((105, 60), str(volume), anchor="mm", font=FONT, fill=255)
    # Something so soft can be blurred at a third of its size, that is much faster.
    shadow = number.reduce(3).filter(ImageFilter.GaussianBlur(3)).point(lambda light: min(light * 2.2, 200))
    return number, shadow.resize(number.size)


# Only the pixels near the edge matter. For each of them: where it is, and which tick is the nearest.
_across = numpy.arange(picture.SIZE, dtype=numpy.float32) - (picture.SIZE - 1) / 2
_radius = numpy.hypot(_across, _across[:, None])
_volume = (numpy.degrees(numpy.arctan2(_across, -_across[:, None])) + 180 - OPEN) / DEGREES
ROWS, COLUMNS = numpy.nonzero((_radius > 97) & (_radius < 118) & (_volume > -2) & (_volume < 102))
RADIUS, VOLUME = _radius[ROWS, COLUMNS], _volume[ROWS, COLUMNS]
STEP = RADIUS * math.radians(DEGREES)  # pixels from one volume to the next
TICK = VOLUME.round().clip(0, 100).astype(numpy.uint8)
TICK_COVERS = _line((VOLUME - TICK) * STEP, RADIUS, 103.5, 113.5, 2.5)

TINTS = numpy.array([_tint(max(volume, 1)) for volume in range(101)])
GREY = numpy.float32(0.8)
# How much of its light the cover loses: nothing in the middle, all of it under the ticks. A cover that is
# darker everywhere looks grey, because the lamp behind the panel shines through its dark places.
SHADE = Image.fromarray((255 * ((_radius - 84) / 16).clip(0, 1)).astype(numpy.uint8))


if __name__ == "__main__":
    import sys

    with Image.open(sys.argv[1]) as opened:
        cover = opened.convert("RGB").resize(NO_COVER.size)
    ring = VolumeRing()
    ring.appear(0)
    for frame in range(30):  # it needs a moment to appear
        image, _ = ring.draw(cover, int(sys.argv[2]), False, "sonos", frame * EVERY)
    image.save(sys.argv[3])
