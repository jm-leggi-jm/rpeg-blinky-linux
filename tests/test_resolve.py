import gzip
import os
import tempfile
import unittest

from rpegblinky import resolve

INI = """
[sf2]
P1_BUTTON1=Red
P1_JOYSTICK=White
P2_BUTTON1=Blue

[cvs2]
P1_BUTTON1=Yellow

[Sega Naomi:gdl-0008]
ROM=cvs2

[Sega Naomi:cvs2]
P1_BUTTON1=Lime

[Sega Model 3:scud]
P1_BUTTON1=Orange

[fallback:Sega Model 3]
P1_START=Cyan

[fallback:Super Nintendo Entertainment System]
P1_BUTTON1=Purple

[fallback:megadrive]
P1_BUTTON1=Brown

[snes:super mario world (usa).sfc]
P1_BUTTON1=Red

[fallback:mame]
MAME_WHITE=1
"""


class Names(unittest.TestCase):
    def test_rom_name_drops_folder_and_zip_and_lowercases(self):
        self.assertEqual(resolve.rom_name("/userdata/roms/mame/SF2.zip"), "sf2")

    def test_rom_name_keeps_extensions_rpegblinky_keeps(self):
        self.assertEqual(resolve.rom_name("/roms/snes/Super Mario World (USA).sfc"),
                         "super mario world (usa).sfc")

    def test_mame_and_fbneo_are_the_mame_platform(self):
        self.assertEqual([resolve.arcade_platform(s) for s in ("mame", "fbneo", "MAME 0.2x")],
                         ["mame"] * 3)

    def test_batocera_arcade_systems_map_to_rpegblinky_platforms(self):
        self.assertEqual([resolve.arcade_platform(s) for s in ("naomi", "model3", "neogeo", "namco2x6")],
                         ["Sega Naomi", "Sega Model 3", "Neo Geo MVS", "Namco System 246/256"])

    def test_consoles_are_not_arcade(self):
        self.assertIsNone(resolve.arcade_platform("snes"))


class Find(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = d.name
        with open(os.path.join(self.home, "Colors.ini"), "w") as f:
            f.write(INI)
        with gzip.open(os.path.join(self.home, "MameControls.csv.gz"), "wt") as f:
            f.write("mk,4,2,7,3,0,0\nsf2,2,2,63,63,0,0\n")

    def find(self, system, rom):
        return resolve.find(self.home, system, rom)

    def test_mame_game_uses_its_rom_section(self):
        pairs, source = self.find("mame", "/roms/mame/sf2.zip")
        self.assertEqual(pairs["P1_BUTTON1"], "Red")
        self.assertIn("sf2", source)

    def test_players_the_game_does_not_have_get_dark_joysticks(self):
        pairs, _ = self.find("mame", "sf2.zip")
        self.assertEqual((pairs.get("P3_JOYSTICK"), pairs.get("P4_JOYSTICK"), pairs["P1_JOYSTICK"]),
                         ("Black", "Black", "White"))

    def test_mame_game_without_a_section_gets_white_for_the_controls_it_uses(self):
        pairs, source = self.find("mame", "mk.zip")
        self.assertEqual({k for k, v in pairs.items() if v == "White"},
                         {"P1_COIN", "P2_COIN", "P3_COIN", "P4_COIN", "P1_START", "P2_START",
                          "P1_BUTTON1", "P1_BUTTON2", "P1_BUTTON3", "P2_BUTTON1", "P2_BUTTON2"})
        self.assertIn("white", source.lower())

    def test_unknown_mame_game_gets_the_castlecade_default(self):
        pairs, source = self.find("mame", "nosuchgame.zip")
        self.assertEqual(pairs["P1_BUTTON1"], "#8000FF")
        self.assertIn("CastleCade", source)

    def test_platform_section_beats_shared_rom_section(self):
        pairs, _ = self.find("naomi", "cvs2.zip")
        self.assertEqual(pairs["P1_BUTTON1"], "Lime")

    def test_rom_redirect_points_at_the_shared_section(self):
        pairs, source = self.find("naomi", "GDL-0008.chd")
        self.assertEqual(pairs["P1_BUTTON1"], "Yellow")
        self.assertIn("->", source)

    def test_arcade_platform_uses_shared_section_when_it_has_no_override(self):
        pairs, _ = self.find("model3", "sf2.zip")
        self.assertEqual(pairs["P1_BUTTON1"], "Red")

    def test_arcade_platform_fallback_when_game_is_unknown(self):
        pairs, source = self.find("model3", "daytona2.zip")
        self.assertEqual(pairs, {"P1_START": "Cyan"})
        self.assertIn("fallback", source)

    def test_non_mame_arcade_dark_joysticks_follow_players_in_the_palette(self):
        pairs, _ = self.find("model3", "scud.zip")
        self.assertEqual([pairs.get("P%d_JOYSTICK" % n) for n in (1, 2)], [None, "Black"])

    def test_console_uses_launchbox_named_platform_fallback(self):
        pairs, _ = self.find("snes", "/roms/snes/Zelda.sfc")
        self.assertEqual(pairs, {"P1_BUTTON1": "Purple"})

    def test_console_fallback_may_use_the_batocera_name(self):
        pairs, _ = self.find("megadrive", "sonic.md")
        self.assertEqual(pairs, {"P1_BUTTON1": "Brown"})

    def test_console_game_section_beats_the_platform_fallback(self):
        pairs, _ = self.find("snes", "/roms/snes/Super Mario World (USA).sfc")
        self.assertEqual(pairs["P1_BUTTON1"], "Red")

    def test_console_never_uses_a_shared_arcade_section(self):
        pairs, source = self.find("psx", "sf2.zip")
        self.assertNotEqual(pairs.get("P1_BUTTON1"), "Red")
        self.assertIn("Built-in", source)


if __name__ == "__main__":
    unittest.main()
