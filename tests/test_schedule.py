"""The rules for the cover, the saver and the darkness, minute by minute. And the choices about them."""
import json
import pathlib
import tempfile
import unittest
from unittest import mock

import helpers  # noqa: F401 - it makes the program importable

import settings
from schedule import COVER, COVER_FOR, DARK, NEVER, SAVER, Schedule
from settings import Settings

MINUTE = 60


class Rules(unittest.TestCase):
    def setUp(self):
        self.schedule = Schedule(Settings(saver="fire", saver_after=5, dark_after=60))

    def at(self, minutes):
        what, saver, lasts = self.schedule.at(minutes * MINUTE)
        return what, lasts / MINUTE

    def test_nothing_is_known_yet(self):
        self.assertEqual(self.at(0), (DARK, NEVER))

    def test_music_keeps_the_cover(self):
        self.schedule.show(0, is_playing=True)
        self.assertEqual(self.at(500), (COVER, NEVER))

    def test_music_that_moves_a_saver(self):
        self.schedule.settings = Settings(saver="spectrum", saver_after=5)
        self.schedule.show(0, is_playing=True, is_heard=True)
        self.assertEqual(self.schedule.at(0), (COVER, None, COVER_FOR))
        self.assertEqual(self.schedule.at(COVER_FOR), (SAVER, "spectrum", NEVER))
        self.schedule.news(60)  # the next track
        self.assertEqual(self.schedule.at(60 + COVER_FOR - 1), (COVER, None, 1))
        self.assertEqual(self.schedule.at(60 + COVER_FOR)[0], SAVER)
        self.schedule.show(80, is_playing=False, is_heard=True)
        self.assertEqual(self.schedule.at(100)[0], COVER, "silence has its own rules")
        self.schedule.show(110, is_playing=True)
        self.assertEqual(self.schedule.at(500), (COVER, None, NEVER), "a Sonos speaker")

    def test_most_savers_do_not_care_for_the_music(self):
        self.schedule.show(0, is_playing=True, is_heard=True)
        self.assertEqual(self.at(500), (COVER, NEVER))
        for waves, seen in (["beat"], COVER), (["beat", "music"], SAVER):
            self.schedule.settings = Settings(saver="scope", options={"scope": {"waves": waves}})
            self.assertEqual(self.at(500)[0], seen, waves)

    def test_silence(self):
        self.schedule.show(0, is_playing=True)
        self.schedule.show(100 * MINUTE, is_playing=False)
        self.assertEqual(self.at(100), (COVER, 5))
        self.schedule.show(103 * MINUTE, is_playing=False)  # it is still the same silence
        self.assertEqual(self.at(103), (COVER, 2))
        self.assertEqual(self.at(105), (SAVER, 55))
        self.assertEqual(self.at(160), (DARK, NEVER))
        self.schedule.show(170 * MINUTE, is_playing=True)
        self.assertEqual(self.at(170), (COVER, NEVER))

    def test_the_knob_in_the_silence(self):
        self.schedule.show(0, is_playing=False)
        self.schedule.touch(90 * MINUTE)
        self.assertEqual(self.at(90), (COVER, COVER_FOR / 60))
        self.assertEqual(self.at(91)[0], SAVER)
        self.assertEqual(self.at(150), (DARK, NEVER))

    def test_what_nobody_touched_does_not_put_off_the_darkness(self):
        self.schedule.show(0, is_playing=False)
        self.schedule.news(50 * MINUTE)  # the PC went to sleep, and now it is the cover of a speaker
        self.assertEqual(self.at(50), (COVER, COVER_FOR / 60))
        self.assertEqual(self.at(59)[0], SAVER)
        self.assertEqual(self.at(60), (DARK, NEVER))
        self.schedule.news(70 * MINUTE)
        self.assertEqual(self.at(70), (COVER, COVER_FOR / 60))
        self.assertEqual(self.at(71), (DARK, NEVER))

    def test_the_network_was_gone(self):
        self.schedule.show(0, is_playing=False)
        self.schedule.nothing_to_show(90 * MINUTE)
        self.schedule.show(91 * MINUTE, is_playing=False)
        self.assertEqual(self.at(91), (DARK, NEVER), "it is still the same silence")
        self.schedule.show(100 * MINUTE, is_playing=True)
        self.schedule.nothing_to_show(200 * MINUTE)
        self.schedule.show(201 * MINUTE, is_playing=False)
        self.assertEqual(self.at(201), (COVER, 4), "the music ended with the network")

    def test_no_saver(self):
        self.schedule.settings = Settings(saver=None, dark_after=30)
        self.schedule.show(0, is_playing=False)
        self.assertEqual(self.at(29), (COVER, 1))
        self.assertEqual(self.at(30), (DARK, NEVER))

    def test_never_dark(self):
        self.schedule.settings = Settings(saver="fire", dark_after=0)
        self.schedule.show(0, is_playing=False)
        self.assertEqual(self.at(5000), (SAVER, NEVER))
        self.schedule.settings = Settings(saver=None, dark_after=0)
        self.assertEqual(self.at(5000), (COVER, NEVER))

    def test_dark_before_the_saver(self):
        self.schedule.settings = Settings(saver="fire", saver_after=20, dark_after=10)
        self.schedule.show(0, is_playing=False)
        self.assertEqual(self.at(9), (COVER, 1))
        self.assertEqual(self.at(15), (DARK, NEVER))

    def test_trying_out(self):
        self.schedule.try_out(0, "nixie")  # even if every source is off
        self.assertEqual(self.schedule.at(0), (SAVER, "nixie", 60))
        self.assertEqual(self.at(1), (DARK, NEVER))
        self.schedule.show(2 * MINUTE, is_playing=True)
        self.schedule.try_out(2 * MINUTE, "nixie")
        self.schedule.show(2 * MINUTE + 1, is_playing=True)
        self.schedule.news(2 * MINUTE + 1)  # the next track does not end it
        self.assertEqual(self.schedule.at(2 * MINUTE + 1)[0], SAVER)
        self.schedule.touch(2 * MINUTE + 2)
        self.assertEqual(self.schedule.at(2 * MINUTE + 2)[0], COVER)

    def test_enough_of_it(self):
        self.schedule.show(0, is_playing=False)
        self.schedule.try_out(10 * MINUTE, "nixie")
        self.schedule.try_out(10 * MINUTE, None)
        self.assertEqual(self.at(10), (COVER, COVER_FOR / 60))
        self.assertEqual(self.schedule.at(11 * MINUTE)[:2], (SAVER, "fire"))

    def test_music_ends_trying_out(self):
        self.schedule.show(0, is_playing=False)
        self.schedule.try_out(1, "nixie")
        self.schedule.show(2, is_playing=True)
        self.assertEqual(self.schedule.at(2)[0], COVER)


class Choices(unittest.TestCase):
    def test_only_what_makes_sense(self):
        old = Settings()
        self.assertEqual(old.changed({"saver": "nixie"}).saver, "nixie")
        self.assertIsNone(old.changed({"saver": None}).saver)
        self.assertEqual(old.changed({"saver": "doom", "type": "settings", "dark_after": -3}).saver, old.saver)
        self.assertEqual(old.changed({"dark_after": -3}).dark_after, 0)
        self.assertEqual(old.changed({"speaker": "Bath"}).speaker, "Bath")
        self.assertIsNone(old.changed({"speaker": 7}).speaker)

    def test_saved_and_loaded(self):
        with tempfile.TemporaryDirectory() as folder:
            file = pathlib.Path(folder) / "settings.json"
            with mock.patch.object(settings, "_file", file):
                self.assertEqual(settings.load(), Settings())
                chosen = Settings(saver=None, saver_after=1, dark_after=0, speaker="Bath")
                settings.save(chosen)
                self.assertEqual(settings.load(), chosen)
                file.write_text(json.dumps({"saver_after": "soon"}))
                self.assertEqual(settings.load(), Settings())


if __name__ == "__main__":
    unittest.main()
