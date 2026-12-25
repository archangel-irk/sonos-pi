"""The screen: a cover with the volume number on it.

One thread owns the panel. The functions below only change the state and wake that thread, so
fast turns of the knob collapse into the latest value instead of queueing up. Each new frame is
compared with the one already on the panel and only the rectangle that differs is sent: redrawing
all 240x240 pixels for every step of the knob was visible as flicker.
"""
import threading
import time

import numpy
import st7789 as ST7789
from PIL import Image, ImageDraw, ImageFont

OFF_AFTER = 60 * 5  # seconds without a change before the screen goes dark

# 1.3" round LCD in the front slot of a Breakout Garden
disp = ST7789.ST7789(
    width=240,
    height=240,
    rotation=90,
    port=0,  # SPI port
    cs=ST7789.BG_SPI_CS_FRONT,  # SPI port Chip-select channel # BG_SPI_CS_BACK or BG_SPI_CS_FRONT
    dc=9,  # BCM pin used for data/command
    backlight=19,   # 18 for back BG slot, 19 for front BG slot.
    spi_speed_hz=80 * 1000 * 1000,
    offset_left=40
)

WIDTH = disp.width
HEIGHT = disp.height
FONT = ImageFont.load_default(size=40)

_changed = threading.Condition()  # guards the state
_panel = threading.Lock()         # guards the panel itself
_cover = Image.new("RGB", (WIDTH, HEIGHT))
_volume = "-"
_dirty = False

_shown = None      # pixels now in the panel's memory, None when unknown
_is_on = False


def _render(cover, volume):
    image = cover.copy()
    ImageDraw.Draw(image).text(
        (200, 200),
        anchor="rs",
        text=str(volume),
        font=FONT,
        fill=(0, 0, 0),
        stroke_width=2,
        stroke_fill=(255, 255, 255),
    )
    # RGB565, already turned the way the panel's memory is laid out
    data = disp.image_to_data(image, 90)
    return numpy.frombuffer(data, dtype=numpy.uint16).reshape(HEIGHT, WIDTH)


def _push(pixels):
    """Send what differs from the picture on the panel. Returns the number of pixels sent."""
    global _shown
    if _shown is None:
        x0, y0, x1, y1 = 0, 0, WIDTH - 1, HEIGHT - 1
    else:
        diff = pixels != _shown
        rows = numpy.flatnonzero(diff.any(axis=1))
        if rows.size == 0:
            return 0
        columns = numpy.flatnonzero(diff.any(axis=0))
        x0, y0, x1, y1 = int(columns[0]), int(rows[0]), int(columns[-1]), int(rows[-1])
    _shown = None  # unknown until the transfer is complete
    disp.set_window(x0, y0, x1, y1)
    disp.data(pixels[y0:y1 + 1, x0:x1 + 1].tobytes())
    _shown = pixels
    return (x1 - x0 + 1) * (y1 - y0 + 1)


def _switch(on):
    global _is_on
    if on == _is_on:
        return
    if on:
        disp.command(ST7789.ST7789_DISPON)
        disp.set_backlight(1)
    else:
        disp.set_backlight(0)
        disp.command(ST7789.ST7789_DISPOFF)
    _is_on = on


def _loop():
    global _dirty
    off_at = None
    while True:
        with _changed:
            while not _dirty:
                timeout = None if off_at is None else off_at - time.monotonic()
                if timeout is not None and timeout <= 0:
                    break
                _changed.wait(timeout)
            draw, _dirty = _dirty, False
            cover, volume = _cover, _volume
        if not draw:
            turn_off_display()
            off_at = None
            continue
        try:
            pixels = _render(cover, volume)
            with _panel:
                _push(pixels)
                _switch(True)
        except Exception as error:
            print("Display failed: {!r}".format(error))
        off_at = time.monotonic() + OFF_AFTER


def display_local_image_file(new_image_path):
    global _cover, _dirty
    print('Update image: {}'.format(new_image_path))
    with Image.open(new_image_path) as image:
        cover = image.convert("RGB").resize((WIDTH, HEIGHT))
    with _changed:
        _cover, _dirty = cover, True
        _changed.notify()


def display_volume(new_volume='-'):
    global _volume, _dirty
    print('Update volume: {}'.format(new_volume))
    with _changed:
        _volume, _dirty = new_volume, True
        _changed.notify()


def turn_off_display():
    with _panel:
        _switch(False)


# The library leaves the panel lit with whatever was in its memory: go dark until the first frame.
_is_on = True
turn_off_display()

threading.Thread(target=_loop, name="display", daemon=True).start()
