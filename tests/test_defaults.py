"""Built-in system colors and the CastleCade default, used when nothing more specific is saved."""
import gzip
import json
import os
import tempfile
import unittest

from rpegblinky import defaults, editor, layout, resolve

PURPLE, WHITE, BLACK = defaults.SNES_PURPLE, defaults.WHITE, defaults.OFF
# This cabinet's panel: top row West, North, L1 = lights 1-3; bottom row South, East, R1 = 4-6.
PANEL = {"y": "BUTTON1", "x": "BUTTON2", "pageup": "BUTTON3", "b": "BUTTON4", "a": "BUTTON5", "pagedown": "BUTTON6"}


class Case(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = d.name
        self.ini("")
        with gzip.open(os.path.join(self.home, "MameControls.csv.gz"), "wt") as f:
            f.write("raiden,2,2,3,3,0,0\n")

    def ini(self, text):
        with open(os.path.join(self.home, "Colors.ini"), "w") as f:
            f.write(text)

    def panel(self, pad):
        layout.save_panel(self.home, pad)

    def menu(self, enabled, colors):
        with open(os.path.join(self.home, "MenuPalette.json"), "w") as f:
            json.dump({"SchemaVersion": 1, "Enabled": enabled, "Colors": colors}, f)

    def explain(self, system, rom):
        return resolve.Library(self.home).explain(system, rom)


class SystemColors(Case):
    def test_snes_games_get_purple_face_buttons_and_white_shoulders(self):
        pairs, source, kind = self.explain("snes", "/userdata/roms/snes/zelda.sfc")
        for n in (1, 2):
            self.assertEqual([pairs["P%d_BUTTON%d" % (n, b)] for b in range(1, 7)],
                             [PURPLE, PURPLE, WHITE, PURPLE, PURPLE, WHITE])
            self.assertEqual((pairs["P%d_START" % n], pairs["P%d_COIN" % n]), (WHITE, WHITE))
        self.assertEqual(kind, "system")
        self.assertIn("snes", source)

    def test_colors_follow_the_panel_the_owner_described(self):
        moved = dict(PANEL, b="BUTTON1", y="BUTTON4")        # swap West and South
        self.panel(moved)
        self.ini("")
        pairs, _, _ = self.explain("psx", "crash.chd")
        self.assertEqual(pairs["P1_BUTTON1"], defaults.PS_BLUE)      # Cross is South
        self.assertEqual(pairs["P1_BUTTON4"], defaults.PS_PINK)      # Square is West

    def test_without_a_panel_the_standard_cabinet_order_is_assumed(self):
        pairs, _, _ = self.explain("psx", "crash.chd")
        self.assertEqual([pairs["P1_BUTTON%d" % b] for b in range(1, 7)],
                         [defaults.PS_PINK, defaults.PS_GREEN, WHITE, defaults.PS_BLUE, defaults.PS_RED, WHITE])

    def test_buttons_a_system_does_not_have_stay_dark(self):
        pairs, _, _ = self.explain("nes", "mario.nes")
        self.assertEqual([pairs["P1_BUTTON%d" % b] for b in range(1, 7)],
                         [BLACK, BLACK, BLACK, defaults.NES_RED, defaults.NES_RED, BLACK])

    def test_a_saved_platform_default_beats_the_built_in_colors(self):
        self.ini("[fallback:Super Nintendo Entertainment System]\nP1_BUTTON1=#112233\n")
        pairs, _, kind = self.explain("snes", "zelda.sfc")
        self.assertEqual((pairs, kind), ({"P1_BUTTON1": "#112233"}, "fallback"))

    def test_a_games_own_colors_beat_the_built_in_colors(self):
        self.ini("[snes:zelda.sfc]\nP1_BUTTON1=#445566\n")
        pairs, _, kind = self.explain("snes", "zelda.sfc")
        self.assertEqual((pairs["P1_BUTTON1"], kind), ("#445566", "game"))
        self.assertNotIn("P1_BUTTON2", pairs)

    def test_system_default_reports_built_in_colors_for_the_menu_highlight(self):
        pairs, builtin = resolve.system_default(self.home, "snes")
        self.assertTrue(builtin)
        self.assertEqual(pairs["P1_BUTTON1"], PURPLE)

    def test_neo_geo_games_without_colors_get_the_neo_geo_red_yellow_green_blue(self):
        self.ini("")
        pairs, _, kind = self.explain("neogeo", "/userdata/roms/neogeo/unknown.zip")
        self.assertEqual(kind, "system")
        self.assertEqual(pairs["P1_BUTTON4"], defaults.system(self.home, "neogeocd")["P1_BUTTON4"])
        self.assertTrue(resolve.system_default(self.home, "neogeo")[1])

    def test_mame_games_still_have_no_built_in_colors(self):
        self.assertEqual(resolve.system_default(self.home, "mame"), ({}, False))

    def test_every_built_in_system_has_valid_controls_and_colors(self):
        for system in defaults.SYSTEMS:
            pairs = defaults.system(self.home, system)
            self.assertEqual(len(pairs), 16, system)
            for value in pairs.values():
                self.assertRegex(value, r"^#[0-9A-F]{6}$")


class CastleCadeDefault(Case):
    def test_a_system_without_built_in_colors_uses_the_castlecade_default(self):
        pairs, source, kind = self.explain("ports", "doom.sh")
        self.assertEqual(pairs, defaults.CASTLECADE)
        self.assertEqual(kind, "default")
        self.assertIn("CastleCade", source)

    def test_the_castlecade_default_is_the_saved_menu_colors_when_there_are_some(self):
        self.menu(True, {"P1_BUTTON1": "#00FF00"})
        pairs, _, kind = self.explain("ports", "doom.sh")
        self.assertEqual((pairs, kind), ({"P1_BUTTON1": "#00FF00"}, "default"))

    def test_switched_off_menu_colors_leave_the_boards_own_colors(self):
        self.menu(False, {"P1_BUTTON1": "#00FF00"})
        pairs, _, kind = self.explain("ports", "doom.sh")
        self.assertEqual((pairs, kind), ({}, "none"))

    def test_arcade_games_keep_their_own_lighting(self):
        self.ini("[sf2]\nP1_BUTTON1=Red\n")
        self.assertEqual(self.explain("mame", "sf2.zip")[2], "game")
        self.assertEqual(self.explain("fbneo", "raiden.zip")[2], "auto")

    def test_an_arcade_game_nothing_is_known_about_uses_the_castlecade_default(self):
        pairs, _, kind = self.explain("mame", "mystery.zip")
        self.assertEqual((pairs, kind), (defaults.CASTLECADE, "default"))

    def test_default_colors_are_not_moved_by_the_arcade_button_layout(self):
        self.panel(PANEL)
        self.menu(True, {"P1_BUTTON1": "#00FF00", "P1_BUTTON4": "#FF0000"})
        pairs, _ = layout.find(self.home, "mame", "sf2.zip")      # a Street Fighter layout game
        self.assertEqual(pairs, {"P1_BUTTON1": "#00FF00", "P1_BUTTON4": "#FF0000"})


class EditorDefaults(Case):
    def setUp(self):
        super().setUp()
        self.ed = editor.Editor(self.home, os.path.join(self.home, "roms"), lambda: [])

    def test_platform_default_shows_the_built_in_colors_until_one_is_saved(self):
        shown = self.ed.fallback("snes")
        self.assertTrue(shown["editable"])
        self.assertTrue(shown["builtin"])
        self.assertEqual(shown["colors"]["P1_BUTTON1"], PURPLE)
        self.ed.save_fallback("snes", {"P1_BUTTON1": "#112233"})
        self.assertEqual(self.ed.fallback("snes"), {"colors": {"P1_BUTTON1": "#112233"},
                                                    "editable": True, "builtin": False})
        self.ed.save_fallback("snes", {})
        self.assertTrue(self.ed.fallback("snes")["builtin"])

    def test_any_system_can_have_a_platform_default_saved(self):
        self.ed.save_fallback("ports", {"P1_BUTTON1": "#112233"})
        self.assertEqual(self.explain("ports", "doom.sh")[0], {"P1_BUTTON1": "#112233"})

    def test_menu_shows_the_castlecade_default_until_one_is_saved(self):
        self.assertEqual(self.ed.menu(), {"enabled": True, "colors": defaults.CASTLECADE, "builtin": True})

    def test_restoring_the_menu_goes_back_to_the_castlecade_default(self):
        self.ed.save_menu(True, {"P1_BUTTON1": "#00FF00"})
        self.ed.reset_menu()
        self.assertEqual(self.ed.menu()["colors"], defaults.CASTLECADE)


if __name__ == "__main__":
    unittest.main()
