"""Get the cover of an album ready for the screen, from its address or from a file in memory.

Covers live in memory only. /tmp on the Pi is memory too, so files there would eat the 415 MB this
board has, one album after another. Here the least recently used cover makes room for the next.
"""
import functools
import io
import urllib.request

from PIL import Image, ImageOps

SIZE = (240, 240)
TIMEOUT = 10  # seconds
KEEP = 20     # covers, about 170 KB each


def load(url):
    """Return the cover, or None when there is no address or the download fails."""
    if not url:
        return None
    try:
        return _download(url)
    except Exception as error:
        print("No cover from {}: {!r}".format(url, error))
        return None


def from_spotify(data):
    """data: the picture file that Windows has for the track. Return the cover, or None."""
    try:
        with Image.open(io.BytesIO(data), formats=("JPEG", "PNG")) as image:
            return ImageOps.fit(_without_frame(image.convert("RGBA")).convert("RGB"), SIZE)
    except Exception as error:
        print("No cover from the PC: {!r}".format(error))
        return None


# The cache keeps results, not errors: a failed download is tried again next time.
@functools.lru_cache(maxsize=KEEP)
def _download(url):
    with urllib.request.urlopen(url, timeout=TIMEOUT) as response:
        data = response.read()
    with Image.open(io.BytesIO(data)) as image:
        # fit() cuts a picture that is not square instead of squeezing it.
        return ImageOps.fit(image.convert("RGB"), SIZE)


def _without_frame(image):
    """Spotify gives Windows a cover of 234x234 inside a picture of 300x300, its logo below."""
    if image.size != (300, 300):
        return image
    for side in ((0, 0, 32, 234), (268, 0, 300, 234)):
        # One extreme pair (darkest, brightest) for each channel. They differ: this is a picture,
        # not an empty margin, so there is no frame.
        if any(high - low > 8 for low, high in image.crop(side).getextrema()):
            return image
    return image.crop((33, 0, 267, 234))
