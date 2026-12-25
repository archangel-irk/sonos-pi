"""The picture of a saver: a numpy array of 240 rows by 240 columns, one number for each pixel.

The number is the colour as the panel wants it: 16 bits, 5 for red, 6 for green, 5 for blue, the
high byte first. A saver that draws in few colours keeps only the number of the colour (0 to 255)
for each pixel and looks all of them up in a palette at the end: `table[picture]`. On this small
computer that is many times faster than calculating three channels.
"""
import numpy

SIZE = 240


def pack(rgb):
    """Turn an array of (red, green, blue), 0 to 255 each, into colours for the panel."""
    rgb = numpy.asarray(rgb, dtype=numpy.uint16)
    red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    return ((red & 0xF8) << 8 | (green & 0xFC) << 3 | blue >> 3).byteswap()


def unpack(picture):
    """The way back, for a preview on a normal computer. Return an array of (red, green, blue)."""
    colour = picture.byteswap()
    channels = (colour >> 11 & 31) * 255 // 31, (colour >> 5 & 63) * 255 // 63, (colour & 31) * 255 // 31
    return numpy.stack(channels, axis=-1).astype(numpy.uint8)


def palette(*stops):
    """256 colours for the panel that flow from stop to stop: (0, (0, 0, 0)), (255, (255, 160, 0))."""
    places = [place for place, colour in stops]
    channels = [numpy.interp(range(256), places, [colour[i] for place, colour in stops]) for i in range(3)]
    return pack(numpy.stack(channels, axis=-1))
