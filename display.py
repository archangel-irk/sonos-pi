"""The round screen: puts frames on the panel and turns it off when nothing happens.

One thread draws. The functions other files call only write down what should be on the screen and
wake that thread, so fast turns of the knob collapse into the latest number instead of queueing up.
Only close() goes to the panel directly, because the program ends right after it. Each new frame is compared with the one already on the panel and only the rectangle
that differs is sent: redrawing all 240x240 pixels for every step of the knob was seen as flicker.
"""
import threading
import time
from dataclasses import dataclass

import numpy
import st7789
from PIL import Image

import picture

OFF_AFTER = 5 * 60  # seconds of silence without a change before the screen goes dark

# 1.3" round LCD in the SPI slot of a Breakout Garden Mini
_panel = st7789.ST7789(
    width=240,
    height=240,
    rotation=90,
    port=0,                       # SPI port
    cs=st7789.BG_SPI_CS_FRONT,    # which device on that port
    dc=9,                         # GPIO pin: is this byte a command or a pixel
    backlight=19,                 # GPIO pin of the lamp behind the panel
    spi_speed_hz=80 * 1000 * 1000,
    offset_left=40,
)


@dataclass(frozen=True)
class _Frame:
    cover: Image.Image | None
    volume: int | None
    source: str
    stay_on: bool


_changed = threading.Condition()  # guards the two lines below and wakes the thread
_wanted = None                    # the frame that should be on the screen, None: dark
_is_new = False

_panel_lock = threading.Lock()    # guards the panel and the three lines below
_shown = None                     # pixels now in the panel's memory, None: unknown
_is_on = True                     # the library turns the panel on
_closed = False


def show(cover, volume, source, stay_on):
    """stay_on: music is playing, so do not count down to darkness."""
    _want(_Frame(cover, volume, source, stay_on))


def wake():
    """The knob is being turned: light up again, even if the number did not change (0 or 100)."""
    global _is_new
    with _changed:
        _is_new = True
        _changed.notify()


def turn_off():
    _want(None)


def close():
    """Dark at once and for good. For the very end of the program."""
    global _closed
    with _panel_lock:
        _switch(False)
        _closed = True


def _want(frame):
    global _wanted, _is_new
    with _changed:
        _wanted, _is_new = frame, True
        _changed.notify()


def _loop():
    global _is_new
    drawn = None   # the frame on the panel
    off_at = None  # the moment to go dark, None: no countdown
    while True:
        with _changed:
            if not _is_new:
                _changed.wait(None if off_at is None else max(0, off_at - time.monotonic()))
            frame, is_new = _wanted, _is_new
            _is_new = False

        try:
            if is_new and frame is not None:
                off_at = None if frame.stay_on else time.monotonic() + OFF_AFTER
                if frame != drawn:
                    drawn = None  # until it succeeds
                    _draw(frame)
                    drawn = frame
                _light(True)
            elif is_new or (off_at is not None and time.monotonic() >= off_at):
                off_at = None
                _light(False)
        except Exception as error:
            # A dead thread would leave the screen frozen until somebody notices.
            print("Display failed: {!r}".format(error))


def _draw(frame):
    image = picture.draw(frame.cover, frame.volume, frame.source)
    # The panel wants 16 bits for a pixel, turned the way its memory is laid out.
    data = _panel.image_to_data(image, 90)
    pixels = numpy.frombuffer(data, dtype=numpy.uint16).reshape(_panel.height, _panel.width)
    with _panel_lock:
        _send(pixels)


def _light(on):
    with _panel_lock:
        if not _closed:
            _switch(on)


def _send(pixels):
    """Send the smallest rectangle that holds every pixel that differs."""
    global _shown
    if _shown is None:
        left, top, right, bottom = 0, 0, _panel.width - 1, _panel.height - 1
    else:
        differs = pixels != _shown
        rows = numpy.flatnonzero(differs.any(axis=1))
        if rows.size == 0:
            return
        columns = numpy.flatnonzero(differs.any(axis=0))
        left, top, right, bottom = int(columns[0]), int(rows[0]), int(columns[-1]), int(rows[-1])
    _shown = None  # unknown until the transfer is complete
    _panel.set_window(left, top, right, bottom)
    _panel.data(pixels[top:bottom + 1, left:right + 1].tobytes())
    _shown = pixels


def _switch(on):
    global _is_on
    if on == _is_on:
        return
    if on:
        _panel.command(st7789.ST7789_DISPON)
        _panel.set_backlight(1)
    else:
        _panel.set_backlight(0)
        _panel.command(st7789.ST7789_DISPOFF)
    _is_on = on


# The panel starts lit, with whatever was in its memory: dark until the first frame.
_switch(False)
threading.Thread(target=_loop, name="display", daemon=True).start()
