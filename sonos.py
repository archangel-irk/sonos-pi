"""One Sonos speaker: find it, follow it, change its volume.

The speaker tells us that something changed by an event; we do not take the event apart, we ask the
speaker what is true now. Every CHECK_EVERY seconds we ask even without an event, so a lost one
heals itself. https://docs.python-soco.com
"""
import queue
import time

import soco
import soco.events

import covers
from source import Source

soco.config.REQUEST_TIMEOUT = 5  # seconds, the default of 20 is a long time to hold a knob
# A speaker that loses its power in the middle of a report must not keep our program from ending.
soco.events.EventServer.daemon_threads = True

SEARCH_EVERY = 15    # seconds, while the speaker is off
CHECK_EVERY = 30     # seconds, while it is on
TRY_AGAIN_AFTER = 5  # seconds, after a question without an answer
GIVE_UP_AFTER = 3    # failed questions in a row: the speaker is gone

# While the knob is turned, the speaker can answer a question we asked before the last step. Showing
# that number would make it jump back, so for a moment our own number is the right one.
KNOB_IS_RIGHT_FOR = 2  # seconds


class _SubscribeAgain(Exception):
    """The speaker is there, but it does not send us events any more."""


class SonosSpeaker(Source):
    def __init__(self, name, on_change):
        super().__init__(on_change)
        self.name = name
        self._device = None            # None while the speaker is not there
        self._knob_is_right_until = 0.0
        self._said = None

    def run(self):
        """Look for the speaker, follow it until it is gone, start again. Never returns."""
        while True:
            try:
                # The network can be down, or a speaker can disappear in the middle of a search.
                device = _find(self.name)
                if device is None:
                    self._say("'{}' is not on the network, waiting for it".format(self.name))
                else:
                    self._follow(device)
            except _SubscribeAgain:
                time.sleep(1)  # not at once: a speaker that always refuses would keep us spinning
                continue       # and not offline: the music plays, the screen stays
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
        """Return only by an exception: the speaker is gone, or it forgot about us."""
        events = queue.Queue()
        subscriptions = []
        try:
            for service in (device.avTransport, device.renderingControl):
                subscriptions.append(service.subscribe(auto_renew=True, event_queue=events))
            # After losing its power the speaker counts one start more, and has forgotten who
            # subscribed. Without this number we would wait for its events until the next day.
            starts = device.boot_seqnum
            self._device = device
            self._report_track(device, online=True, **self._read_volume(device))
            self._say("Following '{}' at {}".format(self.name, device.ip_address))
            failures = 0
            volume_is_known = True
            while True:
                if failures:
                    wait = TRY_AGAIN_AFTER
                else:
                    wait = CHECK_EVERY if volume_is_known else KNOB_IS_RIGHT_FOR
                changed = _wait_for_events(events, timeout=wait)
                try:
                    if "RenderingControl" in changed or not changed:
                        volume = self._read_volume(device)
                        volume_is_known = bool(volume)
                        self._update(**volume)
                    if "AVTransport" in changed or not changed:
                        self._report_track(device)
                    has_restarted = device.boot_seqnum != starts
                except Exception:
                    failures += 1
                    if failures == GIVE_UP_AFTER:
                        raise
                    continue
                failures = 0
                if has_restarted or not all(subscription.is_subscribed for subscription in subscriptions):
                    raise _SubscribeAgain
        finally:
            self._device = None
            for subscription in subscriptions:
                subscription.unsubscribe(strict=False)

    def _report_track(self, device, **more):
        """more: what else belongs into the same report."""
        # In a group only its coordinator knows what is playing, the others just follow it.
        group = device.group
        leader = group.coordinator if group and group.coordinator else device
        state = leader.get_current_transport_info()["current_transport_state"]
        cover_url = leader.get_current_track_info()["album_art"]
        self._update(playing=state in ("PLAYING", "TRANSITIONING"), **more)
        # The cover goes separately: its download can take seconds, and the rest must not wait.
        # Between two tracks there is no address for a moment, then the old cover stays.
        if cover_url or state != "TRANSITIONING":
            self._update(cover=covers.load(cover_url))

    def _read_volume(self, device):
        """Return an empty dict when the knob was turned just now: ask again a little later."""
        asked_at = time.monotonic()
        volume, muted = device.volume, device.mute
        if asked_at < self._knob_is_right_until:
            return {}
        return {"volume": volume, "muted": muted}

    def _say(self, message):
        """The search repeats for hours, and the journal needs every message once."""
        if message != self._said:
            print(message)
            self._said = message


def _find(name):
    # soco.discovery.by_name() does the same, but one player that was unplugged a minute ago, and
    # is still on the list of the others, makes it fail for all of them.
    for device in soco.discover() or ():
        try:
            if device.player_name == name:
                return device
        except Exception:
            pass
    return None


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
