#!/usr/bin/env python3
"""Check the screen and the knob without a speaker. Stop sonosd first.

Shows cover.jpg with a number on it; turning the knob changes the number and the knob's colour.
"""
import os
import signal

import display
import volume_knob

count = 0


def turned(delta):
    global count
    count += delta
    print("knob: {:+d}, now {}".format(delta, count))
    display.display_volume(count)


display.display_volume(count)
display.display_local_image_file(os.path.join(os.path.dirname(os.path.abspath(__file__)), "cover.jpg"))
volume_knob.listen_volume_change(turned)
signal.pause()
