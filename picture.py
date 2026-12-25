"""Draw one frame of the screen: the cover, the volume, the icon of the source.

Nothing here knows about the hardware, so a frame can be drawn on any computer:

    python3 picture.py cover.jpg 35 frame.png
"""
import functools

from PIL import Image, ImageDraw, ImageFont

SIZE = 240

# The panel is round: its corners are cut off, its edges are widest in the middle.
VOLUME_AT = (231, 120)  # the right end of the number, half way down
ICON_AT = (120, 214)    # the centre of the icon, bottom centre

FONT = ImageFont.load_default(size=40)
BLACK = (0, 0, 0)
WHITE = (255, 255, 255)

SMOOTH = 4  # shapes are drawn this many times larger, then shrunk: that softens their edges


def draw(cover, volume, source):
    """cover: a 240x240 image or None; volume: a number or None; source: "sonos", "pc" or None."""
    image = cover.copy() if cover is not None else Image.new("RGB", (SIZE, SIZE))
    if source is not None:
        sprite = _icon(source)
        # The third argument is the mask: the sprite's own transparency.
        image.paste(sprite, (ICON_AT[0] - sprite.width // 2, ICON_AT[1] - sprite.height // 2), sprite)
    if volume is not None:
        # Black with a white outline can be read on any cover. anchor "rm": right end, middle.
        ImageDraw.Draw(image).text(VOLUME_AT, str(volume), anchor="rm", font=FONT,
                                   fill=BLACK, stroke_width=2, stroke_fill=WHITE)
    return image


def question(name):
    """The screen while a new PC waits for permission, see pairing.py."""
    image = Image.new("RGB", (SIZE, SIZE))
    canvas = ImageDraw.Draw(image)
    lines = ((62, 20, "New PC:"), (100, 24, name), (150, 18, "turn right: allow"), (176, 18, "turn left: refuse"))
    for height, size, text in lines:
        canvas.text((SIZE // 2, height), text, anchor="mm", font=ImageFont.load_default(size=size), fill=WHITE)
    return image


@functools.cache  # drawn once for each source
def _icon(source):
    radius = 17
    size = 2 * radius * SMOOTH
    sprite = Image.new("RGBA", (size, size))
    canvas = ImageDraw.Draw(sprite)
    canvas.ellipse((0, 0, size - 1, size - 1), fill=(0, 0, 0, 150))
    {"pc": _monitor, "sonos": _speaker}[source](canvas, size / 2, 9 * SMOOTH)
    return sprite.resize((2 * radius, 2 * radius), Image.LANCZOS)


def _monitor(canvas, c, s):
    """c: the centre of the icon, s: half of its width."""
    line = 2 * SMOOTH
    canvas.rounded_rectangle((c - s, c - s * .75, c + s, c + s * .45), radius=s * .15, outline=WHITE, width=line)
    canvas.line((c, c + s * .45, c, c + s * .85), fill=WHITE, width=line)
    canvas.line((c - s * .5, c + s * .85, c + s * .5, c + s * .85), fill=WHITE, width=line)


def _speaker(canvas, c, s):
    line = 2 * SMOOTH
    canvas.rounded_rectangle((c - s * .62, c - s, c + s * .62, c + s), radius=s * .18, outline=WHITE, width=line)
    canvas.ellipse((c - s * .17, c - s * .68, c + s * .17, c - s * .34), fill=WHITE)
    canvas.ellipse((c - s * .36, c - s * .08, c + s * .36, c + s * .64), outline=WHITE, width=line)


if __name__ == "__main__":
    import sys

    with Image.open(sys.argv[1]) as opened:
        draw(opened.convert("RGB").resize((SIZE, SIZE)), int(sys.argv[2]), "sonos").save(sys.argv[3])
