"""What a button's light does while it is held: the board's own display mode (settings byte 5)."""
import io
import os
import tempfile
import unittest

from rpegblinky import cli, device, press, protocol as p
from rpegblinky.fakeboard import FakeBoard

RED, WHITE = (255, 0, 0), (255, 255, 255)


class Choice(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = d.name

    def test_until_one_is_chosen_the_board_is_left_alone(self):
        self.assertEqual((press.load(self.home), press.wire(self.home)), (None, None))
        self.assertEqual(press.describe(self.home), "Always on")

    def test_a_chosen_mode_is_remembered_with_the_boards_value_for_it(self):
        for name, value in (("Always on", 2), ("Lights when pressed", 3), ("Goes dark when pressed", 8)):
            press.save(self.home, name)
            self.assertEqual((press.load(self.home), press.wire(self.home)), (name, value))

    def test_a_mode_that_does_not_exist_is_refused(self):
        with self.assertRaises(ValueError):
            press.save(self.home, "Sparkle")

    def test_a_damaged_file_counts_as_never_chosen(self):
        with open(os.path.join(self.home, press.FILE), "w") as f:
            f.write('{"mode": "Sparkle"}')
        self.assertIsNone(press.load(self.home))

    def test_the_modes_go_round_in_order(self):
        seen, mode = [], None
        for _ in range(3):
            mode = press.next_mode(mode)
            seen.append(mode)
        self.assertEqual(seen, ["Lights when pressed", "Goes dark when pressed", "Always on"])


class Frame(unittest.TestCase):
    def setUp(self):
        fake = FakeBoard(player=1, buttons=(5, 6))
        fake.display_mode, fake.brightness, fake.idle_mode, fake.idle_time, fake.input_mode = 2, 255, 5, 30, 1
        self.current = device.Board(fake, "fake").settings().raw

    def test_only_the_display_mode_changes(self):
        frame = p.display_write(self.current, 3)
        self.assertEqual((frame[1], frame[2], frame[4], frame[5]), (0x81, 4, 1, 3))
        self.assertEqual(frame[6:13], self.current[6:13])

    def test_only_the_three_known_modes_can_be_written(self):
        for mode in (0, 1, 4, 255):
            with self.assertRaises(ValueError):
                p.display_write(self.current, mode)


class PressCase(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = d.name
        self.state = os.path.join(d.name, "active-colors.json")
        self.journal = os.path.join(d.name, "press-mode.json")
        self.fakes = [FakeBoard(player=1, buttons=(5, 6), color=WHITE),
                      FakeBoard(player=2, buttons=(5,), color=WHITE)]
        for fake in self.fakes:
            fake.display_mode = 2

    def boards(self):
        return [device.Board(f, "fake%d" % f.player) for f in self.fakes]

    def modes(self):
        return [f.display_mode for f in self.fakes]


class OnTheBoard(PressCase):
    def test_with_no_mode_chosen_the_display_mode_is_never_written(self):
        device.apply(self.boards(), {"P1_BUTTON1": RED}, self.state)
        self.assertEqual(self.modes(), [2, 2])
        self.assertTrue(all(w[5] == 2 for f in self.fakes for w in f.writes if w[1] == 0x81))
        self.assertFalse(os.path.exists(self.journal))

    def test_showing_colors_sets_the_chosen_mode_on_every_player(self):
        press.save(self.home, "Lights when pressed")
        device.apply(self.boards(), {"P1_BUTTON1": RED}, self.state)
        self.assertEqual(self.modes(), [3, 3])

    def test_the_colors_and_the_idle_hold_still_happen(self):
        press.save(self.home, "Goes dark when pressed")
        device.apply(self.boards(), {"P1_BUTTON1": RED}, self.state)
        self.assertEqual(self.fakes[0].colors[0], RED)
        self.assertEqual((self.fakes[0].idle_mode, self.fakes[0].idle_time), (2, 0))

    def test_giving_the_boards_colors_back_gives_its_own_mode_back(self):
        press.save(self.home, "Lights when pressed")
        device.apply(self.boards(), {"P1_BUTTON1": RED}, self.state)
        device.restore(self.boards(), self.state)
        self.assertEqual(self.modes(), [2, 2])
        self.assertFalse(os.path.exists(self.journal))

    def test_changing_the_mode_twice_still_remembers_the_boards_own(self):
        press.save(self.home, "Lights when pressed")
        device.apply(self.boards(), {"P1_BUTTON1": RED}, self.state)
        press.save(self.home, "Goes dark when pressed")
        device.apply(self.boards(), {"P1_BUTTON1": RED}, self.state)
        self.assertEqual(self.modes(), [8, 8])
        device.restore(self.boards(), self.state)
        self.assertEqual(self.modes(), [2, 2])

    def test_a_board_already_in_the_mode_is_not_written_again(self):
        press.save(self.home, "Lights when pressed")
        device.apply(self.boards(), {"P1_BUTTON1": RED}, self.state)
        writes = sum(1 for f in self.fakes for w in f.writes if w[1] == 0x81)
        device.apply(self.boards(), {"P1_BUTTON2": RED}, self.state)
        self.assertEqual(sum(1 for f in self.fakes for w in f.writes if w[1] == 0x81), writes)

    def test_a_board_in_a_mode_we_do_not_know_is_left_alone(self):
        self.fakes[0].display_mode = 5
        press.save(self.home, "Lights when pressed")
        device.apply(self.boards(), {"P1_BUTTON1": RED}, self.state)
        self.assertEqual(self.modes(), [5, 3])
        device.restore(self.boards(), self.state)
        self.assertEqual(self.modes(), [5, 2])

    def test_a_mode_someone_else_changed_meanwhile_is_left_alone(self):
        press.save(self.home, "Lights when pressed")
        device.apply(self.boards(), {"P1_BUTTON1": RED}, self.state)
        self.fakes[0].display_mode = 8
        device.restore(self.boards(), self.state)
        self.assertEqual(self.modes(), [8, 2])

    def test_the_other_settings_are_left_exactly_as_they_were(self):
        self.fakes[0].brightness, self.fakes[0].input_mode = 255, 2
        before = self.boards()[0].settings().raw[6:11]
        press.save(self.home, "Lights when pressed")
        device.apply(self.boards(), {"P1_BUTTON1": RED}, self.state)
        self.assertEqual(self.boards()[0].settings().raw[6:11], before)

    def test_if_the_board_will_not_take_the_mode_colors_still_show_and_it_is_reported(self):
        self.fakes[0].ignore_settings_writes = True
        press.save(self.home, "Lights when pressed")
        device.apply(self.boards(), {"P1_BUTTON1": RED}, self.state)
        self.assertEqual(self.fakes[0].colors[0], RED)
        self.assertIn("press", device.press_warning)

    def test_a_clean_run_leaves_no_warning(self):
        press.save(self.home, "Lights when pressed")
        device.apply(self.boards(), {"P1_BUTTON1": RED}, self.state)
        self.assertEqual(device.press_warning, "")

    def test_the_save_to_memory_command_is_never_sent(self):
        press.save(self.home, "Goes dark when pressed")
        device.apply(self.boards(), {"P1_BUTTON1": RED}, self.state)
        device.restore(self.boards(), self.state)
        self.assertFalse(any(w[1] == 0x80 for f in self.fakes for w in f.writes))


class CommandLine(PressCase):
    def run_cli(self, *argv):
        out = io.StringIO()
        code = cli.main(list(argv), open_boards=self.boards, state_path=self.state,
                        home=self.home, out=out, sleep=lambda s: None)
        return code, out.getvalue()

    def test_with_no_word_it_says_the_mode_and_what_each_board_reports(self):
        code, out = self.run_cli("press")
        self.assertEqual(code, 0)
        self.assertIn("When pressed: Always on", out)
        self.assertIn("Player 1: board display mode 2", out)
        self.assertIn("Player 2: board display mode 2", out)

    def test_a_word_chooses_the_mode_and_puts_it_on_the_board(self):
        code, out = self.run_cli("press", "lit")
        self.assertEqual((code, press.load(self.home)), (0, "Lights when pressed"))
        self.assertEqual(self.modes(), [3, 3])
        self.assertIn("When pressed: Lights when pressed", out)
        self.assertIn("Player 1: board display mode 3", out)

    def test_dark_and_always_are_the_other_words(self):
        self.run_cli("press", "dark")
        self.assertEqual(self.modes(), [8, 8])
        self.run_cli("press", "always")
        self.assertEqual(self.modes(), [2, 2])

    def test_a_word_it_does_not_know_changes_nothing(self):
        code, out = self.run_cli("press", "sparkle")
        self.assertEqual((code, press.load(self.home)), (1, None))
        self.assertIn("always, lit or dark", out)

    def test_a_refused_mode_is_mentioned_to_the_person_at_the_keyboard(self):
        self.fakes[0].ignore_settings_writes = True
        _, out = self.run_cli("press", "lit")
        self.assertIn("press mode could not be changed", out)


if __name__ == "__main__":
    unittest.main()
