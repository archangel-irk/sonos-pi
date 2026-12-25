"""Which source is on the screen and under the knob. Only rules here: no threads, no hardware.

    - The one that was started last wins.
    - When it stops and the other still plays, the other gets the screen.
    - A choice made by hand holds until some music is started anew.
    - When nothing plays, the screen stays with the last one.
"""
from playback import Playback

AUTO = "auto"


class Chooser:
    def __init__(self, names):
        self._playbacks = {name: Playback() for name in names}
        self.shown = names[0]
        self.manual = False  # True: somebody chose it by hand

    @property
    def playback(self):
        """What the source on the screen is doing."""
        return self._playbacks[self.shown]

    @property
    def online(self):
        return [name for name, playback in self._playbacks.items() if playback.online]

    def update(self, name, playback):
        before = self._playbacks[name]
        self._playbacks[name] = playback
        # A source that comes back on the network with its music already playing was not started by
        # anybody now, so "before.online": it must not take the screen from the other one.
        if before.online and not before.playing and playback.playing:
            self.shown, self.manual = name, False
        else:
            self._settle()

    def pick(self, name):
        """The choice by hand: the name of a source, or AUTO to leave it to the rules."""
        if name == AUTO:
            self.manual = False
            self._settle()
        elif name in self.online:
            self.shown, self.manual = name, True

    def _settle(self):
        """Leave the shown source if there is a reason to."""
        online = self.online
        playing = [name for name in online if self._playbacks[name].playing]
        if self.shown in playing or (self.manual and self.shown in online):
            return
        if playing:
            self.shown, self.manual = playing[0], False
        elif online and self.shown not in online:
            self.shown, self.manual = online[0], False
