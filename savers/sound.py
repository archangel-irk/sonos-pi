"""The sound that is playing now, for the savers that move with the music.

pc.py puts in the newest piece about thirty times a second, a saver takes it whenever it draws. Nobody
waits for the other, and there is no queue: an old sound would only make the picture late.
"""
import time

import numpy

RATE = 24000    # samples a second
SAMPLES = 1024  # in one piece: the last 43 milliseconds
GONE = 0.3      # seconds without a new piece: the sound was stopped, or the PC is away

QUIET = 0.002   # as a share of the loudest possible sample. Below it is only the noise of a silence
FORGET = 0.99   # of the loudest sample from picture to picture: after two seconds half of it is forgotten

_last = numpy.zeros(SAMPLES, numpy.float32), -GONE  # the newest piece and the moment when it came


def put(samples):
    """samples: from -1 to 1, the newest is the last one."""
    global _last
    _last = samples, time.monotonic()


def latest():
    """The newest SAMPLES samples from -1 to 1, or None if no sound comes."""
    samples, came_at = _last
    return samples if time.monotonic() - came_at < GONE else None


class Gain:
    """Turns quiet and loud music up to the same height, and leaves a silence flat.

    When the music gets louder it follows at once, or the picture would not fit on the screen. When it
    gets quieter it takes its time, or every pause between two notes would be blown up.
    """
    def __init__(self):
        self._loudest = QUIET

    def even(self, samples):
        """Return the samples so that the loudest of the last seconds is 1."""
        self._loudest = max(QUIET, self._loudest * FORGET, numpy.abs(samples).max())
        return samples / self._loudest
