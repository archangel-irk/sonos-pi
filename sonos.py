"""One Sonos speaker while it is on the network: what it plays, its cover and its volume.

The speaker sends an event when something changes. We do not take the event apart, we ask the speaker
what is true now. Every CHECK_EVERY seconds we ask without an event too, so a lost one heals itself.
https://docs.python-soco.com
"""
import queue
import time
from dataclasses import replace

import soco
import soco.events

import covers
from source import Source

soco.config.REQUEST_TIMEOUT = 5  # seconds, the default of 20 is a long time to hold a knob
# A speaker that loses its power in the middle of a report must not keep our program from ending.
soco.events.EventServer.daemon_threads = True

CHECK_EVERY = 30     # seconds
TRY_AGAIN_AFTER = 5  # seconds, after a question without an answer
GIVE_UP_AFTER = 3    # failed questions in a row: the speaker is gone

# While the knob is turned, the speaker can answer a question we asked before the last step. Showing
# that number would make it jump back, so for a moment our own number is the right one.
KNOB_IS_RIGHT_FOR = 2  # seconds


class SonosSpeaker(Source):
    # One for all speakers: when the knob turns a group, each of them would ask its leader at every step.
    _knob_is_right_until = 0.0

    def __init__(self, name, device, on_change, started_at=0):
        """started_at: when its music was started, if we knew it before it was gone for a while."""
        super().__init__(on_change)
        self._playback = replace(self._playback, started_at=started_at)
        self.name = name
        self.whole_group = False  # the knob is for all speakers that play the same
        self._device = device
        self._events = queue.Queue()

    def run(self):
        """Follow the speaker. Returns when it is gone."""
        try:
            while True:
                self._follow()
                time.sleep(1)  # a speaker that always refuses to send events would keep us spinning
        except Exception as error:
            if self._playback.online:
                print("'{}' is gone: {}".format(self.name, describe(error)))
            self._update(online=False, playing=False)

    def look_again(self):
        self._events.put(None)

    def change_volume(self, steps):
        """Called from the knob's thread."""
        SonosSpeaker._knob_is_right_until = time.monotonic() + KNOB_IS_RIGHT_FOR
        before = self._playback
        if before.volume is not None:
            # The screen turns together with the knob, it does not wait for the network.
            self._update(volume=max(0, min(100, before.volume + steps)), muted=False, asked_at=time.monotonic())
        try:
            target = self._target()
            if before.muted:
                target.mute = False  # a new volume does not unmute a speaker by itself
            volume = target.set_relative_volume(steps)
        except Exception as error:
            print("Volume not changed: {}".format(describe(error)))
            SonosSpeaker._knob_is_right_until = 0.0
            self._update(volume=before.volume, muted=before.muted, asked_at=0)
            return
        SonosSpeaker._knob_is_right_until = time.monotonic() + KNOB_IS_RIGHT_FOR
        self._update(volume=volume, muted=False, asked_at=0)

    def _follow(self):
        """Returns when the speaker does not send us events any more. An exception: it is gone."""
        device = self._device
        # Before subscribing: while soco waits for a speaker that does not answer that, it holds up
        # the events of all the others.
        self._look()
        subscriptions = []
        try:
            for service in (device.avTransport, device.renderingControl, device.groupRenderingControl):
                subscriptions.append(service.subscribe(auto_renew=True, event_queue=self._events))
            # After losing its power the speaker counts one start more, and has forgotten who
            # subscribed. Without this number we would wait for its events until the next day.
            starts = device.boot_seqnum
            failures = 0
            while True:
                self._wait(TRY_AGAIN_AFTER if failures else CHECK_EVERY)
                try:
                    self._look()
                    if device.boot_seqnum != starts or not all(one.is_subscribed for one in subscriptions):
                        return
                    failures = 0
                except Exception:
                    failures += 1
                    if failures == GIVE_UP_AFTER:
                        raise
        finally:
            for subscription in subscriptions:
                subscription.unsubscribe(strict=False)

    def _wait(self, longest):
        """Until something happens and the knob rests. One question answers a whole burst of events."""
        try:
            self._events.get(timeout=longest)
            while (knob_rests_in := self._knob_is_right_until - time.monotonic()) > 0:
                time.sleep(knob_rests_in)
            while True:
                self._events.get_nowait()
        except queue.Empty:
            pass

    def _look(self):
        """Ask the speaker what is true now."""
        device = self._device
        device.zone_group_state.clear_cache()  # soco keeps it for 5 seconds, and the groups may be new
        if device.player_name != self.name:
            raise LookupError("its name is '{}' now".format(device.player_name))
        # In a group only its leader knows what is playing.
        group = device.group
        leader = group.coordinator if group and group.coordinator else device
        state = leader.get_current_transport_info()["current_transport_state"]
        facts = {"online": True, "playing": state in ("PLAYING", "TRANSITIONING"), "leads": leader is device}
        if self.whole_group and leader is not device and facts["playing"]:
            self._update(**facts)  # the leader is shown for all of them, nobody needs to know more
            return
        cover_url = leader.get_current_track_info()["album_art"]
        self._update(**facts, **self._volume())
        # The cover goes separately: its download can take seconds, and the rest must not wait.
        # Between two tracks there is no address for a moment, then the old cover stays.
        if cover_url or state != "TRANSITIONING":
            self._update(cover=covers.load(cover_url))

    def _volume(self):
        """Empty when the knob was turned just now."""
        asked_at = time.monotonic()
        target = self._target()
        volume, muted = target.volume, target.mute
        if asked_at < self._knob_is_right_until:
            return {}
        return {"volume": volume, "muted": muted}

    def _target(self):
        """What the knob turns. A speaker and a group of speakers understand the same commands."""
        group = self._device.group
        # Not member.is_visible: that asks every member, and one that sleeps would not answer.
        if self.whole_group and group and len(group.members & self._device.visible_zones) > 1:
            return group
        return self._device


def describe(error):
    # Network errors carry an address in memory in their text, so each one would look new.
    return type(error).__name__ if isinstance(error, OSError) else repr(error)
