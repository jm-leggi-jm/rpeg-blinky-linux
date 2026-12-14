import json
import os
import tempfile
import unittest

from rpegblinky import dim


class DimSetting(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = d.name

    def test_it_sweeps_one_player_after_the_other_until_something_else_is_chosen(self):
        self.assertEqual(dim.load(self.home), "One after the other")

    def test_a_saved_choice_is_read_back(self):
        dim.save(self.home, "Crossing")
        self.assertEqual(dim.load(self.home), "Crossing")
        self.assertEqual(dim.describe(self.home), "Crossing")

    def test_an_unknown_choice_is_refused(self):
        with self.assertRaises(ValueError):
            dim.save(self.home, "Menu browsing")

    def test_a_choice_saved_by_an_older_build_becomes_the_usual_sweep(self):
        for old in ("Game start", "Menu browsing"):
            with open(os.path.join(self.home, dim.FILE), "w") as f:
                json.dump({"when": old}, f)
            self.assertEqual(dim.load(self.home), "One after the other")
            self.assertTrue(dim.plays(self.home, "game-start"))

    def test_the_choices_go_round(self):
        self.assertEqual([dim.next_mode(name) for name in ("One after the other", "In sync", "Crossing", "Off")],
                         ["In sync", "Crossing", "Off", "One after the other"])

    def test_it_plays_at_game_start_and_never_while_browsing(self):
        for name in ("One after the other", "In sync", "Crossing"):
            dim.save(self.home, name)
            self.assertEqual([dim.plays(self.home, e) for e in ("game-start", "game-selected", "system-selected", "game-stop")],
                             [True, False, False, False])

    def test_off_plays_nothing(self):
        dim.save(self.home, "Off")
        self.assertFalse(dim.plays(self.home, "game-start"))

    def test_each_choice_names_how_the_two_players_move(self):
        seen = []
        for name in ("One after the other", "In sync", "Crossing"):
            dim.save(self.home, name)
            seen.append(dim.pattern(self.home))
        self.assertEqual(seen, ["across", "sync", "cross"])
