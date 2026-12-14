import io
import os
import tempfile
import threading
import time
import unittest

from rpegblinky import cli, device, wave
from rpegblinky.fakeboard import FakeBoard

RED, BLUE, GREEN = (255, 0, 0), (0, 0, 255), (0, 255, 0)


class Colors(unittest.TestCase):
    def test_rainbow_is_always_a_full_strength_color(self):
        for frame in range(24):
            for position in (0.0, 0.3, 1.0):
                rgb = wave.rainbow(position, frame / 23)
                self.assertEqual(max(rgb), 255)
                self.assertEqual(min(rgb), 0)

    def test_rainbow_differs_across_the_panel_and_moves_with_time(self):
        self.assertNotEqual(wave.rainbow(0.0, 0.5), wave.rainbow(1.0, 0.5))
        self.assertNotEqual(wave.rainbow(0.5, 0.0), wave.rainbow(0.5, 0.5))

    def test_rainbow_starts_red_at_the_first_button(self):
        self.assertEqual(wave.rainbow(0.0, 0.0), (255, 0, 0))

    def test_coin_and_start_come_before_the_first_button(self):
        self.assertEqual(wave.order(10), [6, 7, 0, 1, 2, 3, 4, 5, 8, 9])

    def test_a_board_without_coin_and_start_lights_keeps_its_order(self):
        self.assertEqual(wave.order(3), [0, 1, 2])

    def test_dim_darkens_the_button_the_wave_is_on(self):
        self.assertEqual(wave.dim(RED, 0.5, 0.5), (0, 0, 0))

    def test_dim_leaves_buttons_far_from_the_wave_alone(self):
        self.assertEqual(wave.dim(RED, 1.0, 0.2), RED)
        self.assertEqual(wave.dim(RED, 0.0, 0.8), RED)

    def test_dim_fades_the_neighbors(self):
        near = wave.dim((200, 100, 0), 0.5, 0.45)
        self.assertTrue(0 < near[0] < 200 and 0 < near[1] < 100 and near[2] == 0)

    def test_dim_has_passed_every_button_by_the_end(self):
        for position in (0.0, 0.5, 1.0):
            self.assertEqual(wave.dim(RED, position, 0.0), RED)
            self.assertEqual(wave.dim(RED, position, 1.0), RED)


class Play(unittest.TestCase):
    def setUp(self):
        self.fakes = [FakeBoard(player=1, buttons=(5, 6, 18), color=RED),
                      FakeBoard(player=2, buttons=(5, 6), color=BLUE)]
        self.fakes[0].colors[1] = GREEN
        self.fakes[0].pressed[1] = (1, 2, 3)
        self.boards = [device.Board(f, "fake%d" % f.player) for f in self.fakes]
        self.before = [(list(f.colors), list(f.pressed)) for f in self.fakes]
        self.now = 0.0
        self.seen = []

    def clock(self):
        self.now += 0.001
        return self.now

    def sleep(self, seconds):
        self.now += seconds
        self.seen.append([list(f.colors) for f in self.fakes])

    def play(self, kind="rainbow", **more):
        return wave.play(self.boards, kind, sleep=self.sleep, clock=self.clock, **more)

    def state(self):
        return [(list(f.colors), list(f.pressed)) for f in self.fakes]

    def test_the_original_colors_are_back_afterwards(self):
        self.play()
        self.assertEqual(self.state(), self.before)

    def test_rainbow_changes_the_colors_while_it_runs(self):
        self.play()
        self.assertNotEqual(self.seen[3][0], self.before[0][0])
        self.assertNotEqual(self.seen[3][0][0], self.seen[3][1][1])

    def test_dim_only_ever_shows_darker_versions_of_the_same_colors(self):
        self.play("dim")
        dark = 0
        for frame in self.seen:
            for shown, (colors, _) in zip(frame, self.before):
                for now, was in zip(shown, colors):
                    self.assertTrue(all(a <= b for a, b in zip(now, was)))
                    dark += now != was
        self.assertGreater(dark, 0)

    def test_every_frame_writes_every_led(self):
        report = self.play(frames=10)
        self.assertEqual(report["frames"], 10)
        self.assertEqual(report["leds"], 5)
        self.assertGreaterEqual(self.fakes[0].led_writes, 30)

    def test_the_wave_runs_across_player_one_then_player_two(self):
        self.play("dim", frames=24)
        first_dark = {}
        for number, frame in enumerate(self.seen):
            for player, shown in enumerate(frame):
                for slot, rgb in enumerate(shown):
                    if rgb == (0, 0, 0):
                        first_dark.setdefault((player, slot), number)
        order = sorted(first_dark, key=first_dark.get)
        self.assertEqual(order, sorted(order))
        self.assertEqual(len(order), 5)

    def test_it_reports_how_long_the_writes_took(self):
        report = self.play(frames=4)
        self.assertGreater(report["write_ms"], 0)
        self.assertGreater(report["seconds"], 0)

    def test_frames_are_spaced_out_to_fill_the_time_asked_for(self):
        self.play(frames=10, seconds=2.0)
        self.assertAlmostEqual(self.now, 2.0, delta=0.3)

    def test_colors_come_back_when_it_is_interrupted(self):
        def stop(seconds):
            raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            wave.play(self.boards, "rainbow", sleep=stop, clock=self.clock)
        self.assertEqual(self.state(), self.before)

    def test_checked_frames_are_read_back_from_the_board(self):
        self.fakes[0].drop_led_write = 2
        with self.assertRaises(device.DeviceError):
            self.play(check=True)

    def test_unchecked_frames_survive_a_lost_write(self):
        self.fakes[0].drop_led_write = 2
        self.play()
        self.assertEqual(self.state(), self.before)

    def test_loops_repeat_the_animation(self):
        report = self.play("dim", frames=5, seconds=1.0, loops=3)
        self.assertEqual(report["frames"], 15)
        self.assertAlmostEqual(self.now, 3.0, delta=0.4)
        first = [frame[0][0] for frame in self.seen]
        dark = [i for i, rgb in enumerate(first) if rgb != RED]
        self.assertTrue(any(i < 5 for i in dark) and any(i >= 10 for i in dark))
        self.assertEqual(self.state(), self.before)

    def test_the_rainbow_keeps_rolling_from_one_loop_into_the_next(self):
        self.assertNotEqual(wave.rainbow(0.0, 1.0), wave.rainbow(0.0, 0.0))
        self.assertEqual(wave.rainbow(0.0, 2.0), wave.rainbow(0.0, 0.0))

    def test_without_a_frame_count_it_sends_frames_until_the_time_is_up(self):
        report = self.play(seconds=0.5)
        self.assertGreater(report["frames"], 5)
        self.assertAlmostEqual(self.now, 0.5, delta=0.1)
        self.assertEqual(self.state(), self.before)

    def test_without_a_frame_count_the_last_frames_are_near_the_end_of_the_animation(self):
        self.play("dim", seconds=0.5)
        self.assertTrue(any(frame[1][-1] != BLUE for frame in self.seen))

    def busy(self):
        """Make every fake board slow to write, and count how many are being written at once."""
        lock, self.most, self.writing = threading.Lock(), 0, 0
        for fake in self.fakes:
            def write(frame, inner=fake.write):
                with lock:
                    self.writing += 1
                    self.most = max(self.most, self.writing)
                time.sleep(0.005)
                with lock:
                    self.writing -= 1
                return inner(frame)
            fake.write = write

    def test_both_players_are_written_at_the_same_time(self):
        self.busy()
        self.play(frames=3)
        self.assertEqual(self.most, 2)
        self.assertEqual(self.state(), self.before)

    def test_players_can_be_written_one_after_the_other(self):
        self.busy()
        self.play(frames=3, together=False)
        self.assertEqual(self.most, 1)

    def test_a_failed_write_to_either_player_is_reported(self):
        self.fakes[1].drop_led_write = 1
        with self.assertRaises(device.DeviceError):
            self.play(frames=3, check=True)
        self.assertEqual(self.state(), self.before)

    def test_the_wave_reaches_coin_and_start_before_button_one(self):
        fake = FakeBoard(player=1, buttons=tuple(range(1, 11)), color=RED)
        seen = []
        wave.play([device.Board(fake, "fake")], "dim", frames=40, seconds=1.0, clock=self.clock,
                  sleep=lambda s: seen.append(list(fake.colors)))
        first = {slot: next(i for i, frame in enumerate(seen) if frame[slot] != RED) for slot in (0, 6, 7)}
        self.assertLess(first[6], first[7])
        self.assertLess(first[7], first[0])

    def test_nothing_is_saved_to_the_board(self):
        self.play()
        for fake in self.fakes:
            self.assertFalse([w for w in fake.writes if w[1] in (0x80, 0x81)])

    def test_an_unknown_kind_is_refused_before_touching_the_board(self):
        with self.assertRaises(ValueError):
            self.play("sparkle")
        self.assertEqual(self.fakes[0].writes, [])


class Patterns(unittest.TestCase):
    """Two full panels showing the same colors, so the two players can be compared."""
    def setUp(self):
        self.fakes = [FakeBoard(player=n, buttons=tuple(range(1, 11)), color=RED) for n in (1, 2)]
        self.boards = [device.Board(f, "fake%d" % f.player) for f in self.fakes]
        self.now = 0.0
        self.seen = []

    def clock(self):
        self.now += 0.001
        return self.now

    def sleep(self, seconds):
        self.now += seconds
        self.seen.append([[f.colors[slot] for slot in wave.order(10)] for f in self.fakes])

    def play(self, pattern):
        wave.play(self.boards, "dim", frames=40, seconds=1.0, sleep=self.sleep, clock=self.clock, pattern=pattern)
        return self.seen

    def test_in_sync_both_players_show_the_same_thing_all_the_way(self):
        seen = self.play("sync")
        self.assertTrue(all(one == two for one, two in seen))
        self.assertTrue(any((0, 0, 0) in one for one, _ in seen))

    def test_crossing_runs_player_two_backwards_over_its_eight_buttons(self):
        seen = self.play("cross")
        self.assertTrue(all(one[:8] == two[:8][::-1] for one, two in seen))
        self.assertTrue(any(one != two for one, two in seen))

    def test_crossing_starts_player_two_at_button_six_as_player_one_starts_at_coin(self):
        first = next(frame for frame in self.play("cross") if any(rgb != RED for rgb in frame[1]))
        self.assertNotEqual(first[0][0], RED)       # player 1: Coin
        self.assertNotEqual(first[1][7], RED)       # player 2: button 6
        self.assertEqual(first[1][0], RED)

    def test_crossing_leaves_the_two_spare_lights_for_last_on_both_players(self):
        seen = self.play("cross")
        self.assertTrue(all(one[8:] == two[8:] for one, two in seen))

    def test_in_sync_every_button_goes_fully_dark_on_both_players(self):
        seen = self.play("sync")
        for player in (0, 1):
            for index in range(10):
                self.assertTrue(any(frame[player][index] == (0, 0, 0) for frame in seen), (player, index))

    def test_across_still_finishes_player_one_before_player_two(self):
        seen = self.play("across")
        self.assertFalse(any(one[0] != RED and two[0] != RED for one, two in seen))

    def test_the_colors_come_back_after_every_pattern(self):
        for pattern in wave.PATTERNS:
            self.play(pattern)
            self.assertEqual([f.colors for f in self.fakes], [[RED] * 10] * 2)

    def test_an_unknown_pattern_is_refused_before_touching_the_board(self):
        with self.assertRaises(ValueError):
            self.play("spiral")
        self.assertEqual(self.fakes[0].writes, [])

    def test_a_stretched_dark_spot_reaches_further(self):
        self.assertEqual(wave.dim(RED, 0.25, 0.5), RED)
        self.assertNotEqual(wave.dim(RED, 0.25, 0.5, 2.0), RED)
        self.assertEqual(wave.dim(RED, 0.0, 0.0, 2.0), RED)
        self.assertEqual(wave.dim(RED, 1.0, 1.0, 2.0), RED)


class Command(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = d.name
        self.fakes = [FakeBoard(player=1, buttons=(5, 6), color=RED)]

    def run_cli(self, *argv):
        out = io.StringIO()
        code = cli.main(list(argv), open_boards=lambda: [device.Board(f, "fake") for f in self.fakes],
                        state_path=os.path.join(self.home, "active-colors.json"), home=self.home,
                        out=out, sleep=lambda s: None)
        return code, out.getvalue()

    def test_animate_plays_the_rainbow_and_prints_the_timing(self):
        code, out = self.run_cli("animate")
        self.assertEqual(code, 0)
        self.assertIn("rainbow", out)
        self.assertIn("ms per frame", out)
        self.assertEqual(self.fakes[0].colors, [RED, RED])

    def test_animate_dim_plays_the_dimming_wave(self):
        code, out = self.run_cli("animate", "dim", "--frames", "6")
        self.assertEqual(code, 0)
        self.assertIn("6 frames", out)

    def test_animate_dim_can_play_another_pattern(self):
        code, out = self.run_cli("animate", "dim", "--frames", "6", "--pattern", "cross")
        self.assertEqual(code, 0)
        self.assertIn("6 frames", out)

    def test_animate_says_what_the_board_could_keep_up_with(self):
        _, out = self.run_cli("animate", "rainbow", "--check")
        self.assertIn("frames a second", out)
        self.assertIn("checked", out)


    def test_animate_can_repeat(self):
        code, out = self.run_cli("animate", "dim", "--frames", "4", "--loops", "3")
        self.assertEqual(code, 0)
        self.assertIn("12 frames", out)
        self.assertIn("3 times", out)

    def test_animate_without_frames_says_how_many_the_board_took(self):
        code, out = self.run_cli("animate", "rainbow", "--seconds", "0.2")
        self.assertEqual(code, 0)
        self.assertIn("frames a second", out)
        self.assertIn("as many frames as the board took", out)

    def test_animate_one_at_a_time_is_accepted(self):
        code, out = self.run_cli("animate", "--frames", "2", "--one-at-a-time")
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
