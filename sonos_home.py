"""All Sonos speakers at home as one source: the one that was started last, or a pinned one.

Every speaker is followed all the time, because only so we notice that another one was started.
Between them decides chooser.py, with the same rules as between Sonos and the PC.
"""
import threading
import time
from dataclasses import replace
from functools import partial

import soco

from chooser import Chooser
from playback import Playback
from sonos import SonosSpeaker, describe

SEARCH_EVERY = 15  # seconds


class SonosHome:
    def __init__(self, on_change, pinned=None, played_last=None):
        """pinned: the name of the only speaker to show, None: the one that plays."""
        self._on_change = on_change
        self.pinned = pinned
        self._speakers = {}   # by name, only those that are on the network
        self._playbacks = {}  # by name, all that were ever seen
        self._chooser = Chooser(played_last)
        self._lock = threading.Lock()  # every speaker reports from its own thread

    @property
    def shown(self):
        """The name of the speaker, None: none was found yet."""
        return self.pinned or self._chooser.shown

    @property
    def played_last(self):
        return self._chooser.played_last

    @property
    def names(self):
        names = set(self._playbacks)
        if self.pinned:
            names.add(self.pinned)
        return sorted(names)

    def run(self):
        """Look for speakers that were switched on. Never returns."""
        while True:
            for device in _speakers_on_the_network():
                self._add(device)
            time.sleep(SEARCH_EVERY)

    def change_volume(self, steps):
        """Called from the knob's thread."""
        speaker = self._speakers.get(self.shown)
        if speaker is not None:
            speaker.change_volume(steps)

    def pin(self, name):
        """name: None to follow the one that plays."""
        with self._lock:
            self.pinned = name
            for speaker in self._speakers.values():
                self._aim(speaker)
                speaker.look_again()
            self._report()

    def _add(self, device):
        try:
            name = device.player_name
        except Exception:
            return  # unplugged a minute ago, the other speakers still have it on their list
        if name in self._speakers:
            return
        before = self._playbacks.get(name, Playback())
        speaker = SonosSpeaker(name, device, partial(self._changed, name), before.started_at)
        with self._lock:
            self._aim(speaker)
            self._speakers[name] = speaker
        threading.Thread(target=self._follow, args=(speaker,), name=name, daemon=True).start()

    def _follow(self, speaker):
        try:
            speaker.run()
        finally:
            with self._lock:
                del self._speakers[speaker.name]  # the next search may find it again

    def _aim(self, speaker):
        """The pinned speaker is alone under the knob, the others take their group along."""
        speaker.whole_group = speaker.name != self.pinned

    def _changed(self, name, playback):
        with self._lock:
            self._playbacks[name] = playback
            if name != self.pinned and self.pinned in self._speakers:
                # It may be in the same group, and there only the leader hears of a new track.
                self._speakers[self.pinned].look_again()
            # The leader is chosen for its whole group, the others in it do not take part.
            self._chooser.update(name, replace(playback, playing=playback.playing and playback.leads))
            self._report()

    def _report(self):
        self._on_change(self._playbacks.get(self.shown, Playback()))


def _speakers_on_the_network():
    try:
        return soco.discover() or ()
    except Exception as error:
        print("Cannot look for Sonos speakers: {}".format(describe(error)))
        return ()
