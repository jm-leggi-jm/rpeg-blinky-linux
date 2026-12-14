"""Brightness saved with a palette: one level for the whole palette and one per button."""
import unittest

from rpegblinky import levels

RED, WHITE = (255, 0, 0), (255, 255, 255)


class Read(unittest.TestCase):
    def test_a_palette_with_no_brightness_is_at_full(self):
        self.assertEqual(levels.read({"P1_BUTTON1": "Red"}), (100, {}))

    def test_the_palette_level_and_each_buttons_level_are_read(self):
        pairs = {"P1_BUTTON1": "Red", "BRIGHTNESS": "50", "P1_BUTTON1_BRIGHTNESS": "25"}
        self.assertEqual(levels.read(pairs), (50, {"P1_BUTTON1": 25}))

    def test_levels_that_cannot_be_read_count_as_full(self):
        pairs = {"BRIGHTNESS": "bright", "P1_BUTTON1_BRIGHTNESS": "0", "P1_BUTTON2_BRIGHTNESS": "400"}
        self.assertEqual(levels.read(pairs), (100, {}))

    def test_names_are_read_in_any_capitals(self):
        self.assertEqual(levels.read({"brightness": "75", "p2_start_brightness": "10"}), (75, {"P2_START": 10}))


class Write(unittest.TestCase):
    def test_full_brightness_writes_nothing(self):
        self.assertEqual(levels.write(100, {"P1_BUTTON1": 100}), {})

    def test_what_is_written_reads_back_the_same(self):
        pairs = levels.write(50, {"P1_BUTTON1": 25, "P1_START": 100})
        self.assertEqual(pairs, {"BRIGHTNESS": "50", "P1_BUTTON1_BRIGHTNESS": "25"})
        self.assertEqual(levels.read(pairs), (50, {"P1_BUTTON1": 25}))


class Lit(unittest.TestCase):
    def test_the_palette_level_dims_every_color(self):
        lit = levels.lit({"P1_BUTTON1": "Red", "P1_BUTTON2": "White", "BRIGHTNESS": "50"})
        self.assertEqual(lit, {"P1_BUTTON1": (128, 0, 0), "P1_BUTTON2": (128, 128, 128)})

    def test_a_buttons_level_dims_only_that_button(self):
        lit = levels.lit({"P1_BUTTON1": "Red", "P1_BUTTON2": "Red", "P1_BUTTON1_BRIGHTNESS": "50"})
        self.assertEqual(lit, {"P1_BUTTON1": (128, 0, 0), "P1_BUTTON2": RED})

    def test_the_two_levels_multiply(self):
        lit = levels.lit({"P1_BUTTON1": "#C80000", "BRIGHTNESS": "50", "P1_BUTTON1_BRIGHTNESS": "50"})
        self.assertEqual(lit, {"P1_BUTTON1": (50, 0, 0)})

    def test_a_lit_button_never_goes_fully_dark(self):
        lit = levels.lit({"P1_BUTTON1": "#020000", "BRIGHTNESS": "10", "P1_BUTTON1_BRIGHTNESS": "10"})
        self.assertEqual(lit, {"P1_BUTTON1": (1, 0, 0)})

    def test_a_button_that_is_off_stays_off(self):
        self.assertEqual(levels.lit({"P1_BUTTON1": "Black", "BRIGHTNESS": "50"}), {"P1_BUTTON1": (0, 0, 0)})

    def test_the_brightness_keys_are_not_colors(self):
        self.assertEqual(levels.lit({"BRIGHTNESS": "50", "P1_BUTTON1_BRIGHTNESS": "50"}), {})


class Step(unittest.TestCase):
    def test_dimmer_goes_down_one_step_and_stops_at_the_lowest(self):
        self.assertEqual([levels.step(n, -1) for n in (100, 75, 50, 25, 10)], [75, 50, 25, 10, 10])

    def test_brighter_goes_up_one_step_and_stops_at_full(self):
        self.assertEqual([levels.step(n, 1) for n in (10, 25, 50, 75, 100)], [25, 50, 75, 100, 100])

    def test_a_level_between_steps_moves_to_the_nearest_step_that_way(self):
        self.assertEqual((levels.step(60, -1), levels.step(60, 1)), (50, 75))


if __name__ == "__main__":
    unittest.main()
