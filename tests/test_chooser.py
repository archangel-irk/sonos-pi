"""The rules of chooser.py, one test for each."""
import unittest

import helpers  # noqa: F401 - makes the program importable
from chooser import AUTO, Chooser
from source import Source

PLAYING = {"online": True, "playing": True}
PAUSED = {"online": True, "playing": False}
OFFLINE = {"online": False, "playing": False}


class Rules(unittest.TestCase):
    def setUp(self):
        self.begin("sonos")

    def begin(self, played_last):
        self.chooser = Chooser(played_last)
        self.sources = {}

    def after(self, *changes):
        for name, change in changes:
            if name not in self.sources:
                self.sources[name] = Source(lambda playback, name=name: self.chooser.update(name, playback))
            self.sources[name]._update(**change)
        return self.chooser.shown

    def test_started_last_wins(self):
        self.after(("sonos", PLAYING), ("pc", PAUSED))
        self.assertEqual(self.after(("pc", PLAYING)), "pc")
        self.assertEqual(self.after(("sonos", PAUSED), ("sonos", PLAYING)), "sonos")

    def test_the_other_one_takes_over(self):
        self.after(("sonos", PLAYING), ("pc", PAUSED), ("pc", PLAYING))
        self.assertEqual(self.after(("pc", PAUSED)), "sonos")
        self.assertEqual(self.after(("sonos", PAUSED)), "sonos", "silence, so it stays")

    def test_of_several_the_latest_takes_over(self):
        self.after(("a", PAUSED), ("b", PAUSED), ("c", PAUSED), ("b", PLAYING), ("a", PLAYING), ("c", PLAYING))
        self.assertEqual(self.after(("c", PAUSED)), "a")

    def test_silence_changes_nothing(self):
        self.after(("sonos", PAUSED), ("pc", PAUSED), ("pc", PLAYING))
        self.assertEqual(self.after(("pc", PAUSED)), "pc")
        self.assertEqual(self.after(("sonos", OFFLINE), ("sonos", PAUSED)), "pc")

    def test_only_one_is_switched_on(self):
        self.assertEqual(self.after(("pc", PAUSED)), "pc")
        self.assertEqual(self.after(("pc", OFFLINE)), "pc", "the light keeps its last volume")

    def test_coming_back_is_not_a_start(self):
        self.after(("sonos", PLAYING))
        self.assertEqual(self.after(("pc", PLAYING)), "sonos")

    def test_what_played_last_gets_the_screen_back(self):
        """Also when it played before the program was started, or was away for a moment."""
        self.begin("Kitchen")
        self.assertEqual(self.after(("Bath", PAUSED)), "Bath")
        self.assertEqual(self.after(("Kitchen", PAUSED)), "Kitchen")
        self.assertEqual(self.after(("Kitchen", OFFLINE)), "Bath")
        self.assertEqual(self.after(("Kitchen", PAUSED)), "Kitchen")

    def test_choice_by_hand(self):
        self.after(("sonos", PAUSED), ("sonos", PLAYING), ("pc", PAUSED))
        self.chooser.pick("pc")
        self.assertEqual(self.after(("sonos", {"volume": 5})), "pc", "a new volume or track is not a start")
        self.assertEqual(self.after(("sonos", PAUSED), ("sonos", PLAYING)), "sonos")
        self.assertFalse(self.chooser.manual)

    def test_back_to_auto(self):
        self.after(("sonos", PAUSED), ("pc", PAUSED), ("sonos", PLAYING), ("pc", PLAYING))
        self.chooser.pick("sonos")
        self.assertEqual((self.chooser.shown, self.chooser.manual), ("sonos", True))
        self.chooser.pick(AUTO)
        self.assertEqual((self.chooser.shown, self.chooser.manual), ("pc", False))

    def test_choice_that_is_not_there(self):
        self.after(("sonos", PLAYING))
        for name in ("pc", "nonsense"):
            self.chooser.pick(name)
            self.assertEqual((self.chooser.shown, self.chooser.manual), ("sonos", False))
        self.after(("pc", PAUSED))
        self.chooser.pick("pc")
        self.assertEqual(self.after(("pc", OFFLINE)), "sonos")
        self.assertFalse(self.chooser.manual)


if __name__ == "__main__":
    unittest.main()
