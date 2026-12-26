"""Tests that need no Raspberry Pi: the chip and the panel are fakes.

    python3 -m unittest discover tests
"""
import io
import math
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

# volume_knob talks to the chip as soon as it is imported, so the library is replaced before that.
fake_chip = mock.MagicMock()
sys.modules["ioexpander"] = types.SimpleNamespace(IOE=lambda **settings: fake_chip, PWM="pwm")
import knob_light
import memory
import volume_knob


class FakePanel(mock.MagicMock):
    width = height = 240


sys.modules["st7789"] = types.SimpleNamespace(
    ST7789=lambda **settings: FakePanel(), BG_SPI_CS_FRONT=1,
    ST7789_DISPON=1, ST7789_DISPOFF=0, ST7789_MADCTL=2)
fake_lamp = mock.MagicMock()
sys.modules["lamp"] = fake_lamp
import display
import mirror
import panel
import schedule
import volume_ring
from volume_ring import EVERY, STAYS_FOR, VolumeRing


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


class Ring(unittest.TestCase):
    """The volume over the cover. Its time is only a number here, so nothing has to wait."""
    def setUp(self):
        self.cover = Image.new("RGB", (240, 240), (90, 60, 30))
        self.ring = VolumeRing()

    def full(self, volume, muted=False, source="sonos", cover=None):
        ring = VolumeRing()
        ring.appear(0)
        for frame in range(31):
            image, due = ring.draw(cover, volume, muted, source, frame / 30)
        self.assertAlmostEqual(due, STAYS_FOR - 1)
        return numpy.asarray(image).astype(int)

    def test_it_comes_and_goes(self):
        self.assertEqual(self.ring.draw(self.cover, 30, False, "sonos", 0), (self.cover, math.inf))
        self.ring.appear(10)
        moments = [10 + number / 30 for number in range(120)]
        seen = [self.ring.draw(self.cover, 30, False, "sonos", moment)[0] is not self.cover for moment in moments]
        self.assertTrue(seen[1] and seen[60])
        self.assertFalse(seen[-1])
        self.assertEqual(sum(a != b for a, b in zip(seen, seen[1:])), 1, "it goes once and stays away")

    def test_it_does_not_come_back_after_a_saver(self):
        self.ring.appear(10)
        for frame in range(30):
            self.ring.draw(self.cover, 30, False, "sonos", 10 + frame / 30)
        # Now a saver is on the screen for a minute, and nobody draws the ring.
        self.assertEqual(self.ring.draw(self.cover, 30, False, "sonos", 71), (self.cover, math.inf))

    def test_it_shows_the_volume_at_once(self):
        """Only its light comes softly. Nothing runs up from 0, and the hand is quick."""
        def ticks(image):
            red, green, blue = numpy.moveaxis(numpy.asarray(image).astype(int), 2, 0)
            return green[120, :40].max(), blue[120, 200:].max()  # those of volume 18 and 82

        self.ring.appear(10)
        dim = ticks(self.ring.draw(None, 100, False, None, 10)[0])
        self.assertTrue(dim[0] and dim[1], "the first frame has all ticks up to the volume")
        for frame in range(1, 12):
            loud = ticks(self.ring.draw(None, 100, False, None, 10 + frame / 30)[0])
        for frame in range(12, 15):
            quiet = ticks(self.ring.draw(None, 50, False, None, 10 + frame / 30)[0])
        self.assertGreater(loud[1], dim[1])
        self.assertLess(quiet[1], loud[1] / 2, "a tenth of a second later the new volume is there")

    def test_it_stays_inside_the_round_panel(self):
        for volume in (0, 7, 88, 100):
            rows, columns = numpy.nonzero(self.full(volume).any(axis=2))
            self.assertLess(numpy.hypot(rows - 119.5, columns - 119.5).max(), 120, volume)

    def test_more_ticks_shine_when_it_is_louder(self):
        light = [self.full(volume)[:60].sum() for volume in (0, 40, 60, 100)]  # the upper part has no number
        self.assertEqual(light, sorted(light))

    def test_muted_is_grey_with_a_red_hand(self):
        red, green, blue = numpy.moveaxis(self.full(50, muted=True, source=None), 2, 0)
        self.assertTrue((green == blue).all() and (red >= green).all())
        self.assertLess((red > green).nonzero()[0].max(), 40, "only the hand is red, and 50 is at the top")

    def test_the_number_is_dim_when_the_speaker_does_not_answer(self):
        def number(moment, asked_at):
            image, due = self.ring.draw(None, 88, False, None, moment, asked_at)
            return numpy.asarray(image)[70:170, 60:180].max(), due

        self.ring.appear(10)
        for frame in range(20):
            normal, _ = number(10 + frame / 30, 0)
        self.assertEqual(number(10.7, asked_at=10.6), (normal, EVERY), "an answer takes a moment, that is nothing")
        self.assertLess(number(11, asked_at=10.6)[0], normal / 2)
        self.assertEqual(number(11.1, 0)[0], normal, "confirmed")

    def test_each_source_has_its_icon(self):
        self.assertTrue((self.full(5, source="pc") != self.full(5, source="sonos")).any())

    def test_no_volume_no_ring(self):
        self.ring.appear(0)
        self.assertEqual(self.ring.draw(self.cover, None, False, "pc", 1), (self.cover, math.inf))


class Light(unittest.TestCase):
    def test_bright_then_fades_then_rests(self):
        self.assertEqual(knob_light.brightness(10, 13), (knob_light.BRIGHT, 3))
        fading, look_again = knob_light.brightness(13.3, 13)
        self.assertTrue(knob_light.DIM < fading < knob_light.BRIGHT)
        self.assertEqual(look_again, knob_light.FADE_STEP)
        self.assertEqual(knob_light.brightness(14, 13), (knob_light.DIM, None))


    def test_never_brighter_than_chosen_and_never_brighter_than_the_night(self):
        lights = []
        with mock.patch.object(volume_knob, "set_light", lambda *color: lights.append(max(color))):
            self.addCleanup(knob_light.use, 100)
            self.addCleanup(knob_light.dim, 100)
            knob_light.show(50)
            knob_light.start()
            self.assertTrue(wait_until(lambda: lights and lights[-1] == knob_light.DIM))
            for change, light in ((lambda: knob_light.use(50), 0.5), (lambda: knob_light.dim(30), 0.3),
                                  (lambda: knob_light.dim(80), 0.5)):
                change()
                self.assertTrue(wait_until(lambda: math.isclose(lights[-1], light * knob_light.DIM)), lights[-1])
            knob_light.wake()
            self.assertTrue(wait_until(lambda: lights[-1] == 0.5))


class Memory(unittest.TestCase):
    def test_saved_and_loaded(self):
        with tempfile.TemporaryDirectory() as folder:
            with mock.patch.object(memory, "_file", pathlib.Path(folder) / "memory.json"):
                self.assertEqual(memory.load(), {})
                memory.remember(volume=42, speaker="Bath")
                memory.save()
                self.assertEqual(memory.load(), {"volume": 42, "speaker": "Bath"})
                memory._file.write_text("[4")
                self.assertEqual(memory.load(), {})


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

    def __init__(self):
        self.asked = []

    def frame(self, seconds):
        self.asked.append(seconds)
        return numpy.full((240, 240), len(self.asked), numpy.uint16)


class Display(unittest.TestCase):
    def setUp(self):
        self.saver = FakeSaver()
        self.told, self.needed_sound = [], []
        for patch in (mock.patch.object(display.savers, "find", lambda name: lambda **options: self.saver),
                      mock.patch.object(schedule, "COVER_FOR", 0.1)):
            patch.start()
            self.addCleanup(patch.stop)
        display.listen(self.on_change)
        self.minutes(saver=None, saver_after=5, dark_after=0)
        display.try_out(None)  # the test before may have started it for a minute
        display.turn_off()
        self.assertTrue(wait_until(self.dark))
        self.told.clear()
        self.needed_sound.clear()
        self.addCleanup(display.turn_off)

    def on_change(self, what, needs_sound):
        self.told.append(what)
        self.needed_sound.append(needs_sound)

    def dark(self):
        return panel._brightness == 0

    def lit(self):
        return panel._brightness > 0

    def minutes(self, options=None, brightness=100, **settings):
        display.use(types.SimpleNamespace(
            **settings, options_of=lambda saver: {**(options or {}), "brightness": brightness}))

    def test_cover_then_saver_then_dark(self):
        self.minutes(saver="fake", saver_after=0.1 / 60, dark_after=0.4 / 60)
        display.show(None, 10, False, "sonos", is_playing=True)
        self.assertTrue(wait_until(self.lit))
        time.sleep(0.2)
        self.assertEqual(self.told, ["cover"], "music is playing")
        display.show(None, 10, False, "sonos", is_playing=False)
        self.assertTrue(wait_until(self.dark))
        self.assertEqual(self.told, ["cover", "saver", "dark"])
        display.wake()
        self.assertTrue(wait_until(self.lit))
        self.assertTrue(wait_until(self.dark))
        self.assertEqual(self.told[3:], ["cover", "saver", "dark"], "the knob starts it again")

    def test_the_sound_is_needed_only_while_its_saver_is_seen(self):
        self.minutes(saver="fake", saver_after=5, dark_after=0)
        with mock.patch.object(display.savers, "wants_sound", lambda name, options: True):
            display.show(None, 10, False, "pc", is_playing=True)
            self.assertTrue(wait_until(lambda: self.told == ["cover", "saver"]))
            display.wake()
            self.assertTrue(wait_until(lambda: len(self.told) == 4))
            display.show(None, 10, False, "sonos", is_playing=True)
            self.assertTrue(wait_until(lambda: len(self.told) == 5))
            display.show(None, 10, False, "pc", is_playing=False)
            display.try_out("fake")
            self.assertTrue(wait_until(lambda: len(self.told) == 6))
        self.assertEqual(self.told, ["cover", "saver", "cover", "saver", "cover", "saver"])
        self.assertEqual(self.needed_sound, [False, True, False, True, False, False], "a silence has no sound")

    def test_frames_come_in_even_steps(self):
        display.try_out("fake")
        self.assertTrue(wait_until(lambda: len(self.saver.asked) > 10))
        display.try_out(None)
        steps = numpy.diff(self.saver.asked[:10])
        self.assertTrue(numpy.allclose(steps, 1 / FakeSaver.FPS, atol=0.01), steps)

    def test_only_the_saver_is_dimmed(self):
        self.minutes(brightness=30, saver="fake", saver_after=5, dark_after=0)
        display.show(None, 10, False, "sonos", is_playing=True)
        self.assertTrue(wait_until(lambda: panel._brightness == 100))
        display.try_out("fake")
        self.assertTrue(wait_until(lambda: panel._brightness == 30))
        self.minutes(brightness=20, saver="fake", saver_after=5, dark_after=0)
        self.assertTrue(wait_until(lambda: panel._brightness == 20))
        fake_lamp.shine.assert_called_with(20)
        self.assertEqual(self.saver.asked, sorted(self.saver.asked), "the saver just goes on")
        display.try_out(None)
        self.assertTrue(wait_until(lambda: panel._brightness == 100))

    def test_at_night_nothing_is_brighter(self):
        self.addCleanup(display.dim, 100)
        self.minutes(brightness=30, saver="fake", saver_after=5, dark_after=0)
        display.show(None, 10, False, "sonos", is_playing=True)
        self.assertTrue(wait_until(lambda: panel._brightness == 100))
        display.dim(40)
        self.assertTrue(wait_until(lambda: panel._brightness == 40))
        display.try_out("fake")
        self.assertTrue(wait_until(lambda: panel._brightness == 30), "it is darker by itself")
        display.dim(10)
        self.assertTrue(wait_until(lambda: panel._brightness == 10))
        display.turn_off()
        display.try_out(None)
        self.assertTrue(wait_until(self.dark))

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
            display.show(red, None, False, None, is_playing=True)
            self.assertTrue(wait_until(lambda: len(sent) == 3))
            time.sleep(0.05)
            self.assertEqual(len(sent), 3, "the same picture is not sent again")
            with mock.patch.object(panel, "_write") as write:
                display.show(red, 30, False, "sonos", is_playing=True)
                self.assertTrue(wait_until(lambda: write.call_count > 3), "the ring moves on the panel")
            self.assertEqual(len(sent), 3, "but the window does not see it, it has its own")
        with Image.open(io.BytesIO(sent[2])) as image:
            red, green, blue = image.getpixel((120, 120))
            self.assertTrue(red > 240 and green < 15 and blue < 15)

    def test_nothing_to_show(self):
        display.show(None, 10, False, "sonos", is_playing=True)
        self.assertTrue(wait_until(self.lit))
        display.turn_off()
        self.assertTrue(wait_until(self.dark))
        display.wake()
        time.sleep(0.05)
        self.assertTrue(self.dark())

    def test_only_what_changed_is_sent(self):
        display.show(None, None, False, None, is_playing=True)
        self.assertTrue(wait_until(self.lit))
        time.sleep(0.05)
        panel._panel.set_window.reset_mock()
        spot = numpy.zeros((240, 240), numpy.uint16)
        spot[100:120, 60:90] = 1
        panel.show(spot)
        self.assertTrue(wait_until(lambda: panel._panel.set_window.called))
        left, top, right, bottom = panel._panel.set_window.call_args.args
        self.assertLess((right - left) * (bottom - top), 240 * 240 / 10)

    def test_the_ring_moves_and_then_the_screen_rests(self):
        shown = []
        with mock.patch.object(volume_ring, "STAYS_FOR", 0.1), mock.patch.object(volume_ring, "GOES_IN", 0.1), \
                mock.patch.object(panel, "show", lambda picture, seen: shown.append(picture)):
            display.show(None, 11, False, "sonos", is_playing=True)
            display.wake()
            self.assertTrue(wait_until(lambda: len(shown) > 3 and not shown[-1].any()))
            count = len(shown)
            time.sleep(0.2)
            self.assertEqual(len(shown), count, "a cover that stands still costs nothing")
            display.show(Image.new("RGB", (240, 240)), 11, False, "sonos", is_playing=True)
            time.sleep(0.05)
            self.assertEqual(len(shown), count + 1, "a new cover comes without the ring")

    def test_a_broken_saver_does_not_end_the_thread(self):
        self.saver.frame = mock.Mock(side_effect=ZeroDivisionError)
        with mock.patch("builtins.print"):
            display.try_out("fake")
            self.assertTrue(wait_until(lambda: self.saver.frame.called))
            display.show(None, 5, False, "sonos", is_playing=True)
            display.try_out(None)
            self.assertTrue(wait_until(self.lit))


if __name__ == "__main__":
    unittest.main()
