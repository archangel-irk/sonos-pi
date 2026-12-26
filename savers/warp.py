"""What makes a visualiser: every picture is the one before, moved a little and a little darker.

A line that is drawn once does not disappear. It is carried on from picture to picture, becomes softer and
fades, and the way it goes is what one sees: a tunnel, a whirl, smoke. The visualisers of the nineties did
it like this, on computers as slow as ours.

A place on the screen is given in radii: (0, 0) is the middle, (1, 0) the right edge, y grows downwards.
"""
import numpy

from savers.pixels import SIZE

CENTRE = (SIZE - 1) / 2
BRIGHTEST = 255

_offset = (numpy.arange(SIZE, dtype=numpy.float32) - CENTRE) / CENTRE
X, Y = numpy.meshgrid(_offset, _offset)  # the place of every pixel
RADIUS, ANGLE = numpy.hypot(X, Y), numpy.arctan2(Y, X)


def around(nearer, turn):
    """A movement around the middle: every pixel takes the light from this share of its own radius, and
    from this much further around. Less than 1 lets the picture grow, more than 1 lets it shrink."""
    radius, angle = RADIUS * nearer, ANGLE + turn
    return radius * numpy.cos(angle), radius * numpy.sin(angle)


class Warp:
    """One movement, worked out once for all pixels.

    from_x, from_y: the place where each pixel takes its light from. keep: how much of it is left.
    """
    def __init__(self, from_x, from_y, keep):
        is_outside = numpy.hypot(from_x, from_y) > 1  # the glass is round, behind its edge there is no light
        x, y = ((place * CENTRE + CENTRE).clip(0, SIZE - 1.01) for place in (from_x, from_y))
        left, top = x.astype(numpy.intp), y.astype(numpy.intp)
        right_share, lower_share = x - left, y - top

        # The place is between four pixels. Each gives its share, in 256ths. The last one gives what is left,
        # so that together they are never more than 256, or the sum would not fit into 16 bits.
        whole = round(256 * keep)
        shares = [(whole * share).astype(numpy.uint16) for share in (
            (1 - right_share) * (1 - lower_share),
            right_share * (1 - lower_share),
            (1 - right_share) * lower_share)]
        shares.append(whole - sum(shares))
        first = top * SIZE + left
        self._parts = [((first + step).ravel(), (share * ~is_outside).astype(numpy.uint16).ravel())
                       for step, share in zip((0, 1, SIZE, SIZE + 1), shares)]
        self._part = numpy.empty(SIZE * SIZE, numpy.uint16)

    def moved(self, light):
        moved = numpy.zeros_like(light)
        for places, share in self._parts:
            numpy.take(light, places, out=self._part, mode="clip")  # "clip": without it numpy makes a copy
            self._part *= share
            moved += self._part
        moved >>= 8
        return moved


class Canvas:
    """light: how bright every pixel is, 0 to 255, one row after the other."""

    def __init__(self):
        self.light = numpy.zeros(SIZE * SIZE, numpy.uint16)

    def move(self, warp):
        self.light = warp.moved(self.light)

    def draw(self, x, y, bright):
        """Points. One that is between four pixels lights up all of them, so slow lines do not tremble.
        bright: 0 to 255, more is cut off."""
        x, y = x.ravel() * CENTRE + CENTRE, y.ravel() * CENTRE + CENTRE
        is_inside = (x >= 0) & (y >= 0) & (x < SIZE - 1) & (y < SIZE - 1)
        bright = numpy.broadcast_to(bright, x.shape)[is_inside] * 1.6  # a point is thin, this makes up for it
        x, y = x[is_inside], y[is_inside]
        left, top = x.astype(numpy.intp), y.astype(numpy.intp)
        right_share, lower_share = x - left, y - top
        first = top * SIZE + left
        for step, share in ((0, (1 - right_share) * (1 - lower_share)), (1, right_share * (1 - lower_share)),
                            (SIZE, (1 - right_share) * lower_share), (SIZE + 1, right_share * lower_share)):
            light = (bright * share).clip(0, BRIGHTEST).astype(numpy.uint16)
            numpy.maximum.at(self.light, first + step, light)  # many points can lie in the same pixel
