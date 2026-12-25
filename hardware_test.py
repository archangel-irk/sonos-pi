#!/usr/bin/env python3
"""Check the screen and the knob without a speaker. Stop sonosd first.

Shows cover.jpg with a number and an icon. Turning the knob changes the number and the colour of
the light; the icon changes at every tenth number. Stop the turning and the light goes dim.
"""
import pathlib
import signal

from PIL import Image

import covers
import display
import knob_light
import volume_knob

volume = 30
with Image.open(pathlib.Path(__file__).with_name("cover.jpg")) as opened:
    cover = opened.convert("RGB").resize(covers.SIZE)


def show():
    knob_light.show(volume)
    display.show(cover, volume, source="pc" if volume // 10 % 2 else "sonos", is_playing=True)


def turned(steps):
    global volume
    volume = max(0, min(100, volume + steps))
    print("knob: {:+d}, now {}".format(steps, volume))
    knob_light.wake()
    show()


show()
knob_light.start()
volume_knob.listen(turned)
signal.pause()
