import io
import os
import tempfile
import unittest

from rpegblinky import brightness, cli, device, protocol as p
from rpegblinky.fakeboard import FakeBoard

RED, WHITE = (255, 0, 0), (255, 255, 255)


class Level(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = d.name

    def test_full_brightness_until_something_is_chosen(self):
        self.assertEqual(brightness.load(self.home), 100)

    def test_a_saved_level_is_read_back(self):
        brightness.save(self.home, 50)
        self.assertEqual(brightness.load(self.home), 50)

    def test_levels_outside_5_to_100_are_refused(self):
        for level in (0, 4, 101, -20):
            with self.assertRaises(ValueError):
                brightness.save(self.home, level)

    def test_a_damaged_file_means_full_brightness(self):
        with open(os.path.join(self.home, brightness.FILE), "w") as f:
            f.write('{"level": "dim"}')
        self.assertEqual(brightness.load(self.home), 100)

    def test_half_brightness_halves_each_part_of_a_color(self):
        self.assertEqual(brightness.scale((255, 128, 0), 50), (128, 64, 0))

    def test_full_brightness_leaves_a_color_alone(self):
        self.assertEqual(brightness.scale((255, 128, 1), 100), (255, 128, 1))

    def test_a_dimmed_color_never_goes_fully_dark(self):
        self.assertEqual(brightness.scale((3, 0, 0), 10), (1, 0, 0))

    def test_the_editor_steps_down_through_its_levels_and_back_to_full(self):
        seen, level = [], 100
        for _ in range(5):
            level = brightness.next_level(level)
            seen.append(level)
        self.assertEqual(seen, [75, 50, 25, 10, 100])

    def test_stepping_from_an_in_between_level_goes_to_the_next_one_down(self):
        self.assertEqual(brightness.next_level(60), 50)


class Lights(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = d.name
        self.state = os.path.join(d.name, "active-colors.json")
        self.fakes = [FakeBoard(player=1, buttons=(5, 6), color=WHITE, brightness=7),
                      FakeBoard(player=2, buttons=(5,), color=WHITE, brightness=7)]

    def boards(self):
        return [device.Board(f, "fake%d" % f.player) for f in self.fakes]

    def run_cli(self, *argv):
        out = io.StringIO()
        code = cli.main(list(argv), open_boards=self.boards, state_path=self.state,
                        home=self.home, out=out, sleep=lambda s: None)
        return code, out.getvalue()

    def test_colors_reach_the_board_dimmed_to_the_saved_level(self):
        brightness.save(self.home, 50)
        device.apply(self.boards(), {"P1_BUTTON1": RED}, self.state)
        self.assertEqual(self.fakes[0].colors[0], (128, 0, 0))

    def test_at_full_brightness_colors_reach_the_board_unchanged(self):
        device.apply(self.boards(), {"P1_BUTTON1": RED}, self.state)
        self.assertEqual(self.fakes[0].colors[0], RED)

    def test_the_boards_own_colors_come_back_undimmed(self):
        brightness.save(self.home, 25)
        device.apply(self.boards(), {"P1_BUTTON1": RED}, self.state)
        device.restore(self.boards(), self.state)
        self.assertEqual(self.fakes[0].colors[0], WHITE)

    def test_settings_report_the_boards_own_brightness_value(self):
        self.assertEqual(self.boards()[0].settings().brightness, 7)

    def test_detect_shows_the_boards_own_brightness_value(self):
        _, out = self.run_cli("detect")
        self.assertIn("board brightness value 7", out)

    def test_brightness_alone_reports_the_level_and_the_boards_values(self):
        code, out = self.run_cli("brightness")
        self.assertEqual(code, 0)
        self.assertIn("Brightness is 100%.", out)
        self.assertIn("Player 1: board brightness value 7", out)
        self.assertIn("Player 2: board brightness value 7", out)

    def test_brightness_with_a_number_saves_it_and_relights_the_buttons(self):
        self.run_cli("fill", "red")
        code, out = self.run_cli("brightness", "50")
        self.assertEqual(code, 0)
        self.assertEqual(brightness.load(self.home), 50)
        self.assertIn("Brightness is 50%.", out)

    def test_a_brightness_outside_5_to_100_is_refused(self):
        code, out = self.run_cli("brightness", "200")
        self.assertEqual(code, 1)
        self.assertIn("5 to 100", out)
        self.assertEqual(brightness.load(self.home), 100)

    def test_board_value_is_sent_as_a_live_setting_and_never_saved(self):
        code, out = self.run_cli("brightness", "board", "3")
        self.assertEqual(code, 0)
        self.assertEqual([f.brightness for f in self.fakes], [3, 3])
        self.assertIn("Player 1: board brightness value was 7, now 3", out)
        self.assertIn("rpegctl brightness board 7", out)
        for fake in self.fakes:
            self.assertFalse([w for w in fake.writes if w[1] == 0x80])

    def test_a_board_value_write_changes_nothing_else_in_the_settings(self):
        before = self.boards()[0].settings().raw
        self.run_cli("brightness", "board", "3")
        after = self.boards()[0].settings().raw
        self.assertEqual(before[5:7] + before[8:13], after[5:7] + after[8:13])

    def test_a_board_that_ignores_the_value_is_reported(self):
        self.fakes[0].ignore_settings_writes = True
        code, out = self.run_cli("brightness", "board", "3")
        self.assertEqual(code, 1)
        self.assertIn("did not confirm", out)

    def test_board_values_outside_0_to_255_are_refused(self):
        code, out = self.run_cli("brightness", "board", "300")
        self.assertEqual(code, 1)
        self.assertEqual([f.brightness for f in self.fakes], [7, 7])


if __name__ == "__main__":
    unittest.main()
