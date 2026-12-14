import os
import tempfile
import unittest
import xml.etree.ElementTree as ET

from rpegblinky import artwork


class Marquee(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = os.path.join(d.name, "gamelist.xml")

    def write(self, body):
        with open(self.path, "w") as f:
            f.write('<?xml version="1.0"?>\n<gameList>\n%s\n</gameList>\n' % body)

    def games(self):
        return {g.findtext("path"): g for g in ET.parse(self.path).getroot().findall("game")}

    def test_no_game_list_yet_makes_one_with_the_editor_in_it(self):
        self.assertEqual(artwork.set_marquee(self.path), "added")
        game = self.games()[artwork.GAME]
        self.assertEqual((game.findtext("name"), game.findtext("marquee")), ("RPEG Blinky", artwork.MARQUEE))

    def test_other_games_are_kept_and_the_editor_is_added(self):
        self.write("<game><path>./snake/snake.pygame</path><name>Snake</name></game>")
        self.assertEqual(artwork.set_marquee(self.path), "added")
        self.assertEqual(sorted(self.games()), sorted(["./snake/snake.pygame", artwork.GAME]))
        self.assertEqual(self.games()["./snake/snake.pygame"].findtext("name"), "Snake")

    def test_an_entry_without_a_marquee_gets_one_and_keeps_the_rest(self):
        self.write("<game><path>%s</path><name>Blinky</name><playcount>4</playcount></game>" % artwork.GAME)
        self.assertEqual(artwork.set_marquee(self.path), "updated")
        game = self.games()[artwork.GAME]
        self.assertEqual((game.findtext("name"), game.findtext("playcount"), game.findtext("marquee")),
                         ("Blinky", "4", artwork.MARQUEE))

    def test_a_marquee_the_owner_chose_is_left_alone(self):
        self.write("<game><path>%s</path><marquee>./images/mine.png</marquee></game>" % artwork.GAME)
        before = open(self.path).read()
        self.assertEqual(artwork.set_marquee(self.path), "kept")
        self.assertEqual(open(self.path).read(), before)

    def test_running_it_twice_changes_nothing_the_second_time(self):
        artwork.set_marquee(self.path)
        before = open(self.path).read()
        self.assertEqual(artwork.set_marquee(self.path), "kept")
        self.assertEqual(open(self.path).read(), before)

    def test_a_game_list_it_cannot_read_is_not_touched(self):
        with open(self.path, "w") as f:
            f.write("<gameList><game>")
        self.assertTrue(artwork.set_marquee(self.path).startswith("left alone"))
        self.assertEqual(open(self.path).read(), "<gameList><game>")

    def test_the_first_change_keeps_a_copy_of_the_old_list(self):
        self.write("<game><path>./snake/snake.pygame</path></game>")
        before = open(self.path).read()
        artwork.set_marquee(self.path)
        self.assertEqual(open(self.path + ".before-rpegblinky").read(), before)


if __name__ == "__main__":
    unittest.main()
