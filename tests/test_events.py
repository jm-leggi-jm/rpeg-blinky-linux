import json
import os
import tempfile
import unittest
from unittest import mock

import time

from rpegblinky import device, dim, events, saver
from rpegblinky.fakeboard import FakeBoard

CASTLECADE = (128, 0, 255)
RED, BLUE, LIME, CYAN, PURPLE, BLACK, WHITE = ((255, 0, 0), (0, 0, 255), (0, 255, 0), (0, 255, 255),
                                              (128, 0, 128), (0, 0, 0), (255, 255, 255))
INI = """
[sf2]
P1_BUTTON1=Red
[pacman]
P1_BUTTON1=Lime
[fallback:Sega Model 3]
P1_BUTTON1=Cyan
"""


class Events(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = d.name
        with open(os.path.join(self.home, "Colors.ini"), "w") as f:
            f.write(INI)
        self.fake = FakeBoard(player=1, buttons=(5,), color=WHITE)
        self.opened = 0
        self.during_sleep = None
        patch = mock.patch.object(events, "DIM_SECONDS", 0.1)
        patch.start()
        self.addCleanup(patch.stop)

    def menu(self, enabled=True):
        with open(os.path.join(self.home, "MenuPalette.json"), "w") as f:
            json.dump({"SchemaVersion": 1, "Enabled": enabled, "Colors": {"P1_BUTTON1": "#800080"}}, f)

    def open_boards(self):
        self.opened += 1
        return [device.Board(self.fake, "fake")]

    def sleep(self, seconds):
        if self.during_sleep:
            action, self.during_sleep = self.during_sleep, None
            action()

    def fire(self, name, *args):
        return events.handle(self.home, name, list(args), self.open_boards, self.sleep)

    @property
    def color(self):
        return self.fake.colors[0]

    def test_game_start_shows_the_games_palette(self):
        self.fire("game-start", "mame", "/roms/mame/sf2.zip")
        self.assertEqual(self.color, RED)

    def test_game_stop_returns_to_the_menu_palette(self):
        self.menu()
        self.fire("game-start", "mame", "sf2.zip")
        self.fire("game-stop")
        self.assertEqual(self.color, PURPLE)

    def test_game_stop_without_saved_menu_colors_shows_the_castlecade_default(self):
        self.fire("game-start", "mame", "sf2.zip")
        self.fire("game-stop")
        self.assertEqual(self.color, CASTLECADE)

    def test_a_disabled_menu_palette_is_not_used(self):
        self.menu(enabled=False)
        self.fire("frontend-start")
        self.assertEqual(self.color, WHITE)

    def test_frontend_start_shows_the_menu_palette(self):
        self.menu()
        self.fire("frontend-start")
        self.assertEqual(self.color, PURPLE)

    def test_highlighting_a_game_previews_its_palette(self):
        self.fire("game-selected", "mame", "/roms/mame/pacman.zip", "Pac-Man")
        self.assertEqual(self.color, LIME)

    def test_highlighting_a_game_without_a_palette_shows_the_menu_palette(self):
        self.menu()
        self.fire("game-selected", "ports", "doom.sh")
        self.assertEqual(self.color, PURPLE)

    def test_highlight_events_during_a_game_leave_the_leds_alone(self):
        self.fire("game-start", "mame", "sf2.zip")
        self.fire("game-selected", "mame", "pacman.zip")
        self.assertEqual(self.color, RED)

    def test_game_stop_returns_to_the_highlighted_games_preview(self):
        self.fire("game-selected", "mame", "pacman.zip")
        self.fire("game-start", "mame", "sf2.zip")
        self.fire("game-stop")
        self.assertEqual(self.color, LIME)

    def test_only_the_latest_of_two_quick_highlights_touches_the_board(self):
        self.during_sleep = lambda: self.fire("game-selected", "mame", "pacman.zip")
        result = self.fire("game-selected", "mame", "sf2.zip")
        self.assertIn("superseded", result)
        self.assertEqual(self.color, LIME)
        self.assertEqual(self.opened, 1)

    def test_a_game_start_overrides_a_pending_highlight(self):
        self.during_sleep = lambda: self.fire("game-start", "mame", "sf2.zip")
        self.fire("game-selected", "mame", "pacman.zip")
        self.assertEqual(self.color, RED)

    def test_highlighting_a_system_shows_the_menu_colors_not_its_platform_fallback(self):
        self.menu()
        self.fire("system-selected", "model3")
        self.assertEqual(self.color, PURPLE)

    def test_highlighting_a_system_without_saved_menu_colors_shows_the_castlecade_default(self):
        self.fire("system-selected", "snes")
        self.assertEqual(self.color, CASTLECADE)

    def test_highlighting_a_game_shows_its_systems_platform_fallback(self):
        self.fire("game-selected", "model3", "vf3.zip")
        self.assertEqual(self.color, CYAN)

    def test_highlighting_a_game_shows_its_systems_built_in_colors(self):
        self.fire("game-selected", "nes", "smb.nes")
        self.assertEqual(self.color, BLACK)

    def test_leaving_a_game_list_for_the_systems_goes_back_to_the_menu_colors(self):
        self.menu()
        self.fire("game-selected", "nes", "smb.nes")
        self.fire("system-selected", "nes")
        self.assertEqual(self.color, PURPLE)

    def test_highlighting_a_system_forgets_the_highlighted_game(self):
        self.menu()
        self.fire("game-selected", "mame", "pacman.zip")
        self.fire("system-selected", "ports")
        self.assertEqual(self.color, PURPLE)

    def test_launched_games_are_remembered_newest_first(self):
        self.fire("game-start", "mame", "/roms/mame/sf2.zip")
        self.fire("game-start", "snes", "/roms/snes/zelda.sfc")
        self.assertEqual(events.recent(self.home), [["snes", "/roms/snes/zelda.sfc"], ["mame", "/roms/mame/sf2.zip"]])

    def test_playing_a_game_again_moves_it_to_the_top_once(self):
        for rom in ("a", "b", "a"):
            self.fire("game-start", "mame", "/roms/mame/%s.zip" % rom)
        self.assertEqual([r[1] for r in events.recent(self.home)], ["/roms/mame/a.zip", "/roms/mame/b.zip"])

    def test_only_the_last_ten_games_are_kept(self):
        for n in range(12):
            self.fire("game-start", "mame", "/roms/mame/%d.zip" % n)
        recent = events.recent(self.home)
        self.assertEqual((len(recent), recent[0][1]), (10, "/roms/mame/11.zip"))

    def test_the_editor_itself_is_not_remembered(self):
        self.fire("game-start", "pygame", "/userdata/roms/pygame/rpegblinky/RPEG Blinky.pygame")
        self.assertEqual(events.recent(self.home), [])

    def test_screensaver_hands_the_leds_back_to_the_board(self):
        self.menu()
        self.fire("frontend-start")
        self.fire("screensaver-start")
        self.assertEqual(self.color, WHITE)

    def test_games_shown_by_the_screensaver_do_not_change_the_leds(self):
        self.fire("screensaver-start")
        self.fire("game-selected", "mame", "sf2.zip")
        self.assertEqual(self.color, WHITE)

    def test_screensaver_stop_brings_back_the_menu_view(self):
        self.fire("game-selected", "mame", "pacman.zip")
        self.fire("screensaver-start")
        self.fire("screensaver-stop")
        self.assertEqual(self.color, LIME)

    def test_frontend_stop_restores_board_colors_and_forgets_the_session(self):
        self.menu()
        self.fire("game-selected", "mame", "pacman.zip")
        self.fire("frontend-stop")
        self.assertEqual(self.color, WHITE)
        self.fire("screensaver-stop")
        self.assertEqual(self.color, PURPLE)

    @property
    def idle(self):
        return self.fake.idle_mode, self.fake.idle_time

    def test_the_screensaver_starts_rainbow_after_the_shortest_wait(self):
        self.menu()
        self.fire("frontend-start")
        self.fire("screensaver-start")
        self.assertEqual(self.idle, (5, 15))

    def test_the_screensaver_uses_the_effect_and_wait_chosen_in_the_editor(self):
        saver.save(self.home, "Breathing", 45)
        self.menu()
        self.fire("frontend-start")
        self.fire("screensaver-start")
        self.assertEqual(self.idle, (4, 45))

    def test_leaving_the_screensaver_stops_the_board_idling_again(self):
        self.menu()
        self.fire("frontend-start")
        self.fire("screensaver-start")
        self.fire("screensaver-stop")
        self.assertEqual((self.color, self.idle), (PURPLE, device.HELD))

    def test_closing_the_frontend_gives_back_the_boards_own_idle_setting(self):
        self.fake.idle_mode, self.fake.idle_time = 7, 60
        self.menu()
        self.fire("frontend-start")
        self.fire("screensaver-start")
        self.fire("frontend-stop")
        self.assertEqual(self.idle, (7, 60))

    def test_closing_the_frontend_straight_from_the_menu_also_gives_it_back(self):
        self.fake.idle_mode, self.fake.idle_time = 7, 60
        self.menu()
        self.fire("frontend-start")
        self.fire("screensaver-start")
        self.fire("screensaver-stop")
        self.fire("frontend-stop")
        self.assertEqual(self.idle, (7, 60))

    def test_a_screensaver_during_a_game_leaves_the_games_lights_alone(self):
        self.fire("game-start", "mame", "sf2.zip")
        self.fire("screensaver-start")
        self.assertEqual((self.color, self.idle), (RED, device.HELD))

    def test_unknown_event_is_rejected(self):
        with self.assertRaises(ValueError):
            self.fire("game-paused")

    def test_game_start_without_system_and_rom_is_rejected(self):
        with self.assertRaises(ValueError):
            self.fire("game-start", "mame")

    def test_no_save_to_memory_command_is_ever_sent(self):
        self.menu()
        for e in (["frontend-start"], ["game-selected", "mame", "sf2.zip"], ["game-start", "mame", "sf2.zip"],
                  ["game-stop"], ["screensaver-start"], ["screensaver-stop"], ["frontend-stop"]):
            self.fire(*e)
        self.assertFalse([w for w in self.fake.writes if w[1] == 0x80])


class DimAnimation(Events):
    def led_writes(self, *event):
        before = self.fake.led_writes
        self.fire(*event)
        return self.fake.led_writes - before

    def plain(self, *event):
        """How many LED writes the event takes with the animation off."""
        dim.save(self.home, "Off")
        self.fire("game-stop")
        return self.led_writes(*event)

    def test_a_game_start_plays_it_and_ends_on_the_games_colors(self):
        self.assertGreater(self.led_writes("game-start", "mame", "sf2.zip"), 2)
        self.assertEqual(self.color, RED)

    def test_off_plays_nothing(self):
        self.assertLessEqual(self.plain("game-start", "mame", "pacman.zip"), 1)

    def test_at_game_start_a_highlight_plays_nothing(self):
        self.assertLessEqual(self.led_writes("game-selected", "mame", "sf2.zip"), 1)

    def test_a_cabinet_set_to_menu_browsing_by_an_older_build_now_plays_at_game_start_only(self):
        with open(os.path.join(self.home, dim.FILE), "w") as f:
            json.dump({"when": "Menu browsing"}, f)
        self.assertLessEqual(self.led_writes("game-selected", "mame", "sf2.zip"), 1)
        self.assertGreater(self.led_writes("game-start", "mame", "pacman.zip"), 2)

    def played(self, choice):
        dim.save(self.home, choice)
        with mock.patch.object(events.wave, "play") as play:
            self.fire("game-start", "mame", "sf2.zip")
        return play.call_args.kwargs

    def test_the_chosen_pattern_is_the_one_played(self):
        self.assertEqual([self.played(c)["pattern"] for c in ("One after the other", "In sync", "Crossing")],
                         ["across", "sync", "cross"])

    def test_the_shorter_patterns_take_less_time_so_the_spot_moves_at_the_same_speed(self):
        self.assertLess(self.played("In sync")["seconds"], self.played("One after the other")["seconds"])
        self.assertEqual(self.played("In sync")["seconds"], self.played("Crossing")["seconds"])

    def test_opening_the_editor_plays_nothing(self):
        self.assertLessEqual(self.led_writes("game-start", "pygame", "/userdata/roms/pygame/editor.pygame"), 1)

    def test_a_newer_event_cuts_it_short_and_the_colors_come_back(self):
        events.DIM_SECONDS = 30
        fake, home = self.fake, self.home

        def write(frame, real=fake.write):
            if fake.led_writes == 5:
                events.knock(home)
            return real(frame)
        fake.write = write
        began = time.monotonic()
        self.fire("game-start", "mame", "sf2.zip")
        self.assertLess(time.monotonic() - began, 5)
        self.assertEqual(self.color, RED)

    def test_the_editors_preview_cuts_it_short(self):
        token = events.knock(self.home)
        events.preview(self.home, {"P1_BUTTON1": LIME}, self.open_boards)
        self.assertNotEqual(events.knocked(self.home), token)


class PaletteBrightness(Events):
    def ini(self, text):
        with open(os.path.join(self.home, "Colors.ini"), "w") as f:
            f.write(text)

    def test_a_games_palette_brightness_dims_its_colors(self):
        self.ini("[sf2]\nBRIGHTNESS=50\nP1_BUTTON1=Red\n")
        self.fire("game-start", "mame", "sf2.zip")
        self.assertEqual(self.color, (128, 0, 0))

    def test_a_buttons_own_brightness_dims_it_further(self):
        self.ini("[sf2]\nBRIGHTNESS=50\nP1_BUTTON1=#C80000\nP1_BUTTON1_BRIGHTNESS=50\n")
        self.fire("game-start", "mame", "sf2.zip")
        self.assertEqual(self.color, (50, 0, 0))

    def test_the_cabinet_brightness_multiplies_with_the_palettes(self):
        from rpegblinky import brightness
        brightness.save(self.home, 50)
        self.ini("[sf2]\nBRIGHTNESS=50\nP1_BUTTON1=#C80000\n")
        self.fire("game-start", "mame", "sf2.zip")
        self.assertEqual(self.color, (50, 0, 0))

    def test_a_platform_defaults_brightness_is_used_too(self):
        self.ini("[fallback:Sega Model 3]\nBRIGHTNESS=25\nP1_BUTTON1=#00C8C8\n")
        self.fire("game-start", "model3", "daytona.zip")
        self.assertEqual(self.color, (0, 50, 50))

    def test_the_menu_colors_carry_their_brightness(self):
        with open(os.path.join(self.home, "MenuPalette.json"), "w") as f:
            json.dump({"SchemaVersion": 1, "Enabled": True, "Colors": {"P1_BUTTON1": "#C80000"},
                       "Brightness": 50, "Levels": {"P1_BUTTON1": 50}}, f)
        self.fire("frontend-start")
        self.assertEqual(self.color, (50, 0, 0))


if __name__ == "__main__":
    unittest.main()
