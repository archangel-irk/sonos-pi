"""The rules of chooser.py, one test for each."""
import unittest

import helpers  # noqa: F401 - makes the program importable
from chooser import AUTO, Chooser
from playback import Playback

PLAYING = Playback(online=True, playing=True)
PAUSED = Playback(online=True)
OFFLINE = Playback()


class Rules(unittest.TestCase):
    def setUp(self):
        self.chooser = Chooser(["sonos", "pc"])

    def after(self, *changes):
        for name, playback in changes:
            self.chooser.update(name, playback)
        return self.chooser.shown

    def test_started_last_wins(self):
        self.after(("sonos", PLAYING), ("pc", PAUSED))
        self.assertEqual(self.after(("pc", PLAYING)), "pc")
        self.assertEqual(self.after(("sonos", PAUSED), ("sonos", PLAYING)), "sonos")

    def test_the_other_one_takes_over(self):
        self.after(("sonos", PLAYING), ("pc", PAUSED), ("pc", PLAYING))
        self.assertEqual(self.after(("pc", PAUSED)), "sonos")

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

    def test_choice_by_hand(self):
        self.after(("sonos", PAUSED), ("sonos", PLAYING), ("pc", PAUSED))
        self.chooser.pick("pc")
        self.assertEqual(self.after(("sonos", PLAYING)), "pc", "a new track is not a start")
        self.assertEqual(self.after(("sonos", PAUSED), ("sonos", PLAYING)), "sonos")
        self.assertFalse(self.chooser.manual)

    def test_back_to_auto(self):
        self.after(("sonos", PLAYING), ("pc", PAUSED))
        self.chooser.pick("pc")
        self.chooser.pick(AUTO)
        self.assertEqual((self.chooser.shown, self.chooser.manual), ("sonos", False))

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
