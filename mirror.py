"""Shows the window on the PC what is on the round screen, as long as somebody looks at that window.

Nothing here knows what the picture means. Whatever is drawn, a cover, a saver or the question to a
new PC, the window shows the same. Only the ring of the volume is missing: the window has its own.
"""
import io
import threading
import time

from PIL import Image

import panel

EVERY = 1 / 30  # seconds, as often as a saver moves
QUALITY = 90    # of the JPEG, 1 to 95

_NOTHING = object()  # not None, because None means: the screen is dark

_is_watched = threading.Event()
_last = _NOTHING     # what the window has


def watch(on):
    global _last
    if on:
        _last = _NOTHING  # a new window has nothing yet
        _is_watched.set()
    else:
        _is_watched.clear()


def start(send):
    """send(picture) gets the bytes of a JPEG file, or None when the screen is dark. It returns False
    if the picture did not go out."""
    threading.Thread(target=_loop, args=(send,), name="mirror", daemon=True).start()


def _loop(send):
    global _last
    due = 0
    while True:
        _is_watched.wait()
        seen = panel.seen()
        # "is not": every new picture is a new array, so nothing has to be compared pixel by pixel.
        if seen is not _last and send(None if seen is None else _jpeg(seen)):
            _last = seen
        due = max(due + EVERY, time.monotonic())  # the work for a picture is a part of its time
        time.sleep(max(0, due - time.monotonic()))


def _jpeg(picture):
    # "BGR;16" is how Pillow calls 16 bits with the low byte first; the panel wants the high one first.
    image = Image.frombytes("RGB", picture.shape, picture.byteswap().tobytes(), "raw", "BGR;16")
    file = io.BytesIO()
    # subsampling: by default a JPEG keeps only a quarter of the colour. Green letters on black get blurred.
    image.save(file, "JPEG", quality=QUALITY, subsampling=0)
    return file.getvalue()
