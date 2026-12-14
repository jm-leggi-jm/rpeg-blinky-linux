import gzip
import json
import os
import tempfile
import unittest

from rpegblinky import device, editor, events, palettes
from rpegblinky.fakeboard import FakeBoard

RED, WHITE, LIME = (255, 0, 0), (255, 255, 255), (0, 255, 0)
INI = "[sf2]\nP1_BUTTON1=Red\nP1_BUTTON2=Blue\n\n[fallback:Sega Model 3]\nP1_BUTTON1=Cyan\n"
GAMELIST = """<?xml version="1.0"?>
<gameList>
  <game><path>./sf2.zip</path><name>Street Fighter II</name></game>
  <game><path>./mk.zip</path><name>Mortal Kombat</name></game>
  <game><path>./nothing.zip</path></game>
</gameList>"""


class EditorCase(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = os.path.join(d.name, "home")
        self.roms = os.path.join(d.name, "roms")
        os.makedirs(self.home)
        for system, text in (("mame", GAMELIST), ("snes", "<gameList></gameList>"), ("model3", "not xml")):
            os.makedirs(os.path.join(self.roms, system))
            with open(os.path.join(self.roms, system, "gamelist.xml"), "w") as f:
                f.write(text)
        os.makedirs(os.path.join(self.roms, "empty"))
        with open(os.path.join(self.home, "Colors.ini"), "w") as f:
            f.write(INI)
        with gzip.open(os.path.join(self.home, "MameControls.csv.gz"), "wt") as f:
            f.write("mk,2,2,3,3,0,0\n")
        self.fake = FakeBoard(player=1, buttons=(5, 6), color=WHITE)
        self.boards = [self.fake]
        self.ed = editor.Editor(self.home, self.roms, self.open_boards)

    def open_boards(self):
        return [device.Board(f, "fake") for f in self.boards]

    def sections(self):
        return palettes.read_sections(os.path.join(self.home, "Colors.ini"))


class Library(EditorCase):
    def test_systems_are_the_rom_folders_with_a_gamelist(self):
        self.assertEqual([s["system"] for s in self.ed.systems()], ["mame", "model3", "snes"])

    def test_games_come_from_the_gamelist_with_names_and_full_paths(self):
        paths = {g["name"]: g["path"] for g in self.ed.games("mame")}
        self.assertEqual(paths["Street Fighter II"], os.path.join(self.roms, "mame", "sf2.zip"))

    def test_a_game_without_a_name_is_listed_by_its_file_name(self):
        self.assertIn("nothing.zip", [g["name"] for g in self.ed.games("mame")])

    def test_games_are_sorted_by_name(self):
        names = [g["name"] for g in self.ed.games("mame")]
        self.assertEqual(names, sorted(names, key=str.lower))

    def test_each_game_says_where_its_colors_come_from(self):
        kinds = {g["name"]: g["kind"] for g in self.ed.games("mame")}
        self.assertEqual(kinds, {"Street Fighter II": "game", "Mortal Kombat": "auto", "nothing.zip": "default"})

    def test_each_game_lists_its_distinct_colors_for_the_dots(self):
        sf2 = [g for g in self.ed.games("mame") if g["name"] == "Street Fighter II"][0]
        self.assertEqual(sf2["colors"], ["#FF0000", "#0000FF"])

    def test_an_unreadable_gamelist_is_an_empty_list(self):
        self.assertEqual(self.ed.games("model3"), [])

    def test_a_system_name_cannot_escape_the_roms_folder(self):
        with self.assertRaises(ValueError):
            self.ed.games("../home")


class Reading(EditorCase):
    def spy(self):
        calls = []
        real = palettes.read_sections

        def counted(path):
            calls.append(path)
            return real(path)
        palettes.read_sections = counted
        self.addCleanup(setattr, palettes, "read_sections", real)
        return calls

    def test_colors_ini_is_read_once_for_many_systems(self):
        calls = self.spy()
        for system in ("snes", "nes", "psx", "megadrive", "neogeo"):
            self.ed.fallback(system)
        self.ed.games("mame")
        self.assertEqual(len(calls), 1)

    def test_moving_through_games_reads_colors_ini_once(self):
        calls = self.spy()
        for rom in ("sf2.zip", "mk.zip", "nothing.zip"):
            self.ed.palette("mame", os.path.join(self.roms, "mame", rom))
        self.assertEqual(len(calls), 1)

    def test_a_saved_game_is_seen_straight_away(self):
        sf2 = os.path.join(self.roms, "mame", "sf2.zip")
        self.ed.palette("mame", sf2)
        self.ed.save_game("mame", sf2, {"P1_BUTTON1": "#00FF00"})
        self.assertEqual(self.ed.palette("mame", sf2)["colors"]["P1_BUTTON1"], "#00FF00")

    def test_a_saved_default_is_seen_straight_away(self):
        self.ed.fallback("snes")
        self.ed.save_fallback("snes", {"P1_BUTTON1": "#00FF00"})
        self.assertEqual(self.ed.fallback("snes")["colors"]["P1_BUTTON1"], "#00FF00")

    def test_colors_ini_changed_outside_the_editor_is_read_again(self):
        self.ed.fallback("snes")
        path = os.path.join(self.home, "Colors.ini")
        with open(path, "a") as f:
            f.write("\n[fallback:Super Nintendo Entertainment System]\nP1_BUTTON1=Lime\n")
        os.utime(path, ns=(os.stat(path).st_atime_ns, os.stat(path).st_mtime_ns + 10**9))
        self.assertEqual(self.ed.fallback("snes")["colors"]["P1_BUTTON1"], "#00FF00")


class Palettes(EditorCase):
    def test_palette_gives_hex_colors_and_the_source(self):
        p = self.ed.palette("mame", "sf2.zip")
        self.assertEqual(p["colors"]["P1_BUTTON1"], "#FF0000")
        self.assertEqual(p["kind"], "game")

    def test_saving_a_game_writes_its_platform_section(self):
        self.ed.save_game("mame", "/roms/mame/sf2.zip", {"P1_BUTTON1": "#00ff00"})
        self.assertEqual(self.sections()["mame:sf2"], {"P1_BUTTON1": "#00FF00"})

    def test_a_saved_game_palette_is_what_the_game_then_gets(self):
        self.ed.save_game("mame", "sf2.zip", {"P1_BUTTON1": "#00FF00"})
        self.assertEqual(self.ed.palette("mame", "sf2.zip")["colors"]["P1_BUTTON1"], "#00FF00")

    def test_resetting_a_game_goes_back_to_the_shared_palette(self):
        self.ed.save_game("mame", "sf2.zip", {"P1_BUTTON1": "#00FF00"})
        self.ed.reset_game("mame", "sf2.zip")
        self.assertEqual(self.ed.palette("mame", "sf2.zip")["colors"]["P1_BUTTON1"], "#FF0000")

    def test_saving_rejects_a_control_name_that_is_not_one(self):
        with self.assertRaises(ValueError):
            self.ed.save_game("mame", "sf2.zip", {"ROM": "#00FF00"})

    def test_saving_rejects_a_color_that_is_not_hex(self):
        with self.assertRaises(ValueError):
            self.ed.save_game("mame", "sf2.zip", {"P1_BUTTON1": "Red\n[evil]"})

    def test_console_fallback_is_saved_under_the_launchbox_name(self):
        self.ed.save_fallback("snes", {"P1_BUTTON1": "#112233"})
        self.assertEqual(self.sections()["fallback:super nintendo entertainment system"],
                         {"P1_BUTTON1": "#112233"})
        self.assertEqual(self.ed.fallback("snes")["colors"], {"P1_BUTTON1": "#112233"})

    def test_mame_has_no_platform_fallback_to_save(self):
        with self.assertRaises(ValueError):
            self.ed.save_fallback("mame", {"P1_BUTTON1": "#112233"})

    def test_menu_colors_round_trip_in_rpegblinkys_format(self):
        self.ed.save_menu(True, {"P1_BUTTON1": "#800080"})
        with open(os.path.join(self.home, "MenuPalette.json")) as f:
            self.assertEqual(json.load(f), {"SchemaVersion": 1, "Enabled": True,
                                            "Colors": {"P1_BUTTON1": "#800080"}})
        self.assertEqual(self.ed.menu(), {"enabled": True, "colors": {"P1_BUTTON1": "#800080"}, "builtin": False})

    def test_menu_colors_can_be_switched_off(self):
        self.ed.save_menu(False, {})
        self.assertEqual(self.ed.menu(), {"enabled": False, "colors": {}, "builtin": False})


class Board(EditorCase):
    def test_board_lists_players_controls_and_current_colors(self):
        b = self.ed.board()
        self.assertTrue(b["connected"])
        self.assertEqual(b["players"], [{"player": 1, "controls": [
            {"name": "P1_BUTTON1", "color": "#FFFFFF"}, {"name": "P1_BUTTON2", "color": "#FFFFFF"}]}])

    def test_no_board_is_reported_not_raised(self):
        self.boards = []
        b = self.ed.board()
        self.assertFalse(b["connected"])
        self.assertIn("No RPEG", b["error"])

    def test_preview_lights_the_board(self):
        self.ed.preview({"P1_BUTTON1": "#FF0000"})
        self.assertEqual(self.fake.colors[0], RED)

    def test_ending_the_preview_returns_to_what_the_frontend_was_showing(self):
        self.ed.save_game("mame", "sf2.zip", {"P1_BUTTON1": "#00FF00"})
        events.handle(self.home, "game-selected", ["mame", "sf2.zip"], self.open_boards, lambda s: None)
        self.ed.preview({"P1_BUTTON1": "#FF0000"})
        self.ed.end_preview()
        self.assertEqual(self.fake.colors[0], LIME)

    def test_ending_a_preview_with_nothing_showing_returns_board_colors(self):
        self.ed.save_menu(False, {})
        self.ed.preview({"P1_BUTTON1": "#FF0000"})
        self.ed.end_preview()
        self.assertEqual(self.fake.colors[0], WHITE)


class Favorites(EditorCase):
    def test_none_to_begin_with(self):
        self.assertEqual(self.ed.favorites(), [])

    def test_saved_palettes_come_back_in_name_order_from_a_new_editor(self):
        self.ed.save_favorite("Sunset", {"P1_BUTTON1": "#ff6000", "P1_START": "#FFFFFF"})
        self.ed.save_favorite("arcade blue", {"P1_BUTTON1": "#0000FF"})
        again = editor.Editor(self.home, self.roms, self.open_boards)
        self.assertEqual(again.favorites(), [
            {"name": "arcade blue", "colors": {"P1_BUTTON1": "#0000FF"}},
            {"name": "Sunset", "colors": {"P1_BUTTON1": "#FF6000", "P1_START": "#FFFFFF"}}])

    def test_the_same_name_in_other_capitals_replaces_and_keeps_the_first_spelling(self):
        self.ed.save_favorite("Sunset", {"P1_BUTTON1": "#FF6000"})
        self.ed.save_favorite(" sunset ", {"P1_BUTTON1": "#00FF00"})
        self.assertEqual(self.ed.favorites(), [{"name": "Sunset", "colors": {"P1_BUTTON1": "#00FF00"}}])

    def test_a_blank_name_is_refused(self):
        with self.assertRaises(ValueError):
            self.ed.save_favorite("   ", {"P1_BUTTON1": "#FF6000"})

    def test_deleting_one_leaves_the_others(self):
        self.ed.save_favorite("Sunset", {"P1_BUTTON1": "#FF6000"})
        self.ed.save_favorite("Blue", {"P1_BUTTON1": "#0000FF"})
        self.ed.delete_favorite("sunset")
        self.assertEqual([f["name"] for f in self.ed.favorites()], ["Blue"])

    def test_a_damaged_file_reads_as_no_palettes_and_is_not_lost_on_the_next_save(self):
        path = os.path.join(self.home, "SavedPalettes.json")
        with open(path, "w") as f:
            f.write("{not json")
        self.assertEqual(self.ed.favorites(), [])
        self.ed.save_favorite("Blue", {"P1_BUTTON1": "#0000FF"})
        self.assertTrue(os.path.isfile(path + ".damaged"))
        self.assertEqual([f["name"] for f in self.ed.favorites()], ["Blue"])

    def test_game_colors_are_untouched_by_saving_a_palette(self):
        before = self.sections()
        self.ed.save_favorite("Blue", {"P1_BUTTON1": "#0000FF"})
        self.assertEqual(self.sections(), before)


class PaletteBrightness(EditorCase):
    def test_a_palette_is_full_brightness_unless_it_says_otherwise(self):
        found = self.ed.palette("mame", "sf2.zip")
        self.assertEqual((found.get("level", 100), found.get("levels", {})), (100, {}))

    def test_a_games_brightness_is_saved_with_its_colors_and_read_back(self):
        self.ed.save_game("mame", "sf2.zip", {"P1_BUTTON1": "#FF0000"}, level=50, levels={"P1_BUTTON1": 25})
        self.assertEqual(self.sections()["mame:sf2"],
                         {"P1_BUTTON1": "#FF0000", "BRIGHTNESS": "50", "P1_BUTTON1_BRIGHTNESS": "25"})
        found = self.ed.palette("mame", "sf2.zip")
        self.assertEqual((found["colors"]["P1_BUTTON1"], found["level"], found["levels"]),
                         ("#FF0000", 50, {"P1_BUTTON1": 25}))

    def test_full_brightness_writes_nothing_extra(self):
        self.ed.save_game("mame", "sf2.zip", {"P1_BUTTON1": "#FF0000"}, level=100, levels={"P1_BUTTON1": 100})
        self.assertEqual(self.sections()["mame:sf2"], {"P1_BUTTON1": "#FF0000"})

    def test_a_platform_default_keeps_its_brightness(self):
        self.ed.save_fallback("model3", {"P1_BUTTON1": "#00FFFF"}, level=75, levels={"P1_BUTTON1": 10})
        found = self.ed.fallback("model3")
        self.assertEqual((found["level"], found["levels"]), (75, {"P1_BUTTON1": 10}))

    def test_the_menu_colors_keep_their_brightness(self):
        self.ed.save_menu(True, {"P1_BUTTON1": "#800080"}, level=25, levels={"P1_BUTTON1": 50})
        found = self.ed.menu()
        self.assertEqual((found["colors"], found["level"], found["levels"]),
                         ({"P1_BUTTON1": "#800080"}, 25, {"P1_BUTTON1": 50}))

    def test_a_saved_palette_keeps_its_brightness(self):
        self.ed.save_favorite("Dusk", {"P1_BUTTON1": "#FF6000"}, level=50, levels={"P1_BUTTON1": 25})
        again = editor.Editor(self.home, self.roms, self.open_boards)
        self.assertEqual(again.favorites(), [{"name": "Dusk", "colors": {"P1_BUTTON1": "#FF6000"},
                                              "level": 50, "levels": {"P1_BUTTON1": 25}}])

    def test_a_brightness_for_a_button_with_no_color_is_not_saved(self):
        self.ed.save_game("mame", "sf2.zip", {"P1_BUTTON1": "#FF0000"}, levels={"P1_BUTTON2": 25})
        self.assertEqual(self.sections()["mame:sf2"], {"P1_BUTTON1": "#FF0000"})

    def test_the_preview_shows_the_dimmed_colors_on_the_buttons(self):
        self.ed.preview({"P1_BUTTON1": "#C80000"}, level=50, levels={"P1_BUTTON1": 50})
        self.assertEqual(self.fake.colors[0], (50, 0, 0))


if __name__ == "__main__":
    unittest.main()
