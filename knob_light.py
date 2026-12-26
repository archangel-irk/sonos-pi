"""The light in the knob: always shows the volume, bright while the knob is turned, dim after that.

It stays on when the screen is dark. At a fifth of its power an LED ages very slowly.
"""
import threading
import time

import volume_knob
from colors import UNKNOWN, color_of

BRIGHT = 1.0
DIM = 0.2
BRIGHT_FOR = 3.0  # seconds after the last turn
FADE_STEP = 0.03  # seconds
FADE_STEPS = 20   # from bright to dim

_changed = threading.Condition()  # guards the lines below and wakes the thread
_color = UNKNOWN
_bright_until = 0.0
_chosen = 100     # percent: how bright its owner wants it
_brightest = 100  # percent, less at night


def show(volume, muted=False):
    """Set the colour. The brightness stays as it is."""
    global _color
    with _changed:
        _color = color_of(volume, muted)
        _changed.notify()


def wake():
    """The knob is being turned: be bright for a while."""
    global _bright_until
    with _changed:
        _bright_until = time.monotonic() + BRIGHT_FOR
        _changed.notify()


def use(chosen):
    """chosen: percent of all its brightness, for bright and for dim."""
    global _chosen
    with _changed:
        _chosen = chosen
        _changed.notify()


def dim(brightest):
    """brightest: percent. It never gets brighter than that."""
    global _brightest
    with _changed:
        _brightest = brightest
        _changed.notify()


def brightness(now, bright_until):
    """How bright to be, and in how many seconds to look again (None: when something changes)."""
    if now < bright_until:
        return BRIGHT, bright_until - now
    # Whole steps: between two of them the brightness is the same, so there is nothing to send.
    step = int((now - bright_until) / FADE_STEP)
    if step >= FADE_STEPS:
        return DIM, None
    return BRIGHT - (BRIGHT - DIM) * step / FADE_STEPS, FADE_STEP


def _loop():
    lit = None  # what the LEDs show now
    while True:
        with _changed:
            color = _color
            level, look_again = brightness(time.monotonic(), _bright_until)
            level *= min(_chosen, _brightest) / 100
            wanted = tuple(part * level for part in color)
            if wanted == lit:
                _changed.wait(look_again)
                continue
        try:
            volume_knob.set_light(*wanted)
            lit = wanted
        except Exception as error:
            print("Light failed: {!r}".format(error))
            time.sleep(1)


def start():
    threading.Thread(target=_loop, name="light", daemon=True).start()
