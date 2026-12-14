import io
import os
import tempfile
import unittest

from unittest import mock

from rpegblinky import cli, device, events
from rpegblinky.fakeboard import FakeBoard

RED, BLUE, BLACK, WHITE = (255, 0, 0), (0, 0, 255), (0, 0, 0), (255, 255, 255)


class Cli(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.state = os.path.join(d.name, "active-colors.json")
        self.home = d.name
        self.opened = 0
        self.fakes = [FakeBoard(player=1, buttons=(5, 6), color=WHITE),
                      FakeBoard(player=2, buttons=(5,), color=BLUE)]
        self.closed = 0
        self.sleeps = []

    def open_boards(self):
        test = self

        class Closing(device.Board):
            def close(self):
                test.closed += 1

        self.opened += 1
        return [Closing(f, "fake%d" % f.player) for f in self.fakes]

    def run_cli(self, *argv):
        out = io.StringIO()
        code = cli.main(list(argv), open_boards=self.open_boards, state_path=self.state,
                        home=self.home, out=out, sleep=self.sleeps.append)
        return code, out.getvalue()

    def test_detect_lists_each_player_control_and_color(self):
        code, out = self.run_cli("detect")
        self.assertEqual(code, 0)
        self.assertIn("Player 1", out)
        self.assertIn("P1_BUTTON2", out)
        self.assertIn("P2_BUTTON1", out)
        self.assertIn("#0000FF", out)

    def test_detect_names_the_two_player_input_mode(self):
        for fake in self.fakes:
            fake.input_mode = 2
        _, out = self.run_cli("detect")
        self.assertIn("input: Two-player", out)

    def test_detect_without_a_board_fails_and_says_so(self):
        self.fakes = []
        code, out = self.run_cli("detect")
        self.assertEqual(code, 1)
        self.assertIn("No RPEG", out)

    def test_set_changes_one_button_and_leaves_the_rest(self):
        code, _ = self.run_cli("set", "p1_button1", "red")
        self.assertEqual(code, 0)
        self.assertEqual(self.fakes[0].colors, [RED, WHITE])
        self.assertEqual(self.fakes[1].colors, [BLUE])

    def test_set_unknown_control_fails_and_lists_the_real_ones(self):
        code, out = self.run_cli("set", "P1_BUTTON8", "red")
        self.assertEqual(code, 1)
        self.assertIn("P1_BUTTON1", out)
        self.assertEqual(self.fakes[0].led_writes, 0)

    def test_set_bad_color_fails_without_touching_the_board(self):
        code, out = self.run_cli("set", "P1_BUTTON1", "reddish")
        self.assertEqual(code, 1)
        self.assertIn("unknown color", out)
        self.assertEqual(self.fakes[0].writes, [])

    def test_fill_colors_every_led_on_every_player(self):
        self.run_cli("fill", "#FF0000")
        self.assertEqual([f.colors for f in self.fakes], [[RED, RED], [RED]])

    def test_default_puts_the_original_colors_back(self):
        self.run_cli("fill", "red")
        code, _ = self.run_cli("default")
        self.assertEqual(code, 0)
        self.assertEqual([f.colors for f in self.fakes], [[WHITE, WHITE], [BLUE]])

    def test_test_lights_each_led_once_then_restores(self):
        lit = []
        self.sleeps = type("S", (), {"append": lambda s, _: lit.append(
            [c for f in self.fakes for c in f.colors])})()
        code, out = self.run_cli("test")
        self.assertEqual(code, 0)
        self.assertEqual(lit, [[WHITE, BLACK, BLACK], [BLACK, WHITE, BLACK], [BLACK, BLACK, WHITE]])
        self.assertEqual([f.colors for f in self.fakes], [[WHITE, WHITE], [BLUE]])
        self.assertIn("P1_BUTTON2", out)

    def test_board_errors_become_exit_code_1_with_a_message(self):
        self.fakes[0].silent = True
        code, out = self.run_cli("detect")
        self.assertEqual(code, 1)
        self.assertIn("Error:", out)

    def test_boards_are_closed_afterwards(self):
        self.run_cli("detect")
        self.assertEqual(self.closed, 2)

    def palette(self, text):
        with open(os.path.join(self.home, "Colors.ini"), "w") as f:
            f.write(text)

    def test_show_prints_the_source_and_colors_without_opening_the_board(self):
        self.palette("[sf2]\nP1_BUTTON1=Red\n")
        code, out = self.run_cli("show", "mame", "/roms/mame/sf2.zip")
        self.assertEqual(code, 0)
        self.assertIn("Colors.ini for sf2", out)
        self.assertIn("P1_BUTTON1", out)
        self.assertIn("#FF0000", out)
        self.assertEqual(self.opened, 0)

    def test_apply_shows_the_games_palette_on_the_board(self):
        self.palette("[sf2]\nP1_BUTTON1=Red\nP2_BUTTON1=Lime\n")
        code, out = self.run_cli("apply", "mame", "sf2.zip")
        self.assertEqual(code, 0)
        self.assertEqual([f.colors for f in self.fakes], [[RED, BLACK], [(0, 255, 0)]])
        self.assertIn("Colors.ini for sf2", out)

    def test_apply_with_no_palette_and_menu_colors_off_returns_to_board_colors(self):
        self.palette("[sf2]\nP1_BUTTON1=Red\n")
        with open(os.path.join(self.home, "MenuPalette.json"), "w") as f:
            f.write('{"Enabled": false, "Colors": {}}')
        self.run_cli("apply", "mame", "sf2.zip")
        code, out = self.run_cli("apply", "ports", "doom.sh")
        self.assertEqual(code, 0)
        self.assertEqual([f.colors for f in self.fakes], [[WHITE, WHITE], [BLUE]])
        self.assertIn("board's colors", out)

    def test_apply_for_a_snes_game_without_a_palette_uses_the_snes_colors(self):
        self.palette("")
        code, out = self.run_cli("apply", "snes", "zelda.sfc")
        self.assertEqual(code, 0)
        self.assertEqual(self.fakes[0].colors[0], (128, 0, 255))
        self.assertIn("Built-in colors for snes", out)

    def test_import_of_a_folder_without_rpegblinky_fails_with_a_message(self):
        code, out = self.run_cli("import", self.home)
        self.assertEqual(code, 1)
        self.assertIn("RPEGBlinky.exe not found", out)
        self.assertEqual(self.opened, 0)

    def test_event_changes_the_leds_and_is_logged(self):
        self.palette("[sf2]\nP1_BUTTON1=Red\n")
        code, _ = self.run_cli("event", "game-start", "mame", "/roms/mame/sf2.zip")
        self.assertEqual(code, 0)
        self.assertEqual(self.fakes[0].colors[0], RED)
        with open(os.path.join(self.home, "rpegblinky.log")) as f:
            self.assertIn("game-start mame /roms/mame/sf2.zip: Colors.ini for sf2", f.read())

    def test_a_game_start_hands_the_dim_animation_to_the_background(self):
        self.palette("[sf2]\nP1_BUTTON1=Red\n")
        handed = []
        out = io.StringIO()
        with mock.patch.object(events, "DIM_SECONDS", 0.1):
            cli.main(["event", "game-start", "mame", "sf2.zip"], open_boards=self.open_boards,
                     state_path=self.state, home=self.home, out=out, detach=handed.append)
            self.assertEqual(len(handed), 1)
            self.assertEqual(self.fakes[0].colors[0], RED)
            before = self.fakes[0].led_writes
            self.assertLessEqual(before, 2)
            code, _ = self.run_cli("dim-play", handed[0])
        self.assertEqual(code, 0)
        self.assertGreater(self.fakes[0].led_writes - before, 3)
        self.assertEqual(self.fakes[0].colors[0], RED)

    def test_a_dim_animation_overtaken_by_a_newer_event_is_not_played(self):
        handed = []
        cli.main(["event", "game-start", "mame", "sf2.zip"], open_boards=self.open_boards,
                 state_path=self.state, home=self.home, out=io.StringIO(), detach=handed.append)
        self.run_cli("event", "game-stop")
        opened = self.opened
        self.run_cli("dim-play", handed[0])
        self.assertEqual(self.opened, opened)

    def test_unknown_event_fails_and_is_logged(self):
        code, out = self.run_cli("event", "game-paused")
        self.assertEqual(code, 1)
        self.assertIn("unknown event", out)
        with open(os.path.join(self.home, "rpegblinky.log")) as f:
            self.assertIn("Error", f.read())


class PlayersSetting(unittest.TestCase):
    """The board always presents four players; most cabinets wire two."""
    setUp = Cli.setUp
    open_boards = Cli.open_boards
    run_cli = Cli.run_cli

    def with_four(self):
        self.fakes += [FakeBoard(player=3, buttons=(5,), color=BLUE), FakeBoard(player=4, buttons=(5,), color=BLUE)]

    def test_every_player_is_used_until_told_otherwise(self):
        self.with_four()
        self.assertIn("Player 4", self.run_cli("detect")[1])

    def test_setting_two_players_hides_the_rest_and_says_so(self):
        self.with_four()
        code, out = self.run_cli("players", "2")
        self.assertEqual(code, 0)
        self.assertIn("players 1 to 2", out)
        _, out = self.run_cli("detect")
        self.assertIn("Player 2", out)
        self.assertNotIn("Player 3", out)
        self.assertIn("rpegctl players all", out)

    def test_hidden_players_are_never_written_to(self):
        self.with_four()
        self.run_cli("players", "2")
        self.run_cli("fill", "red")
        self.assertEqual(self.fakes[0].colors[0], (255, 0, 0))
        self.assertEqual((self.fakes[2].led_writes, self.fakes[3].led_writes), (0, 0))

    def test_hidden_players_interfaces_are_closed_again(self):
        self.with_four()
        self.run_cli("players", "2")
        self.closed = 0
        self.run_cli("detect")
        self.assertEqual(self.closed, 4)

    def test_frontend_events_respect_it_too(self):
        self.with_four()
        self.run_cli("players", "2")
        with open(os.path.join(self.home, "Colors.ini"), "w") as f:
            f.write("[fallback:Super Nintendo Entertainment System]\nP1_BUTTON1=Red\nP3_BUTTON1=Red\n")
        self.run_cli("event", "game-start", "snes", "zelda.sfc")
        self.assertEqual(self.fakes[0].colors[0], (255, 0, 0))
        self.assertEqual(self.fakes[2].led_writes, 0)

    def test_all_brings_every_player_back(self):
        self.with_four()
        self.run_cli("players", "2")
        self.run_cli("players", "all")
        self.assertIn("Player 4", self.run_cli("detect")[1])

    def test_with_no_number_it_reports_the_setting(self):
        self.run_cli("players", "2")
        self.assertIn("players 1 to 2", self.run_cli("players")[1])

    def test_a_silly_number_is_refused(self):
        code, out = self.run_cli("players", "0")
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()

