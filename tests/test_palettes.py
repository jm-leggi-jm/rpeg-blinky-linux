import gzip
import os
import tempfile
import unittest

from rpegblinky import palettes, protocol as p

INI = (b"; comment\r\n[sf2]\r\nP1_BUTTON1=Red\r\nP1_BUTTON2 = #0000ff\r\n# note\r\n"
       b"\r\n[Sega Naomi:GDL-0008]\r\nROM=cvs2\r\n[fallback:mame]\r\nMAME_WHITE=1\r\n")


class Files(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = os.path.join(d.name, "Colors.ini")
        with open(self.path, "wb") as f:
            f.write(INI)
        self.gz = os.path.join(d.name, "MameControls.csv.gz")
        with gzip.open(self.gz, "wt") as f:
            f.write("# MAME\nmk,4,2,63,63,0,0\nsf2,2,2,63,63,0,0\n")

    def text(self):
        with open(self.path, "rb") as f:
            return f.read()


class Reading(Files):
    def test_section_pairs_are_read_with_spaces_trimmed(self):
        self.assertEqual(palettes.read_sections(self.path)["sf2"],
                         {"P1_BUTTON1": "Red", "P1_BUTTON2": "#0000ff"})

    def test_section_names_are_looked_up_lower_case(self):
        self.assertEqual(palettes.read_sections(self.path)["sega naomi:gdl-0008"], {"ROM": "cvs2"})

    def test_missing_file_has_no_sections(self):
        self.assertEqual(palettes.read_sections(self.path + ".nope"), {})

    def test_to_colors_keeps_only_player_controls(self):
        self.assertEqual(palettes.to_colors({"P1_BUTTON1": "Red", "MAME_WHITE": "1", "ROM": "x"}),
                         {"P1_BUTTON1": (255, 0, 0)})

    def test_to_colors_skips_a_color_it_cannot_read(self):
        self.assertEqual(palettes.to_colors({"P1_BUTTON1": "Reddish", "P1_START": "Blue"}),
                         {"P1_START": (0, 0, 255)})


class Writing(Files):
    def test_replacing_a_section_leaves_the_others_byte_for_byte(self):
        palettes.write_section(self.path, "SF2", {"P1_BUTTON1": "Blue"})
        self.assertEqual(self.text(), INI.replace(
            b"P1_BUTTON1=Red\r\nP1_BUTTON2 = #0000ff\r\n# note\r\n\r\n", b"P1_BUTTON1=Blue\r\n\r\n"))

    def test_new_section_is_appended(self):
        palettes.write_section(self.path, "fallback:snes", {"P1_BUTTON1": "Lime"})
        self.assertEqual(palettes.read_sections(self.path)["fallback:snes"], {"P1_BUTTON1": "Lime"})
        self.assertTrue(self.text().startswith(INI))

    def test_none_removes_the_section(self):
        palettes.write_section(self.path, "sf2", None)
        self.assertNotIn("sf2", palettes.read_sections(self.path))
        self.assertIn("fallback:mame", palettes.read_sections(self.path))

    def test_writing_to_a_missing_file_creates_it(self):
        os.remove(self.path)
        palettes.write_section(self.path, "pacman", {"P1_JOYSTICK": "Yellow"})
        self.assertEqual(palettes.read_sections(self.path), {"pacman": {"P1_JOYSTICK": "Yellow"}})


class MameControls(Files):
    def test_row_is_found_by_rom_name(self):
        self.assertEqual(palettes.mame_controls(self.gz, "MK"), ["mk", "4", "2", "63", "63", "0", "0"])

    def test_unknown_rom_is_none(self):
        self.assertIsNone(palettes.mame_controls(self.gz, "m"))

    def test_missing_file_is_none(self):
        self.assertIsNone(palettes.mame_controls(self.gz + ".nope", "mk"))


class ColorNames(unittest.TestCase):
    def test_every_color_name_in_the_stock_palette_is_known(self):
        for name in "White Red Blue Yellow Lime Cyan Orange Violet Purple Brown Magenta Green".split():
            p.parse_color(name)

    def test_violet_and_brown_match_dotnet_values(self):
        self.assertEqual((p.parse_color("Violet"), p.parse_color("brown")),
                         ((238, 130, 238), (165, 42, 42)))

    def test_dark_green_is_available_under_its_own_name(self):
        self.assertEqual(p.parse_color("DarkGreen"), (0, 100, 0))


if __name__ == "__main__":
    unittest.main()
