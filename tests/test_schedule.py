"""The rules for the cover, the saver and the darkness, minute by minute. And the choices about them."""
import json
import pathlib
import tempfile
import unittest
from dataclasses import replace
from unittest import mock

from helpers import wait_until

import night
import savers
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


class ByLot(unittest.TestCase):
    """The choice "Random"."""
    def setUp(self):
        self.schedule = Schedule(Settings(saver=savers.RANDOM, saver_after=5, dark_after=0))

    def drawn(self, now):
        what, saver, _ = self.schedule.at(now)
        self.assertEqual(what, SAVER)
        self.assertEqual(self.schedule.at(now + 1)[1], saver, "it stays as long as it is on the screen")
        return saver

    def after_each_turn_of_the_knob(self, turns=60):
        seen = []
        for turn in range(1, turns + 1):
            now = turn * 10 * MINUTE
            self.schedule.touch(now)
            self.assertEqual(self.schedule.at(now)[0], COVER)
            seen.append(self.drawn(now + COVER_FOR))
        self.assertFalse(any(one == next_one for one, next_one in zip(seen, seen[1:])), seen)
        return set(seen)

    def test_in_silence_every_saver_has_its_turn(self):
        self.schedule.show(0, is_playing=False)
        self.assertEqual(self.after_each_turn_of_the_knob(200), set(savers.NAMES))

    def test_with_music_only_those_that_move_with_it(self):
        self.schedule.show(0, is_playing=True, is_heard=True)
        self.assertEqual(self.after_each_turn_of_the_knob(), {"scope", "spectrum", "deck", "visualizer"})
        self.schedule.settings = replace(self.schedule.settings, options={"scope": {"waves": ["beat"]}})
        self.assertEqual(self.after_each_turn_of_the_knob(), {"spectrum", "deck", "visualizer"})
        self.schedule.show(1, is_playing=True, is_heard=False)
        self.assertEqual(self.schedule.at(9000 * MINUTE)[0], COVER, "a Sonos speaker")

    def test_a_click_draws_another_one(self):
        self.schedule.show(0, is_playing=True)
        seen = []
        for click in range(20):
            self.schedule.try_out(click, savers.RANDOM)
            seen.append(self.drawn(click))
            self.schedule.news(click)  # the next track changes nothing
            self.assertEqual(self.drawn(click), seen[-1])
        self.assertFalse(any(one == next_one for one, next_one in zip(seen, seen[1:])), seen)


class Night(unittest.TestCase):
    def test_over_midnight_and_not(self):
        self.assertEqual([hour for hour in range(24) if night.is_night(hour, 22, 6)], [0, 1, 2, 3, 4, 5, 22, 23])
        self.assertEqual([hour for hour in range(24) if night.is_night(hour, 1, 4)], [1, 2, 3])

    def test_told_when_it_begins_and_shown_by_day(self):
        told, hour = [], 12
        with (mock.patch.object(night, "LOOK_EVERY", 0.01), mock.patch.object(night, "SHOWN_FOR", 0.05),
              mock.patch.object(night.time, "localtime", lambda: mock.Mock(tm_hour=hour))):
            self.addCleanup(night.use, False, 0, 0, 100)
            night.use(True, 23, 10, 30)
            night.start(told.append)
            self.assertTrue(wait_until(lambda: told == [100]))
            hour = 23
            self.assertTrue(wait_until(lambda: told == [100, 30]))
            night.use(True, 23, 10, 50)
            self.assertTrue(wait_until(lambda: told == [100, 30, 50]))
            hour = 10
            self.assertTrue(wait_until(lambda: told == [100, 30, 50, 100]))
            night.show()
            self.assertTrue(wait_until(lambda: told == [100, 30, 50, 100, 50, 100]), told)
            night.use(False, 23, 10, 50)
            night.show()
            self.assertFalse(wait_until(lambda: len(told) > 6, seconds=0.1), "there is no night to be shown")


class Choices(unittest.TestCase):
    def test_only_what_makes_sense(self):
        old = Settings()
        self.assertEqual(old.changed({"saver": "nixie"}).saver, "nixie")
        self.assertIsNone(old.changed({"saver": None}).saver)
        self.assertEqual(old.changed({"saver": "doom", "type": "settings", "dark_after": -3}).saver, old.saver)
        self.assertEqual(old.changed({"dark_after": -3}).dark_after, 0)
        self.assertEqual(old.changed({"speaker": "Bath"}).speaker, "Bath")
        self.assertIsNone(old.changed({"speaker": 7}).speaker)

    def test_random_is_a_choice_and_not_a_saver(self):
        self.assertEqual(Settings().changed({"saver": "random"}).saver, savers.RANDOM)
        self.assertNotIn(savers.RANDOM, savers.NAMES)
        self.assertEqual(Settings().described()["savers"][-1], {"id": "random", "title": "Random", "options": []})

    def test_the_controller_itself(self):
        def shown(chosen):
            return [option["id"] for option in chosen.described()["controller"]]

        day = Settings().changed({"controller": {"light": 40, "night": "yes", "night_ends": "13", "door": 1}})
        self.assertEqual(day.controller, {"light": 40})
        self.assertEqual(shown(day), ["light", "night"])
        dark = day.changed({"controller": {"night": True, "night_begins": "0"}})
        self.assertEqual(dark.of_controller(), {
            "light": 40, "night": True, "night_begins": "0", "night_ends": "10", "night_brightness": 30})
        self.assertEqual(shown(dark), list(dark.of_controller()))

    def test_saved_and_loaded(self):
        with tempfile.TemporaryDirectory() as folder:
            file = pathlib.Path(folder) / "settings.json"
            with mock.patch.object(settings, "_file", file):
                self.assertEqual(settings.load(), Settings())
                chosen = Settings(saver=None, saver_after=1, dark_after=0, speaker="Bath", controller={"night": True})
                settings.save(chosen)
                self.assertEqual(settings.load(), chosen)
                file.write_text(json.dumps({"saver_after": "soon"}))
                self.assertEqual(settings.load(), Settings())


if __name__ == "__main__":
    unittest.main()
