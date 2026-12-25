"""One Sonos speaker: find it, follow it, change its volume.

The speaker tells us that something changed by an event; we do not take the event apart, we ask the
speaker what is true now. Every CHECK_EVERY seconds we ask even without an event, so a lost one
heals itself. https://docs.python-soco.com
"""
import queue
import threading
import time
from dataclasses import replace

import soco

import covers
from playback import Playback

soco.config.REQUEST_TIMEOUT = 5  # seconds, the default of 20 is a long time to hold a knob

SEARCH_EVERY = 15  # seconds, while the speaker is off
CHECK_EVERY = 30   # seconds, while it is on
GIVE_UP_AFTER = 3  # failed questions in a row: the speaker is gone

# Turn the knob, and the speaker's reports about the earlier steps still arrive for a moment.
# Showing them would make the number jump back.
KNOB_IS_RIGHT_FOR = 2  # seconds


class SonosSpeaker:
    def __init__(self, name, on_change):
        """on_change(playback) must be quick: the knob waits for it."""
        self.name = name
        self._on_change = on_change
        self._playback = Playback()
        self._lock = threading.Lock()  # the knob's thread and run() both change the playback
        self._device = None            # None while the speaker is not there
        self._knob_is_right_until = 0.0
        self._said = None

    def run(self):
        """Look for the speaker, follow it until it is gone, start again. Never returns."""
        while True:
            try:
                # The network can be down, or a speaker can disappear in the middle of a search.
                device = soco.discovery.by_name(self.name)
                if device is None:
                    self._say("'{}' is not on the network, waiting for it".format(self.name))
                else:
                    self._follow(device)
            except Exception as error:
                self._say("Cannot follow '{}': {}".format(self.name, _describe(error)))
            self._update(online=False, playing=False)
            time.sleep(SEARCH_EVERY)

    def change_volume(self, steps):
        """Called from the knob's thread."""
        device = self._device
        if device is None:
            return
        self._knob_is_right_until = time.monotonic() + KNOB_IS_RIGHT_FOR
        try:
            device.mute = False  # a new volume does not unmute a speaker by itself
            volume = device.set_relative_volume(steps)
        except Exception as error:
            print("Volume not changed: {}".format(_describe(error)))
            self._knob_is_right_until = 0.0
            return
        self._knob_is_right_until = time.monotonic() + KNOB_IS_RIGHT_FOR
        self._update(volume=volume, muted=False)

    def _follow(self, device):
        """Return only by an exception: the speaker is gone."""
        events = queue.Queue()
        subscriptions = []
        try:
            for service in (device.avTransport, device.renderingControl):
                subscriptions.append(service.subscribe(auto_renew=True, event_queue=events))
            self._update(online=True, **self._read_track(device), **self._read_volume(device))
            self._device = device
            self._say("Following '{}' at {}".format(self.name, device.ip_address))
            failures = 0
            while True:
                changed = _wait_for_events(events, timeout=CHECK_EVERY)
                try:
                    if "AVTransport" in changed or not changed:
                        self._update(**self._read_track(device))
                    if "RenderingControl" in changed or not changed:
                        self._update(**self._read_volume(device))
                    failures = 0
                except Exception:
                    failures += 1
                    if failures == GIVE_UP_AFTER:
                        raise
                if not all(subscription.is_subscribed for subscription in subscriptions):
                    raise ConnectionError("the speaker dropped a subscription")
        finally:
            self._device = None
            for subscription in subscriptions:
                subscription.unsubscribe(strict=False)

    def _read_track(self, device):
        # In a group only its coordinator knows what is playing, the others just follow it.
        group = device.group
        leader = group.coordinator if group and group.coordinator else device
        state = leader.get_current_transport_info()["current_transport_state"]
        cover_url = leader.get_current_track_info()["album_art"]
        return {"playing": state in ("PLAYING", "TRANSITIONING"), "cover": covers.load(cover_url)}

    def _read_volume(self, device):
        volume, muted = device.volume, device.mute
        if time.monotonic() < self._knob_is_right_until:
            return {}
        return {"volume": volume, "muted": muted}

    def _update(self, **changes):
        with self._lock:
            playback = replace(self._playback, **changes)
            if playback != self._playback:
                self._playback = playback
                self._on_change(playback)

    def _say(self, message):
        """The search repeats for hours, and the journal needs every message once."""
        if message != self._said:
            print(message)
            self._said = message


def _describe(error):
    # Network errors carry an address in memory in their text, so each one would look new.
    return type(error).__name__ if isinstance(error, OSError) else repr(error)


def _wait_for_events(events, timeout):
    """Return the names of the services that reported a change, an empty set after the timeout."""
    names = set()
    try:
        while True:
            # Wait for the first event only. The rest of a burst is here already, and one question
            # to the speaker answers them all.
            event = events.get(timeout=0 if names else timeout)
            names.add(event.service.service_type)
    except queue.Empty:
        return names
