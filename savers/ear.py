"""What a visualiser hears: the wave of the sound, and the beat."""
import math
from dataclasses import dataclass

import numpy

from savers import sound

SMOOTH = numpy.ones(9) / 9        # a wave without its finest teeth is a line and not a brush
DEEP = slice(1, 7)                # the tones of a bass drum in the transform, 23 to 141 Hz
LOUDER = 1.35                     # a beat is so much louder than what was before
PAUSE = 1.0                       # seconds of silence until the calm wave takes over
SILENT = numpy.zeros(sound.SAMPLES, numpy.float32)
ONE_WAVE = numpy.linspace(0, 2 * math.pi, sound.SAMPLES)


@dataclass
class Heard:
    wave: numpy.ndarray           # from -1 to 1
    beat: float                   # 1 at the beat, then it fades to 0
    is_new_beat: bool


class Ear:
    def __init__(self):
        self._gain = sound.Gain()
        self._usual = 0.1         # how loud the deep tones are at other times
        self._beat = 0.0
        self._heard_at = -PAUSE

    def listen(self, seconds):
        samples = sound.latest()
        if samples is None:
            samples = SILENT
        if numpy.abs(samples).max() > sound.QUIET:
            self._heard_at = seconds
        if seconds - self._heard_at >= PAUSE:
            return self._imagined(seconds)
        samples = self._gain.even(samples)
        deep = numpy.abs(numpy.fft.rfft(samples)[DEEP]).sum() / len(samples)
        is_new = deep > LOUDER * self._usual and self._beat < 0.4
        self._beat = 1.0 if is_new else self._beat * 0.85
        self._usual += 0.06 * (deep - self._usual)
        return Heard(numpy.convolve(samples, SMOOTH, "same"), self._beat, is_new)

    @staticmethod
    def _imagined(seconds):
        """In a silence there is a calm wave without a beat, so that something moves."""
        wave = (0.35 * math.sin(0.7 * seconds) * numpy.sin(3 * ONE_WAVE + 2 * seconds)
                + 0.2 * numpy.sin(5 * ONE_WAVE - 3 * seconds))
        return Heard(wave, 0.0, False)
