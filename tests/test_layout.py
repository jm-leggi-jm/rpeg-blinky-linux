"""Lighting the physical buttons Batocera actually assigns to each game button."""
import io
import json
import os
import tempfile
import unittest

from rpegblinky import cli, device, editor, events, layout, palettes
from rpegblinky.fakeboard import FakeBoard

RED, BLUE, WHITE = (255, 0, 0), (0, 0, 255), (255, 255, 255)
PANEL = {"b": "BUTTON5", "a": "BUTTON6", "y": "BUTTON1", "x": "BUTTON2",
         "pageup": "BUTTON3", "pagedown": "BUTTON4"}
INI = ("[sf2]\nP1_BUTTON1=Red\nP1_BUTTON4=Blue\nP1_START=White\n\n"
       "[pacman]\nP1_BUTTON1=Red\nP1_BUTTON2=Blue\nP1_JOYSTICK=White\nP2_BUTTON1=Red\n\n"
       "[mslug]\nP1_BUTTON1=Red\nP1_BUTTON2=Blue\n\n"
       "[fallback:Super Nintendo Entertainment System]\nP1_BUTTON1=Red\n")


class LayoutCase(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = d.name
        with open(os.path.join(self.home, "Colors.ini"), "w") as f:
            f.write(INI)

    def panel(self, mapping=PANEL):
        with open(os.path.join(self.home, "panel.json"), "w") as f:
            json.dump({"pad": mapping}, f)

    def find(self, system, rom):
        return layout.find(self.home, system, rom)[0]


class Remap(LayoutCase):
    def test_with_no_panel_described_nothing_moves(self):
        self.assertEqual(self.find("mame", "pacman.zip")["P1_BUTTON1"], "Red")

    def test_game_button_one_lights_the_south_button(self):
        self.panel()
        found = self.find("mame", "pacman.zip")
        self.assertEqual((found["P1_BUTTON5"], found["P1_BUTTON6"]), ("Red", "Blue"))
        self.assertNotIn("P1_BUTTON1", found)

    def test_every_player_is_moved_the_same_way(self):
        self.panel()
        self.assertEqual(self.find("mame", "pacman.zip")["P2_BUTTON5"], "Red")

    def test_start_coin_and_stick_stay_where_they_are(self):
        self.panel()
        self.assertEqual(self.find("mame", "pacman.zip")["P1_JOYSTICK"], "White")
        self.assertEqual(self.find("mame", "sf2.zip")["P1_START"], "White")

    def test_street_fighter_games_use_batoceras_six_button_layout(self):
        self.panel()
        found = self.find("mame", "sf2.zip")       # punches on west/north/L1, kicks on south/east/R1
        self.assertEqual((found["P1_BUTTON1"], found["P1_BUTTON5"]), ("Red", "Blue"))

    def test_neo_geo_games_use_batoceras_neo_geo_layout(self):
        self.panel()
        found = self.find("mame", "mslug.zip")     # A on west, B on south
        self.assertEqual((found["P1_BUTTON1"], found["P1_BUTTON5"]), ("Red", "Blue"))

    def test_other_arcade_systems_use_the_standard_layout(self):
        self.panel()
        self.assertEqual(self.find("fbneo", "pacman.zip")["P1_BUTTON5"], "Red")

    def test_street_fighter_games_get_punches_on_top_under_finalburn_neo_too(self):
        self.panel()
        found = self.find("fbneo", "sf2.zip")
        self.assertEqual((found["P1_BUTTON1"], found["P1_BUTTON5"]), ("Red", "Blue"))

    def test_neo_geo_games_keep_the_standard_layout_outside_mame(self):
        self.panel()
        found = self.find("neogeo", "mslug.zip")
        self.assertEqual((found["P1_BUTTON5"], found["P1_BUTTON6"]), ("Red", "Blue"))

    def test_console_systems_are_left_alone(self):
        self.panel()
        self.assertEqual(self.find("snes", "zelda.sfc")["P1_BUTTON1"], "Red")

    def test_a_game_button_with_no_light_on_the_panel_is_dropped(self):
        self.panel({"b": "BUTTON5"})
        found = self.find("mame", "pacman.zip")
        self.assertEqual(found["P1_BUTTON5"], "Red")
        self.assertNotIn("Blue", found.values())

    def test_going_to_the_panel_and_back_gives_the_same_palette(self):
        self.panel()
        game = {"P1_BUTTON%d" % n: "#00000%d" % n for n in range(1, 7)}
        game["P1_START"] = "#FFFFFF"
        there = layout.to_panel(self.home, "mame", "sf2.zip", game)
        self.assertEqual(layout.to_game(self.home, "mame", "sf2.zip", there), game)


class CommandLine(LayoutCase):
    def run_cli(self, *argv):
        out = io.StringIO()
        fakes = [FakeBoard(player=1, buttons=(5, 6, 7, 9, 10, 11), color=WHITE)]
        self.fake = fakes[0]
        code = cli.main(list(argv), open_boards=lambda: [device.Board(f, "fake") for f in fakes],
                        home=self.home, out=out, sleep=lambda s: None)
        return code, out.getvalue()

    def test_describing_the_panel_saves_it_and_reads_it_back(self):
        code, out = self.run_cli("panel", "south=5", "east=6", "west=1", "north=2", "l1=3", "r1=4")
        self.assertEqual(code, 0)
        self.assertEqual(layout.load_panel(self.home), PANEL)
        self.assertIn("south", out)
        self.assertIn("button 5", out)

    def test_panel_alone_says_when_nothing_is_set(self):
        self.assertIn("not described", self.run_cli("panel")[1])

    def test_a_word_it_does_not_know_is_refused_and_nothing_is_saved(self):
        code, _ = self.run_cli("panel", "south=5", "sideways=2")
        self.assertEqual(code, 1)
        self.assertEqual(layout.load_panel(self.home), {})

    def test_two_pad_buttons_cannot_share_a_light(self):
        self.assertEqual(self.run_cli("panel", "south=5", "east=5")[0], 1)

    def test_clear_forgets_the_panel(self):
        self.run_cli("panel", "south=5")
        self.run_cli("panel", "clear")
        self.assertEqual(layout.load_panel(self.home), {})

    def test_show_prints_the_buttons_that_will_really_light(self):
        self.panel()
        _, out = self.run_cli("show", "mame", "pacman.zip")
        self.assertIn("P1_BUTTON5", out)
        self.assertIn("standard", out)

    def test_starting_a_game_lights_the_remapped_buttons(self):
        self.panel()
        self.run_cli("event", "game-start", "mame", "pacman.zip")
        self.assertEqual((self.fake.colors[4], self.fake.colors[5], self.fake.colors[0]),
                         (RED, BLUE, (0, 0, 0)))


class Editing(LayoutCase):
    def setUp(self):
        super().setUp()
        self.panel()
        self.ed = editor.Editor(self.home, self.home, lambda: [])

    def test_the_editor_shows_a_game_as_it_will_light(self):
        self.assertEqual(self.ed.palette("mame", "pacman.zip")["colors"]["P1_BUTTON5"], "#FF0000")

    def test_saving_from_the_editor_stores_game_buttons_not_panel_positions(self):
        self.ed.save_game("mame", "pacman.zip", {"P1_BUTTON5": "#00FF00", "P1_START": "#FFFFFF"})
        saved = palettes.read_sections(os.path.join(self.home, "Colors.ini"))["mame:pacman"]
        self.assertEqual(saved, {"P1_BUTTON1": "#00FF00", "P1_START": "#FFFFFF"})

    def test_what_was_saved_comes_back_on_the_same_physical_button(self):
        self.ed.save_game("mame", "sf2.zip", {"P1_BUTTON5": "#00FF00"})
        self.assertEqual(self.ed.palette("mame", "sf2.zip")["colors"]["P1_BUTTON5"], "#00FF00")


class BrightnessMoves(LayoutCase):
    """A button's brightness is saved per game button, so it travels with that button."""

    def setUp(self):
        super().setUp()
        with open(os.path.join(self.home, "Colors.ini"), "a") as f:
            f.write("\n[galaga]\nBRIGHTNESS=50\nP1_BUTTON1=Red\nP1_BUTTON1_BRIGHTNESS=25\n")
        self.panel()

    def test_a_buttons_brightness_lands_on_the_same_light_as_its_color(self):
        found = self.find("mame", "galaga.zip")
        self.assertEqual((found["P1_BUTTON5"], found["P1_BUTTON5_BRIGHTNESS"]), ("Red", "25"))
        self.assertNotIn("P1_BUTTON1_BRIGHTNESS", found)

    def test_the_palettes_brightness_stays_put(self):
        self.assertEqual(self.find("mame", "galaga.zip")["BRIGHTNESS"], "50")

    def test_saving_moves_it_back_to_the_game_button(self):
        game = layout.to_game(self.home, "mame", "galaga.zip",
                              {"P1_BUTTON5": "#FF0000", "P1_BUTTON5_BRIGHTNESS": "25", "BRIGHTNESS": "50"})
        self.assertEqual(game, {"P1_BUTTON1": "#FF0000", "P1_BUTTON1_BRIGHTNESS": "25", "BRIGHTNESS": "50"})


if __name__ == "__main__":
    unittest.main()
