"""The round screen itself: send a picture to it, set its lamp.

It has a thread of its own, because sending a whole picture takes 15 ms: meanwhile the display thread
already draws the next one. Each picture is compared with the one on the panel and only the rectangle
that differs is sent: redrawing all 240x240 pixels for every step of the knob was seen as flicker.
"""
import queue
import threading

import numpy
import st7789

import lamp

# 1.3" round LCD in the SPI slot of a Breakout Garden Mini
_panel = st7789.ST7789(
    width=240,
    height=240,
    rotation=0,
    port=0,                       # SPI port
    cs=st7789.BG_SPI_CS_FRONT,    # which device on that port
    dc=9,                         # GPIO pin: is this byte a command or a pixel
    spi_speed_hz=80 * 1000 * 1000,
    offset_top=40,                # the chip has memory for 320 rows, the glass shows the middle ones
)

# The panel lights its rows one after another, sixty times a second. The library sets it up so that
# rows and columns change places and the rows go from the bottom to the top. A new picture is then
# written across the way they light up, and in every moving picture a slanting line runs between the
# old half and the new one. 0 means: rows are rows, from the top to the bottom. Now the writing and the
# lighting go the same way at nearly the same speed, and the two seldom meet.
_panel.command(st7789.ST7789_MADCTL)
_panel.data(0)

_jobs = queue.Queue(maxsize=1)  # what to do next: a picture to send, or a number for the lamp

_seen = None                    # the picture that people see now, None: dark

_lock = threading.Lock()        # close() comes from another thread; it guards everything below
_shown = None                   # pixels now in the panel's memory, None: unknown
_brightness = 100               # percent. The library turns the panel on
_closed = False


def show(picture, seen=None):
    """picture: 240x240 colours, see savers/pixels.py. seen: what seen() returns in place of it.

    Waits only if the panel is a picture behind."""
    # A copy: whoever drew it may already draw the next one into the same memory.
    _jobs.put((picture.copy(), seen))


def light(brightness):
    """brightness: percent, 0 is dark."""
    _jobs.put(brightness)


def seen():
    """The picture on the panel for the window on the PC, None: it is dark. Each new one is a new array."""
    return _seen


def close():
    """Dark at once and for good. For the very end of the program."""
    global _closed
    with _lock:
        _set_light(0)
        _closed = True


def _loop():
    global _seen
    looks = None  # the last picture as the window should see it
    while True:
        job = _jobs.get()
        try:
            with _lock:
                if _closed:
                    pass
                elif isinstance(job, tuple):
                    picture, instead = job
                    _send(picture)
                    looks = _shown if instead is None else instead
                else:
                    _set_light(job)
                _seen = looks if _brightness else None
        except Exception as error:
            # A dead thread would leave the screen frozen until somebody notices.
            print("Panel failed: {!r}".format(error))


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
    _write(numpy.ascontiguousarray(pixels[top:bottom + 1, left:right + 1]))
    _shown = pixels


def _write(pixels):
    """The same as _panel.data(), but a whole picture takes 15 ms instead of 35.

    The library turns the bytes into a list of Python numbers, and while Python does that, no other
    thread can run. Here the system reads them right from the memory of the array.
    """
    _panel.set_pin(_panel._dc, True)  # what follows are pixels, not a command
    _panel._spi.writebytes2(pixels)


def _set_light(brightness):
    global _brightness
    if brightness == _brightness:
        return
    if not _brightness:
        _panel.command(st7789.ST7789_DISPON)
    lamp.shine(brightness)
    if not brightness:
        _panel.command(st7789.ST7789_DISPOFF)
    _brightness = brightness


# The panel may have something old in its memory: dark until the first picture.
lamp.start()
_set_light(0)
threading.Thread(target=_loop, name="panel", daemon=True).start()
