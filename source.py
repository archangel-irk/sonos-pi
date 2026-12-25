"""What every source of music has in common. A real one (sonos.py, pc.py) adds two methods:

    run()                  follow the source, never returns, gets a thread of its own
    change_volume(steps)   the knob was turned
"""
import threading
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
            playback = replace(self._playback, **changes)
            if playback != self._playback:
                self._playback = playback
                self._on_change(playback)
