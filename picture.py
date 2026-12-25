"""What is drawn on the screen besides the cover and the volume: the icon of a source, and the question
whether a new PC may connect."""
import functools

from PIL import Image, ImageDraw, ImageFont

SIZE = 240

WHITE = (255, 255, 255)

SMOOTH = 4  # shapes are drawn this many times larger, then shrunk: that softens their edges


def question(name):
    """The screen while a new PC waits for permission, see pairing.py."""
    image = Image.new("RGB", (SIZE, SIZE))
    canvas = ImageDraw.Draw(image)
    lines = ((62, 20, "New PC:"), (100, 24, name), (150, 18, "turn right: allow"), (176, 18, "turn left: refuse"))
    for height, size, text in lines:
        canvas.text((SIZE // 2, height), text, anchor="mm", font=ImageFont.load_default(size=size), fill=WHITE)
    return image


@functools.cache  # drawn once for each source
def icon(source):
    radius = 26
    size = 2 * radius * SMOOTH
    sprite = Image.new("RGBA", (size, size))
    canvas = ImageDraw.Draw(sprite)
    canvas.ellipse((0, 0, size - 1, size - 1), fill=(0, 0, 0, 150))
    {"pc": _monitor, "sonos": _speaker}[source](canvas, size / 2, 14 * SMOOTH)
    return sprite.resize((2 * radius, 2 * radius), Image.LANCZOS)


def _monitor(canvas, c, s):
    """c: the centre of the icon, s: half of its width."""
    line = 3 * SMOOTH
    canvas.rounded_rectangle((c - s, c - s * .75, c + s, c + s * .45), radius=s * .15, outline=WHITE, width=line)
    canvas.line((c, c + s * .45, c, c + s * .85), fill=WHITE, width=line)
    canvas.line((c - s * .5, c + s * .85, c + s * .5, c + s * .85), fill=WHITE, width=line)


def _speaker(canvas, c, s):
    line = 3 * SMOOTH
    canvas.rounded_rectangle((c - s * .62, c - s, c + s * .62, c + s), radius=s * .18, outline=WHITE, width=line)
    canvas.ellipse((c - s * .17, c - s * .68, c + s * .17, c - s * .34), fill=WHITE)
    canvas.ellipse((c - s * .36, c - s * .08, c + s * .36, c + s * .64), outline=WHITE, width=line)

