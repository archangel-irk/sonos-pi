#!/usr/bin/env python3
"""The program starts here. This file only connects the parts:

    the knob is turned   ->  the source on the screen gets a new volume
    a source changed     ->  the chooser decides which one to show  ->  the screen and the light

How a part works is in its own file; README.md says which file does what.
"""
import os
import signal
import sys
import threading

import display
import knob_light
import memory
import mirror
import night
import picture
import savers
import settings
import thermometer
import volume_knob
from chooser import AUTO, Chooser
from pairing import Pairing
from pc import PcSource
from schedule import DARK
from sonos_home import SonosHome

before = memory.load()
chooser = Chooser(before.get("source", "sonos"))
# Every source reports from its own thread. One at a time, or two reports could mix on the screen.
lock = threading.Lock()

wishes = settings.load()
screen_now = DARK


def knob_turned(steps):
    knob_light.wake()  # first: the answer of the source takes longer
    if pairing.answer(steps):
        return
    # Without the lock here: change_volume() ends in source_changed(), and that one takes it.
    sources[chooser.shown].change_volume(steps)
    display.wake()


def source_changed(name, playback):
    with lock:
        chooser.update(name, playback)
        refresh()


def source_picked(name):
    display.try_out(None)  # whoever chooses what the cover shows wants to see the cover
    with lock:
        chooser.pick(name)
        refresh()


def speaker_pinned(name):
    """name: None for whichever plays."""
    sonos = sources["sonos"]
    if name is None or name in sonos.names:
        remember_wishes(speaker=name)
        display.try_out(None)
        # Without the lock here: pin() ends in source_changed(), and that one takes it.
        sonos.pin(name)


def question_changed():
    display.try_out(None)  # a saver would hide the question
    with lock:
        refresh()


def screen_changed(what, needs_sound):
    global screen_now
    with lock:
        screen_now = what
        refresh()
    sources["pc"].tell("listen", on=needs_sound)


def settings_picked(values):
    remember_wishes(**values)
    # Whoever changes a saver wants to see it. First this and then the new values: so a saver that is on
    # the screen just goes on, even if the new values would end it.
    for saver in values.get("options", {}).keys() & set(savers.NAMES):
        display.try_out(saver)
    use_settings()
    # The same with the light in the knob and with the night.
    chosen = values.get("controller", {}).keys()
    if chosen:
        knob_light.wake()
    if chosen - {settings.LIGHT.id}:
        night.show()
        display.try_out(None)


def remember_wishes(**values):
    global wishes
    with lock:
        wishes = wishes.changed(values)
        settings.save(wishes)


def use_settings():
    controller = wishes.of_controller()
    knob_light.use(controller["light"])
    night.use(controller["night"], int(controller["night_begins"]), int(controller["night_ends"]),
              controller["night_brightness"])
    display.use(wishes)
    sources["pc"].tell("settings", **wishes.described())


def brightest_changed(brightest):
    display.dim(brightest)
    knob_light.dim(brightest)


def restart():
    """systemd starts a program that has ended again, see sonosd.service."""
    os.kill(os.getpid(), signal.SIGTERM)


def refresh():
    """Bring the screen, the light and the PC in line with what is true now."""
    playback, sonos = chooser.playback, sources["sonos"]
    if playback.volume is not None:
        knob_light.show(playback.volume, playback.muted)
        memory.remember(volume=playback.volume, muted=playback.muted,
                        source=chooser.played_last, speaker=sonos.played_last)
    if pairing.asking is not None:
        display.show(picture.question(pairing.asking), volume=None, muted=False, source=None, is_playing=True)
    elif playback.online:
        display.show(playback.cover, playback.volume, playback.muted, chooser.shown, playback.playing,
                     playback.asked_at)
    else:
        display.turn_off()  # the light stays: it shows the last volume
    sources["pc"].tell("screen", source=chooser.shown, manual=chooser.manual, online=chooser.online,
                       now=screen_now, volume=playback.volume, muted=playback.muted, speaker=sonos.shown or "Sonos",
                       speakers=sonos.names, pinned=sonos.pinned)


pairing = Pairing(on_question=question_changed)
sources = {
    "sonos": SonosHome(on_change=lambda playback: source_changed("sonos", playback),
                       pinned=wishes.speaker, played_last=before.get("speaker")),
    "pc": PcSource(pairing, on_change=lambda playback: source_changed("pc", playback),
                   on_pick=source_picked, on_pin=speaker_pinned, on_settings=settings_picked,
                   on_try_out=display.try_out, on_watch=mirror.watch, on_restart=restart),
}

# systemd stops a service with SIGTERM. As an exception it lets "finally" below do its work.
signal.signal(signal.SIGTERM, lambda number, frame: sys.exit(0))
# "systemctl kill -s USR1 sonosd": a new version of the program for the PC was released just now.
signal.signal(signal.SIGUSR1, lambda number, frame: sources["pc"].look_for_update())

try:
    knob_light.show(before.get("volume"), before.get("muted", False))
    knob_light.start()
    display.listen(screen_changed)
    mirror.start(sources["pc"].show)
    use_settings()
    night.start(brightest_changed)
    thermometer.start()
    source_picked(AUTO)  # nothing is known yet: the first state for the screen and for the PC
    sources["pc"].tell("films", films=savers.films())
    volume_knob.listen(knob_turned)
    for name, source in sources.items():
        threading.Thread(target=source.run, name=name, daemon=True).start()
    threading.Event().wait()  # everything happens in the other threads; this one waits for SIGTERM
finally:
    display.close()
    memory.save()
