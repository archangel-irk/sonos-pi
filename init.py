#!/usr/bin/env python3
"""The program starts here. This file only connects the parts:

    the knob is turned    ->  the speaker gets a new volume
    the speaker changed   ->  the screen and the light in the knob show it

How a part works is in its own file; README.md says which file does what.
"""
import os
import signal
import sys

import display
import knob_light
import last_volume
import volume_knob
from sonos import SonosSpeaker

SPEAKER_NAME = os.environ.get("SONOS_SPEAKER", "Sonos PC")


def knob_turned(steps):
    knob_light.wake()  # first: the answer of the speaker takes longer
    speaker.change_volume(steps)
    display.wake()


def speaker_changed(playback):
    if playback.volume is not None:
        knob_light.show(playback.volume, playback.muted)
        last_volume.remember(playback.volume, playback.muted)
    if playback.online:
        display.show(playback.cover, playback.volume, source="sonos", stay_on=playback.playing)
    else:
        display.turn_off()  # the light stays: it shows the last volume


speaker = SonosSpeaker(SPEAKER_NAME, on_change=speaker_changed)

# systemd stops a service with SIGTERM. As an exception it lets "finally" below do its work.
signal.signal(signal.SIGTERM, lambda number, frame: sys.exit(0))

try:
    knob_light.show(*last_volume.load())
    knob_light.start()
    volume_knob.listen(knob_turned)
    speaker.run()
finally:
    display.close()
    last_volume.save()
