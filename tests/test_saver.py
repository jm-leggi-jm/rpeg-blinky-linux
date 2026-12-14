import os
import tempfile
import unittest

from rpegblinky import saver


class Saver(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = d.name

    def test_rainbow_after_the_shortest_wait_until_something_is_chosen(self):
        self.assertEqual(saver.load(self.home), {"effect": "Rainbow", "wait": 15})
        self.assertEqual(saver.idle(self.home), (5, 15))

    def test_a_saved_choice_is_read_back(self):
        saver.save(self.home, "Breathing", 45)
        self.assertEqual(saver.load(self.home), {"effect": "Breathing", "wait": 45})
        self.assertEqual(saver.idle(self.home), (4, 45))

    def test_the_boards_codes_for_each_effect(self):
        codes = {}
        for effect in saver.EFFECTS:
            saver.save(self.home, effect, 30)
            codes[effect] = saver.idle(self.home)[0]
        self.assertEqual(codes, {"Rainbow": 5, "Breathing": 4, "Pastel": 7, "Off": 1})

    def test_a_choice_the_board_does_not_have_is_refused(self):
        with self.assertRaises(ValueError):
            saver.save(self.home, "Disco", 15)
        with self.assertRaises(ValueError):
            saver.save(self.home, "Rainbow", 20)

    def test_a_damaged_file_falls_back_to_rainbow(self):
        with open(os.path.join(self.home, saver.FILE), "w") as f:
            f.write('{"effect": "Disco", "wait": "soon"}')
        self.assertEqual(saver.load(self.home), {"effect": "Rainbow", "wait": 15})

    def test_it_is_described_in_plain_words(self):
        self.assertEqual(saver.describe(self.home), "Rainbow after 15 seconds")
        saver.save(self.home, "Off", 15)
        self.assertEqual(saver.describe(self.home), "Off")

    def test_stepping_goes_round_the_choices(self):
        self.assertEqual(saver.next_effect("Rainbow"), "Breathing")
        self.assertEqual(saver.next_effect("Off"), "Rainbow")
        self.assertEqual(saver.next_wait(15), 30)
        self.assertEqual(saver.next_wait(60), 15)


if __name__ == "__main__":
    unittest.main()
