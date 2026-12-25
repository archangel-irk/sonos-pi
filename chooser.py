"""Which one of several is on the screen and under the knob. Only rules: no threads, no hardware.

It decides between Sonos and the PC, and between the Sonos speakers at home.

    - Of those that play, the one that was started last wins.
    - When nothing plays, the screen stays with the one that played last.
    - A choice made by hand holds until some music is started anew.
"""
import time

from playback import Playback

AUTO = "auto"


class Chooser:
    def __init__(self, first=None):
        """first: what played last before the program was started, shown until something else plays."""
        self._playbacks = {}
        self.shown = self.played_last = first
        self.manual = False  # True: somebody chose it by hand
        self._picked_at = 0

    @property
    def playback(self):
        """What the source on the screen is doing."""
        return self._playbacks.get(self.shown, Playback())

    @property
    def online(self):
        return [name for name, playback in self._playbacks.items() if playback.online]

    def update(self, name, playback):
        self._playbacks[name] = playback
        if playback.playing and playback.started_at > self._picked_at:
            self.manual = False
        self._settle()

    def pick(self, name):
        """The choice by hand: the name of a source, or AUTO to leave it to the rules."""
        if name == AUTO:
            self.manual = False
        elif name in self.online:
            self.shown, self.manual, self._picked_at = name, True, time.monotonic()
        self._settle()

    def _settle(self):
        online = self.online
        if self.manual and self.shown in online:
            return
        self.manual = False
        playing = [name for name in online if self._playbacks[name].playing]
        if playing:
            self.shown = self.played_last = max(playing, key=lambda name: self._playbacks[name].started_at)
        elif self.played_last in online:
            self.shown = self.played_last
        elif online and self.shown not in online:
            self.shown = online[0]
