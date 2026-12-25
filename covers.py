"""Get the cover of an album from its address, ready for the screen.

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


# The cache keeps results, not errors: a failed download is tried again next time.
@functools.lru_cache(maxsize=KEEP)
def _download(url):
    with urllib.request.urlopen(url, timeout=TIMEOUT) as response:
        data = response.read()
    with Image.open(io.BytesIO(data)) as image:
        # fit() cuts a picture that is not square instead of squeezing it.
        return ImageOps.fit(image.convert("RGB"), SIZE)
