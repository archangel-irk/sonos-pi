"""Every saver with every option: does it keep to what savers/__init__.py promises? And the music."""
import json
import time
import unittest
from unittest import mock

import helpers  # noqa: F401 - it makes the program importable

import numpy

import savers
from savers import air, deck, ear, nixie, scope, sound, spectrum, visualizer, warp
from savers.options import Color, Many, One, Range, Switch
from settings import Settings


def every_choice(option):
    """All values worth trying."""
    if isinstance(option, Range):
        return [option.min, option.max]
    if isinstance(option, Many):
        return [[], *([one] for one in option.choices)]
    if isinstance(option, Switch):
        return [False, True]
    return list(option.choices)


class EverySaver(unittest.TestCase):
    def check(self, saver, moment):
        picture = saver.frame(moment)
        self.assertEqual((picture.shape, picture.dtype), ((240, 240), numpy.uint16))

    def test_the_first_second_and_a_day_later(self):
        for name in savers.NAMES:
            with self.subTest(name):
                saver = savers.find(name)()
                for moment in (0, 1 / saver.FPS, 1, 1, 90, 24 * 60 * 60):
                    self.check(saver, moment)

    def test_every_option(self):
        for name in savers.NAMES:
            for option in savers.find(name).OPTIONS:
                for value in every_choice(option):
                    with self.subTest(name, option=option.id, value=value):
                        self.assertTrue(option.allows(value))
                        self.check(savers.find(name)(**{option.id: value}), 1)

    def test_the_defaults_are_the_same_in_both_places(self):
        """A saver without arguments, as in the preview, looks like the one in the controller."""
        for name in savers.NAMES:
            saver = savers.find(name)
            defaults = saver.__init__.__kwdefaults__ or {}
            names = saver.__init__.__code__.co_varnames[1:saver.__init__.__code__.co_argcount]
            defaults = {**dict(zip(reversed(names), reversed(saver.__init__.__defaults__ or ()))), **defaults}
            for option in saver.OPTIONS:
                chosen = defaults[option.id]
                self.assertEqual(list(chosen) if isinstance(option, Many) else chosen, option.default, name)


def tone(hertz, loud, delay=0.0):
    """A piece of music as it comes from the PC. delay: seconds."""
    return loud * numpy.sin(2 * numpy.pi * hertz * (numpy.arange(sound.SAMPLES) / sound.RATE + delay))


class MovedByMusic(unittest.TestCase):
    def play(self, samples, draw, times=60):
        """The last picture after two seconds of the same sound."""
        with mock.patch.object(sound, "latest", lambda: samples):
            return [draw(number / 30) for number in range(times)][-1]

    def test_old_sound_is_gone(self):
        sound.put(tone(100, 1))
        self.assertEqual(sound.latest().size, sound.SAMPLES)
        with mock.patch.object(sound, "GONE", 0):
            self.assertIsNone(sound.latest())

    def test_the_wave_stands_still_and_fills_the_screen(self):
        def height(samples):
            return self.play(samples, scope.Music().curve)[1]

        first = height(tone(150, 0.5))
        self.assertAlmostEqual(first.max(), scope.LOUDEST, delta=0.2)
        for loud, delay in (0.5, 0.0013), (0.5, 0.0041), (0.02, 0):
            self.assertLess(numpy.abs(height(tone(150, loud, delay)) - first).max(), 0.35, (loud, delay))

    def test_a_pause_is_a_flat_line_and_then_the_other_waves_go_on(self):
        for silence in None, numpy.zeros(sound.SAMPLES), tone(100, 0.00003):
            music = scope.Music()
            self.assertLess(numpy.abs(self.play(silence, music.curve, times=10)[1]).max(), 0.1)
            self.assertIsNone(self.play(silence, music.curve))

    def test_the_bars_stand_where_the_tones_are(self):
        for hertz, bar in (50, 0), (640, 10), (8900, 19):
            saver = spectrum.Spectrum()
            self.play(tone(hertz, 0.1), saver.frame)
            self.assertEqual((saver.height.argmax(), round(saver.height.max(), 1)), (bar, 1), hertz)

    def test_a_deep_tone_is_not_the_same_in_all_deep_bars(self):
        saver = spectrum.Spectrum()
        self.play(tone(60, 0.1), saver.frame)
        self.assertGreater(numpy.abs(numpy.diff(saver.height[:5])).min(), 0.02)

    def test_a_silent_spectrum_glows_softly(self):
        for shape in "bars", "circle":
            picture = self.play(None, spectrum.Spectrum(shape=shape).frame)
            self.assertGreater(numpy.count_nonzero(picture), 1000)

    def test_every_part_of_the_music_has_its_own_height_at_the_needle(self):
        for hertz, loudest in (60, 0), (700, 1), (6000, 2):
            newest = []
            saver = deck.Deck()
            with mock.patch.object(saver, "_columns", lambda heights: newest.append(heights) or 0):
                self.play(tone(hertz, 0.1), saver.frame)
            self.assertEqual(newest[-1].max(axis=1).argmax(), loudest, hertz)
            self.assertGreater(newest[-1].max(), deck.HIGHEST / 2)

    def test_the_deck_carries_its_wave_along(self):
        saver = deck.Deck(speed="fast")
        self.play(tone(60, 0.1), saver.frame, times=10)
        before = saver._run.copy()
        self.play(None, saver.frame, times=2)
        self.assertTrue((saver._run[:, :-10] == before[:, 10:]).all())
        self.assertGreater(numpy.count_nonzero(saver._run[8:, -20:-10]), 0)
        self.assertEqual(numpy.count_nonzero(saver._run[30:, -10:]), 0)

    def test_the_needle_of_the_deck_stands_where_the_music_comes_from(self):
        far = deck.SIZE - 1 - deck.NEEDLE
        for line, way, needle in (("across", "on", (0, deck.NEEDLE)), ("across", "back", (0, far)),
                                  ("upright", "on", (far, 0)), ("upright", "back", (deck.NEEDLE, 0))):
            picture = deck.Deck(line=line, way=way).frame(0)
            self.assertNotEqual(picture[needle], 0, (line, way))


class AnotherOption(unittest.TestCase):
    def test_what_was_on_the_screen_stays(self):
        """The savers that are not here begin anew."""
        for name, changes in (("deck", [{"color": "fire"}, {"line": "upright"}, {"way": "apart"}, {"speed": "fast"}]),
                              ("visualizer", [{"color": "lava"}, {"effect": "smoke"}, {"speed": 200}])):
            for change in changes:
                before, after = savers.find(name)(), savers.find(name)(**change)
                with mock.patch.object(sound, "latest", lambda: tone(110, 0.3)):
                    lit = [numpy.count_nonzero(before.frame(number / 30)) for number in range(90)][-1]
                    after.go_on_from(before)
                    self.assertGreater(numpy.count_nonzero(after.frame(3)), 0.6 * lit, change)


class Visualizer(unittest.TestCase):
    def test_every_effect_moves_with_and_without_music(self):
        sound_of_a_pause = numpy.zeros(sound.SAMPLES)
        for samples in tone(100, 0.3), None, sound_of_a_pause:
            for effect in visualizer.EFFECTS:
                saver = visualizer.Visualizer(effect=effect)
                with mock.patch.object(sound, "latest", lambda: samples):
                    first, second = (saver.frame(number / 30).copy() for number in range(2))
                    for number in range(2, 30):
                        saver.frame(number / 30)
                self.assertGreater(numpy.count_nonzero(first != second), 100, effect)
                self.assertGreater(numpy.count_nonzero(saver._canvas.light), 3000, effect)

    def test_light_never_overflows_and_the_edge_is_round(self):
        full = numpy.full(warp.SIZE ** 2, warp.BRIGHTEST, numpy.uint16)
        for effect in visualizer.EFFECTS.values():
            for move in effect.MOVES:
                across, down = move()
                light = warp.Warp(across, down, 1).moved(full)
                inside = numpy.hypot(across, down).ravel() <= 1
                self.assertGreater(light[inside].min(), warp.BRIGHTEST - 2, "too much light begins again at 0")
        shrunk = warp.Warp(*warp.around(1.1, 0), 1).moved(full)
        self.assertFalse(shrunk[warp.RADIUS.ravel() > 0.92].any())

    def test_all_effects_take_turns(self):
        saver = visualizer.Visualizer()
        seen = []
        for scene in range(len(visualizer.EFFECTS)):
            saver.frame(scene * visualizer.SCENE)
            seen.append(type(saver._effect))
        self.assertEqual(seen, list(visualizer.EFFECTS.values()))

    def test_the_beat_is_heard_once(self):
        listener = ear.Ear()
        beats = []
        for number in range(90):
            samples = tone(60, 0.5 if number % 15 < 3 else 0.02)
            with mock.patch.object(sound, "latest", lambda: samples):
                if listener.listen(number / 30).is_new_beat:
                    beats.append(number)
        self.assertEqual(beats[-4:], [30, 45, 60, 75])


class NewDigit(unittest.TestCase):
    def test_from_the_first_moment_to_the_last(self):
        for change, seconds in ("soft", nixie.FADE), ("roll", nixie.ROLL):
            text = "19:59"
            clock = nixie.Nixie(change=change, now=lambda: time.strptime(text, "%H:%M"))
            clock.frame(0)
            before = clock.frame(4).copy()
            text = "20:00"
            self.assertTrue((clock.frame(8) == before).all())  # nothing jumps, 4 is one breath of the dots
            for moment in seconds / 2, seconds - 1e-9, seconds:
                clock.frame(8 + moment)
            after = nixie.Nixie(now=lambda: time.strptime(text, "%H:%M"))
            after.frame(0)
            self.assertTrue((clock.frame(12) == after.frame(12)).all())

    def test_a_new_clock_shows_how_its_digits_change(self):
        for change, seen in ("soft", {0, 1}), ("roll", set(range(10))):
            clock = nixie.Nixie(change=change, now=lambda: time.strptime("11:11", "%H:%M"))
            digits = set()
            for number in range(4 * clock.FPS):
                clock.frame(number / clock.FPS)
                digits.update(digit for before, digit, share in clock._glowing)
                digits.update(before for before, digit, share in clock._glowing)
            self.assertEqual(digits, seen)
            self.assertEqual(clock._glowing, [(1, 1, 1)] * 4)


class Temperature(unittest.TestCase):
    def test_it_glows_above_the_tubes_if_somebody_knows_it(self):
        self.addCleanup(air.put, None)
        clock, without = nixie.Nixie(), nixie.Nixie(warmth=False)
        seen = []
        for temperature in None, 23.4, 23.2, 24.0, None:
            air.put(temperature)
            seen.append(clock.frame(5)[:nixie.TOP].copy())
            self.assertFalse(without.frame(5)[:nixie.TOP].any())
        nothing, some, still, more, gone = seen
        self.assertTrue(some.any() and (some == still).all() and (some != more).any())
        self.assertFalse(nothing.any() or gone.any())


class Options(unittest.TestCase):
    def test_nonsense_becomes_the_default(self):
        color = Color("color", "Color", {"red": ("Red", "#ff0000"), "blue": ("Blue", "#0000ff")})
        one = One("size", "Size", {"small": "Small", "large": "Large"})
        many = Many("waves", "Waves", {"sine": "Sine", "square": "Square"})
        speed = Range("speed", "Speed")
        for option, good, bad in ((color, "blue", "pink"), (one, "large", 7), (many, [], ["saw"]),
                                  (many, ["sine", "square"], ["sine", "saw"]), (many, ["sine"], "sine"),
                                  (speed, 50, 49), (speed, 110, "110"), (one, "small", None), (one, "small", ["x"])):
            self.assertEqual(option.checked(good), good)
            self.assertEqual(option.checked(bad), option.default)


class ChosenOptions(unittest.TestCase):
    def test_one_change_leaves_the_rest(self):
        first = Settings().changed({"options": {"matrix": {"color": "red"}}})
        second = first.changed({"options": {"matrix": {"speed": 150, "nonsense": 1}, "doom": {"color": "red"}}})
        self.assertEqual(second.options_of("matrix"), {"color": "red", "size": "normal", "speed": 150, "brightness": 100})
        self.assertEqual(first.options_of("matrix")["speed"], 100)
        self.assertNotIn("doom", second.options)

    def test_description_for_the_pc(self):
        message = json.loads(json.dumps(Settings().changed({"options": {"matrix": {"color": "red"}}}).described()))
        matrix = message["savers"][0]
        self.assertEqual((matrix["id"], matrix["title"]), ("matrix", "Matrix"))
        color, size, speed, brightness = matrix["options"]
        self.assertEqual((color["kind"], color["value"]), ("color", "red"))
        self.assertEqual(color["choices"][0]["title"], "Green")
        self.assertRegex(color["choices"][0]["color"], "^#[0-9a-f]{6}$")
        self.assertEqual(size["kind"], "one")
        self.assertEqual((speed["min"], speed["max"], speed["unit"]), (50, 200, "%"))
        self.assertEqual((brightness["id"], brightness["value"]), ("brightness", 100))


if __name__ == "__main__":
    unittest.main()
