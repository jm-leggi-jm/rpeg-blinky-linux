"""Holding the board 'active' while our colors are showing, the way RPEGBlinky's
RpegIdleModeRuntime does: idle mode 2, idle time 0, originals journalled and put back."""
import io
import json
import os
import tempfile
import unittest

from rpegblinky import cli, device, protocol as p
from rpegblinky.fakeboard import FakeBoard

WHITE, RED = (255, 255, 255), (255, 0, 0)


class Frames(unittest.TestCase):
    def test_settings_write_copies_the_settings_and_changes_only_the_idle_bytes(self):
        current = bytearray(65)
        current[1], current[2], current[4] = 0x01, 4, 1
        current[5:13] = bytes([3, 10, 7, 0x20, 9, 8, 5, 30])
        current[20] = 99
        frame = p.settings_write(bytes(current), idle_mode=2, idle_time=0)
        self.assertEqual(len(frame), 65)
        self.assertEqual((frame[0], frame[1], frame[2], frame[3], frame[4]), (0, 0x81, 4, 0, 1))
        self.assertEqual(bytes(frame[5:13]), bytes([3, 10, 7, 0x20, 9, 8, 2, 0]))
        self.assertEqual(bytes(frame[13:]), bytes(52))

    def test_there_is_still_no_way_to_build_the_save_to_memory_command(self):
        self.assertFalse([n for n in dir(p) if "save" in n.lower() or "commit" in n.lower()])


class HoldCase(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.state = os.path.join(d.name, "active-colors.json")
        self.journal = os.path.join(d.name, "idle-hold.json")
        self.fakes = [FakeBoard(player=1, buttons=(5, 6), color=WHITE),
                      FakeBoard(player=2, buttons=(5,), color=WHITE)]
        for fake in self.fakes:
            fake.idle_mode, fake.idle_time = 5, 30

    def boards(self):
        return [device.Board(f, "fake%d" % f.player) for f in self.fakes]

    def idle(self):
        return [(f.idle_mode, f.idle_time) for f in self.fakes]


class Hold(HoldCase):
    def test_showing_colors_holds_every_player_active(self):
        device.apply(self.boards(), {"P1_BUTTON1": RED}, self.state)
        self.assertEqual(self.idle(), [(2, 0), (2, 0)])

    def test_the_boards_own_idle_settings_are_written_down_first(self):
        device.apply(self.boards(), {"P1_BUTTON1": RED}, self.state)
        with open(self.journal) as f:
            self.assertEqual(sorted((e["player"], e["idle_mode"], e["idle_time"]) for e in json.load(f)),
                             [(1, 5, 30), (2, 5, 30)])

    def test_the_other_settings_are_left_exactly_as_they_were(self):
        self.fakes[0].input_mode = 2
        before = self.boards()[0].settings().raw[5:11]
        device.apply(self.boards(), {"P1_BUTTON1": RED}, self.state)
        self.assertEqual(self.boards()[0].settings().raw[5:11], before)

    def test_restoring_the_colors_gives_the_idle_settings_back(self):
        device.apply(self.boards(), {"P1_BUTTON1": RED}, self.state)
        device.restore(self.boards(), self.state)
        self.assertEqual(self.idle(), [(5, 30), (5, 30)])
        self.assertFalse(os.path.exists(self.journal))

    def test_a_second_palette_does_not_forget_the_original_idle_settings(self):
        device.apply(self.boards(), {"P1_BUTTON1": RED}, self.state)
        device.apply(self.boards(), {"P1_BUTTON2": RED}, self.state)
        device.restore(self.boards(), self.state)
        self.assertEqual(self.idle(), [(5, 30), (5, 30)])

    def test_a_board_already_held_is_not_written_again(self):
        device.apply(self.boards(), {"P1_BUTTON1": RED}, self.state)
        writes = sum(1 for f in self.fakes for w in f.writes if w[1] == 0x81)
        device.apply(self.boards(), {"P1_BUTTON2": RED}, self.state)
        self.assertEqual(sum(1 for f in self.fakes for w in f.writes if w[1] == 0x81), writes)

    def test_idle_settings_someone_else_changed_meanwhile_are_left_alone(self):
        device.apply(self.boards(), {"P1_BUTTON1": RED}, self.state)
        self.fakes[0].idle_mode, self.fakes[0].idle_time = 7, 10
        device.restore(self.boards(), self.state)
        self.assertEqual(self.idle(), [(7, 10), (5, 30)])

    def test_the_idle_settings_come_back_even_if_no_color_was_changed(self):
        device.apply(self.boards(), {"P1_BUTTON1": WHITE}, self.state, others="keep")
        self.assertEqual(self.idle(), [(2, 0), (2, 0)])
        device.restore(self.boards(), self.state)
        self.assertEqual(self.idle(), [(5, 30), (5, 30)])

    def test_if_the_board_will_not_take_the_setting_colors_still_show_and_it_is_reported(self):
        self.fakes[0].ignore_settings_writes = True
        changed = device.apply(self.boards(), {"P1_BUTTON1": RED}, self.state)
        self.assertEqual((changed > 0, self.fakes[0].colors[0]), (True, RED))
        self.assertIn("idle", device.last_warning)

    def test_a_clean_run_leaves_no_warning(self):
        device.apply(self.boards(), {"P1_BUTTON1": RED}, self.state)
        self.assertEqual(device.last_warning, "")


class CommandLine(HoldCase):
    def run_cli(self, *argv):
        out = io.StringIO()
        code = cli.main(list(argv), open_boards=self.boards, state_path=self.state,
                        home=os.path.dirname(self.state), out=out, sleep=lambda s: None)
        return code, out.getvalue()

    def test_detect_shows_the_display_and_idle_settings(self):
        _, out = self.run_cli("detect")
        self.assertIn("display mode 1, idle mode 5, idle time 30", out)

    def test_fill_then_default_round_trips_the_idle_settings(self):
        self.run_cli("fill", "red")
        self.assertEqual(self.idle(), [(2, 0), (2, 0)])
        self.run_cli("default")
        self.assertEqual(self.idle(), [(5, 30), (5, 30)])

    def test_a_refused_setting_is_mentioned_to_the_person_at_the_keyboard(self):
        self.fakes[0].ignore_settings_writes = True
        _, out = self.run_cli("fill", "red")
        self.assertIn("idle", out)


if __name__ == "__main__":
    unittest.main()


class AbsentPlayer(HoldCase):
    """Colors were saved for a player whose board is not there any more."""

    def setUp(self):
        super().setUp()
        device.apply(self.boards(), {"P1_BUTTON1": RED, "P2_BUTTON1": RED}, self.state)
        self.gone = self.fakes.pop()            # player 2 disappears

    def test_the_players_still_here_get_their_colors_back(self):
        device.restore(self.boards(), self.state)
        self.assertEqual(self.fakes[0].colors, [WHITE, WHITE])

    def test_the_players_still_here_get_their_idle_settings_back(self):
        device.restore(self.boards(), self.state)
        self.assertEqual(self.idle(), [(5, 30)])

    def test_the_absent_players_colors_stay_saved_for_when_it_returns(self):
        device.restore(self.boards(), self.state)
        self.fakes.append(self.gone)
        device.restore(self.boards(), self.state)
        self.assertEqual(self.gone.colors, [WHITE])
        self.assertEqual(self.idle(), [(5, 30), (5, 30)])
        self.assertFalse(os.path.exists(self.state))
        self.assertFalse(os.path.exists(self.journal))

    def test_the_screensaver_animation_still_starts(self):
        device.restore(self.boards(), self.state)
        device.animate(self.boards(), self.state, (5, 15))
        self.assertEqual(self.idle(), [(5, 15)])
        self.assertEqual(device.last_warning, "")
