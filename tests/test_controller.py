"""Tests that need no Raspberry Pi and no speaker: the chip, the panel and the speaker are fakes.

    python3 -m unittest discover tests
"""
import io
import pathlib
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

from helpers import wait_until

import numpy
from PIL import Image

import colors
import picture

# volume_knob talks to the chip as soon as it is imported, so the library is replaced before that.
fake_chip = mock.MagicMock()
sys.modules["ioexpander"] = types.SimpleNamespace(IOE=lambda **settings: fake_chip, PWM="pwm")
import knob_light
import last_volume
import volume_knob
import sonos


class FakePanel(mock.MagicMock):
    width = height = 240


sys.modules["st7789"] = types.SimpleNamespace(
    ST7789=lambda **settings: FakePanel(), BG_SPI_CS_FRONT=1,
    ST7789_DISPON=1, ST7789_DISPOFF=0, ST7789_MADCTL=2)
import display
import mirror
import panel
import schedule


class Colors(unittest.TestCase):
    def test_silence_is_red(self):
        self.assertEqual(colors.color_of(0), (1, 0, 0))
        self.assertEqual(colors.color_of(50, muted=True), (1, 0, 0))

    def test_from_green_to_violet(self):
        self.assertEqual(colors.color_of(1), (0, 1, 0))
        red, green, blue = colors.color_of(100)
        self.assertEqual((green, blue), (0, 1))
        self.assertTrue(0.7 < red < 0.95)

    def test_no_other_volume_looks_red(self):
        for volume in range(1, 101):
            red, green, blue = colors.color_of(volume)
            self.assertEqual(max(green, blue), 1, volume)

    def test_unknown_is_white(self):
        self.assertEqual(colors.color_of(None), (1, 1, 1))


class Picture(unittest.TestCase):
    def test_number_stays_inside_the_round_panel(self):
        for volume in (0, 7, 88, 100):
            left, top, right, bottom = picture.draw(None, volume, None).getbbox()
            for x in (left, right - 1):
                for y in (top, bottom - 1):
                    self.assertLess((x - 119.5) ** 2 + (y - 119.5) ** 2, 120 ** 2, volume)

    def test_icons_differ_and_do_not_touch_the_cover(self):
        cover = Image.new("RGB", (240, 240), (200, 200, 200))
        before = cover.copy()
        self.assertNotEqual(picture.draw(cover, 5, "pc"), picture.draw(cover, 5, "sonos"))
        self.assertEqual(cover, before)


class Light(unittest.TestCase):
    def test_bright_then_fades_then_rests(self):
        self.assertEqual(knob_light.brightness(10, 13), (knob_light.BRIGHT, 3))
        fading, look_again = knob_light.brightness(13.3, 13)
        self.assertTrue(knob_light.DIM < fading < knob_light.BRIGHT)
        self.assertEqual(look_again, knob_light.FADE_STEP)
        self.assertEqual(knob_light.brightness(14, 13), (knob_light.DIM, None))


class LastVolume(unittest.TestCase):
    def test_saved_and_loaded(self):
        with tempfile.TemporaryDirectory() as folder:
            with mock.patch.object(last_volume, "_file", pathlib.Path(folder) / "volume.json"):
                self.assertEqual(last_volume.load(), (None, False))
                last_volume.remember(42, True)
                last_volume.save()
                self.assertEqual(last_volume.load(), (42, True))
                last_volume._file.write_text("[4")
                self.assertEqual(last_volume.load(), (None, False))


class Knob(unittest.TestCase):
    def test_turns_are_differences_and_errors_do_not_kill_it(self):
        fake_chip.get_interrupt.return_value = False
        # The last two: 90 steps down while the listener was busy, over the end of the counter.
        fake_chip.read_rotary_encoder.side_effect = [3, OSError("bus"), 1, -89, 77]
        turns = []

        def on_turn(steps):
            turns.append(steps)
            if len(turns) == 1:
                raise RuntimeError("a bug in the listener")

        with mock.patch("builtins.print"):
            self.turn_five_times(on_turn)
        self.assertEqual(turns, [3, -2, -90, -90])

    def turn_five_times(self, on_turn):
        volume_knob.listen(on_turn)
        self.assertTrue(wait_until(lambda: fake_chip.on_interrupt.called))
        pull = fake_chip.on_interrupt.call_args.args[0]
        for reads in range(1, 6):
            pull(4)
            self.assertTrue(wait_until(lambda: fake_chip.read_rotary_encoder.call_count >= reads))
        time.sleep(0.05)  # the last one is read, let it be reported


class FakeSaver:
    FPS = 50
    started = 0

    def __init__(self):
        FakeSaver.started += 1
        self.asked = []

    def frame(self, seconds):
        self.asked.append(seconds)
        return numpy.full((240, 240), len(self.asked), numpy.uint16)


class Display(unittest.TestCase):
    def setUp(self):
        self.saver = FakeSaver()
        self.told = []
        for patch in (mock.patch.object(display.savers, "find", lambda name: lambda **options: self.saver),
                      mock.patch.object(schedule, "AFTER_A_TURN", 0.1)):
            patch.start()
            self.addCleanup(patch.stop)
        display.listen(self.told.append)
        self.minutes(saver=None, saver_after=5, dark_after=0)
        display.try_out(None)  # the test before may have started it for a minute
        display.turn_off()
        self.assertTrue(wait_until(self.dark))
        self.told.clear()
        self.addCleanup(display.turn_off)

    def dark(self):
        return not panel._is_on

    def lit(self):
        return panel._is_on

    def minutes(self, options=None, **settings):
        display.use(types.SimpleNamespace(**settings, options_of=lambda saver: options or {}))

    def test_cover_then_saver_then_dark(self):
        self.minutes(saver="fake", saver_after=0.1 / 60, dark_after=0.4 / 60)
        display.show(None, 10, "sonos", is_playing=True)
        self.assertTrue(wait_until(self.lit))
        time.sleep(0.2)
        self.assertEqual(self.told, ["cover"], "music is playing")
        display.show(None, 10, "sonos", is_playing=False)
        self.assertTrue(wait_until(self.dark))
        self.assertEqual(self.told, ["cover", "saver", "dark"])
        display.wake()
        self.assertTrue(wait_until(self.lit))
        self.assertTrue(wait_until(self.dark))
        self.assertEqual(self.told[3:], ["cover", "saver", "dark"], "the knob starts it again")

    def test_frames_come_in_even_steps(self):
        display.try_out("fake")
        self.assertTrue(wait_until(lambda: len(self.saver.asked) > 10))
        display.try_out(None)
        steps = numpy.diff(self.saver.asked[:10])
        self.assertTrue(numpy.allclose(steps, 1 / FakeSaver.FPS, atol=0.01), steps)

    def test_a_new_option_goes_on_from_the_same_moment(self):
        rest = dict(saver=None, saver_after=5, dark_after=0)
        self.minutes(**rest)
        display.try_out("fake")
        self.assertTrue(wait_until(lambda: len(self.saver.asked) > 5))
        old, self.saver = self.saver, FakeSaver()
        self.minutes(options={"color": "red"}, **rest)
        self.assertTrue(wait_until(lambda: self.saver.asked))
        self.assertAlmostEqual(self.saver.asked[0], old.asked[-1], delta=0.1)

    def test_mirror(self):
        sent = []
        mirror.watch(True)
        self.addCleanup(mirror.watch, False)
        with mock.patch.object(mirror, "EVERY", 0.001):
            thread = threading.Thread(target=mirror._loop, args=(lambda picture: sent.append(picture) or len(sent) > 1,),
                                      daemon=True)
            thread.start()
            self.assertTrue(wait_until(lambda: len(sent) == 2))
            self.assertEqual(sent, [None, None], "dark, and once more because the first did not go out")
            red = Image.new("RGB", (240, 240), (255, 0, 0))
            display.show(red, None, None, is_playing=True)
            self.assertTrue(wait_until(lambda: len(sent) == 3))
            time.sleep(0.05)
            self.assertEqual(len(sent), 3, "the same picture is not sent again")
        with Image.open(io.BytesIO(sent[2])) as image:
            red, green, blue = image.getpixel((120, 120))
            self.assertTrue(red > 240 and green < 15 and blue < 15)

    def test_nothing_to_show(self):
        display.show(None, 10, "sonos", is_playing=True)
        self.assertTrue(wait_until(self.lit))
        display.turn_off()
        self.assertTrue(wait_until(self.dark))
        display.wake()
        time.sleep(0.05)
        self.assertTrue(self.dark())

    def test_only_the_number_is_sent(self):
        display.show(None, 11, "sonos", is_playing=True)
        self.assertTrue(wait_until(self.lit))
        time.sleep(0.05)
        panel._panel.set_window.reset_mock()
        display.show(None, 12, "sonos", is_playing=True)
        self.assertTrue(wait_until(lambda: panel._panel.set_window.called))
        left, top, right, bottom = panel._panel.set_window.call_args.args
        self.assertLess((right - left) * (bottom - top), 240 * 240 / 10)

    def test_a_broken_saver_does_not_end_the_thread(self):
        self.saver.frame = mock.Mock(side_effect=ZeroDivisionError)
        with mock.patch("builtins.print"):
            display.try_out("fake")
            self.assertTrue(wait_until(lambda: self.saver.frame.called))
            display.show(None, 5, "sonos", is_playing=True)
            display.try_out(None)
            self.assertTrue(wait_until(self.lit))


class FakeSpeaker:
    ip_address = "192.0.2.1"
    player_name = "Test"
    group = None
    boot_seqnum = 1

    def __init__(self):
        self.volume, self.mute, self.state, self.art = 20, False, "PLAYING", ""
        self.broken = False
        self.queue = None
        self.subscriptions = []
        self.avTransport = types.SimpleNamespace(service_type="AVTransport", subscribe=self.subscribe)
        self.renderingControl = types.SimpleNamespace(service_type="RenderingControl", subscribe=self.subscribe)

    def subscribe(self, auto_renew, event_queue):
        self.queue = event_queue
        subscription = mock.Mock(is_subscribed=True)
        self.subscriptions.append(subscription)
        return subscription

    def report(self, service):
        self.queue.put(types.SimpleNamespace(service=service))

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


class Speaker(unittest.TestCase):
    def setUp(self):
        self.device = FakeSpeaker()
        self.seen = []
        self.over = False
        self.patches = [
            mock.patch.object(sonos, "SEARCH_EVERY", 0.05),
            mock.patch.object(sonos, "CHECK_EVERY", 0.1),
            mock.patch.object(sonos, "KNOB_IS_RIGHT_FOR", 0.3),
            mock.patch.object(sonos, "TRY_AGAIN_AFTER", 0.05),
            mock.patch.object(sonos.soco, "discover", self.search),
            mock.patch("builtins.print"),
        ]
        for patch in self.patches:
            patch.start()
        self.speaker = sonos.SonosSpeaker("Test", self.seen.append)
        self.thread = threading.Thread(target=self.speaker.run, daemon=True)
        self.thread.start()
        self.assertTrue(wait_until(lambda: self.seen and self.seen[-1].online))

    def search(self):
        if self.over:
            raise SystemExit  # run() never returns by itself; this ends its thread quietly
        unplugged = mock.Mock()
        type(unplugged).player_name = mock.PropertyMock(side_effect=OSError("no route"))
        return [unplugged, self.device]

    def tearDown(self):
        self.over = self.device.broken = True
        self.device.report(self.device.renderingControl)  # it may be waiting for the next check
        self.thread.join(3)
        self.assertFalse(self.thread.is_alive())
        for patch in self.patches:
            patch.stop()

    def test_first_report_is_complete(self):
        first = self.seen[0]
        self.assertEqual((first.online, first.playing, first.volume), (True, True, 20))

    def test_event_and_lost_event(self):
        self.device.volume = 33
        self.device.report(self.device.renderingControl)
        self.assertTrue(wait_until(lambda: self.seen[-1].volume == 33))
        self.device.state = "PAUSED_PLAYBACK"  # nobody reports it
        self.assertTrue(wait_until(lambda: not self.seen[-1].playing))

    def test_old_answer_does_not_undo_the_knob(self):
        self.device.mute = True
        self.speaker.change_volume(5)
        self.assertEqual((self.seen[-1].volume, self.seen[-1].muted), (25, False))
        self.device.volume = 24  # the speaker did not get to the last step yet
        self.device.report(self.device.renderingControl)
        time.sleep(0.15)
        self.assertEqual(self.seen[-1].volume, 25)

    def test_phone_right_after_the_knob(self):
        with mock.patch.object(sonos, "CHECK_EVERY", 60):
            self.device.report(self.device.renderingControl)  # from here on it waits a minute
            time.sleep(0.05)
            self.speaker.change_volume(5)
            self.device.volume = 21
            self.device.report(self.device.renderingControl)
            self.assertTrue(wait_until(lambda: self.seen[-1].volume == 21, seconds=1))

    def test_cover_stays_between_two_tracks(self):
        cover = Image.new("RGB", (240, 240))
        with mock.patch.object(sonos.covers, "load", lambda url: cover if url else None):
            self.device.art = "http://192.0.2.1/a.jpg"
            self.assertTrue(wait_until(lambda: self.seen[-1].cover is cover))
            self.device.art, self.device.state = "", "TRANSITIONING"
            time.sleep(0.25)
            self.assertIs(self.seen[-1].cover, cover)
            self.device.state = "STOPPED"
            self.assertTrue(wait_until(lambda: self.seen[-1].cover is None))

    def test_lost_and_found(self):
        self.device.broken = True
        self.speaker.change_volume(1)  # must not raise
        self.assertTrue(wait_until(lambda: not self.seen[-1].online))
        self.assertEqual(self.seen[-1].volume, 20, "the light still shows the last volume")
        self.assertTrue(self.device.subscriptions[0].unsubscribe.called)
        self.device.broken = False
        self.assertTrue(wait_until(lambda: self.seen[-1].online))

    def test_speaker_that_forgot_us(self):
        """Its subscription ended, or it had no power for a moment. The screen must not go dark."""
        def subscription_ends():
            self.device.subscriptions[0].is_subscribed = False

        def power_is_back():
            self.device.boot_seqnum += 1

        with mock.patch.object(sonos.time, "sleep", lambda seconds: None):
            for number, accident in enumerate((subscription_ends, power_is_back), start=2):
                accident()
                self.assertTrue(wait_until(lambda: len(self.device.subscriptions) == 2 * number))
        self.assertTrue(all(playback.online for playback in self.seen))


if __name__ == "__main__":
    unittest.main()
