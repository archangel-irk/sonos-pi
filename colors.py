"""The colour of the knob for a volume.

Red is silence. From 1 to 100 the colour walks around the colour wheel from green through cyan and
blue to violet and never comes back to red, so red always means one thing.
"""
import colorsys

SILENCE = (1.0, 0.0, 0.0)  # red
UNKNOWN = (1.0, 1.0, 1.0)  # white

QUIETEST_HUE = 120  # degrees on the colour wheel: green
LOUDEST_HUE = 290   # violet


def color_of(volume, muted=False):
    """Return (red, green, blue), each from 0.0 to 1.0."""
    if volume is None:
        return UNKNOWN
    if muted or volume <= 0:
        return SILENCE
    share = (min(volume, 100) - 1) / 99  # 0.0 at volume 1, 1.0 at volume 100
    hue = QUIETEST_HUE + share * (LOUDEST_HUE - QUIETEST_HUE)
    return colorsys.hsv_to_rgb(hue / 360, 1.0, 1.0)
