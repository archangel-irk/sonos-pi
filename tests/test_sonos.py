"""The Sonos speakers at home, played by fakes that are switched on, grouped and unplugged by the tests."""
import threading
import time
import unittest
from unittest import mock

from helpers import wait_until

from PIL import Image

import sonos
import sonos_home


class FakeSpeaker:
    group = None
    boot_seqnum = 1

    def __init__(self, name="Kitchen", playing=True):
        self.player_name = self.ip_address = name
        self.volume, self.mute, self.art = 20, False, ""
        self.state = "PLAYING" if playing else "PAUSED_PLAYBACK"
        self.broken = False
        self.queue = None
        self.subscriptions = []
        self.visible_zones = {self}
        self.zone_group_state = mock.Mock()
        self.avTransport = self.renderingControl = self.groupRenderingControl = self

    def subscribe(self, auto_renew, event_queue):
        if self.broken:
            raise OSError("no route")
        self.queue = event_queue
        subscription = mock.Mock(is_subscribed=True)
        self.subscriptions.append(subscription)
        return subscription

    def report(self):
        """Send an event."""
        self.queue.put(None)

    def get_current_transport_info(self):
        if self.broken:
            raise OSError("no route")
        return {"current_transport_state": self.state}

    def get_current_track_info(self):
        return {"album_art": self.art}

    def set_relative_volume(self, steps):
        if self.broken:
            raise OSError("no route")
        self.volume += steps
        return self.volume


class FakeGroup:
    """Its first member leads."""

    def __init__(self, *members):
        self.members, self.coordinator = set(members), members[0]
        self.volume, self.mute = 50, False
        for member in members:
            member.group = self
            member.visible_zones = set(members)

    def set_relative_volume(self, steps):
        self.volume += steps
        return self.volume


class WithoutWaiting(unittest.TestCase):
    def setUp(self):
        for patch in (mock.patch.object(sonos_home, "SEARCH_EVERY", 0.05),
                      mock.patch.object(sonos, "CHECK_EVERY", 0.1),
                      mock.patch.object(sonos, "KNOB_IS_RIGHT_FOR", 0.3),
                      mock.patch.object(sonos, "TRY_AGAIN_AFTER", 0.05),
                      mock.patch("builtins.print")):
            patch.start()
            self.addCleanup(patch.stop)
        sonos.SonosSpeaker._knob_is_right_until = 0.0
        self.seen = []

    def soon(self, condition, message=None):
        self.assertTrue(wait_until(condition), message or (self.seen and self.seen[-1]))


class OneSpeaker(WithoutWaiting):
    def setUp(self):
        super().setUp()
        self.device = FakeSpeaker()
        self.speaker = sonos.SonosSpeaker("Kitchen", self.device, self.seen.append)
        self.thread = threading.Thread(target=self.speaker.run, daemon=True)
        self.thread.start()
        self.addCleanup(self.unplug)
        self.soon(lambda: self.seen)

    def unplug(self):
        self.device.broken = True
        self.device.report()  # it may be waiting for the next check
        self.thread.join(3)
        self.assertFalse(self.thread.is_alive())

    def test_first_report_is_complete(self):
        first = self.seen[0]
        self.assertEqual((first.online, first.playing, first.volume), (True, True, 20))

    def test_event_and_lost_event(self):
        self.device.volume = 33
        self.device.report()
        self.soon(lambda: self.seen[-1].volume == 33)
        self.device.state = "PAUSED_PLAYBACK"  # nobody reports it
        self.soon(lambda: not self.seen[-1].playing)

    def test_old_answer_does_not_undo_the_knob(self):
        self.device.mute = True
        self.soon(lambda: self.seen[-1].muted)
        self.speaker.change_volume(5)
        self.assertEqual((self.seen[-1].volume, self.seen[-1].muted), (25, False))
        self.device.volume = 24  # the speaker did not get to the last step yet
        self.device.report()
        time.sleep(0.15)
        self.assertEqual(self.seen[-1].volume, 25)

    def test_the_screen_does_not_wait_for_the_network(self):
        self.soon(lambda: self.seen and self.seen[-1].volume == 20)
        while_it_asks = []

        def slow(steps):
            while_it_asks.append((self.seen[-1].volume, self.seen[-1].asked_at > 0))
            return 27  # the speaker knows better

        with mock.patch.object(self.device, "set_relative_volume", slow):
            self.speaker.change_volume(5)
        self.assertEqual(while_it_asks, [(25, True)])
        self.assertEqual((self.seen[-1].volume, self.seen[-1].asked_at), (27, 0))

    def test_a_turn_that_does_not_arrive_is_taken_back(self):
        self.soon(lambda: self.seen and self.seen[-1].volume == 20)
        with mock.patch.object(self.device, "set_relative_volume", side_effect=OSError("no route")):
            self.speaker.change_volume(5)
        self.assertEqual([(one.volume, one.asked_at > 0) for one in self.seen[-2:]], [(25, True), (20, False)])

    def test_phone_right_after_the_knob(self):
        with mock.patch.object(sonos, "CHECK_EVERY", 60):
            self.device.report()  # from here on it waits a minute
            time.sleep(0.05)
            self.speaker.change_volume(5)
            self.device.volume = 21
            self.device.report()
            self.assertTrue(wait_until(lambda: self.seen[-1].volume == 21, seconds=1))

    def test_cover_stays_between_two_tracks(self):
        cover = Image.new("RGB", (240, 240))
        with mock.patch.object(sonos.covers, "load", lambda url: cover if url else None):
            self.device.art = "http://192.0.2.1/a.jpg"
            self.soon(lambda: self.seen[-1].cover is cover)
            self.device.art, self.device.state = "", "TRANSITIONING"
            time.sleep(0.25)
            self.assertIs(self.seen[-1].cover, cover)
            self.device.state = "STOPPED"
            self.soon(lambda: self.seen[-1].cover is None)

    def test_one_lost_answer_is_not_the_end(self):
        self.device.broken = True
        time.sleep(0.12)
        self.device.broken = False
        time.sleep(0.2)
        self.assertTrue(self.thread.is_alive())
        self.assertTrue(all(playback.online for playback in self.seen))

    def test_gone(self):
        self.device.broken = True
        self.speaker.change_volume(1)  # must not raise
        self.thread.join(3)
        self.assertFalse(self.seen[-1].online)
        self.assertEqual(self.seen[-1].volume, 20, "the light still shows the last volume")
        self.assertTrue(all(subscription.unsubscribe.called for subscription in self.device.subscriptions))

    def test_speaker_that_forgot_us(self):
        """Its subscription ended, or it had no power for a moment. The screen must not go dark."""
        def subscription_ends():
            self.device.subscriptions[0].is_subscribed = False

        def power_is_back():
            self.device.boot_seqnum += 1

        services = len(self.device.subscriptions)
        with mock.patch.object(sonos.time, "sleep", lambda seconds: None):
            for number, accident in enumerate((subscription_ends, power_is_back), start=2):
                accident()
                self.soon(lambda: len(self.device.subscriptions) == services * number)
        self.assertTrue(all(playback.online for playback in self.seen))


class Home(WithoutWaiting):
    def setUp(self):
        super().setUp()
        self.kitchen, self.bath = FakeSpeaker("Kitchen"), FakeSpeaker("Bath", playing=False)
        self.bath.volume = 40
        self.found = [self.kitchen, self.bath]
        self.over = False
        patch = mock.patch.object(sonos_home.soco, "discover", self.search)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(self.unplug_everything)

    def start(self, **options):
        self.home = sonos_home.SonosHome(self.seen.append, **options)
        self.thread = threading.Thread(target=self.home.run, daemon=True)
        self.thread.start()
        self.soon(lambda: len(self.home._playbacks) == len(self.found))

    def search(self):
        if self.over:
            raise SystemExit  # run() never returns by itself; this ends its thread quietly
        unplugged = mock.Mock()
        type(unplugged).player_name = mock.PropertyMock(side_effect=OSError("no route"))
        return [unplugged, *self.found]

    def unplug_everything(self):
        self.over = True
        self.thread.join(3)
        for device in self.found:
            device.broken = True
            if device.queue:
                device.report()
        self.soon(lambda: not self.home._speakers)

    def shows(self, name, volume):
        self.soon(lambda: self.home.shown == name and self.seen[-1].volume == volume, (name, volume))

    def test_the_one_that_was_started_last(self):
        self.start()
        self.shows("Kitchen", 20)
        self.assertEqual(self.home.names, ["Bath", "Kitchen"])
        self.bath.state = "PLAYING"
        self.shows("Bath", 40)
        self.home.change_volume(3)
        self.assertEqual((self.kitchen.volume, self.bath.volume), (20, 43))
        self.bath.state = "STOPPED"
        self.shows("Kitchen", 20)

    def test_a_group_is_shown_as_its_leader_and_turned_as_one(self):
        self.start()
        self.shows("Kitchen", 20)
        group = FakeGroup(self.bath, self.kitchen)
        self.bath.state = "PLAYING"
        self.shows("Bath", 50)
        self.assertTrue(self.seen[-1].playing)
        self.home.change_volume(-5)
        self.assertEqual((group.volume, self.bath.volume, self.kitchen.volume), (45, 40, 20))

    def test_a_stereo_pair_is_not_a_group(self):
        FakeGroup(self.kitchen, FakeSpeaker("Kitchen"))
        self.kitchen.visible_zones = {self.kitchen}
        self.start()
        self.shows("Kitchen", 20)

    def test_a_pinned_speaker_stays_and_is_alone_under_the_knob(self):
        group = FakeGroup(self.kitchen, self.bath)
        self.start()
        self.shows("Kitchen", 50)
        self.home.pin("Bath")
        self.shows("Bath", 40)
        self.assertTrue(self.seen[-1].playing, "it repeats what the leader plays")
        self.home.change_volume(1)
        self.assertEqual((group.volume, self.bath.volume), (50, 41))
        self.home.pin(None)
        self.shows("Kitchen", 50)

    def test_a_pinned_speaker_hears_of_a_new_track_from_its_leader(self):
        FakeGroup(self.kitchen, self.bath)
        with mock.patch.object(sonos, "CHECK_EVERY", 60), mock.patch.object(sonos.covers, "load", lambda url: url):
            self.start(pinned="Bath")
            self.shows("Bath", 40)
            self.soon(lambda: self.kitchen.queue and self.bath.queue)
            self.kitchen.art = "the next track"
            self.kitchen.report()
            self.soon(lambda: self.seen[-1].cover == "the next track")

    def test_a_group_that_was_made_in_the_silence(self):
        self.kitchen.state = "STOPPED"
        self.start(played_last="Bath")
        self.shows("Bath", 40)
        group = FakeGroup(self.kitchen, self.bath)
        self.shows("Bath", 50)
        group.volume = 70  # with a phone
        self.shows("Bath", 70)

    def test_the_leader_leaves_and_the_music_goes_on(self):
        self.bath.volume = 50  # nothing but the leader changes
        group = FakeGroup(self.kitchen, self.bath)
        self.start()
        self.shows("Kitchen", 50)
        self.soon(lambda: self.home._playbacks["Bath"].playing)
        self.kitchen.group, self.kitchen.state = None, "STOPPED"
        group.members, group.coordinator, self.bath.state = {self.bath}, self.bath, "PLAYING"
        self.bath.visible_zones = {self.bath}
        self.shows("Bath", 50)

    def test_a_new_leader_of_old_music_was_not_started_now(self):
        attic = FakeSpeaker("Attic", playing=False)
        self.found.append(attic)
        group = FakeGroup(self.kitchen, self.bath)
        self.start()
        self.soon(lambda: self.home._playbacks["Bath"].playing)
        attic.state, attic.volume = "PLAYING", 10
        self.shows("Attic", 10)
        self.kitchen.group = None
        group.members, group.coordinator, self.bath.state = {self.bath}, self.bath, "PLAYING"
        self.soon(lambda: self.home._playbacks["Bath"].leads)
        self.assertEqual(self.home.shown, "Attic")

    def test_pinning_is_not_a_start(self):
        self.start()
        self.shows("Kitchen", 20)
        self.bath.state = "PLAYING"
        self.shows("Bath", 40)
        started_at = self.seen[-1].started_at
        self.home.pin("Kitchen")
        self.shows("Kitchen", 20)
        self.assertLess(self.seen[-1].started_at, started_at)

    def test_a_new_name(self):
        self.start()
        self.shows("Kitchen", 20)
        self.kitchen.player_name = "Balcony"
        self.shows("Balcony", 20)
        self.assertNotIn("Kitchen", self.home._speakers)

    def test_the_one_that_played_last_before_a_restart(self):
        self.kitchen.state = "STOPPED"
        self.start(played_last="Bath")
        self.shows("Bath", 40)

    def test_pinned_from_the_start_but_switched_off(self):
        self.start(pinned="Garage")
        time.sleep(0.1)
        self.assertEqual((self.home.shown, self.home.names), ("Garage", ["Bath", "Garage", "Kitchen"]))
        self.assertFalse(any(playback.online for playback in self.seen))
        self.home.change_volume(1)  # must not raise
        self.assertEqual((self.kitchen.volume, self.bath.volume), (20, 40))
        self.found.append(FakeSpeaker("Garage"))
        self.shows("Garage", 20)

    def test_unplugged_and_plugged_in_again(self):
        self.start()
        self.shows("Kitchen", 20)
        self.kitchen.broken = True
        self.shows("Bath", 40)
        self.soon(lambda: "Kitchen" not in self.home._speakers)
        self.kitchen.broken = False
        self.soon(lambda: self.home._playbacks["Kitchen"].online)
        self.shows("Kitchen", 20)

    def test_a_short_loss_is_not_a_new_start(self):
        self.start()
        self.bath.state = "PLAYING"
        self.shows("Bath", 40)
        started_at = self.seen[-1].started_at
        self.bath.broken = True
        self.shows("Kitchen", 20)
        self.soon(lambda: "Bath" not in self.home._speakers)
        self.bath.broken = False
        self.shows("Bath", 40)
        self.assertEqual(self.seen[-1].started_at, started_at)

    def test_found_but_does_not_answer(self):
        self.bath.broken = True
        self.start_without_bath()
        self.bath.broken = False
        self.soon(lambda: "Bath" in self.home.names, "it is tried again at every search")

    def start_without_bath(self):
        self.home = sonos_home.SonosHome(self.seen.append)
        self.thread = threading.Thread(target=self.home.run, daemon=True)
        self.thread.start()
        self.shows("Kitchen", 20)


if __name__ == "__main__":
    unittest.main()
