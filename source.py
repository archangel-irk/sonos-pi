"""What following one player of music has in common: a Sonos speaker (sonos.py), Spotify on the PC (pc.py).

Each adds two methods:

    run()                  follow the player, gets a thread of its own
    change_volume(steps)   the knob was turned
"""
import threading
import time
from dataclasses import replace

from playback import Playback


class Source:
    def __init__(self, on_change):
        """on_change(playback) must be quick: the knob waits for it."""
        self._on_change = on_change
        self._playback = Playback()
        self._lock = threading.Lock()  # the knob's thread and run() both change the playback

    def _update(self, **changes):
        """Report the new state, but only if something in it is really new."""
        with self._lock:
            before, after = self._playback, replace(self._playback, **changes)
            if after == before:
                return
            # A player that comes back on the network with its music already playing was not started by
            # anybody now, so "before.online": it must not take the screen from another one.
            if after.playing and before.online and not before.playing:
                after = replace(after, started_at=time.monotonic())
            self._playback = after
            self._on_change(after)
