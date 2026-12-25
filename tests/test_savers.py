"""Every saver with every option: does it keep to what savers/__init__.py promises?"""
import json
import unittest

import helpers  # noqa: F401 - it makes the program importable

import numpy

import savers
from savers.options import Color, Many, One, Range
from settings import Settings


def every_choice(option):
    """All values worth trying."""
    if isinstance(option, Range):
        return [option.min, option.max]
    if isinstance(option, Many):
        return [[], *([one] for one in option.choices)]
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
